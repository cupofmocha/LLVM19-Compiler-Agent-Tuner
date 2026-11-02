# Compiler-option results: flash_fwd_hdim160_fp16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-28 14:33:19.

优化实验结果

## Baseline settings

|Compiler / option     |Setting                  |
|----------------------|-------------------------|
|opt base arguments    |-passes=default<O3>      |
|llc base arguments    |-O3 -march=nvptx64       |
|                      |-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments  |-arch=sm_86 -O3 -v       |
|opt --inline-threshold|default                  |
|opt --slp-max-reg-size|default                  |

`default` = flag omitted, so the compiler's own default applies (not disabled). Tunable options appear only where the suggested configuration changes them; every other option is at its compiler default in both builds.

Baseline compiler commands:

```bash
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/opt '-passes=default<O3>' flash_fwd_hdim160_fp16_sm80.raw.bc -o flash_fwd_hdim160_fp16_sm80.opt.bc
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim160_fp16_sm80.opt.bc -o flash_fwd_hdim160_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim160_fp16_sm80.ptx -o flash_fwd_hdim160_fp16_sm80.cubin
```

The reference is the default build with the settings above. Omitted flags use compiler defaults; they are not disabled.

## Suggested configuration

Workloads. A shape is `B,Sq,Sk,H` (batch, query length, key/value length, heads; the head dimension is fixed by the kernel file). Every shape runs causal and non-causal, so one shape gives 2 benchmarks.

- `default` (search): 2 shapes, 4 benchmarks: 2,512,512,8; 2,513,769,8. Every configuration in the search is scored on these.
- `extended` (confirmation): 7 shapes, 14 benchmarks: the 2 search shapes plus 5 more. Used only for the final confirmation of the best configurations, in fresh processes.
- Unseen shapes: 5 of the `extended` shapes (10 benchmarks): 1,64,64,1; 1,2048,2048,8; 8,256,256,8; 2,256,256,16; 1,1024,128,8. The search never measured these shapes, so their speedup shows whether the gain carries over to new inputs.
- Not benchmarked: 2,128,128,8 (FlashAttention runs it with `flash_fwd_split_hdim160_fp16_sm80`, not this kernel file); 1,1024,1024,8 (FlashAttention runs it with `flash_fwd_split_hdim160_fp16_sm80`, not this kernel file); 1,128,1024,8 (FlashAttention runs it with `flash_fwd_split_hdim160_fp16_sm80`, not this kernel file).

**Use the suggested configuration.** Confirmed speedup **1.2894x**; equivalent geometric-mean runtime change **-22.45%** (positive means slower).

|Compiler / option     |Baseline                 |Suggested                |
|----------------------|-------------------------|-------------------------|
|opt base arguments    |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments    |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                      |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments  |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inline-threshold|default                  |**14400**                |
|opt --slp-max-reg-size|default                  |**512**                  |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inlinehint-threshold`, opt `--slp-max-vf`, opt `--slp-min-reg-size`, opt `--slp-threshold`, llc `--nvptx-sched4reg`, llc `--pre-RA-sched`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/opt '-passes=default<O3>' flash_fwd_hdim160_fp16_sm80.raw.bc -o flash_fwd_hdim160_fp16_sm80.opt.bc --inline-threshold=14400 --slp-max-reg-size=512
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim160_fp16_sm80.opt.bc -o flash_fwd_hdim160_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim160_fp16_sm80.ptx -o flash_fwd_hdim160_fp16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.2894x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.3439x**; worst single workload 1.0512x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.1638x.
- Accuracy vs FP32 reference over 48 validation cases: max output error 1.95e-03 (baseline 1.95e-03), max LSE error 4.58e-05 (baseline 4.58e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 2/4 kernels in the binary ran during validation; the other 2 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 356 → 140, spill_store_bytes 180 → 132, stack_frame_bytes 528 → 40.
- Compile time: 31.8 s → 38.3 s.
- Binary: `690e26d339c75bee` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                    |Without it|Verdict|
|------------------------|----------|-------|
|--inline-threshold=14400|1.0094x   |kept   |
|--slp-max-reg-size=512  |1.1408x   |kept   |

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.1638x (search winner before simplification 1.1638x).

## Coverage and all trials

Trial states: {'duplicate': 29, 'passed': 16}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|2  |opt:inline-threshold=14400    |Pass      |1.1638x     |1.2894x  |warm    |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|11 |opt:inline-threshold=57600    |Reuse #2  |1.1638x     |1.2894x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|12 |opt:inline-threshold=14400    |Reuse #2  |1.1638x     |1.2894x  |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|18 |opt:inline-threshold=14400    |Reuse #2  |1.1638x     |1.2894x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|25 |opt:inline-threshold=14400    |Reuse #2  |1.1638x     |1.2894x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|19 |opt:inline-threshold=14400    |Pass      |1.1484x     |1.2609x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|22 |opt:inline-threshold=14400    |Reuse #19 |1.1484x     |1.2609x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|26 |opt:inline-threshold=14400    |Reuse #19 |1.1484x     |1.2609x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|30 |opt:inline-threshold=14400    |Pass      |1.1478x     |1.2565x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|31 |opt:inline-threshold=14400    |Reuse #30 |1.1478x     |1.2565x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|35 |opt:inline-threshold=14400    |Reuse #30 |1.1478x     |1.2565x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|5  |opt:inline-threshold=14400    |Pass      |1.1473x     |         |tpe     |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|6  |opt:inlinehint-threshold=20800|Reuse #5  |1.1473x     |         |tpe     |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|7  |opt:inline-threshold=14400    |Reuse #5  |1.1473x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|8  |opt:inline-threshold=14400    |Reuse #5  |1.1473x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|10 |opt:inline-threshold=14400    |Reuse #5  |1.1473x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|16 |opt:inline-threshold=14400    |Reuse #5  |1.1473x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|17 |opt:inlinehint-threshold=83200|Reuse #5  |1.1473x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|29 |opt:inline-threshold=14400    |Reuse #5  |1.1473x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|34 |opt:inline-threshold=14400    |Reuse #5  |1.1473x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|27 |opt:inline-threshold=14400    |Pass      |1.1455x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|32 |opt:inline-threshold=14400    |Reuse #27 |1.1455x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|28 |opt:inline-threshold=14400    |Pass      |1.1452x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|33 |opt:inline-threshold=14400    |Reuse #28 |1.1452x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|21 |opt:inline-threshold=14400    |Pass      |1.1423x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|24 |opt:inline-threshold=14400    |Reuse #21 |1.1423x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|20 |opt:inline-threshold=14400    |Pass      |1.1419x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|23 |opt:inline-threshold=14400    |Reuse #20 |1.1419x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|38 |opt:inline-threshold=56       |Pass      |1.1411x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|42 |opt:inline-threshold=56       |Reuse #38 |1.1411x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|13 |opt:inline-threshold=56       |Pass      |1.1409x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|36 |opt:inline-threshold=56       |Reuse #13 |1.1409x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|44 |opt:inline-threshold=56       |Reuse #13 |1.1409x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|3  |opt:inline-threshold=14400    |Pass      |1.1408x     |         |warm    |
|15 |opt:inline-threshold=57600    |Reuse #3  |1.1408x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|39 |opt:inline-threshold=56       |Pass      |1.1403x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|40 |opt:inline-threshold=56       |Reuse #39 |1.1403x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|43 |opt:inline-threshold=56       |Reuse #39 |1.1403x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|37 |opt:inline-threshold=56       |Pass      |1.1385x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|41 |opt:inline-threshold=56       |Reuse #37 |1.1385x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|14 |opt:inline-threshold=3600     |Pass      |1.0896x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|45 |opt:slp-max-reg-size=512      |Pass      |1.0094x     |         |ablation|
|4  |opt:inlinehint-threshold=81   |Pass      |1.0047x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|9  |opt:inline-threshold=900      |Reuse #4  |1.0047x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|1  |(defaults)                    |Reuse base|1.0000x     |         |baseline|

Flags use short names: `opt:inline-threshold` = opt `--inline-threshold`; `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:slp-max-reg-size` = opt `--slp-max-reg-size`; `opt:slp-max-vf` = opt `--slp-max-vf`; `opt:slp-min-reg-size` = opt `--slp-min-reg-size`; `opt:slp-threshold` = opt `--slp-threshold`; `llc:nvptx-sched4reg` = llc `--nvptx-sched4reg`; `llc:pre-RA-sched` = llc `--pre-RA-sched`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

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
|2,512,512,8,160  |False |69.968     |57.614      |1.2158x|      |
|2,512,512,8,160  |True  |60.992     |52.291      |1.1690x|      |
|2,513,769,8,160  |False |100.408    |84.621      |1.1868x|      |
|2,513,769,8,160  |True  |96.267     |89.218      |1.0797x|      |
|1,64,64,1,160    |False |12.770     |9.970       |1.2838x|yes   |
|1,64,64,1,160    |True  |8.339      |6.898       |1.2097x|yes   |
|1,2048,2048,8,160|False |417.424    |393.168     |1.0617x|yes   |
|1,2048,2048,8,160|True  |256.672    |244.101     |1.0512x|yes   |
|8,256,256,8,160  |False |88.416     |64.403      |1.3732x|yes   |
|8,256,256,8,160  |True  |67.994     |49.005      |1.3847x|yes   |
|2,256,256,16,160 |False |46.848     |34.138      |1.3784x|yes   |
|2,256,256,16,160 |True  |40.821     |32.950      |1.2393x|yes   |
|1,1024,128,8,160 |False |32.637     |18.429      |1.7668x|yes   |
|1,1024,128,8,160 |True  |22.074     |11.613      |1.8935x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **0.9995x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inline-threshold=14400` `--slp-max-reg-size=512`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2873x            |-22.32%       |1.0512x    |1.3412x      |
|2     |1.2916x            |-22.58%       |1.0513x    |1.3467x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=14400` `--slp-max-reg-size=512` `--pre-RA-sched=list-burr`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2623x            |-20.78%       |1.0451x    |1.3118x      |
|2     |1.2595x            |-20.60%       |1.0444x    |1.3072x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=14400` `--slp-max-reg-size=512` `--slp-threshold=16` `--pre-RA-sched=list-burr`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2559x            |-20.38%       |1.0431x    |1.3027x      |
|2     |1.2571x            |-20.45%       |1.0431x    |1.3039x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |112  |112     |241 of 241     |19            |6       |
|llc  |60   |60      |109 of 109     |4             |2       |
|ptxas|13   |13      |21 of 21       |8             |0       |

Screening budget 30.0 min (`screening.minutes`): 371 of 371 candidate values compiled in 0.0 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 45 configurations (45 new this run, 8 answered from the knowledge base); 23 GPU evaluations; 3.9 min wall time.
- Stage cost split: opt 30.2s, llc 0.3s, ptxas 1.3s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:slp-max-reg-size, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold with TPE, refined llc:nvptx-sched4reg, llc:pre-RA-sched by grid. Stage cache saved 18.2 min of compilation (7.7 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inline-threshold=14400` → passed 1.1408x; from best single flag in ranking (1.141x)
- Warm start `--inline-threshold=14400` `--slp-max-reg-size=512` → passed 1.1638x; from best pair in ranking (1.164x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `b40dda7b30d2c55709283fdfbf6b20d8ed150f2c4931c1f45717581a65be7b0a`.
- Input IR SHA256: `5676e8548908c51d14a9e4ce8741372cf081d0944a29daa7f37817f9d60365df`.
- Baseline cubin SHA256: `d2de47006e5e2a83557fbc2ad80a59a8292c9c097c510274eb7bed66bc290ead`.
- Suggested cubin SHA256: `690e26d339c75bee8adb17db570cdde9fa9b9d322ce40250f058c3fb33bbad63`.
- Tools: opt: LLVM (http://llvm.org/):; llc: LLVM (http://llvm.org/):; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `1c96728939a5e6cd`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
