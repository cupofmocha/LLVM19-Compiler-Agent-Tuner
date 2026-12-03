# pass-plugin

Out-of-tree LLVM 19.1.3 pass plugin for the FA2 kernels, loaded into `opt` with `-load-pass-plugin`.
It adds address-space and alignment facts that nvcc uses but LLVM's `opt` cannot see, and reshapes
bounds checks and masks so ptxas can predicate them the way it does nvcc's code. It never changes
arithmetic, so numerics are unchanged (the evaluator still validates every build; errors are identical).

| Pass | Kind | What it does | Why |
|---|---|---|---|
| `fa-param-global` | function | In kernels, pointers loaded from the by-value params struct are cast to `addrspace(1)` (global) | Same rule llc's `NVPTXLowerArgs` applies, but early enough for opt's alias analysis and vectorizers: global output stores can then be merged across shared-memory loads |
| `fa-smem-align` | module | `extern __shared__` arrays get `align 16` | CUDA guarantees it; nvcc emits `.align 16`, clang emits `.align 1` |
| `fa-deep-align` | function | Raises load/store alignment using a deeper trailing-zero analysis (up to 64 levels) | LLVM's `computeKnownBits` stops at 6 levels, too shallow for CuTe's swizzled shared-memory addresses |
| `fa-flatten-gep` | function | Rewrites global-memory addresses as root + variable offset + constant (at most 2 GEPs) | The load-store vectorizer groups accesses with `getUnderlyingObject`, which stops at 6 GEPs; CuTe's global tensors are deeper, so the pieces of one 16-byte row were never merged into a 128-bit store |
| `fa-phi-sink` | function | `phi [op(X, C)], [op(0, C)]` → `op(phi [X], [0], C)` | Bounds-checked loads (`flash::copy`, zero out of bounds) were split into 16-bit pieces before the merge; now the whole 128-bit value merges |
| `fa-merge-guards` | function | `if (c1) { if (c2) {L} }` → `if (c1 && c2) {L}` when both skip edges give the same values | SimplifyCFG only does this if `c2` is computed in the inner block; it was hoisted. With one condition per load, ptxas emits predicated `@P LDG.E.128` like nvcc |
| `fa-mask-select` | function | A side-effect-free mask block skipped by a branch → branch-free selects | Removes half of the causal loop's predicate copies, but gave no measurable speedup (the loop is tensor-core bound) |
| `fa-if-convert` | function | General triangle if-conversion: a side-effect-free block (≤ `--fa-ifcvt-max-insts`, default 160) skipped by a branch is speculated and its phis become selects; repeated inside-out, merging straight-line blocks | SimplifyCFG's `FoldTwoEntryPHINode` gives up when the join has more than 2 phis (hard-coded). FA2's sequence-length mask merges 4 values per column group, so LLVM left a chain of tiny branch blocks and ptxas could not interleave the 32 `exp2` with other work (nvcc masks with `FSEL` in one block) |
| `fa-smem-narrow` | function | `trunc(ptrtoint(shared pointer) to i64) to i32` (CuTe's 32-bit shared addresses for `ldmatrix` and `cp.async`, from `__cvta_generic_to_shared`) is recomputed in 32-bit arithmetic along its address chain (GEPs, `zext`/`sext`, add/sub/mul, constant shl, bitwise ops). The low 32 bits depend only on the inputs' low 32 bits, so the value is bit-identical; the 64-bit pointers of the memory accesses are unchanged | LLVM computes these addresses in 64 bits and truncates; ptxas puts the parameter-dependent 64-bit arithmetic on the uniform datapath: fwd192's code before the loop had about 200 extra `U*` instructions (nvcc computes shared addresses in 32-bit registers) |
| `fa-smem-remat` | function | A shared-memory address (`ptr addrspace(3)` GEP) computed outside a loop and used inside it is recomputed in each block that uses it: its 64-bit part (GEPs, `zext`/`sext`, i64 arithmetic, at most `--fa-remat-max-chain`, default 8) is cloned, so only the 32-bit inputs stay live across the loop. Pointers stay 64-bit. Run it last | Without `--nvptx-short-ptr`, shared addresses are 64-bit; LICM hoists them, and each one then holds two registers for the whole loop. nvcc's PTX uses 32-bit shared addresses. bwd32's causal kernel (87 such addresses, at the 255-register cap) spilled 83 instructions vs nvcc's 29 |
| `fa-nneg-sext` | function | `zext nneg X` → `sext X` (equal for X ≥ 0, which `nneg` guarantees; for X < 0 the `zext nneg` is poison). Run it last | InstCombine turns `sext(add nsw X, C)` with a non-negative result into `zext nneg`. llc's `SeparateConstOffsetFromGEP` (NVPTX runs it) splits a constant out of a zero-extended add only if the add has `nuw`, so the constant stays in the index and each address needs its own register instead of `[base+imm]`. bwd192's P/dS shared stores: 21 → 8 base registers in the main loop (nvcc 7), spills 308 → 272 bytes |
| `fa-merge-tail-stores` | function | Merges the last ordinary global store from both unconditional incoming blocks, reusing an existing join-pointer PHI only when ScalarEvolution proves each incoming address equivalent. Run before a final load-store-vectorizer | Repairs partial common-store sinking that leaves the first element in predecessors and prevents a full 128-bit store; opt-in, experimental |
| `fa-sink-half-converts` | function | Moves only the two exact, pure CuTe `cvt.f32.f16` inline-assembly templates immediately before their first use in the same block, retaining the instructions and arithmetic order. Optional `--fa-sink-convert-function=dot_do_o` limits the experiment | Reduces the lifetime of FP32 conversion results that otherwise remain live through a fully unrolled dot product; opt-in, experimental |
| `fa-preprocess-regcap` | module | Sets LLVM 19 `nvvm.annotations` `maxnreg` only on FA2 backward `dot_do_o` entry points; `--fa-preprocess-max-registers=N` selects the limit. Main-kernel metadata stays intact | Tests occupancy versus spilling for preprocessing without imposing a global register cap; opt-in, experimental |

Run `infer-address-spaces` after `fa-param-global` so the global address space propagates,
`instcombine` right after `fa-phi-sink` (see round 4), and `fa-flatten-gep` right before
`load-store-vectorizer` (instcombine would merge the GEPs again).

## Editing `default<O3>` (the agent's pipeline choices)

Three plugin options change the standard pipeline instead of replacing it, so every other opt flag
(`--inline-threshold`, `--slp-*`, …) still acts on `default<O3>`. Write them after `-load-pass-plugin`.

| Option | Effect |
|---|---|
| `--fa-skip=P,…` | skips these passes of the default pipeline (pass names); the `--fa-optimizer-last` part still runs them |
| `--fa-pipeline-start=T` | inserts module pipeline `T` at the PipelineStart extension point |
| `--fa-optimizer-last=T` | inserts module pipeline `T` at the OptimizerLast extension point (end of the optimization pipeline) |

opt's own `--passes-ep-*` options cannot do this: opt parses them before it loads plugins, so they reject the
plugin's pass names, and `--vectorize-slp=false` turns off every SLP pass, including one added explicitly. The
skip uses LLVM's "should run optional pass" instrumentation hook.

Example, lsv+slp (SLP moved after the load-store vectorizer):
`opt -load-pass-plugin=libFAPasses.so --fa-skip=slp-vectorizer --fa-optimizer-last='function(load-store-vectorizer,slp-vectorizer)' -passes='default<O3>'`.
With the recommended flags this builds byte-identical cubins to the hand-edited pipelines of
`pipelines/experiment.py` (lsv+slp) and of `experiment.py` here (`late:all+ifcvt+sink+merge`) for bwd64, fwd128 and
fwd160. `../discovery.yaml` `pipelines` defines the choices the agent searches (see the main README).

## Results (RTX 3090, extended workloads, 2 confirmations each, numerics validated)

Best variant `late:all+sink+merge` = `fa-smem-align` at the start + `function(fa-phi-sink,fa-merge-guards,fa-param-global,infer-address-spaces,fa-deep-align,fa-flatten-gep,load-store-vectorizer,slp-vectorizer)` at the end of the lsv+slp pipeline. For the fwd kernels it builds the same binary as `late:all` (no nested load guards in their hot code).

| Kernel | vs lsv+slp | vs nvcc: lsv+slp → late:all → +sink+merge | faster than nvcc on |
|---|---|---|---|
| flash_bwd_hdim64_fp16_sm80 | 1.032× (gate passed) | 0.970 → 0.990 → 0.996 → 0.998 (with `fa-if-convert`) → **0.9996** (+ `instcombine`, round 4) | 8–9 / 20 (≥ 0.99 on 18 / 20) |
| flash_fwd_hdim128_bf16_sm80 | 1.007× | 0.995 → **1.000** | 8 / 18 |
| flash_fwd_hdim160_fp16_sm80 | 1.013× (gate passed) | 0.993 → **1.007** | 11 / 14 |

What each step bought on bwd64: the global-store fixes (`fa-param-global` + `fa-flatten-gep`) most of
+2.1%; `fa-phi-sink` + `fa-merge-guards` +0.6% (small shapes: 64×64 0.964 → 0.999, 128×128
0.983 → 1.000); `fa-mask-select` nothing measurable. Remaining losses: causal shapes (0.96–0.995) and the
uneven 513×769 shape (0.98). `results-round1.json` holds the first round (with `late:param` and the early variants).
Repeated sessions agree within ±0.1% (bwd64 0.9959 / 0.9962; fwd128 1.0006 / 0.9995 / 0.9985; fwd160 1.0058 / 1.0066 / 1.0050).

**Uneven shape (513×769), Nsight Compute.** LLVM's hot loop executes 8% fewer instructions than nvcc's but
takes 2.6% more stall samples. The difference is placement, not count: LLVM's code issues the `dP_sum` loads right after the
loop-top barrier (next to the shared-memory loads), clusters the 16 dQ atomics, and issues `exp2` right after
its inputs, so the barrier, `MUFU` and `RED` wait longer. nvcc's code spreads them across tensor-core work.

**Round 3: `fa-if-convert`** (variant `late:all+ifcvt+sink+merge`). The uneven shape's bad placement came from
block structure: the sequence-length mask was a chain of small branch blocks (LLVM's 2-phi limit), so all 28
`exp2` ran back to back after it. With the chain folded into selects, ptxas spreads the `exp2` like nvcc's
code. bwd64 vs nvcc: 0.9969 → **0.9980** (same session); uneven 513×769 **0.980 → 0.999**, causal 513×769
0.981 → 0.983. The fwd kernels have no such chains (the pass finds nothing to fold; binaries unchanged).
Still below nvcc: causal shapes, 0.97 (64×64) to 0.999.

**Round 4: small causal shapes** (bwd64 64×64 causal was 0.97 vs nvcc; non-causal 1.00). Per-kernel cycles
(Nsight Compute, warm caches, 41 launches) at 64×64: the main kernel is +1.8% causal / +0.3% non-causal, and
`dot_do_o` is +5% / +7% in both. Two causes:
- `dot_do_o`: `fa-phi-sink` leaves `(p & 0xffff) | (p & 0xffff0000)` after each guarded 128-bit load (8 pairs per
  load, in no instcombine's reach; ptxas does not fold it either): 30 `LOP3` vs nvcc's 3. Fix: `instcombine` right
  after `fa-phi-sink` (variant `late:all+ifcvt+sink+ic+merge`): 30 → 3 `LOP3`, 272 → 248 instructions (nvcc 240).
  bwd64 vs nvcc **0.998 → 0.9996**; 64×64 causal **0.973 → 0.995**, 128×128 causal 0.989 → 0.999, 128×1024 causal
  0.986 → 0.993; vs lsv+slp 1.032× (gate passed). fwd128 / fwd160 binaries are unchanged.
- main kernel, causal only: dense stall sampling (every 32 cycles, 12 launches) splits the extra causal time over
  the prologue (about 45%, instruction-cache misses: the setup code runs once and is longer, ptxas puts far more of
  LLVM's parameter arithmetic on the uniform datapath, 244 vs 37 uniform instructions; lsv+slp without the plugin
  is the same), the masked softmax (about 30%) and the dP/dS GEMMs. No single IR-level cause; not fixed.

**Round 5: `fa-smem-remat`** (flash_bwd_hdim32_fp16_sm80, 0.970 vs nvcc after the agent; causal shapes 0.93–0.97).
The whole gap is in the main kernel, and most of it is register spills: both builds hit the 255-register cap, but
LLVM's causal kernel spilled 83 instructions vs nvcc's 29. LLVM's PTX keeps 66 64-bit values live across the main
loop (nvcc 4), mostly shared-memory store addresses (`st.shared [%rd…]`; nvcc's PTX addresses shared memory with
32-bit registers). llc schedulers, `--disable-lsr`, `--unswitch-threshold=0`, `--disable-machine-licm`,
`fa-mask-select` and the other pipelines do not change the spills. With `fa-smem-remat` at the end of the
recommended pipeline (`mem+guards+ifcvt` + `--inline-threshold=3600`), the causal kernel spills 17 (non-causal
uneven 35 → 19) at 3–8% more instructions: +3.8% vs the agent's build (causal +7.0%, non-causal +0.7%, worst shape
0.994), **1.0045 / 1.0049 vs nvcc** (2 sessions, faster on 12 / 20 shapes), errors identical in all 120 validation
cases. For comparison, `--nvptx-short-ptr` alone gives +3.0% (not used). Variants: an inline-asm `mov` on the
32-bit inputs (to keep llc's GVN from merging the copies back) spilled more on the uneven causal kernel (+2.3%,
worst shape 0.886); `--disable-machine-licm` on top: +3.4%. The agent's `+remat` pipeline choices add the pass.
Agent runs with them: bwd32 picks `late-slp+mem+guards+ifcvt+remat` (0.970 → **1.005** vs nvcc), bwd160
`late-slp+mem+remat` with `--simplifycfg-sink-common=false` (0.992 → **1.007**). In fwd192 no shared address is live
across a loop, so the `+remat` choices build the same binaries as the choices without it (0.993, unchanged).

**Round 6: `fa-smem-narrow`** (flash_fwd_hdim192_bf16_sm80, 0.993 vs nvcc after the agent; every shape 0.98–1.00).
The main loop is the size of nvcc's (594 vs 595 SASS instructions); the gap is before it: Nsight Compute stall
samples are +2% there and equal in the loop, and that code has 1065 instructions vs nvcc's 873, about 200 of them
uniform-datapath (`UIADD3`, `UIMAD.WIDE`, `USHF`, `ULDC`…; nvcc's has 1). The PTX shows why: the 168
`ldmatrix`/`cp.async` shared addresses are built in 64 bits and truncated (`cvt.u32.u64` 34 vs nvcc's 2,
`mul.wide.u32` 51 vs 0). With `fa-smem-narrow` at the end of the recommended pipeline (`mem+guards+ifcvt` +
`--inline-threshold=14400`): 2160 → 2056 instructions (nvcc 1992), no extra uniform instructions; +0.82% vs the
agent's build (13 / 14 shapes faster, worst 0.999), errors identical; **1.0006 / 1.0010 vs nvcc** (2 sessions).
The agent's `+narrow` pipeline choices add the pass. Agent run with them: fwd192 picks `late-slp+mem+narrow` with
`--inline-threshold=14400` (0.993 → **1.0003** vs nvcc, unseen shapes 1.0006; vs `-O3` 1.287 → 1.297).

**Round 7: `fa-nneg-sext`, and SimplifyCFG sinking** (agent results vs nvcc: bwd192 0.982, bwd256_bf16 0.997,
fwd96 0.996). Measured against the agent's builds (extended shapes, 2 runs each, errors validated):
- bwd192 (V-in-registers variant, the one sm86 selects): the PTX keeps 40 64-bit shared-store addresses live across
  the main loop (nvcc 6 32-bit ones); in SASS the loop's stores use 21 base registers (nvcc 7) and the kernel spills
  308 bytes (nvcc 232). Cause: `zext nneg (add nsw sel, 512)` in the GEP indices (see the table). With `fa-nneg-sext`
  at the end of the recommended pipeline: 8 base registers, 272 bytes; **+1.65% vs the agent's build** (every shape
  faster), **1.0007 / 0.9982 vs nvcc**. `--nvptx-short-ptr` gives the same spills (272, diagnostic only).
  `fa-smem-remat` on top removes most remaining 64-bit live-ins (29 → 12) but not spills (276); the rest of the
  pressure is the V tile and the accumulators. On fwd96 the pass is 0.65% slower, on bwd256 neutral, so it is a
  pipeline choice (`+sext`), not part of `narrow`.
- bwd256_bf16: one of each thread's 16-byte dK/dV stores was split into 2+2+4+8 bytes (98K excess L2 sectors).
  SimplifyCFG's sink-common moves elements 1–7 of the data-path and zero-fill-path stores into the join (as phis)
  and leaves element 0 in both predecessors, so the load-store vectorizer cannot form the 16-byte store.
  `--simplifycfg-sink-common=false` (an existing opt flag): 16 × 128-bit stores, **+0.9% vs the agent's build,
  1.0061 / 1.0073 vs nvcc**. The agent's search had the flag but never tried it with the winning pipeline.
  The clustered dQ atomics (59 `RED` back to back; nvcc spreads them with address arithmetic) are not the cause:
  nvcc loses the same stall time on that arithmetic, and ptxas restores its own order when the PTX interleaves them.
- fwd96: no IR-level cause found. No extra spills, and the non-causal main loop is faster than nvcc's; the loss is
  the prologue (+2% stall samples, spread) and the long causal shape (equal total SM cycles, later finish: ptxas puts
  15 HMMA after the loop barrier vs nvcc's 6). `fa-nneg-sext` −0.65%, `--simplifycfg-sink-common=false` +0.06%.
- Agent rerun with the four `+sext` choices (2026-11-11): bwd192 picks `mem+guards+ifcvt+narrow+sext` with
  `--inline-threshold=14400 --unroll-threshold-aggressive=4800` → **1.0071 vs nvcc** (unseen 1.0047; was
  0.9816 / 0.9778). bwd256_bf16 picks `late-slp+mem+narrow+sext` → 0.9981 (unseen 0.9973; was 0.9970 / 0.9968).
  Its ranking runs without the plugin, where `--simplifycfg-sink-common=false` is neutral (0.99996, the stores are
  not 128-bit there anyway), so this time the flag was left out of the search and the +0.9% was not reachable.
- Polish now also flips opt on/off flags on the best configuration (4-6 per kernel, including ones ranking left
  out). Rerun of the three kernels below nvcc (`--redo search`, 2026-11-11): fwd256_bf16 0.9995 → **1.0014**
  (`+sext` pipeline), fwd96 0.9957 → 0.9996 (`+sext`, `--pre-RA-sched=list-hybrid`), bwd256_bf16 0.9981 →
  **1.0037** (`--pre-RA-sched=list-hybrid`). No opt flip won: on bwd256 `--simplifycfg-sink-common=false` was +0.43%
  on the search shapes but list-hybrid +0.56%, and polish keeps only the best single change, so the two were not
  combined.

**llc schedulers on top of the plugin** (`experiment.py backend`, same opt output): none helps. bwd64
list-hybrid 0.995 vs default 0.996; fwd128 list-ilp 0.993, and list-burr cuts spills (343/416 → 260/321)
but is 1% slower; fwd160 list-hybrid 1.005 vs 1.005. The default (source-order) scheduler stays best.

## Use

```bash
./build.sh                       # builds libFAPasses.so against ../toolchain/llvm-19.1.3
python3 tests/test_plugin.py     # IR tests, no GPU
PY=../autotuner/tuning-agent/.venv/bin/python
$PY experiment.py compile flash_bwd_hdim64_fp16_sm80   # CPU: build the variants, print SASS counts
$PY experiment.py measure flash_bwd_hdim64_fp16_sm80   # GPU: vs lsv+slp and vs nvcc (agent's gate)
```

`experiment.py` reuses the agent's code and results read-only: the recommended flags, the
`pipeline-experiment` pipelines (lsv+slp is the baseline), the evaluator and the gate. Results go to
`results/<kernel>/`.
# BF16 D96 integer-offset rematerialization (2026-11-16)

`fa-offset-remat` is an explicitly invoked experimental function pass. It recomputes
block-index × byval-stride address expressions at later uses and deletes only the
dead address chains created by that rewrite. Optional parameter reloads require
`readonly nocapture byval` inputs; global/shared loads and synchronization are unchanged.
The pass supports function-name, block-index-axis, parameter-field and clone-budget filters.

For the tested D96 BF16 winner, append `function(fa-offset-remat)` after the saved
`default<O3>` pipeline and retain the existing custom pipeline and compiler flags:

```text
--fa-offset-remat-function=ILi96ELi128
--fa-offset-remat-axis=y
--fa-offset-remat-fields=32,40
--fa-offset-remat-max-chain=8
```

The field offsets are specific to this FA2 parameter layout. On RTX 3090 the isolated
pass removes the selected non-causal kernel's 8-byte stack frame and changes measured
local sectors from 8,192 to zero. Three longer-graph confirmations show about 0.8%
improvement on the worst shape, but only 0.03% over the full suite; it remains about
0.9961× NVCC. The small aggregate effect does not justify automatically replacing the
saved recommendation or adding a default agent pipeline choice.

Initial combined experiments also ran generic DCE; those are recorded separately.
The final isolated pass preserves both selected causal kernels' exact SASS and is
reproducible from raw IR. All 27 plugin tests and the final GPU correctness checks pass.
See [the complete experiment](investigations/fwd96-bf16-20261116/offset-remat/RESULTS.md)
for per-shape tradeoffs, compile times, ablations and reproduction commands.

## BF16 D96 causal scheduling (2026-11-16)

`fa-mma-order` is an opt-in experiment that topologically reorders independent,
register-only synchronous BF16 MMA bundles inside a basic block. It preserves SSA
accumulator dependencies and stops at memory operations, barriers, branches and
unknown assembly. The tested function filter is `ILi96ELi64ELi64`.

LLVM IR and emitted PTX already put the final MMA work before the loop barrier;
PTXAS introduces the observed 14-HMMA tail. Reverse, interleave and two rotation
priorities all regressed screening. Reverse reduced that tail to 12 but slowed the
causal suite. The best candidate, rotation by one, confirmed at 0.99553× the current
causal baseline and 0.99252× NVCC on the nine causal benchmarks. It is not added to
agent pipeline choices. All 32 plugin tests and GPU correctness checks pass.

See [the causal scheduling experiment](investigations/fwd96-bf16-20261116/causal-scheduling/RESULTS.md)
for per-shape results, SASS layouts, Nsight counters and exact reproduction commands.
