# Option discovery: flash_fwd_hdim128_bf16_sm80

Pipeline: discover → screen → rank → search ([discovery.yaml](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/discovery.yaml)). Updated 2026-10-28 12:23:43.

## Summary

|Stage|Listed|Match filters|Options|Values|Changed binary|Unsafe|
|-----|------|-------------|-------|------|--------------|------|
|opt  |2310  |117          |112    |241   |28            |1     |
|llc  |2153  |59           |58     |106   |7             |0     |
|ptxas|13    |13           |13     |21    |15            |0     |

`Listed`: options the tool exposes; `Options`: options kept after the include/exclude filters that have candidate values; `Values`: candidate values (default omitted); `Changed binary` / `Unsafe`: values.

### Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |112  |93      |203 of 241     |16            |7       |
|llc  |58   |58      |106 of 106     |5             |1       |
|ptxas|13   |13      |21 of 21       |8             |2       |

Screening budget 30.0 min (`screening.minutes`): 330 of 368 candidate values compiled in 29.5 min; 38 values of 20 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

Screening: 330 compiles for 368 candidates (29.5 min, one candidate per compile, compile timeout 300 s; baseline cubin `97240bd1e51a`).

## Ranking on the GPU

`Alone`: each candidate that changed the binary, measured alone against the default build (full validation + paired timing on the search workloads).
`On best`: every safe value of those options added to the best single flag `--inline-threshold=14400` (1.1529x alone), as speedup relative to that flag alone; `same` = the binary did not change. An option's score is the larger of the two.

|Flag                            |Stage|Alone       |On best    |Selected|
|--------------------------------|-----|------------|-----------|--------|
|--inline-threshold=14400        |opt  |1.1529x     |(best flag)|yes     |
|--inline-threshold=57600        |opt  |1.1529x     |-          |yes     |
|--inlinehint-threshold=20800    |opt  |1.1529x     |same       |yes     |
|--inlinehint-threshold=83200    |opt  |1.1529x     |same       |yes     |
|--inlinehint-threshold=5200     |opt  |1.1519x     |same       |yes     |
|--inline-threshold=3600         |opt  |1.1492x     |-          |yes     |
|--slp-max-vf=1                  |opt  |1.0248x     |1.0354x    |yes     |
|--slp-min-reg-size=512          |opt  |1.0248x     |1.0354x    |yes     |
|--slp-min-reg-size=2048         |opt  |1.0248x     |1.0354x    |yes     |
|--slp-threshold=16              |opt  |1.0248x     |1.0354x    |yes     |
|--vectorize-slp=false           |opt  |1.0248x     |1.0354x    |yes     |
|--slp-max-reg-size=512          |opt  |1.0041x     |1.0055x    |yes     |
|--slp-max-reg-size=2048         |opt  |1.0041x     |1.0055x    |yes     |
|--disable-lsr=true              |llc  |0.9990x     |1.0040x    |yes     |
|--def-load-cache=cs             |ptxas|1.0020x     |0.9927x    |yes     |
|--force-load-cache=cs           |ptxas|1.0020x     |0.9927x    |yes     |
|--preserve-relocs               |ptxas|1.0013x     |0.9956x    |        |
|--pragma-unroll-threshold=65536 |opt  |1.0012x     |0.9983x    |        |
|--pragma-unroll-threshold=262144|opt  |1.0012x     |0.9983x    |        |
|--disable-optimizer-constants   |ptxas|1.0012x     |0.9976x    |        |
|--def-store-cache=cg            |ptxas|1.0011x     |0.9995x    |        |
|--force-store-cache=cg          |ptxas|1.0011x     |0.9995x    |        |
|--unroll-full-max-count=1       |opt  |1.0001x     |0.9966x    |        |
|--def-store-cache=cs            |ptxas|0.9993x     |1.0001x    |        |
|--force-store-cache=cs          |ptxas|0.9993x     |1.0001x    |        |
|--lsr-exp-narrow=true           |llc  |0.9993x     |0.9949x    |        |
|--enable-gvn-sink=true          |opt  |0.9973x     |0.9992x    |        |
|--instcombine-code-sinking=false|opt  |0.9987x     |0.9934x    |        |
|--pre-RA-sched=list-ilp         |llc  |0.9977x     |0.9867x    |        |
|--inline-instr-cost=80          |opt  |0.9974x     |0.8674x    |        |
|--pre-RA-sched=list-hybrid      |llc  |0.9974x     |0.9860x    |        |
|--unroll-force-peel-count=1     |opt  |0.9932x     |0.9970x    |        |
|--slp-min-tree-size=12          |opt  |0.9958x     |0.9970x    |        |
|--slp-min-tree-size=48          |opt  |0.9958x     |0.9970x    |        |
|--inline-instr-cost=20          |opt  |no effect   |0.9968x    |        |
|--def-load-cache=cg             |ptxas|0.9650x     |0.9966x    |yes     |
|--force-load-cache=cg           |ptxas|0.9650x     |0.9966x    |yes     |
|--nvptx-sched4reg=true          |llc  |0.9965x     |0.9858x    |        |
|--pre-RA-sched=list-burr        |llc  |0.9965x     |0.9858x    |        |
|--slp-threshold=1               |opt  |0.9945x     |0.9956x    |yes     |
|--extensible-whole-program      |ptxas|0.9237x     |0.9943x    |        |
|--maxrregcount=232              |ptxas|0.9828x     |0.9812x    |        |
|--disable-nvptx-load-store-     |llc  |0.9620x     |0.9616x    |        |
|vectorizer=true                 |     |            |           |        |
|--maxrregcount=200              |ptxas|0.9368x     |0.9317x    |        |
|--unroll-force-peel-count=16    |opt  |0.8910x     |0.7728x    |        |
|--maxrregcount=168              |ptxas|0.7458x     |0.7729x    |        |
|--maxrregcount=128              |ptxas|0.5161x     |0.5133x    |        |
|--unroll-count=16               |opt  |0.2512x     |0.2463x    |        |
|--pragma-unroll-threshold=4096  |opt  |wrong result|-          |        |
|--unroll-count=1                |opt  |wrong result|-          |        |
|--unroll-peel-count=1           |opt  |wrong result|-          |        |
|--inlinehint-threshold=81       |opt  |no effect   |same       |yes     |
|--inlinehint-threshold=1300     |opt  |no effect   |same       |yes     |
|--inline-instr-cost=1           |opt  |no effect   |same       |        |
|--slp-max-reg-size=32           |opt  |no effect   |same       |yes     |
|--slp-max-vf=16                 |opt  |no effect   |same       |yes     |
|--slp-min-reg-size=32           |opt  |no effect   |same       |yes     |
|--slp-min-tree-size=1           |opt  |no effect   |same       |        |
|--unroll-full-max-count=16      |opt  |no effect   |same       |        |
|--pre-RA-sched=source           |llc  |no effect   |same       |        |

Selected for the search (up to 10 options whose best score is ≥ 0.99x): `opt:inline-threshold`, `opt:inlinehint-threshold`, `opt:slp-max-vf`, `opt:slp-min-reg-size`, `opt:slp-threshold`, `opt:vectorize-slp`, `opt:slp-max-reg-size`, `llc:disable-lsr`, `ptxas:def-load-cache`, `ptxas:force-load-cache`. The search tries every candidate value of a selected option, except unsafe or wrong-result values, because a value can matter only in combination.

## Unsafe candidates (compile failure or timeout)

- `--unroll-peel-count=16` (opt): opt: timeout: exceeded 300s

## No effect on this file

134 options produced a bit-identical cubin for every value tried: `llc disable-sched-critical-path`, `llc disable-sched-cycles`, `llc disable-sched-hazard`, `llc disable-sched-height`, `llc disable-sched-live-uses`, `llc disable-sched-physreg-join`, `llc disable-sched-reg-pressure`, `llc disable-sched-stalls`, `llc disable-sched-vrcycle`, `llc early-ifcvt-limit`, `llc enable-misched`, `llc enable-post-misched`, `llc enable-subreg-liveness`, `llc enable-tail-merge`, `llc lsr-complexity-limit`, `llc lsr-drop-scaled-reg-for-vscale`, `llc lsr-drop-solution`, `llc lsr-enable-vscale-immediates`, `llc lsr-insns-cost`, `llc lsr-preferred-addressing-mode`, `llc lsr-setupcost-depth-limit`, `llc lsr-term-fold`, `llc machine-sink-bfi`, `llc machine-sink-cycle-limit`, `llc machine-sink-load-blocks-threshold`, `llc machine-sink-load-instrs-threshold`, `llc machine-sink-split`, `llc misched`, `llc misched-bottomup`, `llc misched-cluster`, `llc misched-cyclicpath`, `llc misched-dcpl`, `llc misched-fusion`, `llc misched-limit`, `llc misched-postra`, `llc misched-postra-direction`, `llc misched-regpressure`, `llc misched-resource-cutoff`, `llc misched-topdown`, `llc regalloc`, `llc regalloc-enable-advisor`, `llc regalloc-enable-priority-advisor`, `llc regalloc-eviction-max-interference-cutoff`, `llc tail-dup-indirect-size`, `llc tail-dup-placement`, `llc tail-dup-placement-aggressive-threshold`, `llc tail-dup-placement-penalty`, `llc tail-dup-placement-threshold`, `llc tail-dup-pred-size`, `llc tail-dup-size`, `llc tail-dup-succ-size`, `llc tail-merge-size`, `llc tail-merge-threshold`, `opt enable-dfa-jump-thread`, `opt enable-gvn-hoist`, `opt enable-loop-distribute`, `opt enable-loop-flatten`, `opt enable-loop-versioning-licm`, `opt enable-loopinterchange`, `opt enable-unroll-and-jam`, `opt extra-vectorizer-passes`, `opt force-vector-interleave`, `opt force-vector-width`, `opt gvn-add-phi-translation`, `opt gvn-hoist-max-bbs`, `opt gvn-hoist-max-chain-length`, `opt gvn-hoist-max-depth`, `opt gvn-max-block-speculations`, `opt gvn-max-num-deps`, `opt gvn-max-num-insns`, `opt gvn-max-num-visited-insts`, `opt inline-call-penalty`, `opt inline-call-penalty-sm-change`, `opt inline-caller-superset-nobuiltin`, `opt inline-cold-callsite-threshold`, `opt inline-cost-full`, `opt inline-deferral`, `opt inline-deferral-scale`, `opt inline-enable-cost-benefit-analysis`, `opt inline-memaccess-cost`, `opt inline-priority-mode`, `opt inline-savings-multiplier`, `opt inline-savings-profitable-multiplier`, `opt inline-size-allowance`, `opt inline-synthetic-count`, `opt instcombine-guard-widening-window`, `opt instcombine-lower-dbg-declare`, `opt instcombine-max-copied-from-constant-users`, `opt licm-control-flow-hoisting`, `opt licm-force-thread-model-single`, `opt licm-max-num-uses-traversed`, `opt licm-mssa-max-acc-promotion`, `opt licm-mssa-optimization-cap`, `opt licm-versioning-max-depth-threshold`, `opt pragma-unroll-and-jam-threshold`, `opt slp-max-look-ahead-depth`, `opt slp-max-root-look-ahead-depth`, `opt slp-max-stride`, `opt slp-min-strided-loads`, `opt slp-optimize-identity-hor-reduction-ops`, `opt slp-recursion-max-depth`, `opt slp-revec`, `opt slp-schedule-budget`, `opt slp-vectorize-hor`, `opt slp-vectorize-hor-store`, `opt slp-vectorize-non-power-of-2`, `opt unroll-allow-loop-nests-peeling`, `opt unroll-allow-partial`, `opt unroll-allow-peeling`, `opt unroll-allow-remainder`, `opt unroll-and-jam-count`, `opt unroll-and-jam-threshold`, `opt unroll-max-count`, `opt unroll-max-iteration-count-to-analyze`, `opt unroll-max-percent-threshold-boost`, `opt unroll-max-upperbound`, `opt unroll-optsize-threshold`, `opt unroll-partial-threshold`, `opt unroll-peel-max-count`, `opt unroll-remainder`, `opt unroll-revisit-child-loops`, `opt unroll-threshold`, `opt unroll-threshold-aggressive`, `opt unroll-threshold-default`, `opt vectorize-loops`, `opt vectorize-memory-check-threshold`, `opt vectorize-num-stores-pred`, `opt vectorize-scev-check-threshold`, `opt vectorize-use-legacy-cost-model`, `ptxas allow-expensive-optimizations`, `ptxas dont-merge-basicblocks`, `ptxas position-independent-code`, `ptxas register-usage-level`, `ptxas return-at-end`.

## Not screened (time budget)

20 lower-priority options (some or all values) did not fit in the 30.0-min screening budget; rerun with a larger `--screen-minutes` and `--redo screen` to include them (compiles already done come from the cache): `opt instcombine-max-num-phis`, `opt instcombine-max-sink-users`, `opt instcombine-maxarray-size`, `opt instcombine-negator-enabled`, `opt jump-threading-across-loop-headers`, `opt jump-threading-implication-search-threshold`, `opt jump-threading-phi-threshold`, `opt jump-threading-threshold`, `opt simplifycfg-branch-fold-common-dest-vector-multiplier`, `opt simplifycfg-branch-fold-threshold`, `opt simplifycfg-hoist-common`, `opt simplifycfg-hoist-common-skip-limit`, `opt simplifycfg-hoist-cond-stores`, `opt simplifycfg-max-small-block-size`, `opt simplifycfg-merge-compatible-invokes`, `opt simplifycfg-merge-cond-stores`, `opt simplifycfg-merge-cond-stores-aggressively`, `opt simplifycfg-require-and-preserve-domtree`, `opt simplifycfg-sink-common`, `opt sroa-skip-mem2reg`.

## Search result

Recommendation: **validated**, 1.2956x confirmed. Added flags: `opt --inline-threshold=3600 --vectorize-slp=false; llc --disable-lsr=true`.

Full report (same format as autotuner): [RECOMMENDATION.md](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/LLVM19_kernel_results/results/llvm19-agent-tuned-large/flash_fwd_hdim128_bf16_sm80/search/reports/flash_fwd_hdim128_bf16_sm80/9feef2711433/RECOMMENDATION.md).

## Comparison with nvcc

nvcc -O3, -std=c++17, -U__CUDA_NO_HALF_OPERATORS__, -U__CUDA_NO_HALF_CONVERSIONS__, -U__CUDA_NO_HALF2_OPERATORS__, -U__CUDA_NO_BFLOAT16_CONVERSIONS__, --expt-relaxed-constexpr, --expt-extended-lambda, --use_fast_math, `-arch=sm_86` (FlashAttention's setup.py flags; same -D macros as the clang build); compiled in 29 s. Direct paired timing on the confirmation shapes with full validation, 2 fresh processes each.

|Comparison              |Speedup    |Unseen shapes|
|------------------------|-----------|-------------|
|nvcc vs LLVM -O3 default|1.3099x    |1.3609x      |
|tuned LLVM vs nvcc      |**0.9897x**|0.9902x      |
