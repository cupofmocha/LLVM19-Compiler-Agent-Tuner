# Compiler-option results: flash_fwd_hdim128_bf16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-26 20:39:47.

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
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim128_bf16_sm80.raw.bc -o flash_fwd_hdim128_bf16_sm80.opt.bc
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim128_bf16_sm80.opt.bc -o flash_fwd_hdim128_bf16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim128_bf16_sm80.ptx -o flash_fwd_hdim128_bf16_sm80.cubin
```

The reference is the default build with the settings above. Omitted flags use compiler defaults; they are not disabled.

## Suggested configuration

Workloads. A shape is `B,Sq,Sk,H` (batch, query length, key/value length, heads; the head dimension is fixed by the kernel file). Every shape runs causal and non-causal, so one shape gives 2 benchmarks.

- `default` (search): 3 shapes, 6 benchmarks: 2,128,128,8; 2,512,512,8; 2,513,769,8. Every configuration in the search is scored on these.
- `extended` (confirmation): 9 shapes, 18 benchmarks: the 3 search shapes plus 6 more. Used only for the final confirmation of the best configurations, in fresh processes.
- Unseen shapes: 6 of the `extended` shapes (12 benchmarks): 1,64,64,1; 1,1024,1024,8; 1,2048,2048,8; 8,256,256,8; 2,256,256,16; 1,1024,128,8. The search never measured these shapes, so their speedup shows whether the gain carries over to new inputs.
- Not benchmarked: 1,128,1024,8 (FlashAttention runs it with `flash_fwd_split_hdim128_bf16_sm80`, not this kernel file).

**Use the suggested configuration.** Confirmed speedup **1.3029x**; equivalent geometric-mean runtime change **-23.25%** (positive means slower).

|Compiler / option         |Baseline                 |Suggested                |
|--------------------------|-------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inlinehint-threshold|default                  |**5200**                 |
|opt --slp-min-reg-size    |default                  |**512**                  |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inline-threshold`, opt `--slp-max-vf`, opt `--slp-threshold`, opt `--vectorize-slp`, ptxas `--def-load-cache`, ptxas `--force-load-cache`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim128_bf16_sm80.raw.bc -o flash_fwd_hdim128_bf16_sm80.opt.bc --inlinehint-threshold=5200 --slp-min-reg-size=512
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim128_bf16_sm80.opt.bc -o flash_fwd_hdim128_bf16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim128_bf16_sm80.ptx -o flash_fwd_hdim128_bf16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.3029x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.3520x**; worst single workload 1.0583x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.2148x.
- Accuracy vs FP32 reference over 72 validation cases: max output error 1.54e-02 (baseline 1.54e-02), max LSE error 1.91e-05 (baseline 1.91e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 4/8 kernels in the binary ran during validation; the other 4 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 1424 → 2124, spill_store_bytes 1048 → 1636, stack_frame_bytes 680 → 920.
- Compile time: 80.5 s → 101.3 s.
- Binary: `e3e7877ca8fc192c` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                       |Without it|Verdict|
|---------------------------|----------|-------|
|--inlinehint-threshold=5200|1.0264x   |kept   |
|--slp-min-reg-size=512     |1.1634x   |kept   |

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.2148x (search winner before simplification 1.2148x).

## Coverage and all trials

Trial states: {'duplicate': 29, 'passed': 14}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|3  |opt:inlinehint-threshold=5200 |Pass      |1.2148x     |1.3029x  |warm    |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|11 |opt:inline-threshold=56       |Reuse #3  |1.2148x     |1.3029x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|16 |opt:inline-threshold=900      |Reuse #3  |1.2148x     |1.3029x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|25 |opt:inline-threshold=3600     |Pass      |1.2121x     |1.3045x  |refine  |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|29 |opt:inline-threshold=3600     |Reuse #25 |1.2121x     |1.3045x  |refine  |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|30 |opt:inline-threshold=3600     |Reuse #25 |1.2121x     |1.3045x  |refine  |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|33 |opt:inline-threshold=3600     |Reuse #25 |1.2121x     |1.3045x  |refine  |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|20 |opt:inlinehint-threshold=5200 |Pass      |1.2117x     |1.3003x  |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|21 |opt:inlinehint-threshold=5200 |Reuse #20 |1.2117x     |1.3003x  |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|22 |opt:inlinehint-threshold=5200 |Reuse #20 |1.2117x     |1.3003x  |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|26 |opt:inlinehint-threshold=5200 |Reuse #20 |1.2117x     |1.3003x  |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|19 |opt:inlinehint-threshold=5200 |Pass      |1.2107x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|23 |opt:inlinehint-threshold=5200 |Reuse #19 |1.2107x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|24 |opt:inlinehint-threshold=5200 |Reuse #19 |1.2107x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|27 |opt:inlinehint-threshold=5200 |Reuse #19 |1.2107x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|28 |opt:inline-threshold=3600     |Pass      |1.2072x     |         |refine  |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|31 |opt:inline-threshold=3600     |Reuse #28 |1.2072x     |         |refine  |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|32 |opt:inline-threshold=3600     |Reuse #28 |1.2072x     |         |refine  |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|34 |opt:inline-threshold=3600     |Reuse #28 |1.2072x     |         |refine  |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|15 |opt:inline-threshold=3600     |Pass      |1.2066x     |         |tpe     |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|36 |opt:inline-threshold=57600    |Pass      |1.2060x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|39 |opt:inline-threshold=57600    |Reuse #36 |1.2060x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|40 |opt:inline-threshold=57600    |Reuse #36 |1.2060x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|42 |opt:inline-threshold=57600    |Reuse #36 |1.2060x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|5  |opt:inline-threshold=57600    |Pass      |1.2046x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|6  |opt:inline-threshold=57600    |Reuse #5  |1.2046x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|7  |opt:inline-threshold=14400    |Reuse #5  |1.2046x     |         |tpe     |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|10 |opt:inline-threshold=14400    |Reuse #5  |1.2046x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|13 |opt:inline-threshold=3600     |Reuse #5  |1.2046x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|14 |opt:inline-threshold=14400    |Reuse #5  |1.2046x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|35 |opt:inline-threshold=57600    |Pass      |1.2046x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|37 |opt:inline-threshold=57600    |Reuse #35 |1.2046x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|38 |opt:inline-threshold=57600    |Reuse #35 |1.2046x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|41 |opt:inline-threshold=57600    |Reuse #35 |1.2046x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|8  |opt:inline-threshold=3600     |Pass      |1.2025x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|12 |opt:inlinehint-threshold=5200 |Reuse #8  |1.2025x     |         |tpe     |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|18 |opt:inline-threshold=56       |Reuse #8  |1.2025x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|2  |opt:inlinehint-threshold=5200 |Pass      |1.1634x     |         |warm    |
|9  |opt:inline-threshold=57600    |Pass      |1.1586x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|17 |opt:inlinehint-threshold=81   |Pass      |1.0264x     |         |tpe     |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|43 |opt:slp-min-reg-size=512      |Reuse #17 |1.0264x     |         |ablation|
|4  |opt:inline-threshold=56       |Pass      |1.0250x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|1  |(defaults)                    |Reuse base|1.0000x     |         |baseline|

Flags use short names: `opt:inline-threshold` = opt `--inline-threshold`; `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:slp-max-vf` = opt `--slp-max-vf`; `opt:slp-min-reg-size` = opt `--slp-min-reg-size`; `opt:slp-threshold` = opt `--slp-threshold`; `opt:vectorize-slp` = opt `--vectorize-slp`; `ptxas:def-load-cache` = ptxas `--def-load-cache`; `ptxas:force-load-cache` = ptxas `--force-load-cache`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

`Origin` (how the configuration was chosen for measurement):

- `baseline`: the default build (compiler defaults).
- `warm`: warm start, measured before the search: configurations already expected to be good (ranking's best flag and pair, an earlier recommendation, results of similar kernels).
- `tpe`: proposed by the TPE search.
- `refine`: grid refinement: the best search results combined with each value of the cheap llc/ptxas options.
- `ablation`: a search winner with flags reverted one at a time, to check that each flag contributes.

### Suggested configuration: 18 shape benchmarks (confirmation run 1)

Shape columns: B = batch, Sq = query length, Sk = key/value length, H = heads, D = head dimension.

|B,Sq,Sk,H,D      |Causal|Baseline µs|Suggested µs|Speedup|Unseen|
|-----------------|------|-----------|------------|-------|------|
|2,128,128,8,128  |False |17.234     |14.158      |1.2182x|      |
|2,128,128,8,128  |True  |10.638     |8.582       |1.2368x|      |
|2,512,512,8,128  |False |55.390     |47.562      |1.1643x|      |
|2,512,512,8,128  |True  |55.650     |42.827      |1.3019x|      |
|2,513,769,8,128  |False |80.691     |70.899      |1.1402x|      |
|2,513,769,8,128  |True  |83.914     |69.336      |1.2076x|      |
|1,64,64,1,128    |False |11.453     |9.043       |1.2723x|yes   |
|1,64,64,1,128    |True  |7.411      |5.790       |1.2827x|yes   |
|1,1024,1024,8,128|False |96.565     |87.624      |1.1029x|yes   |
|1,1024,1024,8,128|True  |95.341     |81.986      |1.1635x|yes   |
|1,2048,2048,8,128|False |337.955    |319.269     |1.0584x|yes   |
|1,2048,2048,8,128|True  |210.389    |192.026     |1.0987x|yes   |
|8,256,256,8,128  |False |66.003     |50.949      |1.2942x|yes   |
|8,256,256,8,128  |True  |64.581     |39.563      |1.6313x|yes   |
|2,256,256,16,128 |False |34.638     |27.189      |1.2731x|yes   |
|2,256,256,16,128 |True  |36.198     |23.253      |1.5584x|yes   |
|1,1024,128,8,128 |False |23.848     |15.573      |1.5374x|yes   |
|1,1024,128,8,128 |True  |21.334     |8.893       |2.3990x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **1.0014x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inlinehint-threshold=5200` `--slp-min-reg-size=512`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3036x            |-23.29%       |1.0584x    |1.3529x      |
|2     |1.3022x            |-23.21%       |1.0583x    |1.3511x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: it is within 0.5% of the suggested configuration but uses more flags, and the simpler configuration is preferred)

Flags: `--inline-threshold=3600` `--slp-max-vf=16` `--slp-min-reg-size=512` `--force-load-cache=cg`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3050x            |-23.37%       |1.0578x    |1.3546x      |
|2     |1.3040x            |-23.31%       |1.0583x    |1.3537x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inlinehint-threshold=5200` `--slp-min-reg-size=512` `--force-load-cache=cg`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2988x            |-23.01%       |1.0571x    |1.3464x      |
|2     |1.3018x            |-23.18%       |1.0585x    |1.3506x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |56      |128 of 233     |14            |6       |
|llc  |53   |53      |96 of 96       |5             |0       |
|ptxas|13   |13      |21 of 21       |8             |2       |

Screening budget 30.0 min (`screening.minutes`): 245 of 350 candidate values compiled in 31.9 min; 105 values of 53 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 43 configurations (43 new this run, 9 answered from the knowledge base); 21 GPU evaluations; 8.4 min wall time.
- Stage cost split: opt 77.4s, llc 0.6s, ptxas 2.5s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined ptxas:def-load-cache, ptxas:force-load-cache by grid. Stage cache saved 43.5 min of compilation (24.1 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inlinehint-threshold=5200` → passed 1.1634x; from best single flag in ranking (1.167x)
- Warm start `--inlinehint-threshold=5200` `--slp-min-reg-size=512` → passed 1.2148x; from best pair in ranking (1.212x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `dbcd0a5deda60f0bee0d4c7c55a86a7608534b4fe3401df80b36f59ef99f63b8`.
- Input IR SHA256: `29557c2c4e4b78c79d05ad1937358960a9fe11ca10810c3c58d82a3ad3e67184`.
- Baseline cubin SHA256: `c1d2d067129d0fbf98e43063906ff64f94e4f61419c18c24ef18e4f681957970`.
- Suggested cubin SHA256: `e3e7877ca8fc192ca968a6bfec57ee8e10b43db2ffa8f439d1b66ad8d03fbd1e`.
- Tools: opt: Ubuntu LLVM version 18.1.3; llc: Ubuntu LLVM version 18.1.3; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `4cf99da5a182c332`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
