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
//   fa-smem-remat    循环外计算、循环内使用的共享内存地址（ptr addrspace(3)；不用 short-ptr 时是 64 位）整个循环都
//                    占两个寄存器。bwd32 的 causal 内核有 87 个这样的地址，已在 255 个寄存器的上限，ptxas 因此溢出
//                    （83 条溢出指令，nvcc 29）。把地址的 64 位部分（GEP、整数扩展、i64 整数运算，最多
//                    --fa-remat-max-chain 条）复制到每个使用它的基本块，循环外只留下 32 位输入；指针仍是 64 位。
//                    放在流水线最后（之后的 pass 会把它们重新提出循环）。
//   fa-offset-remat  blockIdx × stride 的全局地址在晚使用块重新计算，缩短整数偏移的存活区间。
//                    可按函数名、blockIdx 轴和 byval 参数字段偏移限制；仅重读 readonly/nocapture 的私有参数。
//                    显式实验 pass：放在 default<O3> 之后，避免后续 LICM/CSE 重新提前或合并。
//   fa-mma-order     连续的 BF16 同步 MMA/结果提取组按 SSA 依赖重新排序；不跨访存、barrier 或分支。
//                    仅改变独立累加器的输入调度优先级，最终 SASS 仍由 ptxas 决定；默认流水线不启用。
//   fa-smem-narrow   trunc(ptrtoint(共享内存指针) to i64) to i32（CuTe 给 ldmatrix、cp.async 的 32 位共享内存地址，
//                    __cvta_generic_to_shared）只用到低 32 位：地址链（GEP、整数扩展、加减乘、常量左移、位运算）改为
//                    32 位计算。低 32 位只取决于输入的低 32 位，结果逐位相同；访存用的 64 位指针不变。LLVM 先用 64 位
//                    算出地址再截断，ptxas 把这些与参数相关的 64 位运算放到 uniform datapath：fwd192 的循环前多出约
//                    200 条 U* 指令（nvcc 用 32 位寄存器计算共享内存地址）。
//   fa-nneg-sext     zext nneg X → sext X（nneg 保证 X ≥ 0，两者相同；X < 0 时 zext nneg 是毒值，sext 是它的细化）。
//                    instcombine 把 sext(add nsw X, C)（结果非负）改成 zext nneg；llc 为 NVPTX 运行的
//                    SeparateConstOffsetFromGEP 只在 add 带 nuw 时才把常量从 zext 中分离出来，常量因此留在下标里，
//                    每个地址各占一个寄存器，不能写成 [base+立即数]。bwd192 的 P/dS 共享内存存储：循环中存储的基址
//                    寄存器 21 → 8（nvcc 7），溢出 308 → 272 字节。放在流水线最后（instcombine 会改回去）。
//
// 编辑 default<O3>（fa-option-agent 的流水线选择用）：
//   --fa-skip=P,...         跳过默认流水线中的这些 pass（--fa-optimizer-last 插入的部分不跳过）
//   --fa-pipeline-start=T   在 PipelineStart 扩展点插入模块流水线 T（可以使用本插件的 pass）
//   --fa-optimizer-last=T   在 OptimizerLast 扩展点插入模块流水线 T
//                    opt 自己的 --passes-ep-* 在加载插件之前解析，不认识插件的 pass；--vectorize-slp=false 关闭
//                    所有位置的 SLP（包括显式加入的）。例：把 SLP 移到最后（pipeline-experiment 的 lsv+slp）：
//                    --fa-skip=slp-vectorizer --fa-optimizer-last='function(load-store-vectorizer,slp-vectorizer)'
//                    其他 flag（--inline-threshold 等）照常作用于默认流水线。
//
// 构建：./build.sh；使用：opt -load-pass-plugin=./libFAPasses.so -passes='fa-smem-align,...'
// （本插件的选项必须写在 -load-pass-plugin 之后）
#include <map>
#include <cctype>
#include <vector>

#include "llvm/ADT/DenseMap.h"
#include "llvm/ADT/MapVector.h"
#include "llvm/ADT/SmallPtrSet.h"
#include "llvm/Analysis/ConstantFolding.h"
#include "llvm/Analysis/ValueTracking.h"
#include "llvm/IR/Constants.h"
#include "llvm/IR/GetElementPtrTypeIterator.h"
#include "llvm/IR/IRBuilder.h"
#include "llvm/IR/InlineAsm.h"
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
#include "llvm/Analysis/LoopInfo.h"
#include "llvm/Analysis/ScalarEvolution.h"
#include "llvm/Transforms/Utils/BasicBlockUtils.h"
#include "llvm/Transforms/Utils/Local.h"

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

// ---------------------------------------------------------------- fa-smem-remat
static cl::opt<unsigned> RematMaxChain("fa-remat-max-chain", cl::init(8),
                                       cl::desc("fa-smem-remat: most 64-bit instructions recomputed per address"));

struct SmemRematPass : PassInfoMixin<SmemRematPass> {
  static bool wide(const Value *V) {
    return V->getType()->isPointerTy() || V->getType()->getScalarSizeInBits() > 32;
  }
  // 地址的 64 位部分：GEP、整数扩展、可推测执行的 i64 整数运算；输入（常量、参数、32 位值）不复制
  static bool clonable(Instruction *I, unsigned &Size, SmallPtrSetImpl<Instruction *> &Seen) {
    if (!Seen.insert(I).second)
      return true;
    if (!isa<GetElementPtrInst, ZExtInst, SExtInst, BinaryOperator>(I) || !isSafeToSpeculativelyExecute(I) ||
        ++Size > RematMaxChain)
      return false;
    for (Value *Op : I->operands())
      if (auto *OI = dyn_cast<Instruction>(Op); OI && wide(OI) && !clonable(OI, Size, Seen))
        return false;
    return true;
  }

  DenseMap<std::pair<Value *, BasicBlock *>, Value *> Copies;  // (原值, 块) → 块中的复制品
  DenseMap<BasicBlock *, Instruction *> Anchor;               // 复制品插在块的原第一条指令之前（按创建顺序）
  unsigned Clones = 0;

  Value *materialize(Value *X, BasicBlock *BB) {
    auto *I = dyn_cast<Instruction>(X);
    if (!I || !wide(I))
      return X;
    if (auto It = Copies.find({X, BB}); It != Copies.end())
      return It->second;
    Instruction *At = Anchor.try_emplace(BB, &*BB->getFirstInsertionPt()).first->second;
    Instruction *C = I->clone();
    for (unsigned K = 0; K < C->getNumOperands(); ++K)  // 递归会插入 Copies，不能先持有其中的引用
      C->setOperand(K, materialize(C->getOperand(K), BB));
    C->insertBefore(At);
    C->setName(I->getName() + ".remat");
    ++Clones;
    return Copies[{X, BB}] = C;
  }

  PreservedAnalyses run(Function &F, FunctionAnalysisManager &AM) {
    auto &LI = AM.getResult<LoopAnalysis>(F);
    Copies.clear();
    Anchor.clear();
    Clones = 0;
    SmallVector<Instruction *, 64> Addrs;
    for (Instruction &I : instructions(F)) {
      auto *PT = dyn_cast<PointerType>(I.getType());
      if (!PT || PT->getAddressSpace() != SHARED_AS || !isa<GetElementPtrInst>(I))
        continue;
      bool UsedInLoop = false;  // 某个循环含有使用、但不含定义
      for (User *U : I.users())
        for (Loop *L = LI.getLoopFor(cast<Instruction>(U)->getParent()); L && !UsedInLoop; L = L->getParentLoop())
          UsedInLoop = !L->contains(I.getParent());
      unsigned Size = 0;
      SmallPtrSet<Instruction *, 16> Seen;
      if (UsedInLoop && clonable(&I, Size, Seen))
        Addrs.push_back(&I);
    }
    for (Instruction *V : Addrs) {
      SmallVector<Use *, 16> Uses;
      for (Use &U : V->uses())
        Uses.push_back(&U);
      for (Use *U : Uses) {  // 同一块中的使用不变；phi 的使用在对应的前驱块中
        auto *UI = cast<Instruction>(U->getUser());
        BasicBlock *BB = isa<PHINode>(UI) ? cast<PHINode>(UI)->getIncomingBlock(*U) : UI->getParent();
        if (BB != V->getParent())
          U->set(materialize(V, BB));
      }
    }
    // 删除不再使用的原地址；一个地址可能是另一个的输入，会随之删除，所以用 WeakTrackingVH
    SmallVector<WeakTrackingVH, 64> Dead;
    for (Instruction *V : Addrs)
      if (V->use_empty())
        Dead.push_back(V);
    unsigned NumDead = Dead.size();
    RecursivelyDeleteTriviallyDeadInstructionsPermissive(Dead);
    if (Verbose && Clones)
      errs() << "fa-smem-remat: " << Addrs.size() << " addresses (" << NumDead << " now dead), " << Clones
             << " instructions recomputed in " << F.getName() << "\n";
    if (!Clones)
      return PreservedAnalyses::all();
    PreservedAnalyses PA;
    PA.preserveSet<CFGAnalyses>();
    return PA;
  }
};

// ---------------------------------------------------------------- fa-offset-remat
// fa-offset-remat：把 blockIdx × byval stride 的地址链复制到晚使用的基本块。
// 仅复制无副作用整数/指针运算；可选重读 readonly byval 的私有参数，绝不复制全局/共享加载。
static cl::opt<std::string> OffsetRematFilter("fa-offset-remat-function", cl::init(""),
    cl::desc("fa-offset-remat: only kernel names containing this substring"));
static cl::opt<unsigned> OffsetRematMax("fa-offset-remat-max-chain", cl::init(16),
    cl::desc("fa-offset-remat: maximum cloned instructions per address"));
static cl::opt<bool> OffsetRematReload("fa-offset-remat-reload-params", cl::init(true),
    cl::desc("fa-offset-remat: also clone readonly byval stride loads"));
static cl::opt<std::string> OffsetRematAxis("fa-offset-remat-axis", cl::init("all"),
    cl::desc("fa-offset-remat: block index axis (all, x, y or z)"));
static cl::list<unsigned> OffsetRematFields("fa-offset-remat-fields", cl::CommaSeparated,
    cl::desc("fa-offset-remat: byval stride byte offsets (empty: any field)"));

struct OffsetRematPass : PassInfoMixin<OffsetRematPass> {
  static Argument *parameter(LoadInst *L) {
    if (!L || !L->isSimple() || !L->getType()->isIntegerTy())
      return nullptr;
    auto *A = dyn_cast<Argument>(getUnderlyingObject(L->getPointerOperand()));
    return A && A->hasByValAttr() && A->onlyReadsMemory() && A->hasAttribute(Attribute::NoCapture) ? A : nullptr;
  }
  static bool blockIndex(Value *V) {
    if (auto *C = dyn_cast<CastInst>(V))
      return blockIndex(C->getOperand(0));
    auto *C = dyn_cast<CallInst>(V);
    Function *Fn = C ? C->getCalledFunction() : nullptr;
    return Fn && Fn->getName().starts_with("llvm.nvvm.read.ptx.sreg.ctaid.") &&
        (OffsetRematAxis == "all" || Fn->getName().ends_with("." + OffsetRematAxis.getValue()));
  }
  static bool stride(Value *V) {
    if (auto *C = dyn_cast<CastInst>(V))
      return stride(C->getOperand(0));
    auto *L = dyn_cast<LoadInst>(V);
    if (!parameter(L))
      return false;
    if (OffsetRematFields.empty())
      return true;
    int64_t Offset = 0;
    Value *Base = GetPointerBaseWithConstantOffset(L->getPointerOperand(), Offset, L->getModule()->getDataLayout());
    return Base == parameter(L) && Offset >= 0 && llvm::is_contained(OffsetRematFields, static_cast<uint64_t>(Offset));
  }
  static bool product(Instruction *I) {
    auto *B = dyn_cast<BinaryOperator>(I);
    return B && B->getOpcode() == Instruction::Mul && B->getType()->isIntegerTy() &&
        ((blockIndex(B->getOperand(0)) && stride(B->getOperand(1))) ||
         (blockIndex(B->getOperand(1)) && stride(B->getOperand(0))));
  }
  static bool arithmetic(Instruction *I) {
    return (isa<GetElementPtrInst, CastInst>(I) ||
            (isa<BinaryOperator>(I) && I->getType()->isIntegerTy())) &&
           isSafeToSpeculativelyExecute(I);
  }
  // 是否依赖目标乘积：phi、加载和调用是边界，不沿未知内存或循环递归。
  static bool depends(Value *V, DenseMap<Value *, bool> &Memo) {
    if (auto It = Memo.find(V); It != Memo.end())
      return It->second;
    auto *I = dyn_cast<Instruction>(V);
    if (!I)
      return Memo[V] = false;
    if (product(I))
      return Memo[V] = true;
    if (!arithmetic(I))
      return Memo[V] = false;
    bool Found = false;
    for (Value *Op : I->operands())
      Found |= depends(Op, Memo);
    return Memo[V] = Found;
  }
  static void collect(Value *V, DenseMap<Value *, bool> &Memo,
                      SmallPtrSetImpl<Instruction *> &Work, bool Operand = false) {
    auto *I = dyn_cast<Instruction>(V);
    if (!I || Work.contains(I))
      return;
    if (depends(V, Memo)) {
      Work.insert(I);
      for (Value *Op : I->operands())
        collect(Op, Memo, Work, product(I));
    } else if (Operand && isa<CastInst>(I)) {
      Work.insert(I);
      collect(I->getOperand(0), Memo, Work, true);
    } else if (Operand && OffsetRematReload && parameter(dyn_cast<LoadInst>(I))) {
      Work.insert(I);
      // 参数地址不需要复制：GEP 只用不可变参数和常量，不占通用寄存器。
    }
  }
  static Value *clone(Value *V, Instruction *At, const SmallPtrSetImpl<Instruction *> &Work,
                      DenseMap<Value *, Value *> &Copies) {
    auto *I = dyn_cast<Instruction>(V);
    if (!I || !Work.contains(I))
      return V;
    if (auto It = Copies.find(V); It != Copies.end())
      return It->second;
    auto *C = I->clone();
    for (unsigned K = 0; K < C->getNumOperands(); ++K)
      C->setOperand(K, clone(C->getOperand(K), At, Work, Copies));
    C->insertBefore(At);
    C->setName(I->getName() + ".offset.remat");
    return Copies[V] = C;
  }
  PreservedAnalyses run(Function &F, FunctionAnalysisManager &) {
    if (OffsetRematAxis != "all" && OffsetRematAxis != "x" && OffsetRematAxis != "y" && OffsetRematAxis != "z")
      report_fatal_error("--fa-offset-remat-axis must be all, x, y or z", false);
    if (!isKernel(F) || (!OffsetRematFilter.empty() && !F.getName().contains(OffsetRematFilter.getValue())))
      return PreservedAnalyses::all();
    DenseMap<Value *, bool> Memo;
    SmallVector<GetElementPtrInst *, 32> Roots;
    for (Instruction &I : instructions(F))
      if (auto *G = dyn_cast<GetElementPtrInst>(&I); G && G->getAddressSpace() == GLOBAL_AS && depends(G, Memo))
        Roots.push_back(G);
    unsigned Changed = 0, Cloned = 0;
    // 从下游地址开始，避免新复制品成为后续根的原始使用。
    for (auto *G : llvm::reverse(Roots)) {
      SmallPtrSet<Instruction *, 32> Work;
      collect(G, Memo, Work);
      if (Work.size() > OffsetRematMax)
        continue;
      MapVector<BasicBlock *, SmallVector<Use *, 8>> Uses; // 按 IR 使用顺序处理，保证独立构建可复现。
      for (Use &U : G->uses()) {
        auto *UI = dyn_cast<Instruction>(U.getUser());
        if (!UI)
          continue;
        BasicBlock *BB = isa<PHINode>(UI) ? cast<PHINode>(UI)->getIncomingBlock(U) : UI->getParent();
        if (BB != G->getParent())
          Uses[BB].push_back(&U);
      }
      for (auto &Item : Uses) {
        Instruction *At = Item.first->getTerminator();
        for (Use *U : Item.second)
          if (auto *UI = cast<Instruction>(U->getUser()); !isa<PHINode>(UI) && UI->comesBefore(At))
            At = UI;
        DenseMap<Value *, Value *> Copies;
        Value *New = clone(G, At, Work, Copies);
        for (Use *U : Item.second)
          U->set(New);
        ++Changed;
        Cloned += Copies.size();
      }
    }
    if (Verbose)
      errs() << "fa-offset-remat: " << Changed << " address uses, " << Cloned << " clones in " << F.getName() << "\n";
    if (!Changed)
      return PreservedAnalyses::all();
    // 只清理本次改写留下的死地址，避免顺带改变未命中函数的代码形状。
    SmallVector<WeakTrackingVH, 32> Dead;
    for (auto *G : Roots)
      if (G->use_empty())
        Dead.push_back(G);
    RecursivelyDeleteTriviallyDeadInstructionsPermissive(Dead);
    PreservedAnalyses PA;
    PA.preserveSet<CFGAnalyses>();
    return PA;
  }
};

// ---------------------------------------------------------------- fa-smem-narrow
struct SmemNarrowPass : PassInfoMixin<SmemNarrowPass> {
  DenseMap<Value *, Value *> Narrow;  // i64 值或共享内存指针 → 它的低 32 位
  Function *Fn = nullptr;
  unsigned Created = 0;

  IRBuilder<> builderAfter(Value *V) {  // 新指令插在 V 的定义之后；参数、常量在入口块开头
    auto *I = dyn_cast<Instruction>(V);
    if (!I)
      return IRBuilder<>(&*Fn->getEntryBlock().getFirstInsertionPt());
    return IRBuilder<>(isa<PHINode>(I) ? &*I->getParent()->getFirstInsertionPt() : I->getNextNode());
  }
  Value *truncated(Value *V, Type *I32) {  // 无法改写：原值截断
    IRBuilder<> B = builderAfter(V);
    Value *X = V->getType()->isPointerTy() ? B.CreatePtrToInt(V, B.getInt64Ty()) : V;
    Created += 2;
    return B.CreateTrunc(X, I32, V->getName() + ".lo");
  }
  Value *low(Value *V, Type *I32) {
    if (V->getType() == I32)
      return V;
    if (auto It = Narrow.find(V); It != Narrow.end())
      return It->second;
    const DataLayout &DL = Fn->getDataLayout();
    Value *R = nullptr;
    if (auto *C = dyn_cast<Constant>(V)) {
      Constant *X = V->getType()->isPointerTy() ? ConstantExpr::getPtrToInt(C, Type::getInt64Ty(C->getContext())) : C;
      R = ConstantFoldCastOperand(Instruction::Trunc, X, I32, DL);
    } else if (auto *G = dyn_cast<GetElementPtrInst>(V); G && !G->getType()->isVectorTy()) {
      Value *Base = low(G->getPointerOperand(), I32);
      SmallVector<std::pair<Value *, uint64_t>, 4> Terms;
      uint64_t Const = 0;
      for (auto GTI = gep_type_begin(G), E = gep_type_end(G); GTI != E; ++GTI) {
        Value *Idx = GTI.getOperand();
        if (StructType *ST = GTI.getStructTypeOrNull())
          Const += DL.getStructLayout(ST)->getElementOffset(cast<ConstantInt>(Idx)->getZExtValue());
        else if (auto *CI = dyn_cast<ConstantInt>(Idx))
          Const += CI->getSExtValue() * GTI.getSequentialElementStride(DL);
        else if (Idx->getType()->getScalarSizeInBits() < 32)  // GEP 的下标按有符号扩展
          Terms.push_back({builderAfter(Idx).CreateSExt(Idx, I32), GTI.getSequentialElementStride(DL)});
        else
          Terms.push_back({low(Idx, I32), GTI.getSequentialElementStride(DL)});
      }
      IRBuilder<> B = builderAfter(G);  // 输入都已生成（都在 G 之前），按顺序插在 G 之后
      R = Base;
      for (auto [Idx, Size] : Terms) {
        R = B.CreateAdd(R, Size == 1 ? Idx : B.CreateMul(Idx, ConstantInt::get(I32, Size)));
        Created += Size == 1 ? 1 : 2;
      }
      if (Const)
        R = B.CreateAdd(R, ConstantInt::get(I32, Const)), ++Created;
      R->setName(G->getName() + ".lo");
    } else if (isa<ZExtInst, SExtInst>(V) && cast<CastInst>(V)->getSrcTy()->getScalarSizeInBits() <= 32) {
      Value *X = cast<CastInst>(V)->getOperand(0);
      R = X->getType() == I32 ? X
                              : isa<ZExtInst>(V) ? builderAfter(V).CreateZExt(X, I32) : builderAfter(V).CreateSExt(X, I32);
    } else if (auto *BO = dyn_cast<BinaryOperator>(V)) {
      auto Op = BO->getOpcode();
      auto *ShAmt = dyn_cast<ConstantInt>(BO->getOperand(1));
      if (Op == Instruction::Shl && ShAmt && ShAmt->getZExtValue() >= 32) {
        R = ConstantInt::get(I32, 0);
      } else if (Op == Instruction::Add || Op == Instruction::Sub || Op == Instruction::Mul || Op == Instruction::And ||
                 Op == Instruction::Or || Op == Instruction::Xor || (Op == Instruction::Shl && ShAmt)) {
        Value *A = low(BO->getOperand(0), I32), *C = low(BO->getOperand(1), I32);
        R = builderAfter(V).CreateBinOp(Op, A, C, V->getName() + ".lo");  // 不带 nuw/nsw/disjoint：32 位运算可能回绕
        ++Created;
      }
    }
    if (!R)
      R = truncated(V, I32);
    return Narrow[V] = R;
  }

  PreservedAnalyses run(Function &F, FunctionAnalysisManager &) {
    Narrow.clear();
    Fn = &F;
    Created = 0;
    SmallVector<TruncInst *, 64> Work;
    for (Instruction &I : instructions(F))
      if (auto *T = dyn_cast<TruncInst>(&I); T && T->getType()->isIntegerTy(32))
        if (auto *P = dyn_cast<PtrToIntInst>(T->getOperand(0)); P && P->getPointerAddressSpace() == SHARED_AS)
          Work.push_back(T);
    if (Work.empty())
      return PreservedAnalyses::all();
    SmallVector<WeakTrackingVH, 64> Dead;
    for (TruncInst *T : Work) {
      T->replaceAllUsesWith(low(cast<PtrToIntInst>(T->getOperand(0))->getPointerOperand(), T->getType()));
      Dead.push_back(T);
    }
    RecursivelyDeleteTriviallyDeadInstructionsPermissive(Dead);
    if (Verbose)
      errs() << "fa-smem-narrow: " << Work.size() << " 32-bit shared addresses, " << Created
             << " instructions created in " << F.getName() << "\n";
    PreservedAnalyses PA;
    PA.preserveSet<CFGAnalyses>();
    return PA;
  }
};

// ---------------------------------------------------------------- fa-merge-tail-stores
// SimplifyCFG 有时把连续 store 的后几项移到汇合块，却把第一项留在两条分支中；
// LSV 因而看不到完整的 16 字节。只合并两条必达入边最后的普通全局 store：
// 地址必须相同，或与汇合处现有的指针 phi 的各入边等价（ScalarEvolution 证明）。
// store 之后不得有其他内存操作/副作用，且汇合块恰有这两条入边。
// 不改变分支、数值运算或任何地址假设。放在最后的 load-store-vectorizer 之前。
struct MergeTailStoresPass : PassInfoMixin<MergeTailStoresPass> {
  static StoreInst *tailStore(BasicBlock *BB) {
    for (Instruction &I : llvm::reverse(*BB)) {
      if (I.isTerminator())
        continue;
      if (I.mayReadOrWriteMemory() || I.mayHaveSideEffects()) {
        auto *S = dyn_cast<StoreInst>(&I);
        return S && S->isSimple() && S->getPointerAddressSpace() == GLOBAL_AS ? S : nullptr;
      }
    }
    return nullptr;
  }

  PreservedAnalyses run(Function &F, FunctionAnalysisManager &AM) {
    auto &SE = AM.getResult<ScalarEvolutionAnalysis>(F);
    unsigned Merged = 0;
    for (BasicBlock &Join : F) {
      SmallVector<BasicBlock *, 2> Preds(predecessors(&Join));
      if (Preds.size() != 2 || Preds[0] == Preds[1] || Preds[0] == &Join || Preds[1] == &Join)
        continue;
      auto *A = dyn_cast<BranchInst>(Preds[0]->getTerminator());
      auto *B = dyn_cast<BranchInst>(Preds[1]->getTerminator());
      if (!A || !B || !A->isUnconditional() || !B->isUnconditional())
        continue;
      for (;;) {
        StoreInst *SA = tailStore(Preds[0]), *SB = tailStore(Preds[1]);
        if (!SA || !SB || SA->getValueOperand()->getType() != SB->getValueOperand()->getType())
          break;
        Value *Ptr = nullptr;
        if (SA->getPointerOperand() == SB->getPointerOperand()) {
          Ptr = SA->getPointerOperand();
        } else {
          // 展平后的地址与先前留下的 phi 入值可能长得不同；必须逐入边证明等价。
          for (PHINode &P : Join.phis()) {
            if (P.getType() != SA->getPointerOperand()->getType())
              continue;
            if (SE.getSCEV(P.getIncomingValueForBlock(Preds[0])) == SE.getSCEV(SA->getPointerOperand()) &&
                SE.getSCEV(P.getIncomingValueForBlock(Preds[1])) == SE.getSCEV(SB->getPointerOperand())) {
              Ptr = &P;
              break;
            }
          }
        }
        if (!Ptr)
          break;
        // 地址与值都按原分支选择，复用已存在且逐入边证明等价的地址 phi。
        auto *ValuePhi = PHINode::Create(SA->getValueOperand()->getType(), 2, "fa.store", Join.begin());
        ValuePhi->addIncoming(SA->getValueOperand(), Preds[0]);
        ValuePhi->addIncoming(SB->getValueOperand(), Preds[1]);
        IRBuilder<> Builder(&*Join.getFirstInsertionPt());
        auto *Store = Builder.CreateAlignedStore(ValuePhi, Ptr,
                                                 std::min(SA->getAlign(), SB->getAlign()));
        Store->setDebugLoc(SA->getDebugLoc());
        SA->eraseFromParent();
        SB->eraseFromParent();
        ++Merged;
      }
    }
    if (Verbose && Merged)
      errs() << "fa-merge-tail-stores: " << Merged << " stores in " << F.getName() << "\n";
    if (!Merged)
      return PreservedAnalyses::all();
    PreservedAnalyses PA;
    PA.preserveSet<CFGAnalyses>();
    return PA;
  }
};

// ---------------------------------------------------------------- fa-sink-half-converts
static cl::opt<std::string> SinkConvertFilter("fa-sink-convert-function", cl::init(""),
    cl::desc("fa-sink-half-converts: only functions containing this name (empty: all)"));

// CuTe 用两条纯 inline asm 将一个 i32 中的两个 FP16 分别转成 FP32。
// 这里只识别这两个完整、无副作用的模板，把调用移到同块内的第一个使用之前；
// 指令和数值运算本身不变。避免一次展开 64/128 个 FP32 值后全部保持存活。
struct SinkHalfConvertsPass : PassInfoMixin<SinkHalfConvertsPass> {
  static bool eligible(CallInst *C) {
    auto *A = dyn_cast<InlineAsm>(C->getCalledOperand());
    if (!A || A->hasSideEffects() || A->isAlignStack() || A->getConstraintString() != "=f,r" ||
        C->arg_size() != 1 || !C->getType()->isFloatTy() || !C->getArgOperand(0)->getType()->isIntegerTy(32))
      return false;
    std::string Text;
    for (unsigned char Ch : A->getAsmString())
      if (!std::isspace(Ch))
        Text.push_back(Ch);
    return Text == "{.reg.f16low,high;mov.b32{low,high},$1;cvt.f32.f16$0,low;}" ||
           Text == "{.reg.f16low,high;mov.b32{low,high},$1;cvt.f32.f16$0,high;}";
  }
  PreservedAnalyses run(Function &F, FunctionAnalysisManager &) {
    if (!SinkConvertFilter.empty() && !F.getName().contains(SinkConvertFilter.getValue()))
      return PreservedAnalyses::all();
    SmallVector<CallInst *, 128> Work;
    for (Instruction &I : instructions(F))
      if (auto *C = dyn_cast<CallInst>(&I); C && eligible(C))
        Work.push_back(C);
    unsigned Moved = 0;
    for (CallInst *C : Work) {
      Instruction *First = nullptr;
      bool Safe = !C->use_empty();
      for (User *U : C->users()) {
        auto *I = dyn_cast<Instruction>(U);
        if (!I || isa<PHINode>(I) || I->getParent() != C->getParent()) {
          Safe = false;
          break;
        }
        if (!First || I->comesBefore(First))
          First = I;
      }
      if (Safe && C->getNextNode() != First) {
        C->moveBefore(First);
        ++Moved;
      }
    }
    if (Verbose && Moved)
      errs() << "fa-sink-half-converts: " << Moved << " calls moved in " << F.getName() << "\n";
    if (!Moved)
      return PreservedAnalyses::all();
    PreservedAnalyses PA;
    PA.preserveSet<CFGAnalyses>();
    return PA;
  }
};

// ---------------------------------------------------------------- fa-mma-order
// 精确识别 FA2 的同步 BF16 MMA；仅在连续的纯寄存器 MMA/提取组内调度。
// 保留每条 SSA 累加依赖，不跨访存、分支、barrier 或其他 inline asm。
static cl::opt<std::string> MmaOrderFilter("fa-mma-order-function", cl::init(""),
    cl::desc("fa-mma-order: kernel name substring"));
static cl::opt<std::string> MmaOrderMode("fa-mma-order-mode", cl::init("reverse"),
    cl::desc("fa-mma-order: reverse, interleave or rotate"));
static cl::opt<unsigned> MmaOrderRotate("fa-mma-order-rotate", cl::init(1),
    cl::desc("fa-mma-order: rotation of independent instruction priority"));

struct MmaOrderPass : PassInfoMixin<MmaOrderPass> {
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
    return Text == "mma.sync.aligned.m16n8k16.row.col.f32.bf16.bf16.f32{$0,$1,$2,$3},{$4,$5,$6,$7},{$8,$9},{$10,$11,$12,$13};";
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
  PreservedAnalyses run(Function &F, FunctionAnalysisManager &) {
    if (!isKernel(F) || (!MmaOrderFilter.empty() && !F.getName().contains(MmaOrderFilter.getValue())))
      return PreservedAnalyses::all();
    if (MmaOrderMode != "reverse" && MmaOrderMode != "interleave" && MmaOrderMode != "rotate")
      report_fatal_error("--fa-mma-order-mode must be reverse, interleave or rotate", false);
    unsigned Changed = 0;
    for (BasicBlock &BB : F) {
      for (Instruction *At = &BB.front(); At;) {
        Instruction *End = nullptr;
        auto Run = bundles(At, End);
        if (Run.size() < 2) {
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
      errs() << "fa-mma-order: " << Changed << " groups reordered in " << F.getName() << "\n";
    if (!Changed)
      return PreservedAnalyses::all();
    PreservedAnalyses PA;
    PA.preserveSet<CFGAnalyses>();
    return PA;
  }
};

// ---------------------------------------------------------------- fa-preprocess-regcap
static cl::opt<unsigned> PreprocessMaxRegs("fa-preprocess-max-registers", cl::init(80),
    cl::desc("fa-preprocess-regcap: max registers/thread for FA2 dot_do_o kernels only"));

// 只给独立的反向预处理入口加 PTX .maxnreg；不限制主 attention 内核的寄存器。
// LLVM 19 使用 nvvm.annotations（后续 LLVM 版本改用了函数属性）。不改任何数值指令。
struct PreprocessRegCapPass : PassInfoMixin<PreprocessRegCapPass> {
  PreservedAnalyses run(Module &M, ModuleAnalysisManager &) {
    if (PreprocessMaxRegs < 16 || PreprocessMaxRegs > 255)
      report_fatal_error("--fa-preprocess-max-registers must be in [16,255]", false);
    unsigned Changed = 0;
    for (Function &F : M) {
      if (!isKernel(F) || !F.getName().contains("flash_bwd_dot_do_o_kernel"))
        continue;
      auto *N = M.getOrInsertNamedMetadata("nvvm.annotations");
      Metadata *Limit = ConstantAsMetadata::get(ConstantInt::get(Type::getInt32Ty(M.getContext()), PreprocessMaxRegs));
      bool Found = false;
      for (unsigned I = 0; I < N->getNumOperands(); ++I) {
        MDNode *Old = N->getOperand(I);
        if (!Old->getNumOperands())
          continue;
        auto *V = dyn_cast_or_null<ValueAsMetadata>(Old->getOperand(0).get());
        if (!V || V->getValue() != &F)
          continue;
        SmallVector<Metadata *, 8> Ops;
        for (const MDOperand &Op : Old->operands())
          Ops.push_back(Op.get());
        bool Update = false;
        for (unsigned J = 1; J + 1 < Ops.size(); J += 2)
          if (auto *Key = dyn_cast_or_null<MDString>(Ops[J]); Key && Key->getString() == "maxnreg") {
            Found = true;
            if (Ops[J + 1] != Limit)
              Ops[J + 1] = Limit, Update = true;
          }
        if (Update)
          N->setOperand(I, MDNode::get(M.getContext(), Ops)), ++Changed;
      }
      if (!Found) {
        N->addOperand(MDNode::get(M.getContext(), {ValueAsMetadata::get(&F), MDString::get(M.getContext(), "maxnreg"), Limit}));
        ++Changed;
      }
    }
    if (Verbose && Changed)
      errs() << "fa-preprocess-regcap: " << Changed << " annotations set to " << PreprocessMaxRegs << " registers\n";
    return Changed ? PreservedAnalyses::none() : PreservedAnalyses::all();
  }
};

// ---------------------------------------------------------------- fa-nneg-sext
struct NNegSExtPass : PassInfoMixin<NNegSExtPass> {
  PreservedAnalyses run(Function &F, FunctionAnalysisManager &) {
    SmallVector<ZExtInst *, 64> Work;
    for (Instruction &I : instructions(F))
      if (auto *Z = dyn_cast<ZExtInst>(&I); Z && Z->hasNonNeg() && Z->getType()->isIntegerTy())
        Work.push_back(Z);
    for (ZExtInst *Z : Work) {
      Value *S = CastInst::Create(Instruction::SExt, Z->getOperand(0), Z->getType(), "", Z->getIterator());
      S->takeName(Z);
      Z->replaceAllUsesWith(S);
      Z->eraseFromParent();
    }
    if (Verbose && !Work.empty())
      errs() << "fa-nneg-sext: " << Work.size() << " zext nneg -> sext in " << F.getName() << "\n";
    if (Work.empty())
      return PreservedAnalyses::all();
    PreservedAnalyses PA;
    PA.preserveSet<CFGAnalyses>();
    return PA;
  }
};

// ---------------------------------------------------------------- default<O3> 的编辑
static cl::list<std::string> SkipPasses("fa-skip", cl::CommaSeparated,
                                        cl::desc("passes of the default pipeline to skip (pass names); the part "
                                                 "inserted with --fa-optimizer-last still runs them"));
static cl::opt<std::string> StartPipeline("fa-pipeline-start", cl::init(""),
                                          cl::desc("module pipeline inserted at the PipelineStart extension point"));
static cl::opt<std::string> LastPipeline("fa-optimizer-last", cl::init(""),
                                         cl::desc("module pipeline inserted at the OptimizerLast extension point"));

static bool InLastPipeline = false; // --fa-optimizer-last 的部分开始运行后不再跳过

// --fa-optimizer-last 的第一个 pass：默认流水线（含其中所有函数的函数级 pass）此时已经运行完
struct EnterLastPipelinePass : PassInfoMixin<EnterLastPipelinePass> {
  PreservedAnalyses run(Module &, ModuleAnalysisManager &) {
    InLastPipeline = true;
    return PreservedAnalyses::all();
  }
  static bool isRequired() { return true; }
};

static void addPipeline(PassBuilder &PB, ModulePassManager &MPM, StringRef Text, StringRef Option) {
  if (auto Err = PB.parsePassPipeline(MPM, Text))
    report_fatal_error(Twine("--") + Option + ": " + toString(std::move(Err)), false);
}

static void registerPipelineEdits(PassBuilder &PB) {
  PassInstrumentationCallbacks *PIC = PB.getPassInstrumentationCallbacks();
  if (!PIC && !SkipPasses.empty())
    report_fatal_error("--fa-skip: this tool gives plugins no pass instrumentation", false);
  if (PIC)
    PIC->registerShouldRunOptionalPassCallback([PIC](StringRef ClassName, Any) {
      if (SkipPasses.empty() || InLastPipeline)
        return true;
      StringRef Name = PIC->getPassNameForClassName(ClassName);
      return llvm::none_of(SkipPasses, [&](const std::string &S) { return Name == S; });
    });
  PB.registerPipelineStartEPCallback([&PB](ModulePassManager &MPM, OptimizationLevel) {
    if (!StartPipeline.empty())
      addPipeline(PB, MPM, StartPipeline, "fa-pipeline-start");
  });
  PB.registerOptimizerLastEPCallback([&PB](ModulePassManager &MPM, OptimizationLevel) {
    if (LastPipeline.empty())
      return;
    MPM.addPass(EnterLastPipelinePass());
    addPipeline(PB, MPM, LastPipeline, "fa-optimizer-last");
  });
}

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
                  if (Name == "fa-smem-remat") {
                    FPM.addPass(SmemRematPass());
                    return true;
                  }
                  if (Name == "fa-smem-narrow") {
                    FPM.addPass(SmemNarrowPass());
                    return true;
                  }
                  if (Name == "fa-offset-remat") {
                    FPM.addPass(OffsetRematPass());
                    return true;
                  }
                  if (Name == "fa-mma-order") {
                    FPM.addPass(MmaOrderPass());
                    return true;
                  }
                  if (Name == "fa-merge-tail-stores") {
                    FPM.addPass(MergeTailStoresPass());
                    return true;
                  }
                  if (Name == "fa-sink-half-converts") {
                    FPM.addPass(SinkHalfConvertsPass());
                    return true;
                  }
                  if (Name == "fa-nneg-sext") {
                    FPM.addPass(NNegSExtPass());
                    return true;
                  }
                  return false;
                });
            PB.registerPipelineParsingCallback(
                [](StringRef Name, ModulePassManager &MPM, ArrayRef<PassBuilder::PipelineElement>) {
                  if (Name == "fa-preprocess-regcap") {
                    MPM.addPass(PreprocessRegCapPass());
                    return true;
                  }
                  if (Name == "fa-smem-align") {
                    MPM.addPass(SmemAlignPass());
                    return true;
                  }
                  return false;
                });
            registerPipelineEdits(PB);
          }};
}
