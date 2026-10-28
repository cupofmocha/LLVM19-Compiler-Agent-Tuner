# Compiler-option results: flash_bwd_hdim64_fp16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-27 20:25:21.

优化实验结果

## Baseline settings

|Compiler / option      |Setting                  |
|-----------------------|-------------------------|
|opt base arguments     |-passes=default<O3>      |
|llc base arguments     |-O3 -march=nvptx64       |
|                       |-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments   |-arch=sm_86 -O3 -v       |
|opt --inline-threshold |default                  |
|opt --slp-max-vf       |default                  |
|ptxas --def-store-cache|default                  |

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

**Use the suggested configuration.** Confirmed speedup **1.7575x**; equivalent geometric-mean runtime change **-43.10%** (positive means slower).

|Compiler / option      |Baseline                 |Suggested                |
|-----------------------|-------------------------|-------------------------|
|opt base arguments     |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments     |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                       |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments   |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inline-threshold |default                  |**3600**                 |
|opt --slp-max-vf       |default                  |**1**                    |
|ptxas --def-store-cache|default                  |**cs**                   |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inlinehint-threshold`, opt `--inline-instr-cost`, opt `--slp-min-reg-size`, opt `--slp-threshold`, opt `--vectorize-slp`, llc `--disable-nvptx-load-store-vectorizer`, llc `--pre-RA-sched`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/opt '-passes=default<O3>' flash_bwd_hdim64_fp16_sm80.raw.bc -o flash_bwd_hdim64_fp16_sm80.opt.bc --inline-threshold=3600 --slp-max-vf=1
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_bwd_hdim64_fp16_sm80.opt.bc -o flash_bwd_hdim64_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_bwd_hdim64_fp16_sm80.ptx -o flash_bwd_hdim64_fp16_sm80.cubin --def-store-cache=cs
```

## Evidence

- Confirmed speedup: **1.7575x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.7775x**; worst single workload 1.3737x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.7125x.
- Accuracy vs FP32 reference over 90 validation cases: max output error 1.19e-02 (baseline 1.19e-02), max LSE error 0.00e+00 (baseline 0.00e+00); gate: ≤ 2.0x baseline.
- Kernel coverage: 7/14 kernels in the binary ran during validation; the other 7 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 1352 → 1508, spill_store_bytes 1116 → 912, stack_frame_bytes 872 → 248.
- Compile time: 154.2 s → 195.4 s.
- Binary: `e2e5b34da0261d01` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                   |Without it|Verdict|
|-----------------------|----------|-------|
|--inline-threshold=3600|1.0536x   |kept   |
|--slp-max-vf=1         |1.5736x   |kept   |
|--def-store-cache=cs   |1.6970x   |kept   |

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.7125x (search winner before simplification 1.7125x).

## Coverage and all trials

Trial states: {'duplicate': 56, 'passed': 99}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 4 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|40 |opt:inline-threshold=3600     |Pass      |1.7125x     |1.7575x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|49 |opt:inline-threshold=3600     |Reuse #40 |1.7125x     |1.7575x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|43 |opt:inline-threshold=3600     |Pass      |1.7026x     |1.7441x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|46 |opt:inline-threshold=3600     |Pass      |1.7010x     |1.7508x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|39 |opt:inline-threshold=3600     |Pass      |1.6992x     |1.7406x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|48 |opt:inline-threshold=3600     |Reuse #39 |1.6992x     |1.7406x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|51 |opt:inline-threshold=3600     |Pass      |1.6985x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|2  |opt:inline-threshold=3600     |Pass      |1.6970x     |         |warm    |
|   |opt:slp-max-vf=1              |          |            |         |        |
|6  |opt:inline-threshold=57600    |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|9  |opt:inline-threshold=14400    |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|10 |opt:inline-threshold=14400    |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|12 |opt:inline-threshold=3600     |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|13 |opt:inline-threshold=14400    |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|17 |opt:inline-threshold=57600    |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|18 |opt:inline-threshold=3600     |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|19 |opt:inline-threshold=57600    |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|20 |opt:inline-threshold=56       |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|21 |opt:inline-threshold=57600    |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|23 |opt:inline-threshold=14400    |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|24 |opt:inline-threshold=14400    |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|25 |opt:inline-threshold=14400    |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|27 |opt:inline-threshold=14400    |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|28 |opt:inline-threshold=3600     |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|29 |opt:inline-threshold=3600     |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|30 |opt:inline-threshold=3600     |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|31 |opt:inline-threshold=14400    |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|33 |opt:inline-threshold=57600    |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|34 |opt:inlinehint-threshold=20800|Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|36 |opt:inline-threshold=56       |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|37 |opt:inline-threshold=3600     |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|38 |opt:inline-threshold=57600    |Reuse #2  |1.6970x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|47 |opt:inline-threshold=3600     |Reuse #2  |1.6970x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|45 |opt:inline-threshold=3600     |Pass      |1.6931x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|44 |opt:inline-threshold=3600     |Pass      |1.6925x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|42 |opt:inline-threshold=3600     |Pass      |1.6900x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|41 |opt:inline-threshold=3600     |Pass      |1.6894x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|50 |opt:inline-threshold=3600     |Pass      |1.6852x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|52 |opt:inline-threshold=3600     |Pass      |1.6841x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|90 |opt:inline-threshold=3600     |Pass      |1.6663x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|87 |opt:inline-threshold=3600     |Pass      |1.6644x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|86 |opt:inline-threshold=3600     |Pass      |1.6600x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|96 |opt:inline-threshold=3600     |Pass      |1.6600x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|88 |opt:inline-threshold=3600     |Pass      |1.6582x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|85 |opt:inline-threshold=3600     |Pass      |1.6581x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|89 |opt:inline-threshold=3600     |Pass      |1.6545x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|94 |opt:inline-threshold=3600     |Pass      |1.6537x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|68 |opt:inline-threshold=3600     |Pass      |1.6457x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|95 |opt:inline-threshold=3600     |Pass      |1.6421x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|55 |opt:inline-threshold=3600     |Pass      |1.6412x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|64 |opt:inline-threshold=3600     |Reuse #55 |1.6412x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|58 |opt:inline-threshold=3600     |Pass      |1.6399x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|61 |opt:inline-threshold=3600     |Pass      |1.6396x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|67 |opt:inline-threshold=3600     |Pass      |1.6392x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|53 |opt:inline-threshold=3600     |Pass      |1.6384x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|62 |opt:inline-threshold=3600     |Reuse #53 |1.6384x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|66 |opt:inline-threshold=3600     |Pass      |1.6369x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|54 |opt:inline-threshold=3600     |Pass      |1.6363x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|63 |opt:inline-threshold=3600     |Reuse #54 |1.6363x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|84 |opt:inline-threshold=3600     |Pass      |1.6343x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|93 |opt:inline-threshold=3600     |Reuse #84 |1.6343x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|56 |opt:inline-threshold=3600     |Pass      |1.6330x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|57 |opt:inline-threshold=3600     |Pass      |1.6322x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|60 |opt:inline-threshold=3600     |Pass      |1.6306x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|83 |opt:inline-threshold=3600     |Pass      |1.6291x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|92 |opt:inline-threshold=3600     |Reuse #83 |1.6291x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|59 |opt:inline-threshold=3600     |Pass      |1.6284x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|80 |opt:inline-threshold=3600     |Pass      |1.6274x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|91 |opt:inline-threshold=3600     |Reuse #80 |1.6274x     |         |refine  |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|75 |opt:inline-threshold=3600     |Pass      |1.5744x     |         |refine  |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|69 |opt:inline-threshold=3600     |Pass      |1.5736x     |         |refine  |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|78 |opt:inline-threshold=3600     |Reuse #69 |1.5736x     |         |refine  |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|72 |opt:inline-threshold=3600     |Pass      |1.5733x     |         |refine  |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|82 |opt:inline-threshold=3600     |Pass      |1.5700x     |         |refine  |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|71 |opt:inline-threshold=3600     |Pass      |1.5693x     |         |refine  |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|74 |opt:inline-threshold=3600     |Pass      |1.5684x     |         |refine  |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|3  |opt:inline-threshold=3600     |Pass      |1.5656x     |         |warm    |
|35 |opt:inline-threshold=14400    |Reuse #3  |1.5656x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|76 |opt:inline-threshold=3600     |Reuse #3  |1.5656x     |         |refine  |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|73 |opt:inline-threshold=3600     |Pass      |1.5635x     |         |refine  |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|81 |opt:inline-threshold=3600     |Pass      |1.5630x     |         |refine  |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|65 |opt:inline-threshold=3600     |Pass      |1.5623x     |         |refine  |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|77 |opt:inline-threshold=3600     |Reuse #65 |1.5623x     |         |refine  |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|70 |opt:inline-threshold=3600     |Pass      |1.5571x     |         |refine  |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|79 |opt:inline-threshold=3600     |Pass      |1.5526x     |         |refine  |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|104|opt:inline-threshold=900      |Pass      |1.0590x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|110|opt:inline-threshold=900      |Pass      |1.0560x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|140|opt:inline-threshold=3600     |Pass      |1.0560x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|133|opt:inline-threshold=3600     |Pass      |1.0558x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|131|opt:inline-threshold=3600     |Pass      |1.0543x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|132|opt:inline-threshold=3600     |Pass      |1.0541x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|130|opt:inline-threshold=3600     |Pass      |1.0539x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|127|opt:inline-threshold=3600     |Pass      |1.0537x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|136|opt:inline-threshold=3600     |Reuse #127|1.0537x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|98 |opt:inline-threshold=900      |Pass      |1.0536x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|107|opt:inline-threshold=900      |Reuse #98 |1.0536x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|155|opt:slp-max-vf=1              |Reuse #98 |1.0536x     |         |ablation|
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|102|opt:inline-threshold=900      |Pass      |1.0535x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|103|opt:inline-threshold=900      |Pass      |1.0532x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|108|opt:inline-threshold=900      |Pass      |1.0529x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|138|opt:inline-threshold=3600     |Pass      |1.0523x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|101|opt:inline-threshold=900      |Pass      |1.0522x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|109|opt:inline-threshold=900      |Pass      |1.0520x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|137|opt:inline-threshold=3600     |Pass      |1.0519x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|123|opt:inline-threshold=3600     |Pass      |1.0505x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|135|opt:inline-threshold=3600     |Reuse #123|1.0505x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|129|opt:inline-threshold=3600     |Pass      |1.0504x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|128|opt:inline-threshold=3600     |Pass      |1.0502x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|4  |opt:inline-threshold=900      |Pass      |1.0493x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|5  |opt:inline-threshold=14400    |Reuse #4  |1.0493x     |         |tpe     |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|8  |opt:inline-threshold=900      |Reuse #4  |1.0493x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|15 |opt:inline-threshold=56       |Reuse #4  |1.0493x     |         |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|22 |opt:inline-threshold=900      |Reuse #4  |1.0493x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|26 |opt:inline-threshold=900      |Reuse #4  |1.0493x     |         |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|32 |opt:inline-threshold=14400    |Reuse #4  |1.0493x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|105|opt:inline-threshold=900      |Reuse #4  |1.0493x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|97 |opt:inline-threshold=900      |Pass      |1.0492x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|106|opt:inline-threshold=900      |Reuse #97 |1.0492x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|100|opt:inline-threshold=900      |Pass      |1.0490x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|14 |opt:inline-threshold=3600     |Pass      |1.0487x     |         |tpe     |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|134|opt:inline-threshold=3600     |Reuse #14 |1.0487x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|99 |opt:inline-threshold=900      |Pass      |1.0480x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|148|opt:inline-threshold=3600     |Pass      |1.0343x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|119|opt:inline-threshold=900      |Pass      |1.0329x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|153|opt:inline-threshold=3600     |Pass      |1.0321x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|147|opt:inline-threshold=3600     |Pass      |1.0313x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|125|opt:inline-threshold=900      |Pass      |1.0311x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|118|opt:inline-threshold=900      |Pass      |1.0309x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|117|opt:inline-threshold=900      |Pass      |1.0304x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|146|opt:inline-threshold=3600     |Pass      |1.0298x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|154|opt:inline-threshold=3600     |Pass      |1.0297x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|152|opt:inline-threshold=3600     |Pass      |1.0292x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|124|opt:inline-threshold=900      |Pass      |1.0290x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|126|opt:inline-threshold=900      |Pass      |1.0290x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|116|opt:inline-threshold=900      |Pass      |1.0281x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|145|opt:inline-threshold=3600     |Pass      |1.0267x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|142|opt:inline-threshold=3600     |Pass      |1.0257x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|151|opt:inline-threshold=3600     |Reuse #142|1.0257x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|115|opt:inline-threshold=900      |Pass      |1.0252x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|144|opt:inline-threshold=3600     |Pass      |1.0251x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|114|opt:inline-threshold=900      |Pass      |1.0249x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|143|opt:inline-threshold=3600     |Pass      |1.0240x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|113|opt:inline-threshold=900      |Pass      |1.0239x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|122|opt:inline-threshold=900      |Reuse #113|1.0239x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|111|opt:inline-threshold=900      |Pass      |1.0231x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|120|opt:inline-threshold=900      |Reuse #111|1.0231x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|141|opt:inline-threshold=3600     |Pass      |1.0226x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|150|opt:inline-threshold=3600     |Reuse #141|1.0226x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|112|opt:inline-threshold=900      |Pass      |1.0219x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|121|opt:inline-threshold=900      |Reuse #112|1.0219x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|139|opt:inline-threshold=3600     |Pass      |1.0218x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|149|opt:inline-threshold=3600     |Reuse #139|1.0218x     |         |refine  |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-nvptx-load-store- |          |            |         |        |
|   |vectorizer                    |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|1  |(defaults)                    |Reuse base|1.0000x     |         |baseline|
|16 |opt:inlinehint-threshold=83200|Pass      |0.9284x     |         |tpe     |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|11 |opt:inline-threshold=56       |Pass      |0.7483x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|7  |opt:inline-threshold=56       |Pass      |0.7219x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |

Flags use short names: `opt:inline-threshold` = opt `--inline-threshold`; `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:inline-instr-cost` = opt `--inline-instr-cost`; `opt:slp-max-vf` = opt `--slp-max-vf`; `opt:slp-min-reg-size` = opt `--slp-min-reg-size`; `opt:slp-threshold` = opt `--slp-threshold`; `opt:vectorize-slp` = opt `--vectorize-slp`; `llc:disable-nvptx-load-store-vectorizer` = llc `--disable-nvptx-load-store-vectorizer`; `llc:pre-RA-sched` = llc `--pre-RA-sched`; `ptxas:def-store-cache` = ptxas `--def-store-cache`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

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
|2,128,128,8,64  |False |33.451     |22.715      |1.4755x|      |
|2,128,128,8,64  |True  |33.890     |23.216      |1.4578x|      |
|2,512,512,8,64  |False |126.741    |68.290      |1.8564x|      |
|2,512,512,8,64  |True  |122.122    |65.210      |1.8729x|      |
|2,513,769,8,64  |False |258.502    |138.646     |1.8519x|      |
|2,513,769,8,64  |True  |182.859    |101.382     |1.8045x|      |
|1,64,64,1,64    |False |22.171     |15.586      |1.4180x|yes   |
|1,64,64,1,64    |True  |23.267     |16.934      |1.3737x|yes   |
|1,1024,1024,8,64|False |205.154    |113.339     |1.8099x|yes   |
|1,1024,1024,8,64|True  |206.736    |116.760     |1.7686x|yes   |
|1,2048,2048,8,64|False |735.432    |429.584     |1.6981x|yes   |
|1,2048,2048,8,64|True  |527.754    |302.699     |1.7454x|yes   |
|8,256,256,8,64  |False |158.544    |80.469      |1.9703x|yes   |
|8,256,256,8,64  |True  |158.485    |77.914      |2.0348x|yes   |
|2,256,256,16,64 |False |83.120     |40.827      |2.0375x|yes   |
|2,256,256,16,64 |True  |80.808     |40.589      |1.9903x|yes   |
|1,128,1024,8,64 |False |54.629     |24.264      |2.2536x|yes   |
|1,128,1024,8,64 |True  |54.491     |24.917      |2.1894x|yes   |
|1,1024,128,8,64 |False |158.501    |110.928     |1.4201x|yes   |
|1,1024,128,8,64 |True  |38.158     |25.790      |1.4800x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 4 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **0.9968x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inline-threshold=3600` `--slp-max-vf=1` `--def-store-cache=cs`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.7562x            |-43.06%       |1.3737x    |1.7764x      |
|2     |1.7589x            |-43.15%       |1.3947x    |1.7786x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=3600` `--slp-max-vf=1` `--pre-RA-sched=list-ilp` `--def-store-cache=cs`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.7416x            |-42.58%       |1.3580x    |1.7616x      |
|2     |1.7465x            |-42.74%       |1.3580x    |1.7673x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=3600` `--slp-max-vf=1` `--pre-RA-sched=list-hybrid` `--def-store-cache=cs`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.7514x            |-42.90%       |1.3767x    |1.7710x      |
|2     |1.7502x            |-42.86%       |1.3726x    |1.7688x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=3600` `--slp-max-vf=1` `--def-store-cache=cg`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.7406x            |-42.55%       |1.3850x    |1.7597x      |
|2     |1.7406x            |-42.55%       |1.3846x    |1.7597x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |112  |98      |213 of 241     |18            |7       |
|llc  |60   |60      |109 of 109     |9             |2       |
|ptxas|13   |13      |21 of 21       |9             |1       |

Screening budget 90.0 min (`screening.minutes`): 343 of 371 candidate values compiled in 89.9 min; 28 values of 15 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 155 configurations (155 new this run, 13 answered from the knowledge base); 108 GPU evaluations; 43.8 min wall time.
- Stage cost split: opt 152.1s, llc 0.4s, ptxas 1.7s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:inline-instr-cost, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined llc:disable-nvptx-load-store-vectorizer, llc:pre-RA-sched, ptxas:def-store-cache by grid. Stage cache saved 375.0 min of compilation (108.2 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inline-threshold=3600` → passed 1.5656x; from best single flag in ranking (1.567x)
- Warm start `--inline-threshold=3600` `--slp-max-vf=1` → passed 1.6970x; from best pair in ranking (1.702x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `840ffd7d1298a0928b7cf99f0b2810686c86228cb8f7ceb502e17bb794f053eb`.
- Input IR SHA256: `559200c61ad37f8dc17a852f61974d31368a3f2d7d15a2bc586c31fd7c33bc79`.
- Baseline cubin SHA256: `3506571d584f60ecd6ce7cb1643dbc789a4ca2c7eef8a18cdba4e6a7ab4e84bb`.
- Suggested cubin SHA256: `e2e5b34da0261d019591871aecabe16a95af310a17c87db4cfc064bf5e89bf72`.
- Tools: opt: LLVM (http://llvm.org/):; llc: LLVM (http://llvm.org/):; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `eaa00a5f60ed0e87`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
