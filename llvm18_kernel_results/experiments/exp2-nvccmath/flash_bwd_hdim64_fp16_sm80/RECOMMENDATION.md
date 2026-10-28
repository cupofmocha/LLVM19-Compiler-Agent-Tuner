# Compiler-option results: flash_bwd_hdim64_fp16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-27 04:04:03.

优化实验结果

## Baseline settings

|Compiler / option     |Setting                  |
|----------------------|-------------------------|
|opt base arguments    |-passes=default<O3>      |
|llc base arguments    |-O3 -march=nvptx64       |
|                      |-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments  |-arch=sm_86 -O3 -v       |
|opt --inline-threshold|default                  |
|opt --slp-min-reg-size|default                  |

`default` = flag omitted, so the compiler's own default applies (not disabled). Tunable options appear only where the suggested configuration changes them; every other option is at its compiler default in both builds.

Baseline compiler commands:

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_bwd_hdim64_fp16_sm80.raw.bc -o flash_bwd_hdim64_fp16_sm80.opt.bc
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_bwd_hdim64_fp16_sm80.opt.bc -o flash_bwd_hdim64_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_bwd_hdim64_fp16_sm80.ptx -o flash_bwd_hdim64_fp16_sm80.cubin
```

The reference is the default build with the settings above. Omitted flags use compiler defaults; they are not disabled.

## Suggested configuration

Workloads. A shape is `B,Sq,Sk,H` (batch, query length, key/value length, heads; the head dimension is fixed by the kernel file). Every shape runs causal and non-causal, so one shape gives 2 benchmarks.

- `default` (search): 3 shapes, 6 benchmarks: 2,128,128,8; 2,512,512,8; 2,513,769,8. Every configuration in the search is scored on these.
- `extended` (confirmation): 10 shapes, 20 benchmarks: the 3 search shapes plus 7 more. Used only for the final confirmation of the best configurations, in fresh processes.
- Unseen shapes: 7 of the `extended` shapes (14 benchmarks): 1,64,64,1; 1,1024,1024,8; 1,2048,2048,8; 8,256,256,8; 2,256,256,16; 1,128,1024,8; 1,1024,128,8. The search never measured these shapes, so their speedup shows whether the gain carries over to new inputs.

**Use the suggested configuration.** Confirmed speedup **1.7471x**; equivalent geometric-mean runtime change **-42.76%** (positive means slower).

|Compiler / option     |Baseline                 |Suggested                |
|----------------------|-------------------------|-------------------------|
|opt base arguments    |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments    |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                      |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments  |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inline-threshold|default                  |**3600**                 |
|opt --slp-min-reg-size|default                  |**512**                  |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inlinehint-threshold`, opt `--inline-instr-cost`, opt `--slp-max-vf`, opt `--slp-threshold`, opt `--vectorize-slp`, llc `--disable-nvptx-load-store-vectorizer`, llc `--nvptx-sched4reg`, llc `--pre-RA-sched`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_bwd_hdim64_fp16_sm80.raw.bc -o flash_bwd_hdim64_fp16_sm80.opt.bc --inline-threshold=3600 --slp-min-reg-size=512
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_bwd_hdim64_fp16_sm80.opt.bc -o flash_bwd_hdim64_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_bwd_hdim64_fp16_sm80.ptx -o flash_bwd_hdim64_fp16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.7471x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.7679x**; worst single workload 1.3958x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.6989x.
- Accuracy vs FP32 reference over 90 validation cases: max output error 1.19e-02 (baseline 1.19e-02), max LSE error 0.00e+00 (baseline 0.00e+00); gate: ≤ 2.0x baseline.
- Kernel coverage: 7/14 kernels in the binary ran during validation; the other 7 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 1420 → 2076, spill_store_bytes 1208 → 1556, stack_frame_bytes 904 → 360.
- Compile time: 246.7 s → 322.7 s.
- Binary: `eb890d03a4d37e89` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                    |Without it|Verdict|
|------------------------|----------|-------|
|--inline-threshold=3600 |1.0669x   |kept   |
|--slp-min-reg-size=512  |1.5505x   |kept   |
|--pre-RA-sched=list-burr|1.6890x   |kept   |

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.6989x (search winner before simplification 1.6989x).

The final choice differs from this table: in the confirmation runs a configuration with fewer flags performed within the same tolerance, so the simpler one was recommended (see the confirmation section).

## Coverage and all trials

Trial states: {'duplicate': 74, 'passed': 41}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 4 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|41 |opt:inline-threshold=3600     |Pass      |1.6989x     |1.7379x  |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|42 |opt:inline-threshold=3600     |Reuse #41 |1.6989x     |1.7379x  |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|48 |opt:inline-threshold=3600     |Reuse #41 |1.6989x     |1.7379x  |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|40 |opt:inline-threshold=3600     |Pass      |1.6933x     |1.7349x  |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|45 |opt:inline-threshold=3600     |Reuse #40 |1.6933x     |1.7349x  |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|43 |opt:inline-threshold=3600     |Pass      |1.6929x     |1.7370x  |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|44 |opt:inline-threshold=3600     |Reuse #43 |1.6929x     |1.7370x  |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|3  |opt:inline-threshold=3600     |Pass      |1.6890x     |1.7471x  |warm    |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|14 |opt:inline-threshold=14400    |Reuse #3  |1.6890x     |1.7471x  |tpe     |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|18 |opt:inline-threshold=14400    |Reuse #3  |1.6890x     |1.7471x  |tpe     |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|19 |opt:inline-threshold=14400    |Reuse #3  |1.6890x     |1.7471x  |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|31 |opt:inline-threshold=3600     |Reuse #3  |1.6890x     |1.7471x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|32 |opt:inline-threshold=14400    |Reuse #3  |1.6890x     |1.7471x  |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|33 |opt:inline-threshold=14400    |Reuse #3  |1.6890x     |1.7471x  |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|37 |opt:inline-threshold=3600     |Reuse #3  |1.6890x     |1.7471x  |tpe     |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|39 |opt:inline-threshold=3600     |Reuse #3  |1.6890x     |1.7471x  |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|46 |opt:inline-threshold=3600     |Reuse #3  |1.6890x     |1.7471x  |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|47 |opt:inline-threshold=3600     |Pass      |1.6483x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|51 |opt:inline-threshold=3600     |Reuse #47 |1.6483x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|56 |opt:inline-threshold=3600     |Reuse #47 |1.6483x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|50 |opt:inline-threshold=3600     |Pass      |1.6406x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|54 |opt:inline-threshold=3600     |Reuse #50 |1.6406x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|52 |opt:inline-threshold=3600     |Pass      |1.6375x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|53 |opt:inline-threshold=3600     |Reuse #52 |1.6375x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|57 |opt:inline-threshold=3600     |Reuse #52 |1.6375x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|60 |opt:inline-threshold=57600    |Pass      |1.6371x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|63 |opt:inline-threshold=57600    |Reuse #60 |1.6371x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|59 |opt:inline-threshold=57600    |Pass      |1.6362x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|64 |opt:inline-threshold=57600    |Reuse #59 |1.6362x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|90 |opt:inline-threshold=3600     |Pass      |1.6349x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|91 |opt:inline-threshold=3600     |Reuse #90 |1.6349x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|95 |opt:inline-threshold=3600     |Reuse #90 |1.6349x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|87 |opt:inline-threshold=3600     |Pass      |1.6330x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|92 |opt:inline-threshold=3600     |Reuse #87 |1.6330x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|89 |opt:inline-threshold=3600     |Pass      |1.6327x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|93 |opt:inline-threshold=3600     |Reuse #89 |1.6327x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|4  |opt:inline-threshold=900      |Pass      |1.6321x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|5  |opt:inline-threshold=14400    |Reuse #4  |1.6321x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|9  |opt:inline-threshold=3600     |Reuse #4  |1.6321x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|12 |opt:inline-threshold=3600     |Reuse #4  |1.6321x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|16 |opt:inlinehint-threshold=83200|Reuse #4  |1.6321x     |         |tpe     |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|17 |opt:inline-threshold=57600    |Reuse #4  |1.6321x     |         |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|23 |opt:inline-threshold=14400    |Reuse #4  |1.6321x     |         |tpe     |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|26 |opt:inlinehint-threshold=20800|Reuse #4  |1.6321x     |         |tpe     |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|29 |opt:inline-threshold=14400    |Reuse #4  |1.6321x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|30 |opt:inline-threshold=14400    |Reuse #4  |1.6321x     |         |tpe     |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|35 |opt:inline-threshold=3600     |Reuse #4  |1.6321x     |         |tpe     |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|36 |opt:inline-threshold=14400    |Reuse #4  |1.6321x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|38 |opt:inline-threshold=3600     |Reuse #4  |1.6321x     |         |tpe     |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|58 |opt:inline-threshold=57600    |Reuse #4  |1.6321x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|65 |opt:inline-threshold=57600    |Reuse #4  |1.6321x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|61 |opt:inline-threshold=57600    |Pass      |1.6311x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|62 |opt:inline-threshold=57600    |Reuse #61 |1.6311x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|66 |opt:inline-threshold=57600    |Reuse #61 |1.6311x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|49 |opt:inline-threshold=3600     |Pass      |1.6286x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|55 |opt:inline-threshold=3600     |Reuse #49 |1.6286x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|84 |opt:inline-threshold=3600     |Pass      |1.6086x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|88 |opt:inline-threshold=3600     |Reuse #84 |1.6086x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|94 |opt:inline-threshold=3600     |Reuse #84 |1.6086x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|69 |opt:inline-threshold=57600    |Pass      |1.5799x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|73 |opt:inline-threshold=57600    |Reuse #69 |1.5799x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|71 |opt:inline-threshold=57600    |Pass      |1.5780x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|72 |opt:inline-threshold=57600    |Reuse #71 |1.5780x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|78 |opt:inline-threshold=57600    |Reuse #71 |1.5780x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|67 |opt:inline-threshold=57600    |Pass      |1.5776x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|68 |opt:inline-threshold=57600    |Reuse #67 |1.5776x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|77 |opt:inline-threshold=57600    |Reuse #67 |1.5776x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|70 |opt:inline-threshold=57600    |Pass      |1.5769x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|74 |opt:inline-threshold=57600    |Reuse #70 |1.5769x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|2  |opt:inline-threshold=3600     |Pass      |1.5508x     |         |warm    |
|15 |opt:inline-threshold=56       |Reuse #2  |1.5508x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|25 |opt:inline-threshold=14400    |Reuse #2  |1.5508x     |         |tpe     |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|79 |opt:inline-threshold=3600     |Reuse #2  |1.5508x     |         |refine  |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|85 |opt:inline-threshold=3600     |Reuse #2  |1.5508x     |         |refine  |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|80 |opt:inline-threshold=3600     |Pass      |1.5505x     |         |refine  |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|81 |opt:inline-threshold=3600     |Reuse #80 |1.5505x     |         |refine  |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|86 |opt:inline-threshold=3600     |Reuse #80 |1.5505x     |         |refine  |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|75 |opt:inline-threshold=3600     |Pass      |1.5378x     |         |refine  |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|82 |opt:inline-threshold=3600     |Reuse #75 |1.5378x     |         |refine  |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|76 |opt:inline-threshold=3600     |Pass      |1.5315x     |         |refine  |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|83 |opt:inline-threshold=3600     |Reuse #76 |1.5315x     |         |refine  |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|97 |opt:inline-threshold=900      |Pass      |1.0681x     |         |refine  |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|101|opt:inline-threshold=900      |Reuse #97 |1.0681x     |         |refine  |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|115|opt:slp-min-reg-size=512      |Pass      |1.0669x     |         |ablation|
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|99 |opt:inline-threshold=900      |Pass      |1.0666x     |         |refine  |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|100|opt:inline-threshold=900      |Reuse #99 |1.0666x     |         |refine  |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|104|opt:inline-threshold=900      |Reuse #99 |1.0666x     |         |refine  |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|98 |opt:inline-threshold=900      |Pass      |1.0663x     |         |refine  |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|102|opt:inline-threshold=900      |Reuse #98 |1.0663x     |         |refine  |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|28 |opt:inline-threshold=900      |Pass      |1.0574x     |         |tpe     |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|96 |opt:inline-threshold=900      |Reuse #28 |1.0574x     |         |refine  |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|103|opt:inline-threshold=900      |Reuse #28 |1.0574x     |         |refine  |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|20 |opt:inline-threshold=3600     |Pass      |1.0564x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|24 |opt:inline-threshold=14400    |Reuse #20 |1.0564x     |         |tpe     |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|6  |opt:inline-threshold=900      |Pass      |1.0506x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|8  |opt:inline-threshold=3600     |Reuse #6  |1.0506x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|13 |opt:inline-threshold=900      |Reuse #6  |1.0506x     |         |tpe     |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|22 |opt:inline-threshold=14400    |Reuse #6  |1.0506x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|11 |opt:inline-threshold=3600     |Pass      |1.0504x     |         |tpe     |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|107|opt:inline-threshold=900      |Pass      |1.0431x     |         |refine  |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|111|opt:inline-threshold=900      |Reuse #107|1.0431x     |         |refine  |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|109|opt:inline-threshold=900      |Pass      |1.0421x     |         |refine  |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|110|opt:inline-threshold=900      |Reuse #109|1.0421x     |         |refine  |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|113|opt:inline-threshold=900      |Reuse #109|1.0421x     |         |refine  |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|108|opt:inline-threshold=900      |Pass      |1.0412x     |         |refine  |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|112|opt:inline-threshold=900      |Reuse #108|1.0412x     |         |refine  |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|105|opt:inline-threshold=900      |Pass      |1.0316x     |         |refine  |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|106|opt:inline-threshold=900      |Reuse #105|1.0316x     |         |refine  |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|114|opt:inline-threshold=900      |Reuse #105|1.0316x     |         |refine  |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|1  |(defaults)                    |Reuse base|1.0000x     |         |baseline|
|27 |opt:inline-threshold=56       |Pass      |0.9004x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|34 |opt:inline-threshold=56       |Pass      |0.7553x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|21 |opt:inline-instr-cost=20      |Pass      |0.7539x     |         |tpe     |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|7  |opt:inline-threshold=56       |Pass      |0.7210x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|10 |opt:inline-threshold=56       |Pass      |0.6937x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |

Flags use short names: `opt:inline-threshold` = opt `--inline-threshold`; `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:inline-instr-cost` = opt `--inline-instr-cost`; `opt:slp-max-vf` = opt `--slp-max-vf`; `opt:slp-min-reg-size` = opt `--slp-min-reg-size`; `opt:slp-threshold` = opt `--slp-threshold`; `opt:vectorize-slp` = opt `--vectorize-slp`; `llc:disable-nvptx-load-store-vectorizer` = llc `--disable-nvptx-load-store-vectorizer`; `llc:nvptx-sched4reg` = llc `--nvptx-sched4reg`; `llc:pre-RA-sched` = llc `--pre-RA-sched`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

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
|2,128,128,8,64  |False |34.379     |23.142      |1.4882x|      |
|2,128,128,8,64  |True  |34.582     |23.589      |1.4653x|      |
|2,512,512,8,64  |False |125.544    |67.181      |1.8700x|      |
|2,512,512,8,64  |True  |123.850    |67.944      |1.8237x|      |
|2,513,769,8,64  |False |250.453    |133.550     |1.8760x|      |
|2,513,769,8,64  |True  |185.762    |106.074     |1.7507x|      |
|1,64,64,1,64    |False |22.502     |15.485      |1.4548x|yes   |
|1,64,64,1,64    |True  |22.547     |16.178      |1.3958x|yes   |
|1,1024,1024,8,64|False |209.640    |114.242     |1.8347x|yes   |
|1,1024,1024,8,64|True  |207.421    |116.902     |1.7734x|yes   |
|1,2048,2048,8,64|False |745.331    |418.237     |1.7796x|yes   |
|1,2048,2048,8,64|True  |529.632    |303.723     |1.7438x|yes   |
|8,256,256,8,64  |False |161.211    |83.405      |1.9321x|yes   |
|8,256,256,8,64  |True  |158.133    |83.477      |1.8962x|yes   |
|2,256,256,16,64 |False |83.947     |43.042      |1.9480x|yes   |
|2,256,256,16,64 |True  |81.979     |44.061      |1.8635x|yes   |
|1,128,1024,8,64 |False |55.104     |24.525      |2.2463x|yes   |
|1,128,1024,8,64 |True  |55.299     |25.485      |2.1684x|yes   |
|1,1024,128,8,64 |False |162.190    |110.328     |1.4715x|yes   |
|1,1024,128,8,64 |True  |38.690     |26.098      |1.4735x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 4 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **0.9984x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inline-threshold=3600` `--slp-min-reg-size=512`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.7473x            |-42.77%       |1.3958x    |1.7664x      |
|2     |1.7468x            |-42.75%       |1.4001x    |1.7693x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=3600` `--slp-min-reg-size=512` `--pre-RA-sched=list-burr`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.7387x            |-42.48%       |1.4115x    |1.7566x      |
|2     |1.7371x            |-42.43%       |1.4117x    |1.7569x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=3600` `--slp-min-reg-size=512` `--pre-RA-sched=list-hybrid`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.7345x            |-42.34%       |1.4071x    |1.7546x      |
|2     |1.7353x            |-42.37%       |1.4048x    |1.7549x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=3600` `--slp-min-reg-size=512` `--pre-RA-sched=list-ilp`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.7363x            |-42.41%       |1.4434x    |1.7573x      |
|2     |1.7377x            |-42.45%       |1.4417x    |1.7580x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |55      |126 of 233     |14            |7       |
|llc  |55   |55      |99 of 99       |9             |3       |
|ptxas|13   |13      |21 of 21       |9             |0       |

Screening budget 90.0 min (`screening.minutes`): 246 of 353 candidate values compiled in 96.9 min; 107 values of 53 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 115 configurations (115 new this run, 13 answered from the knowledge base); 50 GPU evaluations; 50.4 min wall time.
- Stage cost split: opt 244.3s, llc 0.5s, ptxas 1.8s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:inline-instr-cost, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined llc:disable-nvptx-load-store-vectorizer, llc:nvptx-sched4reg, llc:pre-RA-sched by grid. Stage cache saved 406.5 min of compilation (171.0 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inline-threshold=3600` → passed 1.5508x; from best single flag in ranking (1.555x)
- Warm start `--inline-threshold=3600` `--slp-min-reg-size=512` → passed 1.6890x; from best pair in ranking (1.708x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `2d6e161b069d5fcabc8850d2a2a7e4fee717b590af68c4040e5e53b5cbef9836`.
- Input IR SHA256: `165506a83a941b9426308f1e3b95a5bee2a9e06955a45ecf2aedd014f19e8fa7`.
- Baseline cubin SHA256: `26732e88be757c599f508df0cb3a43525c24e315b25c4f41cf0c63eafe7adf9e`.
- Suggested cubin SHA256: `eb890d03a4d37e891ac8102d197d2e6099f12261f45a5a738d2f7af8d7cd6e64`.
- Tools: opt: Ubuntu LLVM version 18.1.3; llc: Ubuntu LLVM version 18.1.3; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `4cf99da5a182c332`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
