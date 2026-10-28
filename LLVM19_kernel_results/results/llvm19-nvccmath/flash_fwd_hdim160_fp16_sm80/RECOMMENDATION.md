# Compiler-option results: flash_fwd_hdim160_fp16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-27 16:44:02.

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

**Use the suggested configuration.** Confirmed speedup **1.2872x**; equivalent geometric-mean runtime change **-22.31%** (positive means slower).

|Compiler / option     |Baseline                 |Suggested                |
|----------------------|-------------------------|-------------------------|
|opt base arguments    |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments    |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                      |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments  |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inline-threshold|default                  |**57600**                |
|opt --slp-max-reg-size|default                  |**512**                  |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inlinehint-threshold`, opt `--slp-max-vf`, opt `--slp-min-reg-size`, opt `--slp-threshold`, opt `--vectorize-slp`, llc `--nvptx-sched4reg`, llc `--pre-RA-sched`, ptxas `--def-load-cache`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/opt '-passes=default<O3>' flash_fwd_hdim160_fp16_sm80.raw.bc -o flash_fwd_hdim160_fp16_sm80.opt.bc --inline-threshold=57600 --slp-max-reg-size=512
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim160_fp16_sm80.opt.bc -o flash_fwd_hdim160_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim160_fp16_sm80.ptx -o flash_fwd_hdim160_fp16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.2872x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.3410x**; worst single workload 1.0479x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.1617x.
- Accuracy vs FP32 reference over 48 validation cases: max output error 1.95e-03 (baseline 1.95e-03), max LSE error 4.58e-05 (baseline 4.58e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 2/4 kernels in the binary ran during validation; the other 2 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 356 → 140, spill_store_bytes 180 → 132, stack_frame_bytes 528 → 40.
- Compile time: 31.8 s → 40.9 s.
- Binary: `690e26d339c75bee` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                    |Without it|Verdict            |
|------------------------|----------|-------------------|
|--inline-threshold=57600|1.0084x   |kept               |
|--slp-max-reg-size=512  |1.1411x   |kept               |
|--def-load-cache=cg     |1.1617x   |removed (no effect)|

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.1617x (search winner before simplification 1.1626x).

## Coverage and all trials

Trial states: {'duplicate': 103, 'passed': 52}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 4 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|39 |opt:inline-threshold=57600    |Pass      |1.1626x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|48 |opt:inline-threshold=57600    |Reuse #39 |1.1626x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|63 |opt:inline-threshold=57600    |Reuse #39 |1.1626x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|40 |opt:inline-threshold=57600    |Pass      |1.1625x     |1.2861x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|49 |opt:inline-threshold=57600    |Reuse #40 |1.1625x     |1.2861x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|64 |opt:inline-threshold=57600    |Reuse #40 |1.1625x     |1.2861x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|3  |opt:inline-threshold=57600    |Pass      |1.1617x     |1.2872x  |warm    |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|10 |opt:inline-threshold=57600    |Reuse #3  |1.1617x     |1.2872x  |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|11 |opt:inline-threshold=56       |Reuse #3  |1.1617x     |1.2872x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|15 |opt:inline-threshold=57600    |Reuse #3  |1.1617x     |1.2872x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|27 |opt:inline-threshold=57600    |Reuse #3  |1.1617x     |1.2872x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|35 |opt:inline-threshold=57600    |Reuse #3  |1.1617x     |1.2872x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|47 |opt:inline-threshold=57600    |Reuse #3  |1.1617x     |1.2872x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|62 |opt:inline-threshold=57600    |Reuse #3  |1.1617x     |1.2872x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|68 |opt:inline-threshold=57600    |Pass      |1.1607x     |1.2817x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|77 |opt:inline-threshold=57600    |Reuse #68 |1.1607x     |1.2817x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|92 |opt:inline-threshold=57600    |Reuse #68 |1.1607x     |1.2817x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|19 |opt:inline-threshold=57600    |Pass      |1.1600x     |1.2808x  |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|37 |opt:inline-threshold=56       |Reuse #19 |1.1600x     |1.2808x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|76 |opt:inline-threshold=57600    |Reuse #19 |1.1600x     |1.2808x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|91 |opt:inline-threshold=57600    |Reuse #19 |1.1600x     |1.2808x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|69 |opt:inline-threshold=57600    |Pass      |1.1600x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|78 |opt:inline-threshold=57600    |Reuse #69 |1.1600x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|93 |opt:inline-threshold=57600    |Reuse #69 |1.1600x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|50 |opt:inline-threshold=57600    |Pass      |1.1486x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|51 |opt:inline-threshold=57600    |Reuse #50 |1.1486x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|65 |opt:inline-threshold=57600    |Reuse #50 |1.1486x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|52 |opt:inline-threshold=57600    |Pass      |1.1485x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|54 |opt:inline-threshold=57600    |Reuse #52 |1.1485x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|66 |opt:inline-threshold=57600    |Reuse #52 |1.1485x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|108|opt:inline-threshold=57600    |Pass      |1.1484x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|109|opt:inline-threshold=57600    |Reuse #108|1.1484x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|123|opt:inline-threshold=57600    |Reuse #108|1.1484x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|53 |opt:inline-threshold=57600    |Pass      |1.1483x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|55 |opt:inline-threshold=57600    |Reuse #53 |1.1483x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|67 |opt:inline-threshold=57600    |Reuse #53 |1.1483x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|140|opt:inlinehint-threshold=5200 |Pass      |1.1475x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|142|opt:inlinehint-threshold=5200 |Reuse #140|1.1475x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|154|opt:inlinehint-threshold=5200 |Reuse #140|1.1475x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|138|opt:inlinehint-threshold=5200 |Pass      |1.1470x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|139|opt:inlinehint-threshold=5200 |Reuse #138|1.1470x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|152|opt:inlinehint-threshold=5200 |Reuse #138|1.1470x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|111|opt:inline-threshold=57600    |Pass      |1.1468x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|113|opt:inline-threshold=57600    |Reuse #111|1.1468x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|125|opt:inline-threshold=57600    |Reuse #111|1.1468x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|137|opt:inlinehint-threshold=5200 |Pass      |1.1467x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|141|opt:inlinehint-threshold=5200 |Reuse #137|1.1467x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|153|opt:inlinehint-threshold=5200 |Reuse #137|1.1467x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|81 |opt:inline-threshold=57600    |Pass      |1.1466x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|83 |opt:inline-threshold=57600    |Reuse #81 |1.1466x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|95 |opt:inline-threshold=57600    |Reuse #81 |1.1466x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|132|opt:inlinehint-threshold=5200 |Pass      |1.1466x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|148|opt:inlinehint-threshold=5200 |Reuse #132|1.1466x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|79 |opt:inline-threshold=57600    |Pass      |1.1465x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|80 |opt:inline-threshold=57600    |Reuse #79 |1.1465x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|94 |opt:inline-threshold=57600    |Reuse #79 |1.1465x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|97 |opt:inline-threshold=57600    |Pass      |1.1465x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|106|opt:inline-threshold=57600    |Reuse #97 |1.1465x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|121|opt:inline-threshold=57600    |Reuse #97 |1.1465x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|4  |opt:inline-threshold=14400    |Pass      |1.1462x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|5  |opt:inline-threshold=14400    |Reuse #4  |1.1462x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|7  |opt:inline-threshold=14400    |Reuse #4  |1.1462x     |         |tpe     |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|8  |opt:inline-threshold=3600     |Reuse #4  |1.1462x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|12 |opt:inline-threshold=57600    |Reuse #4  |1.1462x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|16 |opt:inline-threshold=57600    |Reuse #4  |1.1462x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|17 |opt:inline-threshold=57600    |Reuse #4  |1.1462x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|21 |opt:inline-threshold=57600    |Reuse #4  |1.1462x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|23 |opt:inline-threshold=57600    |Reuse #4  |1.1462x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|26 |opt:inline-threshold=57600    |Reuse #4  |1.1462x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|28 |opt:inline-threshold=56       |Reuse #4  |1.1462x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|29 |opt:inline-threshold=56       |Reuse #4  |1.1462x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|32 |opt:inline-threshold=56       |Reuse #4  |1.1462x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|33 |opt:inline-threshold=57600    |Reuse #4  |1.1462x     |         |tpe     |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|34 |opt:inline-threshold=900      |Reuse #4  |1.1462x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|36 |opt:inline-threshold=57600    |Reuse #4  |1.1462x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|38 |opt:inline-threshold=57600    |Reuse #4  |1.1462x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|105|opt:inline-threshold=57600    |Reuse #4  |1.1462x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|120|opt:inline-threshold=57600    |Reuse #4  |1.1462x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|127|opt:inlinehint-threshold=5200 |Pass      |1.1462x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|136|opt:inlinehint-threshold=5200 |Reuse #127|1.1462x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|151|opt:inlinehint-threshold=5200 |Reuse #127|1.1462x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|9  |opt:inlinehint-threshold=5200 |Pass      |1.1459x     |         |tpe     |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|13 |opt:inline-threshold=900      |Reuse #9  |1.1459x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|134|opt:inlinehint-threshold=5200 |Reuse #9  |1.1459x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|149|opt:inlinehint-threshold=5200 |Reuse #9  |1.1459x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|98 |opt:inline-threshold=57600    |Pass      |1.1459x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|107|opt:inline-threshold=57600    |Reuse #98 |1.1459x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|122|opt:inline-threshold=57600    |Reuse #98 |1.1459x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|126|opt:inlinehint-threshold=5200 |Pass      |1.1459x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|135|opt:inlinehint-threshold=5200 |Reuse #126|1.1459x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|150|opt:inlinehint-threshold=5200 |Reuse #126|1.1459x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|133|opt:inlinehint-threshold=5200 |Pass      |1.1458x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|147|opt:inlinehint-threshold=5200 |Reuse #133|1.1458x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|82 |opt:inline-threshold=57600    |Pass      |1.1455x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|84 |opt:inline-threshold=57600    |Reuse #82 |1.1455x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|96 |opt:inline-threshold=57600    |Reuse #82 |1.1455x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|131|opt:inlinehint-threshold=5200 |Pass      |1.1454x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|146|opt:inlinehint-threshold=5200 |Reuse #131|1.1454x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|104|opt:inline-threshold=57600    |Pass      |1.1453x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|119|opt:inline-threshold=57600    |Reuse #104|1.1453x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|99 |opt:inline-threshold=57600    |Pass      |1.1453x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|114|opt:inline-threshold=57600    |Reuse #99 |1.1453x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|110|opt:inline-threshold=57600    |Pass      |1.1453x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|112|opt:inline-threshold=57600    |Reuse #110|1.1453x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|124|opt:inline-threshold=57600    |Reuse #110|1.1453x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|45 |opt:inline-threshold=57600    |Pass      |1.1447x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|60 |opt:inline-threshold=57600    |Reuse #45 |1.1447x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|44 |opt:inline-threshold=57600    |Pass      |1.1445x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|59 |opt:inline-threshold=57600    |Reuse #44 |1.1445x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|100|opt:inline-threshold=57600    |Pass      |1.1444x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|115|opt:inline-threshold=57600    |Reuse #100|1.1444x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|103|opt:inline-threshold=57600    |Pass      |1.1444x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|118|opt:inline-threshold=57600    |Reuse #103|1.1444x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|130|opt:inlinehint-threshold=5200 |Pass      |1.1443x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|145|opt:inlinehint-threshold=5200 |Reuse #130|1.1443x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|46 |opt:inline-threshold=57600    |Pass      |1.1442x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|61 |opt:inline-threshold=57600    |Reuse #46 |1.1442x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|128|opt:inlinehint-threshold=5200 |Pass      |1.1442x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|144|opt:inlinehint-threshold=5200 |Reuse #128|1.1442x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|102|opt:inline-threshold=57600    |Pass      |1.1439x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|117|opt:inline-threshold=57600    |Reuse #102|1.1439x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|101|opt:inline-threshold=57600    |Pass      |1.1435x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|116|opt:inline-threshold=57600    |Reuse #101|1.1435x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|75 |opt:inline-threshold=57600    |Pass      |1.1420x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|90 |opt:inline-threshold=57600    |Reuse #75 |1.1420x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|129|opt:inlinehint-threshold=5200 |Pass      |1.1418x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|143|opt:inlinehint-threshold=5200 |Reuse #129|1.1418x     |         |refine  |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|43 |opt:inline-threshold=57600    |Pass      |1.1415x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|58 |opt:inline-threshold=57600    |Reuse #43 |1.1415x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|42 |opt:inline-threshold=57600    |Pass      |1.1415x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|57 |opt:inline-threshold=57600    |Reuse #42 |1.1415x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|41 |opt:inline-threshold=57600    |Pass      |1.1415x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|56 |opt:inline-threshold=57600    |Reuse #41 |1.1415x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|73 |opt:inline-threshold=57600    |Pass      |1.1414x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|88 |opt:inline-threshold=57600    |Reuse #73 |1.1414x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|2  |opt:inline-threshold=57600    |Pass      |1.1411x     |         |warm    |
|22 |opt:inline-threshold=57600    |Reuse #2  |1.1411x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|71 |opt:inline-threshold=57600    |Pass      |1.1409x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|85 |opt:inline-threshold=57600    |Reuse #71 |1.1409x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|70 |opt:inline-threshold=57600    |Pass      |1.1407x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|86 |opt:inline-threshold=57600    |Reuse #70 |1.1407x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|74 |opt:inline-threshold=57600    |Pass      |1.1406x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|89 |opt:inline-threshold=57600    |Reuse #74 |1.1406x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|72 |opt:inline-threshold=57600    |Pass      |1.1386x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|87 |opt:inline-threshold=57600    |Reuse #72 |1.1386x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|14 |opt:inline-threshold=3600     |Pass      |1.0905x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|30 |opt:inline-threshold=3600     |Reuse #14 |1.0905x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|20 |opt:inlinehint-threshold=1300 |Pass      |1.0084x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|155|opt:slp-max-reg-size=512      |Reuse #20 |1.0084x     |         |ablation|
|6  |opt:inline-threshold=56       |Pass      |1.0059x     |         |tpe     |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|18 |opt:inline-threshold=900      |Reuse #6  |1.0059x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|24 |opt:slp-max-reg-size=512      |Reuse #6  |1.0059x     |         |tpe     |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|25 |opt:inline-threshold=56       |Reuse #6  |1.0059x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|1  |(defaults)                    |Reuse base|1.0000x     |         |baseline|
|31 |opt:inline-threshold=900      |Reuse base|1.0000x     |         |tpe     |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |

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
|2,512,512,8,160  |False |68.259     |56.098      |1.2173x|      |
|2,512,512,8,160  |True  |60.101     |51.378      |1.1707x|      |
|2,513,769,8,160  |False |100.715    |85.048      |1.1850x|      |
|2,513,769,8,160  |True  |96.002     |88.987      |1.0788x|      |
|1,64,64,1,160    |False |12.450     |9.701       |1.2758x|yes   |
|1,64,64,1,160    |True  |8.309      |6.928       |1.1990x|yes   |
|1,2048,2048,8,160|False |415.357    |391.222     |1.0621x|yes   |
|1,2048,2048,8,160|True  |262.501    |250.429     |1.0479x|yes   |
|8,256,256,8,160  |False |89.256     |64.896      |1.3788x|yes   |
|8,256,256,8,160  |True  |67.328     |47.754      |1.4089x|yes   |
|2,256,256,16,160 |False |45.667     |32.883      |1.3888x|yes   |
|2,256,256,16,160 |True  |40.838     |32.888      |1.2412x|yes   |
|1,1024,128,8,160 |False |32.702     |18.419      |1.7764x|yes   |
|1,1024,128,8,160 |True  |21.930     |11.587      |1.8944x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 4 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **0.9990x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inline-threshold=57600` `--slp-max-reg-size=512`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2890x            |-22.42%       |1.0479x    |1.3437x      |
|2     |1.2854x            |-22.20%       |1.0503x    |1.3384x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=57600` `--slp-max-reg-size=512` `--def-load-cache=cs`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2870x            |-22.30%       |1.0513x    |1.3400x      |
|2     |1.2852x            |-22.19%       |1.0492x    |1.3382x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=57600` `--slp-max-reg-size=512` `--slp-max-vf=16` `--slp-threshold=1` `--def-load-cache=cg`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2823x            |-22.01%       |1.0485x    |1.3348x      |
|2     |1.2811x            |-21.94%       |1.0485x    |1.3333x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=57600` `--slp-max-reg-size=512` `--slp-max-vf=16` `--slp-threshold=1`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2829x            |-22.05%       |1.0476x    |1.3358x      |
|2     |1.2788x            |-21.80%       |1.0479x    |1.3296x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |112  |112     |241 of 241     |19            |7       |
|llc  |60   |60      |109 of 109     |4             |2       |
|ptxas|13   |13      |21 of 21       |8             |1       |

Screening budget 30.0 min (`screening.minutes`): 371 of 371 candidate values compiled in 20.7 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 155 configurations (155 new this run, 11 answered from the knowledge base); 61 GPU evaluations; 10.8 min wall time.
- Stage cost split: opt 30.2s, llc 0.3s, ptxas 1.3s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:slp-max-reg-size, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined llc:nvptx-sched4reg, llc:pre-RA-sched, ptxas:def-load-cache by grid. Stage cache saved 73.5 min of compilation (21.1 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inline-threshold=57600` → passed 1.1411x; from best single flag in ranking (1.141x)
- Warm start `--inline-threshold=57600` `--slp-max-reg-size=512` → passed 1.1617x; from best pair in ranking (1.164x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `b40dda7b30d2c55709283fdfbf6b20d8ed150f2c4931c1f45717581a65be7b0a`.
- Input IR SHA256: `5676e8548908c51d14a9e4ce8741372cf081d0944a29daa7f37817f9d60365df`.
- Baseline cubin SHA256: `d2de47006e5e2a83557fbc2ad80a59a8292c9c097c510274eb7bed66bc290ead`.
- Suggested cubin SHA256: `690e26d339c75bee8adb17db570cdde9fa9b9d322ce40250f058c3fb33bbad63`.
- Tools: opt: LLVM (http://llvm.org/):; llc: LLVM (http://llvm.org/):; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `eaa00a5f60ed0e87`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
