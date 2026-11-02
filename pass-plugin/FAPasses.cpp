// FlashAttention-2 的 opt 插件（LLVM 19.1.3，-load-pass-plugin）：补上 nvcc 已知、而 LLVM 在 opt 阶段不知道的
// 地址空间与对齐事实，并把遮蔽（mask）分支改为选择。不改变任何数值运算。
//
//   fa-param-global  内核中从 byval 参数结构体（Flash_*_params）读出的指针指向全局内存：
//                    插入 addrspacecast 到 addrspace(1) 再转回，随后 infer-address-spaces 可以传播。
//                    与 llc 的 NVPTXLowerArgs（markPointerAsGlobal）相同，只是提前到 opt，
//                    使别名分析知道它们与共享内存不重叠（向量化可以越过共享内存的加载合并全局存储）。
//   fa-smem-align    extern __shared__ 数组（addrspace(3) 的外部声明）的对齐设为 16：
//                    CUDA 保证动态共享内存至少 16 字节对齐，nvcc 也输出 .align 16（clang 输出 .align 1）。
//   fa-deep-align    用更深的位分析（LLVM 的 computeKnownBits 最多 6 层）推出访存地址的最低零位数，提高 align。
//                    保守：遇到环（phi 回到自身）、未知值时取 0。
//   fa-flatten-gep   全局内存访存的地址改写为 根指针 + 变量偏移 + 常量（最多两层 GEP，同一行共用变量部分）。
//                    load-store-vectorizer 用 getUnderlyingObject（最多 6 层 GEP）给访存分组，
//                    CuTe 的全局张量地址通常更深，同一行的几段存储因此分到不同组而无法合并为 128 位存储。
//   fa-mask-select   把"条件跳过的遮蔽块"（无副作用；汇合处的值都是 select(cmp, x, 常量)，如 causal 遮蔽的
//                    x = col < limit ? x : -inf）改为无分支的选择：x' = select(跳过 || cmp, x, 常量)（逻辑或，
//                    不传播毒值）。LLVM 保留分支，ptxas 再把它谓词化时每个元素都要重新复制保护谓词（bwd 的 causal
//                    热循环多出 83 条 PLOP3）；改为选择后 ptxas 可以用 ISETP 自带的谓词组合（与 nvcc 的代码形状相同）。
//                    SimplifyCFG 因代价阈值不做这个转换（--phi-node-folding-threshold 无效）。
//   fa-phi-sink      phi [op(X, C), 加载路径], [K, 越界路径] → op(phi [X], [0], C)，要求 K == op(0, C)。
//                    带边界检查的 flash::copy（越界清零）：SROA 把加载的 128 位值拆成 16 位片段，在汇合处合并 7 个
//                    片段（两条路径都要复制），ptxas 无法把它变成一条带谓词的 128 位加载（nvcc 是 @P LDG.E.128）。
//                    把拆分移到汇合之后，汇合的就是完整的加载值。
//   fa-merge-guards  if (c1) { if (c2) {L} } → if (c1 && c2) {L}（逻辑与，不传播毒值）：内层块只有 br c2，
//                    两条跳过 L 的边给汇合处的值相同。flash::copy 的行、列两层边界检查；SimplifyCFG 只在 c2 于
//                    内层块中计算时才合并（这里 c2 已被提前到外层块）。合并后每个加载只有一个条件，同 nvcc。
//   fa-if-convert    通用的三角形 if 转换：被分支跳过的无副作用块（不超过 --fa-ifcvt-max-insts 条指令）提前，
//                    汇合处的 phi 改为 select（不传播毒值），再合并直线块；由内向外反复进行。
//                    SimplifyCFG 的 FoldTwoEntryPHINode 在汇合处超过 2 个 phi 时不做（硬编码），FA2 的遮蔽每组
//                    4 个值（最后汇合 32 个），因此留下一串小分支块，ptxas 无法把遮蔽、exp2 与张量核心指令交织
//                    （nvcc 的代码在同一个块中用 FSEL 遮蔽）。
//
// 构建：./build.sh；使用：opt -load-pass-plugin=./libFAPasses.so -passes='fa-smem-align,...'
#include <map>
#include <vector>

#include "llvm/ADT/DenseMap.h"
#include "llvm/ADT/SmallPtrSet.h"
#include "llvm/Analysis/ConstantFolding.h"
#include "llvm/Analysis/ValueTracking.h"
#include "llvm/IR/Constants.h"
#include "llvm/IR/GetElementPtrTypeIterator.h"
#include "llvm/IR/IRBuilder.h"
#include "llvm/IR/InstIterator.h"
#include "llvm/IR/Instructions.h"
#include "llvm/IR/Module.h"
#include "llvm/IR/Operator.h"
#include "llvm/IR/PassManager.h"
#include "llvm/Passes/PassBuilder.h"
#include "llvm/Passes/PassPlugin.h"
#include "llvm/Support/CommandLine.h"
#include "llvm/Support/Debug.h"
#include "llvm/Analysis/Utils/Local.h"
#include "llvm/Transforms/Utils/BasicBlockUtils.h"

using namespace llvm;

static cl::opt<unsigned> MaxAlign("fa-max-align", cl::init(16),
                                  cl::desc("fa-deep-align: largest alignment (bytes) to assign"));
static cl::opt<bool> Verbose("fa-verbose", cl::init(false), cl::desc("print what the FA passes change"));

namespace {

constexpr unsigned GLOBAL_AS = 1, SHARED_AS = 3;

bool isKernel(const Function &F) {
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

// ---------------------------------------------------------------- fa-param-global
struct ParamGlobalPass : PassInfoMixin<ParamGlobalPass> {
  PreservedAnalyses run(Function &F, FunctionAnalysisManager &) {
    if (F.isDeclaration() || !isKernel(F))
      return PreservedAnalyses::all();
    SmallVector<Value *, 16> Pointers;
    for (Argument &A : F.args())  // 指针参数本身（FA 的内核没有，按 NVPTXLowerArgs 的规则一并处理）
      if (A.getType()->isPointerTy() && A.getType()->getPointerAddressSpace() == 0 && !A.hasByValAttr())
        Pointers.push_back(&A);
    for (Instruction &I : instructions(F))
      if (auto *LI = dyn_cast<LoadInst>(&I))
        if (LI->getType()->isPointerTy() && LI->getType()->getPointerAddressSpace() == 0)
          if (auto *Arg = dyn_cast<Argument>(getUnderlyingObject(LI->getPointerOperand())))
            if (Arg->hasByValAttr())
              Pointers.push_back(LI);
    for (Value *P : Pointers) {
      Instruction *InsertPt = isa<Argument>(P) ? &*F.getEntryBlock().getFirstInsertionPt()
                                               : cast<Instruction>(P)->getNextNode();
      IRBuilder<> B(InsertPt);
      Value *G = B.CreateAddrSpaceCast(P, PointerType::get(P->getContext(), GLOBAL_AS), P->getName() + ".global");
      Value *Back = B.CreateAddrSpaceCast(G, P->getType(), P->getName() + ".gen");
      P->replaceUsesWithIf(Back, [&](Use &U) { return U.getUser() != G; });
    }
    if (Verbose && !Pointers.empty())
      errs() << "fa-param-global: " << Pointers.size() << " pointers in " << F.getName() << "\n";
    return Pointers.empty() ? PreservedAnalyses::all() : PreservedAnalyses::none();
  }
};

// ---------------------------------------------------------------- fa-smem-align
struct SmemAlignPass : PassInfoMixin<SmemAlignPass> {
  PreservedAnalyses run(Module &M, ModuleAnalysisManager &) {
    bool Changed = false;
    for (GlobalVariable &GV : M.globals())
      if (GV.getAddressSpace() == SHARED_AS && GV.isDeclaration() && GV.getAlign().valueOrOne() < Align(16)) {
        GV.setAlignment(Align(16));
        Changed = true;
        if (Verbose)
          errs() << "fa-smem-align: " << GV.getName() << " -> align 16\n";
      }
    return Changed ? PreservedAnalyses::none() : PreservedAnalyses::all();
  }
};

// ---------------------------------------------------------------- fa-deep-align
// 最低零位数（trailing zeros）的下界。指针：地址的字节对齐；整数：数值。
class TrailingZeros {
  const DataLayout &DL;
  DenseMap<const Value *, unsigned> Memo;
  SmallPtrSet<const Value *, 32> Active;  // 正在计算（遇到环时保守地返回 0）
  static constexpr unsigned Cap = 32, MaxDepth = 64;

public:
  explicit TrailingZeros(const DataLayout &DL) : DL(DL) {}

  unsigned get(const Value *V, unsigned Depth = 0) {
    if (auto It = Memo.find(V); It != Memo.end())
      return It->second;
    if (Depth > MaxDepth || !Active.insert(V).second)
      return 0;
    unsigned R = compute(V, Depth + 1);
    Active.erase(V);
    // 结果不依赖任何乐观假设（环返回 0），可以缓存
    Memo[V] = R;
    return R;
  }

private:
  unsigned known(const Value *V) {  // LLVM 自己的（浅层）分析作为下限
    if (!V->getType()->isIntOrIntVectorTy() && !V->getType()->isPointerTy())
      return 0;
    return std::min(computeKnownBits(V, DL).countMinTrailingZeros(), Cap);
  }

  unsigned compute(const Value *V, unsigned D) {
    if (auto *C = dyn_cast<ConstantInt>(V))
      return C->isZero() ? Cap : std::min<unsigned>(C->getValue().countr_zero(), Cap);
    if (isa<ConstantPointerNull>(V))
      return Cap;
    if (auto *GV = dyn_cast<GlobalVariable>(V))
      return Log2(GV->getAlign().valueOrOne());
    if (auto *GEP = dyn_cast<GEPOperator>(V)) {
      unsigned R = get(GEP->getPointerOperand(), D);
      for (gep_type_iterator GTI = gep_type_begin(GEP), E = gep_type_end(GEP); GTI != E && R; ++GTI) {
        const Value *Idx = GTI.getOperand();
        if (StructType *ST = GTI.getStructTypeOrNull()) {
          uint64_t Off = DL.getStructLayout(ST)->getElementOffset(cast<ConstantInt>(Idx)->getZExtValue());
          if (Off)
            R = std::min<unsigned>(R, countr_zero(Off));
          continue;
        }
        uint64_t Size = GTI.getSequentialElementStride(DL);
        if (Size == 0)
          continue;
        unsigned T = get(Idx, D);
        R = std::min(R, std::min(T + countr_zero(Size), Cap));
      }
      return R;
    }
    if (auto *Op = dyn_cast<Operator>(V)) {
      switch (Op->getOpcode()) {
      case Instruction::AddrSpaceCast:  // 通用地址空间中共享/全局窗口的基址对齐，转换保持对齐
      case Instruction::BitCast:
      case Instruction::PtrToInt:
      case Instruction::IntToPtr:
      case Instruction::ZExt:
      case Instruction::SExt:
        return get(Op->getOperand(0), D);
      case Instruction::Trunc:
        return std::min(get(Op->getOperand(0), D), V->getType()->getScalarSizeInBits());
      case Instruction::And:
        return std::max(get(Op->getOperand(0), D), get(Op->getOperand(1), D));
      case Instruction::Or:
      case Instruction::Xor:
      case Instruction::Add:
      case Instruction::Sub:
        return std::min(get(Op->getOperand(0), D), get(Op->getOperand(1), D));
      case Instruction::Mul:
        return std::min(get(Op->getOperand(0), D) + get(Op->getOperand(1), D), Cap);
      case Instruction::Shl:
        if (auto *C = dyn_cast<ConstantInt>(Op->getOperand(1)))
          return std::min<unsigned>(get(Op->getOperand(0), D) + C->getZExtValue(), Cap);
        return get(Op->getOperand(0), D);
      case Instruction::LShr:
      case Instruction::AShr:
        if (auto *C = dyn_cast<ConstantInt>(Op->getOperand(1))) {
          unsigned T = get(Op->getOperand(0), D), S = C->getZExtValue();
          return std::max(T > S ? T - S : 0u, known(V));
        }
        return known(V);
      case Instruction::Select:
        return std::min(get(Op->getOperand(1), D), get(Op->getOperand(2), D));
      case Instruction::PHI: {
        unsigned R = Cap;
        for (const Value *In : cast<PHINode>(Op)->incoming_values())
          R = std::min(R, get(In, D));
        return R;
      }
      default:
        break;
      }
    }
    return known(V);
  }
};

struct DeepAlignPass : PassInfoMixin<DeepAlignPass> {
  PreservedAnalyses run(Function &F, FunctionAnalysisManager &) {
    TrailingZeros TZ(F.getDataLayout());
    unsigned Raised = 0, Limit = Log2(Align(MaxAlign));
    auto Improve = [&](Value *Ptr, Align Old, auto Set) {
      Align New(uint64_t(1) << std::min(TZ.get(Ptr), Limit));
      if (New > Old) {
        Set(New);
        ++Raised;
      }
    };
    for (Instruction &I : instructions(F)) {
      if (auto *LI = dyn_cast<LoadInst>(&I))
        Improve(LI->getPointerOperand(), LI->getAlign(), [&](Align A) { LI->setAlignment(A); });
      else if (auto *SI = dyn_cast<StoreInst>(&I))
        Improve(SI->getPointerOperand(), SI->getAlign(), [&](Align A) { SI->setAlignment(A); });
    }
    if (Verbose && Raised)
      errs() << "fa-deep-align: raised " << Raised << " accesses in " << F.getName() << "\n";
    if (!Raised)
      return PreservedAnalyses::all();
    PreservedAnalyses PA;
    PA.preserveSet<CFGAnalyses>();
    return PA;
  }
};

// ---------------------------------------------------------------- fa-flatten-gep
struct FlattenGEPPass : PassInfoMixin<FlattenGEPPass> {
  struct Parts {
    Value *Root = nullptr, *Var = nullptr;  // 地址 = Root + Var（i64，可为空）+ Const（字节）
    int64_t Const = 0;
    unsigned Depth = 0;                     // 原来的 GEP 层数
  };

  PreservedAnalyses run(Function &F, FunctionAnalysisManager &) {
    const DataLayout &DL = F.getDataLayout();
    DenseMap<Value *, Parts> Memo;
    // (Root, Var, 基本块) -> gep i8 Root, Var：插在该块中第一个使用它的访存之前，因此支配块内后续的访存
    DenseMap<std::tuple<Value *, Value *, BasicBlock *>, Value *> Rows;
    Type *I64 = Type::getInt64Ty(F.getContext()), *I8 = Type::getInt8Ty(F.getContext());

    // GEP 指令链分解（在各 GEP 之后插入偏移计算，保证支配关系）
    std::function<Parts(Value *)> Decompose = [&](Value *V) -> Parts {
      auto *G = dyn_cast<GetElementPtrInst>(V);
      if (!G)
        return {V, nullptr, 0, 0};
      if (auto It = Memo.find(V); It != Memo.end())
        return It->second;
      Parts P = Decompose(G->getPointerOperand());
      APInt Off(64, 0);
      if (G->accumulateConstantOffset(DL, Off)) {
        P.Const += Off.getSExtValue();
      } else {
        IRBuilder<> B(G->getNextNode());
        Value *O = emitGEPOffset(&B, DL, G);
        if (O->getType() != I64)
          O = B.CreateSExtOrTrunc(O, I64);
        P.Var = P.Var ? B.CreateAdd(P.Var, O, "fa.off") : O;
      }
      ++P.Depth;
      return Memo[V] = P;
    };

    unsigned Rewritten = 0;
    for (Instruction &I : instructions(F)) {
      Value *Ptr = getLoadStorePointerOperand(&I);
      if (!Ptr || Ptr->getType()->getPointerAddressSpace() != GLOBAL_AS || !isa<GetElementPtrInst>(Ptr))
        continue;
      Parts P = Decompose(Ptr);
      if (P.Depth < 3)
        continue;
      IRBuilder<> B(&I);
      Value *Row = P.Root;
      if (P.Var) {
        Value *&R = Rows[{P.Root, P.Var, I.getParent()}];
        if (!R)
          R = B.CreateGEP(I8, P.Root, P.Var, "fa.row");
        Row = R;
      }
      Value *New = P.Const ? B.CreateGEP(I8, Row, ConstantInt::get(I64, P.Const), "fa.addr") : Row;
      if (auto *LI = dyn_cast<LoadInst>(&I))
        LI->setOperand(0, New);
      else
        cast<StoreInst>(&I)->setOperand(1, New);
      ++Rewritten;
    }
    if (Verbose && Rewritten)
      errs() << "fa-flatten-gep: " << Rewritten << " global accesses in " << F.getName() << "\n";
    if (!Rewritten)
      return PreservedAnalyses::all();
    PreservedAnalyses PA;
    PA.preserveSet<CFGAnalyses>();
    return PA;
  }
};

// ---------------------------------------------------------------- fa-mask-select
static cl::opt<unsigned> MaskMinSelects("fa-mask-min-selects", cl::init(4),
                                        cl::desc("fa-mask-select: minimum number of masked values in a block"));

struct MaskSelectPass : PassInfoMixin<MaskSelectPass> {
  // Pre: br c, Mask, Join（或反向）；Mask: 无副作用指令 + br Join；Join 的前驱恰好是 Pre 与 Mask，
  // 每个 phi 为 [V, Pre], [select(C, V, K) 或 select(C, K, V), Mask]，K 为常量。
  static bool matches(BasicBlock &Mask, unsigned &N) {
    BasicBlock *Pre = Mask.getSinglePredecessor();
    auto *BI = Pre ? dyn_cast<BranchInst>(Pre->getTerminator()) : nullptr;
    auto *MBr = dyn_cast<BranchInst>(Mask.getTerminator());
    if (!BI || !BI->isConditional() || !MBr || MBr->isConditional())
      return false;
    BasicBlock *Join = MBr->getSuccessor(0);
    if (!llvm::is_contained(BI->successors(), Join) || !llvm::is_contained(BI->successors(), &Mask) ||
        Join == &Mask || Join->hasNPredecessorsOrMore(3))
      return false;
    for (Instruction &I : Mask)
      if (&I != MBr && (isa<PHINode>(I) || I.mayHaveSideEffects() || I.mayReadFromMemory() ||
                        !isSafeToSpeculativelyExecute(&I)))
        return false;
    N = 0;
    for (PHINode &P : Join->phis()) {
      Value *V = P.getIncomingValueForBlock(Pre);
      auto *S = dyn_cast<SelectInst>(P.getIncomingValueForBlock(&Mask));
      if (!S || S->getParent() != &Mask ||
          !((S->getTrueValue() == V && isa<Constant>(S->getFalseValue())) ||
            (S->getFalseValue() == V && isa<Constant>(S->getTrueValue()))))
        return false;
      ++N;
    }
    return N >= MaskMinSelects;
  }

  PreservedAnalyses run(Function &F, FunctionAnalysisManager &) {
    SmallVector<BasicBlock *, 8> Blocks;
    unsigned N, Total = 0;
    for (BasicBlock &BB : F)
      if (matches(BB, N))
        Blocks.push_back(&BB), Total += N;
    for (BasicBlock *Mask : Blocks) {
      BasicBlock *Pre = Mask->getSinglePredecessor(), *Join = Mask->getTerminator()->getSuccessor(0);
      auto *BI = cast<BranchInst>(Pre->getTerminator());
      // 遮蔽块的指令全部提前到分支之前（都可以推测执行）
      for (Instruction &I : make_early_inc_range(*Mask))
        if (!I.isTerminator())
          I.moveBefore(BI);
      IRBuilder<> B(BI);
      Value *Cond = BI->getCondition();
      Value *ToMask = BI->getSuccessor(0) == Mask ? Cond : B.CreateNot(Cond, "fa.tomask");
      Value *True = B.getTrue(), *False = B.getFalse();
      SmallVector<SelectInst *, 32> Old;
      for (PHINode &P : make_early_inc_range(Join->phis())) {
        Value *V = P.getIncomingValueForBlock(Pre);
        auto *S = cast<SelectInst>(P.getIncomingValueForBlock(Mask));
        Value *C = S->getCondition(), *New;
        if (S->getTrueValue() == V)  // 保留 V 当 (不遮蔽 || C)
          New = B.CreateSelect(B.CreateSelect(ToMask, C, True, "fa.keep"), V, S->getFalseValue(), P.getName());
        else                         // 取常量当 (遮蔽 && C)
          New = B.CreateSelect(B.CreateSelect(ToMask, C, False, "fa.hit"), S->getTrueValue(), V, P.getName());
        P.replaceAllUsesWith(New);
        P.eraseFromParent();
        Old.push_back(S);
      }
      for (SelectInst *S : Old)
        if (S->use_empty())
          S->eraseFromParent();
      BranchInst::Create(Join, BI->getIterator());
      BI->eraseFromParent();
      Mask->eraseFromParent();  // 只剩 br Join，且不再是任何块的前驱
    }
    if (Verbose && !Blocks.empty())
      errs() << "fa-mask-select: " << Blocks.size() << " blocks, " << Total << " values in " << F.getName() << "\n";
    return Blocks.empty() ? PreservedAnalyses::all() : PreservedAnalyses::none();
  }
};

// ---------------------------------------------------------------- fa-phi-sink
struct PhiSinkPass : PassInfoMixin<PhiSinkPass> {
  // 可以下沉的运算：常量右操作数的二元运算，或类型转换；全部入边使用同一种运算（同一常量）
  static bool sameOp(const Instruction *A, const Instruction *B) {
    if (A->getOpcode() != B->getOpcode() || A->getOperand(0)->getType() != B->getOperand(0)->getType())
      return false;
    return isa<CastInst>(A) || A->getOperand(1) == B->getOperand(1);
  }
  static bool sinkable(const Instruction *I) {
    if (isa<CastInst>(I))
      return isa<TruncInst, ZExtInst, SExtInst, BitCastInst>(I);
    if (!isa<BinaryOperator>(I) || !isa<Constant>(I->getOperand(1)))
      return false;
    switch (I->getOpcode()) {
    case Instruction::And: case Instruction::Or: case Instruction::Xor:
    case Instruction::LShr: case Instruction::AShr: case Instruction::Shl:
      return true;
    default:
      return false;
    }
  }

  PreservedAnalyses run(Function &F, FunctionAnalysisManager &) {
    const DataLayout &DL = F.getDataLayout();
    unsigned Sunk = 0;
    for (bool Again = true; Again;) {  // 下沉后外层汇合处可能出现新的同类 phi
      Again = false;
      for (BasicBlock &BB : F) {
        std::map<std::vector<std::pair<BasicBlock *, Value *>>, PHINode *> Shared;  // 相同入边的新 phi 共用
        SmallVector<PHINode *, 16> Phis;
        for (PHINode &P : BB.phis())
          Phis.push_back(&P);
        for (PHINode *P : Phis) {
          Instruction *T = nullptr;
          bool Ok = true;
          for (Value *V : P->incoming_values()) {
            if (auto *I = dyn_cast<Instruction>(V)) {
              Ok &= sinkable(I) && I->hasOneUse() && (!T || sameOp(I, T));
              T = T ? T : I;
            } else {
              Ok &= isa<Constant>(V);
            }
          }
          if (!Ok || !T)
            continue;
          Type *XTy = T->getOperand(0)->getType();
          Constant *Zero = Constant::getNullValue(XTy);
          Constant *AtZero = isa<CastInst>(T)
              ? ConstantFoldCastOperand(T->getOpcode(), Zero, T->getType(), DL)
              : ConstantFoldBinaryOpOperands(T->getOpcode(), Zero, cast<Constant>(T->getOperand(1)), DL);
          std::vector<std::pair<BasicBlock *, Value *>> In;
          for (unsigned K = 0; K < P->getNumIncomingValues() && Ok; ++K) {
            Value *V = P->getIncomingValue(K);
            if (isa<Instruction>(V))
              In.push_back({P->getIncomingBlock(K), cast<Instruction>(V)->getOperand(0)});
            else if (V == AtZero)
              In.push_back({P->getIncomingBlock(K), Zero});
            else
              Ok = false;
          }
          if (!Ok)
            continue;
          PHINode *&Q = Shared[In];
          if (!Q) {
            Q = PHINode::Create(XTy, In.size(), P->getName() + ".whole", BB.begin());
            for (auto &[Block, V] : In)
              Q->addIncoming(V, Block);
          }
          Instruction *R = T->clone();
          R->setOperand(0, Q);
          R->insertBefore(&*BB.getFirstInsertionPt());
          R->takeName(P);
          SmallVector<Instruction *, 4> Ops;
          for (Value *V : P->incoming_values())
            if (auto *I = dyn_cast<Instruction>(V))
              Ops.push_back(I);
          P->replaceAllUsesWith(R);
          P->eraseFromParent();
          for (Instruction *I : Ops)
            if (I->use_empty())
              I->eraseFromParent();
          ++Sunk;
          Again = true;
        }
      }
    }
    if (Verbose && Sunk)
      errs() << "fa-phi-sink: " << Sunk << " phis in " << F.getName() << "\n";
    return Sunk ? PreservedAnalyses::none() : PreservedAnalyses::all();
  }
};

// ---------------------------------------------------------------- fa-merge-guards
struct MergeGuardsPass : PassInfoMixin<MergeGuardsPass> {
  PreservedAnalyses run(Function &F, FunctionAnalysisManager &) {
    unsigned Merged = 0;
    for (bool Again = true; Again;) {
      Again = false;
      for (BasicBlock &Inner : F) {
        // Inner：只有 br c2, L, J（或反向），唯一前驱 Outer：br c1, Inner, J（或反向）
        auto *IB = dyn_cast<BranchInst>(Inner.getTerminator());
        BasicBlock *Outer = Inner.getSinglePredecessor();
        auto *OB = Outer ? dyn_cast<BranchInst>(Outer->getTerminator()) : nullptr;
        if (!IB || !IB->isConditional() || &Inner.front() != IB || !OB || !OB->isConditional() || Outer == &Inner)
          continue;
        unsigned InnerIdx = OB->getSuccessor(0) == &Inner ? 0 : 1;
        BasicBlock *J = OB->getSuccessor(1 - InnerIdx);
        if (OB->getSuccessor(InnerIdx) != &Inner || J == &Inner)
          continue;
        unsigned JIdx = IB->getSuccessor(0) == J ? 0 : IB->getSuccessor(1) == J ? 1 : 2;
        if (JIdx == 2)
          continue;
        BasicBlock *L = IB->getSuccessor(1 - JIdx);
        if (L == J || L == &Inner || L == Outer)
          continue;
        bool Same = true;
        for (PHINode &P : J->phis())
          Same &= P.getIncomingValueForBlock(Outer) == P.getIncomingValueForBlock(&Inner);
        if (!Same)
          continue;
        IRBuilder<> B(OB);
        Value *C1 = OB->getCondition(), *C2 = IB->getCondition();
        Value *ToInner = InnerIdx == 0 ? C1 : B.CreateNot(C1, "fa.in");
        Value *ToL = JIdx == 1 ? C2 : B.CreateNot(C2, "fa.in");
        Value *Both = B.CreateSelect(ToInner, ToL, B.getFalse(), "fa.guard");
        for (PHINode &P : J->phis())
          P.removeIncomingValue(&Inner, /*DeletePHIIfEmpty=*/false);
        for (PHINode &P : L->phis())
          P.replaceIncomingBlockWith(&Inner, Outer);
        BranchInst::Create(L, J, Both, OB->getIterator());
        OB->eraseFromParent();
        Inner.eraseFromParent();  // 没有其他前驱，也不再是任何块的后继
        ++Merged;
        Again = true;
        break;  // 迭代器失效，重新扫描
      }
    }
    if (Verbose && Merged)
      errs() << "fa-merge-guards: " << Merged << " in " << F.getName() << "\n";
    if (!Merged)
      return PreservedAnalyses::all();
    return PreservedAnalyses::none();
  }
};

// ---------------------------------------------------------------- fa-if-convert
static cl::opt<unsigned> IfCvtMaxInsts("fa-ifcvt-max-insts", cl::init(160),
                                       cl::desc("fa-if-convert: largest block (instructions) to speculate"));

struct IfConvertPass : PassInfoMixin<IfConvertPass> {
  // Pre: br c, Then, Join（或反向）；Then: 唯一前驱 Pre，无 phi，全部可推测执行、不访问内存，br Join
  static BasicBlock *candidate(BasicBlock &Then) {
    BasicBlock *Pre = Then.getSinglePredecessor();
    auto *BI = Pre ? dyn_cast<BranchInst>(Pre->getTerminator()) : nullptr;
    auto *TBr = dyn_cast<BranchInst>(Then.getTerminator());
    if (!BI || !BI->isConditional() || !TBr || TBr->isConditional() || Pre == &Then)
      return nullptr;
    BasicBlock *Join = TBr->getSuccessor(0);
    if (Join == &Then || Join == Pre || !is_contained(BI->successors(), Join) || !is_contained(BI->successors(), &Then))
      return nullptr;
    if (Then.size() - 1 > IfCvtMaxInsts)
      return nullptr;
    for (Instruction &I : Then)
      if (&I != TBr && (isa<PHINode>(I) || I.mayHaveSideEffects() || I.mayReadFromMemory() ||
                        !isSafeToSpeculativelyExecute(&I)))
        return nullptr;
    return Pre;
  }

  PreservedAnalyses run(Function &F, FunctionAnalysisManager &) {
    unsigned Folded = 0, Phis = 0;
    for (bool Again = true; Again;) {
      Again = false;
      if (Folded)  // 转换后留下的直线块合并起来（外层的块因此可能成为候选）
        for (BasicBlock &BB : make_early_inc_range(F))
          MergeBlockIntoPredecessor(&BB);
      for (BasicBlock &Then : F) {
        BasicBlock *Pre = candidate(Then);
        if (!Pre)
          continue;
        BasicBlock *Join = Then.getTerminator()->getSuccessor(0);
        auto *BI = cast<BranchInst>(Pre->getTerminator());
        for (Instruction &I : make_early_inc_range(Then))
          if (!I.isTerminator())
            I.moveBefore(BI);
        IRBuilder<> B(BI);
        Value *ToThen = BI->getSuccessor(0) == &Then ? BI->getCondition() : B.CreateNot(BI->getCondition(), "fa.then");
        for (PHINode &P : Join->phis()) {  // [V, Pre], [W, Then] → [select(ToThen, W, V), Pre]；其他前驱不变
          Value *V = P.getIncomingValueForBlock(Pre), *W = P.getIncomingValueForBlock(&Then);
          P.setIncomingValueForBlock(Pre, V == W ? V : B.CreateSelect(ToThen, W, V, P.getName() + ".sel"));
          P.removeIncomingValue(&Then, /*DeletePHIIfEmpty=*/false);
          ++Phis;
        }
        BranchInst::Create(Join, BI->getIterator());
        BI->eraseFromParent();
        Then.eraseFromParent();
        if (Join->getSinglePredecessor() == Pre)  // 直线：合并（单入口 phi 一并消去），外层才能成为候选
          MergeBlockIntoPredecessor(Join);
        ++Folded;
        Again = true;
        break;
      }
    }
    if (Verbose && Folded)
      errs() << "fa-if-convert: " << Folded << " blocks, " << Phis << " phis in " << F.getName() << "\n";
    return Folded ? PreservedAnalyses::none() : PreservedAnalyses::all();
  }
};

} // namespace

extern "C" LLVM_ATTRIBUTE_WEAK PassPluginLibraryInfo llvmGetPassPluginInfo() {
  return {LLVM_PLUGIN_API_VERSION, "FAPasses", "0.1", [](PassBuilder &PB) {
            PB.registerPipelineParsingCallback(
                [](StringRef Name, FunctionPassManager &FPM, ArrayRef<PassBuilder::PipelineElement>) {
                  if (Name == "fa-param-global") {
                    FPM.addPass(ParamGlobalPass());
                    return true;
                  }
                  if (Name == "fa-deep-align") {
                    FPM.addPass(DeepAlignPass());
                    return true;
                  }
                  if (Name == "fa-flatten-gep") {
                    FPM.addPass(FlattenGEPPass());
                    return true;
                  }
                  if (Name == "fa-mask-select") {
                    FPM.addPass(MaskSelectPass());
                    return true;
                  }
                  if (Name == "fa-phi-sink") {
                    FPM.addPass(PhiSinkPass());
                    return true;
                  }
                  if (Name == "fa-merge-guards") {
                    FPM.addPass(MergeGuardsPass());
                    return true;
                  }
                  if (Name == "fa-if-convert") {
                    FPM.addPass(IfConvertPass());
                    return true;
                  }
                  return false;
                });
            PB.registerPipelineParsingCallback(
                [](StringRef Name, ModulePassManager &MPM, ArrayRef<PassBuilder::PipelineElement>) {
                  if (Name == "fa-smem-align") {
                    MPM.addPass(SmemAlignPass());
                    return true;
                  }
                  return false;
                });
          }};
}
