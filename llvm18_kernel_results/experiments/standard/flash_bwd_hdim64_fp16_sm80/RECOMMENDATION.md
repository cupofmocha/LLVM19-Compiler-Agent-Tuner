# Compiler-option results: flash_bwd_hdim64_fp16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-26 15:38:19.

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

**Use the suggested configuration.** Confirmed speedup **1.7383x**; equivalent geometric-mean runtime change **-42.47%** (positive means slower).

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

- Confirmed speedup: **1.7383x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.7606x**; worst single workload 1.3834x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.6930x.
- Accuracy vs FP32 reference over 90 validation cases: max output error 1.19e-02 (baseline 1.19e-02), max LSE error 0.00e+00 (baseline 0.00e+00); gate: ≤ 2.0x baseline.
- Kernel coverage: 7/14 kernels in the binary ran during validation; the other 7 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 1420 → 2028, spill_store_bytes 1208 → 1600, stack_frame_bytes 896 → 344.
- Compile time: 248.3 s → 326.3 s.
- Binary: `11f6f82ae6dea2d6` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                    |Without it|Verdict|
|------------------------|----------|-------|
|--inline-threshold=14400|1.0581x   |kept   |
|--slp-min-reg-size=512  |1.5284x   |kept   |

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.6930x (search winner before simplification 1.6930x).

## Coverage and all trials

Trial states: {'duplicate': 11, 'passed': 11}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|3  |opt:inline-threshold=14400    |Pass      |1.6930x     |1.7383x  |warm    |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|12 |opt:inline-threshold=3600     |Reuse #3  |1.6930x     |1.7383x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|13 |opt:inline-threshold=14400    |Reuse #3  |1.6930x     |1.7383x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|16 |opt:inlinehint-threshold=20800|Reuse #3  |1.6930x     |1.7383x  |tpe     |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|20 |opt:inline-threshold=14400    |Pass      |1.6341x     |1.6827x  |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|6  |opt:inline-threshold=900      |Pass      |1.6219x     |1.6560x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|9  |opt:inline-threshold=57600    |Reuse #6  |1.6219x     |1.6560x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|10 |opt:inline-threshold=57600    |Reuse #6  |1.6219x     |1.6560x  |tpe     |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|15 |opt:inline-threshold=900      |Reuse #6  |1.6219x     |1.6560x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|17 |opt:inline-threshold=3600     |Reuse #6  |1.6219x     |1.6560x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|18 |opt:inline-threshold=3600     |Reuse #6  |1.6219x     |1.6560x  |tpe     |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|19 |opt:inline-threshold=14400    |Pass      |1.5926x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|21 |opt:inline-threshold=57600    |Pass      |1.5644x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|2  |opt:inline-threshold=14400    |Pass      |1.5284x     |         |warm    |
|14 |opt:inline-threshold=56       |Pass      |1.0581x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|22 |opt:slp-min-reg-size=512      |Reuse #14 |1.0581x     |         |ablation|
|5  |opt:inline-threshold=900      |Pass      |1.0513x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|11 |opt:inline-threshold=14400    |Reuse #5  |1.0513x     |         |tpe     |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|1  |(defaults)                    |Reuse base|1.0000x     |         |baseline|
|8  |opt:inline-threshold=56       |Pass      |0.9058x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|7  |opt:inline-threshold=56       |Pass      |0.7338x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|4  |opt:inline-threshold=56       |Pass      |0.7315x     |         |tpe     |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |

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
|2,128,128,8,64  |False |35.330     |23.794      |1.4866x|      |
|2,128,128,8,64  |True  |35.054     |23.928      |1.4645x|      |
|2,512,512,8,64  |False |125.414    |66.912      |1.8749x|      |
|2,512,512,8,64  |True  |128.222    |70.773      |1.8102x|      |
|2,513,769,8,64  |False |256.242    |139.834     |1.8315x|      |
|2,513,769,8,64  |True  |190.144    |113.046     |1.6822x|      |
|1,64,64,1,64    |False |23.373     |16.251      |1.4427x|yes   |
|1,64,64,1,64    |True  |22.552     |16.357      |1.3834x|yes   |
|1,1024,1024,8,64|False |212.442    |117.742     |1.8034x|yes   |
|1,1024,1024,8,64|True  |208.971    |118.301     |1.7646x|yes   |
|1,2048,2048,8,64|False |748.832    |423.221     |1.7689x|yes   |
|1,2048,2048,8,64|True  |534.610    |308.990     |1.7304x|yes   |
|8,256,256,8,64  |False |166.381    |86.243      |1.9304x|yes   |
|8,256,256,8,64  |True  |159.251    |83.491      |1.9064x|yes   |
|2,256,256,16,64 |False |83.840     |42.912      |1.9510x|yes   |
|2,256,256,16,64 |True  |85.707     |45.621      |1.8786x|yes   |
|1,128,1024,8,64 |False |55.978     |25.230      |2.2195x|yes   |
|1,128,1024,8,64 |True  |55.208     |25.480      |2.1670x|yes   |
|1,1024,128,8,64 |False |172.587    |118.622     |1.4557x|yes   |
|1,1024,128,8,64 |True  |38.861     |26.326      |1.4754x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **0.9999x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inline-threshold=14400` `--slp-min-reg-size=512`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.7358x            |-42.39%       |1.3834x    |1.7587x      |
|2     |1.7407x            |-42.55%       |1.3864x    |1.7624x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=14400` `--slp-min-reg-size=512` `--disable-nvptx-load-store-vectorizer=true`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.6802x            |-40.48%       |1.2231x    |1.7026x      |
|2     |1.6853x            |-40.66%       |1.2197x    |1.7111x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=57600` `--inlinehint-threshold=83200` `--slp-max-vf=1` `--slp-min-reg-size=2048`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.6541x            |-39.54%       |1.3390x    |1.6696x      |
|2     |1.6579x            |-39.68%       |1.3430x    |1.6727x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |108     |233 of 233     |20            |7       |
|llc  |53   |53      |96 of 96       |9             |1       |
|ptxas|13   |13      |21 of 21       |9             |0       |

Screening budget 90.0 min (`screening.minutes`): 350 of 350 candidate values compiled in 4.9 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 22 configurations (22 new this run, 8 answered from the knowledge base); 18 GPU evaluations; 21.2 min wall time.
- Stage cost split: opt 245.9s, llc 0.5s, ptxas 1.9s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:inline-instr-cost, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined llc:disable-nvptx-load-store-vectorizer by grid. Stage cache saved 31.3 min of compilation (71.7 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inline-threshold=14400` → passed 1.5284x; from best single flag in ranking (1.536x)
- Warm start `--inline-threshold=14400` `--slp-min-reg-size=512` → passed 1.6930x; from best pair in ranking (1.687x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `7e124aadb0e56b3f0a9b93629709a94a88331e679e04275c5a9513c1304bd3dc`.
- Input IR SHA256: `858fcb83dd3c3389614ae033d77aeb2605c17056e31c8d4c394503d20e37a3dc`.
- Baseline cubin SHA256: `a207fbd5c6c8925700436697fa8d5301d16d5dcad764b3fa8ed9e13993495a73`.
- Suggested cubin SHA256: `11f6f82ae6dea2d6a44562ea86d2d5045faa04c12067620dbdc678b8909a3e72`.
- Tools: opt: Ubuntu LLVM version 18.1.3; llc: Ubuntu LLVM version 18.1.3; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `40a21f7ac2af694d`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
