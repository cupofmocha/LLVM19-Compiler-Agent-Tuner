# Compiler-option results: flash_fwd_hdim160_fp16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-26 19:46:06.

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

**Use the suggested configuration.** Confirmed speedup **1.2823x**; equivalent geometric-mean runtime change **-22.02%** (positive means slower).

|Compiler / option     |Baseline                 |Suggested                |
|----------------------|-------------------------|-------------------------|
|opt base arguments    |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments    |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                      |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments  |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inline-threshold|default                  |**57600**                |
|opt --slp-max-reg-size|default                  |**512**                  |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inlinehint-threshold`, opt `--slp-max-vf`, opt `--slp-min-reg-size`, opt `--slp-threshold`, llc `--nvptx-sched4reg`, llc `--pre-RA-sched`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim160_fp16_sm80.raw.bc -o flash_fwd_hdim160_fp16_sm80.opt.bc --inline-threshold=57600 --slp-max-reg-size=512
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim160_fp16_sm80.opt.bc -o flash_fwd_hdim160_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim160_fp16_sm80.ptx -o flash_fwd_hdim160_fp16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.2823x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.3344x**; worst single workload 1.0497x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.1621x.
- Accuracy vs FP32 reference over 48 validation cases: max output error 1.95e-03 (baseline 1.95e-03), max LSE error 4.58e-05 (baseline 4.58e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 2/4 kernels in the binary ran during validation; the other 2 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 456 → 332, spill_store_bytes 252 → 208, stack_frame_bytes 544 → 88.
- Compile time: 45.5 s → 59.8 s.
- Binary: `cc6d9571210e7b77` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                    |Without it|Verdict|
|------------------------|----------|-------|
|--inline-threshold=57600|1.0091x   |kept   |
|--slp-max-reg-size=512  |1.1387x   |kept   |

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.1621x (search winner before simplification 1.1621x).

## Coverage and all trials

Trial states: {'duplicate': 30, 'passed': 16}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|3  |opt:inline-threshold=57600    |Pass      |1.1621x     |1.2823x  |warm    |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|10 |opt:inline-threshold=57600    |Reuse #3  |1.1621x     |1.2823x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|16 |opt:inline-threshold=57600    |Reuse #3  |1.1621x     |1.2823x  |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|17 |opt:inline-threshold=57600    |Reuse #3  |1.1621x     |1.2823x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|19 |opt:inline-threshold=57600    |Reuse #3  |1.1621x     |1.2823x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|25 |opt:inline-threshold=57600    |Reuse #3  |1.1621x     |1.2823x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|7  |opt:inlinehint-threshold=20800|Pass      |1.1607x     |1.2789x  |tpe     |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|28 |opt:inlinehint-threshold=20800|Reuse #7  |1.1607x     |1.2789x  |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|35 |opt:inlinehint-threshold=20800|Reuse #7  |1.1607x     |1.2789x  |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|5  |opt:inline-threshold=14400    |Pass      |1.1459x     |1.2552x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|37 |opt:inline-threshold=14400    |Reuse #5  |1.1459x     |1.2552x  |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|44 |opt:inline-threshold=14400    |Reuse #5  |1.1459x     |1.2552x  |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|4  |opt:inline-threshold=57600    |Pass      |1.1448x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|8  |opt:inline-threshold=14400    |Reuse #4  |1.1448x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|9  |opt:inline-threshold=57600    |Reuse #4  |1.1448x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|12 |opt:inline-threshold=57600    |Reuse #4  |1.1448x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|13 |opt:inline-threshold=57600    |Reuse #4  |1.1448x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|14 |opt:inline-threshold=56       |Reuse #4  |1.1448x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|40 |opt:inline-threshold=14400    |Pass      |1.1434x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|41 |opt:inline-threshold=14400    |Reuse #40 |1.1434x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|45 |opt:inline-threshold=14400    |Reuse #40 |1.1434x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|21 |opt:inline-threshold=57600    |Pass      |1.1425x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|22 |opt:inline-threshold=57600    |Reuse #21 |1.1425x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|27 |opt:inline-threshold=57600    |Reuse #21 |1.1425x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|39 |opt:inline-threshold=14400    |Pass      |1.1424x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|43 |opt:inline-threshold=14400    |Reuse #39 |1.1424x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|38 |opt:inline-threshold=14400    |Pass      |1.1420x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|42 |opt:inline-threshold=14400    |Reuse #38 |1.1420x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|31 |opt:inlinehint-threshold=20800|Pass      |1.1394x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|32 |opt:inlinehint-threshold=20800|Reuse #31 |1.1394x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|36 |opt:inlinehint-threshold=20800|Reuse #31 |1.1394x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|29 |opt:inlinehint-threshold=20800|Pass      |1.1392x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|33 |opt:inlinehint-threshold=20800|Reuse #29 |1.1392x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|2  |opt:inline-threshold=57600    |Pass      |1.1387x     |         |warm    |
|15 |opt:inline-threshold=57600    |Reuse #2  |1.1387x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|20 |opt:inline-threshold=57600    |Pass      |1.1381x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|26 |opt:inline-threshold=57600    |Reuse #20 |1.1381x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|23 |opt:inline-threshold=57600    |Pass      |1.1372x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|24 |opt:inline-threshold=57600    |Reuse #23 |1.1372x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|30 |opt:inlinehint-threshold=20800|Pass      |1.1361x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|34 |opt:inlinehint-threshold=20800|Reuse #30 |1.1361x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|11 |opt:inline-threshold=56       |Pass      |1.0091x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|18 |opt:inline-threshold=900      |Reuse #11 |1.0091x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|46 |opt:slp-max-reg-size=512      |Reuse #11 |1.0091x     |         |ablation|
|6  |opt:inline-threshold=900      |Pass      |1.0061x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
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
|2,512,512,8,160  |False |68.267     |56.214      |1.2142x|      |
|2,512,512,8,160  |True  |59.651     |50.926      |1.1708x|      |
|2,513,769,8,160  |False |100.864    |85.152      |1.1848x|      |
|2,513,769,8,160  |True  |96.293     |89.234      |1.0799x|      |
|1,64,64,1,160    |False |12.365     |9.872       |1.2545x|yes   |
|1,64,64,1,160    |True  |8.229      |6.814       |1.2011x|yes   |
|1,2048,2048,8,160|False |419.069    |395.115     |1.0604x|yes   |
|1,2048,2048,8,160|True  |252.240    |240.176     |1.0497x|yes   |
|8,256,256,8,160  |False |86.838     |63.797      |1.3712x|yes   |
|8,256,256,8,160  |True  |67.699     |48.509      |1.3954x|yes   |
|2,256,256,16,160 |False |45.755     |33.261      |1.3750x|yes   |
|2,256,256,16,160 |True  |40.570     |32.837      |1.2344x|yes   |
|1,1024,128,8,160 |False |32.654     |18.677      |1.7490x|yes   |
|1,1024,128,8,160 |True  |22.144     |11.786      |1.8898x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **0.9991x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inline-threshold=57600` `--slp-max-reg-size=512`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2830x            |-22.06%       |1.0497x    |1.3352x      |
|2     |1.2816x            |-21.98%       |1.0501x    |1.3336x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inlinehint-threshold=20800` `--slp-max-reg-size=2048` `--slp-threshold=1`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2809x            |-21.93%       |1.0514x    |1.3330x      |
|2     |1.2769x            |-21.69%       |1.0478x    |1.3274x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=14400` `--inlinehint-threshold=20800` `--slp-max-reg-size=512` `--slp-min-reg-size=512`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2529x            |-20.19%       |1.0419x    |1.2988x      |
|2     |1.2574x            |-20.47%       |1.0450x    |1.3050x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |108     |233 of 233     |18            |6       |
|llc  |53   |53      |96 of 96       |3             |2       |
|ptxas|13   |13      |21 of 21       |8             |0       |

Screening budget 30.0 min (`screening.minutes`): 350 of 350 candidate values compiled in 29.1 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 46 configurations (46 new this run, 8 answered from the knowledge base); 23 GPU evaluations; 5.5 min wall time.
- Stage cost split: opt 43.9s, llc 0.3s, ptxas 1.3s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:slp-max-reg-size, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold with TPE, refined llc:nvptx-sched4reg, llc:pre-RA-sched by grid. Stage cache saved 27.8 min of compilation (13.2 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inline-threshold=57600` → passed 1.1387x; from best single flag in ranking (1.141x)
- Warm start `--inline-threshold=57600` `--slp-max-reg-size=512` → passed 1.1621x; from best pair in ranking (1.162x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `60e446d07ca95593f6392071de2577837f2dfaa3b3a1624f321c198301281c60`.
- Input IR SHA256: `b4eaf41c6f8a5ba35a70afb44ff515f35f6fb8877d405d65026c2db9ca3672d5`.
- Baseline cubin SHA256: `99f3ff2f782513e140035e7f3f879f4542fe20767b8e818884dfdaea9d763edf`.
- Suggested cubin SHA256: `cc6d9571210e7b77d8e30f512f63d94717cb466bdb40d0d466cdd54beac03658`.
- Tools: opt: Ubuntu LLVM version 18.1.3; llc: Ubuntu LLVM version 18.1.3; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `4cf99da5a182c332`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
