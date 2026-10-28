# Compiler-option results: flash_bwd_hdim64_fp16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-28 13:18:47.

优化实验结果

## Baseline settings

|Compiler / option         |Setting                  |
|--------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |
|opt --inline-threshold    |default                  |
|opt --slp-max-vf          |default                  |
|ptxas --disable-optimizer-|default                  |
|constants                 |                         |

`default` = flag omitted, so the compiler's own default applies (not disabled). Tunable options appear only where the suggested configuration changes them; every other option is at its compiler default in both builds.

Baseline compiler commands:

```bash
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/opt '-passes=default<O3>' flash_bwd_hdim64_fp16_sm80.raw.bc -o flash_bwd_hdim64_fp16_sm80.opt.bc
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_bwd_hdim64_fp16_sm80.opt.bc -o flash_bwd_hdim64_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_bwd_hdim64_fp16_sm80.ptx -o flash_bwd_hdim64_fp16_sm80.cubin
```

The reference is the default build with the settings above. Omitted flags use compiler defaults; they are not disabled.

## Suggested configuration

Workloads. A shape is `B,Sq,Sk,H` (batch, query length, key/value length, heads; the head dimension is fixed by the kernel file). Every shape runs causal and non-causal, so one shape gives 2 benchmarks.

- `default` (search): 3 shapes, 6 benchmarks: 2,128,128,8; 2,512,512,8; 2,513,769,8. Every configuration in the search is scored on these.
- `extended` (confirmation): 10 shapes, 20 benchmarks: the 3 search shapes plus 7 more. Used only for the final confirmation of the best configurations, in fresh processes.
- Unseen shapes: 7 of the `extended` shapes (14 benchmarks): 1,64,64,1; 1,1024,1024,8; 1,2048,2048,8; 8,256,256,8; 2,256,256,16; 1,128,1024,8; 1,1024,128,8. The search never measured these shapes, so their speedup shows whether the gain carries over to new inputs.

**Use the suggested configuration.** Confirmed speedup **1.7213x**; equivalent geometric-mean runtime change **-41.91%** (positive means slower).

|Compiler / option         |Baseline                 |Suggested                |
|--------------------------|-------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inline-threshold    |default                  |**3600**                 |
|opt --slp-max-vf          |default                  |**1**                    |
|ptxas --disable-optimizer-|default                  |**true**                 |
|constants                 |                         |                         |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inlinehint-threshold`, opt `--inline-instr-cost`, opt `--slp-min-reg-size`, opt `--slp-threshold`, opt `--vectorize-slp`, llc `--disable-nvptx-load-store-vectorizer`, llc `--tail-dup-size`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/opt '-passes=default<O3>' flash_bwd_hdim64_fp16_sm80.raw.bc -o flash_bwd_hdim64_fp16_sm80.opt.bc --inline-threshold=3600 --slp-max-vf=1
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_bwd_hdim64_fp16_sm80.opt.bc -o flash_bwd_hdim64_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_bwd_hdim64_fp16_sm80.ptx -o flash_bwd_hdim64_fp16_sm80.cubin --disable-optimizer-constants
```

## Evidence

- Confirmed speedup: **1.7213x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.7409x**; worst single workload 1.3584x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.6819x.
- Accuracy vs FP32 reference over 90 validation cases: max output error 1.19e-02 (baseline 1.19e-02), max LSE error 0.00e+00 (baseline 0.00e+00); gate: ≤ 2.0x baseline.
- Kernel coverage: 7/14 kernels in the binary ran during validation; the other 7 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 1348 → 1724, spill_store_bytes 1096 → 1068, stack_frame_bytes 864 → 312.
- Compile time: 156.6 s → 202.0 s.
- Binary: `47b507f604154dc2` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                   |Without it|Verdict|
|-----------------------|----------|-------|
|--inline-threshold=3600|1.0482x   |kept   |
|--slp-max-vf=1         |1.5441x   |kept   |
|--tail-dup-size=8      |1.6720x   |kept   |

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.6819x (search winner before simplification 1.6819x).

The final choice differs from this table: in the confirmation runs a configuration with fewer flags performed within the same tolerance, so the simpler one was recommended (see the confirmation section).

## Coverage and all trials

Trial states: {'duplicate': 65, 'passed': 34}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 4 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|42 |opt:inline-threshold=3600     |Pass      |1.6819x     |1.7165x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:tail-dup-size=8           |          |            |         |        |
|44 |opt:inline-threshold=3600     |Reuse #42 |1.6819x     |1.7165x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:tail-dup-size=32          |          |            |         |        |
|40 |opt:inline-threshold=3600     |Pass      |1.6800x     |1.7213x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|41 |opt:inline-threshold=3600     |Reuse #40 |1.6800x     |1.7213x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:tail-dup-size=1           |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|43 |opt:inline-threshold=3600     |Pass      |1.6785x     |1.7245x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:tail-dup-size=8           |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|45 |opt:inline-threshold=3600     |Reuse #43 |1.6785x     |1.7245x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:tail-dup-size=32          |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|2  |opt:inline-threshold=3600     |Pass      |1.6720x     |1.7157x  |warm    |
|   |opt:slp-max-vf=1              |          |            |         |        |
|4  |opt:inline-threshold=57600    |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|5  |opt:inline-threshold=14400    |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|11 |opt:inline-threshold=3600     |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|12 |opt:inline-threshold=3600     |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|13 |opt:inline-threshold=3600     |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|14 |opt:inline-threshold=57600    |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|15 |opt:inline-threshold=14400    |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|16 |opt:inline-threshold=57600    |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|17 |opt:inline-threshold=14400    |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|19 |opt:inline-threshold=14400    |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|21 |opt:inline-threshold=900      |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|22 |opt:inline-threshold=56       |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|24 |opt:inline-threshold=57600    |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|25 |opt:inline-threshold=14400    |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|26 |opt:inline-threshold=14400    |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|28 |opt:inline-threshold=57600    |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|29 |opt:inline-threshold=14400    |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|30 |opt:inline-threshold=57600    |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|33 |opt:inline-threshold=3600     |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|36 |opt:inline-threshold=57600    |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|37 |opt:inline-threshold=57600    |Reuse #2  |1.6720x     |1.7157x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|39 |opt:inline-threshold=3600     |Reuse #2  |1.6720x     |1.7157x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:tail-dup-size=1           |          |            |         |        |
|50 |opt:inline-threshold=3600     |Pass      |1.6174x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=8           |          |            |         |        |
|53 |opt:inline-threshold=3600     |Reuse #50 |1.6174x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=32          |          |            |         |        |
|51 |opt:inline-threshold=3600     |Pass      |1.6163x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=8           |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|52 |opt:inline-threshold=3600     |Reuse #51 |1.6163x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=32          |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|48 |opt:inline-threshold=3600     |Pass      |1.6129x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|49 |opt:inline-threshold=3600     |Reuse #48 |1.6129x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=1           |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|46 |opt:inline-threshold=3600     |Pass      |1.6110x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|47 |opt:inline-threshold=3600     |Reuse #46 |1.6110x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=1           |          |            |         |        |
|62 |opt:inline-threshold=3600     |Pass      |1.6098x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|64 |opt:inline-threshold=3600     |Reuse #62 |1.6098x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=1           |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|61 |opt:inline-threshold=3600     |Pass      |1.6086x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|63 |opt:inline-threshold=3600     |Reuse #61 |1.6086x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=1           |          |            |         |        |
|65 |opt:inline-threshold=3600     |Pass      |1.6083x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=8           |          |            |         |        |
|66 |opt:inline-threshold=3600     |Reuse #65 |1.6083x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=32          |          |            |         |        |
|67 |opt:inline-threshold=3600     |Pass      |1.6067x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=8           |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|68 |opt:inline-threshold=3600     |Reuse #67 |1.6067x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=32          |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|59 |opt:inline-threshold=3600     |Pass      |1.5555x     |         |refine  |
|   |llc:tail-dup-size=8           |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|60 |opt:inline-threshold=3600     |Reuse #59 |1.5555x     |         |refine  |
|   |llc:tail-dup-size=32          |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|54 |opt:inline-threshold=3600     |Pass      |1.5502x     |         |refine  |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|56 |opt:inline-threshold=3600     |Reuse #54 |1.5502x     |         |refine  |
|   |llc:tail-dup-size=1           |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|57 |opt:inline-threshold=3600     |Pass      |1.5441x     |         |refine  |
|   |llc:tail-dup-size=8           |          |            |         |        |
|58 |opt:inline-threshold=3600     |Reuse #57 |1.5441x     |         |refine  |
|   |llc:tail-dup-size=32          |          |            |         |        |
|3  |opt:inline-threshold=3600     |Pass      |1.5439x     |         |warm    |
|9  |opt:inlinehint-threshold=20800|Reuse #3  |1.5439x     |         |tpe     |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|55 |opt:inline-threshold=3600     |Reuse #3  |1.5439x     |         |refine  |
|   |llc:tail-dup-size=1           |          |            |         |        |
|70 |opt:inline-threshold=56       |Pass      |1.0501x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|71 |opt:inline-threshold=56       |Reuse #70 |1.0501x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:tail-dup-size=1           |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|73 |opt:inline-threshold=56       |Reuse #70 |1.0501x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:tail-dup-size=8           |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|75 |opt:inline-threshold=56       |Pass      |1.0498x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:tail-dup-size=32          |          |            |         |        |
|10 |opt:inline-threshold=900      |Pass      |1.0482x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|18 |opt:inline-threshold=14400    |Reuse #10 |1.0482x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|23 |opt:inline-threshold=56       |Reuse #10 |1.0482x     |         |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|27 |opt:inline-threshold=56       |Reuse #10 |1.0482x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|31 |opt:slp-max-vf=1              |Reuse #10 |1.0482x     |         |tpe     |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|34 |opt:inline-threshold=56       |Reuse #10 |1.0482x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|38 |opt:inline-threshold=3600     |Reuse #10 |1.0482x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|69 |opt:inline-threshold=56       |Reuse #10 |1.0482x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:tail-dup-size=1           |          |            |         |        |
|72 |opt:inline-threshold=56       |Reuse #10 |1.0482x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:tail-dup-size=8           |          |            |         |        |
|99 |opt:slp-max-vf=1              |Reuse #10 |1.0482x     |         |ablation|
|   |llc:tail-dup-size=8           |          |            |         |        |
|74 |opt:inline-threshold=56       |Pass      |1.0479x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:tail-dup-size=32          |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|91 |llc:disable-nvptx-load-store- |Pass      |1.0252x     |         |refine  |
|   |vectorizer                    |          |            |         |        |
|93 |llc:disable-nvptx-load-store- |Reuse #91 |1.0252x     |         |refine  |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=1           |          |            |         |        |
|95 |llc:disable-nvptx-load-store- |Reuse #91 |1.0252x     |         |refine  |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=8           |          |            |         |        |
|92 |llc:disable-nvptx-load-store- |Pass      |1.0244x     |         |refine  |
|   |vectorizer                    |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|94 |llc:disable-nvptx-load-store- |Reuse #92 |1.0244x     |         |refine  |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=1           |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|96 |llc:disable-nvptx-load-store- |Reuse #92 |1.0244x     |         |refine  |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=8           |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|87 |opt:inline-threshold=56       |Pass      |1.0237x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=32          |          |            |         |        |
|98 |llc:disable-nvptx-load-store- |Pass      |1.0227x     |         |refine  |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=32          |          |            |         |        |
|77 |opt:inline-threshold=56       |Pass      |1.0224x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|79 |opt:inline-threshold=56       |Reuse #77 |1.0224x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=1           |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|81 |opt:inline-threshold=56       |Reuse #77 |1.0224x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=8           |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|97 |llc:disable-nvptx-load-store- |Pass      |1.0218x     |         |refine  |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=32          |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|76 |opt:inline-threshold=56       |Pass      |1.0218x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|78 |opt:inline-threshold=56       |Reuse #76 |1.0218x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=1           |          |            |         |        |
|80 |opt:inline-threshold=56       |Reuse #76 |1.0218x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=8           |          |            |         |        |
|86 |opt:inline-threshold=56       |Pass      |1.0214x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:tail-dup-size=32          |          |            |         |        |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|1  |(defaults)                    |Reuse base|1.0000x     |         |baseline|
|32 |opt:inline-threshold=900      |Reuse base|1.0000x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|35 |opt:inline-threshold=3600     |Reuse base|1.0000x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|82 |llc:tail-dup-size=1           |Reuse base|1.0000x     |         |refine  |
|84 |llc:tail-dup-size=8           |Reuse base|1.0000x     |         |refine  |
|83 |ptxas:disable-optimizer-      |Pass      |0.9988x     |         |refine  |
|   |constants                     |          |            |         |        |
|85 |llc:tail-dup-size=1           |Reuse #83 |0.9988x     |         |refine  |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|88 |llc:tail-dup-size=8           |Reuse #83 |0.9988x     |         |refine  |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|89 |llc:tail-dup-size=32          |Pass      |0.9979x     |         |refine  |
|90 |llc:tail-dup-size=32          |Pass      |0.9972x     |         |refine  |
|   |ptxas:disable-optimizer-      |          |            |         |        |
|   |constants                     |          |            |         |        |
|20 |opt:inline-threshold=900      |Pass      |0.7495x     |         |tpe     |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|7  |opt:inline-threshold=56       |Pass      |0.7295x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|8  |opt:inlinehint-threshold=20800|Reuse #7  |0.7295x     |         |tpe     |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|6  |opt:inlinehint-threshold=5200 |Pass      |0.7032x     |         |tpe     |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |

Flags use short names: `opt:inline-threshold` = opt `--inline-threshold`; `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:inline-instr-cost` = opt `--inline-instr-cost`; `opt:slp-max-vf` = opt `--slp-max-vf`; `opt:slp-min-reg-size` = opt `--slp-min-reg-size`; `opt:slp-threshold` = opt `--slp-threshold`; `opt:vectorize-slp` = opt `--vectorize-slp`; `llc:disable-nvptx-load-store-vectorizer` = llc `--disable-nvptx-load-store-vectorizer`; `llc:tail-dup-size` = llc `--tail-dup-size`; `ptxas:disable-optimizer-constants` = ptxas `--disable-optimizer-constants`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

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
|2,128,128,8,64  |False |33.782     |22.941      |1.4733x|      |
|2,128,128,8,64  |True  |34.653     |23.757      |1.4552x|      |
|2,512,512,8,64  |False |126.170    |69.624      |1.8098x|      |
|2,512,512,8,64  |True  |125.448    |69.467      |1.8053x|      |
|2,513,769,8,64  |False |267.869    |140.826     |1.8438x|      |
|2,513,769,8,64  |True  |183.381    |105.434     |1.7389x|      |
|1,64,64,1,64    |False |23.197     |16.226      |1.4328x|yes   |
|1,64,64,1,64    |True  |23.141     |17.011      |1.3584x|yes   |
|1,1024,1024,8,64|False |205.651    |115.973     |1.7709x|yes   |
|1,1024,1024,8,64|True  |205.859    |117.952     |1.7442x|yes   |
|1,2048,2048,8,64|False |728.698    |426.693     |1.7081x|yes   |
|1,2048,2048,8,64|True  |526.994    |310.790     |1.6964x|yes   |
|8,256,256,8,64  |False |162.251    |85.109      |1.9084x|yes   |
|8,256,256,8,64  |True  |158.477    |82.504      |1.9191x|yes   |
|2,256,256,16,64 |False |83.126     |42.819      |1.9431x|yes   |
|2,256,256,16,64 |True  |82.426     |42.886      |1.9214x|yes   |
|1,128,1024,8,64 |False |54.531     |24.342      |2.2352x|yes   |
|1,128,1024,8,64 |True  |54.726     |25.246      |2.1704x|yes   |
|1,1024,128,8,64 |False |166.331    |119.200     |1.3952x|yes   |
|1,1024,128,8,64 |True  |38.243     |26.192      |1.4624x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 4 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **0.9975x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inline-threshold=3600` `--slp-max-vf=1` `--disable-optimizer-constants`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.7226x            |-41.95%       |1.3584x    |1.7414x      |
|2     |1.7200x            |-41.86%       |1.3669x    |1.7405x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=3600` `--slp-max-vf=1` `--tail-dup-size=8`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.7171x            |-41.76%       |1.3629x    |1.7398x      |
|2     |1.7159x            |-41.72%       |1.3796x    |1.7335x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: it is within 0.5% of the suggested configuration but uses more flags, and the simpler configuration is preferred)

Flags: `--inline-threshold=3600` `--slp-max-vf=1` `--tail-dup-size=8` `--disable-optimizer-constants`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.7240x            |-41.99%       |1.3789x    |1.7449x      |
|2     |1.7250x            |-42.03%       |1.3731x    |1.7456x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=3600` `--slp-max-vf=1`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.7125x            |-41.61%       |1.3736x    |1.7272x      |
|2     |1.7190x            |-41.83%       |1.3573x    |1.7384x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |112  |94      |205 of 241     |17            |7       |
|llc  |58   |58      |106 of 106     |9             |2       |
|ptxas|13   |13      |21 of 21       |9             |1       |

Screening budget 90.0 min (`screening.minutes`): 332 of 368 candidate values compiled in 88.9 min; 36 values of 19 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 99 configurations (99 new this run, 12 answered from the knowledge base); 43 GPU evaluations; 33.1 min wall time.
- Stage cost split: opt 154.4s, llc 0.4s, ptxas 1.8s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:inline-instr-cost, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined llc:disable-nvptx-load-store-vectorizer, llc:tail-dup-size, ptxas:disable-optimizer-constants by grid. Stage cache saved 198.0 min of compilation (103.0 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inline-threshold=3600` → passed 1.5439x; from best single flag in ranking (1.542x)
- Warm start `--inline-threshold=3600` `--slp-max-vf=1` → passed 1.6720x; from best pair in ranking (1.686x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `806a1732f591e061ae008b5607b289cb3a3f29ce3e8acff4f8bd27250165d7c0`.
- Input IR SHA256: `4bcff40b53e7466ed47757ac88e2d4d2533ee875aa2ccf00e1a65c2f6d87475c`.
- Baseline cubin SHA256: `dd2225d9024696b6d92148c607cdbbda4392107518bd28628d79a1bca4ec7697`.
- Suggested cubin SHA256: `47b507f604154dc2a0c7fba8b6c72166ca93be70745ba7d353ab8fc5061335f1`.
- Tools: opt: LLVM (http://llvm.org/):; llc: LLVM (http://llvm.org/):; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `eaa00a5f60ed0e87`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
