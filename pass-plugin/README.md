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

Run `infer-address-spaces` after `fa-param-global` so the global address space propagates, and
`fa-flatten-gep` right before `load-store-vectorizer` (instcombine would merge the GEPs again).

## Results (RTX 3090, extended workloads, 2 confirmations each, numerics validated)

Best variant `late:all+sink+merge` = `fa-smem-align` at the start + `function(fa-phi-sink,fa-merge-guards,fa-param-global,infer-address-spaces,fa-deep-align,fa-flatten-gep,load-store-vectorizer,slp-vectorizer)` at the end of the lsv+slp pipeline. For the fwd kernels it builds the same binary as `late:all` (no nested load guards in their hot code).

| Kernel | vs lsv+slp | vs nvcc: lsv+slp → late:all → +sink+merge | faster than nvcc on |
|---|---|---|---|
| flash_bwd_hdim64_fp16_sm80 | 1.028× (gate passed) | 0.970 → 0.990 → 0.996 → **0.998** (with `fa-if-convert`) | 6 / 20 (≥ 0.99 on 17 / 20) |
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
