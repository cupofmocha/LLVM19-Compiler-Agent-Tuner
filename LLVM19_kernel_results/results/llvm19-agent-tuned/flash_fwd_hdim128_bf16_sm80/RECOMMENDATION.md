# Compiler-option results: flash_fwd_hdim128_bf16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-27 13:45:05.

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
|opt --slp-threshold   |default                  |
|llc --disable-lsr     |default                  |

`default` = flag omitted, so the compiler's own default applies (not disabled). Tunable options appear only where the suggested configuration changes them; every other option is at its compiler default in both builds.

Baseline compiler commands:

```bash
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/opt '-passes=default<O3>' flash_fwd_hdim128_bf16_sm80.raw.bc -o flash_fwd_hdim128_bf16_sm80.opt.bc
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim128_bf16_sm80.opt.bc -o flash_fwd_hdim128_bf16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim128_bf16_sm80.ptx -o flash_fwd_hdim128_bf16_sm80.cubin
```

The reference is the default build with the settings above. Omitted flags use compiler defaults; they are not disabled.

## Suggested configuration

Workloads. A shape is `B,Sq,Sk,H` (batch, query length, key/value length, heads; the head dimension is fixed by the kernel file). Every shape runs causal and non-causal, so one shape gives 2 benchmarks.

- `default` (search): 3 shapes, 6 benchmarks: 2,128,128,8; 2,512,512,8; 2,513,769,8. Every configuration in the search is scored on these.
- `extended` (confirmation): 9 shapes, 18 benchmarks: the 3 search shapes plus 6 more. Used only for the final confirmation of the best configurations, in fresh processes.
- Unseen shapes: 6 of the `extended` shapes (12 benchmarks): 1,64,64,1; 1,1024,1024,8; 1,2048,2048,8; 8,256,256,8; 2,256,256,16; 1,1024,128,8. The search never measured these shapes, so their speedup shows whether the gain carries over to new inputs.
- Not benchmarked: 1,128,1024,8 (FlashAttention runs it with `flash_fwd_split_hdim128_bf16_sm80`, not this kernel file).

**Use the suggested configuration.** Confirmed speedup **1.2944x**; equivalent geometric-mean runtime change **-22.74%** (positive means slower).

|Compiler / option     |Baseline                 |Suggested                |
|----------------------|-------------------------|-------------------------|
|opt base arguments    |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments    |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                      |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments  |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inline-threshold|default                  |**3600**                 |
|opt --slp-max-vf      |default                  |**1**                    |
|opt --slp-threshold   |default                  |**1**                    |
|llc --disable-lsr     |default                  |**true**                 |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inlinehint-threshold`, opt `--slp-max-reg-size`, opt `--slp-min-reg-size`, opt `--vectorize-slp`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/opt '-passes=default<O3>' flash_fwd_hdim128_bf16_sm80.raw.bc -o flash_fwd_hdim128_bf16_sm80.opt.bc --inline-threshold=3600 --slp-max-vf=1 --slp-threshold=1
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim128_bf16_sm80.opt.bc -o flash_fwd_hdim128_bf16_sm80.ptx --disable-lsr=true
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim128_bf16_sm80.ptx -o flash_fwd_hdim128_bf16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.2944x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.3443x**; worst single workload 1.0495x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.1958x.
- Accuracy vs FP32 reference over 72 validation cases: max output error 1.54e-02 (baseline 1.54e-02), max LSE error 1.91e-05 (baseline 1.91e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 4/8 kernels in the binary ran during validation; the other 4 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 1236 → 1208, spill_store_bytes 968 → 916, stack_frame_bytes 648 → 656.
- Compile time: 53.5 s → 59.6 s.
- Binary: `8e2ac63b0659f15f` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                    |Without it|Verdict            |
|------------------------|----------|-------------------|
|--inline-threshold=57600|1.0258x   |kept               |
|--slp-max-vf=1          |1.1507x   |kept               |
|--disable-lsr=true      |1.1958x   |removed (no effect)|

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.1958x (search winner before simplification 1.2012x).

The final choice differs from this table: in the confirmation runs a configuration with fewer flags performed within the same tolerance, so the simpler one was recommended (see the confirmation section).

## Coverage and all trials

Trial states: {'duplicate': 13, 'passed': 9}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|19 |opt:inline-threshold=57600    |Pass      |1.2012x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|20 |opt:inline-threshold=3600     |Pass      |1.1996x     |1.2944x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|21 |opt:inline-threshold=3600     |Pass      |1.1966x     |1.2937x  |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|3  |opt:inline-threshold=57600    |Pass      |1.1958x     |1.2788x  |warm    |
|   |opt:slp-max-vf=1              |          |            |         |        |
|5  |opt:inline-threshold=57600    |Reuse #3  |1.1958x     |1.2788x  |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|6  |opt:inline-threshold=57600    |Reuse #3  |1.1958x     |1.2788x  |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|9  |opt:inline-threshold=14400    |Reuse #3  |1.1958x     |1.2788x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|10 |opt:inline-threshold=57600    |Reuse #3  |1.1958x     |1.2788x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|12 |opt:inline-threshold=57600    |Reuse #3  |1.1958x     |1.2788x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|13 |opt:inline-threshold=57600    |Reuse #3  |1.1958x     |1.2788x  |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|14 |opt:inline-threshold=56       |Reuse #3  |1.1958x     |1.2788x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|15 |opt:inline-threshold=14400    |Reuse #3  |1.1958x     |1.2788x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|16 |opt:inline-threshold=57600    |Reuse #3  |1.1958x     |1.2788x  |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|17 |opt:inline-threshold=3600     |Pass      |1.1941x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|18 |opt:inline-threshold=3600     |Reuse #17 |1.1941x     |         |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|11 |opt:inline-threshold=3600     |Pass      |1.1921x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|2  |opt:inline-threshold=57600    |Pass      |1.1507x     |         |warm    |
|4  |opt:inline-threshold=900      |Pass      |1.0258x     |         |tpe     |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|7  |opt:slp-max-reg-size=32       |Reuse #4  |1.0258x     |         |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|22 |opt:slp-max-vf=1              |Reuse #4  |1.0258x     |         |ablation|
|1  |(defaults)                    |Reuse base|1.0000x     |         |baseline|
|8  |opt:slp-max-reg-size=32       |Pass      |0.9940x     |         |tpe     |
|   |opt:slp-threshold=1           |          |            |         |        |

Flags use short names: `opt:inline-threshold` = opt `--inline-threshold`; `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:slp-max-reg-size` = opt `--slp-max-reg-size`; `opt:slp-max-vf` = opt `--slp-max-vf`; `opt:slp-min-reg-size` = opt `--slp-min-reg-size`; `opt:slp-threshold` = opt `--slp-threshold`; `opt:vectorize-slp` = opt `--vectorize-slp`; `llc:disable-lsr` = llc `--disable-lsr`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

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
|2,128,128,8,128  |False |17.672     |14.602      |1.2099x|      |
|2,128,128,8,128  |True  |10.611     |8.637       |1.2264x|      |
|2,512,512,8,128  |False |55.554     |47.878      |1.1615x|      |
|2,512,512,8,128  |True  |55.494     |43.301      |1.2812x|      |
|2,513,769,8,128  |False |82.173     |73.600      |1.1158x|      |
|2,513,769,8,128  |True  |82.821     |68.816      |1.2034x|      |
|1,64,64,1,128    |False |11.338     |9.064       |1.2539x|yes   |
|1,64,64,1,128    |True  |7.582      |5.992       |1.2512x|yes   |
|1,1024,1024,8,128|False |100.210    |91.656      |1.0944x|yes   |
|1,1024,1024,8,128|True  |93.792     |80.731      |1.1611x|yes   |
|1,2048,2048,8,128|False |351.781    |335.189     |1.0495x|yes   |
|1,2048,2048,8,128|True  |219.744    |199.579     |1.1019x|yes   |
|8,256,256,8,128  |False |68.386     |53.032      |1.2906x|yes   |
|8,256,256,8,128  |True  |64.670     |39.669      |1.6315x|yes   |
|2,256,256,16,128 |False |34.834     |27.198      |1.2825x|yes   |
|2,256,256,16,128 |True  |36.349     |23.456      |1.5516x|yes   |
|1,1024,128,8,128 |False |24.686     |16.237      |1.5237x|yes   |
|1,1024,128,8,128 |True  |21.491     |9.290       |2.3315x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **1.0004x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inline-threshold=3600` `--slp-max-vf=1` `--slp-threshold=1` `--disable-lsr=true`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2928x            |-22.65%       |1.0495x    |1.3426x      |
|2     |1.2960x            |-22.84%       |1.0499x    |1.3460x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=57600` `--slp-max-vf=1`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2824x            |-22.02%       |1.0266x    |1.3281x      |
|2     |1.2752x            |-21.58%       |1.0235x    |1.3180x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=3600` `--inlinehint-threshold=5200` `--slp-max-reg-size=32` `--slp-max-vf=1` `--vectorize-slp=false` `--disable-lsr=true`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2965x            |-22.87%       |1.0498x    |1.3477x      |
|2     |1.2909x            |-22.53%       |1.0489x    |1.3380x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |112  |93      |203 of 241     |16            |7       |
|llc  |58   |58      |106 of 106     |5             |1       |
|ptxas|13   |13      |21 of 21       |8             |0       |

Screening budget 30.0 min (`screening.minutes`): 330 of 368 candidate values compiled in 29.5 min; 38 values of 20 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 22 configurations (22 new this run, 9 answered from the knowledge base); 16 GPU evaluations; 5.5 min wall time.
- Stage cost split: opt 50.3s, llc 0.5s, ptxas 2.8s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:slp-max-reg-size, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined llc:disable-lsr by grid. Stage cache saved 7.3 min of compilation (14.7 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inline-threshold=57600` → passed 1.1507x; from best single flag in ranking (1.153x)
- Warm start `--inline-threshold=57600` `--slp-max-vf=1` → passed 1.1958x; from best pair in ranking (1.194x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `9feef271143374441e506402aa6b39cd225fcf453d522228b68a3046ee98e31c`.
- Input IR SHA256: `83fe7eb6f30e6c7eddac18241f8557dfa1bb8e393e73ae6ca859f7fce82153f3`.
- Baseline cubin SHA256: `97240bd1e51a7188f7f6f12c336d38c18e680dd4b241e9bdd732cc40f6a9d3e1`.
- Suggested cubin SHA256: `8e2ac63b0659f15fe5a9fcd96745d605469714d2bd48ce5c98741cc05353738a`.
- Tools: opt: LLVM (http://llvm.org/):; llc: LLVM (http://llvm.org/):; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `eaa00a5f60ed0e87`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
