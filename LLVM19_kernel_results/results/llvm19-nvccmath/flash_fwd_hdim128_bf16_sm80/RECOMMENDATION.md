# Compiler-option results: flash_fwd_hdim128_bf16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-27 17:42:49.

优化实验结果

## Baseline settings

|Compiler / option         |Setting                  |
|--------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |
|opt --inline-threshold    |default                  |
|opt --inlinehint-threshold|default                  |
|opt --slp-min-reg-size    |default                  |
|opt --vectorize-slp       |default                  |
|llc --nvptx-prec-divf32   |default                  |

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

**Use the suggested configuration.** Confirmed speedup **1.3075x**; equivalent geometric-mean runtime change **-23.52%** (positive means slower).

|Compiler / option         |Baseline                 |Suggested                |
|--------------------------|-------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inline-threshold    |default                  |**900**                  |
|opt --inlinehint-threshold|default                  |**20800**                |
|opt --slp-min-reg-size    |default                  |**512**                  |
|opt --vectorize-slp       |default                  |**false**                |
|llc --nvptx-prec-divf32   |default                  |**0**                    |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--slp-max-reg-size`, opt `--slp-max-vf`, opt `--slp-threshold`, opt `--enable-gvn-sink`, ptxas `--def-load-cache`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/opt '-passes=default<O3>' flash_fwd_hdim128_bf16_sm80.raw.bc -o flash_fwd_hdim128_bf16_sm80.opt.bc --inline-threshold=900 --inlinehint-threshold=20800 --slp-min-reg-size=512 --vectorize-slp=false
/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/toolchain/llvm-19.1.3/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim128_bf16_sm80.opt.bc -o flash_fwd_hdim128_bf16_sm80.ptx --nvptx-prec-divf32=0
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim128_bf16_sm80.ptx -o flash_fwd_hdim128_bf16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.3075x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.3583x**; worst single workload 1.0603x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.2084x.
- Accuracy vs FP32 reference over 72 validation cases: max output error 1.54e-02 (baseline 1.54e-02), max LSE error 1.91e-05 (baseline 1.91e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 4/8 kernels in the binary ran during validation; the other 4 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 1060 → 1268, spill_store_bytes 768 → 1188, stack_frame_bytes 624 → 328.
- Compile time: 52.3 s → 61.4 s.
- Binary: `a3f74e94bdde8831` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                        |Without it|Verdict            |
|----------------------------|----------|-------------------|
|--inlinehint-threshold=20800|1.0266x   |kept               |
|--slp-threshold=16          |1.1616x   |kept               |
|--enable-gvn-sink=true      |1.2065x   |kept               |
|--nvptx-prec-divf32=0       |1.2084x   |removed (no effect)|
|--inline-threshold=900      |1.2084x   |removed (no effect)|
|--slp-min-reg-size=2048     |1.2084x   |removed (no effect)|

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.2084x (search winner before simplification 1.2144x).

The final choice differs from this table: in the confirmation runs a configuration with fewer flags performed within the same tolerance, so the simpler one was recommended (see the confirmation section).

## Coverage and all trials

Trial states: {'duplicate': 46, 'passed': 30}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 4 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|50 |opt:inline-threshold=900      |Pass      |1.2144x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|52 |opt:inline-threshold=900      |Reuse #50 |1.2144x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|51 |opt:inline-threshold=900      |Pass      |1.2142x     |1.3059x  |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|54 |opt:inline-threshold=900      |Reuse #51 |1.2142x     |1.3059x  |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|59 |opt:inline-threshold=900      |Pass      |1.2141x     |1.3025x  |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|62 |opt:inline-threshold=900      |Reuse #59 |1.2141x     |1.3025x  |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|58 |opt:inline-threshold=900      |Pass      |1.2138x     |1.3075x  |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|60 |opt:inline-threshold=900      |Reuse #58 |1.2138x     |1.3075x  |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|57 |opt:inline-threshold=900      |Pass      |1.2129x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|61 |opt:inline-threshold=900      |Reuse #57 |1.2129x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|43 |opt:inline-threshold=3600     |Pass      |1.2128x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|46 |opt:inline-threshold=3600     |Reuse #43 |1.2128x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|65 |opt:inlinehint-threshold=5200 |Pass      |1.2126x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|69 |opt:inlinehint-threshold=5200 |Reuse #65 |1.2126x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|41 |opt:inline-threshold=3600     |Pass      |1.2125x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|44 |opt:inline-threshold=3600     |Reuse #41 |1.2125x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|42 |opt:inline-threshold=3600     |Pass      |1.2121x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|45 |opt:inline-threshold=3600     |Reuse #42 |1.2121x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|66 |opt:inlinehint-threshold=5200 |Pass      |1.2119x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|68 |opt:inlinehint-threshold=5200 |Reuse #66 |1.2119x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|67 |opt:inlinehint-threshold=5200 |Pass      |1.2116x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|70 |opt:inlinehint-threshold=5200 |Reuse #67 |1.2116x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|49 |opt:inline-threshold=900      |Pass      |1.2112x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|53 |opt:inline-threshold=900      |Reuse #49 |1.2112x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|55 |opt:inline-threshold=900      |Pass      |1.2106x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|35 |opt:inline-threshold=3600     |Pass      |1.2096x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|56 |opt:inline-threshold=900      |Pass      |1.2093x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|40 |opt:inline-threshold=3600     |Pass      |1.2086x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|6  |opt:inline-threshold=900      |Pass      |1.2084x     |1.2973x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|11 |opt:inline-threshold=900      |Reuse #6  |1.2084x     |1.2973x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|12 |opt:inline-threshold=900      |Reuse #6  |1.2084x     |1.2973x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|13 |opt:inline-threshold=3600     |Reuse #6  |1.2084x     |1.2973x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|15 |opt:inline-threshold=57600    |Reuse #6  |1.2084x     |1.2973x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|16 |opt:inline-threshold=900      |Reuse #6  |1.2084x     |1.2973x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|17 |opt:inline-threshold=900      |Reuse #6  |1.2084x     |1.2973x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|18 |opt:inline-threshold=14400    |Reuse #6  |1.2084x     |1.2973x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|21 |opt:inline-threshold=900      |Reuse #6  |1.2084x     |1.2973x  |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|22 |opt:inlinehint-threshold=83200|Reuse #6  |1.2084x     |1.2973x  |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|24 |opt:inline-threshold=14400    |Reuse #6  |1.2084x     |1.2973x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|26 |opt:inline-threshold=900      |Reuse #6  |1.2084x     |1.2973x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|27 |opt:inline-threshold=900      |Reuse #6  |1.2084x     |1.2973x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|28 |opt:inline-threshold=900      |Reuse #6  |1.2084x     |1.2973x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|29 |opt:inline-threshold=57600    |Reuse #6  |1.2084x     |1.2973x  |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|31 |opt:inlinehint-threshold=20800|Reuse #6  |1.2084x     |1.2973x  |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|33 |opt:inline-threshold=900      |Reuse #6  |1.2084x     |1.2973x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|34 |opt:inline-threshold=900      |Reuse #6  |1.2084x     |1.2973x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|38 |opt:inline-threshold=3600     |Reuse #6  |1.2084x     |1.2973x  |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|71 |opt:inlinehint-threshold=20800|Reuse #6  |1.2084x     |1.2973x  |ablation|
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|73 |opt:inlinehint-threshold=20800|Reuse #6  |1.2084x     |1.2973x  |ablation|
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|64 |opt:inlinehint-threshold=5200 |Pass      |1.2081x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|39 |opt:inline-threshold=3600     |Pass      |1.2069x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|7  |opt:inline-threshold=57600    |Pass      |1.2065x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|9  |opt:inline-threshold=14400    |Reuse #7  |1.2065x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|25 |opt:inline-threshold=3600     |Reuse #7  |1.2065x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|30 |opt:inline-threshold=900      |Reuse #7  |1.2065x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|32 |opt:inline-threshold=900      |Reuse #7  |1.2065x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|37 |opt:inline-threshold=56       |Reuse #7  |1.2065x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=2048     |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|75 |opt:inlinehint-threshold=20800|Reuse #7  |1.2065x     |         |ablation|
|   |opt:slp-threshold=16          |          |            |         |        |
|48 |opt:inline-threshold=900      |Pass      |1.2063x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|63 |opt:inlinehint-threshold=5200 |Pass      |1.2050x     |         |refine  |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|3  |opt:inlinehint-threshold=5200 |Pass      |1.2044x     |         |warm    |
|   |opt:slp-max-vf=1              |          |            |         |        |
|4  |opt:inline-threshold=3600     |Reuse #3  |1.2044x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|19 |opt:inline-threshold=900      |Reuse #3  |1.2044x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|47 |opt:inline-threshold=900      |Pass      |1.2043x     |         |refine  |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|23 |opt:inline-threshold=56       |Pass      |1.1669x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|74 |opt:inlinehint-threshold=20800|Pass      |1.1616x     |         |ablation|
|   |opt:enable-gvn-sink           |          |            |         |        |
|2  |opt:inlinehint-threshold=5200 |Pass      |1.1603x     |         |warm    |
|8  |opt:inline-threshold=56       |Pass      |1.1577x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|10 |opt:inline-threshold=900      |Pass      |1.0266x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|14 |opt:inlinehint-threshold=1300 |Reuse #10 |1.0266x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|20 |opt:inline-threshold=900      |Reuse #10 |1.0266x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|36 |opt:inline-threshold=900      |Reuse #10 |1.0266x     |         |tpe     |
|   |opt:slp-max-reg-size=512      |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|72 |opt:slp-min-reg-size=2048     |Reuse #10 |1.0266x     |         |ablation|
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:enable-gvn-sink           |          |            |         |        |
|76 |opt:slp-threshold=16          |Reuse #10 |1.0266x     |         |ablation|
|   |opt:enable-gvn-sink           |          |            |         |        |
|5  |opt:inline-threshold=900      |Pass      |1.0254x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-reg-size=32       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|1  |(defaults)                    |Reuse base|1.0000x     |         |baseline|

Flags use short names: `opt:inline-threshold` = opt `--inline-threshold`; `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:slp-max-reg-size` = opt `--slp-max-reg-size`; `opt:slp-max-vf` = opt `--slp-max-vf`; `opt:slp-min-reg-size` = opt `--slp-min-reg-size`; `opt:slp-threshold` = opt `--slp-threshold`; `opt:vectorize-slp` = opt `--vectorize-slp`; `opt:enable-gvn-sink` = opt `--enable-gvn-sink`; `llc:nvptx-prec-divf32` = llc `--nvptx-prec-divf32`; `ptxas:def-load-cache` = ptxas `--def-load-cache`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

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
|2,128,128,8,128  |False |18.328     |15.106      |1.2147x|      |
|2,128,128,8,128  |True  |10.576     |8.515       |1.2473x|      |
|2,512,512,8,128  |False |54.941     |47.019      |1.1680x|      |
|2,512,512,8,128  |True  |56.624     |43.907      |1.2903x|      |
|2,513,769,8,128  |False |83.709     |73.270      |1.1428x|      |
|2,513,769,8,128  |True  |83.323     |68.832      |1.2108x|      |
|1,64,64,1,128    |False |11.274     |8.434       |1.3359x|yes   |
|1,64,64,1,128    |True  |7.886      |6.072       |1.3069x|yes   |
|1,1024,1024,8,128|False |102.627    |93.565      |1.0968x|yes   |
|1,1024,1024,8,128|True  |94.187     |80.963      |1.1623x|yes   |
|1,2048,2048,8,128|False |345.853    |326.224     |1.0603x|yes   |
|1,2048,2048,8,128|True  |228.325    |212.549     |1.0787x|yes   |
|8,256,256,8,128  |False |67.150     |51.512      |1.3028x|yes   |
|8,256,256,8,128  |True  |65.208     |40.426      |1.6096x|yes   |
|2,256,256,16,128 |False |34.568     |26.942      |1.2842x|yes   |
|2,256,256,16,128 |True  |36.522     |23.520      |1.5517x|yes   |
|1,1024,128,8,128 |False |23.853     |15.317      |1.5594x|yes   |
|1,1024,128,8,128 |True  |21.502     |9.074       |2.3613x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 4 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **1.0004x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inline-threshold=900` `--inlinehint-threshold=20800` `--slp-min-reg-size=512` `--vectorize-slp=false` `--nvptx-prec-divf32=0`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3069x            |-23.48%       |1.0603x    |1.3575x      |
|2     |1.3081x            |-23.55%       |1.0613x    |1.3590x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inlinehint-threshold=20800` `--slp-threshold=16` `--enable-gvn-sink=true`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.2967x            |-22.88%       |1.0600x    |1.3442x      |
|2     |1.2979x            |-22.95%       |1.0606x    |1.3470x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=900` `--inlinehint-threshold=20800` `--slp-min-reg-size=2048` `--slp-threshold=16` `--enable-gvn-sink=true` `--nvptx-prec-divf32=0` `--def-load-cache=cs`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3060x            |-23.43%       |1.0594x    |1.3557x      |
|2     |1.3059x            |-23.42%       |1.0615x    |1.3556x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=900` `--inlinehint-threshold=20800` `--slp-min-reg-size=512` `--vectorize-slp=false` `--nvptx-prec-divf32=0` `--def-load-cache=cs`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3043x            |-23.33%       |1.0597x    |1.3534x      |
|2     |1.3007x            |-23.12%       |1.0610x    |1.3495x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |112  |93      |203 of 241     |16            |8       |
|llc  |60   |60      |109 of 109     |6             |1       |
|ptxas|13   |13      |21 of 21       |8             |1       |

Screening budget 30.0 min (`screening.minutes`): 333 of 371 candidate values compiled in 29.7 min; 38 values of 20 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 76 configurations (76 new this run, 9 answered from the knowledge base); 39 GPU evaluations; 17.9 min wall time.
- Stage cost split: opt 49.3s, llc 0.5s, ptxas 2.5s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:slp-max-reg-size, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp, opt:enable-gvn-sink with TPE, refined llc:nvptx-prec-divf32, ptxas:def-load-cache by grid. Stage cache saved 36.6 min of compilation (40.8 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inlinehint-threshold=5200` → passed 1.1603x; from best single flag in ranking (1.162x)
- Warm start `--inlinehint-threshold=5200` `--slp-max-vf=1` → passed 1.2044x; from best pair in ranking (1.205x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `ba5532e73f38c0b37561824402e81a4c52b1703697b6b1b40b9199297cbb113b`.
- Input IR SHA256: `44eeca74bfed3db74390badf438da843361ee6141eee8e5e5ee2c666314fb4bf`.
- Baseline cubin SHA256: `a597aa2a4bd8dd8a521ac4c659b4d3b3ab0d1e1ae03b972bd6287b24ea7e57d1`.
- Suggested cubin SHA256: `a3f74e94bdde883134563e00bf66d77a621b9b0a8165013e4691ab5d5b7ef723`.
- Tools: opt: LLVM (http://llvm.org/):; llc: LLVM (http://llvm.org/):; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `eaa00a5f60ed0e87`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
