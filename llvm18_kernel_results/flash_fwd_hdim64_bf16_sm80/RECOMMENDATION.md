# Compiler-option results: flash_fwd_hdim64_bf16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-20 16:32:18.

优化实验结果

## Baseline settings

|Compiler / option         |Setting                  |
|--------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |
|opt --inlinehint-threshold|default                  |
|opt --inline-instr-cost   |default                  |
|opt --vectorize-slp       |default                  |
|opt --pragma-unroll-      |default                  |
|threshold                 |                         |

`default` = flag omitted, so the compiler's own default applies (not disabled). Tunable options appear only where the suggested configuration changes them; every other option is at its compiler default in both builds.

Baseline compiler commands:

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim64_bf16_sm80.raw.bc -o flash_fwd_hdim64_bf16_sm80.opt.bc
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim64_bf16_sm80.opt.bc -o flash_fwd_hdim64_bf16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim64_bf16_sm80.ptx -o flash_fwd_hdim64_bf16_sm80.cubin
```

The reference is the default build with the settings above. Omitted flags use compiler defaults; they are not disabled.

## Suggested configuration

Workloads. A shape is `B,Sq,Sk,H` (batch, query length, key/value length, heads; the head dimension is fixed by the kernel file). Every shape runs causal and non-causal, so one shape gives 2 benchmarks.

- `default` (search): 3 shapes, 6 benchmarks: 2,128,128,8; 2,512,512,8; 2,513,769,8. Every configuration in the search is scored on these.
- `extended` (confirmation): 9 shapes, 18 benchmarks: the 3 search shapes plus 6 more. Used only for the final confirmation of the best configurations, in fresh processes.
- Unseen shapes: 6 of the `extended` shapes (12 benchmarks): 1,64,64,1; 1,1024,1024,8; 1,2048,2048,8; 8,256,256,8; 2,256,256,16; 1,1024,128,8. The search never measured these shapes, so their speedup shows whether the gain carries over to new inputs.
- Not benchmarked: 1,128,1024,8 (FlashAttention runs it with `flash_fwd_split_hdim64_bf16_sm80`, not this kernel file).

**Use the suggested configuration.** Confirmed speedup **1.3853x**; equivalent geometric-mean runtime change **-27.82%** (positive means slower).

|Compiler / option         |Baseline                 |Suggested                |
|--------------------------|-------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inlinehint-threshold|default                  |**5200**                 |
|opt --inline-instr-cost   |default                  |**1**                    |
|opt --vectorize-slp       |default                  |**false**                |
|opt --pragma-unroll-      |default                  |**65536**                |
|threshold                 |                         |                         |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--slp-max-vf`, opt `--slp-min-reg-size`, opt `--slp-threshold`, llc `--disable-lsr`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim64_bf16_sm80.raw.bc -o flash_fwd_hdim64_bf16_sm80.opt.bc --inlinehint-threshold=5200 --inline-instr-cost=1 --vectorize-slp=false --pragma-unroll-threshold=65536
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim64_bf16_sm80.opt.bc -o flash_fwd_hdim64_bf16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim64_bf16_sm80.ptx -o flash_fwd_hdim64_bf16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.3853x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.4007x**; worst single workload 1.1032x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.3536x.
- Accuracy vs FP32 reference over 84 validation cases: max output error 1.56e-02 (baseline 1.56e-02), max LSE error 1.91e-05 (baseline 1.91e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 4/4 kernels in the binary ran during validation.
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 1652 → 1016, spill_store_bytes 1340 → 912, stack_frame_bytes 784 → 200.
- Compile time: 42.2 s → 43.0 s.
- Binary: `5b039f0fbddd81a8` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                           |Without it|Verdict            |
|-------------------------------|----------|-------------------|
|--inlinehint-threshold=5200    |1.0840x   |kept               |
|--inline-instr-cost=1          |1.3011x   |kept               |
|--vectorize-slp=false          |1.2166x   |kept               |
|--pragma-unroll-threshold=65536|1.3176x   |kept               |
|--disable-lsr=true             |1.3536x   |removed (no effect)|
|--slp-max-vf=16                |1.3536x   |removed (no effect)|
|--slp-min-reg-size=2048        |1.3536x   |removed (no effect)|

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.3536x (search winner before simplification 1.3538x).

## Coverage and all trials

Trial states: {'duplicate': 14, 'passed': 14}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags            |Result    |Search score|Confirmed|Origin  |
|---|-----------------------------|----------|------------|---------|--------|
|21 |opt:inlinehint-threshold=5200|Pass      |1.3538x     |         |refine  |
|   |opt:inline-instr-cost=1      |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|   |llc:disable-lsr              |          |            |         |        |
|12 |opt:inlinehint-threshold=5200|Pass      |1.3536x     |1.3853x  |tpe     |
|   |opt:inline-instr-cost=1      |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|17 |opt:inlinehint-threshold=5200|Reuse #12 |1.3536x     |1.3853x  |tpe     |
|   |opt:inline-instr-cost=1      |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|23 |opt:inlinehint-threshold=5200|Reuse #12 |1.3536x     |1.3853x  |ablation|
|   |opt:inline-instr-cost=1      |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|24 |opt:inlinehint-threshold=5200|Reuse #12 |1.3536x     |1.3853x  |ablation|
|   |opt:inline-instr-cost=1      |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|19 |opt:inlinehint-threshold=5200|Pass      |1.3359x     |1.3654x  |refine  |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=4096               |          |            |         |        |
|   |llc:disable-lsr              |          |            |         |        |
|20 |opt:inlinehint-threshold=5200|Pass      |1.3264x     |1.3726x  |refine  |
|   |opt:inline-instr-cost=1      |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |llc:disable-lsr              |          |            |         |        |
|15 |opt:inlinehint-threshold=5200|Pass      |1.3207x     |         |tpe     |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=4096               |          |            |         |        |
|18 |opt:inlinehint-threshold=5200|Pass      |1.3176x     |         |tpe     |
|   |opt:inline-instr-cost=1      |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|26 |opt:inlinehint-threshold=5200|Reuse #18 |1.3176x     |         |ablation|
|   |opt:inline-instr-cost=1      |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|6  |opt:inlinehint-threshold=5200|Pass      |1.3011x     |         |tpe     |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|10 |opt:inlinehint-threshold=5200|Reuse #6  |1.3011x     |         |tpe     |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|13 |opt:inlinehint-threshold=5200|Reuse #6  |1.3011x     |         |tpe     |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|22 |opt:inlinehint-threshold=5200|Reuse #6  |1.3011x     |         |ablation|
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|28 |opt:inlinehint-threshold=5200|Reuse #6  |1.3011x     |         |ablation|
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|3  |opt:inlinehint-threshold=5200|Pass      |1.2835x     |         |warm    |
|   |opt:slp-max-vf=1             |          |            |         |        |
|25 |opt:inlinehint-threshold=5200|Pass      |1.2166x     |         |ablation|
|   |opt:inline-instr-cost=1      |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|2  |opt:inlinehint-threshold=5200|Pass      |1.1504x     |         |warm    |
|9  |opt:inline-instr-cost=20     |Pass      |1.0883x     |         |tpe     |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|5  |opt:inlinehint-threshold=1300|Pass      |1.0840x     |         |tpe     |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=262144             |          |            |         |        |
|8  |opt:inline-instr-cost=20     |Reuse #5  |1.0840x     |         |tpe     |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|11 |opt:inlinehint-threshold=1300|Reuse #5  |1.0840x     |         |tpe     |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|16 |opt:inline-instr-cost=1      |Reuse #5  |1.0840x     |         |tpe     |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|27 |opt:inline-instr-cost=1      |Reuse #5  |1.0840x     |         |ablation|
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|4  |opt:inline-instr-cost=80     |Pass      |1.0825x     |         |tpe     |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|14 |opt:inlinehint-threshold=5200|Reuse #4  |1.0825x     |         |tpe     |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|7  |opt:inlinehint-threshold=5200|Pass      |1.0136x     |         |tpe     |
|   |opt:inline-instr-cost=20     |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|1  |(defaults)                   |Reuse base|1.0000x     |         |baseline|

Flags use short names: `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:inline-instr-cost` = opt `--inline-instr-cost`; `opt:slp-max-vf` = opt `--slp-max-vf`; `opt:slp-min-reg-size` = opt `--slp-min-reg-size`; `opt:slp-threshold` = opt `--slp-threshold`; `opt:vectorize-slp` = opt `--vectorize-slp`; `opt:pragma-unroll-threshold` = opt `--pragma-unroll-threshold`; `llc:disable-lsr` = llc `--disable-lsr`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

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
|2,128,128,8,64  |False |11.915     |8.579       |1.3963x|      |
|2,128,128,8,64  |True  |12.165     |8.795       |1.3847x|      |
|2,512,512,8,64  |False |36.174     |26.947      |1.3390x|      |
|2,512,512,8,64  |True  |37.368     |26.826      |1.3929x|      |
|2,513,769,8,64  |False |59.618     |48.704      |1.2259x|      |
|2,513,769,8,64  |True  |67.363     |47.834      |1.4069x|      |
|1,64,64,1,64    |False |11.294     |9.320       |1.2060x|yes   |
|1,64,64,1,64    |True  |13.163     |8.877       |1.4838x|yes   |
|1,1024,1024,8,64|False |61.515     |50.043      |1.2300x|yes   |
|1,1024,1024,8,64|True  |62.056     |49.642      |1.2491x|yes   |
|1,2048,2048,8,64|False |191.678    |173.475     |1.1049x|yes   |
|1,2048,2048,8,64|True  |184.730    |163.608     |1.1288x|yes   |
|8,256,256,8,64  |False |42.726     |28.794      |1.4811x|yes   |
|8,256,256,8,64  |True  |46.149     |30.770      |1.4945x|yes   |
|2,256,256,16,64 |False |23.997     |15.270      |1.5719x|yes   |
|2,256,256,16,64 |True  |24.770     |15.219      |1.6305x|yes   |
|1,1024,128,8,64 |False |16.336     |9.298       |1.7501x|yes   |
|1,1024,128,8,64 |True  |15.312     |8.910       |1.7158x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **0.9995x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inlinehint-threshold=5200` `--inline-instr-cost=1` `--vectorize-slp=false` `--pragma-unroll-threshold=65536`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3875x            |-27.93%       |1.1049x    |1.4035x      |
|2     |1.3832x            |-27.70%       |1.1032x    |1.3980x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inlinehint-threshold=5200` `--slp-max-vf=16` `--slp-min-reg-size=512` `--vectorize-slp=false` `--pragma-unroll-threshold=4096` `--disable-lsr=true`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3657x            |-26.78%       |1.1015x    |1.3807x      |
|2     |1.3651x            |-26.75%       |1.1027x    |1.3812x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inlinehint-threshold=5200` `--inline-instr-cost=1` `--slp-max-vf=16` `--vectorize-slp=false` `--disable-lsr=true`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3734x            |-27.19%       |1.1018x    |1.3958x      |
|2     |1.3718x            |-27.10%       |1.1024x    |1.3919x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |108     |229 of 229     |17            |7       |
|llc  |43   |43      |82 of 82       |5             |1       |
|ptxas|13   |13      |21 of 21       |8             |0       |

Screening budget 30.0 min (`screening.minutes`): 332 of 332 candidate values compiled in 25.6 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 28 configurations (28 new this run, 10 answered from the knowledge base); 21 GPU evaluations; 9.6 min wall time.
- Stage cost split: opt 39.7s, llc 0.4s, ptxas 2.1s → searched opt:inlinehint-threshold, opt:inline-instr-cost, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp, opt:pragma-unroll-threshold with TPE, refined llc:disable-lsr by grid. Stage cache saved 4.5 min of compilation (16.1 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inlinehint-threshold=5200` → passed 1.1504x; from best single flag in ranking (1.152x)
- Warm start `--inlinehint-threshold=5200` `--slp-max-vf=1` → passed 1.2835x; from best pair in ranking (1.280x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `9ad60d0b9af4954a6b1cf7d5459c6d2dfe581f807a00368ec9c144fa18e7d0a7`.
- Input IR SHA256: `e69397bed3988bfcb7e7aa7855282de3ec2314e09a265bcd948df28cb8e13a85`.
- Baseline cubin SHA256: `4ae7d139bfed9011728739d37f9010db565003b8ea75bebf48f50081c2f99e1b`.
- Suggested cubin SHA256: `5b039f0fbddd81a8972bf2ac10179158bf5ebe00778005f94bba5b9cbcd87706`.
- Tools: opt: Ubuntu LLVM version 18.1.3; llc: Ubuntu LLVM version 18.1.3; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `bb6bd059136351ae`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
