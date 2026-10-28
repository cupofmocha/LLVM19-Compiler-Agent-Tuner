# Compiler-option results: flash_bwd_hdim128_fp16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-19 21:44:56.

优化实验结果

## Baseline settings

|Compiler / option      |Setting                  |
|-----------------------|-------------------------|
|opt base arguments     |-passes=default<O3>      |
|llc base arguments     |-O3 -march=nvptx64       |
|                       |-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments   |-arch=sm_86 -O3 -v       |
|opt --inline-threshold |default                  |
|ptxas --def-store-cache|default                  |
|ptxas --preserve-relocs|default                  |

`default` = flag omitted, so the compiler's own default applies (not disabled). Tunable options appear only where the suggested configuration changes them; every other option is at its compiler default in both builds.

Baseline compiler commands:

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_bwd_hdim128_fp16_sm80.raw.bc -o flash_bwd_hdim128_fp16_sm80.opt.bc
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_bwd_hdim128_fp16_sm80.opt.bc -o flash_bwd_hdim128_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_bwd_hdim128_fp16_sm80.ptx -o flash_bwd_hdim128_fp16_sm80.cubin
```

The reference is the default build with the settings above. Omitted flags use compiler defaults; they are not disabled.

## Suggested configuration

Workloads. A shape is `B,Sq,Sk,H` (batch, query length, key/value length, heads; the head dimension is fixed by the kernel file). Every shape runs causal and non-causal, so one shape gives 2 benchmarks.

- `default` (search): 3 shapes, 6 benchmarks: 2,128,128,8; 2,512,512,8; 2,513,769,8. Every configuration in the search is scored on these.
- `extended` (confirmation): 10 shapes, 20 benchmarks: the 3 search shapes plus 7 more. Used only for the final confirmation of the best configurations, in fresh processes.
- Unseen shapes: 7 of the `extended` shapes (14 benchmarks): 1,64,64,1; 1,1024,1024,8; 1,2048,2048,8; 8,256,256,8; 2,256,256,16; 1,128,1024,8; 1,1024,128,8. The search never measured these shapes, so their speedup shows whether the gain carries over to new inputs.

**Use the suggested configuration.** Confirmed speedup **2.1481x**; equivalent geometric-mean runtime change **-53.45%** (positive means slower).

|Compiler / option      |Baseline                 |Suggested                |
|-----------------------|-------------------------|-------------------------|
|opt base arguments     |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments     |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                       |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments   |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inline-threshold |default                  |**3600**                 |
|ptxas --def-store-cache|default                  |**cs**                   |
|ptxas --preserve-relocs|default                  |**true**                 |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--inlinehint-threshold`, opt `--inline-instr-cost`, ptxas `--def-load-cache`, ptxas `--force-load-cache`, ptxas `--force-store-cache`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_bwd_hdim128_fp16_sm80.raw.bc -o flash_bwd_hdim128_fp16_sm80.opt.bc --inline-threshold=3600
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_bwd_hdim128_fp16_sm80.opt.bc -o flash_bwd_hdim128_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_bwd_hdim128_fp16_sm80.ptx -o flash_bwd_hdim128_fp16_sm80.cubin --def-store-cache=cs --preserve-relocs
```

## Evidence

- Confirmed speedup: **2.1481x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **2.1085x**; worst single workload 1.4564x (gate: ≥ 0.98).
- Search score on `default` workloads: 2.2279x.
- Accuracy vs FP32 reference over 90 validation cases: max output error 1.20e-02 (baseline 1.20e-02), max LSE error 0.00e+00 (baseline 0.00e+00); gate: ≤ 2.0x baseline.
- Kernel coverage: 7/14 kernels in the binary ran during validation; the other 7 use a tile configuration this GPU never selects.
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 1348 → 1740, spill_store_bytes 1192 → 1456, stack_frame_bytes 936 → 264.
- Compile time: 285.8 s → 328.3 s.
- Binary: `6db215a3930e6b38` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                   |Without it|Verdict            |
|-----------------------|----------|-------------------|
|--inline-threshold=3600|1.0044x   |kept               |
|--preserve-relocs      |2.1961x   |kept               |
|--def-load-cache=cg    |2.2358x   |removed (no effect)|
|--def-store-cache=cs   |2.2279x   |removed (no effect)|

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 2.2279x (search winner before simplification 2.2382x).

The final choice differs from this table: in the confirmation runs a configuration with fewer flags performed within the same tolerance, so the simpler one was recommended (see the confirmation section).

## Coverage and all trials

Trial states: {'duplicate': 71, 'passed': 43}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags            |Result    |Search score|Confirmed|Origin  |
|---|-----------------------------|----------|------------|---------|--------|
|25 |opt:inline-threshold=3600    |Pass      |2.2382x     |         |refine  |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|27 |opt:inline-threshold=3600    |Reuse #25 |2.2382x     |         |refine  |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|37 |opt:inline-threshold=3600    |Pass      |2.2358x     |2.1481x  |refine  |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|20 |opt:inline-threshold=3600    |Pass      |2.2347x     |2.1555x  |refine  |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|24 |opt:inline-threshold=3600    |Reuse #20 |2.2347x     |2.1555x  |refine  |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|28 |opt:inline-threshold=3600    |Reuse #20 |2.2347x     |2.1555x  |refine  |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|31 |opt:inline-threshold=3600    |Reuse #20 |2.2347x     |2.1555x  |refine  |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|49 |opt:inline-threshold=3600    |Reuse #20 |2.2347x     |2.1555x  |refine  |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|22 |opt:inline-threshold=3600    |Pass      |2.2298x     |         |refine  |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|23 |opt:inline-threshold=3600    |Reuse #22 |2.2298x     |         |refine  |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|33 |opt:inline-threshold=3600    |Reuse #22 |2.2298x     |         |refine  |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|47 |opt:inline-threshold=3600    |Reuse #22 |2.2298x     |         |refine  |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|3  |opt:inline-threshold=3600    |Pass      |2.2279x     |2.1205x  |warm    |
|   |ptxas:preserve-relocs        |          |            |         |        |
|29 |opt:inline-threshold=3600    |Pass      |2.2230x     |         |refine  |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|39 |opt:inline-threshold=3600    |Pass      |2.2197x     |         |refine  |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|40 |opt:inline-threshold=3600    |Reuse #39 |2.2197x     |         |refine  |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|48 |opt:inline-threshold=3600    |Reuse #39 |2.2197x     |         |refine  |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|19 |opt:inline-threshold=3600    |Pass      |2.2191x     |         |refine  |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|35 |opt:inline-threshold=3600    |Reuse #19 |2.2191x     |         |refine  |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|36 |opt:inline-threshold=3600    |Reuse #19 |2.2191x     |         |refine  |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|44 |opt:inline-threshold=3600    |Reuse #19 |2.2191x     |         |refine  |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|30 |opt:inline-threshold=3600    |Pass      |2.2188x     |         |refine  |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|45 |opt:inline-threshold=3600    |Reuse #30 |2.2188x     |         |refine  |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|26 |opt:inline-threshold=3600    |Pass      |2.2122x     |         |refine  |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|41 |opt:inline-threshold=3600    |Reuse #26 |2.2122x     |         |refine  |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|43 |opt:inline-threshold=3600    |Reuse #26 |2.2122x     |         |refine  |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|21 |opt:inline-threshold=3600    |Pass      |2.2080x     |         |refine  |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|42 |opt:inline-threshold=3600    |Reuse #21 |2.2080x     |         |refine  |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|18 |opt:inline-threshold=3600    |Pass      |2.2046x     |         |refine  |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|32 |opt:inline-threshold=3600    |Reuse #18 |2.2046x     |         |refine  |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|34 |opt:inline-threshold=3600    |Reuse #18 |2.2046x     |         |refine  |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|46 |opt:inline-threshold=3600    |Reuse #18 |2.2046x     |         |refine  |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|2  |opt:inline-threshold=3600    |Pass      |2.1961x     |         |warm    |
|7  |opt:inline-threshold=3600    |Reuse #2  |2.1961x     |         |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|8  |opt:inline-threshold=3600    |Reuse #2  |2.1961x     |         |tpe     |
|   |opt:inline-instr-cost=1      |          |            |         |        |
|9  |opt:inline-threshold=3600    |Reuse #2  |2.1961x     |         |tpe     |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|10 |opt:inlinehint-threshold=5200|Reuse #2  |2.1961x     |         |tpe     |
|   |opt:inline-instr-cost=1      |          |            |         |        |
|16 |opt:inlinehint-threshold=1300|Reuse #2  |2.1961x     |         |tpe     |
|   |opt:inline-instr-cost=1      |          |            |         |        |
|17 |opt:inline-threshold=900     |Reuse #2  |2.1961x     |         |tpe     |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:inline-instr-cost=1      |          |            |         |        |
|38 |opt:inline-threshold=3600    |Pass      |2.1890x     |         |refine  |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|51 |ptxas:def-load-cache=cg      |Pass      |1.0146x     |         |refine  |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|56 |ptxas:def-load-cache=cg      |Reuse #51 |1.0146x     |         |refine  |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|60 |ptxas:def-load-cache=cs      |Reuse #51 |1.0146x     |         |refine  |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|63 |ptxas:def-store-cache=cg     |Reuse #51 |1.0146x     |         |refine  |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|81 |ptxas:def-load-cache=cs      |Reuse #51 |1.0146x     |         |refine  |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|62 |ptxas:def-load-cache=cs      |Pass      |1.0108x     |         |refine  |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|77 |ptxas:def-load-cache=cs      |Reuse #62 |1.0108x     |         |refine  |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|68 |ptxas:def-store-cache=cs     |Pass      |1.0098x     |         |refine  |
|   |ptxas:preserve-relocs        |          |            |         |        |
|54 |ptxas:def-load-cache=cs      |Pass      |1.0096x     |         |refine  |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|55 |ptxas:def-load-cache=cs      |Reuse #54 |1.0096x     |         |refine  |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|65 |ptxas:def-load-cache=cs      |Reuse #54 |1.0096x     |         |refine  |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|79 |ptxas:def-store-cache=cs     |Reuse #54 |1.0096x     |         |refine  |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|53 |ptxas:def-load-cache=cg      |Pass      |1.0084x     |         |refine  |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|74 |ptxas:def-load-cache=cs      |Reuse #53 |1.0084x     |         |refine  |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|58 |ptxas:def-load-cache=cs      |Pass      |1.0079x     |         |refine  |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|73 |ptxas:def-load-cache=cg      |Reuse #58 |1.0079x     |         |refine  |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|75 |ptxas:def-load-cache=cs      |Reuse #58 |1.0079x     |         |refine  |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|57 |ptxas:def-load-cache=cg      |Pass      |1.0074x     |         |refine  |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|59 |ptxas:def-load-cache=cg      |Reuse #57 |1.0074x     |         |refine  |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|114|ptxas:preserve-relocs        |Pass      |1.0044x     |         |ablation|
|52 |ptxas:force-load-cache=cg    |Pass      |1.0034x     |         |refine  |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|67 |ptxas:def-load-cache=cg      |Reuse #52 |1.0034x     |         |refine  |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|69 |ptxas:def-load-cache=cs      |Reuse #52 |1.0034x     |         |refine  |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|76 |ptxas:def-load-cache=cg      |Reuse #52 |1.0034x     |         |refine  |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|70 |ptxas:def-load-cache=cg      |Pass      |1.0008x     |         |refine  |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|71 |ptxas:def-store-cache=cg     |Reuse #70 |1.0008x     |         |refine  |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|80 |ptxas:def-load-cache=cs      |Reuse #70 |1.0008x     |         |refine  |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|72 |ptxas:def-store-cache=cg     |Pass      |1.0006x     |         |refine  |
|61 |ptxas:def-load-cache=cg      |Pass      |1.0001x     |         |refine  |
|   |ptxas:preserve-relocs        |          |            |         |        |
|1  |(defaults)                   |Reuse base|1.0000x     |         |baseline|
|5  |opt:inline-threshold=900     |Reuse base|1.0000x     |         |tpe     |
|   |opt:inlinehint-threshold=1300|          |            |         |        |
|   |opt:inline-instr-cost=20     |          |            |         |        |
|13 |opt:inline-threshold=56      |Reuse base|1.0000x     |         |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:inline-instr-cost=1      |          |            |         |        |
|50 |ptxas:def-load-cache=cg      |Pass      |0.9978x     |         |refine  |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|64 |ptxas:def-load-cache=cg      |Reuse #50 |0.9978x     |         |refine  |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|66 |ptxas:def-store-cache=cg     |Reuse #50 |0.9978x     |         |refine  |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|78 |ptxas:def-load-cache=cg      |Reuse #50 |0.9978x     |         |refine  |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|83 |opt:inline-threshold=3600    |Pass      |0.8469x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|88 |opt:inline-threshold=3600    |Reuse #83 |0.8469x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|92 |opt:inline-threshold=3600    |Reuse #83 |0.8469x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|95 |opt:inline-threshold=3600    |Reuse #83 |0.8469x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|113|opt:inline-threshold=3600    |Reuse #83 |0.8469x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|101|opt:inline-threshold=3600    |Pass      |0.8459x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|86 |opt:inline-threshold=3600    |Pass      |0.8424x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|87 |opt:inline-threshold=3600    |Reuse #86 |0.8424x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|97 |opt:inline-threshold=3600    |Reuse #86 |0.8424x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|111|opt:inline-threshold=3600    |Reuse #86 |0.8424x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|89 |opt:inline-threshold=3600    |Pass      |0.8403x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|91 |opt:inline-threshold=3600    |Reuse #89 |0.8403x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|94 |opt:inline-threshold=3600    |Pass      |0.8401x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|109|opt:inline-threshold=3600    |Reuse #94 |0.8401x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|85 |opt:inline-threshold=3600    |Pass      |0.8372x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|106|opt:inline-threshold=3600    |Reuse #85 |0.8372x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|90 |opt:inline-threshold=3600    |Pass      |0.8367x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|105|opt:inline-threshold=3600    |Reuse #90 |0.8367x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|107|opt:inline-threshold=3600    |Reuse #90 |0.8367x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cs    |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|84 |opt:inline-threshold=3600    |Pass      |0.8366x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|99 |opt:inline-threshold=3600    |Reuse #84 |0.8366x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|100|opt:inline-threshold=3600    |Reuse #84 |0.8366x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:force-store-cache=cs   |          |            |         |        |
|108|opt:inline-threshold=3600    |Reuse #84 |0.8366x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|11 |opt:inline-threshold=3600    |Pass      |0.8320x     |         |tpe     |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|104|opt:inline-threshold=3600    |Pass      |0.8314x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|93 |opt:inline-threshold=3600    |Pass      |0.8309x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|102|opt:inline-threshold=3600    |Pass      |0.8307x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|103|opt:inline-threshold=3600    |Reuse #102|0.8307x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|112|opt:inline-threshold=3600    |Reuse #102|0.8307x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cs      |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|   |ptxas:preserve-relocs        |          |            |         |        |
|82 |opt:inline-threshold=3600    |Pass      |0.8289x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cs     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|96 |opt:inline-threshold=3600    |Reuse #82 |0.8289x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|98 |opt:inline-threshold=3600    |Reuse #82 |0.8289x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|110|opt:inline-threshold=3600    |Reuse #82 |0.8289x     |         |refine  |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|   |ptxas:def-load-cache=cg      |          |            |         |        |
|   |ptxas:def-store-cache=cg     |          |            |         |        |
|   |ptxas:force-load-cache=cg    |          |            |         |        |
|   |ptxas:force-store-cache=cg   |          |            |         |        |
|14 |opt:inlinehint-threshold=5200|Pass      |0.8115x     |         |tpe     |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|15 |opt:inline-threshold=56      |Reuse #14 |0.8115x     |         |tpe     |
|   |opt:inlinehint-threshold=5200|          |            |         |        |
|   |opt:inline-instr-cost=20     |          |            |         |        |
|4  |opt:inline-instr-cost=20     |Pass      |0.8063x     |         |tpe     |
|6  |opt:inline-threshold=900     |Reuse #4  |0.8063x     |         |tpe     |
|   |opt:inlinehint-threshold=81  |          |            |         |        |
|   |opt:inline-instr-cost=80     |          |            |         |        |
|12 |opt:inline-threshold=56      |Pass      |0.7876x     |         |tpe     |
|   |opt:inlinehint-threshold=1300|          |            |         |        |
|   |opt:inline-instr-cost=80     |          |            |         |        |

Flags use short names: `opt:inline-threshold` = opt `--inline-threshold`; `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:inline-instr-cost` = opt `--inline-instr-cost`; `ptxas:def-load-cache` = ptxas `--def-load-cache`; `ptxas:def-store-cache` = ptxas `--def-store-cache`; `ptxas:force-load-cache` = ptxas `--force-load-cache`; `ptxas:force-store-cache` = ptxas `--force-store-cache`; `ptxas:preserve-relocs` = ptxas `--preserve-relocs`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

`Origin` (how the configuration was chosen for measurement):

- `baseline`: the default build (compiler defaults).
- `warm`: warm start, measured before the search: configurations already expected to be good (ranking's best flag and pair, an earlier recommendation, results of similar kernels).
- `tpe`: proposed by the TPE search.
- `refine`: grid refinement: the best search results combined with each value of the cheap llc/ptxas options.
- `ablation`: a search winner with flags reverted one at a time, to check that each flag contributes.

### Suggested configuration: 20 shape benchmarks (confirmation run 1)

Shape columns: B = batch, Sq = query length, Sk = key/value length, H = heads, D = head dimension.

|B,Sq,Sk,H,D      |Causal|Baseline µs|Suggested µs|Speedup|Unseen|
|-----------------|------|-----------|------------|-------|------|
|2,128,128,8,128  |False |51.672     |24.886      |2.0773x|      |
|2,128,128,8,128  |True  |55.856     |27.171      |2.0560x|      |
|2,512,512,8,128  |False |306.933    |132.091     |2.3236x|      |
|2,512,512,8,128  |True  |242.435    |103.043     |2.3532x|      |
|2,513,769,8,128  |False |508.541    |210.912     |2.3810x|      |
|2,513,769,8,128  |True  |373.864    |163.136     |2.2912x|      |
|1,64,64,1,128    |False |24.949     |16.829      |1.4790x|yes   |
|1,64,64,1,128    |True  |27.378     |18.798      |1.4564x|yes   |
|1,1024,1024,8,128|False |545.829    |230.317     |2.3699x|yes   |
|1,1024,1024,8,128|True  |391.570    |166.117     |2.3646x|yes   |
|1,2048,2048,8,128|False |1964.792   |800.296     |2.4741x|yes   |
|1,2048,2048,8,128|True  |1078.462   |471.178     |2.2901x|yes   |
|8,256,256,8,128  |False |372.435    |162.371     |2.2933x|yes   |
|8,256,256,8,128  |True  |277.117    |127.517     |2.1733x|yes   |
|2,256,256,16,128 |False |189.046    |85.830      |2.2022x|yes   |
|2,256,256,16,128 |True  |164.896    |75.483      |2.1858x|yes   |
|1,128,1024,8,128 |False |112.115    |47.066      |2.3781x|yes   |
|1,128,1024,8,128 |True  |112.914    |48.304      |2.3384x|yes   |
|1,1024,128,8,128 |False |272.101    |117.574     |2.3135x|yes   |
|1,1024,128,8,128 |True  |58.386     |36.328      |1.6085x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **1.0000x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inline-threshold=3600` `--def-store-cache=cs` `--preserve-relocs`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |2.1468x            |-53.42%       |1.4564x    |2.1068x      |
|2     |2.1494x            |-53.48%       |1.4618x    |2.1101x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: its confirmed speedup is lower than the suggested configuration's)

Flags: `--inline-threshold=3600` `--preserve-relocs`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |2.1243x            |-52.93%       |1.4752x    |2.0832x      |
|2     |2.1166x            |-52.75%       |1.4551x    |2.0783x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: it is within 0.5% of the suggested configuration but uses more flags, and the simpler configuration is preferred)

Flags: `--inline-threshold=3600` `--def-load-cache=cs` `--force-store-cache=cs` `--preserve-relocs`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |2.1588x            |-53.68%       |1.4699x    |2.1222x      |
|2     |2.1523x            |-53.54%       |1.4482x    |2.1154x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |51      |111 of 229     |13            |3       |
|llc  |43   |43      |82 of 82       |8             |0       |
|ptxas|13   |13      |21 of 21       |9             |5       |

Screening budget 90.0 min (`screening.minutes`): 214 of 332 candidate values compiled in 88.5 min; 118 values of 58 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 114 configurations (114 new this run, 10 answered from the knowledge base); 50 GPU evaluations; 23.4 min wall time.
- Stage cost split: opt 283.1s, llc 0.6s, ptxas 2.1s → searched opt:inline-threshold, opt:inlinehint-threshold, opt:inline-instr-cost with TPE, refined ptxas:def-load-cache, ptxas:def-store-cache, ptxas:force-load-cache, ptxas:force-store-cache, ptxas:preserve-relocs by grid. Stage cache saved 551.7 min of compilation (49.1 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inline-threshold=3600` → passed 2.1961x; from best single flag in ranking (2.205x)
- Warm start `--inline-threshold=3600` `--preserve-relocs` → passed 2.2279x; from best pair in ranking (2.223x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `8f463e0401e514ee4f0941f727a0d0a867d82d17db1e84ffb0b3c423b54d1bf5`.
- Input IR SHA256: `bf546ba70691799b4de8960ed5816d1e03ef0a1e3a631e1c2f6569de79a24e0e`.
- Baseline cubin SHA256: `7f9b60b96ad826e507956792988a1a3ea8757fb9a3703f53960e5532a9c22549`.
- Suggested cubin SHA256: `6db215a3930e6b3873eb9397b918fe670f89471fab802efe1cf88aab98f354b5`.
- Tools: opt: Ubuntu LLVM version 18.1.3; llc: Ubuntu LLVM version 18.1.3; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `bb6bd059136351ae`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
