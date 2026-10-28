# Compiler-option results: flash_fwd_hdim128_bf16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-27 01:09:12.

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
|llc --nvptx-prec-divf32   |default                  |

`default` = flag omitted, so the compiler's own default applies (not disabled). Tunable options appear only where the suggested configuration changes them; every other option is at its compiler default in both builds.

Baseline compiler commands:

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim128_bf16_sm80.raw.bc -o flash_fwd_hdim128_bf16_sm80.opt.bc
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim128_bf16_sm80.opt.bc -o flash_fwd_hdim128_bf16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim128_bf16_sm80.ptx -o flash_fwd_hdim128_bf16_sm80.cubin
```

The reference is the default build with the settings above. Omitted flags use compiler defaults; they are not disabled.

## Suggested configuration

Workloads. A shape is `B,Sq,Sk,H` (batch, query length, key/value length, heads; the head dimension is fixed by the kernel file). Every shape runs causal and non-causal, so one shape gives 2 benchmarks.

- `default` (search): 3 shapes, 6 benchmarks: 2,128,128,8; 2,512,512,8; 2,513,769,8. Every configuration in the search is scored on these.
- `extended` (confirmation): 9 shapes, 18 benchmarks: the 3 search shapes plus 6 more. Used only for the final confirmation of the best configurations, in fresh processes.
- Unseen shapes: 6 of the `extended` shapes (12 benchmarks): 1,64,64,1; 1,1024,1024,8; 1,2048,2048,8; 8,256,256,8; 2,256,256,16; 1,1024,128,8. The search never measured these shapes, so their speedup shows whether the gain carries over to new inputs.
- Not benchmarked: 1,128,1024,8 (FlashAttention runs it with `flash_fwd_split_hdim128_bf16_sm80`, not this kernel file).

**Use the suggested configuration.** Confirmed speedup **1.3064x**; equivalent geometric-mean runtime change **-23.45%** (positive means slower).

|Compiler / option         |Baseline                 |Suggested                |
|--------------------------|-------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inline-threshold    |default                  |**3600**                 |
|opt --inlinehint-threshold|default                  |**83200**                |
|opt --slp-min-reg-size    |default                  |**512**                  |
|llc --nvptx-prec-divf32   |default                  |**0**                    |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--slp-max-vf`, opt `--slp-threshold`, opt `--vectorize-slp`, ptxas `--def-load-cache`, ptxas `--extensible-whole-program`, ptxas `--force-load-cache`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_hdim128_bf16_sm80.raw.bc -o flash_fwd_hdim128_bf16_sm80.opt.bc --inline-threshold=3600 --inlinehint-threshold=83200 --slp-min-reg-size=512
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_hdim128_bf16_sm80.opt.bc -o flash_fwd_hdim128_bf16_sm80.ptx --nvptx-prec-divf32=0
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_hdim128_bf16_sm80.ptx -o flash_fwd_hdim128_bf16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.3064x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.3554x**; worst single workload 1.0579x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.2184x.
- Accuracy vs FP32 reference over 72 validation cases: max output error 1.54e-02 (baseline 1.54e-02), max LSE error 1.91e-05 (baseline 1.91e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 4/8 kernels in the binary ran during validation; the other 4 are variants this GPU never selects (tile size, or tile size with that causal setting).
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 1424 → 1808, spill_store_bytes 1048 → 1516, stack_frame_bytes 680 → 400.
- Compile time: 79.9 s → 95.3 s.
- Binary: `f9cbd9a47301e298` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                       |Without it|Verdict            |
|---------------------------|----------|-------------------|
|--inlinehint-threshold=5200|0.9526x   |kept               |
|--slp-min-reg-size=512     |1.1639x   |kept               |
|--def-load-cache=cs        |1.2110x   |kept               |
|--extensible-whole-program |1.2088x   |kept               |
|--inline-threshold=3600    |1.2184x   |removed (no effect)|

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.2184x (search winner before simplification 1.2184x).

The final choice differs from this table: in the confirmation runs a configuration with fewer flags performed within the same tolerance, so the simpler one was recommended (see the confirmation section).

## Coverage and all trials

Trial states: {'duplicate': 113, 'passed': 59}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 4 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|100|opt:inline-threshold=3600     |Pass      |1.2184x     |1.3012x  |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|101|opt:inline-threshold=3600     |Reuse #100|1.2184x     |1.3012x  |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|168|opt:inlinehint-threshold=5200 |Reuse #100|1.2184x     |1.3012x  |ablation|
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|118|opt:inline-threshold=3600     |Pass      |1.2183x     |1.3064x  |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|124|opt:inline-threshold=3600     |Reuse #118|1.2183x     |1.3064x  |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|120|opt:inline-threshold=3600     |Pass      |1.2157x     |1.3080x  |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|128|opt:inline-threshold=3600     |Reuse #120|1.2157x     |1.3080x  |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|149|opt:inline-threshold=56       |Pass      |1.2154x     |1.3052x  |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|156|opt:inline-threshold=56       |Reuse #149|1.2154x     |1.3052x  |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|3  |opt:inline-threshold=3600     |Pass      |1.2153x     |         |warm    |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|25 |opt:inline-threshold=3600     |Reuse #3  |1.2153x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|32 |opt:inline-threshold=3600     |Reuse #3  |1.2153x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|104|opt:inline-threshold=3600     |Pass      |1.2145x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|105|opt:inline-threshold=3600     |Reuse #104|1.2145x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|109|opt:inline-threshold=3600     |Reuse #104|1.2145x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|111|opt:inline-threshold=3600     |Reuse #104|1.2145x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|125|opt:inline-threshold=3600     |Reuse #104|1.2145x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|65 |opt:inline-threshold=3600     |Pass      |1.2143x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|71 |opt:inline-threshold=3600     |Pass      |1.2142x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|77 |opt:inline-threshold=3600     |Reuse #71 |1.2142x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|78 |opt:inline-threshold=3600     |Reuse #71 |1.2142x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|81 |opt:inline-threshold=3600     |Reuse #71 |1.2142x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|82 |opt:inline-threshold=3600     |Reuse #71 |1.2142x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|88 |opt:inline-threshold=3600     |Reuse #71 |1.2142x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|51 |opt:inline-threshold=3600     |Pass      |1.2142x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|54 |opt:inline-threshold=3600     |Reuse #51 |1.2142x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|58 |opt:inline-threshold=3600     |Reuse #51 |1.2142x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|62 |opt:inline-threshold=3600     |Reuse #51 |1.2142x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|63 |opt:inline-threshold=3600     |Reuse #51 |1.2142x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|66 |opt:inline-threshold=3600     |Reuse #51 |1.2142x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|41 |opt:inline-threshold=3600     |Pass      |1.2141x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|42 |opt:inline-threshold=3600     |Reuse #41 |1.2141x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|44 |opt:inline-threshold=3600     |Reuse #41 |1.2141x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|47 |opt:inline-threshold=3600     |Reuse #41 |1.2141x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|61 |opt:inline-threshold=3600     |Reuse #41 |1.2141x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|86 |opt:inline-threshold=3600     |Pass      |1.2140x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|93 |opt:inline-threshold=3600     |Reuse #86 |1.2140x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|135|opt:inline-threshold=56       |Pass      |1.2140x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|141|opt:inline-threshold=56       |Reuse #135|1.2140x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|142|opt:inline-threshold=56       |Reuse #135|1.2140x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|145|opt:inline-threshold=56       |Reuse #135|1.2140x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|146|opt:inline-threshold=56       |Reuse #135|1.2140x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|153|opt:inline-threshold=56       |Reuse #135|1.2140x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|114|opt:inline-threshold=3600     |Pass      |1.2138x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|116|opt:inline-threshold=3600     |Reuse #114|1.2138x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|122|opt:inline-threshold=3600     |Reuse #114|1.2138x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|126|opt:inline-threshold=3600     |Reuse #114|1.2138x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|127|opt:inline-threshold=3600     |Reuse #114|1.2138x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|130|opt:inline-threshold=3600     |Reuse #114|1.2138x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|56 |opt:inline-threshold=3600     |Pass      |1.2137x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|64 |opt:inline-threshold=3600     |Reuse #56 |1.2137x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|161|opt:inline-threshold=56       |Pass      |1.2135x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|53 |opt:inline-threshold=3600     |Pass      |1.2133x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|60 |opt:inline-threshold=3600     |Reuse #53 |1.2133x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|89 |opt:inline-threshold=3600     |Pass      |1.2133x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|96 |opt:inline-threshold=3600     |Reuse #89 |1.2133x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|103|opt:inline-threshold=3600     |Pass      |1.2132x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|108|opt:inline-threshold=3600     |Reuse #103|1.2132x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|110|opt:inline-threshold=3600     |Reuse #103|1.2132x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|112|opt:inline-threshold=3600     |Reuse #103|1.2132x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|113|opt:inline-threshold=3600     |Reuse #103|1.2132x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|119|opt:inline-threshold=3600     |Reuse #103|1.2132x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|83 |opt:inline-threshold=3600     |Pass      |1.2130x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|85 |opt:inline-threshold=3600     |Reuse #83 |1.2130x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|90 |opt:inline-threshold=3600     |Reuse #83 |1.2130x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|92 |opt:inline-threshold=3600     |Reuse #83 |1.2130x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|95 |opt:inline-threshold=3600     |Reuse #83 |1.2130x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|98 |opt:inline-threshold=3600     |Reuse #83 |1.2130x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|152|opt:inline-threshold=56       |Pass      |1.2128x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|160|opt:inline-threshold=56       |Reuse #152|1.2128x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|129|opt:inline-threshold=3600     |Pass      |1.2125x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|72 |opt:inline-threshold=3600     |Pass      |1.2123x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|73 |opt:inline-threshold=3600     |Reuse #72 |1.2123x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|76 |opt:inline-threshold=3600     |Reuse #72 |1.2123x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|79 |opt:inline-threshold=3600     |Reuse #72 |1.2123x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|94 |opt:inline-threshold=3600     |Reuse #72 |1.2123x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|70 |opt:inline-threshold=3600     |Pass      |1.2120x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|39 |opt:inline-threshold=3600     |Pass      |1.2119x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|52 |opt:inline-threshold=3600     |Reuse #39 |1.2119x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|97 |opt:inline-threshold=3600     |Pass      |1.2116x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|102|opt:inline-threshold=3600     |Pass      |1.2110x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|171|opt:inlinehint-threshold=5200 |Reuse #102|1.2110x     |         |ablation|
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|19 |opt:inline-threshold=3600     |Pass      |1.2108x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|48 |opt:inline-threshold=3600     |Pass      |1.2108x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|55 |opt:inline-threshold=3600     |Reuse #48 |1.2108x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|11 |opt:inline-threshold=3600     |Pass      |1.2107x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|16 |opt:inline-threshold=900      |Reuse #11 |1.2107x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|30 |opt:inline-threshold=14400    |Reuse #11 |1.2107x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|36 |opt:inline-threshold=14400    |Reuse #11 |1.2107x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|37 |opt:inline-threshold=3600     |Reuse #11 |1.2107x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|68 |opt:inline-threshold=3600     |Pass      |1.2106x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|69 |opt:inline-threshold=3600     |Reuse #68 |1.2106x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|40 |opt:inline-threshold=3600     |Pass      |1.2105x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|45 |opt:inline-threshold=3600     |Reuse #40 |1.2105x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|46 |opt:inline-threshold=3600     |Reuse #40 |1.2105x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|49 |opt:inline-threshold=3600     |Reuse #40 |1.2105x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|50 |opt:inline-threshold=3600     |Reuse #40 |1.2105x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|57 |opt:inline-threshold=3600     |Reuse #40 |1.2105x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|136|opt:inline-threshold=56       |Pass      |1.2103x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|138|opt:inline-threshold=56       |Reuse #136|1.2103x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|140|opt:inline-threshold=56       |Reuse #136|1.2103x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|143|opt:inline-threshold=56       |Reuse #136|1.2103x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|157|opt:inline-threshold=56       |Reuse #136|1.2103x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|147|opt:inline-threshold=56       |Pass      |1.2102x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|150|opt:inline-threshold=56       |Reuse #147|1.2102x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|154|opt:inline-threshold=56       |Reuse #147|1.2102x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|158|opt:inline-threshold=56       |Reuse #147|1.2102x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=1       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|159|opt:inline-threshold=56       |Reuse #147|1.2102x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|162|opt:inline-threshold=56       |Reuse #147|1.2102x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-prec-divf32=0       |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|106|opt:inline-threshold=3600     |Pass      |1.2098x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|117|opt:inline-threshold=3600     |Reuse #106|1.2098x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|132|opt:inline-threshold=3600     |Pass      |1.2095x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|134|opt:inline-threshold=3600     |Reuse #132|1.2095x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|74 |opt:inline-threshold=3600     |Pass      |1.2088x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|84 |opt:inline-threshold=3600     |Reuse #74 |1.2088x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|167|opt:inline-threshold=3600     |Reuse #74 |1.2088x     |         |ablation|
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|172|opt:inlinehint-threshold=5200 |Reuse #74 |1.2088x     |         |ablation|
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|166|opt:inline-threshold=56       |Pass      |1.2086x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|107|opt:inline-threshold=3600     |Pass      |1.2084x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|123|opt:inline-threshold=3600     |Reuse #107|1.2084x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|131|opt:inline-threshold=3600     |Reuse #107|1.2084x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|133|opt:inline-threshold=3600     |Pass      |1.2083x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|43 |opt:inline-threshold=3600     |Pass      |1.2078x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|59 |opt:inline-threshold=3600     |Reuse #43 |1.2078x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|67 |opt:inline-threshold=3600     |Reuse #43 |1.2078x     |         |refine  |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|4  |opt:inline-threshold=3600     |Pass      |1.2075x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|6  |opt:inline-threshold=57600    |Reuse #4  |1.2075x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|7  |opt:inline-threshold=14400    |Reuse #4  |1.2075x     |         |tpe     |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|10 |opt:inline-threshold=57600    |Reuse #4  |1.2075x     |         |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|15 |opt:inline-threshold=3600     |Reuse #4  |1.2075x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|17 |opt:inline-threshold=3600     |Reuse #4  |1.2075x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|21 |opt:inline-threshold=57600    |Reuse #4  |1.2075x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|22 |opt:inline-threshold=56       |Reuse #4  |1.2075x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|31 |opt:inline-threshold=57600    |Reuse #4  |1.2075x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|75 |opt:inline-threshold=3600     |Pass      |1.2074x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|91 |opt:inline-threshold=3600     |Reuse #75 |1.2074x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|99 |opt:inline-threshold=3600     |Reuse #75 |1.2074x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|80 |opt:inline-threshold=3600     |Pass      |1.2072x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|87 |opt:inline-threshold=3600     |Reuse #80 |1.2072x     |         |refine  |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|115|opt:inline-threshold=3600     |Pass      |1.2069x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|121|opt:inline-threshold=3600     |Reuse #115|1.2069x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|144|opt:inline-threshold=56       |Pass      |1.2061x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|151|opt:inline-threshold=56       |Reuse #144|1.2061x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|164|opt:inline-threshold=56       |Pass      |1.2048x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|165|opt:inline-threshold=56       |Reuse #164|1.2048x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|139|opt:inline-threshold=56       |Pass      |1.2041x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|155|opt:inline-threshold=56       |Reuse #139|1.2041x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|163|opt:inline-threshold=56       |Reuse #139|1.2041x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-load-cache=cg     |          |            |         |        |
|13 |opt:inline-threshold=3600     |Pass      |1.2033x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|26 |opt:inline-threshold=56       |Reuse #13 |1.2033x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|28 |opt:inline-threshold=3600     |Reuse #13 |1.2033x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|18 |opt:inline-threshold=3600     |Pass      |1.2031x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|20 |opt:inline-threshold=3600     |Reuse #18 |1.2031x     |         |tpe     |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|33 |opt:inline-threshold=3600     |Reuse #18 |1.2031x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|34 |opt:inline-threshold=3600     |Reuse #18 |1.2031x     |         |tpe     |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|38 |opt:inline-threshold=3600     |Reuse #18 |1.2031x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|137|opt:inline-threshold=56       |Pass      |1.2015x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|148|opt:inline-threshold=56       |Reuse #137|1.2015x     |         |refine  |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-load-cache=cg       |          |            |         |        |
|   |ptxas:force-load-cache=cs     |          |            |         |        |
|23 |opt:inline-threshold=3600     |Pass      |1.1652x     |         |tpe     |
|   |opt:inlinehint-threshold=5200 |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|170|opt:inlinehint-threshold=5200 |Pass      |1.1639x     |         |ablation|
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|8  |opt:inline-threshold=57600    |Pass      |1.1629x     |         |tpe     |
|   |opt:inlinehint-threshold=20800|          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|35 |opt:inline-threshold=3600     |Pass      |1.1603x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|2  |opt:inline-threshold=3600     |Pass      |1.1588x     |         |warm    |
|14 |opt:inline-threshold=14400    |Pass      |1.1587x     |         |tpe     |
|   |opt:inlinehint-threshold=83200|          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-threshold=1           |          |            |         |        |
|5  |opt:inline-threshold=56       |Pass      |1.0298x     |         |tpe     |
|   |opt:inlinehint-threshold=1300 |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|9  |opt:inline-threshold=56       |Reuse #5  |1.0298x     |         |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |opt:vectorize-slp=F           |          |            |         |        |
|12 |opt:inline-threshold=900      |Reuse #5  |1.0298x     |         |tpe     |
|   |opt:inlinehint-threshold=81   |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|   |opt:slp-threshold=16          |          |            |         |        |
|24 |opt:slp-max-vf=16             |Pass      |1.0279x     |         |tpe     |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|27 |opt:inline-threshold=56       |Reuse #24 |1.0279x     |         |tpe     |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|29 |opt:inlinehint-threshold=81   |Reuse #24 |1.0279x     |         |tpe     |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|1  |(defaults)                    |Reuse base|1.0000x     |         |baseline|
|169|opt:slp-min-reg-size=512      |Pass      |0.9526x     |         |ablation|
|   |ptxas:def-load-cache=cs       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |

Flags use short names: `opt:inline-threshold` = opt `--inline-threshold`; `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:slp-max-vf` = opt `--slp-max-vf`; `opt:slp-min-reg-size` = opt `--slp-min-reg-size`; `opt:slp-threshold` = opt `--slp-threshold`; `opt:vectorize-slp` = opt `--vectorize-slp`; `llc:nvptx-prec-divf32` = llc `--nvptx-prec-divf32`; `ptxas:def-load-cache` = ptxas `--def-load-cache`; `ptxas:extensible-whole-program` = ptxas `--extensible-whole-program`; `ptxas:force-load-cache` = ptxas `--force-load-cache`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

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
|2,128,128,8,128  |False |17.509     |14.330      |1.2200x|      |
|2,128,128,8,128  |True  |10.634     |8.619       |1.2418x|      |
|2,512,512,8,128  |False |55.242     |47.190      |1.1701x|      |
|2,512,512,8,128  |True  |55.888     |43.011      |1.2987x|      |
|2,513,769,8,128  |False |82.474     |72.397      |1.1388x|      |
|2,513,769,8,128  |True  |83.262     |68.352      |1.2204x|      |
|1,64,64,1,128    |False |11.474     |8.686       |1.3183x|yes   |
|1,64,64,1,128    |True  |7.437      |5.782       |1.2912x|yes   |
|1,1024,1024,8,128|False |99.429     |90.238      |1.1021x|yes   |
|1,1024,1024,8,128|True  |94.750     |81.526      |1.1622x|yes   |
|1,2048,2048,8,128|False |350.614    |331.539     |1.0579x|yes   |
|1,2048,2048,8,128|True  |219.014    |200.344     |1.0921x|yes   |
|8,256,256,8,128  |False |67.536     |52.189      |1.2927x|yes   |
|8,256,256,8,128  |True  |64.690     |39.706      |1.6310x|yes   |
|2,256,256,16,128 |False |34.701     |27.098      |1.2843x|yes   |
|2,256,256,16,128 |True  |36.302     |23.458      |1.5478x|yes   |
|1,1024,128,8,128 |False |24.392     |15.798      |1.5414x|yes   |
|1,1024,128,8,128 |True  |21.493     |9.099       |2.3786x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 4 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **1.0012x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inline-threshold=3600` `--inlinehint-threshold=83200` `--slp-min-reg-size=512` `--nvptx-prec-divf32=0`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3070x            |-23.49%       |1.0579x    |1.3562x      |
|2     |1.3058x            |-23.42%       |1.0585x    |1.3546x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inlinehint-threshold=5200` `--slp-min-reg-size=512` `--def-load-cache=cs` `--extensible-whole-program`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3017x            |-23.18%       |1.0582x    |1.3509x      |
|2     |1.3007x            |-23.12%       |1.0579x    |1.3493x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: it is within 0.5% of the suggested configuration but uses more flags, and the simpler configuration is preferred)

Flags: `--inline-threshold=3600` `--inlinehint-threshold=83200` `--slp-min-reg-size=512` `--nvptx-prec-divf32=1` `--extensible-whole-program`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3071x            |-23.50%       |1.0576x    |1.3579x      |
|2     |1.3088x            |-23.59%       |1.0588x    |1.3588x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=56` `--inlinehint-threshold=83200` `--slp-min-reg-size=2048` `--nvptx-prec-divf32=0`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.3063x            |-23.45%       |1.0584x    |1.3565x      |
|2     |1.3040x            |-23.31%       |1.0575x    |1.3516x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |56      |129 of 233     |14            |6       |
|llc  |55   |55      |99 of 99       |6             |1       |
|ptxas|13   |13      |21 of 21       |8             |3       |

Screening budget 30.0 min (`screening.minutes`): 249 of 353 candidate values compiled in 31.9 min; 104 values of 52 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 172 configurations (172 new this run, 6 answered from the knowledge base); 68 GPU evaluations; 21.2 min wall time.
- Stage cost split: opt 76.8s, llc 0.6s, ptxas 2.5s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:slp-max-vf, opt:slp-min-reg-size, opt:slp-threshold, opt:vectorize-slp with TPE, refined llc:nvptx-prec-divf32, ptxas:def-load-cache, ptxas:extensible-whole-program, ptxas:force-load-cache by grid. Stage cache saved 215.3 min of compilation (58.1 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inline-threshold=3600` → passed 1.1588x; from best single flag in ranking (1.166x)
- Warm start `--inline-threshold=3600` `--slp-min-reg-size=512` → passed 1.2153x; from best pair in ranking (1.214x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `93b6a804999443c4c3b9571b3ecf5eddac8f0aaa7c86e6f380c77194efde55a5`.
- Input IR SHA256: `7ea091595053678f0102f2d182482fd51728d6454e2df88be3a28d39d0aaa04b`.
- Baseline cubin SHA256: `c1d2d067129d0fbf98e43063906ff64f94e4f61419c18c24ef18e4f681957970`.
- Suggested cubin SHA256: `f9cbd9a47301e298d0fd0ebd964007fcab3c0f82984f6bd15ab026ddd1a6e4e5`.
- Tools: opt: Ubuntu LLVM version 18.1.3; llc: Ubuntu LLVM version 18.1.3; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `4cf99da5a182c332`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
