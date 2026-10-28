# Compiler-option results: flash_fwd_hdim128_bf16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-26 14:38:20.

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
|llc --disable-lsr     |default                  |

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

**Use the suggested configuration.** Confirmed speedup **1.2981x**; equivalent geometric-mean runtime change **-22.97%** (positive means slower).

|Compiler / option     |Baseline                 |Suggested                |
|----------------------|-------------------------|-------------------------|
|opt base arguments    |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments    |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                      |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments  |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inline-threshold|default                  |**3600**                 |
|opt --slp-min-reg-size|default                  |**512**                  |
|llc --disable-lsr     |default                  |**true**                 |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inlinehint-threshold`, opt `--slp-max-vf`, opt `--slp-threshold`, opt `--vectorize-slp`, ptxas `--def-store-cache`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim128_bf16_sm80.raw.bc -o flash_fwd_hdim128_bf16_sm80.opt.bc --inline-threshold=3600 --slp-min-reg-size=512
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim128_bf16_sm80.opt.bc -o flash_fwd_hdim128_bf16_sm80.ptx --disable-lsr=true
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim128_bf16_sm80.ptx -o flash_fwd_hdim128_bf16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.2981x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.3468x**; worst single workload 1.0473x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.2067x.
- Accuracy vs FP32 reference over 72 validation cases: max output error 1.54e-02 (baseline 1.54e-02), max LSE error 1.91e-05 (baseline 1.91e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 4/8 kernels in the binary ran during validation; the other 4 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 1572 → 1496, spill_store_bytes 1172 → 1072, stack_frame_bytes 712 → 704.
- Compile time: 85.4 s → 102.8 s.
- Binary: `329f13342f9da4a4` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                   |Without it|Verdict|
|-----------------------|----------|-------|
|--inline-threshold=3600|1.0264x   |kept   |
|--slp-min-reg-size=512 |1.1637x   |kept   |
|--disable-lsr=true     |1.1976x   |kept   |

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.2067x (search winner before simplification 1.2067x).

## Coverage and all trials

Trial states: {'duplicate': 10, 'passed': 25}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|19 |opt:inline-threshold=3600     |Pass      |1.2067x     |1.2981x  |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|31 |opt:inline-threshold=900      |Pass      |1.2066x     |1.2943x  |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|23 |opt:inline-threshold=3600     |Pass      |1.2065x     |1.2985x  |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|21 |opt:inline-threshold=3600     |Pass      |1.2061x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|27 |opt:inline-threshold=56       |Pass      |1.2045x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|32 |opt:inline-threshold=900      |Pass      |1.2043x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|26 |opt:inline-threshold=56       |Pass      |1.2039x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|28 |opt:inline-threshold=56       |Pass      |1.2037x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|33 |opt:inline-threshold=900      |Pass      |1.2031x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|30 |opt:inline-threshold=900      |Pass      |1.2006x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|22 |opt:inline-threshold=3600     |Pass      |1.1998x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|25 |opt:inline-threshold=56       |Pass      |1.1994x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|3  |opt:inline-threshold=3600     |Pass      |1.1976x     |         |warm    |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|9  |opt:inline-threshold=57600    |Pass      |1.1973x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|11 |opt:inline-threshold=56       |Reuse #9  |1.1973x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|17 |opt:inline-threshold=57600    |Reuse #9  |1.1973x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|24 |opt:inline-threshold=56       |Pass      |1.1972x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|29 |opt:inline-threshold=900      |Pass      |1.1971x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|20 |opt:inline-threshold=3600     |Pass      |1.1971x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|16 |opt:inline-threshold=900      |Pass      |1.1969x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|6  |opt:inline-threshold=57600    |Pass      |1.1966x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|7  |opt:inline-threshold=57600    |Reuse #6  |1.1966x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|10 |opt:inline-threshold=3600     |Reuse #6  |1.1966x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|15 |opt:inline-threshold=57600    |Reuse #6  |1.1966x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|18 |opt:inline-threshold=57600    |Reuse #6  |1.1966x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|8  |opt:inline-threshold=3600     |Pass      |1.1966x     |         |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|12 |opt:inline-threshold=3600     |Reuse #8  |1.1966x     |         |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|4  |opt:inline-threshold=56       |Pass      |1.1951x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|14 |opt:inline-threshold=3600     |Reuse #4  |1.1951x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|35 |opt:inline-threshold=3600     |Pass      |1.1637x     |         |ablation|
|   |llc:disable-lsr               |          |            |         |        |
|2  |opt:inline-threshold=3600     |Pass      |1.1595x     |         |warm    |
|34 |opt:slp-min-reg-size=512      |Pass      |1.0264x     |         |ablation|
|   |llc:disable-lsr               |          |            |         |        |
|5  |opt:inlinehint-threshold=1300 |Pass      |1.0202x     |         |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|1  |(defaults)                    |Reuse base|1.0000x     |         |baseline|
|13 |opt:inline-threshold=56       |Reuse base|1.0000x     |         |tpe     |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |

Flags use short names: `opt:inline-threshold` = opt `--inline-threshold`; `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:slp-max-vf` = opt `--slp-max-vf`; `opt:slp-min-reg-size` = opt `--slp-min-reg-size`; `opt:slp-threshold` = opt `--slp-threshold`; `opt:vectorize-slp` = opt `--vectorize-slp`; `llc:disable-lsr` = llc `--disable-lsr`; `ptxas:def-store-cache` = ptxas `--def-store-cache`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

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
|2,128,128,8,128  |False |17.395     |14.310      |1.2176x|      |
|2,128,128,8,128  |True  |10.685     |8.515       |1.2521x|      |
|2,512,512,8,128  |False |56.184     |48.230      |1.1674x|      |
|2,512,512,8,128  |True  |54.920     |42.440      |1.2931x|      |
|2,513,769,8,128  |False |81.144     |72.962      |1.1129x|      |
|2,513,769,8,128  |True  |83.670     |69.122      |1.2109x|      |
|1,64,64,1,128    |False |11.581     |9.267       |1.2564x|yes   |
|1,64,64,1,128    |True  |7.477      |5.731       |1.3091x|yes   |
|1,1024,1024,8,128|False |98.443     |89.258      |1.1023x|yes   |
|1,1024,1024,8,128|True  |93.894     |80.990      |1.1591x|yes   |
|1,2048,2048,8,128|False |339.864    |323.477     |1.0507x|yes   |
|1,2048,2048,8,128|True  |219.258    |210.363     |1.0473x|yes   |
|8,256,256,8,128  |False |66.296     |51.106      |1.2974x|yes   |
|8,256,256,8,128  |True  |65.371     |40.339      |1.6229x|yes   |
|2,256,256,16,128 |False |35.715     |27.998      |1.2767x|yes   |
|2,256,256,16,128 |True  |36.389     |23.370      |1.5583x|yes   |
|1,1024,128,8,128 |False |24.029     |15.491      |1.5515x|yes   |
|1,1024,128,8,128 |True  |21.525     |9.037       |2.3952x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **0.9998x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inline-threshold=3600` `--slp-min-reg-size=512` `--disable-lsr=true`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2995x            |-23.05%       |1.0473x    |1.3480x      |
|2     |1.2968x            |-22.89%       |1.0500x    |1.3456x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=900` `--inlinehint-threshold=5200` `--slp-max-vf=16` `--slp-min-reg-size=512` `--disable-lsr=true`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2961x            |-22.84%       |1.0501x    |1.3452x      |
|2     |1.2925x            |-22.63%       |1.0495x    |1.3398x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: it is within 0.5% of the suggested configuration but uses more flags, and the simpler configuration is preferred)

Flags: `--inline-threshold=3600` `--slp-min-reg-size=512` `--disable-lsr=true` `--def-store-cache=cs`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2993x            |-23.04%       |1.0508x    |1.3474x      |
|2     |1.2978x            |-22.94%       |1.0461x    |1.3471x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |108     |233 of 233     |17            |6       |
|llc  |53   |53      |96 of 96       |5             |1       |
|ptxas|13   |13      |21 of 21       |8             |1       |

Screening budget 30.0 min (`screening.minutes`): 350 of 350 candidate values compiled in 1.6 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 35 configurations (35 new this run, 9 answered from the knowledge base); 32 GPU evaluations; 8.7 min wall time.
- Stage cost split: opt 81.9s, llc 0.6s, ptxas 2.9s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined llc:disable-lsr, ptxas:def-store-cache by grid. Stage cache saved 30.7 min of compilation (22.7 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inline-threshold=3600` → passed 1.1595x; from best single flag in ranking (1.161x)
- Warm start `--inline-threshold=3600` `--slp-min-reg-size=512` → passed 1.1976x; from best pair in ranking (1.194x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `6b8ff71a918c99a425f055958f2c7dfe642f341fe46c572769a1d631e3e1e371`.
- Input IR SHA256: `c896f1d61aae822a36a9c40cf83076a376c862bdd56adf33202057ef7fcb31c1`.
- Baseline cubin SHA256: `23fc7f69fffc1d7d3b6d06f4d217b6192c0af109972efa5ea730cbec29104696`.
- Suggested cubin SHA256: `329f13342f9da4a4d903e720a119c3287b82bf3bf0cddc59ee3e5a1e73c1d5ce`.
- Tools: opt: Ubuntu LLVM version 18.1.3; llc: Ubuntu LLVM version 18.1.3; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `40a21f7ac2af694d`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
