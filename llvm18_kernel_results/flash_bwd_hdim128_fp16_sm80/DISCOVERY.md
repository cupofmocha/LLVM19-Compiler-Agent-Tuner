# Option discovery: flash_bwd_hdim128_fp16_sm80

Pipeline: discover → screen → rank → search ([discovery.yaml](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/discovery.yaml)). Updated 2026-10-26 11:12:18.

## Summary

|Stage|Listed|Match filters|Options|Values|Changed binary|Unsafe|
|-----|------|-------------|-------|------|--------------|------|
|opt  |2209  |112          |108    |229   |21            |0     |
|llc  |2183  |49           |43     |82    |9             |0     |
|ptxas|13    |13           |13     |21    |16            |0     |

`Listed`: options the tool exposes; `Options`: options kept after the include/exclude filters that have candidate values; `Values`: candidate values (default omitted); `Changed binary` / `Unsafe`: values.

### Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |51      |111 of 229     |13            |3       |
|llc  |43   |43      |82 of 82       |8             |0       |
|ptxas|13   |13      |21 of 21       |9             |5       |

Screening budget 90.0 min (`screening.minutes`): 214 of 332 candidate values compiled in 88.5 min; 118 values of 58 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

Screening: 214 compiles for 332 candidates (88.5 min, one candidate per compile, compile timeout 849 s; baseline cubin `7f9b60b96ad8`).

## Ranking on the GPU

`Alone`: each candidate that changed the binary, measured alone against the default build (full validation + paired timing on the search workloads).
`On best`: every safe value of those options added to the best single flag `--inline-threshold=3600` (2.2049x alone), as speedup relative to that flag alone; `same` = the binary did not change. An option's score is the larger of the two.

|Flag                           |Stage|Alone       |On best    |Selected|
|-------------------------------|-----|------------|-----------|--------|
|--inline-threshold=3600        |opt  |2.2049x     |(best flag)|yes     |
|--inlinehint-threshold=5200    |opt  |2.2049x     |same       |yes     |
|--inline-instr-cost=1          |opt  |1.6695x     |same       |yes     |
|--preserve-relocs              |ptxas|1.0032x     |1.0084x    |yes     |
|--def-load-cache=cs            |ptxas|1.0083x     |1.0041x    |yes     |
|--force-load-cache=cs          |ptxas|1.0083x     |1.0041x    |yes     |
|--def-store-cache=cs           |ptxas|1.0069x     |1.0078x    |yes     |
|--force-store-cache=cs         |ptxas|1.0069x     |1.0078x    |yes     |
|--slp-max-vf=1                 |opt  |1.0060x     |0.9820x    |        |
|--slp-min-reg-size=2048        |opt  |1.0060x     |0.9820x    |        |
|--slp-threshold=16             |opt  |1.0060x     |0.9820x    |        |
|--vectorize-slp=false          |opt  |1.0060x     |0.9820x    |        |
|--slp-min-reg-size=512         |opt  |1.0054x     |1.0016x    |        |
|--def-store-cache=cg           |ptxas|0.9997x     |1.0053x    |yes     |
|--force-store-cache=cg         |ptxas|0.9997x     |1.0053x    |yes     |
|--extra-vectorizer-passes=true |opt  |1.0047x     |same       |        |
|--nvptx-sched4reg=true         |llc  |1.0040x     |0.9850x    |        |
|--lsr-exp-narrow=true          |llc  |1.0009x     |1.0030x    |        |
|--disable-optimizer-constants  |ptxas|0.9994x     |1.0024x    |        |
|--def-load-cache=cg            |ptxas|0.9974x     |1.0020x    |yes     |
|--force-load-cache=cg          |ptxas|0.9974x     |1.0020x    |yes     |
|--disable-lsr=true             |llc  |1.0018x     |0.9978x    |        |
|--slp-max-reg-size=512         |opt  |1.0008x     |0.9995x    |        |
|--slp-max-reg-size=2048        |opt  |1.0008x     |0.9995x    |        |
|--lsr-setupcost-depth-limit=1  |llc  |1.0002x     |1.0007x    |        |
|--extensible-whole-program     |ptxas|1.0006x     |0.9966x    |        |
|--slp-threshold=1              |opt  |1.0005x     |0.9873x    |        |
|--tail-dup-size=32             |llc  |1.0003x     |0.9983x    |        |
|--slp-min-tree-size=12         |opt  |1.0001x     |0.9847x    |        |
|--slp-min-tree-size=48         |opt  |1.0001x     |0.9847x    |        |
|--lsr-complexity-limit=262140  |llc  |0.9996x     |1.0001x    |        |
|--lsr-complexity-limit=1048560 |llc  |0.9996x     |1.0001x    |        |
|--inline-memaccess-cost=16     |opt  |0.8315x     |1.0001x    |        |
|--register-usage-level=10      |ptxas|0.9997x     |0.9986x    |        |
|--lsr-preferred-addressing-    |llc  |0.9987x     |0.9959x    |        |
|mode=postindexed               |     |            |           |        |
|--tail-dup-size=8              |llc  |no effect   |0.9983x    |        |
|--disable-nvptx-load-store-    |llc  |0.9946x     |0.9795x    |        |
|vectorizer=true                |     |            |           |        |
|--unroll-force-peel-count=1    |opt  |0.9691x     |0.9842x    |        |
|--maxrregcount=232             |ptxas|0.9574x     |0.9049x    |        |
|--unroll-force-peel-count=16   |opt  |0.8521x     |0.4232x    |        |
|--maxrregcount=200             |ptxas|0.8406x     |0.7937x    |        |
|--inline-instr-cost=20         |opt  |0.8054x     |0.4535x    |yes     |
|--inline-instr-cost=80         |opt  |0.7883x     |0.3771x    |yes     |
|--maxrregcount=168             |ptxas|0.7463x     |0.6379x    |        |
|--maxrregcount=128             |ptxas|0.6560x     |0.4953x    |        |
|--unroll-count=16              |opt  |0.5456x     |0.4455x    |        |
|--unroll-count=1               |opt  |wrong result|-          |        |
|--inlinehint-threshold=81      |opt  |no effect   |same       |yes     |
|--inlinehint-threshold=1300    |opt  |no effect   |same       |yes     |
|--inline-memaccess-cost=1      |opt  |no effect   |same       |        |
|--slp-max-reg-size=32          |opt  |no effect   |same       |        |
|--slp-max-vf=16                |opt  |no effect   |same       |        |
|--slp-min-reg-size=32          |opt  |no effect   |same       |        |
|--slp-min-tree-size=1          |opt  |no effect   |same       |        |
|--tail-dup-size=1              |llc  |no effect   |same       |        |
|--lsr-complexity-limit=16383   |llc  |no effect   |same       |        |
|--lsr-preferred-addressing-    |llc  |no effect   |same       |        |
|mode=preindexed                |     |            |           |        |
|--lsr-setupcost-depth-limit=28 |llc  |no effect   |same       |        |
|--lsr-setupcost-depth-limit=112|llc  |no effect   |same       |        |
|--register-usage-level=0       |ptxas|no effect   |same       |        |

Selected for the search (up to 8 options whose best score is ≥ 0.99x): `opt:inline-threshold`, `opt:inlinehint-threshold`, `opt:inline-instr-cost`, `ptxas:preserve-relocs`, `ptxas:def-load-cache`, `ptxas:force-load-cache`, `ptxas:def-store-cache`, `ptxas:force-store-cache`. The search tries every candidate value of a selected option, except unsafe or wrong-result values, because a value can matter only in combination.

## No effect on this file

76 options produced a bit-identical cubin for every value tried: `llc early-ifcvt-limit`, `llc enable-misched`, `llc enable-post-misched`, `llc enable-subreg-liveness`, `llc enable-tail-merge`, `llc lsr-drop-solution`, `llc lsr-insns-cost`, `llc lsr-term-fold`, `llc machine-sink-bfi`, `llc machine-sink-cycle-limit`, `llc machine-sink-load-blocks-threshold`, `llc machine-sink-load-instrs-threshold`, `llc machine-sink-split`, `llc misched`, `llc misched-bottomup`, `llc misched-cluster`, `llc misched-cyclicpath`, `llc misched-dcpl`, `llc misched-fusion`, `llc misched-limit`, `llc misched-postra`, `llc misched-regpressure`, `llc misched-resource-cutoff`, `llc misched-topdown`, `llc regalloc`, `llc regalloc-enable-advisor`, `llc regalloc-enable-priority-advisor`, `llc regalloc-eviction-max-interference-cutoff`, `llc tail-dup-indirect-size`, `llc tail-dup-placement`, `llc tail-dup-placement-aggressive-threshold`, `llc tail-dup-placement-penalty`, `llc tail-dup-placement-threshold`, `llc tail-merge-size`, `llc tail-merge-threshold`, `opt force-vector-interleave`, `opt force-vector-width`, `opt inline-call-penalty`, `opt inline-call-penalty-sm-change`, `opt inline-caller-superset-nobuiltin`, `opt inline-cold-callsite-threshold`, `opt inline-cost-full`, `opt inline-deferral`, `opt inline-deferral-scale`, `opt inline-enable-cost-benefit-analysis`, `opt inline-priority-mode`, `opt inline-savings-multiplier`, `opt inline-savings-profitable-multiplier`, `opt inline-size-allowance`, `opt inline-synthetic-count`, `opt pragma-unroll-and-jam-threshold`, `opt pragma-unroll-threshold`, `opt slp-max-look-ahead-depth`, `opt slp-max-root-look-ahead-depth`, `opt slp-optimize-identity-hor-reduction-ops`, `opt slp-recursion-max-depth`, `opt slp-schedule-budget`, `opt slp-vectorize-hor`, `opt slp-vectorize-hor-store`, `opt unroll-allow-loop-nests-peeling`, `opt unroll-allow-partial`, `opt unroll-allow-peeling`, `opt unroll-allow-remainder`, `opt unroll-and-jam-count`, `opt unroll-and-jam-threshold`, `opt unroll-full-max-count`, `opt unroll-max-count`, `opt unroll-max-iteration-count-to-analyze`, `opt vectorize-loops`, `opt vectorize-memory-check-threshold`, `opt vectorize-num-stores-pred`, `opt vectorize-scev-check-threshold`, `ptxas allow-expensive-optimizations`, `ptxas dont-merge-basicblocks`, `ptxas position-independent-code`, `ptxas return-at-end`.

## Not screened (time budget)

58 lower-priority options (some or all values) did not fit in the 90.0-min screening budget; rerun with a larger `--screen-minutes` and `--redo screen` to include them (compiles already done come from the cache): `opt unroll-max-percent-threshold-boost`, `opt unroll-max-upperbound`, `opt unroll-optsize-threshold`, `opt unroll-partial-threshold`, `opt unroll-peel-count`, `opt unroll-peel-max-count`, `opt unroll-remainder`, `opt unroll-revisit-child-loops`, `opt unroll-threshold`, `opt unroll-threshold-aggressive`, `opt unroll-threshold-default`, `opt enable-dfa-jump-thread`, `opt enable-gvn-hoist`, `opt enable-gvn-sink`, `opt enable-loop-distribute`, `opt enable-loop-flatten`, `opt enable-loop-versioning-licm`, `opt enable-loopinterchange`, `opt enable-unroll-and-jam`, `opt licm-control-flow-hoisting`, `opt licm-force-thread-model-single`, `opt licm-max-num-uses-traversed`, `opt licm-mssa-max-acc-promotion`, `opt licm-mssa-optimization-cap`, `opt licm-versioning-max-depth-threshold`, `opt gvn-add-phi-translation`, `opt gvn-hoist-max-bbs`, `opt gvn-hoist-max-chain-length`, `opt gvn-hoist-max-depth`, `opt gvn-max-block-speculations`, `opt gvn-max-num-deps`, `opt gvn-max-num-insns`, `opt gvn-max-num-visited-insts`, `opt instcombine-code-sinking`, `opt instcombine-guard-widening-window`, `opt instcombine-lower-dbg-declare`, `opt instcombine-max-copied-from-constant-users`, `opt instcombine-max-num-phis`, `opt instcombine-max-sink-users`, `opt instcombine-maxarray-size`, `opt instcombine-negator-enabled`, `opt jump-threading-across-loop-headers`, `opt jump-threading-implication-search-threshold`, `opt jump-threading-phi-threshold`, `opt jump-threading-threshold`, `opt simplifycfg-branch-fold-common-dest-vector-multiplier`, `opt simplifycfg-branch-fold-threshold`, `opt simplifycfg-hoist-common`, `opt simplifycfg-hoist-common-skip-limit`, `opt simplifycfg-hoist-cond-stores`, `opt simplifycfg-max-small-block-size`, `opt simplifycfg-merge-compatible-invokes`, `opt simplifycfg-merge-cond-stores`, `opt simplifycfg-merge-cond-stores-aggressively`, `opt simplifycfg-require-and-preserve-domtree`, `opt simplifycfg-sink-common`, `opt sroa-skip-mem2reg`, `opt sroa-strict-inbounds`.

## Search result

Recommendation: **validated**, 2.1481x confirmed. Added flags: `opt --inline-threshold=3600; ptxas --def-store-cache=cs --preserve-relocs`.

Full report (same format as autotuner): [RECOMMENDATION.md](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/llvm18_kernel_results/flash_bwd_hdim128_fp16_sm80/search/reports/flash_bwd_hdim128_fp16_sm80/8f463e0401e5/RECOMMENDATION.md).

## Comparison with nvcc

nvcc -O3, -std=c++17, -U__CUDA_NO_HALF_OPERATORS__, -U__CUDA_NO_HALF_CONVERSIONS__, -U__CUDA_NO_HALF2_OPERATORS__, -U__CUDA_NO_BFLOAT16_CONVERSIONS__, --expt-relaxed-constexpr, --expt-extended-lambda, --use_fast_math, `-arch=sm_86` (FlashAttention's setup.py flags; same -D macros as the clang build); compiled in 36 s. Direct paired timing on the confirmation shapes with full validation, 2 fresh processes each.

|Comparison               |Speedup    |Unseen shapes|
|-------------------------|-----------|-------------|
|nvcc vs clang -O3 default|2.2692x    |2.2270x      |
|tuned clang vs nvcc      |**0.9419x**|0.9417x      |
