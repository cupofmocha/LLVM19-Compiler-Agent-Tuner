# Compiler-option results: flash_fwd_split_hdim64_fp16_sm80

Run status: **VALIDATED**: passed the confirmation gate; not applied to the build yet. Search: Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid refinement of cheap-stage knobs; seed: `0`. Generated 2026-10-19 19:17:56.

优化实验结果

## Baseline settings

|Compiler / option         |Setting                  |
|--------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |
|opt --inlinehint-threshold|default                  |
|opt --inline-instr-cost   |default                  |
|llc --nvptx-sched4reg     |default                  |

`default` = flag omitted, so the compiler's own default applies (not disabled). Tunable options appear only where the suggested configuration changes them; every other option is at its compiler default in both builds.

Baseline compiler commands:

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_split_hdim64_fp16_sm80.raw.bc -o flash_fwd_split_hdim64_fp16_sm80.opt.bc
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_split_hdim64_fp16_sm80.opt.bc -o flash_fwd_split_hdim64_fp16_sm80.ptx
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_split_hdim64_fp16_sm80.ptx -o flash_fwd_split_hdim64_fp16_sm80.cubin
```

The reference is the default build with the settings above. Omitted flags use compiler defaults; they are not disabled.

## Suggested configuration

Workloads. A shape is `B,Sq,Sk,H` (batch, query length, key/value length, heads; the head dimension is fixed by the kernel file). Every shape runs causal and non-causal, so one shape gives 2 benchmarks.

- `default` (search): 3 shapes, 6 benchmarks: 1,1,2048,8; 2,16,2048,8; 4,1,4096,16. Every configuration in the search is scored on these.
- `extended` (confirmation): 7 shapes, 14 benchmarks: the 3 search shapes plus 4 more. Used only for the final confirmation of the best configurations, in fresh processes.
- Unseen shapes: 4 of the `extended` shapes (8 benchmarks): 1,1,8192,16; 8,1,1024,8; 2,4,512,8; 1,1,333,4. The search never measured these shapes, so their speedup shows whether the gain carries over to new inputs.

**Use the suggested configuration.** Confirmed speedup **1.4328x**; equivalent geometric-mean runtime change **-30.21%** (positive means slower).

|Compiler / option         |Baseline                 |Suggested                |
|--------------------------|-------------------------|-------------------------|
|opt base arguments        |-passes=default<O3>      |-passes=default<O3>      |
|llc base arguments        |-O3 -march=nvptx64       |-O3 -march=nvptx64       |
|                          |-mcpu=sm_86 -mattr=+ptx80|-mcpu=sm_86 -mattr=+ptx80|
|ptxas base arguments      |-arch=sm_86 -O3 -v       |-arch=sm_86 -O3 -v       |
|opt --inlinehint-threshold|default                  |**5200**                 |
|opt --inline-instr-cost   |default                  |**1**                    |
|llc --nvptx-sched4reg     |default                  |**true**                 |

Changed settings are in bold.

Searched but left at compiler defaults (flag omitted): opt `--slp-max-vf`, opt `--slp-min-reg-size`, ptxas `--def-store-cache`, ptxas `--extensible-whole-program`, ptxas `--force-store-cache`.

Suggested compiler commands (tuned flags are at the end of each command):

```bash
/usr/lib/llvm-18/bin/opt '-passes=default<O3>' flash_fwd_split_hdim64_fp16_sm80.raw.bc -o flash_fwd_split_hdim64_fp16_sm80.opt.bc --inlinehint-threshold=5200 --inline-instr-cost=1
/usr/lib/llvm-18/bin/llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 flash_fwd_split_hdim64_fp16_sm80.opt.bc -o flash_fwd_split_hdim64_fp16_sm80.ptx --nvptx-sched4reg=true
/usr/bin/ptxas -arch=sm_86 -O3 -v flash_fwd_split_hdim64_fp16_sm80.ptx -o flash_fwd_split_hdim64_fp16_sm80.cubin
```

## Evidence

- Confirmed speedup: **1.4328x** geometric mean over 2 fresh evaluator processes, 21 paired timing rounds, `extended` workloads.
- On unseen shapes only: **1.3246x**; worst single workload 1.1985x (gate: ≥ 0.98).
- Search score on `default` workloads: 1.5954x.
- Accuracy vs FP32 reference over 84 validation cases: max output error 1.83e-03 (baseline 1.83e-03), max LSE error 2.29e-05 (baseline 2.29e-05); gate: ≤ 2.0x baseline.
- Kernel coverage: 19/19 kernels in the binary ran during validation.
- Resources (explanatory, not an objective): registers 255 → 255, spill_load_bytes 3144 → 1944, spill_store_bytes 2168 → 1552, stack_frame_bytes 736 → 232.
- Compile time: 161.8 s → 192.0 s.
- Binary: `467f2f8d2ce639c1` (copy: `recommended.cubin`); shims verify builds reproduce this exact hash.

## Why these flags (ablation)

Each flag was reverted on its own; flags whose removal cost less than 0.5% were dropped to keep the change minimal.

|Flag                       |Without it|Verdict            |
|---------------------------|----------|-------------------|
|--inlinehint-threshold=5200|1.0021x   |kept               |
|--inline-instr-cost=1      |1.4904x   |kept               |
|--slp-min-reg-size=2048    |1.5800x   |kept               |
|--def-store-cache=cg       |1.5936x   |kept               |
|--nvptx-sched4reg=true     |1.5933x   |removed (no effect)|
|--extensible-whole-program |1.5954x   |removed (no effect)|

`Without it` is the search-stage speedup after reverting only that flag.

With all kept flags: 1.5954x (search winner before simplification 1.5963x).

The final choice differs from this table: in the confirmation runs a configuration with fewer flags performed within the same tolerance, so the simpler one was recommended (see the confirmation section).

## Coverage and all trials

Trial states: {'duplicate': 73, 'passed': 42}.

`Search score` = speedup (baseline time / candidate time) on the `default` search shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured again on all `extended` shapes (including the unseen ones) in 2 fresh processes; only the best 3 configurations with different binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by identity.

### Ranked configurations

|#  |Non-default flags             |Result    |Search score|Confirmed|Origin  |
|---|------------------------------|----------|------------|---------|--------|
|58 |opt:inlinehint-threshold=5200 |Pass      |1.5963x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|66 |opt:inlinehint-threshold=5200 |Reuse #58 |1.5963x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|71 |opt:inlinehint-threshold=5200 |Reuse #58 |1.5963x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|81 |opt:inlinehint-threshold=5200 |Reuse #58 |1.5963x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|20 |opt:inlinehint-threshold=5200 |Pass      |1.5958x     |1.4336x  |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|22 |opt:inlinehint-threshold=5200 |Reuse #20 |1.5958x     |1.4336x  |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|25 |opt:inlinehint-threshold=5200 |Reuse #20 |1.5958x     |1.4336x  |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|63 |opt:inlinehint-threshold=5200 |Pass      |1.5954x     |1.4329x  |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|72 |opt:inlinehint-threshold=5200 |Reuse #63 |1.5954x     |1.4329x  |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|74 |opt:inlinehint-threshold=5200 |Reuse #63 |1.5954x     |1.4329x  |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|77 |opt:inlinehint-threshold=5200 |Reuse #63 |1.5954x     |1.4329x  |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|30 |opt:inlinehint-threshold=5200 |Pass      |1.5952x     |1.4328x  |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|2  |opt:inlinehint-threshold=5200 |Pass      |1.5950x     |         |warm    |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|16 |opt:inlinehint-threshold=5200 |Reuse #2  |1.5950x     |         |tpe     |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|10 |opt:inlinehint-threshold=5200 |Pass      |1.5936x     |         |tpe     |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|11 |opt:inlinehint-threshold=5200 |Reuse #10 |1.5936x     |         |tpe     |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|15 |opt:inlinehint-threshold=5200 |Reuse #10 |1.5936x     |         |tpe     |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|62 |opt:inlinehint-threshold=5200 |Pass      |1.5933x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|53 |opt:inlinehint-threshold=5200 |Pass      |1.5933x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|59 |opt:inlinehint-threshold=5200 |Reuse #53 |1.5933x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|65 |opt:inlinehint-threshold=5200 |Reuse #53 |1.5933x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|75 |opt:inlinehint-threshold=5200 |Reuse #53 |1.5933x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|51 |opt:inlinehint-threshold=5200 |Pass      |1.5927x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|54 |opt:inlinehint-threshold=5200 |Reuse #51 |1.5927x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|57 |opt:inlinehint-threshold=5200 |Reuse #51 |1.5927x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|26 |opt:inlinehint-threshold=5200 |Pass      |1.5922x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|34 |opt:inlinehint-threshold=5200 |Reuse #26 |1.5922x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|39 |opt:inlinehint-threshold=5200 |Reuse #26 |1.5922x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|49 |opt:inlinehint-threshold=5200 |Reuse #26 |1.5922x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|18 |opt:inlinehint-threshold=5200 |Pass      |1.5888x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|27 |opt:inlinehint-threshold=5200 |Reuse #18 |1.5888x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|33 |opt:inlinehint-threshold=5200 |Reuse #18 |1.5888x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|43 |opt:inlinehint-threshold=5200 |Reuse #18 |1.5888x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|36 |opt:inlinehint-threshold=5200 |Pass      |1.5874x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|31 |opt:inlinehint-threshold=5200 |Pass      |1.5800x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|40 |opt:inlinehint-threshold=5200 |Reuse #31 |1.5800x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|42 |opt:inlinehint-threshold=5200 |Reuse #31 |1.5800x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|45 |opt:inlinehint-threshold=5200 |Reuse #31 |1.5800x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|21 |opt:inlinehint-threshold=5200 |Pass      |1.5769x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|32 |opt:inlinehint-threshold=5200 |Reuse #21 |1.5769x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|35 |opt:inlinehint-threshold=5200 |Reuse #21 |1.5769x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|47 |opt:inlinehint-threshold=5200 |Reuse #21 |1.5769x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|68 |opt:inlinehint-threshold=5200 |Pass      |1.5752x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|60 |opt:inlinehint-threshold=5200 |Pass      |1.5747x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|61 |opt:inlinehint-threshold=5200 |Reuse #60 |1.5747x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|76 |opt:inlinehint-threshold=5200 |Reuse #60 |1.5747x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|80 |opt:inlinehint-threshold=5200 |Reuse #60 |1.5747x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|28 |opt:inlinehint-threshold=5200 |Pass      |1.5747x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|29 |opt:inlinehint-threshold=5200 |Reuse #28 |1.5747x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|44 |opt:inlinehint-threshold=5200 |Reuse #28 |1.5747x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|48 |opt:inlinehint-threshold=5200 |Reuse #28 |1.5747x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|50 |opt:inlinehint-threshold=5200 |Pass      |1.5739x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|64 |opt:inlinehint-threshold=5200 |Reuse #50 |1.5739x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|67 |opt:inlinehint-threshold=5200 |Reuse #50 |1.5739x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|78 |opt:inlinehint-threshold=5200 |Reuse #50 |1.5739x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|24 |opt:inlinehint-threshold=5200 |Pass      |1.5724x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|37 |opt:inlinehint-threshold=5200 |Reuse #24 |1.5724x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|41 |opt:inlinehint-threshold=5200 |Reuse #24 |1.5724x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|46 |opt:inlinehint-threshold=5200 |Reuse #24 |1.5724x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|19 |opt:inlinehint-threshold=5200 |Pass      |1.5717x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|23 |opt:inlinehint-threshold=5200 |Reuse #19 |1.5717x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|38 |opt:inlinehint-threshold=5200 |Reuse #19 |1.5717x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|56 |opt:inlinehint-threshold=5200 |Pass      |1.5709x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|70 |opt:inlinehint-threshold=5200 |Reuse #56 |1.5709x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|73 |opt:inlinehint-threshold=5200 |Reuse #56 |1.5709x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|79 |opt:inlinehint-threshold=5200 |Reuse #56 |1.5709x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|52 |opt:inlinehint-threshold=5200 |Pass      |1.5694x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|55 |opt:inlinehint-threshold=5200 |Reuse #52 |1.5694x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|69 |opt:inlinehint-threshold=5200 |Reuse #52 |1.5694x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|100|opt:inlinehint-threshold=1300 |Pass      |1.4981x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|85 |opt:inlinehint-threshold=1300 |Pass      |1.4938x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|91 |opt:inlinehint-threshold=1300 |Reuse #85 |1.4938x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|97 |opt:inlinehint-threshold=1300 |Reuse #85 |1.4938x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|107|opt:inlinehint-threshold=1300 |Reuse #85 |1.4938x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|89 |opt:inlinehint-threshold=1300 |Pass      |1.4911x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|98 |opt:inlinehint-threshold=1300 |Reuse #89 |1.4911x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|103|opt:inlinehint-threshold=1300 |Reuse #89 |1.4911x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|112|opt:inlinehint-threshold=1300 |Reuse #89 |1.4911x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|115|opt:inlinehint-threshold=5200 |Pass      |1.4904x     |         |ablation|
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|94 |opt:inlinehint-threshold=1300 |Pass      |1.4891x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|95 |opt:inlinehint-threshold=1300 |Pass      |1.4891x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|104|opt:inlinehint-threshold=1300 |Reuse #95 |1.4891x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|106|opt:inlinehint-threshold=1300 |Reuse #95 |1.4891x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|110|opt:inlinehint-threshold=1300 |Reuse #95 |1.4891x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|13 |opt:inlinehint-threshold=1300 |Pass      |1.4882x     |         |tpe     |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|82 |opt:inlinehint-threshold=1300 |Pass      |1.4859x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|86 |opt:inlinehint-threshold=1300 |Reuse #82 |1.4859x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|90 |opt:inlinehint-threshold=1300 |Reuse #82 |1.4859x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:force-store-cache=cg    |          |            |         |        |
|3  |opt:inlinehint-threshold=5200 |Pass      |1.4837x     |         |warm    |
|12 |opt:inlinehint-threshold=1300 |Pass      |1.4836x     |         |tpe     |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|92 |opt:inlinehint-threshold=1300 |Pass      |1.4825x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|93 |opt:inlinehint-threshold=1300 |Reuse #92 |1.4825x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|108|opt:inlinehint-threshold=1300 |Reuse #92 |1.4825x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|113|opt:inlinehint-threshold=1300 |Reuse #92 |1.4825x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|84 |opt:inlinehint-threshold=1300 |Pass      |1.4783x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|87 |opt:inlinehint-threshold=1300 |Reuse #84 |1.4783x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|102|opt:inlinehint-threshold=1300 |Reuse #84 |1.4783x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|83 |opt:inlinehint-threshold=1300 |Pass      |1.4764x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|96 |opt:inlinehint-threshold=1300 |Reuse #83 |1.4764x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|99 |opt:inlinehint-threshold=1300 |Reuse #83 |1.4764x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|109|opt:inlinehint-threshold=1300 |Reuse #83 |1.4764x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|88 |opt:inlinehint-threshold=1300 |Pass      |1.4758x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|101|opt:inlinehint-threshold=1300 |Reuse #88 |1.4758x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|105|opt:inlinehint-threshold=1300 |Reuse #88 |1.4758x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|   |ptxas:force-store-cache=cs    |          |            |         |        |
|111|opt:inlinehint-threshold=1300 |Reuse #88 |1.4758x     |         |refine  |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|   |llc:nvptx-sched4reg           |          |            |         |        |
|   |ptxas:def-store-cache=cs      |          |            |         |        |
|   |ptxas:extensible-whole-program|          |            |         |        |
|114|opt:inline-instr-cost=1       |Pass      |1.0021x     |         |ablation|
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|   |ptxas:def-store-cache=cg      |          |            |         |        |
|7  |opt:inline-instr-cost=1       |Pass      |1.0015x     |         |tpe     |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|1  |(defaults)                    |Reuse base|1.0000x     |         |baseline|
|5  |opt:inlinehint-threshold=5200 |Reuse base|1.0000x     |         |tpe     |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=32       |          |            |         |        |
|17 |opt:inlinehint-threshold=81   |Reuse base|1.0000x     |         |tpe     |
|   |opt:inline-instr-cost=1       |          |            |         |        |
|14 |opt:inlinehint-threshold=81   |Pass      |0.9997x     |         |tpe     |
|   |opt:slp-max-vf=16             |          |            |         |        |
|   |opt:slp-min-reg-size=512      |          |            |         |        |
|4  |opt:inline-instr-cost=20      |Pass      |0.9718x     |         |tpe     |
|9  |opt:inlinehint-threshold=81   |Pass      |0.9699x     |         |tpe     |
|   |opt:inline-instr-cost=20      |          |            |         |        |
|   |opt:slp-max-vf=1              |          |            |         |        |
|   |opt:slp-min-reg-size=2048     |          |            |         |        |
|6  |opt:inlinehint-threshold=81   |Pass      |0.9376x     |         |tpe     |
|   |opt:inline-instr-cost=80      |          |            |         |        |
|8  |opt:inlinehint-threshold=1300 |Reuse #6  |0.9376x     |         |tpe     |
|   |opt:inline-instr-cost=80      |          |            |         |        |

Flags use short names: `opt:inlinehint-threshold` = opt `--inlinehint-threshold`; `opt:inline-instr-cost` = opt `--inline-instr-cost`; `opt:slp-max-vf` = opt `--slp-max-vf`; `opt:slp-min-reg-size` = opt `--slp-min-reg-size`; `llc:nvptx-sched4reg` = llc `--nvptx-sched4reg`; `ptxas:def-store-cache` = ptxas `--def-store-cache`; `ptxas:extensible-whole-program` = ptxas `--extensible-whole-program`; `ptxas:force-store-cache` = ptxas `--force-store-cache`. A name without a value means `true`; options not listed are at their defaults. `#` is the knowledge-base measurement id.

`Origin` (how the configuration was chosen for measurement):

- `baseline`: the default build (compiler defaults).
- `warm`: warm start, measured before the search: configurations already expected to be good (ranking's best flag and pair, an earlier recommendation, results of similar kernels).
- `tpe`: proposed by the TPE search.
- `refine`: grid refinement: the best search results combined with each value of the cheap llc/ptxas options.
- `ablation`: a search winner with flags reverted one at a time, to check that each flag contributes.

### Suggested configuration: 14 shape benchmarks (confirmation run 1)

Shape columns: B = batch, Sq = query length, Sk = key/value length, H = heads, D = head dimension.

|B,Sq,Sk,H,D   |Causal|Baseline µs|Suggested µs|Speedup|Unseen|
|--------------|------|-----------|------------|-------|------|
|1,1,2048,8,64 |False |22.114     |12.979      |1.7038x|      |
|1,1,2048,8,64 |True  |21.981     |12.893      |1.6995x|      |
|4,1,4096,16,64|False |159.912    |110.515     |1.4418x|      |
|4,1,4096,16,64|True  |158.869    |109.915     |1.4445x|      |
|2,16,2048,8,64|False |37.326     |24.293      |1.5377x|      |
|2,16,2048,8,64|True  |47.211     |26.792      |1.7618x|      |
|1,1,8192,16,64|False |103.890    |73.200      |1.4197x|yes   |
|1,1,8192,16,64|True  |105.258    |73.646      |1.4291x|yes   |
|8,1,1024,8,64 |False |52.563     |36.686      |1.4327x|yes   |
|8,1,1024,8,64 |True  |54.413     |38.104      |1.4304x|yes   |
|2,4,512,8,64  |False |14.258     |11.706      |1.2155x|yes   |
|2,4,512,8,64  |True  |17.222     |13.386      |1.2881x|yes   |
|1,1,333,4,64  |False |13.730     |11.373      |1.2069x|yes   |
|1,1,333,4,64  |True  |13.816     |11.438      |1.2128x|yes   |

`Unseen` = yes: the search never measured this shape (see Workloads above).

Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which need not equal the ratio of the two separately computed medians.

## Stability tests

Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; a speedup above 1x means the second binary is faster. The best 3 configurations of the search with different binaries (after dropping flags that do not contribute) are confirmed here.

### Baseline: the default build against itself

The default build timed against an identical copy of itself on the `default` workloads: **1.0026x** (ideal 1.0000x). The deviation is timing noise and shows how small a difference can still be trusted; it is not an optimization.

### Suggested configuration against the baseline

Flags: `--inlinehint-threshold=5200` `--inline-instr-cost=1` `--nvptx-sched4reg=true`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.4341x            |-30.27%       |1.2069x    |1.3255x      |
|2     |1.4315x            |-30.14%       |1.1985x    |1.3237x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: it is within 0.5% of the suggested configuration but uses more flags, and the simpler configuration is preferred)

Flags: `--inlinehint-threshold=5200` `--inline-instr-cost=1` `--slp-min-reg-size=2048` `--def-store-cache=cg`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.4322x            |-30.18%       |1.2095x    |1.3313x      |
|2     |1.4336x            |-30.24%       |1.2049x    |1.3292x      |

Gate decision: **passed**.

### Alternative against the baseline (not chosen: it is within 0.5% of the suggested configuration but uses more flags, and the simpler configuration is preferred)

Flags: `--inlinehint-threshold=5200` `--inline-instr-cost=1` `--nvptx-sched4reg=true` `--def-store-cache=cg`. Compared with the default build in 2 fresh evaluator processes on the `extended` workloads (21 paired rounds each):

|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|
|------|-------------------|--------------|-----------|-------------|
|1     |1.4336x            |-30.24%       |1.2023x    |1.3224x      |
|2     |1.4336x            |-30.25%       |1.2105x    |1.3253x      |

Gate decision: **passed**.

The gate requires, in every repeat: geomean > 1.01x overall and on unseen shapes, no shape below 0.98x, and output/LSE error ≤ 2.0x the baseline's; when the evaluator reports kernel coverage, every kernel in the binary that this GPU can select must have run during validation. When candidates pass within 0.5%, the one with fewer flags is chosen. This is a screening rule, not a statistical significance test.

## Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |26      |63 of 229      |7             |4       |
|llc  |43   |43      |82 of 82       |6             |1       |
|ptxas|13   |13      |21 of 21       |9             |3       |

Screening budget 30.0 min (`screening.minutes`): 166 of 332 candidate values compiled in 28.9 min; 166 values of 82 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

## How the agent got here

- Measurements for this kernel version: 115 configurations (115 new this run, 12 answered from the knowledge base); 49 GPU evaluations; 22.5 min wall time.
- Stage cost split: opt 155.1s, llc 1.7s, ptxas 5.0s → searched opt:inlinehint-threshold, opt:inline-instr-cost, opt:slp-max-vf, opt:slp-min-reg-size with TPE, refined llc:nvptx-sched4reg, ptxas:def-store-cache, ptxas:extensible-whole-program, ptxas:force-store-cache by grid. Stage cache saved 299.8 min of compilation (49.1 min spent).
- Historical measurements adopted as priors: 0.
- Warm start `--inlinehint-threshold=5200` → passed 1.4837x; from best single flag in ranking (1.491x)
- Warm start `--inlinehint-threshold=5200` `--inline-instr-cost=1` → passed 1.5950x; from best pair in ranking (1.594x)

## Provenance and limits

- Kernel version (input IR + toolchain) fingerprint: `b1a2665a850ff41036de36b106dcb6938e546187f9f67dde4866dd275fea0b87`.
- Input IR SHA256: `14076f8d4488617129aa364392c2af29ad3962520a4450dd49d33e601f60fe46`.
- Baseline cubin SHA256: `a3eb39929e0b44f51324d5a505431102845050c903d8ce91cbce45d42202f5ea`.
- Suggested cubin SHA256: `467f2f8d2ce639c1ce7c5029aac8a17ca50cb0f05a42e3e66e86ec501ae5137b`.
- Tools: opt: Ubuntu LLVM version 18.1.3; llc: Ubuntu LLVM version 18.1.3; ptxas: ptxas: NVIDIA (R) Ptx optimizing assembler.
- Optuna: `4.5.0`. Evaluator fingerprint `bb6bd059136351ae`; raw measurements are in the evaluator JSON files under `runs/`.
- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.
- Report generation reads existing results and performs no compilation or GPU benchmarking.
