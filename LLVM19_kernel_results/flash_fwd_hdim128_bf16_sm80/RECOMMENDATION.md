# Compiler-option results: flash_fwd_hdim128_bf16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-28 14:49:52.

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
|ptxas --def-load-cache    |default                  |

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

**Use the suggested configuration.** Confirmed speedup **1.2992x**; equivalent geometric-mean runtime change **-23.03%** (positive means slower).

|Compiler / option         |Baseline                 |Suggested                |
|--------------------------|-------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inlinehint-threshold|default                  |**5200**                 |
|opt --slp-max-vf          |default                  |**1**                    |
|ptxas --def-load-cache    |default                  |**cg**                   |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inline-threshold`, opt `--slp-max-reg-size`, opt `--slp-min-reg-size`, opt `--slp-threshold`, opt `--vectorize-slp`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/opt '-passes=default<O3>' flash_fwd_hdim128_bf16_sm80.raw.bc -o flash_fwd_hdim128_bf16_sm80.opt.bc --inlinehint-threshold=5200 --slp-max-vf=1
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim128_bf16_sm80.opt.bc -o flash_fwd_hdim128_bf16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim128_bf16_sm80.ptx -o flash_fwd_hdim128_bf16_sm80.cubin --def-load-cache=cg
```

## Evidence

- Confirmed speedup: **1.2992x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.3485x**; worst single workload 1.0596x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.2109x.
- Accuracy vs FP32 reference over 72 validation cases: max output error 1.54e-02 (baseline 1.54e-02), max LSE error 1.91e-05 (baseline 1.91e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 4/8 kernels in the binary ran during validation; the other 4 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 1060 → 1556, spill_store_bytes 768 → 1296, stack_frame_bytes 624 → 808.
- Compile time: 52.3 s → 68.4 s.
- Binary: `73432e151a33e280` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                       |Without it|Verdict|
|---------------------------|----------|-------|
|--inlinehint-threshold=5200|0.9881x   |kept   |
|--slp-max-vf=1             |1.1576x   |kept   |
|--def-load-cache=cg        |1.2036x   |kept   |

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.2109x (search winner before simplification 1.2109x).

## Coverage and all trials

Trial states: {'duplicate': 12, 'passed': 14}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|23 |opt:inlinehint-threshold=5200 |Pass      |1.2109x     |1.2992x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|4  |opt:inline-threshold=57600    |Pass      |1.2093x     |1.2967x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|5  |opt:inline-threshold=57600    |Reuse #4  |1.2093x     |1.2967x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|6  |opt:inline-threshold=57600    |Reuse #4  |1.2093x     |1.2967x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|9  |opt:inline-threshold=56       |Reuse #4  |1.2093x     |1.2967x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|10 |opt:inline-threshold=57600    |Reuse #4  |1.2093x     |1.2967x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|12 |opt:inline-threshold=57600    |Reuse #4  |1.2093x     |1.2967x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|13 |opt:inline-threshold=900      |Reuse #4  |1.2093x     |1.2967x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|14 |opt:inline-threshold=900      |Reuse #4  |1.2093x     |1.2967x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|15 |opt:inline-threshold=57600    |Reuse #4  |1.2093x     |1.2967x  |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|16 |opt:inline-threshold=57600    |Reuse #4  |1.2093x     |1.2967x  |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|17 |opt:inline-threshold=3600     |Reuse #4  |1.2093x     |1.2967x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|18 |opt:inline-threshold=57600    |Reuse #4  |1.2093x     |1.2967x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|19 |opt:inline-threshold=57600    |Pass      |1.2074x     |1.2938x  |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|22 |opt:inline-threshold=3600     |Pass      |1.2063x     |         |refine  |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|11 |opt:inline-threshold=3600     |Pass      |1.2050x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|24 |opt:inlinehint-threshold=5200 |Pass      |1.2042x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|20 |opt:inline-threshold=57600    |Pass      |1.2038x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|3  |opt:inlinehint-threshold=5200 |Pass      |1.2036x     |         |warm    |
|   |opt:slp-max-vf=1              |          |            |         |        |
|21 |opt:inline-threshold=3600     |Pass      |1.2031x     |         |refine  |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|7  |opt:inline-threshold=3600     |Pass      |1.1650x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|2  |opt:inlinehint-threshold=5200 |Pass      |1.1602x     |         |warm    |
|26 |opt:inlinehint-threshold=5200 |Pass      |1.1576x     |         |ablation|
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|8  |opt:inline-threshold=56       |Pass      |1.0261x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|1  |(defaults)                    |Reuse base|1.0000x     |         |baseline|
|25 |opt:slp-max-vf=1              |Pass      |0.9881x     |         |ablation|
|   |ptxas:def-load-cache=cg       |          |            |         |        |

Flags use short names: `opt:inline-threshold` = opt `--inline-threshold`; `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:slp-max-reg-size` = opt `--slp-max-reg-size`; `opt:slp-max-vf` = opt `--slp-max-vf`; `opt:slp-min-reg-size` = opt `--slp-min-reg-size`; `opt:slp-threshold` = opt `--slp-threshold`; `opt:vectorize-slp` = opt `--vectorize-slp`; `ptxas:def-load-cache` = ptxas `--def-load-cache`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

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
|2,128,128,8,128  |False |17.182     |14.310      |1.2071x|      |
|2,128,128,8,128  |True  |10.659     |8.723       |1.2285x|      |
|2,512,512,8,128  |False |55.616     |47.990      |1.1583x|      |
|2,512,512,8,128  |True  |57.550     |44.976      |1.2788x|      |
|2,513,769,8,128  |False |80.024     |69.918      |1.1445x|      |
|2,513,769,8,128  |True  |83.395     |68.795      |1.2121x|      |
|1,64,64,1,128    |False |12.038     |9.398       |1.2782x|yes   |
|1,64,64,1,128    |True  |7.933      |6.107       |1.2969x|yes   |
|1,1024,1024,8,128|False |96.142     |87.651      |1.0969x|yes   |
|1,1024,1024,8,128|True  |94.472     |81.165      |1.1637x|yes   |
|1,2048,2048,8,128|False |339.490    |320.194     |1.0602x|yes   |
|1,2048,2048,8,128|True  |228.507    |212.413     |1.0769x|yes   |
|8,256,256,8,128  |False |66.083     |50.834      |1.3007x|yes   |
|8,256,256,8,128  |True  |65.072     |40.544      |1.6073x|yes   |
|2,256,256,16,128 |False |34.502     |27.053      |1.2780x|yes   |
|2,256,256,16,128 |True  |36.373     |23.621      |1.5399x|yes   |
|1,1024,128,8,128 |False |23.550     |15.160      |1.5522x|yes   |
|1,1024,128,8,128 |True  |21.499     |9.230       |2.3488x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **0.9996x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inlinehint-threshold=5200` `--slp-max-vf=1` `--def-load-cache=cg`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2987x            |-23.00%       |1.0602x    |1.3487x      |
|2     |1.2998x            |-23.06%       |1.0596x    |1.3483x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=57600` `--inlinehint-threshold=20800` `--slp-min-reg-size=2048`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2960x            |-22.84%       |1.0585x    |1.3437x      |
|2     |1.2974x            |-22.93%       |1.0604x    |1.3456x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=57600` `--inlinehint-threshold=20800` `--slp-min-reg-size=2048` `--def-load-cache=cg`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2964x            |-22.86%       |1.0607x    |1.3468x      |
|2     |1.2913x            |-22.56%       |1.0598x    |1.3370x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |112  |112     |241 of 241     |19            |7       |
|llc  |60   |60      |109 of 109     |6             |0       |
|ptxas|13   |13      |21 of 21       |8             |1       |

Screening budget 30.0 min (`screening.minutes`): 371 of 371 candidate values compiled in 5.3 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 26 configurations (26 new this run, 10 answered from the knowledge base); 21 GPU evaluations; 5.6 min wall time.
- Stage cost split: opt 49.3s, llc 0.5s, ptxas 2.5s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:slp-max-reg-size, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined ptxas:def-load-cache by grid. Stage cache saved 11.5 min of compilation (14.6 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inlinehint-threshold=5200` → passed 1.1602x; from best single flag in ranking (1.163x)
- Warm start `--inlinehint-threshold=5200` `--slp-max-vf=1` → passed 1.2036x; from best pair in ranking (1.202x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `ba5532e73f38c0b37561824402e81a4c52b1703697b6b1b40b9199297cbb113b`.
- Input IR SHA256: `44eeca74bfed3db74390badf438da843361ee6141eee8e5e5ee2c666314fb4bf`.
- Baseline cubin SHA256: `a597aa2a4bd8dd8a521ac4c659b4d3b3ab0d1e1ae03b972bd6287b24ea7e57d1`.
- Suggested cubin SHA256: `73432e151a33e280a392a0104167d6ca33598d551b7ef0e0faa3a15aec75c6a8`.
- Tools: opt: LLVM (http://llvm.org/):; llc: LLVM (http://llvm.org/):; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `1c96728939a5e6cd`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
