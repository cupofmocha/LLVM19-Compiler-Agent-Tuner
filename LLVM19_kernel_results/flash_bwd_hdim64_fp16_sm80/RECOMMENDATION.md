# Compiler-option results: flash_bwd_hdim64_fp16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-28 15:26:32.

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

**Use the suggested configuration.** Confirmed speedup **1.7421x**; equivalent geometric-mean runtime change **-42.60%** (positive means slower).

|Compiler / option     |Baseline                 |Suggested                |
|----------------------|-------------------------|-------------------------|
|opt base arguments    |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments    |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                      |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments  |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inline-threshold|default                  |**3600**                 |
|opt --slp-max-vf      |default                  |**1**                    |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inlinehint-threshold`, opt `--inline-instr-cost`, opt `--slp-min-reg-size`, opt `--slp-threshold`, opt `--vectorize-slp`, llc `--disable-nvptx-load-store-vectorizer`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/opt '-passes=default<O3>' flash_bwd_hdim64_fp16_sm80.raw.bc -o flash_bwd_hdim64_fp16_sm80.opt.bc --inline-threshold=3600 --slp-max-vf=1
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_bwd_hdim64_fp16_sm80.opt.bc -o flash_bwd_hdim64_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_bwd_hdim64_fp16_sm80.ptx -o flash_bwd_hdim64_fp16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.7421x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.7621x**; worst single workload 1.3808x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.6945x.
- Accuracy vs FP32 reference over 90 validation cases: max output error 1.19e-02 (baseline 1.19e-02), max LSE error 0.00e+00 (baseline 0.00e+00); gate: ≤ 2.0x baseline.
- Kernel coverage: 7/14 kernels in the binary ran during validation; the other 7 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 1352 → 1508, spill_store_bytes 1116 → 912, stack_frame_bytes 872 → 248.
- Compile time: 154.2 s → 195.5 s.
- Binary: `41f03f7b31fe5d89` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                   |Without it|Verdict|
|-----------------------|----------|-------|
|--inline-threshold=3600|1.0498x   |kept   |
|--slp-max-vf=1         |1.5686x   |kept   |

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.6945x (search winner before simplification 1.6945x).

## Coverage and all trials

Trial states: {'duplicate': 16, 'passed': 6}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|3  |opt:inline-threshold=3600     |Pass      |1.6945x     |1.7421x  |warm    |
|   |opt:slp-max-vf=1              |          |            |         |        |
|4  |opt:inline-threshold=900      |Reuse #3  |1.6945x     |1.7421x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|6  |opt:inline-threshold=57600    |Reuse #3  |1.6945x     |1.7421x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|8  |opt:inline-threshold=56       |Reuse #3  |1.6945x     |1.7421x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|10 |opt:inline-threshold=3600     |Reuse #3  |1.6945x     |1.7421x  |tpe     |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|11 |opt:inline-threshold=3600     |Reuse #3  |1.6945x     |1.7421x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|13 |opt:inline-threshold=3600     |Reuse #3  |1.6945x     |1.7421x  |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|15 |opt:inline-threshold=900      |Reuse #3  |1.6945x     |1.7421x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|17 |opt:inline-threshold=57600    |Reuse #3  |1.6945x     |1.7421x  |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|18 |opt:inline-threshold=3600     |Reuse #3  |1.6945x     |1.7421x  |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|19 |opt:inline-threshold=3600     |Pass      |1.6350x     |1.6784x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|20 |opt:inline-threshold=3600     |Pass      |1.6129x     |1.6648x  |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|2  |opt:inline-threshold=3600     |Pass      |1.5686x     |         |warm    |
|12 |opt:inline-threshold=3600     |Reuse #2  |1.5686x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|5  |opt:inline-threshold=900      |Pass      |1.0498x     |         |tpe     |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|7  |opt:inlinehint-threshold=81   |Reuse #5  |1.0498x     |         |tpe     |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|9  |opt:inlinehint-threshold=5200 |Reuse #5  |1.0498x     |         |tpe     |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|14 |opt:inline-threshold=14400    |Reuse #5  |1.0498x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|16 |opt:inline-threshold=56       |Reuse #5  |1.0498x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|22 |opt:slp-max-vf=1              |Reuse #5  |1.0498x     |         |ablation|
|21 |opt:inline-threshold=900      |Pass      |1.0234x     |         |refine  |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|1  |(defaults)                    |Reuse base|1.0000x     |         |baseline|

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
|2,128,128,8,64  |False |33.430     |22.707      |1.4752x|      |
|2,128,128,8,64  |True  |33.850     |23.210      |1.4585x|      |
|2,512,512,8,64  |False |129.277    |71.390      |1.8109x|      |
|2,512,512,8,64  |True  |122.118    |65.797      |1.8557x|      |
|2,513,769,8,64  |False |252.442    |136.618     |1.8493x|      |
|2,513,769,8,64  |True  |182.323    |103.272     |1.7669x|      |
|1,64,64,1,64    |False |22.194     |15.685      |1.4112x|yes   |
|1,64,64,1,64    |True  |22.494     |16.272      |1.3808x|yes   |
|1,1024,1024,8,64|False |204.976    |114.386     |1.7922x|yes   |
|1,1024,1024,8,64|True  |206.526    |117.930     |1.7681x|yes   |
|1,2048,2048,8,64|False |733.792    |428.398     |1.7129x|yes   |
|1,2048,2048,8,64|True  |525.539    |303.510     |1.7310x|yes   |
|8,256,256,8,64  |False |160.960    |83.464      |1.9307x|yes   |
|8,256,256,8,64  |True  |158.117    |81.424      |1.9425x|yes   |
|2,256,256,16,64 |False |83.128     |42.051      |1.9729x|yes   |
|2,256,256,16,64 |True  |80.898     |41.325      |1.9532x|yes   |
|1,128,1024,8,64 |False |54.640     |24.374      |2.2492x|yes   |
|1,128,1024,8,64 |True  |54.446     |24.790      |2.1943x|yes   |
|1,1024,128,8,64 |False |159.112    |110.430     |1.4411x|yes   |
|1,1024,128,8,64 |True  |38.499     |26.155      |1.4715x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **0.9960x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inline-threshold=3600` `--slp-max-vf=1`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.7410x            |-42.56%       |1.3808x    |1.7615x      |
|2     |1.7433x            |-42.64%       |1.3819x    |1.7626x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=3600` `--slp-max-vf=1` `--disable-nvptx-load-store-vectorizer=true`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.6715x            |-40.17%       |1.2099x    |1.6900x      |
|2     |1.6853x            |-40.66%       |1.2187x    |1.7080x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=3600` `--disable-nvptx-load-store-vectorizer=true`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.6635x            |-39.89%       |1.2501x    |1.6819x      |
|2     |1.6660x            |-39.98%       |1.2415x    |1.6829x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |112  |112     |241 of 241     |21            |7       |
|llc  |60   |60      |109 of 109     |9             |1       |
|ptxas|13   |13      |21 of 21       |9             |0       |

Screening budget 90.0 min (`screening.minutes`): 371 of 371 candidate values compiled in 13.0 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 22 configurations (22 new this run, 9 answered from the knowledge base); 13 GPU evaluations; 13.6 min wall time.
- Stage cost split: opt 152.1s, llc 0.4s, ptxas 1.7s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:inline-instr-cost, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined llc:disable-nvptx-load-store-vectorizer by grid. Stage cache saved 20.0 min of compilation (44.3 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inline-threshold=3600` → passed 1.5686x; from best single flag in ranking (1.569x)
- Warm start `--inline-threshold=3600` `--slp-max-vf=1` → passed 1.6945x; from best pair in ranking (1.692x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `840ffd7d1298a0928b7cf99f0b2810686c86228cb8f7ceb502e17bb794f053eb`.
- Input IR SHA256: `559200c61ad37f8dc17a852f61974d31368a3f2d7d15a2bc586c31fd7c33bc79`.
- Baseline cubin SHA256: `3506571d584f60ecd6ce7cb1643dbc789a4ca2c7eef8a18cdba4e6a7ab4e84bb`.
- Suggested cubin SHA256: `41f03f7b31fe5d89375a59219a32d64a35ced309fd3ccec149a199492dd15299`.
- Tools: opt: LLVM (http://llvm.org/):; llc: LLVM (http://llvm.org/):; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `1c96728939a5e6cd`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
