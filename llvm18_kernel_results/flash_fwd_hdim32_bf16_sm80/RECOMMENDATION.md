# Compiler-option results: flash_fwd_hdim32_bf16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-20 15:48:00.

优化实验结果

## Baseline settings

|Compiler / option         |Setting                  |
|--------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |
|opt --inlinehint-threshold|default                  |
|opt --slp-min-reg-size    |default                  |

`default` = flag omitted, so the compiler's own default applies (not disabled). Tunable options appear only where the suggested configuration changes them; every other option is at its compiler default in both builds.

Baseline compiler commands:

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim32_bf16_sm80.raw.bc -o flash_fwd_hdim32_bf16_sm80.opt.bc
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim32_bf16_sm80.opt.bc -o flash_fwd_hdim32_bf16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim32_bf16_sm80.ptx -o flash_fwd_hdim32_bf16_sm80.cubin
```

The reference is the default build with the settings above. Omitted flags use compiler defaults; they are not disabled.

## Suggested configuration

Workloads. A shape is `B,Sq,Sk,H` (batch, query length, key/value length, heads; the head dimension is fixed by the kernel file). Every shape runs causal and non-causal, so one shape gives 2 benchmarks.

- `default` (search): 3 shapes, 6 benchmarks: 2,128,128,8; 2,512,512,8; 2,513,769,8. Every configuration in the search is scored on these.
- `extended` (confirmation): 9 shapes, 18 benchmarks: the 3 search shapes plus 6 more. Used only for the final confirmation of the best configurations, in fresh processes.
- Unseen shapes: 6 of the `extended` shapes (12 benchmarks): 1,64,64,1; 1,1024,1024,8; 1,2048,2048,8; 8,256,256,8; 2,256,256,16; 1,1024,128,8. The search never measured these shapes, so their speedup shows whether the gain carries over to new inputs.
- Not benchmarked: 1,128,1024,8 (FlashAttention runs it with `flash_fwd_split_hdim32_bf16_sm80`, not this kernel file).

**Use the suggested configuration.** Confirmed speedup **1.3612x**; equivalent geometric-mean runtime change **-26.54%** (positive means slower).

|Compiler / option         |Baseline                 |Suggested                |
|--------------------------|-------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inlinehint-threshold|default                  |**5200**                 |
|opt --slp-min-reg-size    |default                  |**512**                  |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inline-threshold`, opt `--slp-max-vf`, opt `--slp-threshold`, opt `--vectorize-slp`, ptxas `--def-store-cache`, ptxas `--force-store-cache`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim32_bf16_sm80.raw.bc -o flash_fwd_hdim32_bf16_sm80.opt.bc --inlinehint-threshold=5200 --slp-min-reg-size=512
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim32_bf16_sm80.opt.bc -o flash_fwd_hdim32_bf16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim32_bf16_sm80.ptx -o flash_fwd_hdim32_bf16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.3612x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.3919x**; worst single workload 1.1199x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.3047x.
- Accuracy vs FP32 reference over 84 validation cases: max output error 1.48e-02 (baseline 1.48e-02), max LSE error 1.53e-05 (baseline 1.53e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 4/4 kernels in the binary ran during validation.
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 468 → 432, spill_store_bytes 384 → 432, stack_frame_bytes 648 → 176.
- Compile time: 40.8 s → 48.8 s.
- Binary: `6cc4d19dffc2822b` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                       |Without it|Verdict            |
|---------------------------|----------|-------------------|
|--inlinehint-threshold=5200|1.0653x   |kept               |
|--slp-min-reg-size=512     |1.2154x   |kept               |
|--force-store-cache=cs     |1.3047x   |removed (no effect)|

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.3047x (search winner before simplification 1.3069x).

## Coverage and all trials

Trial states: {'duplicate': 29, 'passed': 14}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags            |Result    |Search score|Confirmed|Origin  |
|---|-----------------------------|----------|------------|---------|--------|
|21 |opt:inlinehint-threshold=5200|Pass      |1.3069x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|23 |opt:inlinehint-threshold=5200|Reuse #21 |1.3069x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|24 |opt:inlinehint-threshold=5200|Reuse #21 |1.3069x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|26 |opt:inlinehint-threshold=5200|Reuse #21 |1.3069x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|3  |opt:inlinehint-threshold=5200|Pass      |1.3047x     |1.3612x  |warm    |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|16 |opt:inline-threshold=56      |Reuse #3  |1.3047x     |1.3612x  |tpe     |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|4  |opt:inline-threshold=56      |Pass      |1.3039x     |1.3608x  |tpe     |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|6  |opt:inline-threshold=56      |Reuse #4  |1.3039x     |1.3608x  |tpe     |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|10 |opt:inline-threshold=900     |Reuse #4  |1.3039x     |1.3608x  |tpe     |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|13 |opt:inlinehint-threshold=5200|Reuse #4  |1.3039x     |1.3608x  |tpe     |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|15 |opt:inline-threshold=3600    |Reuse #4  |1.3039x     |1.3608x  |tpe     |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|19 |opt:inlinehint-threshold=5200|Pass      |1.3028x     |1.3600x  |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|20 |opt:inlinehint-threshold=5200|Reuse #19 |1.3028x     |1.3600x  |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|22 |opt:inlinehint-threshold=5200|Reuse #19 |1.3028x     |1.3600x  |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|25 |opt:inlinehint-threshold=5200|Reuse #19 |1.3028x     |1.3600x  |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|27 |opt:inlinehint-threshold=5200|Pass      |1.3018x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|29 |opt:inlinehint-threshold=5200|Reuse #27 |1.3018x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|30 |opt:inlinehint-threshold=5200|Reuse #27 |1.3018x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|33 |opt:inlinehint-threshold=5200|Reuse #27 |1.3018x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|28 |opt:inlinehint-threshold=5200|Pass      |1.3008x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|31 |opt:inlinehint-threshold=5200|Reuse #28 |1.3008x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|32 |opt:inlinehint-threshold=5200|Reuse #28 |1.3008x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|34 |opt:inlinehint-threshold=5200|Reuse #28 |1.3008x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|35 |opt:inline-threshold=3600    |Pass      |1.2539x     |         |refine  |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|37 |opt:inline-threshold=3600    |Reuse #35 |1.2539x     |         |refine  |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|38 |opt:inline-threshold=3600    |Reuse #35 |1.2539x     |         |refine  |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|40 |opt:inline-threshold=3600    |Reuse #35 |1.2539x     |         |refine  |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|36 |opt:inline-threshold=3600    |Pass      |1.2516x     |         |refine  |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|39 |opt:inline-threshold=3600    |Reuse #36 |1.2516x     |         |refine  |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|41 |opt:inline-threshold=3600    |Reuse #36 |1.2516x     |         |refine  |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|42 |opt:inline-threshold=3600    |Reuse #36 |1.2516x     |         |refine  |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|11 |opt:inline-threshold=3600    |Pass      |1.2476x     |         |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|2  |opt:inlinehint-threshold=5200|Pass      |1.2154x     |         |warm    |
|18 |opt:inlinehint-threshold=5200|Pass      |1.2101x     |         |tpe     |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|7  |opt:inlinehint-threshold=81  |Pass      |1.0678x     |         |tpe     |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|8  |opt:inline-threshold=900     |Reuse #7  |1.0678x     |         |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|14 |opt:inlinehint-threshold=81  |Reuse #7  |1.0678x     |         |tpe     |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|17 |opt:inline-threshold=56      |Reuse #7  |1.0678x     |         |tpe     |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|12 |opt:inlinehint-threshold=1300|Pass      |1.0653x     |         |tpe     |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|43 |opt:slp-min-reg-size=512     |Reuse #12 |1.0653x     |         |ablation|
|5  |opt:inline-threshold=900     |Pass      |1.0017x     |         |tpe     |
|   |opt:inlinehint-threshold=1300|          |            |         |        |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|9  |opt:inline-threshold=900     |Reuse #5  |1.0017x     |         |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|1  |(defaults)                   |Reuse base|1.0000x     |         |baseline|

Flags use short names: `opt:inline-threshold` = opt `--inline-threshold`; `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:slp-max-vf` = opt `--slp-max-vf`; `opt:slp-min-reg-size` = opt `--slp-min-reg-size`; `opt:slp-threshold` = opt `--slp-threshold`; `opt:vectorize-slp` = opt `--vectorize-slp`; `ptxas:def-store-cache` = ptxas `--def-store-cache`; `ptxas:force-store-cache` = ptxas `--force-store-cache`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

`Origin` (how the configuration was chosen for measurement):

- `baseline`: the default build (compiler defaults).
- `warm`: warm start, measured before the search: configurations already expected to be good (ranking's best flag and pair, an earlier recommendation, results of similar kernels).
- `tpe`: proposed by the TPE search.
- `refine`: grid refinement: the best search results combined with each value of the cheap llc/ptxas options.
- `ablation`: a search winner with flags reverted one at a time, to check that each flag contributes.

### Suggested configuration: 18 shape benchmarks (confirmation run 1)

Shape columns: B = batch, Sq = query length, Sk = key/value length, H = heads, D = head dimension.

|B,Sq,Sk,H,D     |Causal|Baseline µs|Suggested µs|Speedup|Unseen|
|----------------|------|-----------|------------|-------|------|
|2,128,128,8,32  |False |8.016      |6.166       |1.2994x|      |
|2,128,128,8,32  |True  |8.363      |6.250       |1.3384x|      |
|2,512,512,8,32  |False |21.035     |16.701      |1.2587x|      |
|2,512,512,8,32  |True  |20.816     |16.259      |1.2808x|      |
|2,513,769,8,32  |False |34.205     |25.194      |1.3589x|      |
|2,513,769,8,32  |True  |34.322     |26.920      |1.2760x|      |
|1,64,64,1,32    |False |7.317      |5.819       |1.2575x|yes   |
|1,64,64,1,32    |True  |7.771      |5.987       |1.3020x|yes   |
|1,1024,1024,8,32|False |33.979     |29.738      |1.1420x|yes   |
|1,1024,1024,8,32|True  |33.130     |29.387      |1.1272x|yes   |
|1,2048,2048,8,32|False |102.190    |91.110      |1.1213x|yes   |
|1,2048,2048,8,32|True  |98.824     |86.506      |1.1426x|yes   |
|8,256,256,8,32  |False |28.728     |15.946      |1.8009x|yes   |
|8,256,256,8,32  |True  |29.050     |14.995      |1.9381x|yes   |
|2,256,256,16,32 |False |15.160     |10.232      |1.4806x|yes   |
|2,256,256,16,32 |True  |14.701     |9.696       |1.5162x|yes   |
|1,1024,128,8,32 |False |11.171     |7.019       |1.5893x|yes   |
|1,1024,128,8,32 |True  |10.069     |6.357       |1.5823x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **1.0007x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inlinehint-threshold=5200` `--slp-min-reg-size=512`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3616x            |-26.56%       |1.1213x    |1.3926x      |
|2     |1.3608x            |-26.52%       |1.1199x    |1.3913x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inlinehint-threshold=5200` `--slp-min-reg-size=512` `--slp-threshold=16`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3600x            |-26.47%       |1.1219x    |1.3912x      |
|2     |1.3615x            |-26.55%       |1.1206x    |1.3910x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inlinehint-threshold=5200` `--slp-min-reg-size=512` `--force-store-cache=cg`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3592x            |-26.43%       |1.1221x    |1.3901x      |
|2     |1.3609x            |-26.52%       |1.1216x    |1.3905x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |108     |229 of 229     |17            |6       |
|llc  |43   |43      |82 of 82       |2             |0       |
|ptxas|13   |13      |21 of 21       |8             |2       |

Screening budget 30.0 min (`screening.minutes`): 332 of 332 candidate values compiled in 10.3 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 43 configurations (43 new this run, 10 answered from the knowledge base); 21 GPU evaluations; 4.7 min wall time.
- Stage cost split: opt 39.3s, llc 0.2s, ptxas 1.3s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined ptxas:def-store-cache, ptxas:force-store-cache by grid. Stage cache saved 20.5 min of compilation (11.2 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inlinehint-threshold=5200` → passed 1.2154x; from best single flag in ranking (1.212x)
- Warm start `--inlinehint-threshold=5200` `--slp-min-reg-size=512` → passed 1.3047x; from best pair in ranking (1.307x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `a1cfba5b0b69c9d0f1cec0b2e8ed8a71c1a22e1540df9cbd36a9d1e8c2a38d25`.
- Input IR SHA256: `dfcd8dc2a9f0e07073318d3d93b80449a794c18178a252ca4ecbef8e4ef60e00`.
- Baseline cubin SHA256: `a6919521b1358d2867368456e0e6e7ad75c45eea53e5018ae68a9523ebdf7a93`.
- Suggested cubin SHA256: `6cc4d19dffc2822bacd38a60f235e575cd37b488fd7e35043053b18e5e1457e5`.
- Tools: opt: Ubuntu LLVM version 18.1.3; llc: Ubuntu LLVM version 18.1.3; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `bb6bd059136351ae`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
