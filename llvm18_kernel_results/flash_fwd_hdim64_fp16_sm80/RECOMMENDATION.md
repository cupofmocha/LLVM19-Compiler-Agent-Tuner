# Compiler-option results: flash_fwd_hdim64_fp16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-23 17:32:17.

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
|opt --slp-min-reg-size    |default                  |
|opt --pragma-unroll-      |default                  |
|threshold                 |                         |

`default` = flag omitted, so the compiler's own default applies (not disabled). Tunable options appear only where the suggested configuration changes them; every other option is at its compiler default in both builds.

Baseline compiler commands:

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim64_fp16_sm80.raw.bc -o flash_fwd_hdim64_fp16_sm80.opt.bc
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim64_fp16_sm80.opt.bc -o flash_fwd_hdim64_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim64_fp16_sm80.ptx -o flash_fwd_hdim64_fp16_sm80.cubin
```

The reference is the default build with the settings above. Omitted flags use compiler defaults; they are not disabled.

## Suggested configuration

Workloads. A shape is `B,Sq,Sk,H` (batch, query length, key/value length, heads; the head dimension is fixed by the kernel file). Every shape runs causal and non-causal, so one shape gives 2 benchmarks.

- `default` (search): 3 shapes, 6 benchmarks: 2,128,128,8; 2,512,512,8; 2,513,769,8. Every configuration in the search is scored on these.
- `extended` (confirmation): 9 shapes, 18 benchmarks: the 3 search shapes plus 6 more. Used only for the final confirmation of the best configurations, in fresh processes.
- Unseen shapes: 6 of the `extended` shapes (12 benchmarks): 1,64,64,1; 1,1024,1024,8; 1,2048,2048,8; 8,256,256,8; 2,256,256,16; 1,1024,128,8. The search never measured these shapes, so their speedup shows whether the gain carries over to new inputs.
- Not benchmarked: 1,128,1024,8 (FlashAttention runs it with `flash_fwd_split_hdim64_fp16_sm80`, not this kernel file).

**Use the suggested configuration.** Confirmed speedup **1.3918x**; equivalent geometric-mean runtime change **-28.15%** (positive means slower).

|Compiler / option         |Baseline                 |Suggested                |
|--------------------------|-------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inlinehint-threshold|default                  |**5200**                 |
|opt --inline-instr-cost   |default                  |**1**                    |
|opt --slp-min-reg-size    |default                  |**512**                  |
|opt --pragma-unroll-      |default                  |**262144**               |
|threshold                 |                         |                         |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--slp-max-vf`, opt `--slp-threshold`, opt `--vectorize-slp`, llc `--disable-lsr`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim64_fp16_sm80.raw.bc -o flash_fwd_hdim64_fp16_sm80.opt.bc --inlinehint-threshold=5200 --inline-instr-cost=1 --slp-min-reg-size=512 --pragma-unroll-threshold=262144
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim64_fp16_sm80.opt.bc -o flash_fwd_hdim64_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim64_fp16_sm80.ptx -o flash_fwd_hdim64_fp16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.3918x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.4101x**; worst single workload 1.1051x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.3556x.
- Accuracy vs FP32 reference over 84 validation cases: max output error 1.95e-03 (baseline 1.95e-03), max LSE error 2.67e-05 (baseline 2.67e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 4/4 kernels in the binary ran during validation.
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 1652 → 1016, spill_store_bytes 1340 → 912, stack_frame_bytes 784 → 200.
- Compile time: 41.1 s → 40.6 s.
- Binary: `ce518b6df12f89aa` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                            |Without it|Verdict            |
|--------------------------------|----------|-------------------|
|--inlinehint-threshold=5200     |1.0877x   |kept               |
|--inline-instr-cost=1           |1.3040x   |kept               |
|--slp-min-reg-size=512          |1.2156x   |kept               |
|--pragma-unroll-threshold=262144|1.3270x   |kept               |
|--disable-lsr=true              |1.3550x   |removed (no effect)|
|--slp-max-vf=1                  |1.3556x   |removed (no effect)|

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.3556x (search winner before simplification 1.3615x).

## Coverage and all trials

Trial states: {'duplicate': 9, 'passed': 19}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags            |Result    |Search score|Confirmed|Origin  |
|---|-----------------------------|----------|------------|---------|--------|
|21 |opt:inlinehint-threshold=5200|Pass      |1.3615x     |         |refine  |
|   |opt:inline-instr-cost=1      |          |            |         |        |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=262144             |          |            |         |        |
|   |llc:disable-lsr              |          |            |         |        |
|24 |opt:inlinehint-threshold=5200|Pass      |1.3556x     |1.3918x  |ablation|
|   |opt:inline-instr-cost=1      |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=262144             |          |            |         |        |
|17 |opt:inlinehint-threshold=5200|Pass      |1.3550x     |1.3898x  |tpe     |
|   |opt:inline-instr-cost=1      |          |            |         |        |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=262144             |          |            |         |        |
|19 |opt:inlinehint-threshold=5200|Pass      |1.3339x     |1.3771x  |refine  |
|   |opt:inline-instr-cost=1      |          |            |         |        |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |llc:disable-lsr              |          |            |         |        |
|26 |opt:inlinehint-threshold=5200|Pass      |1.3270x     |         |ablation|
|   |opt:inline-instr-cost=1      |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|12 |opt:inlinehint-threshold=5200|Pass      |1.3244x     |         |tpe     |
|   |opt:inline-instr-cost=1      |          |            |         |        |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|18 |opt:inlinehint-threshold=5200|Reuse #12 |1.3244x     |         |tpe     |
|   |opt:inline-instr-cost=1      |          |            |         |        |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|20 |opt:inlinehint-threshold=5200|Pass      |1.3095x     |         |refine  |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|   |llc:disable-lsr              |          |            |         |        |
|14 |opt:inlinehint-threshold=5200|Pass      |1.3047x     |         |tpe     |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|23 |opt:inlinehint-threshold=5200|Reuse #14 |1.3047x     |         |ablation|
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=262144             |          |            |         |        |
|10 |opt:inlinehint-threshold=5200|Pass      |1.3040x     |         |tpe     |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|28 |opt:inlinehint-threshold=5200|Reuse #10 |1.3040x     |         |ablation|
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=262144             |          |            |         |        |
|2  |opt:inlinehint-threshold=5200|Pass      |1.2861x     |         |warm    |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|11 |opt:inlinehint-threshold=5200|Pass      |1.2842x     |         |tpe     |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|25 |opt:inlinehint-threshold=5200|Pass      |1.2156x     |         |ablation|
|   |opt:inline-instr-cost=1      |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=262144             |          |            |         |        |
|3  |opt:inlinehint-threshold=5200|Pass      |1.1503x     |         |warm    |
|7  |opt:inlinehint-threshold=5200|Pass      |1.1498x     |         |tpe     |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|22 |opt:inline-instr-cost=1      |Pass      |1.0878x     |         |ablation|
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=262144             |          |            |         |        |
|15 |opt:inlinehint-threshold=5200|Pass      |1.0877x     |         |tpe     |
|   |opt:inline-instr-cost=20     |          |            |         |        |
|   |opt:slp-max-vf=16            |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|27 |opt:inline-instr-cost=1      |Reuse #15 |1.0877x     |         |ablation|
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=262144             |          |            |         |        |
|6  |opt:inline-instr-cost=80     |Pass      |1.0844x     |         |tpe     |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=65536              |          |            |         |        |
|4  |opt:slp-max-vf=16            |Pass      |1.0673x     |         |tpe     |
|   |opt:slp-min-reg-size=32      |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=4096               |          |            |         |        |
|5  |opt:inlinehint-threshold=1300|Reuse #4  |1.0673x     |         |tpe     |
|   |opt:inline-instr-cost=20     |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=1          |          |            |         |        |
|13 |opt:inlinehint-threshold=1300|Reuse #4  |1.0673x     |         |tpe     |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=512     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|16 |opt:inlinehint-threshold=81  |Reuse #4  |1.0673x     |         |tpe     |
|   |opt:inline-instr-cost=1      |          |            |         |        |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-min-reg-size=2048    |          |            |         |        |
|8  |opt:inlinehint-threshold=5200|Pass      |1.0647x     |         |tpe     |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |opt:slp-max-vf=1             |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=4096               |          |            |         |        |
|9  |opt:inlinehint-threshold=81  |Reuse #8  |1.0647x     |         |tpe     |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |opt:slp-threshold=16         |          |            |         |        |
|   |opt:vectorize-slp=F          |          |            |         |        |
|   |opt:pragma-unroll-           |          |            |         |        |
|   |threshold=4096               |          |            |         |        |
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
|2,128,128,8,64  |False |11.779     |8.486       |1.3883x|      |
|2,128,128,8,64  |True  |12.054     |8.683       |1.3856x|      |
|2,512,512,8,64  |False |35.936     |26.734      |1.3447x|      |
|2,512,512,8,64  |True  |37.056     |26.635      |1.3915x|      |
|2,513,769,8,64  |False |59.341     |48.338      |1.2293x|      |
|2,513,769,8,64  |True  |67.262     |47.843      |1.4034x|      |
|1,64,64,1,64    |False |11.110     |9.285       |1.1955x|yes   |
|1,64,64,1,64    |True  |13.016     |8.787       |1.4813x|yes   |
|1,1024,1024,8,64|False |61.258     |49.728      |1.2316x|yes   |
|1,1024,1024,8,64|True  |61.906     |49.541      |1.2491x|yes   |
|1,2048,2048,8,64|False |190.845    |172.691     |1.1051x|yes   |
|1,2048,2048,8,64|True  |184.605    |163.251     |1.1307x|yes   |
|8,256,256,8,64  |False |42.371     |28.461      |1.4891x|yes   |
|8,256,256,8,64  |True  |45.568     |30.373      |1.4997x|yes   |
|2,256,256,16,64 |False |23.682     |14.994      |1.5806x|yes   |
|2,256,256,16,64 |True  |24.544     |14.982      |1.6411x|yes   |
|1,1024,128,8,64 |False |16.291     |9.120       |1.7868x|yes   |
|1,1024,128,8,64 |True  |15.005     |8.714       |1.7180x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **0.9979x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inlinehint-threshold=5200` `--inline-instr-cost=1` `--slp-min-reg-size=512` `--pragma-unroll-threshold=262144`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3901x            |-28.07%       |1.1051x    |1.4077x      |
|2     |1.3935x            |-28.24%       |1.1054x    |1.4125x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inlinehint-threshold=5200` `--inline-instr-cost=1` `--slp-max-vf=1` `--slp-min-reg-size=512` `--pragma-unroll-threshold=262144`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3900x            |-28.06%       |1.1037x    |1.4079x      |
|2     |1.3896x            |-28.04%       |1.1040x    |1.4073x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inlinehint-threshold=5200` `--inline-instr-cost=1` `--slp-max-vf=1` `--slp-min-reg-size=512` `--disable-lsr=true`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3763x            |-27.34%       |1.1003x    |1.3982x      |
|2     |1.3778x            |-27.42%       |1.1025x    |1.3988x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |108     |229 of 229     |17            |7       |
|llc  |43   |43      |82 of 82       |5             |1       |
|ptxas|13   |13      |21 of 21       |8             |0       |

Screening budget 30 min (`screening.minutes`): 332 of 332 candidate values compiled in 0.0 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 28 configurations (28 new this run, 10 answered from the knowledge base); 26 GPU evaluations; 8.7 min wall time.
- Stage cost split: opt 38.7s, llc 0.3s, ptxas 2.1s → searched opt:inlinehint-threshold, opt:inline-instr-cost, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp, opt:pragma-unroll-threshold with TPE, refined llc:disable-lsr by grid. Stage cache saved 5.9 min of compilation (14.6 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inlinehint-threshold=5200` → passed 1.1503x; from best single flag in ranking (1.151x)
- Warm start `--inlinehint-threshold=5200` `--slp-min-reg-size=512` → passed 1.2861x; from best pair in ranking (1.284x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `8ad0a2faaf1f9dce1332d31c5f5e9b6e94363354f3be231b4fe3590670fb258e`.
- Input IR SHA256: `7570be11af628a9c8e73fd7b47968df1d155aa62aa29d83ffc65144bbf69d5cf`.
- Baseline cubin SHA256: `f06f29ccfdf3ca9ce3deadda21b0de609d9f3efd10036bc41cfd08764153c671`.
- Suggested cubin SHA256: `ce518b6df12f89aa8c96f3b93fac88c9c7ebdc4f9a6c968a568dd13653d40d56`.
- Tools: opt: Ubuntu LLVM version 18.1.3; llc: Ubuntu LLVM version 18.1.3; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `40a21f7ac2af694d`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
