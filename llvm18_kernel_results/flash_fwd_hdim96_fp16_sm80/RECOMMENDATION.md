# Compiler-option results: flash_fwd_hdim96_fp16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-21 15:18:53.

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
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim96_fp16_sm80.raw.bc -o flash_fwd_hdim96_fp16_sm80.opt.bc
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim96_fp16_sm80.opt.bc -o flash_fwd_hdim96_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim96_fp16_sm80.ptx -o flash_fwd_hdim96_fp16_sm80.cubin
```

The reference is the default build with the settings above. Omitted flags use compiler defaults; they are not disabled.

## Suggested configuration

Workloads. A shape is `B,Sq,Sk,H` (batch, query length, key/value length, heads; the head dimension is fixed by the kernel file). Every shape runs causal and non-causal, so one shape gives 2 benchmarks.

- `default` (search): 3 shapes, 6 benchmarks: 2,128,128,8; 2,512,512,8; 2,513,769,8. Every configuration in the search is scored on these.
- `extended` (confirmation): 9 shapes, 18 benchmarks: the 3 search shapes plus 6 more. Used only for the final confirmation of the best configurations, in fresh processes.
- Unseen shapes: 6 of the `extended` shapes (12 benchmarks): 1,64,64,1; 1,1024,1024,8; 1,2048,2048,8; 8,256,256,8; 2,256,256,16; 1,1024,128,8. The search never measured these shapes, so their speedup shows whether the gain carries over to new inputs.
- Not benchmarked: 1,128,1024,8 (FlashAttention runs it with `flash_fwd_split_hdim96_fp16_sm80`, not this kernel file).

**Use the suggested configuration.** Confirmed speedup **1.3261x**; equivalent geometric-mean runtime change **-24.59%** (positive means slower).

|Compiler / option         |Baseline                 |Suggested                |
|--------------------------|-------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inlinehint-threshold|default                  |**5200**                 |
|opt --slp-min-reg-size    |default                  |**512**                  |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inline-threshold`, opt `--slp-max-reg-size`, opt `--slp-max-vf`, opt `--slp-threshold`, opt `--vectorize-slp`, llc `--nvptx-sched4reg`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim96_fp16_sm80.raw.bc -o flash_fwd_hdim96_fp16_sm80.opt.bc --inlinehint-threshold=5200 --slp-min-reg-size=512
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim96_fp16_sm80.opt.bc -o flash_fwd_hdim96_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim96_fp16_sm80.ptx -o flash_fwd_hdim96_fp16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.3261x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.3770x**; worst single workload 1.0579x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.2350x.
- Accuracy vs FP32 reference over 72 validation cases: max output error 1.94e-03 (baseline 1.94e-03), max LSE error 3.81e-05 (baseline 3.81e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 4/6 kernels in the binary ran during validation; the other 2 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 812 → 728, spill_store_bytes 556 → 536, stack_frame_bytes 624 → 640.
- Compile time: 61.3 s → 66.0 s.
- Binary: `2232b94041fff91a` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                       |Without it|Verdict            |
|---------------------------|----------|-------------------|
|--inlinehint-threshold=5200|1.0131x   |kept               |
|--slp-min-reg-size=512     |1.2160x   |kept               |
|--inline-threshold=900     |1.2350x   |removed (no effect)|

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.2350x (search winner before simplification 1.2350x).

## Coverage and all trials

Trial states: {'duplicate': 11, 'passed': 12}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags            |Result    |Search score|Confirmed|Origin  |
|---|-----------------------------|----------|------------|---------|--------|
|16 |opt:inline-threshold=900     |Pass      |1.2350x     |1.3261x  |tpe     |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|21 |opt:inlinehint-threshold=5200|Reuse #16 |1.2350x     |1.3261x  |ablation|
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|18 |opt:inlinehint-threshold=5200|Pass      |1.2348x     |1.3325x  |refine  |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|   |llc:nvptx-sched4reg          |          |            |         |        |
|6  |opt:inlinehint-threshold=5200|Pass      |1.2335x     |1.3242x  |tpe     |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|8  |opt:inlinehint-threshold=5200|Reuse #6  |1.2335x     |1.3242x  |tpe     |
|   |opt:slp-max-reg-size=512     |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|9  |opt:inlinehint-threshold=5200|Reuse #6  |1.2335x     |1.3242x  |tpe     |
|   |opt:slp-max-reg-size=512     |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|10 |opt:inlinehint-threshold=5200|Reuse #6  |1.2335x     |1.3242x  |tpe     |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|11 |opt:inlinehint-threshold=5200|Reuse #6  |1.2335x     |1.3242x  |tpe     |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|13 |opt:inline-threshold=900     |Reuse #6  |1.2335x     |1.3242x  |tpe     |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-max-reg-size=32      |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|15 |opt:inlinehint-threshold=5200|Reuse #6  |1.2335x     |1.3242x  |tpe     |
|   |opt:slp-max-reg-size=512     |          |            |         |        |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|17 |opt:inline-threshold=3600    |Reuse #6  |1.2335x     |1.3242x  |tpe     |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-max-reg-size=2048    |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|20 |opt:inline-threshold=900     |Pass      |1.2314x     |         |refine  |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |llc:nvptx-sched4reg          |          |            |         |        |
|7  |opt:inline-threshold=3600    |Pass      |1.2313x     |         |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-max-reg-size=2048    |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|19 |opt:inline-threshold=3600    |Pass      |1.2308x     |         |refine  |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-max-reg-size=2048    |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |llc:nvptx-sched4reg          |          |            |         |        |
|3  |opt:inline-threshold=3600    |Pass      |1.2295x     |         |warm    |
|   |opt:slp-max-reg-size=512     |          |            |         |        |
|2  |opt:inline-threshold=3600    |Pass      |1.2184x     |         |warm    |
|23 |opt:inlinehint-threshold=5200|Pass      |1.2160x     |         |ablation|
|22 |opt:slp-min-reg-size=512     |Pass      |1.0131x     |         |ablation|
|4  |opt:slp-max-reg-size=2048    |Pass      |1.0118x     |         |tpe     |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|12 |opt:inlinehint-threshold=81  |Reuse #4  |1.0118x     |         |tpe     |
|   |opt:slp-max-reg-size=512     |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|14 |opt:inline-threshold=56      |Pass      |1.0016x     |         |tpe     |
|   |opt:inlinehint-threshold=1300|          |            |         |        |
|   |opt:slp-max-reg-size=512     |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|1  |(defaults)                   |Reuse base|1.0000x     |         |baseline|
|5  |opt:slp-max-reg-size=32      |Reuse base|1.0000x     |         |tpe     |

Flags use short names: `opt:inline-threshold` = opt `--inline-threshold`; `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:slp-max-reg-size` = opt `--slp-max-reg-size`; `opt:slp-max-vf` = opt `--slp-max-vf`; `opt:slp-min-reg-size` = opt `--slp-min-reg-size`; `opt:slp-threshold` = opt `--slp-threshold`; `opt:vectorize-slp` = opt `--vectorize-slp`; `llc:nvptx-sched4reg` = llc `--nvptx-sched4reg`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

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
|2,128,128,8,96  |False |14.290     |12.291      |1.1559x|      |
|2,128,128,8,96  |True  |9.251      |7.243       |1.2585x|      |
|2,512,512,8,96  |False |47.408     |41.485      |1.1414x|      |
|2,512,512,8,96  |True  |45.731     |31.806      |1.4419x|      |
|2,513,769,8,96  |False |64.123     |56.998      |1.1239x|      |
|2,513,769,8,96  |True  |72.301     |56.910      |1.2707x|      |
|1,64,64,1,96    |False |10.018     |8.394       |1.1920x|yes   |
|1,64,64,1,96    |True  |6.846      |5.291       |1.3051x|yes   |
|1,1024,1024,8,96|False |74.274     |68.458      |1.0845x|yes   |
|1,1024,1024,8,96|True  |75.326     |61.112      |1.2342x|yes   |
|1,2048,2048,8,96|False |256.021    |241.994     |1.0581x|yes   |
|1,2048,2048,8,96|True  |174.530    |156.987     |1.1122x|yes   |
|8,256,256,8,96  |False |55.467     |42.110      |1.3175x|yes   |
|8,256,256,8,96  |True  |56.032     |31.800      |1.7597x|yes   |
|2,256,256,16,96 |False |29.139     |23.171      |1.2566x|yes   |
|2,256,256,16,96 |True  |30.757     |16.720      |1.8357x|yes   |
|1,1024,128,8,96 |False |19.814     |13.725      |1.4396x|yes   |
|1,1024,128,8,96 |True  |19.888     |8.082       |2.4692x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **1.0004x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inlinehint-threshold=5200` `--slp-min-reg-size=512`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3254x            |-24.55%       |1.0581x    |1.3773x      |
|2     |1.3268x            |-24.63%       |1.0579x    |1.3767x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: it is within 0.5% of the suggested configuration but uses more flags, and the simpler configuration is preferred)

Flags: `--inlinehint-threshold=5200` `--slp-min-reg-size=2048` `--nvptx-sched4reg=true`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3304x            |-24.83%       |1.0621x    |1.3871x      |
|2     |1.3346x            |-25.07%       |1.0613x    |1.3893x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inlinehint-threshold=5200` `--slp-min-reg-size=2048`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3256x            |-24.56%       |1.0585x    |1.3755x      |
|2     |1.3228x            |-24.41%       |1.0583x    |1.3709x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |84      |180 of 229     |16            |7       |
|llc  |43   |43      |82 of 82       |2             |1       |
|ptxas|13   |13      |21 of 21       |8             |0       |

Screening budget 30.0 min (`screening.minutes`): 283 of 332 candidate values compiled in 29.8 min; 49 values of 24 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 23 configurations (23 new this run, 7 answered from the knowledge base); 19 GPU evaluations; 7.0 min wall time.
- Stage cost split: opt 59.1s, llc 0.4s, ptxas 1.9s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:slp-max-reg-size, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined llc:nvptx-sched4reg by grid. Stage cache saved 10.3 min of compilation (15.9 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inline-threshold=3600` → passed 1.2184x; from best single flag in ranking (1.217x)
- Warm start `--inline-threshold=3600` `--slp-max-reg-size=512` → passed 1.2295x; from best pair in ranking (1.234x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `cf646b7cda0b7f9ebab7e698fbe299f5f488f7a912747bc35889db152331fbfc`.
- Input IR SHA256: `9acae74a471cb9a6a20d176b5717af43ad90edb750e2ed14967d4db017ded4c0`.
- Baseline cubin SHA256: `163c2d59fdfc5a833e87fa51bc09b61be6b6439656cf1e8a62b91b1a0bec766a`.
- Suggested cubin SHA256: `2232b94041fff91a1aba7090c176fcc087088afeb814e4fdbf2be6af85ee382c`.
- Tools: opt: Ubuntu LLVM version 18.1.3; llc: Ubuntu LLVM version 18.1.3; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `087918b3ceb66c74`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
