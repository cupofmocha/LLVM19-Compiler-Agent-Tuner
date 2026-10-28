# Compiler-option results: flash_fwd_hdim160_fp16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-28 11:59:59.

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

**Use the suggested configuration.** Confirmed speedup **1.2949x**; equivalent geometric-mean runtime change **-22.78%** (positive means slower).

|Compiler / option         |Baseline                 |Suggested                |
|--------------------------|-------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inlinehint-threshold|default                  |**5200**                 |
|opt --slp-max-reg-size    |default                  |**512**                  |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inline-threshold`, opt `--slp-max-vf`, opt `--slp-min-reg-size`, opt `--slp-threshold`, opt `--vectorize-slp`, llc `--nvptx-sched4reg`, llc `--pre-RA-sched`, ptxas `--def-load-cache`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/opt '-passes=default<O3>' flash_fwd_hdim160_fp16_sm80.raw.bc -o flash_fwd_hdim160_fp16_sm80.opt.bc --inlinehint-threshold=5200 --slp-max-reg-size=512
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim160_fp16_sm80.opt.bc -o flash_fwd_hdim160_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim160_fp16_sm80.ptx -o flash_fwd_hdim160_fp16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.2949x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.3502x**; worst single workload 1.0494x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.1656x.
- Accuracy vs FP32 reference over 48 validation cases: max output error 1.95e-03 (baseline 1.95e-03), max LSE error 4.58e-05 (baseline 4.58e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 2/4 kernels in the binary ran during validation; the other 2 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 412 → 568, spill_store_bytes 228 → 384, stack_frame_bytes 560 → 616.
- Compile time: 30.9 s → 40.0 s.
- Binary: `167f5a5dd176d120` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                       |Without it|Verdict            |
|---------------------------|----------|-------------------|
|--inlinehint-threshold=5200|1.0091x   |kept               |
|--slp-max-reg-size=512     |1.1457x   |kept               |
|--def-load-cache=cg        |1.1656x   |removed (no effect)|
|--inline-threshold=3600    |1.1656x   |removed (no effect)|

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.1656x (search winner before simplification 1.1678x).

## Coverage and all trials

Trial states: {'duplicate': 103, 'passed': 54}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 4 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|41 |opt:inline-threshold=3600     |Pass      |1.1678x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|48 |opt:inline-threshold=3600     |Reuse #41 |1.1678x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|63 |opt:inline-threshold=3600     |Reuse #41 |1.1678x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|70 |opt:inline-threshold=57600    |Pass      |1.1667x     |1.2915x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|78 |opt:inline-threshold=57600    |Reuse #70 |1.1667x     |1.2915x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|93 |opt:inline-threshold=57600    |Reuse #70 |1.1667x     |1.2915x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|69 |opt:inline-threshold=57600    |Pass      |1.1657x     |1.2929x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|77 |opt:inline-threshold=57600    |Reuse #69 |1.1657x     |1.2929x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|92 |opt:inline-threshold=57600    |Reuse #69 |1.1657x     |1.2929x  |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|23 |opt:inline-threshold=3600     |Pass      |1.1656x     |1.2949x  |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|47 |opt:inline-threshold=3600     |Reuse #23 |1.1656x     |1.2949x  |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|62 |opt:inline-threshold=3600     |Reuse #23 |1.1656x     |1.2949x  |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|155|opt:inlinehint-threshold=5200 |Reuse #23 |1.1656x     |1.2949x  |ablation|
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|40 |opt:inline-threshold=3600     |Pass      |1.1655x     |1.2930x  |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|49 |opt:inline-threshold=3600     |Reuse #40 |1.1655x     |1.2930x  |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|64 |opt:inline-threshold=3600     |Reuse #40 |1.1655x     |1.2930x  |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|3  |opt:inline-threshold=57600    |Pass      |1.1606x     |         |warm    |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|24 |opt:inline-threshold=14400    |Reuse #3  |1.1606x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|30 |opt:inline-threshold=14400    |Reuse #3  |1.1606x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|33 |opt:inline-threshold=57600    |Reuse #3  |1.1606x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|76 |opt:inline-threshold=57600    |Reuse #3  |1.1606x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|91 |opt:inline-threshold=57600    |Reuse #3  |1.1606x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|98 |opt:inline-threshold=56       |Pass      |1.1503x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|107|opt:inline-threshold=56       |Reuse #98 |1.1503x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|121|opt:inline-threshold=56       |Reuse #98 |1.1503x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|18 |opt:inline-threshold=56       |Pass      |1.1501x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|22 |opt:inline-threshold=3600     |Reuse #18 |1.1501x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|27 |opt:inline-threshold=56       |Reuse #18 |1.1501x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|105|opt:inline-threshold=56       |Reuse #18 |1.1501x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|120|opt:inline-threshold=56       |Reuse #18 |1.1501x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|126|opt:inline-threshold=900      |Pass      |1.1495x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|135|opt:inline-threshold=900      |Reuse #126|1.1495x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|150|opt:inline-threshold=900      |Reuse #126|1.1495x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|97 |opt:inline-threshold=56       |Pass      |1.1494x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|106|opt:inline-threshold=56       |Reuse #97 |1.1494x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|122|opt:inline-threshold=56       |Reuse #97 |1.1494x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|5  |opt:inline-threshold=57600    |Pass      |1.1492x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|6  |opt:inline-threshold=900      |Reuse #5  |1.1492x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|7  |opt:inline-threshold=56       |Reuse #5  |1.1492x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|8  |opt:inline-threshold=57600    |Reuse #5  |1.1492x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|9  |opt:inline-threshold=14400    |Reuse #5  |1.1492x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|10 |opt:inline-threshold=57600    |Reuse #5  |1.1492x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|11 |opt:inline-threshold=57600    |Reuse #5  |1.1492x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|12 |opt:inline-threshold=14400    |Reuse #5  |1.1492x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|14 |opt:inline-threshold=57600    |Reuse #5  |1.1492x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|15 |opt:inline-threshold=56       |Reuse #5  |1.1492x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|16 |opt:inline-threshold=56       |Reuse #5  |1.1492x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|17 |opt:inline-threshold=57600    |Reuse #5  |1.1492x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|19 |opt:inline-threshold=56       |Reuse #5  |1.1492x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|20 |opt:inline-threshold=57600    |Reuse #5  |1.1492x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|28 |opt:inline-threshold=14400    |Reuse #5  |1.1492x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|31 |opt:inline-threshold=57600    |Reuse #5  |1.1492x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|35 |opt:inline-threshold=14400    |Reuse #5  |1.1492x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|36 |opt:inline-threshold=14400    |Reuse #5  |1.1492x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|37 |opt:inline-threshold=14400    |Reuse #5  |1.1492x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|134|opt:inline-threshold=900      |Reuse #5  |1.1492x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|146|opt:inline-threshold=900      |Reuse #5  |1.1492x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|131|opt:inline-threshold=900      |Pass      |1.1488x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|147|opt:inline-threshold=900      |Reuse #131|1.1488x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|130|opt:inline-threshold=900      |Pass      |1.1487x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|145|opt:inline-threshold=900      |Reuse #130|1.1487x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|100|opt:inline-threshold=56       |Pass      |1.1485x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|115|opt:inline-threshold=56       |Reuse #100|1.1485x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|82 |opt:inline-threshold=57600    |Pass      |1.1481x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|84 |opt:inline-threshold=57600    |Reuse #82 |1.1481x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|96 |opt:inline-threshold=57600    |Reuse #82 |1.1481x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|129|opt:inline-threshold=900      |Pass      |1.1480x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|144|opt:inline-threshold=900      |Reuse #129|1.1480x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|127|opt:inline-threshold=900      |Pass      |1.1480x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|136|opt:inline-threshold=900      |Reuse #127|1.1480x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|151|opt:inline-threshold=900      |Reuse #127|1.1480x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=source       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|103|opt:inline-threshold=56       |Pass      |1.1480x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|118|opt:inline-threshold=56       |Reuse #103|1.1480x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|139|opt:inline-threshold=900      |Pass      |1.1479x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|142|opt:inline-threshold=900      |Reuse #139|1.1479x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|154|opt:inline-threshold=900      |Reuse #139|1.1479x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|99 |opt:inline-threshold=56       |Pass      |1.1478x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|114|opt:inline-threshold=56       |Reuse #99 |1.1478x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|81 |opt:inline-threshold=57600    |Pass      |1.1478x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|83 |opt:inline-threshold=57600    |Reuse #81 |1.1478x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|95 |opt:inline-threshold=57600    |Reuse #81 |1.1478x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|53 |opt:inline-threshold=3600     |Pass      |1.1477x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|54 |opt:inline-threshold=3600     |Reuse #53 |1.1477x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|66 |opt:inline-threshold=3600     |Reuse #53 |1.1477x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|128|opt:inline-threshold=900      |Pass      |1.1476x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|143|opt:inline-threshold=900      |Reuse #128|1.1476x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|104|opt:inline-threshold=56       |Pass      |1.1476x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|119|opt:inline-threshold=56       |Reuse #104|1.1476x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|102|opt:inline-threshold=56       |Pass      |1.1474x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|117|opt:inline-threshold=56       |Reuse #102|1.1474x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|79 |opt:inline-threshold=57600    |Pass      |1.1474x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|80 |opt:inline-threshold=57600    |Reuse #79 |1.1474x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|94 |opt:inline-threshold=57600    |Reuse #79 |1.1474x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|50 |opt:inline-threshold=3600     |Pass      |1.1473x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|51 |opt:inline-threshold=3600     |Reuse #50 |1.1473x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|65 |opt:inline-threshold=3600     |Reuse #50 |1.1473x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|52 |opt:inline-threshold=3600     |Pass      |1.1473x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|55 |opt:inline-threshold=3600     |Reuse #52 |1.1473x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|67 |opt:inline-threshold=3600     |Reuse #52 |1.1473x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|140|opt:inline-threshold=900      |Pass      |1.1472x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|141|opt:inline-threshold=900      |Reuse #140|1.1472x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|153|opt:inline-threshold=900      |Reuse #140|1.1472x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|137|opt:inline-threshold=900      |Pass      |1.1470x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|138|opt:inline-threshold=900      |Reuse #137|1.1470x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|152|opt:inline-threshold=900      |Reuse #137|1.1470x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|110|opt:inline-threshold=56       |Pass      |1.1469x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|112|opt:inline-threshold=56       |Reuse #110|1.1469x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|124|opt:inline-threshold=56       |Reuse #110|1.1469x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|101|opt:inline-threshold=56       |Pass      |1.1469x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|116|opt:inline-threshold=56       |Reuse #101|1.1469x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|111|opt:inline-threshold=56       |Pass      |1.1468x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|113|opt:inline-threshold=56       |Reuse #111|1.1468x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|125|opt:inline-threshold=56       |Reuse #111|1.1468x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|132|opt:inline-threshold=900      |Pass      |1.1467x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|148|opt:inline-threshold=900      |Reuse #132|1.1467x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|108|opt:inline-threshold=56       |Pass      |1.1465x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|109|opt:inline-threshold=56       |Reuse #108|1.1465x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|123|opt:inline-threshold=56       |Reuse #108|1.1465x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-burr    |          |            |         |        |
|2  |opt:inline-threshold=57600    |Pass      |1.1465x     |         |warm    |
|32 |opt:inline-threshold=14400    |Reuse #2  |1.1465x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|133|opt:inline-threshold=900      |Pass      |1.1463x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|149|opt:inline-threshold=900      |Reuse #133|1.1463x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|43 |opt:inline-threshold=3600     |Pass      |1.1461x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|58 |opt:inline-threshold=3600     |Reuse #43 |1.1461x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|45 |opt:inline-threshold=3600     |Pass      |1.1458x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|60 |opt:inline-threshold=3600     |Reuse #45 |1.1458x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|39 |opt:inline-threshold=3600     |Pass      |1.1457x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|56 |opt:inline-threshold=3600     |Reuse #39 |1.1457x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|157|opt:inlinehint-threshold=5200 |Pass      |1.1457x     |         |ablation|
|72 |opt:inline-threshold=57600    |Pass      |1.1457x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|87 |opt:inline-threshold=57600    |Reuse #72 |1.1457x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|74 |opt:inline-threshold=57600    |Pass      |1.1456x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|90 |opt:inline-threshold=57600    |Reuse #74 |1.1456x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|42 |opt:inline-threshold=3600     |Pass      |1.1452x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|57 |opt:inline-threshold=3600     |Reuse #42 |1.1452x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|68 |opt:inline-threshold=57600    |Pass      |1.1444x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|85 |opt:inline-threshold=57600    |Reuse #68 |1.1444x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|46 |opt:inline-threshold=3600     |Pass      |1.1443x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|61 |opt:inline-threshold=3600     |Reuse #46 |1.1443x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|73 |opt:inline-threshold=57600    |Pass      |1.1442x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|88 |opt:inline-threshold=57600    |Reuse #73 |1.1442x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|26 |opt:inline-threshold=3600     |Pass      |1.1440x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|71 |opt:inline-threshold=57600    |Pass      |1.1438x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|86 |opt:inline-threshold=57600    |Reuse #71 |1.1438x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-ilp     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|75 |opt:inline-threshold=57600    |Pass      |1.1436x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|89 |opt:inline-threshold=57600    |Reuse #75 |1.1436x     |         |refine  |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|44 |opt:inline-threshold=3600     |Pass      |1.1434x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|59 |opt:inline-threshold=3600     |Reuse #44 |1.1434x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |llc:pre-RA-sched=list-hybrid  |          |            |         |        |
|29 |opt:inline-threshold=3600     |Pass      |1.1031x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|13 |opt:slp-max-reg-size=512      |Pass      |1.0091x     |         |tpe     |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|34 |opt:inline-threshold=56       |Reuse #13 |1.0091x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|156|opt:slp-max-reg-size=512      |Reuse #13 |1.0091x     |         |ablation|
|4  |opt:inline-threshold=900      |Pass      |1.0059x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|21 |opt:inline-threshold=56       |Reuse #4  |1.0059x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|25 |opt:inline-threshold=56       |Reuse #4  |1.0059x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|38 |opt:inline-threshold=900      |Reuse #4  |1.0059x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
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
|2,512,512,8,160  |False |68.539     |55.949      |1.2249x|      |
|2,512,512,8,160  |True  |59.834     |50.861      |1.1757x|      |
|2,513,769,8,160  |False |101.142    |84.878      |1.1917x|      |
|2,513,769,8,160  |True  |96.091     |89.021      |1.0794x|      |
|1,64,64,1,160    |False |12.478     |9.722       |1.2866x|yes   |
|1,64,64,1,160    |True  |8.221      |6.810       |1.2057x|yes   |
|1,2048,2048,8,160|False |417.131    |391.669     |1.0649x|yes   |
|1,2048,2048,8,160|True  |251.936    |239.874     |1.0500x|yes   |
|8,256,256,8,160  |False |86.458     |61.875      |1.3955x|yes   |
|8,256,256,8,160  |True  |67.432     |47.738      |1.4100x|yes   |
|2,256,256,16,160 |False |46.030     |33.043      |1.3944x|yes   |
|2,256,256,16,160 |True  |40.698     |32.907      |1.2392x|yes   |
|1,1024,128,8,160 |False |32.941     |18.333      |1.7904x|yes   |
|1,1024,128,8,160 |True  |21.997     |11.582      |1.9033x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 4 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **0.9994x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inlinehint-threshold=5200` `--slp-max-reg-size=512`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2948x            |-22.77%       |1.0500x    |1.3499x      |
|2     |1.2951x            |-22.78%       |1.0494x    |1.3505x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=57600` `--slp-max-reg-size=512` `--def-load-cache=cs`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2899x            |-22.47%       |1.0470x    |1.3437x      |
|2     |1.2931x            |-22.66%       |1.0474x    |1.3475x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=57600` `--slp-max-reg-size=512` `--def-load-cache=cg`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2938x            |-22.71%       |1.0491x    |1.3491x      |
|2     |1.2921x            |-22.60%       |1.0511x    |1.3465x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=3600` `--inlinehint-threshold=5200` `--slp-max-reg-size=512` `--def-load-cache=cs`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2921x            |-22.61%       |1.0485x    |1.3462x      |
|2     |1.2938x            |-22.71%       |1.0495x    |1.3484x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |112  |112     |241 of 241     |19            |7       |
|llc  |58   |58      |106 of 106     |3             |2       |
|ptxas|13   |13      |21 of 21       |8             |1       |

Screening budget 30.0 min (`screening.minutes`): 368 of 368 candidate values compiled in 0.0 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 157 configurations (157 new this run, 10 answered from the knowledge base); 63 GPU evaluations; 10.4 min wall time.
- Stage cost split: opt 29.2s, llc 0.3s, ptxas 1.4s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:slp-max-reg-size, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined llc:nvptx-sched4reg, llc:pre-RA-sched, ptxas:def-load-cache by grid. Stage cache saved 72.7 min of compilation (20.4 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inline-threshold=57600` → passed 1.1465x; from best single flag in ranking (1.146x)
- Warm start `--inline-threshold=57600` `--slp-max-reg-size=512` → passed 1.1606x; from best pair in ranking (1.166x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `e0747e14578b39692c300425ea3590831073fed7abc0177baffa207e7f07af04`.
- Input IR SHA256: `bb6288ad46059de19ed8321349ff5355c49baee27f472e8cb7979bceb746387f`.
- Baseline cubin SHA256: `b31a43a182e82cbc6c0390de8e5cc3fd86c75319df2f51254d01bd388f85d729`.
- Suggested cubin SHA256: `167f5a5dd176d1202d08e951e89fb2123dcc7de3669a9780c7508c5adc77ddd5`.
- Tools: opt: LLVM (http://llvm.org/):; llc: LLVM (http://llvm.org/):; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `eaa00a5f60ed0e87`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
