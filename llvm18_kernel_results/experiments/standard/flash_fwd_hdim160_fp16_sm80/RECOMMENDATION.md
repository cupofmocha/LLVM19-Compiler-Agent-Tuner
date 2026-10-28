# Compiler-option results: flash_fwd_hdim160_fp16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-20 19:07:09.

优化实验结果

## Baseline settings

|Compiler / option         |Setting                  |
|--------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |
|opt --inlinehint-threshold|default                  |
|opt --slp-max-reg-size    |default                  |

`default` = flag omitted, so the compiler's own default applies (not disabled). Tunable options appear only where the suggested configuration changes them; every other option is at its compiler default in both builds.

Baseline compiler commands:

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim160_fp16_sm80.raw.bc -o flash_fwd_hdim160_fp16_sm80.opt.bc
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim160_fp16_sm80.opt.bc -o flash_fwd_hdim160_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim160_fp16_sm80.ptx -o flash_fwd_hdim160_fp16_sm80.cubin
```

The reference is the default build with the settings above. Omitted flags use compiler defaults; they are not disabled.

## Suggested configuration

Workloads. A shape is `B,Sq,Sk,H` (batch, query length, key/value length, heads; the head dimension is fixed by the kernel file). Every shape runs causal and non-causal, so one shape gives 2 benchmarks.

- `default` (search): 2 shapes, 4 benchmarks: 2,512,512,8; 2,513,769,8. Every configuration in the search is scored on these.
- `extended` (confirmation): 7 shapes, 14 benchmarks: the 2 search shapes plus 5 more. Used only for the final confirmation of the best configurations, in fresh processes.
- Unseen shapes: 5 of the `extended` shapes (10 benchmarks): 1,64,64,1; 1,2048,2048,8; 8,256,256,8; 2,256,256,16; 1,1024,128,8. The search never measured these shapes, so their speedup shows whether the gain carries over to new inputs.
- Not benchmarked: 2,128,128,8 (FlashAttention runs it with `flash_fwd_split_hdim160_fp16_sm80`, not this kernel file); 1,1024,1024,8 (FlashAttention runs it with `flash_fwd_split_hdim160_fp16_sm80`, not this kernel file); 1,128,1024,8 (FlashAttention runs it with `flash_fwd_split_hdim160_fp16_sm80`, not this kernel file).

**Use the suggested configuration.** Confirmed speedup **1.2799x**; equivalent geometric-mean runtime change **-21.87%** (positive means slower).

|Compiler / option         |Baseline                 |Suggested                |
|--------------------------|-------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inlinehint-threshold|default                  |**5200**                 |
|opt --slp-max-reg-size    |default                  |**512**                  |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inline-threshold`, opt `--slp-max-vf`, opt `--slp-min-reg-size`, opt `--slp-threshold`, opt `--vectorize-slp`, llc `--nvptx-sched4reg`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim160_fp16_sm80.raw.bc -o flash_fwd_hdim160_fp16_sm80.opt.bc --inlinehint-threshold=5200 --slp-max-reg-size=512
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim160_fp16_sm80.opt.bc -o flash_fwd_hdim160_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim160_fp16_sm80.ptx -o flash_fwd_hdim160_fp16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.2799x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.3317x**; worst single workload 1.0473x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.1585x.
- Accuracy vs FP32 reference over 48 validation cases: max output error 1.95e-03 (baseline 1.95e-03), max LSE error 4.58e-05 (baseline 4.58e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 2/4 kernels in the binary ran during validation; the other 2 use a tile configuration this GPU never selects.
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 616 → 628, spill_store_bytes 316 → 348, stack_frame_bytes 600 → 640.
- Compile time: 46.9 s → 58.1 s.
- Binary: `3c42f394fea0f602` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                       |Without it|Verdict|
|---------------------------|----------|-------|
|--inlinehint-threshold=5200|1.0087x   |kept   |
|--slp-max-reg-size=512     |1.1396x   |kept   |

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.1585x (search winner before simplification 1.1585x).

## Coverage and all trials

Trial states: {'duplicate': 11, 'passed': 9}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags            |Result    |Search score|Confirmed|Origin  |
|---|-----------------------------|----------|------------|---------|--------|
|3  |opt:inlinehint-threshold=5200|Pass      |1.1585x     |1.2799x  |warm    |
|   |opt:slp-max-reg-size=512     |          |            |         |        |
|13 |opt:inline-threshold=56      |Pass      |1.1580x     |1.2752x  |tpe     |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-max-reg-size=2048    |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|7  |opt:inlinehint-threshold=5200|Pass      |1.1453x     |1.2492x  |tpe     |
|   |opt:slp-max-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|10 |opt:inlinehint-threshold=5200|Reuse #7  |1.1453x     |1.2492x  |tpe     |
|   |opt:slp-max-reg-size=512     |          |            |         |        |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|11 |opt:inline-threshold=3600    |Reuse #7  |1.1453x     |1.2492x  |tpe     |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-max-reg-size=512     |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|15 |opt:inlinehint-threshold=5200|Reuse #7  |1.1453x     |1.2492x  |tpe     |
|   |opt:slp-max-reg-size=512     |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|17 |opt:inlinehint-threshold=5200|Pass      |1.1441x     |         |refine  |
|   |opt:slp-max-reg-size=512     |          |            |         |        |
|   |llc:nvptx-sched4reg          |          |            |         |        |
|19 |opt:inlinehint-threshold=5200|Pass      |1.1419x     |         |refine  |
|   |opt:slp-max-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |llc:nvptx-sched4reg          |          |            |         |        |
|18 |opt:inline-threshold=56      |Pass      |1.1417x     |         |refine  |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-max-reg-size=2048    |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|   |llc:nvptx-sched4reg          |          |            |         |        |
|2  |opt:inlinehint-threshold=5200|Pass      |1.1396x     |         |warm    |
|20 |opt:slp-max-reg-size=512     |Pass      |1.0087x     |         |ablation|
|4  |opt:inline-threshold=56      |Pass      |1.0059x     |         |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-max-reg-size=32      |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|5  |opt:inline-threshold=900     |Reuse #4  |1.0059x     |         |tpe     |
|   |opt:inlinehint-threshold=1300|          |            |         |        |
|   |opt:slp-max-reg-size=512     |          |            |         |        |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|6  |opt:inline-threshold=56      |Reuse #4  |1.0059x     |         |tpe     |
|   |opt:inlinehint-threshold=1300|          |            |         |        |
|   |opt:slp-max-reg-size=2048    |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|8  |opt:inline-threshold=900     |Reuse #4  |1.0059x     |         |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-max-reg-size=2048    |          |            |         |        |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|9  |opt:inlinehint-threshold=81  |Reuse #4  |1.0059x     |         |tpe     |
|   |opt:slp-max-reg-size=2048    |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|12 |opt:slp-max-reg-size=512     |Reuse #4  |1.0059x     |         |tpe     |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|14 |opt:inlinehint-threshold=81  |Reuse #4  |1.0059x     |         |tpe     |
|   |opt:slp-max-reg-size=512     |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|16 |opt:inline-threshold=900     |Reuse #4  |1.0059x     |         |tpe     |
|   |opt:inlinehint-threshold=1300|          |            |         |        |
|   |opt:slp-max-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|1  |(defaults)                   |Reuse base|1.0000x     |         |baseline|

Flags use short names: `opt:inline-threshold` = opt `--inline-threshold`; `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:slp-max-reg-size` = opt `--slp-max-reg-size`; `opt:slp-max-vf` = opt `--slp-max-vf`; `opt:slp-min-reg-size` = opt `--slp-min-reg-size`; `opt:slp-threshold` = opt `--slp-threshold`; `opt:vectorize-slp` = opt `--vectorize-slp`; `llc:nvptx-sched4reg` = llc `--nvptx-sched4reg`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

`Origin` (how the configuration was chosen for measurement):

- `baseline`: the default build (compiler defaults).
- `warm`: warm start, measured before the search: configurations already expected to be good (ranking's best flag and pair, an earlier recommendation, results of similar kernels).
- `tpe`: proposed by the TPE search.
- `refine`: grid refinement: the best search results combined with each value of the cheap llc/ptxas options.
- `ablation`: a search winner with flags reverted one at a time, to check that each flag contributes.

### Suggested configuration: 14 shape benchmarks (confirmation run 1)

Shape columns: B = batch, Sq = query length, Sk = key/value length, H = heads, D = head dimension.

|B,Sq,Sk,H,D      |Causal|Baseline µs|Suggested µs|Speedup|Unseen|
|-----------------|------|-----------|------------|-------|------|
|2,512,512,8,160  |False |69.371     |57.237      |1.2146x|      |
|2,512,512,8,160  |True  |60.523     |51.877      |1.1669x|      |
|2,513,769,8,160  |False |100.627    |84.872      |1.1853x|      |
|2,513,769,8,160  |True  |96.610     |89.936      |1.0758x|      |
|1,64,64,1,160    |False |12.963     |10.470      |1.2442x|yes   |
|1,64,64,1,160    |True  |9.045      |7.507       |1.2086x|yes   |
|1,2048,2048,8,160|False |416.107    |391.296     |1.0632x|yes   |
|1,2048,2048,8,160|True  |256.995    |246.766     |1.0473x|yes   |
|8,256,256,8,160  |False |88.203     |64.395      |1.3696x|yes   |
|8,256,256,8,160  |True  |68.645     |49.998      |1.3710x|yes   |
|2,256,256,16,160 |False |47.178     |34.446      |1.3678x|yes   |
|2,256,256,16,160 |True  |41.602     |33.722      |1.2327x|yes   |
|1,1024,128,8,160 |False |32.328     |18.630      |1.7330x|yes   |
|1,1024,128,8,160 |True  |21.970     |11.530      |1.9119x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **1.0000x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inlinehint-threshold=5200` `--slp-max-reg-size=512`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2802x            |-21.88%       |1.0473x    |1.3319x      |
|2     |1.2797x            |-21.86%       |1.0476x    |1.3315x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=56` `--inlinehint-threshold=5200` `--slp-max-reg-size=2048` `--slp-threshold=1`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2738x            |-21.49%       |1.0449x    |1.3232x      |
|2     |1.2766x            |-21.66%       |1.0470x    |1.3275x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inlinehint-threshold=5200` `--slp-max-reg-size=512` `--slp-threshold=16` `--vectorize-slp=false`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2506x            |-20.04%       |1.0415x    |1.2965x      |
|2     |1.2478x            |-19.86%       |1.0420x    |1.2926x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |108     |229 of 229     |18            |7       |
|llc  |43   |43      |82 of 82       |2             |1       |
|ptxas|13   |13      |21 of 21       |8             |0       |

Screening budget 30.0 min (`screening.minutes`): 332 of 332 candidate values compiled in 28.4 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 20 configurations (20 new this run, 8 answered from the knowledge base); 16 GPU evaluations; 4.7 min wall time.
- Stage cost split: opt 45.1s, llc 0.4s, ptxas 1.4s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:slp-max-reg-size, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined llc:nvptx-sched4reg by grid. Stage cache saved 6.0 min of compilation (11.3 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inlinehint-threshold=5200` → passed 1.1396x; from best single flag in ranking (1.141x)
- Warm start `--inlinehint-threshold=5200` `--slp-max-reg-size=512` → passed 1.1585x; from best pair in ranking (1.160x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `0dba4148da7348b01cfb6bda5707ab6c011914ddc4b9d56020626a1dabb5762b`.
- Input IR SHA256: `25ad7e285537b12274bf86981ccd6522ff71af490a93a5c06cbbbb033e826bba`.
- Baseline cubin SHA256: `b3f8d303a86eec0c4e3b0b60916699de2a0c898c610d8824b833d6b859d13b42`.
- Suggested cubin SHA256: `3c42f394fea0f602c6e7f347231aaae806b865874ba24bd05d8cd1dc861f272e`.
- Tools: opt: Ubuntu LLVM version 18.1.3; llc: Ubuntu LLVM version 18.1.3; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `bb6bd059136351ae`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
