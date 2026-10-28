# Option discovery: flash_bwd_hdim64_fp16_sm80

Pipeline: discover → screen → rank → search ([discovery.yaml](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/discovery.yaml)). Updated 2026-10-27 04:04:49.

## Summary

|Stage|Listed|Match filters|Options|Values|Changed binary|Unsafe|
|-----|------|-------------|-------|------|--------------|------|
|opt  |2209  |112          |108    |233   |27            |1     |
|llc  |2183  |61           |55     |99    |12            |0     |
|ptxas|13    |13           |13     |21    |16            |0     |

`Listed`: options the tool exposes; `Options`: options kept after the include/exclude filters that have candidate values; `Values`: candidate values (default omitted); `Changed binary` / `Unsafe`: values.

### Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |55      |126 of 233     |14            |7       |
|llc  |55   |55      |99 of 99       |9             |3       |
|ptxas|13   |13      |21 of 21       |9             |0       |

Screening budget 90.0 min (`screening.minutes`): 246 of 353 candidate values compiled in 96.9 min; 107 values of 53 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

Screening: 246 compiles for 353 candidates (96.9 min, one candidate per compile, compile timeout 733 s; baseline cubin `26732e88be75`).

## Ranking on the GPU

`Alone`: each candidate that changed the binary, measured alone against the default build (full validation + paired timing on the search workloads).
`On best`: every safe value of those options added to the best single flag `--inline-threshold=3600` (1.5547x alone), as speedup relative to that flag alone; `same` = the binary did not change. An option's score is the larger of the two.

|Flag                           |Stage|Alone       |On best    |Selected|
|-------------------------------|-----|------------|-----------|--------|
|--inline-threshold=3600        |opt  |1.5547x     |(best flag)|yes     |
|--inline-threshold=14400       |opt  |1.5547x     |-          |yes     |
|--inline-threshold=57600       |opt  |1.5547x     |-          |yes     |
|--inlinehint-threshold=5200    |opt  |1.5547x     |same       |yes     |
|--inlinehint-threshold=20800   |opt  |1.5547x     |same       |yes     |
|--inlinehint-threshold=83200   |opt  |1.5547x     |same       |yes     |
|--inline-instr-cost=1          |opt  |1.1422x     |same       |yes     |
|--slp-min-reg-size=512         |opt  |1.0561x     |1.0984x    |yes     |
|--slp-max-vf=1                 |opt  |1.0503x     |1.0534x    |yes     |
|--slp-min-reg-size=2048        |opt  |1.0503x     |1.0534x    |yes     |
|--slp-threshold=16             |opt  |1.0503x     |1.0534x    |yes     |
|--vectorize-slp=false          |opt  |1.0503x     |1.0534x    |yes     |
|--disable-nvptx-load-store-    |llc  |1.0189x     |1.0320x    |yes     |
|vectorizer=true                |     |            |           |        |
|--nvptx-sched4reg=true         |llc  |1.0041x     |0.9918x    |yes     |
|--pre-RA-sched=list-burr       |llc  |1.0041x     |0.9918x    |yes     |
|--pre-RA-sched=list-hybrid     |llc  |1.0041x     |0.9937x    |yes     |
|--pre-RA-sched=list-ilp        |llc  |1.0040x     |0.9858x    |yes     |
|--extensible-whole-program     |ptxas|0.9994x     |1.0027x    |        |
|--def-load-cache=cg            |ptxas|0.9944x     |1.0023x    |        |
|--force-load-cache=cg          |ptxas|0.9944x     |1.0023x    |        |
|--extra-vectorizer-passes=true |opt  |1.0021x     |same       |        |
|--register-usage-level=10      |ptxas|0.9982x     |1.0020x    |        |
|--def-load-cache=cs            |ptxas|0.9989x     |1.0017x    |        |
|--force-load-cache=cs          |ptxas|0.9989x     |1.0017x    |        |
|--def-store-cache=cs           |ptxas|1.0012x     |1.0005x    |        |
|--force-store-cache=cs         |ptxas|1.0012x     |1.0005x    |        |
|--inline-memaccess-cost=16     |opt  |0.9993x     |1.0010x    |        |
|--preserve-relocs              |ptxas|0.9948x     |1.0010x    |        |
|--slp-max-reg-size=512         |opt  |0.9996x     |0.9939x    |        |
|--slp-max-reg-size=2048        |opt  |0.9996x     |0.9939x    |        |
|--disable-lsr=true             |llc  |0.9973x     |0.9992x    |        |
|--def-store-cache=cg           |ptxas|0.9990x     |0.9945x    |        |
|--force-store-cache=cg         |ptxas|0.9990x     |0.9945x    |        |
|--disable-optimizer-constants  |ptxas|0.9988x     |0.9885x    |        |
|--lsr-setupcost-depth-limit=1  |llc  |0.9966x     |0.9987x    |        |
|--lsr-complexity-limit=262140  |llc  |0.9986x     |0.9979x    |        |
|--lsr-complexity-limit=1048560 |llc  |0.9986x     |0.9979x    |        |
|--lsr-preferred-addressing-    |llc  |0.9986x     |0.9979x    |        |
|mode=postindexed               |     |            |           |        |
|--inlinehint-threshold=81      |opt  |0.9981x     |same       |yes     |
|--tail-dup-size=32             |llc  |0.9980x     |0.9975x    |        |
|--lsr-exp-narrow=true          |llc  |0.9978x     |0.9976x    |        |
|--tail-dup-size=8              |llc  |no effect   |0.9975x    |        |
|--slp-min-tree-size=12         |opt  |0.9938x     |0.9561x    |        |
|--slp-min-tree-size=48         |opt  |0.9938x     |0.9561x    |        |
|--slp-threshold=1              |opt  |0.9930x     |0.9629x    |yes     |
|--unroll-force-peel-count=1    |opt  |0.9431x     |0.9608x    |        |
|--maxrregcount=232             |ptxas|0.9570x     |0.9435x    |        |
|--maxrregcount=200             |ptxas|0.8162x     |0.8764x    |        |
|--unroll-force-peel-count=16   |opt  |0.7654x     |0.5683x    |        |
|--maxrregcount=168             |ptxas|0.7443x     |0.7454x    |        |
|--inline-instr-cost=20         |opt  |0.7297x     |0.6432x    |yes     |
|--inline-instr-cost=80         |opt  |0.7017x     |0.6428x    |yes     |
|--maxrregcount=128             |ptxas|0.6252x     |0.6092x    |        |
|--unroll-count=16              |opt  |0.5085x     |0.4615x    |        |
|--unroll-count=1               |opt  |wrong result|-          |        |
|--unroll-peel-count=1          |opt  |wrong result|-          |        |
|--inlinehint-threshold=1300    |opt  |no effect   |same       |yes     |
|--inline-memaccess-cost=1      |opt  |no effect   |same       |        |
|--slp-max-reg-size=32          |opt  |no effect   |same       |        |
|--slp-max-vf=16                |opt  |no effect   |same       |yes     |
|--slp-min-reg-size=32          |opt  |no effect   |same       |yes     |
|--slp-min-tree-size=1          |opt  |no effect   |same       |        |
|--tail-dup-size=1              |llc  |no effect   |same       |        |
|--lsr-complexity-limit=16383   |llc  |no effect   |same       |        |
|--lsr-preferred-addressing-    |llc  |no effect   |same       |        |
|mode=preindexed                |     |            |           |        |
|--lsr-setupcost-depth-limit=28 |llc  |no effect   |same       |        |
|--lsr-setupcost-depth-limit=112|llc  |no effect   |same       |        |
|--pre-RA-sched=source          |llc  |no effect   |same       |yes     |
|--register-usage-level=0       |ptxas|no effect   |same       |        |

Selected for the search (up to 10 options whose best score is ≥ 0.99x): `opt:inline-threshold`, `opt:inlinehint-threshold`, `opt:inline-instr-cost`, `opt:slp-min-reg-size`, `opt:slp-max-vf`, `opt:slp-threshold`, `opt:vectorize-slp`, `llc:disable-nvptx-load-store-vectorizer`, `llc:nvptx-sched4reg`, `llc:pre-RA-sched`. The search tries every candidate value of a selected option, except unsafe or wrong-result values, because a value can matter only in combination.

## Unsafe candidates (compile failure or timeout)

- `--unroll-peel-count=16` (opt): opt: timeout: exceeded 733s

## No effect on this file

91 options produced a bit-identical cubin for every value tried: `llc disable-sched-critical-path`, `llc disable-sched-cycles`, `llc disable-sched-hazard`, `llc disable-sched-height`, `llc disable-sched-live-uses`, `llc disable-sched-physreg-join`, `llc disable-sched-reg-pressure`, `llc disable-sched-stalls`, `llc disable-sched-vrcycle`, `llc early-ifcvt-limit`, `llc enable-misched`, `llc enable-post-misched`, `llc enable-subreg-liveness`, `llc enable-tail-merge`, `llc lsr-drop-solution`, `llc lsr-insns-cost`, `llc lsr-term-fold`, `llc machine-sink-bfi`, `llc machine-sink-cycle-limit`, `llc machine-sink-load-blocks-threshold`, `llc machine-sink-load-instrs-threshold`, `llc machine-sink-split`, `llc misched`, `llc misched-bottomup`, `llc misched-cluster`, `llc misched-cyclicpath`, `llc misched-dcpl`, `llc misched-fusion`, `llc misched-limit`, `llc misched-postra`, `llc misched-regpressure`, `llc misched-resource-cutoff`, `llc misched-topdown`, `llc nvptx-prec-divf32`, `llc nvptx-prec-sqrtf32`, `llc regalloc`, `llc regalloc-enable-advisor`, `llc regalloc-enable-priority-advisor`, `llc regalloc-eviction-max-interference-cutoff`, `llc tail-dup-indirect-size`, `llc tail-dup-placement`, `llc tail-dup-placement-aggressive-threshold`, `llc tail-dup-placement-penalty`, `llc tail-dup-placement-threshold`, `llc tail-merge-size`, `llc tail-merge-threshold`, `opt force-vector-interleave`, `opt force-vector-width`, `opt inline-call-penalty`, `opt inline-call-penalty-sm-change`, `opt inline-caller-superset-nobuiltin`, `opt inline-cold-callsite-threshold`, `opt inline-cost-full`, `opt inline-deferral`, `opt inline-deferral-scale`, `opt inline-enable-cost-benefit-analysis`, `opt inline-priority-mode`, `opt inline-savings-multiplier`, `opt inline-savings-profitable-multiplier`, `opt inline-size-allowance`, `opt inline-synthetic-count`, `opt pragma-unroll-and-jam-threshold`, `opt pragma-unroll-threshold`, `opt slp-max-look-ahead-depth`, `opt slp-max-root-look-ahead-depth`, `opt slp-optimize-identity-hor-reduction-ops`, `opt slp-recursion-max-depth`, `opt slp-schedule-budget`, `opt slp-vectorize-hor`, `opt slp-vectorize-hor-store`, `opt unroll-allow-loop-nests-peeling`, `opt unroll-allow-partial`, `opt unroll-allow-peeling`, `opt unroll-allow-remainder`, `opt unroll-and-jam-count`, `opt unroll-and-jam-threshold`, `opt unroll-full-max-count`, `opt unroll-max-count`, `opt unroll-max-iteration-count-to-analyze`, `opt unroll-max-percent-threshold-boost`, `opt unroll-max-upperbound`, `opt unroll-optsize-threshold`, `opt unroll-partial-threshold`, `opt vectorize-loops`, `opt vectorize-memory-check-threshold`, `opt vectorize-num-stores-pred`, `opt vectorize-scev-check-threshold`, `ptxas allow-expensive-optimizations`, `ptxas dont-merge-basicblocks`, `ptxas position-independent-code`, `ptxas return-at-end`.

## Not screened (time budget)

53 lower-priority options (some or all values) did not fit in the 90.0-min screening budget; rerun with a larger `--screen-minutes` and `--redo screen` to include them (compiles already done come from the cache): `opt unroll-peel-max-count`, `opt unroll-remainder`, `opt unroll-revisit-child-loops`, `opt unroll-threshold`, `opt unroll-threshold-aggressive`, `opt unroll-threshold-default`, `opt enable-dfa-jump-thread`, `opt enable-gvn-hoist`, `opt enable-gvn-sink`, `opt enable-loop-distribute`, `opt enable-loop-flatten`, `opt enable-loop-versioning-licm`, `opt enable-loopinterchange`, `opt enable-unroll-and-jam`, `opt licm-control-flow-hoisting`, `opt licm-force-thread-model-single`, `opt licm-max-num-uses-traversed`, `opt licm-mssa-max-acc-promotion`, `opt licm-mssa-optimization-cap`, `opt licm-versioning-max-depth-threshold`, `opt gvn-add-phi-translation`, `opt gvn-hoist-max-bbs`, `opt gvn-hoist-max-chain-length`, `opt gvn-hoist-max-depth`, `opt gvn-max-block-speculations`, `opt gvn-max-num-deps`, `opt gvn-max-num-insns`, `opt gvn-max-num-visited-insts`, `opt instcombine-code-sinking`, `opt instcombine-guard-widening-window`, `opt instcombine-lower-dbg-declare`, `opt instcombine-max-copied-from-constant-users`, `opt instcombine-max-num-phis`, `opt instcombine-max-sink-users`, `opt instcombine-maxarray-size`, `opt instcombine-negator-enabled`, `opt jump-threading-across-loop-headers`, `opt jump-threading-implication-search-threshold`, `opt jump-threading-phi-threshold`, `opt jump-threading-threshold`, `opt simplifycfg-branch-fold-common-dest-vector-multiplier`, `opt simplifycfg-branch-fold-threshold`, `opt simplifycfg-hoist-common`, `opt simplifycfg-hoist-common-skip-limit`, `opt simplifycfg-hoist-cond-stores`, `opt simplifycfg-max-small-block-size`, `opt simplifycfg-merge-compatible-invokes`, `opt simplifycfg-merge-cond-stores`, `opt simplifycfg-merge-cond-stores-aggressively`, `opt simplifycfg-require-and-preserve-domtree`, `opt simplifycfg-sink-common`, `opt sroa-skip-mem2reg`, `opt sroa-strict-inbounds`.

## Search result

Recommendation: **validated**, 1.7471x confirmed. Added flags: `opt --inline-threshold=3600 --slp-min-reg-size=512`.

Full report (same format as autotuner): [RECOMMENDATION.md](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/llvm18_kernel_results/experiments/exp2-nvccmath/flash_bwd_hdim64_fp16_sm80/search/reports/flash_bwd_hdim64_fp16_sm80/2d6e161b069d/RECOMMENDATION.md).

## Comparison with nvcc

nvcc -O3, -std=c++17, -U__CUDA_NO_HALF_OPERATORS__, -U__CUDA_NO_HALF_CONVERSIONS__, -U__CUDA_NO_HALF2_OPERATORS__, -U__CUDA_NO_BFLOAT16_CONVERSIONS__, --expt-relaxed-constexpr, --expt-extended-lambda, --use_fast_math, `-arch=sm_86` (FlashAttention's setup.py flags; same -D macros as the clang build); compiled in 35 s. Direct paired timing on the confirmation shapes with full validation, 2 fresh processes each.

|Comparison              |Speedup    |Unseen shapes|
|------------------------|-----------|-------------|
|nvcc vs LLVM -O3 default|1.8805x    |1.9009x      |
|tuned LLVM vs nvcc      |**0.9305x**|0.9302x      |
