# Compiler-option results: flash_fwd_hdim96_bf16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-21 15:28:15.

优化实验结果

## Baseline settings

|Compiler / option         |Setting                  |
|--------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |
|opt --inlinehint-threshold|default                  |
|opt --slp-max-vf          |default                  |
|llc --nvptx-sched4reg     |default                  |

`default` = flag omitted, so the compiler's own default applies (not disabled). Tunable options appear only where the suggested configuration changes them; every other option is at its compiler default in both builds.

Baseline compiler commands:

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim96_bf16_sm80.raw.bc -o flash_fwd_hdim96_bf16_sm80.opt.bc
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim96_bf16_sm80.opt.bc -o flash_fwd_hdim96_bf16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim96_bf16_sm80.ptx -o flash_fwd_hdim96_bf16_sm80.cubin
```

The reference is the default build with the settings above. Omitted flags use compiler defaults; they are not disabled.

## Suggested configuration

Workloads. A shape is `B,Sq,Sk,H` (batch, query length, key/value length, heads; the head dimension is fixed by the kernel file). Every shape runs causal and non-causal, so one shape gives 2 benchmarks.

- `default` (search): 3 shapes, 6 benchmarks: 2,128,128,8; 2,512,512,8; 2,513,769,8. Every configuration in the search is scored on these.
- `extended` (confirmation): 9 shapes, 18 benchmarks: the 3 search shapes plus 6 more. Used only for the final confirmation of the best configurations, in fresh processes.
- Unseen shapes: 6 of the `extended` shapes (12 benchmarks): 1,64,64,1; 1,1024,1024,8; 1,2048,2048,8; 8,256,256,8; 2,256,256,16; 1,1024,128,8. The search never measured these shapes, so their speedup shows whether the gain carries over to new inputs.
- Not benchmarked: 1,128,1024,8 (FlashAttention runs it with `flash_fwd_split_hdim96_bf16_sm80`, not this kernel file).

**Use the suggested configuration.** Confirmed speedup **1.3318x**; equivalent geometric-mean runtime change **-24.92%** (positive means slower).

|Compiler / option         |Baseline                 |Suggested                |
|--------------------------|-------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inlinehint-threshold|default                  |**5200**                 |
|opt --slp-max-vf          |default                  |**1**                    |
|llc --nvptx-sched4reg     |default                  |**true**                 |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inline-threshold`, opt `--slp-max-reg-size`, opt `--slp-min-reg-size`, opt `--slp-threshold`, opt `--vectorize-slp`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim96_bf16_sm80.raw.bc -o flash_fwd_hdim96_bf16_sm80.opt.bc --inlinehint-threshold=5200 --slp-max-vf=1
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim96_bf16_sm80.opt.bc -o flash_fwd_hdim96_bf16_sm80.ptx --nvptx-sched4reg=true
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim96_bf16_sm80.ptx -o flash_fwd_hdim96_bf16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.3318x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.3856x**; worst single workload 1.0544x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.2328x.
- Accuracy vs FP32 reference over 72 validation cases: max output error 1.54e-02 (baseline 1.54e-02), max LSE error 1.91e-05 (baseline 1.91e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 4/6 kernels in the binary ran during validation; the other 2 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 812 → 644, spill_store_bytes 556 → 464, stack_frame_bytes 624 → 656.
- Compile time: 63.4 s → 77.8 s.
- Binary: `9277e44b84ff134d` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                   |Without it|Verdict            |
|-----------------------|----------|-------------------|
|--inline-threshold=3600|1.0144x   |kept               |
|--slp-min-reg-size=512 |1.2167x   |kept               |
|--nvptx-sched4reg=true |1.2328x   |removed (no effect)|
|--slp-max-reg-size=32  |1.2328x   |removed (no effect)|
|--slp-max-vf=16        |1.2328x   |removed (no effect)|

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.2328x (search winner before simplification 1.2364x).

The final choice differs from this table: in the confirmation runs a configuration with fewer flags performed within the same tolerance, so the simpler one was recommended (see the confirmation section).

## Coverage and all trials

Trial states: {'duplicate': 16, 'passed': 10}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags            |Result    |Search score|Confirmed|Origin  |
|---|-----------------------------|----------|------------|---------|--------|
|21 |opt:inline-threshold=3600    |Pass      |1.2364x     |         |refine  |
|   |opt:slp-max-reg-size=32      |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |llc:nvptx-sched4reg          |          |            |         |        |
|5  |opt:inline-threshold=3600    |Pass      |1.2332x     |1.3223x  |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-max-reg-size=32      |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|11 |opt:inline-threshold=3600    |Reuse #5  |1.2332x     |1.3223x  |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-max-reg-size=32      |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|13 |opt:inline-threshold=3600    |Reuse #5  |1.2332x     |1.3223x  |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-max-reg-size=32      |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|14 |opt:inline-threshold=3600    |Reuse #5  |1.2332x     |1.3223x  |tpe     |
|   |opt:inlinehint-threshold=1300|          |            |         |        |
|   |opt:slp-max-reg-size=2048    |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|15 |opt:inline-threshold=3600    |Reuse #5  |1.2332x     |1.3223x  |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|17 |opt:inline-threshold=3600    |Reuse #5  |1.2332x     |1.3223x  |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-max-reg-size=32      |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|16 |opt:inline-threshold=3600    |Pass      |1.2328x     |1.3241x  |tpe     |
|   |opt:slp-max-reg-size=32      |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|23 |opt:inline-threshold=3600    |Reuse #16 |1.2328x     |1.3241x  |ablation|
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|24 |opt:inline-threshold=3600    |Reuse #16 |1.2328x     |1.3241x  |ablation|
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|20 |opt:inlinehint-threshold=5200|Pass      |1.2324x     |1.3318x  |refine  |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |llc:nvptx-sched4reg          |          |            |         |        |
|19 |opt:inline-threshold=3600    |Pass      |1.2282x     |         |refine  |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |llc:nvptx-sched4reg          |          |            |         |        |
|3  |opt:inlinehint-threshold=5200|Pass      |1.2239x     |         |warm    |
|   |opt:slp-max-vf=1             |          |            |         |        |
|4  |opt:inline-threshold=3600    |Reuse #3  |1.2239x     |         |tpe     |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-max-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|7  |opt:inline-threshold=3600    |Reuse #3  |1.2239x     |         |tpe     |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:slp-max-reg-size=2048    |          |            |         |        |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|25 |opt:inline-threshold=3600    |Pass      |1.2167x     |         |ablation|
|2  |opt:inlinehint-threshold=5200|Pass      |1.2163x     |         |warm    |
|22 |opt:slp-max-reg-size=32      |Pass      |1.0144x     |         |ablation|
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|26 |opt:slp-min-reg-size=512     |Reuse #22 |1.0144x     |         |ablation|
|6  |opt:inline-threshold=56      |Pass      |1.0133x     |         |tpe     |
|   |opt:inlinehint-threshold=1300|          |            |         |        |
|   |opt:slp-max-reg-size=512     |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|8  |opt:slp-max-reg-size=32      |Reuse #6  |1.0133x     |         |tpe     |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|9  |opt:inline-threshold=900     |Reuse #6  |1.0133x     |         |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-max-reg-size=2048    |          |            |         |        |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|10 |opt:inline-threshold=900     |Reuse #6  |1.0133x     |         |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-max-reg-size=32      |          |            |         |        |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|12 |opt:inline-threshold=56      |Reuse #6  |1.0133x     |         |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-max-reg-size=32      |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|18 |opt:inline-threshold=56      |Reuse #6  |1.0133x     |         |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:slp-max-reg-size=32      |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|1  |(defaults)                   |Reuse base|1.0000x     |         |baseline|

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
|2,128,128,8,96  |False |14.610     |12.486      |1.1684x|      |
|2,128,128,8,96  |True  |9.790      |7.851       |1.2573x|      |
|2,512,512,8,96  |False |43.642     |37.254      |1.1687x|      |
|2,512,512,8,96  |True  |45.693     |31.403      |1.4553x|      |
|2,513,769,8,96  |False |68.443     |60.818      |1.1258x|      |
|2,513,769,8,96  |True  |67.496     |54.486      |1.2378x|      |
|1,64,64,1,96    |False |9.325      |7.688       |1.2142x|yes   |
|1,64,64,1,96    |True  |6.752      |5.278       |1.2765x|yes   |
|1,1024,1024,8,96|False |82.440     |76.117      |1.0858x|yes   |
|1,1024,1024,8,96|True  |75.533     |61.403      |1.2280x|yes   |
|1,2048,2048,8,96|False |255.677    |242.194     |1.0554x|yes   |
|1,2048,2048,8,96|True  |181.390    |162.005     |1.1148x|yes   |
|8,256,256,8,96  |False |55.195     |41.094      |1.3423x|yes   |
|8,256,256,8,96  |True  |56.469     |32.186      |1.7547x|yes   |
|2,256,256,16,96 |False |29.768     |23.046      |1.2929x|yes   |
|2,256,256,16,96 |True  |30.685     |16.267      |1.8922x|yes   |
|1,1024,128,8,96 |False |19.720     |13.517      |1.4602x|yes   |
|1,1024,128,8,96 |True  |20.133     |8.346       |2.4070x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **1.0011x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inlinehint-threshold=5200` `--slp-max-vf=1` `--nvptx-sched4reg=true`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3308x            |-24.86%       |1.0554x    |1.3836x      |
|2     |1.3329x            |-24.97%       |1.0544x    |1.3876x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=3600` `--slp-min-reg-size=512`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3256x            |-24.56%       |1.0571x    |1.3746x      |
|2     |1.3227x            |-24.40%       |1.0576x    |1.3727x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=3600` `--inlinehint-threshold=81` `--slp-max-vf=16` `--slp-min-reg-size=512` `--slp-threshold=16`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3216x            |-24.33%       |1.0573x    |1.3700x      |
|2     |1.3229x            |-24.41%       |1.0579x    |1.3708x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |81      |173 of 229     |15            |7       |
|llc  |43   |43      |82 of 82       |2             |1       |
|ptxas|13   |13      |21 of 21       |8             |0       |

Screening budget 30.0 min (`screening.minutes`): 276 of 332 candidate values compiled in 29.5 min; 56 values of 27 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 26 configurations (26 new this run, 7 answered from the knowledge base); 17 GPU evaluations; 9.3 min wall time.
- Stage cost split: opt 61.1s, llc 0.4s, ptxas 1.9s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:slp-max-reg-size, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined llc:nvptx-sched4reg by grid. Stage cache saved 9.6 min of compilation (20.4 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inlinehint-threshold=5200` → passed 1.2163x; from best single flag in ranking (1.219x)
- Warm start `--inlinehint-threshold=5200` `--slp-max-vf=1` → passed 1.2239x; from best pair in ranking (1.234x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `85bfd13935412bc61db6a9e8ec45a8bd9bbe378a7480931bc0fe4ba91b511009`.
- Input IR SHA256: `ebe38c697775cedefed0c4b5e44d5d4a81e3f294b1a7b2d0a5c27a43bb349c32`.
- Baseline cubin SHA256: `240bf36f2ecc12a49cd069b3b95f238c834cc7c1bda6d30ea63f40593e604534`.
- Suggested cubin SHA256: `9277e44b84ff134d18eda5ebfe232114b376ebf9b6be8ece91cdc51c8cda66bd`.
- Tools: opt: Ubuntu LLVM version 18.1.3; llc: Ubuntu LLVM version 18.1.3; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `087918b3ceb66c74`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
