// Experimental FP16-only MMA permutation. Derived from the existing BF16 pass.
// Independent register-only bundles are reordered; SSA accumulators and all barriers stay intact.
#include <algorithm>
#include <cctype>
#include "llvm/ADT/DenseMap.h"
#include "llvm/ADT/SmallVector.h"
#include "llvm/Analysis/LoopInfo.h"
#include "llvm/IR/Constants.h"
#include "llvm/IR/InlineAsm.h"
#include "llvm/IR/Instructions.h"
#include "llvm/IR/Module.h"
#include "llvm/IR/PassManager.h"
#include "llvm/Passes/PassBuilder.h"
#include "llvm/Passes/PassPlugin.h"
#include "llvm/Support/CommandLine.h"
#include "llvm/Support/ErrorHandling.h"
#include "llvm/Support/raw_ostream.h"
#include "llvm/Transforms/Scalar/LoopUnrollPass.h"
using namespace llvm;
namespace {
static cl::opt<bool> Verbose("fa-exp-verbose", cl::init(false));
static cl::opt<std::string> FunctionFilter("fa-exp-function", cl::init("ILi96ELi64ELi64"));
static cl::opt<std::string> MmaOrderMode("fa-exp-mma-mode", cl::init("reverse"));
static cl::opt<unsigned> MmaOrderRotate("fa-exp-mma-rotate", cl::init(1));
static cl::opt<std::string> MmaScope("fa-exp-mma-scope", cl::init("all"));
static cl::opt<unsigned> MmaMinBundles("fa-exp-mma-min-bundles", cl::init(2));
static bool isKernel(const Function &F) {
  if (F.getCallingConv() == CallingConv::PTX_Kernel)
    return true;
  const NamedMDNode *MD = F.getParent()->getNamedMetadata("nvvm.annotations");
  if (!MD)
    return false;
  for (const MDNode *N : MD->operands()) {
    if (N->getNumOperands() < 3)
      continue;
    auto *V = dyn_cast_or_null<ValueAsMetadata>(N->getOperand(0).get());
    auto *Key = dyn_cast_or_null<MDString>(N->getOperand(1).get());
    if (V && V->getValue() == &F && Key && Key->getString() == "kernel")
      return true;
  }
  return false;
}
static bool selected(const Function &F) {
  return isKernel(F) && (FunctionFilter.empty() || F.getName().contains(FunctionFilter.getValue()));
}
struct ExperimentMmaPass : PassInfoMixin<ExperimentMmaPass> {
  struct Bundle {
    CallInst *Call;
    SmallVector<Instruction *, 4> Extracts;
  };
  static bool eligible(CallInst *C) {
    auto *A = C ? dyn_cast<InlineAsm>(C->getCalledOperand()) : nullptr;
    if (!A || C->arg_size() != 10 || A->isAlignStack() ||
        A->getConstraintString() != "=f,=f,=f,=f,r,r,r,r,r,r,f,f,f,f")
      return false;
    auto *S = dyn_cast<StructType>(C->getType());
    if (!S || S->getNumElements() != 4 ||
        !llvm::all_of(S->elements(), [](Type *T) { return T->isFloatTy(); }))
      return false;
    for (unsigned I = 0; I != 10; ++I)
      if (I < 6 ? !C->getArgOperand(I)->getType()->isIntegerTy(32)
                : !C->getArgOperand(I)->getType()->isFloatTy())
        return false;
    std::string Text;
    for (unsigned char Ch : A->getAsmString())
      if (!std::isspace(Ch))
        Text.push_back(Ch);
    return Text == "mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32{$0,$1,$2,$3},{$4,$5,$6,$7},{$8,$9},{$10,$11,$12,$13};";
  }
  static SmallVector<Bundle, 32> bundles(Instruction *Start, Instruction *&End) {
    SmallVector<Bundle, 32> Run;
    Instruction *At = Start;
    while (auto *C = dyn_cast_or_null<CallInst>(At)) {
      if (!eligible(C))
        break;
      Bundle B{C, {}};
      At = C->getNextNode();
      for (unsigned I = 0; I != 4; ++I) {
        auto *E = dyn_cast_or_null<ExtractValueInst>(At);
        if (!E || E->getAggregateOperand() != C || E->getNumIndices() != 1 || E->getIndices()[0] != I)
          break;
        B.Extracts.push_back(E);
        At = At->getNextNode();
      }
      if (B.Extracts.size() != 4) {
        At = C;
        break;
      }
      Run.push_back(std::move(B));
    }
    End = At;
    return Run;
  }
  PreservedAnalyses run(Function &F, FunctionAnalysisManager &AM) {
    if (!selected(F))
      return PreservedAnalyses::all();
    if (MmaOrderMode != "reverse" && MmaOrderMode != "interleave" && MmaOrderMode != "rotate")
      report_fatal_error("--fa-exp-mma-order-mode must be reverse, interleave or rotate", false);
    if (MmaScope != "all" && MmaScope != "loop" && MmaScope != "straight")
      report_fatal_error("--fa-exp-mma-scope must be all, loop or straight", false);
    auto &LI = AM.getResult<LoopAnalysis>(F);
    unsigned Changed = 0;
    for (BasicBlock &BB : F) {
      bool InLoop = LI.getLoopFor(&BB) != nullptr;
      if ((MmaScope == "loop" && !InLoop) || (MmaScope == "straight" && InLoop))
        continue;
      for (Instruction *At = &BB.front(); At;) {
        Instruction *End = nullptr;
        auto Run = bundles(At, End);
        if (Run.size() < std::max(2u, MmaMinBundles.getValue())) {
          At = At->getNextNode();
          continue;
        }
        DenseMap<Value *, unsigned> Producer;
        for (unsigned I = 0; I < Run.size(); ++I)
          for (Instruction *E : Run[I].Extracts)
            Producer[E] = I;
        SmallVector<bool, 32> Done(Run.size(), false);
        SmallVector<unsigned, 32> Order;
        while (Order.size() != Run.size()) {
          unsigned Best = Run.size(), BestRank = ~0u;
          for (unsigned I = 0; I < Run.size(); ++I) {
            if (Done[I])
              continue;
            bool Ready = true;
            for (Value *V : Run[I].Call->args())
              if (auto P = Producer.find(V); P != Producer.end() && !Done[P->second])
                Ready = false;
            if (!Ready)
              continue;
            unsigned Rank = MmaOrderMode == "reverse" ? Run.size() - 1 - I :
                MmaOrderMode == "interleave" ? I / 2 + (I % 2) * ((Run.size() + 1) / 2) :
                (I + Run.size() - MmaOrderRotate % Run.size()) % Run.size();
            if (Rank < BestRank) {
              Best = I;
              BestRank = Rank;
            }
          }
          assert(Best != Run.size() && "MMA bundle dependency cycle");
          Done[Best] = true;
          Order.push_back(Best);
        }
        bool Different = false;
        for (unsigned I = 0; I < Order.size(); ++I)
          Different |= Order[I] != I;
        if (Different) {
          for (unsigned I : Order) {
            Run[I].Call->moveBefore(End);
            for (Instruction *E : Run[I].Extracts)
              E->moveBefore(End);
          }
          ++Changed;
        }
        At = End;
      }
    }
    if (Verbose)
      errs() << "fa-exp-mma-order: " << Changed << " groups reordered in " << F.getName() << "\n";
    if (!Changed)
      return PreservedAnalyses::all();
    PreservedAnalyses PA;
    PA.preserveSet<CFGAnalyses>();
    return PA;
  }
};

// Pure integer/address instructions may move only later within their original block.
// No loads, calls, FP arithmetic, control flow, or instruction flags are changed.
static cl::opt<bool> SinkLoopOnly("fa-exp-sink-loop-only", cl::init(true));
static cl::opt<unsigned> SinkMinGap("fa-exp-sink-min-gap", cl::init(2));
struct SinkIntegerPass : PassInfoMixin<SinkIntegerPass> {
  static bool eligible(const Instruction &I) {
    if (isa<GetElementPtrInst>(I))
      return true;
    if (isa<TruncInst, ZExtInst, SExtInst, PtrToIntInst, IntToPtrInst>(I))
      return true;
    if (!isa<BinaryOperator>(I) || !I.getType()->isIntegerTy())
      return false;
    switch (I.getOpcode()) {
    case Instruction::Add: case Instruction::Sub: case Instruction::Mul:
    case Instruction::And: case Instruction::Or: case Instruction::Xor:
    case Instruction::Shl: case Instruction::LShr: case Instruction::AShr:
      return true;
    default:
      return false;
    }
  }
  PreservedAnalyses run(Function &F, FunctionAnalysisManager &AM) {
    if (!selected(F))
      return PreservedAnalyses::all();
    auto &LI = AM.getResult<LoopAnalysis>(F);
    unsigned Changed = 0;
    for (BasicBlock &BB : F) {
      if (SinkLoopOnly && !LI.getLoopFor(&BB))
        continue;
      SmallVector<Instruction *, 64> Work;
      for (Instruction &I : BB)
        Work.push_back(&I);
      for (Instruction *I : llvm::reverse(Work)) {
        if (!eligible(*I) || I->use_empty())
          continue;
        Instruction *First = nullptr;
        bool Local = true;
        for (User *U : I->users()) {
          auto *Use = dyn_cast<Instruction>(U);
          if (!Use || Use->getParent() != &BB || isa<PHINode>(Use)) {
            Local = false;
            break;
          }
          if (!First || Use->comesBefore(First))
            First = Use;
        }
        if (!Local || !First || !I->comesBefore(First))
          continue;
        unsigned Gap = 0;
        for (Instruction *At = I->getNextNode(); At && At != First; At = At->getNextNode())
          ++Gap;
        if (Gap < SinkMinGap)
          continue;
        I->moveBefore(First);
        ++Changed;
      }
    }
    if (Verbose)
      errs() << "fa-exp-sink-integers: " << Changed << " moved in " << F.getName() << "\n";
    if (!Changed)
      return PreservedAnalyses::all();
    PreservedAnalyses PA;
    PA.preserveSet<CFGAnalyses>();
    return PA;
  }
};

// Only runtime loops containing FP16 MMA are explicitly marked for a small unroll.
// LLVM's unroller preserves loop-carried accumulator order and synchronization.
static cl::opt<unsigned> UnrollCount("fa-exp-unroll-count", cl::init(2));
struct UnrollMmaLoopPass : PassInfoMixin<UnrollMmaLoopPass> {
  PreservedAnalyses run(Function &F, FunctionAnalysisManager &AM) {
    if (!selected(F))
      return PreservedAnalyses::all();
    if (UnrollCount < 2 || UnrollCount > 4)
      report_fatal_error("fa-exp-unroll-count must be between 2 and 4", false);
    auto &LI = AM.getResult<LoopAnalysis>(F);
    SmallVector<Loop *, 8> Work;
    for (Loop *Top : LI)
      Work.push_back(Top);
    unsigned Changed = 0;
    while (!Work.empty()) {
      Loop *L = Work.pop_back_val();
      if (!L->getSubLoops().empty()) {
        llvm::append_range(Work, L->getSubLoops());
        continue;
      }
      bool HasMma = false;
      for (BasicBlock *BB : L->blocks())
        for (Instruction &I : *BB)
          HasMma |= ExperimentMmaPass::eligible(dyn_cast<CallInst>(&I));
      if (!HasMma)
        continue;
      LLVMContext &C = F.getContext();
      SmallVector<Metadata *, 8> Hints{nullptr};
      if (MDNode *Old = L->getLoopID())
        for (unsigned I = 1; I < Old->getNumOperands(); ++I) {
          auto *N = dyn_cast_or_null<MDNode>(Old->getOperand(I).get());
          auto *Key = N && N->getNumOperands() ? dyn_cast_or_null<MDString>(N->getOperand(0).get()) : nullptr;
          if (!Key || !Key->getString().starts_with("llvm.loop.unroll."))
            Hints.push_back(Old->getOperand(I).get());
        }
      Hints.push_back(MDNode::get(C, {MDString::get(C, "llvm.loop.unroll.count"),
          ConstantAsMetadata::get(ConstantInt::get(Type::getInt32Ty(C), UnrollCount))}));
      MDNode *ID = MDNode::getDistinct(C, Hints);
      ID->replaceOperandWith(0, ID);
      L->setLoopID(ID);
      ++Changed;
    }
    if (Verbose)
      errs() << "fa-exp-unroll-mma: " << Changed << " loops marked in " << F.getName() << "\n";
    if (!Changed)
      return PreservedAnalyses::all();
    LoopUnrollOptions Options(3, /*OnlyWhenForced=*/true);
    Options.setPartial(true).setRuntime(true).setPeeling(false).setUpperBound(false);
    LoopUnrollPass(Options).run(F, AM);
    return PreservedAnalyses::none();
  }
};
} // namespace

extern "C" LLVM_ATTRIBUTE_WEAK PassPluginLibraryInfo llvmGetPassPluginInfo() {
  return {LLVM_PLUGIN_API_VERSION, "FAExperiment", LLVM_VERSION_STRING,
    [](PassBuilder &PB) {
      PB.registerPipelineParsingCallback([](StringRef Name, FunctionPassManager &FPM,
                                            ArrayRef<PassBuilder::PipelineElement>) {
        if (Name == "fa-exp-mma-order") { FPM.addPass(ExperimentMmaPass()); return true; }
        if (Name == "fa-exp-sink-integers") { FPM.addPass(SinkIntegerPass()); return true; }
        if (Name == "fa-exp-unroll-mma") { FPM.addPass(UnrollMmaLoopPass()); return true; }
        return false;
      });
    }};
}
