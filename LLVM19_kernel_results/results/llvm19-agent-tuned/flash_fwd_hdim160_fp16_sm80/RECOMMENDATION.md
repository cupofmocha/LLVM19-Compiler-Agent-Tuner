# Compiler-option results: flash_fwd_hdim160_fp16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-27 12:57:16.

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

**Use the suggested configuration.** Confirmed speedup **1.2905x**; equivalent geometric-mean runtime change **-22.51%** (positive means slower).

|Compiler / option         |Baseline                 |Suggested                |
|--------------------------|-------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inlinehint-threshold|default                  |**5200**                 |
|opt --slp-max-reg-size    |default                  |**512**                  |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inline-threshold`, opt `--slp-max-vf`, opt `--slp-min-reg-size`, opt `--slp-threshold`, llc `--nvptx-sched4reg`, llc `--pre-RA-sched`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/opt '-passes=default<O3>' flash_fwd_hdim160_fp16_sm80.raw.bc -o flash_fwd_hdim160_fp16_sm80.opt.bc --inlinehint-threshold=5200 --slp-max-reg-size=512
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim160_fp16_sm80.opt.bc -o flash_fwd_hdim160_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim160_fp16_sm80.ptx -o flash_fwd_hdim160_fp16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.2905x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.3444x**; worst single workload 1.0465x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.1662x.
- Accuracy vs FP32 reference over 48 validation cases: max output error 1.95e-03 (baseline 1.95e-03), max LSE error 4.58e-05 (baseline 4.58e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 2/4 kernels in the binary ran during validation; the other 2 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 412 → 568, spill_store_bytes 228 → 384, stack_frame_bytes 560 → 616.
- Compile time: 30.9 s → 40.0 s.
- Binary: `167f5a5dd176d120` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                       |Without it|Verdict|
|---------------------------|----------|-------|
|--inlinehint-threshold=5200|1.0098x   |kept   |
|--slp-max-reg-size=512     |1.1402x   |kept   |

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.1662x (search winner before simplification 1.1662x).

## Coverage and all trials

Trial states: {'duplicate': 26, 'passed': 20}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|3  |opt:inlinehint-threshold=5200 |Pass      |1.1662x     |1.2905x  |warm    |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|19 |opt:inlinehint-threshold=5200 |Reuse #3  |1.1662x     |1.2905x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|26 |opt:inlinehint-threshold=5200 |Reuse #3  |1.1662x     |1.2905x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|18 |opt:inline-threshold=56       |Pass      |1.1661x     |1.2894x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|28 |opt:inline-threshold=56       |Reuse #18 |1.1661x     |1.2894x  |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|35 |opt:inline-threshold=56       |Reuse #18 |1.1661x     |1.2894x  |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|9  |opt:inlinehint-threshold=20800|Pass      |1.1645x     |1.2864x  |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|17 |opt:inlinehint-threshold=20800|Reuse #9  |1.1645x     |1.2864x  |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|37 |opt:inlinehint-threshold=20800|Reuse #9  |1.1645x     |1.2864x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|44 |opt:inlinehint-threshold=20800|Reuse #9  |1.1645x     |1.2864x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|16 |opt:inlinehint-threshold=5200 |Pass      |1.1639x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|12 |opt:inline-threshold=14400    |Pass      |1.1503x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|13 |opt:inline-threshold=14400    |Reuse #12 |1.1503x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|6  |opt:inline-threshold=56       |Pass      |1.1500x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|14 |opt:inline-threshold=900      |Reuse #6  |1.1500x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|21 |opt:inlinehint-threshold=5200 |Pass      |1.1468x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|22 |opt:inlinehint-threshold=5200 |Reuse #21 |1.1468x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|27 |opt:inlinehint-threshold=5200 |Reuse #21 |1.1468x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|31 |opt:inline-threshold=56       |Pass      |1.1458x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|32 |opt:inline-threshold=56       |Reuse #31 |1.1458x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|36 |opt:inline-threshold=56       |Reuse #31 |1.1458x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|23 |opt:inlinehint-threshold=5200 |Pass      |1.1456x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|24 |opt:inlinehint-threshold=5200 |Reuse #23 |1.1456x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|29 |opt:inline-threshold=56       |Pass      |1.1455x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|33 |opt:inline-threshold=56       |Reuse #29 |1.1455x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|40 |opt:inlinehint-threshold=20800|Pass      |1.1453x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|41 |opt:inlinehint-threshold=20800|Reuse #40 |1.1453x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|45 |opt:inlinehint-threshold=20800|Reuse #40 |1.1453x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|30 |opt:inline-threshold=56       |Pass      |1.1448x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|34 |opt:inline-threshold=56       |Reuse #30 |1.1448x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|39 |opt:inlinehint-threshold=20800|Pass      |1.1438x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|42 |opt:inlinehint-threshold=20800|Reuse #39 |1.1438x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|20 |opt:inlinehint-threshold=5200 |Pass      |1.1437x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|25 |opt:inlinehint-threshold=5200 |Reuse #20 |1.1437x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|15 |opt:inlinehint-threshold=20800|Pass      |1.1428x     |         |tpe     |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|38 |opt:inlinehint-threshold=20800|Pass      |1.1428x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|43 |opt:inlinehint-threshold=20800|Reuse #38 |1.1428x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|2  |opt:inlinehint-threshold=5200 |Pass      |1.1402x     |         |warm    |
|7  |opt:inline-threshold=3600     |Pass      |1.1029x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|11 |opt:inline-threshold=3600     |Reuse #7  |1.1029x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|46 |opt:slp-max-reg-size=512      |Pass      |1.0098x     |         |ablation|
|4  |opt:inline-threshold=900      |Pass      |1.0053x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|5  |opt:inline-threshold=56       |Reuse #4  |1.0053x     |         |tpe     |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|8  |opt:inline-threshold=900      |Reuse #4  |1.0053x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|10 |opt:inlinehint-threshold=1300 |Reuse #4  |1.0053x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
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
|2,512,512,8,160  |False |72.117     |59.374      |1.2181x|      |
|2,512,512,8,160  |True  |59.707     |50.858      |1.1747x|      |
|2,513,769,8,160  |False |101.754    |85.278      |1.1927x|      |
|2,513,769,8,160  |True  |96.341     |89.320      |1.0780x|      |
|1,64,64,1,160    |False |12.477     |9.712       |1.2814x|yes   |
|1,64,64,1,160    |True  |8.318      |6.810       |1.2125x|yes   |
|1,2048,2048,8,160|False |416.606    |391.238     |1.0649x|yes   |
|1,2048,2048,8,160|True  |265.622    |253.507     |1.0465x|yes   |
|8,256,256,8,160  |False |88.707     |63.939      |1.3873x|yes   |
|8,256,256,8,160  |True  |68.434     |49.310      |1.3872x|yes   |
|2,256,256,16,160 |False |46.138     |33.093      |1.3953x|yes   |
|2,256,256,16,160 |True  |41.822     |33.896      |1.2327x|yes   |
|1,1024,128,8,160 |False |33.410     |18.805      |1.7746x|yes   |
|1,1024,128,8,160 |True  |21.870     |11.510      |1.9047x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **0.9998x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inlinehint-threshold=5200` `--slp-max-reg-size=512`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2908x            |-22.53%       |1.0465x    |1.3450x      |
|2     |1.2903x            |-22.50%       |1.0485x    |1.3437x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=56` `--inlinehint-threshold=20800` `--slp-max-reg-size=512` `--slp-max-vf=16`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2913x            |-22.56%       |1.0500x    |1.3462x      |
|2     |1.2875x            |-22.33%       |1.0490x    |1.3402x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inlinehint-threshold=20800` `--slp-max-reg-size=512` `--slp-threshold=1`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2866x            |-22.27%       |1.0466x    |1.3389x      |
|2     |1.2863x            |-22.26%       |1.0463x    |1.3387x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |112  |112     |241 of 241     |19            |6       |
|llc  |58   |58      |106 of 106     |3             |2       |
|ptxas|13   |13      |21 of 21       |8             |0       |

Screening budget 30.0 min (`screening.minutes`): 368 of 368 candidate values compiled in 20.2 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 46 configurations (46 new this run, 8 answered from the knowledge base); 27 GPU evaluations; 4.5 min wall time.
- Stage cost split: opt 29.2s, llc 0.3s, ptxas 1.4s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:slp-max-reg-size, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold with TPE, refined llc:nvptx-sched4reg, llc:pre-RA-sched by grid. Stage cache saved 18.3 min of compilation (8.8 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inlinehint-threshold=5200` → passed 1.1402x; from best single flag in ranking (1.146x)
- Warm start `--inlinehint-threshold=5200` `--slp-max-reg-size=512` → passed 1.1662x; from best pair in ranking (1.166x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `e0747e14578b39692c300425ea3590831073fed7abc0177baffa207e7f07af04`.
- Input IR SHA256: `bb6288ad46059de19ed8321349ff5355c49baee27f472e8cb7979bceb746387f`.
- Baseline cubin SHA256: `b31a43a182e82cbc6c0390de8e5cc3fd86c75319df2f51254d01bd388f85d729`.
- Suggested cubin SHA256: `167f5a5dd176d1202d08e951e89fb2123dcc7de3669a9780c7508c5adc77ddd5`.
- Tools: opt: LLVM (http://llvm.org/):; llc: LLVM (http://llvm.org/):; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `eaa00a5f60ed0e87`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
