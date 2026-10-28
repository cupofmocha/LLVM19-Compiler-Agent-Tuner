# Option discovery: flash_fwd_split_hdim64_fp16_sm80

Pipeline: discover → screen → rank → search ([discovery.yaml](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/discovery.yaml)). Updated 2026-10-26 11:06:14.

## Summary

|Stage|Listed|Match filters|Options|Values|Changed binary|Unsafe|
|-----|------|-------------|-------|------|--------------|------|
|opt  |2209  |112          |108    |229   |11            |0     |
|llc  |2183  |49           |43     |82    |7             |0     |
|ptxas|13    |13           |13     |21    |16            |0     |

`Listed`: options the tool exposes; `Options`: options kept after the include/exclude filters that have candidate values; `Values`: candidate values (default omitted); `Changed binary` / `Unsafe`: values.

### Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |26      |63 of 229      |7             |4       |
|llc  |43   |43      |82 of 82       |6             |1       |
|ptxas|13   |13      |21 of 21       |9             |3       |

Screening budget 30.0 min (`screening.minutes`): 166 of 332 candidate values compiled in 28.9 min; 166 values of 82 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

Screening: 166 compiles for 332 candidates (28.9 min, one candidate per compile, compile timeout 465 s; baseline cubin `a3eb39929e0b`).

## Ranking on the GPU

`Alone`: each candidate that changed the binary, measured alone against the default build (full validation + paired timing on the search workloads).
`On best`: every safe value of those options added to the best single flag `--inlinehint-threshold=5200` (1.4909x alone), as speedup relative to that flag alone; `same` = the binary did not change. An option's score is the larger of the two.

|Flag                           |Stage|Alone    |On best    |Selected|
|-------------------------------|-----|---------|-----------|--------|
|--inlinehint-threshold=5200    |opt  |1.4909x  |(best flag)|yes     |
|--nvptx-sched4reg=true         |llc  |1.1093x  |0.9943x    |yes     |
|--inline-instr-cost=1          |opt  |no effect|1.0689x    |yes     |
|--slp-max-vf=1                 |opt  |1.0035x  |0.9951x    |yes     |
|--slp-min-reg-size=2048        |opt  |1.0035x  |0.9951x    |yes     |
|--extensible-whole-program     |ptxas|0.9864x  |1.0034x    |yes     |
|--def-store-cache=cg           |ptxas|1.0027x  |0.9990x    |yes     |
|--force-store-cache=cg         |ptxas|1.0027x  |0.9990x    |yes     |
|--lsr-setupcost-depth-limit=1  |llc  |1.0016x  |0.9987x    |        |
|--def-load-cache=cs            |ptxas|1.0008x  |1.0012x    |        |
|--force-load-cache=cs          |ptxas|1.0008x  |1.0012x    |        |
|--lsr-term-fold=true           |llc  |1.0011x  |0.9990x    |        |
|--slp-min-reg-size=512         |opt  |1.0008x  |0.9994x    |yes     |
|--inline-memaccess-cost=16     |opt  |1.0008x  |0.9730x    |        |
|--disable-optimizer-constants  |ptxas|1.0004x  |0.9941x    |        |
|--tail-dup-size=8              |llc  |1.0002x  |0.9962x    |        |
|--tail-dup-size=32             |llc  |1.0002x  |0.9962x    |        |
|--register-usage-level=10      |ptxas|0.9998x  |0.9989x    |        |
|--slp-min-tree-size=12         |opt  |0.9996x  |0.9975x    |        |
|--slp-min-tree-size=48         |opt  |0.9996x  |0.9975x    |        |
|--def-load-cache=cg            |ptxas|0.9924x  |0.9994x    |        |
|--force-load-cache=cg          |ptxas|0.9924x  |0.9994x    |        |
|--disable-lsr=true             |llc  |0.9993x  |0.9854x    |        |
|--slp-max-reg-size=512         |opt  |0.9907x  |0.9976x    |        |
|--slp-max-reg-size=2048        |opt  |0.9907x  |0.9976x    |        |
|--disable-nvptx-load-store-    |llc  |0.9818x  |0.9941x    |        |
|vectorizer=true                |     |         |           |        |
|--def-store-cache=cs           |ptxas|0.9914x  |0.9911x    |yes     |
|--force-store-cache=cs         |ptxas|0.9914x  |0.9911x    |yes     |
|--preserve-relocs              |ptxas|0.9735x  |0.9795x    |        |
|--inline-instr-cost=20         |opt  |0.9711x  |0.6707x    |yes     |
|--inline-instr-cost=80         |opt  |0.9365x  |0.6471x    |yes     |
|--maxrregcount=232             |ptxas|0.8961x  |0.8782x    |        |
|--maxrregcount=200             |ptxas|0.8411x  |0.7794x    |        |
|--maxrregcount=168             |ptxas|0.7329x  |0.6716x    |        |
|--maxrregcount=128             |ptxas|0.5866x  |0.4826x    |        |
|--inline-memaccess-cost=1      |opt  |no effect|same       |        |
|--slp-max-reg-size=32          |opt  |no effect|same       |        |
|--slp-max-vf=16                |opt  |no effect|same       |yes     |
|--slp-min-reg-size=32          |opt  |no effect|same       |yes     |
|--slp-min-tree-size=1          |opt  |no effect|same       |        |
|--tail-dup-size=1              |llc  |no effect|same       |        |
|--lsr-setupcost-depth-limit=28 |llc  |no effect|same       |        |
|--lsr-setupcost-depth-limit=112|llc  |no effect|same       |        |
|--register-usage-level=0       |ptxas|no effect|same       |        |

Selected for the search (up to 8 options whose best score is ≥ 0.99x): `opt:inlinehint-threshold`, `llc:nvptx-sched4reg`, `opt:inline-instr-cost`, `opt:slp-max-vf`, `opt:slp-min-reg-size`, `ptxas:extensible-whole-program`, `ptxas:def-store-cache`, `ptxas:force-store-cache`. The search tries every candidate value of a selected option, except unsafe or wrong-result values, because a value can matter only in combination.

## No effect on this file

60 options produced a bit-identical cubin for every value tried: `llc early-ifcvt-limit`, `llc enable-misched`, `llc enable-post-misched`, `llc enable-subreg-liveness`, `llc enable-tail-merge`, `llc lsr-complexity-limit`, `llc lsr-drop-solution`, `llc lsr-exp-narrow`, `llc lsr-insns-cost`, `llc lsr-preferred-addressing-mode`, `llc machine-sink-bfi`, `llc machine-sink-cycle-limit`, `llc machine-sink-load-blocks-threshold`, `llc machine-sink-load-instrs-threshold`, `llc machine-sink-split`, `llc misched`, `llc misched-bottomup`, `llc misched-cluster`, `llc misched-cyclicpath`, `llc misched-dcpl`, `llc misched-fusion`, `llc misched-limit`, `llc misched-postra`, `llc misched-regpressure`, `llc misched-resource-cutoff`, `llc misched-topdown`, `llc regalloc`, `llc regalloc-enable-advisor`, `llc regalloc-enable-priority-advisor`, `llc regalloc-eviction-max-interference-cutoff`, `llc tail-dup-indirect-size`, `llc tail-dup-placement`, `llc tail-dup-placement-aggressive-threshold`, `llc tail-dup-placement-penalty`, `llc tail-dup-placement-threshold`, `llc tail-merge-size`, `llc tail-merge-threshold`, `opt extra-vectorizer-passes`, `opt force-vector-interleave`, `opt force-vector-width`, `opt inline-call-penalty`, `opt inline-call-penalty-sm-change`, `opt inline-caller-superset-nobuiltin`, `opt inline-cold-callsite-threshold`, `opt inline-cost-full`, `opt inline-deferral`, `opt inline-deferral-scale`, `opt inline-enable-cost-benefit-analysis`, `opt inline-priority-mode`, `opt inline-savings-multiplier`, `opt inline-savings-profitable-multiplier`, `opt inline-size-allowance`, `opt inline-synthetic-count`, `opt inline-threshold`, `opt slp-max-look-ahead-depth`, `opt slp-max-root-look-ahead-depth`, `ptxas allow-expensive-optimizations`, `ptxas dont-merge-basicblocks`, `ptxas position-independent-code`, `ptxas return-at-end`.

## Not screened (time budget)

82 lower-priority options (some or all values) did not fit in the 30.0-min screening budget; rerun with a larger `--screen-minutes` and `--redo screen` to include them (compiles already done come from the cache): `opt slp-optimize-identity-hor-reduction-ops`, `opt slp-recursion-max-depth`, `opt slp-schedule-budget`, `opt slp-threshold`, `opt slp-vectorize-hor`, `opt slp-vectorize-hor-store`, `opt vectorize-loops`, `opt vectorize-memory-check-threshold`, `opt vectorize-num-stores-pred`, `opt vectorize-scev-check-threshold`, `opt vectorize-slp`, `opt pragma-unroll-and-jam-threshold`, `opt pragma-unroll-threshold`, `opt unroll-allow-loop-nests-peeling`, `opt unroll-allow-partial`, `opt unroll-allow-peeling`, `opt unroll-allow-remainder`, `opt unroll-and-jam-count`, `opt unroll-and-jam-threshold`, `opt unroll-count`, `opt unroll-force-peel-count`, `opt unroll-full-max-count`, `opt unroll-max-count`, `opt unroll-max-iteration-count-to-analyze`, `opt unroll-max-percent-threshold-boost`, `opt unroll-max-upperbound`, `opt unroll-optsize-threshold`, `opt unroll-partial-threshold`, `opt unroll-peel-count`, `opt unroll-peel-max-count`, `opt unroll-remainder`, `opt unroll-revisit-child-loops`, `opt unroll-threshold`, `opt unroll-threshold-aggressive`, `opt unroll-threshold-default`, `opt enable-dfa-jump-thread`, `opt enable-gvn-hoist`, `opt enable-gvn-sink`, `opt enable-loop-distribute`, `opt enable-loop-flatten`, `opt enable-loop-versioning-licm`, `opt enable-loopinterchange`, `opt enable-unroll-and-jam`, `opt licm-control-flow-hoisting`, `opt licm-force-thread-model-single`, `opt licm-max-num-uses-traversed`, `opt licm-mssa-max-acc-promotion`, `opt licm-mssa-optimization-cap`, `opt licm-versioning-max-depth-threshold`, `opt gvn-add-phi-translation`, `opt gvn-hoist-max-bbs`, `opt gvn-hoist-max-chain-length`, `opt gvn-hoist-max-depth`, `opt gvn-max-block-speculations`, `opt gvn-max-num-deps`, `opt gvn-max-num-insns`, `opt gvn-max-num-visited-insts`, `opt instcombine-code-sinking`, `opt instcombine-guard-widening-window`, `opt instcombine-lower-dbg-declare`, `opt instcombine-max-copied-from-constant-users`, `opt instcombine-max-num-phis`, `opt instcombine-max-sink-users`, `opt instcombine-maxarray-size`, `opt instcombine-negator-enabled`, `opt jump-threading-across-loop-headers`, `opt jump-threading-implication-search-threshold`, `opt jump-threading-phi-threshold`, `opt jump-threading-threshold`, `opt simplifycfg-branch-fold-common-dest-vector-multiplier`, `opt simplifycfg-branch-fold-threshold`, `opt simplifycfg-hoist-common`, `opt simplifycfg-hoist-common-skip-limit`, `opt simplifycfg-hoist-cond-stores`, `opt simplifycfg-max-small-block-size`, `opt simplifycfg-merge-compatible-invokes`, `opt simplifycfg-merge-cond-stores`, `opt simplifycfg-merge-cond-stores-aggressively`, `opt simplifycfg-require-and-preserve-domtree`, `opt simplifycfg-sink-common`, `opt sroa-skip-mem2reg`, `opt sroa-strict-inbounds`.

## Search result

Recommendation: **validated**, 1.4328x confirmed. Added flags: `opt --inlinehint-threshold=5200 --inline-instr-cost=1; llc --nvptx-sched4reg=true`.

Full report (same format as autotuner): [RECOMMENDATION.md](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/llvm18_kernel_results/flash_fwd_split_hdim64_fp16_sm80/search/reports/flash_fwd_split_hdim64_fp16_sm80/b1a2665a850f/RECOMMENDATION.md).

## Comparison with nvcc

nvcc -O3, -std=c++17, -U__CUDA_NO_HALF_OPERATORS__, -U__CUDA_NO_HALF_CONVERSIONS__, -U__CUDA_NO_HALF2_OPERATORS__, -U__CUDA_NO_BFLOAT16_CONVERSIONS__, --expt-relaxed-constexpr, --expt-extended-lambda, --use_fast_math, `-arch=sm_86` (FlashAttention's setup.py flags; same -D macros as the clang build); compiled in 33 s. Direct paired timing on the confirmation shapes with full validation, 2 fresh processes each.

|Comparison               |Speedup    |Unseen shapes|
|-------------------------|-----------|-------------|
|nvcc vs clang -O3 default|1.5538x    |1.4477x      |
|tuned clang vs nvcc      |**0.9149x**|0.9165x      |
