# Compiler-option results: flash_bwd_hdim64_fp16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-27 15:58:26.

优化实验结果

## Baseline settings

|Compiler / option     |Setting                  |
|----------------------|-------------------------|
|opt base arguments    |-passes=default<O3>      |
|llc base arguments    |-O3 -march=nvptx64       |
|                      |-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments  |-arch=sm_86 -O3 -v       |
|opt --inline-threshold|default                  |
|opt --slp-max-vf      |default                  |

`default` = flag omitted, so the compiler's own default applies (not disabled). Tunable options appear only where the suggested configuration changes them; every other option is at its compiler default in both builds.

Baseline compiler commands:

```bash
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/opt '-passes=default<O3>' flash_bwd_hdim64_fp16_sm80.raw.bc -o flash_bwd_hdim64_fp16_sm80.opt.bc
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_bwd_hdim64_fp16_sm80.opt.bc -o flash_bwd_hdim64_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_bwd_hdim64_fp16_sm80.ptx -o flash_bwd_hdim64_fp16_sm80.cubin
```

The reference is the default build with the settings above. Omitted flags use compiler defaults; they are not disabled.

## Suggested configuration

Workloads. A shape is `B,Sq,Sk,H` (batch, query length, key/value length, heads; the head dimension is fixed by the kernel file). Every shape runs causal and non-causal, so one shape gives 2 benchmarks.

- `default` (search): 3 shapes, 6 benchmarks: 2,128,128,8; 2,512,512,8; 2,513,769,8. Every configuration in the search is scored on these.
- `extended` (confirmation): 10 shapes, 20 benchmarks: the 3 search shapes plus 7 more. Used only for the final confirmation of the best configurations, in fresh processes.
- Unseen shapes: 7 of the `extended` shapes (14 benchmarks): 1,64,64,1; 1,1024,1024,8; 1,2048,2048,8; 8,256,256,8; 2,256,256,16; 1,128,1024,8; 1,1024,128,8. The search never measured these shapes, so their speedup shows whether the gain carries over to new inputs.

**Use the suggested configuration.** Confirmed speedup **1.7130x**; equivalent geometric-mean runtime change **-41.62%** (positive means slower).

|Compiler / option     |Baseline                 |Suggested                |
|----------------------|-------------------------|-------------------------|
|opt base arguments    |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments    |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                      |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments  |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inline-threshold|default                  |**14400**                |
|opt --slp-max-vf      |default                  |**1**                    |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inlinehint-threshold`, opt `--inline-instr-cost`, opt `--slp-min-reg-size`, opt `--slp-threshold`, opt `--vectorize-slp`, llc `--disable-nvptx-load-store-vectorizer`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/opt '-passes=default<O3>' flash_bwd_hdim64_fp16_sm80.raw.bc -o flash_bwd_hdim64_fp16_sm80.opt.bc --inline-threshold=14400 --slp-max-vf=1
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_bwd_hdim64_fp16_sm80.opt.bc -o flash_bwd_hdim64_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_bwd_hdim64_fp16_sm80.ptx -o flash_bwd_hdim64_fp16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.7130x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.7284x**; worst single workload 1.3559x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.6766x.
- Accuracy vs FP32 reference over 90 validation cases: max output error 1.19e-02 (baseline 1.19e-02), max LSE error 0.00e+00 (baseline 0.00e+00); gate: ≤ 2.0x baseline.
- Kernel coverage: 7/14 kernels in the binary ran during validation; the other 7 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 1348 → 1724, spill_store_bytes 1096 → 1068, stack_frame_bytes 864 → 312.
- Compile time: 156.6 s → 200.0 s.
- Binary: `c4ee15fef27b8112` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                    |Without it|Verdict|
|------------------------|----------|-------|
|--inline-threshold=14400|1.0495x   |kept   |
|--slp-max-vf=1          |1.5450x   |kept   |

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.6766x (search winner before simplification 1.6766x).

## Coverage and all trials

Trial states: {'duplicate': 12, 'passed': 10}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|3  |opt:inline-threshold=14400    |Pass      |1.6766x     |1.7130x  |warm    |
|   |opt:slp-max-vf=1              |          |            |         |        |
|4  |opt:inline-threshold=3600     |Reuse #3  |1.6766x     |1.7130x  |tpe     |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|5  |opt:inline-threshold=3600     |Reuse #3  |1.6766x     |1.7130x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|6  |opt:inline-threshold=3600     |Reuse #3  |1.6766x     |1.7130x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|7  |opt:inline-threshold=14400    |Reuse #3  |1.6766x     |1.7130x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|8  |opt:inline-threshold=57600    |Reuse #3  |1.6766x     |1.7130x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|9  |opt:inline-threshold=57600    |Reuse #3  |1.6766x     |1.7130x  |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|10 |opt:inline-threshold=14400    |Reuse #3  |1.6766x     |1.7130x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|12 |opt:inline-threshold=14400    |Reuse #3  |1.6766x     |1.7130x  |tpe     |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|14 |opt:inline-threshold=57600    |Reuse #3  |1.6766x     |1.7130x  |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|15 |opt:inlinehint-threshold=20800|Reuse #3  |1.6766x     |1.7130x  |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|17 |opt:inline-threshold=14400    |Reuse #3  |1.6766x     |1.7130x  |tpe     |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|21 |opt:inline-threshold=14400    |Pass      |1.6146x     |1.6568x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|19 |opt:inline-threshold=14400    |Pass      |1.6047x     |1.6419x  |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|20 |opt:inline-threshold=3600     |Pass      |1.5814x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|2  |opt:inline-threshold=14400    |Pass      |1.5450x     |         |warm    |
|18 |opt:inline-threshold=3600     |Pass      |1.5322x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|13 |opt:inline-threshold=56       |Pass      |1.3909x     |         |tpe     |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|22 |opt:slp-max-vf=1              |Pass      |1.0495x     |         |ablation|
|1  |(defaults)                    |Reuse base|1.0000x     |         |baseline|
|16 |opt:inlinehint-threshold=83200|Pass      |0.9229x     |         |tpe     |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|11 |opt:inline-threshold=56       |Pass      |0.7485x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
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
|2,128,128,8,64  |False |33.419     |23.048      |1.4524x|      |
|2,128,128,8,64  |True  |34.507     |23.882      |1.4442x|      |
|2,512,512,8,64  |False |123.624    |67.266      |1.8375x|      |
|2,512,512,8,64  |True  |122.725    |67.499      |1.8181x|      |
|2,513,769,8,64  |False |258.374    |139.749     |1.8489x|      |
|2,513,769,8,64  |True  |181.398    |105.541     |1.7196x|      |
|1,64,64,1,64    |False |23.336     |16.325      |1.4280x|yes   |
|1,64,64,1,64    |True  |21.821     |15.982      |1.3647x|yes   |
|1,1024,1024,8,64|False |204.246    |116.290     |1.7567x|yes   |
|1,1024,1024,8,64|True  |206.062    |118.200     |1.7427x|yes   |
|1,2048,2048,8,64|False |738.387    |438.592     |1.6824x|yes   |
|1,2048,2048,8,64|True  |531.750    |315.608     |1.6857x|yes   |
|8,256,256,8,64  |False |161.310    |84.427      |1.9121x|yes   |
|8,256,256,8,64  |True  |161.491    |85.190      |1.8955x|yes   |
|2,256,256,16,64 |False |83.715     |43.232      |1.9366x|yes   |
|2,256,256,16,64 |True  |81.256     |42.014      |1.9345x|yes   |
|1,128,1024,8,64 |False |56.454     |26.162      |2.1625x|yes   |
|1,128,1024,8,64 |True  |54.789     |25.376      |2.1565x|yes   |
|1,1024,128,8,64 |False |157.168    |111.930     |1.4041x|yes   |
|1,1024,128,8,64 |True  |40.203     |27.870      |1.4411x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **0.9983x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inline-threshold=14400` `--slp-max-vf=1`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.7147x            |-41.68%       |1.3647x    |1.7310x      |
|2     |1.7113x            |-41.56%       |1.3559x    |1.7257x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=14400` `--slp-max-vf=1` `--disable-nvptx-load-store-vectorizer=true`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.6602x            |-39.77%       |1.1913x    |1.6833x      |
|2     |1.6533x            |-39.52%       |1.1771x    |1.6769x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=14400` `--disable-nvptx-load-store-vectorizer=true`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.6408x            |-39.05%       |1.2100x    |1.6576x      |
|2     |1.6431x            |-39.14%       |1.2110x    |1.6604x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |112  |94      |205 of 241     |17            |7       |
|llc  |58   |58      |106 of 106     |9             |1       |
|ptxas|13   |13      |21 of 21       |9             |0       |

Screening budget 90.0 min (`screening.minutes`): 332 of 368 candidate values compiled in 88.9 min; 36 values of 19 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 22 configurations (22 new this run, 9 answered from the knowledge base); 17 GPU evaluations; 14.3 min wall time.
- Stage cost split: opt 154.4s, llc 0.4s, ptxas 1.8s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:inline-instr-cost, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined llc:disable-nvptx-load-store-vectorizer by grid. Stage cache saved 20.0 min of compilation (44.2 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inline-threshold=14400` → passed 1.5450x; from best single flag in ranking (1.549x)
- Warm start `--inline-threshold=14400` `--slp-max-vf=1` → passed 1.6766x; from best pair in ranking (1.681x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `806a1732f591e061ae008b5607b289cb3a3f29ce3e8acff4f8bd27250165d7c0`.
- Input IR SHA256: `4bcff40b53e7466ed47757ac88e2d4d2533ee875aa2ccf00e1a65c2f6d87475c`.
- Baseline cubin SHA256: `dd2225d9024696b6d92148c607cdbbda4392107518bd28628d79a1bca4ec7697`.
- Suggested cubin SHA256: `c4ee15fef27b8112e82208e46c972d638a13b6890c2a8c72a21665193296f586`.
- Tools: opt: LLVM (http://llvm.org/):; llc: LLVM (http://llvm.org/):; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `eaa00a5f60ed0e87`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
