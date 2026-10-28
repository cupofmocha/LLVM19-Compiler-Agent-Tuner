# Compiler-option results: flash_fwd_hdim128_bf16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-28 12:23:12.

优化实验结果

## Baseline settings

|Compiler / option     |Setting                  |
|----------------------|-------------------------|
|opt base arguments    |-passes=default<O3>      |
|llc base arguments    |-O3 -march=nvptx64       |
|                      |-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments  |-arch=sm_86 -O3 -v       |
|opt --inline-threshold|default                  |
|opt --vectorize-slp   |default                  |
|llc --disable-lsr     |default                  |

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

**Use the suggested configuration.** Confirmed speedup **1.2956x**; equivalent geometric-mean runtime change **-22.82%** (positive means slower).

|Compiler / option     |Baseline                 |Suggested                |
|----------------------|-------------------------|-------------------------|
|opt base arguments    |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments    |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                      |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments  |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inline-threshold|default                  |**3600**                 |
|opt --vectorize-slp   |default                  |**false**                |
|llc --disable-lsr     |default                  |**true**                 |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inlinehint-threshold`, opt `--slp-max-reg-size`, opt `--slp-max-vf`, opt `--slp-min-reg-size`, opt `--slp-threshold`, ptxas `--def-load-cache`, ptxas `--force-load-cache`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/opt '-passes=default<O3>' flash_fwd_hdim128_bf16_sm80.raw.bc -o flash_fwd_hdim128_bf16_sm80.opt.bc --inline-threshold=3600 --vectorize-slp=false
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim128_bf16_sm80.opt.bc -o flash_fwd_hdim128_bf16_sm80.ptx --disable-lsr=true
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim128_bf16_sm80.ptx -o flash_fwd_hdim128_bf16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.2956x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.3457x**; worst single workload 1.0491x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.2012x.
- Accuracy vs FP32 reference over 72 validation cases: max output error 1.54e-02 (baseline 1.54e-02), max LSE error 1.91e-05 (baseline 1.91e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 4/8 kernels in the binary ran during validation; the other 4 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 1236 → 1208, spill_store_bytes 968 → 916, stack_frame_bytes 648 → 656.
- Compile time: 53.5 s → 56.5 s.
- Binary: `8e2ac63b0659f15f` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                   |Without it|Verdict            |
|-----------------------|----------|-------------------|
|--inline-threshold=3600|1.0271x   |kept               |
|--vectorize-slp=false  |1.1599x   |kept               |
|--disable-lsr=true     |1.1972x   |kept               |
|--def-load-cache=cg    |1.2012x   |removed (no effect)|
|--slp-min-reg-size=512 |1.2012x   |removed (no effect)|

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.2012x (search winner before simplification 1.2031x).

## Coverage and all trials

Trial states: {'duplicate': 84, 'passed': 27}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 4 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|66 |opt:inline-threshold=3600     |Pass      |1.2031x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|67 |opt:inline-threshold=3600     |Reuse #66 |1.2031x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|68 |opt:inline-threshold=3600     |Reuse #66 |1.2031x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|71 |opt:inline-threshold=3600     |Reuse #66 |1.2031x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|82 |opt:inline-threshold=14400    |Pass      |1.2022x     |1.2965x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|83 |opt:inline-threshold=14400    |Reuse #82 |1.2022x     |1.2965x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|85 |opt:inline-threshold=14400    |Reuse #82 |1.2022x     |1.2965x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|90 |opt:inline-threshold=14400    |Reuse #82 |1.2022x     |1.2965x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|78 |opt:inline-threshold=14400    |Pass      |1.2018x     |1.2937x  |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|61 |opt:inline-threshold=3600     |Pass      |1.2012x     |1.2956x  |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|108|opt:inline-threshold=3600     |Reuse #61 |1.2012x     |1.2956x  |ablation|
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|49 |opt:inline-threshold=3600     |Pass      |1.2007x     |1.2943x  |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|50 |opt:inline-threshold=3600     |Reuse #49 |1.2007x     |1.2943x  |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|51 |opt:inline-threshold=3600     |Reuse #49 |1.2007x     |1.2943x  |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|54 |opt:inline-threshold=3600     |Reuse #49 |1.2007x     |1.2943x  |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|44 |opt:inline-threshold=3600     |Pass      |1.1992x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|65 |opt:inline-threshold=3600     |Pass      |1.1990x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|69 |opt:inline-threshold=3600     |Reuse #65 |1.1990x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|70 |opt:inline-threshold=3600     |Reuse #65 |1.1990x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|72 |opt:inline-threshold=3600     |Reuse #65 |1.1990x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|84 |opt:inline-threshold=14400    |Pass      |1.1988x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|86 |opt:inline-threshold=14400    |Reuse #84 |1.1988x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|87 |opt:inline-threshold=14400    |Reuse #84 |1.1988x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|91 |opt:inline-threshold=14400    |Reuse #84 |1.1988x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|9  |opt:inline-threshold=3600     |Pass      |1.1984x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|15 |opt:inline-threshold=3600     |Reuse #9  |1.1984x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|17 |opt:inline-threshold=3600     |Reuse #9  |1.1984x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|20 |opt:inlinehint-threshold=5200 |Reuse #9  |1.1984x     |         |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|21 |opt:inline-threshold=3600     |Reuse #9  |1.1984x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|22 |opt:inline-threshold=3600     |Reuse #9  |1.1984x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|23 |opt:inline-threshold=3600     |Reuse #9  |1.1984x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|24 |opt:inline-threshold=900      |Reuse #9  |1.1984x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|25 |opt:inline-threshold=900      |Reuse #9  |1.1984x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|26 |opt:inline-threshold=3600     |Reuse #9  |1.1984x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|27 |opt:inline-threshold=3600     |Reuse #9  |1.1984x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|28 |opt:inline-threshold=3600     |Reuse #9  |1.1984x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|29 |opt:inline-threshold=3600     |Reuse #9  |1.1984x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|35 |opt:inline-threshold=3600     |Reuse #9  |1.1984x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|36 |opt:inline-threshold=3600     |Reuse #9  |1.1984x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|38 |opt:inline-threshold=56       |Reuse #9  |1.1984x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|48 |opt:inline-threshold=3600     |Pass      |1.1979x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|52 |opt:inline-threshold=3600     |Reuse #48 |1.1979x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|53 |opt:inline-threshold=3600     |Reuse #48 |1.1979x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|55 |opt:inline-threshold=3600     |Reuse #48 |1.1979x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|4  |opt:inline-threshold=3600     |Pass      |1.1972x     |         |tpe     |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|10 |opt:inline-threshold=3600     |Reuse #4  |1.1972x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|16 |opt:inline-threshold=3600     |Reuse #4  |1.1972x     |         |tpe     |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|19 |opt:inline-threshold=3600     |Reuse #4  |1.1972x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|30 |opt:inline-threshold=3600     |Reuse #4  |1.1972x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|33 |opt:inline-threshold=3600     |Reuse #4  |1.1972x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|34 |opt:inline-threshold=3600     |Reuse #4  |1.1972x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|111|opt:inline-threshold=3600     |Reuse #4  |1.1972x     |         |ablation|
|   |opt:vectorize-slp=F           |          |            |         |        |
|39 |opt:inline-threshold=3600     |Pass      |1.1964x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|41 |opt:inline-threshold=3600     |Reuse #39 |1.1964x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|42 |opt:inline-threshold=3600     |Reuse #39 |1.1964x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|46 |opt:inline-threshold=3600     |Reuse #39 |1.1964x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|40 |opt:inline-threshold=3600     |Pass      |1.1963x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|43 |opt:inline-threshold=3600     |Reuse #40 |1.1963x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|45 |opt:inline-threshold=3600     |Reuse #40 |1.1963x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|47 |opt:inline-threshold=3600     |Reuse #40 |1.1963x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|57 |opt:inline-threshold=3600     |Pass      |1.1951x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|60 |opt:inline-threshold=3600     |Reuse #57 |1.1951x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|62 |opt:inline-threshold=3600     |Reuse #57 |1.1951x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|64 |opt:inline-threshold=3600     |Reuse #57 |1.1951x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|56 |opt:inline-threshold=3600     |Pass      |1.1948x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|58 |opt:inline-threshold=3600     |Reuse #56 |1.1948x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|59 |opt:inline-threshold=3600     |Reuse #56 |1.1948x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|63 |opt:inline-threshold=3600     |Reuse #56 |1.1948x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|74 |opt:inline-threshold=14400    |Pass      |1.1933x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|77 |opt:inline-threshold=14400    |Reuse #74 |1.1933x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|79 |opt:inline-threshold=14400    |Reuse #74 |1.1933x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|81 |opt:inline-threshold=14400    |Reuse #74 |1.1933x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|73 |opt:inline-threshold=14400    |Pass      |1.1925x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|75 |opt:inline-threshold=14400    |Reuse #73 |1.1925x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|76 |opt:inline-threshold=14400    |Reuse #73 |1.1925x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|80 |opt:inline-threshold=14400    |Reuse #73 |1.1925x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|3  |opt:inline-threshold=14400    |Pass      |1.1920x     |         |warm    |
|   |opt:slp-max-vf=1              |          |            |         |        |
|8  |opt:inline-threshold=57600    |Reuse #3  |1.1920x     |         |tpe     |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|11 |opt:inline-threshold=3600     |Reuse #3  |1.1920x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|13 |opt:inline-threshold=57600    |Reuse #3  |1.1920x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|14 |opt:inline-threshold=14400    |Reuse #3  |1.1920x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|31 |opt:inline-threshold=57600    |Reuse #3  |1.1920x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|32 |opt:inline-threshold=3600     |Reuse #3  |1.1920x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|37 |opt:inline-threshold=14400    |Reuse #3  |1.1920x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|99 |opt:inline-threshold=14400    |Pass      |1.1605x     |         |refine  |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|101|opt:inline-threshold=14400    |Reuse #99 |1.1605x     |         |refine  |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|102|opt:inline-threshold=14400    |Reuse #99 |1.1605x     |         |refine  |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|105|opt:inline-threshold=14400    |Reuse #99 |1.1605x     |         |refine  |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|109|opt:inline-threshold=3600     |Pass      |1.1599x     |         |ablation|
|   |llc:disable-lsr               |          |            |         |        |
|96 |opt:inline-threshold=14400    |Pass      |1.1594x     |         |refine  |
|   |llc:disable-lsr               |          |            |         |        |
|100|opt:inline-threshold=14400    |Pass      |1.1587x     |         |refine  |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|103|opt:inline-threshold=14400    |Reuse #100|1.1587x     |         |refine  |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|104|opt:inline-threshold=14400    |Reuse #100|1.1587x     |         |refine  |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|106|opt:inline-threshold=14400    |Reuse #100|1.1587x     |         |refine  |
|   |llc:disable-lsr               |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|89 |opt:inline-threshold=14400    |Pass      |1.1530x     |         |refine  |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|93 |opt:inline-threshold=14400    |Reuse #89 |1.1530x     |         |refine  |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|95 |opt:inline-threshold=14400    |Reuse #89 |1.1530x     |         |refine  |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|98 |opt:inline-threshold=14400    |Reuse #89 |1.1530x     |         |refine  |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|88 |opt:inline-threshold=14400    |Pass      |1.1519x     |         |refine  |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|92 |opt:inline-threshold=14400    |Reuse #88 |1.1519x     |         |refine  |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|94 |opt:inline-threshold=14400    |Reuse #88 |1.1519x     |         |refine  |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|97 |opt:inline-threshold=14400    |Reuse #88 |1.1519x     |         |refine  |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|2  |opt:inline-threshold=14400    |Pass      |1.1509x     |         |warm    |
|6  |opt:inline-threshold=3600     |Reuse #2  |1.1509x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|107|opt:slp-min-reg-size=512      |Pass      |1.0271x     |         |ablation|
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:disable-lsr               |          |            |         |        |
|110|opt:vectorize-slp=F           |Reuse #107|1.0271x     |         |ablation|
|   |llc:disable-lsr               |          |            |         |        |
|5  |opt:inline-threshold=900      |Pass      |1.0251x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|7  |opt:slp-max-reg-size=32       |Reuse #5  |1.0251x     |         |tpe     |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|12 |opt:inline-threshold=900      |Reuse #5  |1.0251x     |         |tpe     |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|18 |opt:inline-threshold=56       |Reuse #5  |1.0251x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|1  |(defaults)                    |Reuse base|1.0000x     |         |baseline|

Flags use short names: `opt:inline-threshold` = opt `--inline-threshold`; `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:slp-max-reg-size` = opt `--slp-max-reg-size`; `opt:slp-max-vf` = opt `--slp-max-vf`; `opt:slp-min-reg-size` = opt `--slp-min-reg-size`; `opt:slp-threshold` = opt `--slp-threshold`; `opt:vectorize-slp` = opt `--vectorize-slp`; `llc:disable-lsr` = llc `--disable-lsr`; `ptxas:def-load-cache` = ptxas `--def-load-cache`; `ptxas:force-load-cache` = ptxas `--force-load-cache`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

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
|2,128,128,8,128  |False |18.048     |14.840      |1.2126x|      |
|2,128,128,8,128  |True  |10.510     |8.536       |1.2315x|      |
|2,512,512,8,128  |False |55.389     |47.835      |1.1596x|      |
|2,512,512,8,128  |True  |55.858     |43.510      |1.2822x|      |
|2,513,769,8,128  |False |82.856     |74.358      |1.1134x|      |
|2,513,769,8,128  |True  |82.880     |68.656      |1.2077x|      |
|1,64,64,1,128    |False |11.322     |8.994       |1.2512x|yes   |
|1,64,64,1,128    |True  |7.648      |6.059       |1.2603x|yes   |
|1,1024,1024,8,128|False |101.054    |92.494      |1.0930x|yes   |
|1,1024,1024,8,128|True  |93.443     |80.771      |1.1556x|yes   |
|1,2048,2048,8,128|False |352.891    |336.443     |1.0491x|yes   |
|1,2048,2048,8,128|True  |217.706    |198.402     |1.0994x|yes   |
|8,256,256,8,128  |False |65.118     |50.005      |1.2979x|yes   |
|8,256,256,8,128  |True  |63.558     |38.773      |1.6439x|yes   |
|2,256,256,16,128 |False |34.834     |27.357      |1.2750x|yes   |
|2,256,256,16,128 |True  |36.523     |23.501      |1.5520x|yes   |
|1,1024,128,8,128 |False |24.458     |15.914      |1.5334x|yes   |
|1,1024,128,8,128 |True  |21.531     |9.122       |2.3427x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 4 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **0.9981x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inline-threshold=3600` `--vectorize-slp=false` `--disable-lsr=true`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2944x            |-22.74%       |1.0491x    |1.3443x      |
|2     |1.2968x            |-22.89%       |1.0508x    |1.3471x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: it is within 0.5% of the suggested configuration but uses more flags, and the simpler configuration is preferred)

Flags: `--inline-threshold=14400` `--slp-max-vf=1` `--disable-lsr=true` `--def-load-cache=cg`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2959x            |-22.84%       |1.0504x    |1.3478x      |
|2     |1.2971x            |-22.90%       |1.0501x    |1.3495x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=14400` `--slp-max-vf=1` `--disable-lsr=true`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2957x            |-22.82%       |1.0503x    |1.3465x      |
|2     |1.2916x            |-22.57%       |1.0495x    |1.3418x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=3600` `--inlinehint-threshold=5200` `--vectorize-slp=false` `--disable-lsr=true` `--force-load-cache=cg`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2946x            |-22.76%       |1.0497x    |1.3454x      |
|2     |1.2940x            |-22.72%       |1.0500x    |1.3449x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |112  |93      |203 of 241     |16            |7       |
|llc  |58   |58      |106 of 106     |5             |1       |
|ptxas|13   |13      |21 of 21       |8             |2       |

Screening budget 30.0 min (`screening.minutes`): 330 of 368 candidate values compiled in 29.5 min; 38 values of 20 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 111 configurations (111 new this run, 10 answered from the knowledge base); 36 GPU evaluations; 14.5 min wall time.
- Stage cost split: opt 50.3s, llc 0.5s, ptxas 2.8s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:slp-max-reg-size, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined llc:disable-lsr, ptxas:def-load-cache, ptxas:force-load-cache by grid. Stage cache saved 77.6 min of compilation (38.6 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inline-threshold=14400` → passed 1.1509x; from best single flag in ranking (1.153x)
- Warm start `--inline-threshold=14400` `--slp-max-vf=1` → passed 1.1920x; from best pair in ranking (1.194x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `9feef271143374441e506402aa6b39cd225fcf453d522228b68a3046ee98e31c`.
- Input IR SHA256: `83fe7eb6f30e6c7eddac18241f8557dfa1bb8e393e73ae6ca859f7fce82153f3`.
- Baseline cubin SHA256: `97240bd1e51a7188f7f6f12c336d38c18e680dd4b241e9bdd732cc40f6a9d3e1`.
- Suggested cubin SHA256: `8e2ac63b0659f15fe5a9fcd96745d605469714d2bd48ce5c98741cc05353738a`.
- Tools: opt: LLVM (http://llvm.org/):; llc: LLVM (http://llvm.org/):; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `eaa00a5f60ed0e87`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
