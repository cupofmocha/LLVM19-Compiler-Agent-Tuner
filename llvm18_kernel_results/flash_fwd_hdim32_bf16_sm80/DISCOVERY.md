# Option discovery: flash_fwd_hdim32_bf16_sm80

Pipeline: discover → screen → rank → search ([discovery.yaml](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/discovery.yaml)). Updated 2026-10-26 11:14:33.

## Summary

|Stage|Listed|Match filters|Options|Values|Changed binary|Unsafe|
|-----|------|-------------|-------|------|--------------|------|
|opt  |2209  |112          |108    |229   |23            |1     |
|llc  |2183  |49           |43     |82    |2             |0     |
|ptxas|13    |13           |13     |21    |15            |0     |

`Listed`: options the tool exposes; `Options`: options kept after the include/exclude filters that have candidate values; `Values`: candidate values (default omitted); `Changed binary` / `Unsafe`: values.

### Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |108     |229 of 229     |17            |6       |
|llc  |43   |43      |82 of 82       |2             |0       |
|ptxas|13   |13      |21 of 21       |8             |2       |

Screening budget 30.0 min (`screening.minutes`): 332 of 332 candidate values compiled in 10.3 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

Screening: 332 compiles for 332 candidates (10.3 min, one candidate per compile, compile timeout 300 s; baseline cubin `a6919521b135`).

## Ranking on the GPU

`Alone`: each candidate that changed the binary, measured alone against the default build (full validation + paired timing on the search workloads).
`On best`: every safe value of those options added to the best single flag `--inlinehint-threshold=5200` (1.2118x alone), as speedup relative to that flag alone; `same` = the binary did not change. An option's score is the larger of the two.

|Flag                            |Stage|Alone       |On best    |Selected|
|--------------------------------|-----|------------|-----------|--------|
|--inlinehint-threshold=5200     |opt  |1.2118x     |(best flag)|yes     |
|--inline-threshold=3600         |opt  |1.1656x     |same       |yes     |
|--slp-min-reg-size=512          |opt  |1.0656x     |1.0786x    |yes     |
|--slp-max-vf=1                  |opt  |1.0715x     |1.0748x    |yes     |
|--slp-min-reg-size=2048         |opt  |1.0715x     |1.0748x    |yes     |
|--slp-threshold=16              |opt  |1.0715x     |1.0748x    |yes     |
|--vectorize-slp=false           |opt  |1.0715x     |1.0748x    |yes     |
|--def-store-cache=cs            |ptxas|1.0141x     |0.9980x    |yes     |
|--force-store-cache=cs          |ptxas|1.0141x     |0.9980x    |yes     |
|--slp-max-reg-size=512          |opt  |1.0013x     |1.0093x    |        |
|--slp-max-reg-size=2048         |opt  |1.0013x     |1.0093x    |        |
|--extensible-whole-program      |ptxas|1.0091x     |1.0001x    |        |
|--def-store-cache=cg            |ptxas|0.9971x     |1.0044x    |yes     |
|--force-store-cache=cg          |ptxas|0.9971x     |1.0044x    |yes     |
|--def-load-cache=cs             |ptxas|0.9986x     |1.0039x    |        |
|--force-load-cache=cs           |ptxas|0.9986x     |1.0039x    |        |
|--simplifycfg-max-small-block-  |opt  |0.9998x     |1.0032x    |        |
|size=2                          |     |            |           |        |
|--slp-min-tree-size=12          |opt  |1.0029x     |0.9996x    |        |
|--slp-min-tree-size=48          |opt  |1.0029x     |0.9996x    |        |
|--enable-gvn-sink=true          |opt  |0.9785x     |1.0015x    |        |
|--disable-optimizer-constants   |ptxas|0.9983x     |1.0007x    |        |
|--instcombine-code-sinking=false|opt  |0.9974x     |0.9999x    |        |
|--slp-threshold=1               |opt  |0.9986x     |0.9996x    |yes     |
|--nvptx-sched4reg=true          |llc  |0.9964x     |0.9996x    |        |
|--def-load-cache=cg             |ptxas|0.9679x     |0.9970x    |        |
|--force-load-cache=cg           |ptxas|0.9679x     |0.9970x    |        |
|--preserve-relocs               |ptxas|0.9924x     |0.9949x    |        |
|--inline-instr-cost=80          |opt  |0.9903x     |0.8172x    |        |
|--unroll-force-peel-count=1     |opt  |0.9874x     |0.9791x    |        |
|--pragma-unroll-threshold=4096  |opt  |0.9868x     |0.9858x    |        |
|--disable-nvptx-load-store-     |llc  |0.9782x     |0.9832x    |        |
|vectorizer=true                 |     |            |           |        |
|--maxrregcount=232              |ptxas|0.9764x     |0.9714x    |        |
|--maxrregcount=200              |ptxas|0.8992x     |0.9203x    |        |
|--unroll-force-peel-count=16    |opt  |0.8329x     |0.6873x    |        |
|--inline-instr-cost=20          |opt  |no effect   |0.8252x    |        |
|--maxrregcount=168              |ptxas|0.6301x     |0.6472x    |        |
|--maxrregcount=128              |ptxas|0.4344x     |0.4098x    |        |
|--unroll-count=16               |opt  |0.2357x     |0.2141x    |        |
|--unroll-count=1                |opt  |wrong result|-          |        |
|--unroll-peel-count=1           |opt  |wrong result|-          |        |
|--sroa-skip-mem2reg=true        |opt  |wrong result|-          |        |
|--inline-threshold=56           |opt  |no effect   |same       |yes     |
|--inline-threshold=900          |opt  |no effect   |same       |yes     |
|--inline-instr-cost=1           |opt  |no effect   |same       |        |
|--slp-max-reg-size=32           |opt  |no effect   |same       |        |
|--slp-max-vf=16                 |opt  |no effect   |same       |yes     |
|--slp-min-reg-size=32           |opt  |no effect   |same       |yes     |
|--slp-min-tree-size=1           |opt  |no effect   |same       |        |
|--pragma-unroll-threshold=65536 |opt  |no effect   |same       |        |
|--pragma-unroll-threshold=262144|opt  |no effect   |same       |        |
|--simplifycfg-max-small-block-  |opt  |no effect   |same       |        |
|size=40                         |     |            |           |        |
|--simplifycfg-max-small-block-  |opt  |no effect   |same       |        |
|size=160                        |     |            |           |        |

Selected for the search (up to 8 options whose best score is ≥ 0.99x): `opt:inlinehint-threshold`, `opt:inline-threshold`, `opt:slp-min-reg-size`, `opt:slp-max-vf`, `opt:slp-threshold`, `opt:vectorize-slp`, `ptxas:def-store-cache`, `ptxas:force-store-cache`. The search tries every candidate value of a selected option, except unsafe or wrong-result values, because a value can matter only in combination.

## Unsafe candidates (compile failure or timeout)

- `--unroll-peel-count=16` (opt): opt: timeout: exceeded 300s

## No effect on this file

137 options produced a bit-identical cubin for every value tried: `llc disable-lsr`, `llc early-ifcvt-limit`, `llc enable-misched`, `llc enable-post-misched`, `llc enable-subreg-liveness`, `llc enable-tail-merge`, `llc lsr-complexity-limit`, `llc lsr-drop-solution`, `llc lsr-exp-narrow`, `llc lsr-insns-cost`, `llc lsr-preferred-addressing-mode`, `llc lsr-setupcost-depth-limit`, `llc lsr-term-fold`, `llc machine-sink-bfi`, `llc machine-sink-cycle-limit`, `llc machine-sink-load-blocks-threshold`, `llc machine-sink-load-instrs-threshold`, `llc machine-sink-split`, `llc misched`, `llc misched-bottomup`, `llc misched-cluster`, `llc misched-cyclicpath`, `llc misched-dcpl`, `llc misched-fusion`, `llc misched-limit`, `llc misched-postra`, `llc misched-regpressure`, `llc misched-resource-cutoff`, `llc misched-topdown`, `llc regalloc`, `llc regalloc-enable-advisor`, `llc regalloc-enable-priority-advisor`, `llc regalloc-eviction-max-interference-cutoff`, `llc tail-dup-indirect-size`, `llc tail-dup-placement`, `llc tail-dup-placement-aggressive-threshold`, `llc tail-dup-placement-penalty`, `llc tail-dup-placement-threshold`, `llc tail-dup-size`, `llc tail-merge-size`, `llc tail-merge-threshold`, `opt enable-dfa-jump-thread`, `opt enable-gvn-hoist`, `opt enable-loop-distribute`, `opt enable-loop-flatten`, `opt enable-loop-versioning-licm`, `opt enable-loopinterchange`, `opt enable-unroll-and-jam`, `opt extra-vectorizer-passes`, `opt force-vector-interleave`, `opt force-vector-width`, `opt gvn-add-phi-translation`, `opt gvn-hoist-max-bbs`, `opt gvn-hoist-max-chain-length`, `opt gvn-hoist-max-depth`, `opt gvn-max-block-speculations`, `opt gvn-max-num-deps`, `opt gvn-max-num-insns`, `opt gvn-max-num-visited-insts`, `opt inline-call-penalty`, `opt inline-call-penalty-sm-change`, `opt inline-caller-superset-nobuiltin`, `opt inline-cold-callsite-threshold`, `opt inline-cost-full`, `opt inline-deferral`, `opt inline-deferral-scale`, `opt inline-enable-cost-benefit-analysis`, `opt inline-memaccess-cost`, `opt inline-priority-mode`, `opt inline-savings-multiplier`, `opt inline-savings-profitable-multiplier`, `opt inline-size-allowance`, `opt inline-synthetic-count`, `opt instcombine-guard-widening-window`, `opt instcombine-lower-dbg-declare`, `opt instcombine-max-copied-from-constant-users`, `opt instcombine-max-num-phis`, `opt instcombine-max-sink-users`, `opt instcombine-maxarray-size`, `opt instcombine-negator-enabled`, `opt jump-threading-across-loop-headers`, `opt jump-threading-implication-search-threshold`, `opt jump-threading-phi-threshold`, `opt jump-threading-threshold`, `opt licm-control-flow-hoisting`, `opt licm-force-thread-model-single`, `opt licm-max-num-uses-traversed`, `opt licm-mssa-max-acc-promotion`, `opt licm-mssa-optimization-cap`, `opt licm-versioning-max-depth-threshold`, `opt pragma-unroll-and-jam-threshold`, `opt simplifycfg-branch-fold-common-dest-vector-multiplier`, `opt simplifycfg-branch-fold-threshold`, `opt simplifycfg-hoist-common`, `opt simplifycfg-hoist-common-skip-limit`, `opt simplifycfg-hoist-cond-stores`, `opt simplifycfg-merge-compatible-invokes`, `opt simplifycfg-merge-cond-stores`, `opt simplifycfg-merge-cond-stores-aggressively`, `opt simplifycfg-require-and-preserve-domtree`, `opt simplifycfg-sink-common`, `opt slp-max-look-ahead-depth`, `opt slp-max-root-look-ahead-depth`, `opt slp-optimize-identity-hor-reduction-ops`, `opt slp-recursion-max-depth`, `opt slp-schedule-budget`, `opt slp-vectorize-hor`, `opt slp-vectorize-hor-store`, `opt sroa-strict-inbounds`, `opt unroll-allow-loop-nests-peeling`, `opt unroll-allow-partial`, `opt unroll-allow-peeling`, `opt unroll-allow-remainder`, `opt unroll-and-jam-count`, `opt unroll-and-jam-threshold`, `opt unroll-full-max-count`, `opt unroll-max-count`, `opt unroll-max-iteration-count-to-analyze`, `opt unroll-max-percent-threshold-boost`, `opt unroll-max-upperbound`, `opt unroll-optsize-threshold`, `opt unroll-partial-threshold`, `opt unroll-peel-max-count`, `opt unroll-remainder`, `opt unroll-revisit-child-loops`, `opt unroll-threshold`, `opt unroll-threshold-aggressive`, `opt unroll-threshold-default`, `opt vectorize-loops`, `opt vectorize-memory-check-threshold`, `opt vectorize-num-stores-pred`, `opt vectorize-scev-check-threshold`, `ptxas allow-expensive-optimizations`, `ptxas dont-merge-basicblocks`, `ptxas position-independent-code`, `ptxas register-usage-level`, `ptxas return-at-end`.

## Search result

Recommendation: **validated**, 1.3612x confirmed. Added flags: `opt --inlinehint-threshold=5200 --slp-min-reg-size=512`.

Full report (same format as autotuner): [RECOMMENDATION.md](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/llvm18_kernel_results/flash_fwd_hdim32_bf16_sm80/search/reports/flash_fwd_hdim32_bf16_sm80/a1cfba5b0b69/RECOMMENDATION.md).

## Comparison with nvcc

nvcc -O3, -std=c++17, -U__CUDA_NO_HALF_OPERATORS__, -U__CUDA_NO_HALF_CONVERSIONS__, -U__CUDA_NO_HALF2_OPERATORS__, -U__CUDA_NO_BFLOAT16_CONVERSIONS__, --expt-relaxed-constexpr, --expt-extended-lambda, --use_fast_math, `-arch=sm_86` (FlashAttention's setup.py flags; same -D macros as the clang build); compiled in 15 s. Direct paired timing on the confirmation shapes with full validation, 2 fresh processes each.

|Comparison              |Speedup    |Unseen shapes|
|------------------------|-----------|-------------|
|nvcc vs LLVM -O3 default|1.4540x    |1.4889x      |
|tuned LLVM vs nvcc      |**0.9388x**|0.9400x      |
