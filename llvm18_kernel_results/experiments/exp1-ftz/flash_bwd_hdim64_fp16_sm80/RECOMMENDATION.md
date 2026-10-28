# Compiler-option results: flash_bwd_hdim64_fp16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-26 23:12:08.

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
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_bwd_hdim64_fp16_sm80.raw.bc -o flash_bwd_hdim64_fp16_sm80.opt.bc
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_bwd_hdim64_fp16_sm80.opt.bc -o flash_bwd_hdim64_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_bwd_hdim64_fp16_sm80.ptx -o flash_bwd_hdim64_fp16_sm80.cubin
```

The reference is the default build with the settings above. Omitted flags use compiler defaults; they are not disabled.

## Suggested configuration

Workloads. A shape is `B,Sq,Sk,H` (batch, query length, key/value length, heads; the head dimension is fixed by the kernel file). Every shape runs causal and non-causal, so one shape gives 2 benchmarks.

- `default` (search): 3 shapes, 6 benchmarks: 2,128,128,8; 2,512,512,8; 2,513,769,8. Every configuration in the search is scored on these.
- `extended` (confirmation): 10 shapes, 20 benchmarks: the 3 search shapes plus 7 more. Used only for the final confirmation of the best configurations, in fresh processes.
- Unseen shapes: 7 of the `extended` shapes (14 benchmarks): 1,64,64,1; 1,1024,1024,8; 1,2048,2048,8; 8,256,256,8; 2,256,256,16; 1,128,1024,8; 1,1024,128,8. The search never measured these shapes, so their speedup shows whether the gain carries over to new inputs.

**Use the suggested configuration.** Confirmed speedup **1.7372x**; equivalent geometric-mean runtime change **-42.44%** (positive means slower).

|Compiler / option     |Baseline                 |Suggested                |
|----------------------|-------------------------|-------------------------|
|opt base arguments    |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments    |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                      |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments  |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inline-threshold|default                  |**14400**                |
|opt --slp-min-reg-size|default                  |**512**                  |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inlinehint-threshold`, opt `--inline-instr-cost`, opt `--slp-max-vf`, opt `--slp-threshold`, opt `--vectorize-slp`, llc `--disable-nvptx-load-store-vectorizer`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_bwd_hdim64_fp16_sm80.raw.bc -o flash_bwd_hdim64_fp16_sm80.opt.bc --inline-threshold=14400 --slp-min-reg-size=512
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_bwd_hdim64_fp16_sm80.opt.bc -o flash_bwd_hdim64_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_bwd_hdim64_fp16_sm80.ptx -o flash_bwd_hdim64_fp16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.7372x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.7552x**; worst single workload 1.3890x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.6990x.
- Accuracy vs FP32 reference over 90 validation cases: max output error 1.19e-02 (baseline 1.19e-02), max LSE error 0.00e+00 (baseline 0.00e+00); gate: ≤ 2.0x baseline.
- Kernel coverage: 7/14 kernels in the binary ran during validation; the other 7 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 1420 → 2076, spill_store_bytes 1208 → 1556, stack_frame_bytes 904 → 360.
- Compile time: 254.1 s → 322.9 s.
- Binary: `eb890d03a4d37e89` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                    |Without it|Verdict|
|------------------------|----------|-------|
|--inline-threshold=14400|1.0575x   |kept   |
|--slp-min-reg-size=512  |1.5573x   |kept   |

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.6990x (search winner before simplification 1.6990x).

## Coverage and all trials

Trial states: {'duplicate': 13, 'passed': 9}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|3  |opt:inline-threshold=14400    |Pass      |1.6990x     |1.7372x  |warm    |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|14 |opt:inline-threshold=14400    |Reuse #3  |1.6990x     |1.7372x  |tpe     |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|17 |opt:inline-threshold=14400    |Reuse #3  |1.6990x     |1.7372x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|20 |opt:inline-threshold=14400    |Pass      |1.6497x     |1.6885x  |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|8  |opt:inline-threshold=3600     |Pass      |1.6369x     |1.6622x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|9  |opt:inline-threshold=14400    |Reuse #8  |1.6369x     |1.6622x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|10 |opt:inline-threshold=57600    |Reuse #8  |1.6369x     |1.6622x  |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|11 |opt:inline-threshold=14400    |Reuse #8  |1.6369x     |1.6622x  |tpe     |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|12 |opt:inline-threshold=14400    |Reuse #8  |1.6369x     |1.6622x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|13 |opt:inline-threshold=56       |Reuse #8  |1.6369x     |1.6622x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|16 |opt:inline-threshold=3600     |Reuse #8  |1.6369x     |1.6622x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|18 |opt:inline-threshold=3600     |Reuse #8  |1.6369x     |1.6622x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|19 |opt:inline-threshold=14400    |Pass      |1.6093x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|21 |opt:inline-threshold=56       |Pass      |1.5734x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|2  |opt:inline-threshold=14400    |Pass      |1.5573x     |         |warm    |
|22 |opt:slp-min-reg-size=512      |Pass      |1.0575x     |         |ablation|
|4  |opt:inline-threshold=900      |Pass      |1.0509x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|5  |opt:inlinehint-threshold=81   |Reuse #4  |1.0509x     |         |tpe     |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|6  |opt:inlinehint-threshold=1300 |Reuse #4  |1.0509x     |         |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|15 |opt:inline-threshold=900      |Reuse #4  |1.0509x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|1  |(defaults)                    |Reuse base|1.0000x     |         |baseline|
|7  |opt:inline-threshold=56       |Pass      |0.7298x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |

Flags use short names: `opt:inline-threshold` = opt `--inline-threshold`; `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:inline-instr-cost` = opt `--inline-instr-cost`; `opt:slp-max-vf` = opt `--slp-max-vf`; `opt:slp-min-reg-size` = opt `--slp-min-reg-size`; `opt:slp-threshold` = opt `--slp-threshold`; `opt:vectorize-slp` = opt `--vectorize-slp`; `llc:disable-nvptx-load-store-vectorizer` = llc `--disable-nvptx-load-store-vectorizer`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

`Origin` (how the configuration was chosen for measurement):

- `baseline`: the default build (compiler defaults).
- `warm`: warm start, measured before the search: configurations already expected to be good (ranking's best flag and pair, an earlier recommendation, results of similar kernels).
- `tpe`: proposed by the TPE search.
- `refine`: grid refinement: the best search results combined with each value of the cheap llc/ptxas options.
- `ablation`: a search winner with flags reverted one at a time, to check that each flag contributes.

### Suggested configuration: 20 shape benchmarks (confirmation run 1)

Shape columns: B = batch, Sq = query length, Sk = key/value length, H = heads, D = head dimension.

|B,Sq,Sk,H,D     |Causal|Baseline µs|Suggested µs|Speedup|Unseen|
|----------------|------|-----------|------------|-------|------|
|2,128,128,8,64  |False |34.312     |23.126      |1.4851x|      |
|2,128,128,8,64  |True  |35.464     |24.253      |1.4610x|      |
|2,512,512,8,64  |False |125.278    |66.787      |1.8745x|      |
|2,512,512,8,64  |True  |123.474    |68.048      |1.8139x|      |
|2,513,769,8,64  |False |251.789    |134.749     |1.8690x|      |
|2,513,769,8,64  |True  |185.067    |105.875     |1.7481x|      |
|1,64,64,1,64    |False |23.845     |16.331      |1.4566x|yes   |
|1,64,64,1,64    |True  |22.538     |16.205      |1.3905x|yes   |
|1,1024,1024,8,64|False |208.538    |114.086     |1.8270x|yes   |
|1,1024,1024,8,64|True  |212.693    |121.421     |1.7509x|yes   |
|1,2048,2048,8,64|False |750.302    |425.130     |1.7644x|yes   |
|1,2048,2048,8,64|True  |536.195    |309.155     |1.7342x|yes   |
|8,256,256,8,64  |False |162.835    |84.034      |1.9368x|yes   |
|8,256,256,8,64  |True  |160.662    |85.346      |1.8840x|yes   |
|2,256,256,16,64 |False |84.107     |43.341      |1.9398x|yes   |
|2,256,256,16,64 |True  |81.546     |43.544      |1.8732x|yes   |
|1,128,1024,8,64 |False |56.699     |25.899      |2.2014x|yes   |
|1,128,1024,8,64 |True  |59.320     |28.603      |2.0720x|yes   |
|1,1024,128,8,64 |False |160.648    |109.070     |1.4735x|yes   |
|1,1024,128,8,64 |True  |40.165     |27.123      |1.4797x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **0.9988x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inline-threshold=14400` `--slp-min-reg-size=512`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.7377x            |-42.45%       |1.3905x    |1.7543x      |
|2     |1.7367x            |-42.42%       |1.3890x    |1.7562x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=14400` `--slp-min-reg-size=512` `--disable-nvptx-load-store-vectorizer=true`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.6853x            |-40.67%       |1.2303x    |1.7065x      |
|2     |1.6917x            |-40.89%       |1.2208x    |1.7154x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=56` `--inlinehint-threshold=5200` `--slp-min-reg-size=2048`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.6621x            |-39.83%       |1.3466x    |1.6762x      |
|2     |1.6623x            |-39.84%       |1.3439x    |1.6755x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |56      |127 of 233     |14            |7       |
|llc  |53   |53      |96 of 96       |9             |1       |
|ptxas|13   |13      |21 of 21       |9             |0       |

Screening budget 90.0 min (`screening.minutes`): 244 of 350 candidate values compiled in 96.7 min; 106 values of 53 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 22 configurations (22 new this run, 8 answered from the knowledge base); 16 GPU evaluations; 21.3 min wall time.
- Stage cost split: opt 251.8s, llc 0.5s, ptxas 1.8s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:inline-instr-cost, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined llc:disable-nvptx-load-store-vectorizer by grid. Stage cache saved 32.0 min of compilation (72.1 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inline-threshold=14400` → passed 1.5573x; from best single flag in ranking (1.555x)
- Warm start `--inline-threshold=14400` `--slp-min-reg-size=512` → passed 1.6990x; from best pair in ranking (1.706x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `7794acbf6e31cf30f3b9c4c9b10387b0c5dfba09d01145e8a706d768441ed09f`.
- Input IR SHA256: `7ea192bb19091861c8c9e2667814b2b2ce81114d280545d40f0de9482b170977`.
- Baseline cubin SHA256: `26732e88be757c599f508df0cb3a43525c24e315b25c4f41cf0c63eafe7adf9e`.
- Suggested cubin SHA256: `eb890d03a4d37e891ac8102d197d2e6099f12261f45a5a738d2f7af8d7cd6e64`.
- Tools: opt: Ubuntu LLVM version 18.1.3; llc: Ubuntu LLVM version 18.1.3; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `4cf99da5a182c332`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
