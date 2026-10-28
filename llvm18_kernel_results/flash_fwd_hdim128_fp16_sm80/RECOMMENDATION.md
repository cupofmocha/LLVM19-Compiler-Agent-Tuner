# Compiler-option results: flash_fwd_hdim128_fp16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-19 13:24:09.

优化实验结果

## Baseline settings

|Compiler / option     |Setting                  |
|----------------------|-------------------------|
|opt base arguments    |-passes=default<O3>      |
|llc base arguments    |-O3 -march=nvptx64       |
|                      |-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments  |-arch=sm_86 -O3 -v       |
|opt --inline-threshold|default                  |
|opt --slp-min-reg-size|default                  |

`default` = flag omitted, so the compiler's own default applies (not disabled). Tunable options appear only where the suggested configuration changes them; every other option is at its compiler default in both builds.

Baseline compiler commands:

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim128_fp16_sm80.raw.bc -o flash_fwd_hdim128_fp16_sm80.opt.bc
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim128_fp16_sm80.opt.bc -o flash_fwd_hdim128_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim128_fp16_sm80.ptx -o flash_fwd_hdim128_fp16_sm80.cubin
```

The reference is the default build with the settings above. Omitted flags use compiler defaults; they are not disabled.

## Suggested configuration

Workloads. A shape is `B,Sq,Sk,H` (batch, query length, key/value length, heads; the head dimension is fixed by the kernel file). Every shape runs causal and non-causal, so one shape gives 2 benchmarks.

- `default` (search): 3 shapes, 6 benchmarks: 2,128,128,8; 2,512,512,8; 2,513,769,8. Every configuration in the search is scored on these.
- `extended` (confirmation): 9 shapes, 18 benchmarks: the 3 search shapes plus 6 more. Used only for the final confirmation of the best configurations, in fresh processes.
- Unseen shapes: 6 of the `extended` shapes (12 benchmarks): 1,64,64,1; 1,1024,1024,8; 1,2048,2048,8; 8,256,256,8; 2,256,256,16; 1,1024,128,8. The search never measured these shapes, so their speedup shows whether the gain carries over to new inputs.
- Not benchmarked: 1,128,1024,8 (FlashAttention runs it with `flash_fwd_split_hdim128_fp16_sm80`, not this kernel file).

**Use the suggested configuration.** Confirmed speedup **1.2846x**; equivalent geometric-mean runtime change **-22.16%** (positive means slower).

|Compiler / option     |Baseline                 |Suggested                |
|----------------------|-------------------------|-------------------------|
|opt base arguments    |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments    |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                      |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments  |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inline-threshold|default                  |**3600**                 |
|opt --slp-min-reg-size|default                  |**512**                  |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inlinehint-threshold`, opt `--slp-max-vf`, opt `--slp-threshold`, opt `--vectorize-slp`, ptxas `--def-store-cache`, ptxas `--force-store-cache`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim128_fp16_sm80.raw.bc -o flash_fwd_hdim128_fp16_sm80.opt.bc --inline-threshold=3600 --slp-min-reg-size=512
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim128_fp16_sm80.opt.bc -o flash_fwd_hdim128_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim128_fp16_sm80.ptx -o flash_fwd_hdim128_fp16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.2846x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.3326x**; worst single workload 1.0404x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.1950x.
- Accuracy vs FP32 reference over 72 validation cases: max output error 1.94e-03 (baseline 1.94e-03), max LSE error 3.81e-05 (baseline 3.81e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 4/8 kernels in the binary ran during validation; the other 4 use a tile configuration this GPU never selects.
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 1572 → 1556, spill_store_bytes 1172 → 1148, stack_frame_bytes 712 → 704.
- Compile time: 82.6 s → 99.9 s.
- Binary: `a33ce39a2efcb289` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                   |Without it|Verdict            |
|-----------------------|----------|-------------------|
|--inline-threshold=3600|1.0276x   |kept               |
|--slp-min-reg-size=512 |1.1602x   |kept               |
|--force-store-cache=cs |1.1950x   |removed (no effect)|

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.1950x (search winner before simplification 1.1971x).

## Coverage and all trials

Trial states: {'duplicate': 29, 'passed': 13}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags            |Result    |Search score|Confirmed|Origin  |
|---|-----------------------------|----------|------------|---------|--------|
|20 |opt:inline-threshold=3600    |Pass      |1.1971x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|22 |opt:inline-threshold=3600    |Reuse #20 |1.1971x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|23 |opt:inline-threshold=3600    |Reuse #20 |1.1971x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|26 |opt:inline-threshold=3600    |Reuse #20 |1.1971x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|35 |opt:inline-threshold=3600    |Pass      |1.1964x     |1.2860x  |refine  |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|38 |opt:inline-threshold=3600    |Reuse #35 |1.1964x     |1.2860x  |refine  |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|39 |opt:inline-threshold=3600    |Reuse #35 |1.1964x     |1.2860x  |refine  |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|41 |opt:inline-threshold=3600    |Reuse #35 |1.1964x     |1.2860x  |refine  |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|18 |opt:inline-threshold=3600    |Pass      |1.1956x     |1.2845x  |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|19 |opt:inline-threshold=3600    |Reuse #18 |1.1956x     |1.2845x  |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|21 |opt:inline-threshold=3600    |Reuse #18 |1.1956x     |1.2845x  |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|24 |opt:inline-threshold=3600    |Reuse #18 |1.1956x     |1.2845x  |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|34 |opt:inline-threshold=3600    |Pass      |1.1956x     |         |refine  |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|36 |opt:inline-threshold=3600    |Reuse #34 |1.1956x     |         |refine  |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|37 |opt:inline-threshold=3600    |Reuse #34 |1.1956x     |         |refine  |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|40 |opt:inline-threshold=3600    |Reuse #34 |1.1956x     |         |refine  |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|2  |opt:inline-threshold=3600    |Pass      |1.1950x     |1.2846x  |warm    |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|15 |opt:inline-threshold=3600    |Reuse #2  |1.1950x     |1.2846x  |tpe     |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|28 |opt:inline-threshold=3600    |Pass      |1.1944x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|29 |opt:inline-threshold=3600    |Reuse #28 |1.1944x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|31 |opt:inline-threshold=3600    |Reuse #28 |1.1944x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|33 |opt:inline-threshold=3600    |Reuse #28 |1.1944x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|7  |opt:inline-threshold=3600    |Pass      |1.1940x     |         |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|12 |opt:inline-threshold=3600    |Reuse #7  |1.1940x     |         |tpe     |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|13 |opt:inline-threshold=3600    |Reuse #7  |1.1940x     |         |tpe     |
|   |opt:inlinehint-threshold=1300|          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|14 |opt:inline-threshold=3600    |Reuse #7  |1.1940x     |         |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|17 |opt:inline-threshold=3600    |Reuse #7  |1.1940x     |         |tpe     |
|   |opt:inlinehint-threshold=1300|          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|16 |opt:inline-threshold=3600    |Pass      |1.1932x     |         |tpe     |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|25 |opt:inline-threshold=3600    |Pass      |1.1920x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|27 |opt:inline-threshold=3600    |Reuse #25 |1.1920x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|30 |opt:inline-threshold=3600    |Reuse #25 |1.1920x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|32 |opt:inline-threshold=3600    |Reuse #25 |1.1920x     |         |refine  |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|3  |opt:inline-threshold=3600    |Pass      |1.1602x     |         |warm    |
|11 |opt:inline-threshold=56      |Pass      |1.0276x     |         |tpe     |
|   |opt:inlinehint-threshold=1300|          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|42 |opt:slp-min-reg-size=512     |Reuse #11 |1.0276x     |         |ablation|
|4  |opt:inlinehint-threshold=81  |Pass      |1.0203x     |         |tpe     |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|6  |opt:inlinehint-threshold=1300|Reuse #4  |1.0203x     |         |tpe     |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|8  |opt:inline-threshold=56      |Reuse #4  |1.0203x     |         |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|9  |opt:inline-threshold=900     |Reuse #4  |1.0203x     |         |tpe     |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|10 |opt:inline-threshold=56      |Reuse #4  |1.0203x     |         |tpe     |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|1  |(defaults)                   |Reuse base|1.0000x     |         |baseline|
|5  |opt:inline-threshold=900     |Pass      |0.9954x     |         |tpe     |
|   |opt:inlinehint-threshold=1300|          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |

Flags use short names: `opt:inline-threshold` = opt `--inline-threshold`; `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:slp-max-vf` = opt `--slp-max-vf`; `opt:slp-min-reg-size` = opt `--slp-min-reg-size`; `opt:slp-threshold` = opt `--slp-threshold`; `opt:vectorize-slp` = opt `--vectorize-slp`; `ptxas:def-store-cache` = ptxas `--def-store-cache`; `ptxas:force-store-cache` = ptxas `--force-store-cache`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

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
|2,128,128,8,128  |False |17.214     |14.544      |1.1864x|      |
|2,128,128,8,128  |True  |10.509     |8.467       |1.2470x|      |
|2,512,512,8,128  |False |55.306     |48.419      |1.1422x|      |
|2,512,512,8,128  |True  |54.526     |42.117      |1.2963x|      |
|2,513,769,8,128  |False |80.565     |72.790      |1.1070x|      |
|2,513,769,8,128  |True  |82.520     |68.262      |1.2076x|      |
|1,64,64,1,128    |False |11.219     |9.133       |1.2257x|yes   |
|1,64,64,1,128    |True  |7.424      |5.674       |1.3071x|yes   |
|1,1024,1024,8,128|False |96.902     |89.598      |1.0812x|yes   |
|1,1024,1024,8,128|True  |92.678     |80.181      |1.1557x|yes   |
|1,2048,2048,8,128|False |337.280    |323.904     |1.0404x|yes   |
|1,2048,2048,8,128|True  |207.618    |195.571     |1.0541x|yes   |
|8,256,256,8,128  |False |65.843     |51.725      |1.2719x|yes   |
|8,256,256,8,128  |True  |64.570     |39.518      |1.6374x|yes   |
|2,256,256,16,128 |False |35.046     |28.061      |1.2489x|yes   |
|2,256,256,16,128 |True  |36.083     |23.315      |1.5486x|yes   |
|1,1024,128,8,128 |False |24.066     |15.800      |1.5165x|yes   |
|1,1024,128,8,128 |True  |21.032     |9.013       |2.3347x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **0.9973x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inline-threshold=3600` `--slp-min-reg-size=512`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2853x            |-22.20%       |1.0404x    |1.3324x      |
|2     |1.2839x            |-22.11%       |1.0410x    |1.3327x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: it is within 0.5% of the suggested configuration but uses more flags, and the simpler configuration is preferred)

Flags: `--inline-threshold=3600` `--inlinehint-threshold=5200` `--slp-min-reg-size=512` `--force-store-cache=cs`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2875x            |-22.33%       |1.0401x    |1.3342x      |
|2     |1.2845x            |-22.15%       |1.0407x    |1.3320x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=3600` `--slp-min-reg-size=512` `--force-store-cache=cg`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2850x            |-22.18%       |1.0394x    |1.3306x      |
|2     |1.2839x            |-22.11%       |1.0399x    |1.3296x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |108     |229 of 229     |19            |6       |
|llc  |43   |43      |82 of 82       |4             |0       |
|ptxas|13   |13      |21 of 21       |8             |2       |

Screening budget 30.0 min (`screening.minutes`): 332 of 332 candidate values compiled in 0.1 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 42 configurations (42 new this run, 10 answered from the knowledge base); 20 GPU evaluations; 7.6 min wall time.
- Stage cost split: opt 79.1s, llc 0.6s, ptxas 2.9s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined ptxas:def-store-cache, ptxas:force-store-cache by grid. Stage cache saved 44.1 min of compilation (20.3 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inline-threshold=3600` → passed 1.1602x; from best single flag in ranking (1.160x)
- Warm start `--inline-threshold=3600` `--slp-min-reg-size=512` → passed 1.1950x; from best pair in ranking (1.192x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `b3511568505d085871afb259a26a73f2c3187cd180e6aedb4b76de37ca201cd6`.
- Input IR SHA256: `b3673508097395c427ac713617bfa6a755a189d8a19bed08d9ce924114b54940`.
- Baseline cubin SHA256: `4655f502c14fe0395ef23208a1f393cb4595a8cfe7645a93253095dd63888006`.
- Suggested cubin SHA256: `a33ce39a2efcb28913dd03d9ad9b0b2e14ebaf415fb3bb8117ee5d0787ea93e7`.
- Tools: opt: Ubuntu LLVM version 18.1.3; llc: Ubuntu LLVM version 18.1.3; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `d4320553c67f998a`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
