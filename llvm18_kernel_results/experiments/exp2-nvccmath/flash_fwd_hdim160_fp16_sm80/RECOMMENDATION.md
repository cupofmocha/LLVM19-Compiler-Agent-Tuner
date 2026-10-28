# Compiler-option results: flash_fwd_hdim160_fp16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-27 00:03:59.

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

**Use the suggested configuration.** Confirmed speedup **1.2801x**; equivalent geometric-mean runtime change **-21.88%** (positive means slower).

|Compiler / option     |Baseline                 |Suggested                |
|----------------------|-------------------------|-------------------------|
|opt base arguments    |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments    |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                      |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments  |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inline-threshold|default                  |**14400**                |
|opt --slp-max-reg-size|default                  |**512**                  |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inlinehint-threshold`, opt `--slp-max-vf`, opt `--slp-min-reg-size`, opt `--slp-threshold`, opt `--vectorize-slp`, llc `--nvptx-sched4reg`, llc `--pre-RA-sched`, ptxas `--def-load-cache`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim160_fp16_sm80.raw.bc -o flash_fwd_hdim160_fp16_sm80.opt.bc --inline-threshold=14400 --slp-max-reg-size=512
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim160_fp16_sm80.opt.bc -o flash_fwd_hdim160_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim160_fp16_sm80.ptx -o flash_fwd_hdim160_fp16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.2801x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.3310x**; worst single workload 1.0466x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.1622x.
- Accuracy vs FP32 reference over 48 validation cases: max output error 1.95e-03 (baseline 1.95e-03), max LSE error 4.58e-05 (baseline 4.58e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 2/4 kernels in the binary ran during validation; the other 2 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 456 → 332, spill_store_bytes 252 → 208, stack_frame_bytes 544 → 88.
- Compile time: 48.0 s → 60.1 s.
- Binary: `cc6d9571210e7b77` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                    |Without it|Verdict|
|------------------------|----------|-------|
|--inline-threshold=14400|1.0092x   |kept   |
|--slp-max-reg-size=512  |1.1392x   |kept   |

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.1622x (search winner before simplification 1.1622x).

## Coverage and all trials

Trial states: {'duplicate': 100, 'passed': 55}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 4 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|3  |opt:inline-threshold=14400    |Pass      |1.1622x     |1.2801x  |warm    |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|5  |opt:inline-threshold=56       |Reuse #3  |1.1622x     |1.2801x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|20 |opt:inline-threshold=56       |Reuse #3  |1.1622x     |1.2801x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|21 |opt:inline-threshold=14400    |Reuse #3  |1.1622x     |1.2801x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|32 |opt:inline-threshold=3600     |Reuse #3  |1.1622x     |1.2801x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|35 |opt:inline-threshold=14400    |Reuse #3  |1.1622x     |1.2801x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|36 |opt:inline-threshold=900      |Reuse #3  |1.1622x     |1.2801x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|47 |opt:inline-threshold=14400    |Reuse #3  |1.1622x     |1.2801x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|62 |opt:inline-threshold=14400    |Reuse #3  |1.1622x     |1.2801x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|40 |opt:inline-threshold=14400    |Pass      |1.1619x     |1.2813x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|48 |opt:inline-threshold=14400    |Reuse #40 |1.1619x     |1.2813x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|63 |opt:inline-threshold=14400    |Reuse #40 |1.1619x     |1.2813x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|68 |opt:inline-threshold=56       |Pass      |1.1612x     |1.2807x  |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|77 |opt:inline-threshold=56       |Reuse #68 |1.1612x     |1.2807x  |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|93 |opt:inline-threshold=56       |Reuse #68 |1.1612x     |1.2807x  |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|69 |opt:inline-threshold=56       |Pass      |1.1611x     |1.2832x  |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|78 |opt:inline-threshold=56       |Reuse #69 |1.1611x     |1.2832x  |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|92 |opt:inline-threshold=56       |Reuse #69 |1.1611x     |1.2832x  |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|28 |opt:inline-threshold=56       |Pass      |1.1609x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|76 |opt:inline-threshold=56       |Reuse #28 |1.1609x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|91 |opt:inline-threshold=56       |Reuse #28 |1.1609x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|98 |opt:inline-threshold=3600     |Pass      |1.1597x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|106|opt:inline-threshold=3600     |Reuse #98 |1.1597x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|121|opt:inline-threshold=3600     |Reuse #98 |1.1597x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|19 |opt:inline-threshold=3600     |Pass      |1.1596x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|105|opt:inline-threshold=3600     |Reuse #19 |1.1596x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|120|opt:inline-threshold=3600     |Reuse #19 |1.1596x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|99 |opt:inline-threshold=3600     |Pass      |1.1578x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|107|opt:inline-threshold=3600     |Reuse #99 |1.1578x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|122|opt:inline-threshold=3600     |Reuse #99 |1.1578x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|41 |opt:inline-threshold=14400    |Pass      |1.1571x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|49 |opt:inline-threshold=14400    |Reuse #41 |1.1571x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|64 |opt:inline-threshold=14400    |Reuse #41 |1.1571x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|24 |opt:inline-threshold=57600    |Pass      |1.1465x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|38 |opt:inline-threshold=14400    |Reuse #24 |1.1465x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|134|opt:inline-threshold=14400    |Reuse #24 |1.1465x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|149|opt:inline-threshold=14400    |Reuse #24 |1.1465x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|127|opt:inline-threshold=14400    |Pass      |1.1460x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|135|opt:inline-threshold=14400    |Reuse #127|1.1460x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|150|opt:inline-threshold=14400    |Reuse #127|1.1460x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|128|opt:inline-threshold=14400    |Pass      |1.1457x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|136|opt:inline-threshold=14400    |Reuse #128|1.1457x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|151|opt:inline-threshold=14400    |Reuse #128|1.1457x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|6  |opt:inline-threshold=14400    |Pass      |1.1454x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|8  |opt:inline-threshold=14400    |Reuse #6  |1.1454x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|9  |opt:inline-threshold=14400    |Reuse #6  |1.1454x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|10 |opt:inline-threshold=14400    |Reuse #6  |1.1454x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|11 |opt:inline-threshold=14400    |Reuse #6  |1.1454x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|12 |opt:inline-threshold=14400    |Reuse #6  |1.1454x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|16 |opt:inline-threshold=56       |Reuse #6  |1.1454x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|17 |opt:inline-threshold=900      |Reuse #6  |1.1454x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|18 |opt:inline-threshold=14400    |Reuse #6  |1.1454x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|22 |opt:inline-threshold=57600    |Reuse #6  |1.1454x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|23 |opt:inline-threshold=56       |Reuse #6  |1.1454x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|26 |opt:inline-threshold=56       |Reuse #6  |1.1454x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|29 |opt:inline-threshold=56       |Reuse #6  |1.1454x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|31 |opt:inline-threshold=56       |Reuse #6  |1.1454x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|33 |opt:inline-threshold=56       |Reuse #6  |1.1454x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|37 |opt:inline-threshold=56       |Reuse #6  |1.1454x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|53 |opt:inline-threshold=14400    |Pass      |1.1435x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|55 |opt:inline-threshold=14400    |Reuse #53 |1.1435x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|67 |opt:inline-threshold=14400    |Reuse #53 |1.1435x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|129|opt:inline-threshold=14400    |Pass      |1.1434x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|144|opt:inline-threshold=14400    |Reuse #129|1.1434x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|126|opt:inline-threshold=14400    |Pass      |1.1434x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|143|opt:inline-threshold=14400    |Reuse #126|1.1434x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|137|opt:inline-threshold=14400    |Pass      |1.1433x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|138|opt:inline-threshold=14400    |Reuse #137|1.1433x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|152|opt:inline-threshold=14400    |Reuse #137|1.1433x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|133|opt:inline-threshold=14400    |Pass      |1.1432x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|148|opt:inline-threshold=14400    |Reuse #133|1.1432x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|131|opt:inline-threshold=14400    |Pass      |1.1431x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|146|opt:inline-threshold=14400    |Reuse #131|1.1431x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|132|opt:inline-threshold=14400    |Pass      |1.1428x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|147|opt:inline-threshold=14400    |Reuse #132|1.1428x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|139|opt:inline-threshold=14400    |Pass      |1.1426x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|141|opt:inline-threshold=14400    |Reuse #139|1.1426x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|153|opt:inline-threshold=14400    |Reuse #139|1.1426x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|130|opt:inline-threshold=14400    |Pass      |1.1425x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|145|opt:inline-threshold=14400    |Reuse #130|1.1425x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|82 |opt:inline-threshold=56       |Pass      |1.1420x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|84 |opt:inline-threshold=56       |Reuse #82 |1.1420x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|95 |opt:inline-threshold=56       |Reuse #82 |1.1420x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|79 |opt:inline-threshold=56       |Pass      |1.1419x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|83 |opt:inline-threshold=56       |Reuse #79 |1.1419x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|96 |opt:inline-threshold=56       |Reuse #79 |1.1419x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|80 |opt:inline-threshold=56       |Pass      |1.1418x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|81 |opt:inline-threshold=56       |Reuse #80 |1.1418x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|94 |opt:inline-threshold=56       |Reuse #80 |1.1418x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|52 |opt:inline-threshold=14400    |Pass      |1.1415x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|54 |opt:inline-threshold=14400    |Reuse #52 |1.1415x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|66 |opt:inline-threshold=14400    |Reuse #52 |1.1415x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|108|opt:inline-threshold=3600     |Pass      |1.1412x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|109|opt:inline-threshold=3600     |Reuse #108|1.1412x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|123|opt:inline-threshold=3600     |Reuse #108|1.1412x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|46 |opt:inline-threshold=14400    |Pass      |1.1406x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|61 |opt:inline-threshold=14400    |Reuse #46 |1.1406x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|140|opt:inline-threshold=14400    |Pass      |1.1405x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|142|opt:inline-threshold=14400    |Reuse #140|1.1405x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|154|opt:inline-threshold=14400    |Reuse #140|1.1405x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|75 |opt:inline-threshold=56       |Pass      |1.1404x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|90 |opt:inline-threshold=56       |Reuse #75 |1.1404x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|50 |opt:inline-threshold=14400    |Pass      |1.1403x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|51 |opt:inline-threshold=14400    |Reuse #50 |1.1403x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|65 |opt:inline-threshold=14400    |Reuse #50 |1.1403x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|110|opt:inline-threshold=3600     |Pass      |1.1403x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|112|opt:inline-threshold=3600     |Reuse #110|1.1403x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|124|opt:inline-threshold=3600     |Reuse #110|1.1403x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|45 |opt:inline-threshold=14400    |Pass      |1.1402x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|60 |opt:inline-threshold=14400    |Reuse #45 |1.1402x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|39 |opt:inline-threshold=14400    |Pass      |1.1400x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|56 |opt:inline-threshold=14400    |Reuse #39 |1.1400x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|73 |opt:inline-threshold=56       |Pass      |1.1397x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|88 |opt:inline-threshold=56       |Reuse #73 |1.1397x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|74 |opt:inline-threshold=56       |Pass      |1.1396x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|89 |opt:inline-threshold=56       |Reuse #74 |1.1396x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|70 |opt:inline-threshold=56       |Pass      |1.1394x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|85 |opt:inline-threshold=56       |Reuse #70 |1.1394x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|111|opt:inline-threshold=3600     |Pass      |1.1393x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|113|opt:inline-threshold=3600     |Reuse #111|1.1393x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|125|opt:inline-threshold=3600     |Reuse #111|1.1393x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|72 |opt:inline-threshold=56       |Pass      |1.1392x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|87 |opt:inline-threshold=56       |Reuse #72 |1.1392x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|2  |opt:inline-threshold=14400    |Pass      |1.1392x     |         |warm    |
|14 |opt:inline-threshold=56       |Reuse #2  |1.1392x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|27 |opt:inline-threshold=56       |Reuse #2  |1.1392x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|43 |opt:inline-threshold=14400    |Pass      |1.1390x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|58 |opt:inline-threshold=14400    |Reuse #43 |1.1390x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|42 |opt:inline-threshold=14400    |Pass      |1.1387x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|57 |opt:inline-threshold=14400    |Reuse #42 |1.1387x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|104|opt:inline-threshold=3600     |Pass      |1.1385x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|119|opt:inline-threshold=3600     |Reuse #104|1.1385x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|71 |opt:inline-threshold=56       |Pass      |1.1379x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|86 |opt:inline-threshold=56       |Reuse #71 |1.1379x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|97 |opt:inline-threshold=3600     |Pass      |1.1378x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|114|opt:inline-threshold=3600     |Reuse #97 |1.1378x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|44 |opt:inline-threshold=14400    |Pass      |1.1377x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|59 |opt:inline-threshold=14400    |Reuse #44 |1.1377x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|103|opt:inline-threshold=3600     |Pass      |1.1372x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|118|opt:inline-threshold=3600     |Reuse #103|1.1372x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|101|opt:inline-threshold=3600     |Pass      |1.1369x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|116|opt:inline-threshold=3600     |Reuse #101|1.1369x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|100|opt:inline-threshold=3600     |Pass      |1.1369x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|115|opt:inline-threshold=3600     |Reuse #100|1.1369x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|102|opt:inline-threshold=3600     |Pass      |1.1367x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|117|opt:inline-threshold=3600     |Reuse #102|1.1367x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|30 |opt:inline-threshold=3600     |Pass      |1.0977x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|15 |opt:inline-threshold=3600     |Pass      |1.0887x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|25 |opt:inline-threshold=56       |Pass      |1.0092x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|155|opt:slp-max-reg-size=512      |Reuse #25 |1.0092x     |         |ablation|
|34 |opt:inline-threshold=56       |Pass      |1.0069x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|4  |opt:inline-threshold=56       |Pass      |1.0055x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|7  |opt:inline-threshold=56       |Reuse #4  |1.0055x     |         |tpe     |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|13 |opt:inline-threshold=900      |Reuse #4  |1.0055x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|1  |(defaults)                    |Reuse base|1.0000x     |         |baseline|

Flags use short names: `opt:inline-threshold` = opt `--inline-threshold`; `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:slp-max-reg-size` = opt `--slp-max-reg-size`; `opt:slp-max-vf` = opt `--slp-max-vf`; `opt:slp-min-reg-size` = opt `--slp-min-reg-size`; `opt:slp-threshold` = opt `--slp-threshold`; `opt:vectorize-slp` = opt `--vectorize-slp`; `llc:nvptx-sched4reg` = llc `--nvptx-sched4reg`; `llc:pre-RA-sched` = llc `--pre-RA-sched`; `ptxas:def-load-cache` = ptxas `--def-load-cache`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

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
|2,512,512,8,160  |False |68.448     |56.304      |1.2160x|      |
|2,512,512,8,160  |True  |59.691     |51.032      |1.1694x|      |
|2,513,769,8,160  |False |100.646    |85.091      |1.1844x|      |
|2,513,769,8,160  |True  |96.643     |89.622      |1.0791x|      |
|1,64,64,1,160    |False |12.344     |9.891       |1.2488x|yes   |
|1,64,64,1,160    |True  |8.242      |6.853       |1.1956x|yes   |
|1,2048,2048,8,160|False |423.907    |399.986     |1.0598x|yes   |
|1,2048,2048,8,160|True  |261.496    |249.738     |1.0466x|yes   |
|8,256,256,8,160  |False |88.376     |64.443      |1.3709x|yes   |
|8,256,256,8,160  |True  |69.941     |52.325      |1.3359x|yes   |
|2,256,256,16,160 |False |45.894     |33.282      |1.3787x|yes   |
|2,256,256,16,160 |True  |40.794     |32.893      |1.2415x|yes   |
|1,1024,128,8,160 |False |32.581     |18.720      |1.7464x|yes   |
|1,1024,128,8,160 |True  |22.651     |12.266      |1.8459x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 4 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **0.9990x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inline-threshold=14400` `--slp-max-reg-size=512`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2762x            |-21.65%       |1.0466x    |1.3254x      |
|2     |1.2840x            |-22.12%       |1.0488x    |1.3366x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: it is within 0.5% of the suggested configuration but uses more flags, and the simpler configuration is preferred)

Flags: `--inline-threshold=14400` `--slp-max-reg-size=512` `--def-load-cache=cg`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2801x            |-21.88%       |1.0471x    |1.3318x      |
|2     |1.2824x            |-22.02%       |1.0489x    |1.3342x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: it is within 0.5% of the suggested configuration but uses more flags, and the simpler configuration is preferred)

Flags: `--inline-threshold=56` `--inlinehint-threshold=5200` `--slp-max-reg-size=2048` `--slp-min-reg-size=32` `--def-load-cache=cg`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2816x            |-21.97%       |1.0488x    |1.3331x      |
|2     |1.2798x            |-21.86%       |1.0504x    |1.3314x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: it is within 0.5% of the suggested configuration but uses more flags, and the simpler configuration is preferred)

Flags: `--inline-threshold=56` `--inlinehint-threshold=5200` `--slp-max-reg-size=2048` `--slp-min-reg-size=32` `--def-load-cache=cs`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2847x            |-22.16%       |1.0481x    |1.3376x      |
|2     |1.2816x            |-21.97%       |1.0479x    |1.3333x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |108     |233 of 233     |18            |7       |
|llc  |55   |55      |99 of 99       |4             |2       |
|ptxas|13   |13      |21 of 21       |8             |1       |

Screening budget 30.0 min (`screening.minutes`): 353 of 353 candidate values compiled in 29.4 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 155 configurations (155 new this run, 10 answered from the knowledge base); 64 GPU evaluations; 13.2 min wall time.
- Stage cost split: opt 46.3s, llc 0.4s, ptxas 1.3s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:slp-max-reg-size, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined llc:nvptx-sched4reg, llc:pre-RA-sched, ptxas:def-load-cache by grid. Stage cache saved 108.9 min of compilation (31.3 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inline-threshold=14400` → passed 1.1392x; from best single flag in ranking (1.140x)
- Warm start `--inline-threshold=14400` `--slp-max-reg-size=512` → passed 1.1622x; from best pair in ranking (1.161x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `844c4c0107586d9438c5ff2a21b6a3674591b8f84e406d9b2ac5d4bc34fbe47f`.
- Input IR SHA256: `c6877a133dfd263f44b43d249bbc95d93da0950e04972b4eaee6b2307f754fd8`.
- Baseline cubin SHA256: `99f3ff2f782513e140035e7f3f879f4542fe20767b8e818884dfdaea9d763edf`.
- Suggested cubin SHA256: `cc6d9571210e7b77d8e30f512f63d94717cb466bdb40d0d466cdd54beac03658`.
- Tools: opt: Ubuntu LLVM version 18.1.3; llc: Ubuntu LLVM version 18.1.3; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `4cf99da5a182c332`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
