# Option discovery: flash_fwd_hdim96_fp16_sm80

Pipeline: discover → screen → rank → search ([discovery.yaml](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/discovery.yaml)). Updated 2026-10-26 11:18:02.

## Summary

|Stage|Listed|Match filters|Options|Values|Changed binary|Unsafe|
|-----|------|-------------|-------|------|--------------|------|
|opt  |2209  |112          |108    |229   |24            |1     |
|llc  |2183  |49           |43     |82    |2             |0     |
|ptxas|13    |13           |13     |21    |15            |0     |

`Listed`: options the tool exposes; `Options`: options kept after the include/exclude filters that have candidate values; `Values`: candidate values (default omitted); `Changed binary` / `Unsafe`: values.

### Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |84      |180 of 229     |16            |7       |
|llc  |43   |43      |82 of 82       |2             |1       |
|ptxas|13   |13      |21 of 21       |8             |0       |

Screening budget 30.0 min (`screening.minutes`): 283 of 332 candidate values compiled in 29.8 min; 49 values of 24 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

Screening: 283 compiles for 332 candidates (29.8 min, one candidate per compile, compile timeout 300 s; baseline cubin `163c2d59fdfc`).

## Ranking on the GPU

`Alone`: each candidate that changed the binary, measured alone against the default build (full validation + paired timing on the search workloads).
`On best`: every safe value of those options added to the best single flag `--inline-threshold=3600` (1.2172x alone), as speedup relative to that flag alone; `same` = the binary did not change. An option's score is the larger of the two.

|Flag                             |Stage|Alone       |On best    |Selected|
|---------------------------------|-----|------------|-----------|--------|
|--inline-threshold=3600          |opt  |1.2172x     |(best flag)|yes     |
|--inlinehint-threshold=5200      |opt  |1.2140x     |0.9974x    |yes     |
|--slp-min-reg-size=512           |opt  |1.0144x     |1.0125x    |yes     |
|--slp-max-reg-size=512           |opt  |1.0034x     |1.0136x    |yes     |
|--slp-max-reg-size=2048          |opt  |1.0034x     |1.0136x    |yes     |
|--slp-max-vf=1                   |opt  |1.0125x     |1.0135x    |yes     |
|--slp-min-reg-size=2048          |opt  |1.0125x     |1.0135x    |yes     |
|--slp-threshold=16               |opt  |1.0125x     |1.0135x    |yes     |
|--vectorize-slp=false            |opt  |1.0125x     |1.0135x    |yes     |
|--nvptx-sched4reg=true           |llc  |1.0055x     |0.9922x    |yes     |
|--def-load-cache=cs              |ptxas|1.0027x     |1.0023x    |        |
|--force-load-cache=cs            |ptxas|1.0027x     |1.0023x    |        |
|--def-store-cache=cs             |ptxas|1.0005x     |1.0024x    |        |
|--force-store-cache=cs           |ptxas|1.0005x     |1.0024x    |        |
|--disable-optimizer-constants    |ptxas|1.0001x     |1.0021x    |        |
|--instcombine-code-sinking=false |opt  |1.0019x     |1.0005x    |        |
|--inline-instr-cost=1            |opt  |no effect   |1.0016x    |        |
|--slp-min-tree-size=12           |opt  |1.0001x     |1.0014x    |        |
|--slp-min-tree-size=48           |opt  |1.0001x     |1.0014x    |        |
|--slp-threshold=1                |opt  |1.0001x     |1.0014x    |yes     |
|--enable-gvn-sink=true           |opt  |0.9918x     |1.0011x    |        |
|--pragma-unroll-threshold=4096   |opt  |1.0009x     |0.9935x    |        |
|--def-store-cache=cg             |ptxas|0.9972x     |1.0008x    |        |
|--force-store-cache=cg           |ptxas|0.9972x     |1.0008x    |        |
|--pragma-unroll-threshold=65536  |opt  |0.9996x     |1.0007x    |        |
|--pragma-unroll-threshold=262144 |opt  |0.9996x     |1.0007x    |        |
|--preserve-relocs                |ptxas|0.9961x     |1.0007x    |        |
|--def-load-cache=cg              |ptxas|0.9808x     |1.0004x    |        |
|--force-load-cache=cg            |ptxas|0.9808x     |1.0004x    |        |
|--extensible-whole-program       |ptxas|0.9779x     |0.9988x    |        |
|--unroll-revisit-child-loops=true|opt  |0.9980x     |0.9974x    |        |
|--inline-instr-cost=80           |opt  |0.9976x     |0.8216x    |        |
|--unroll-force-peel-count=1      |opt  |0.9951x     |0.9368x    |        |
|--maxrregcount=232               |ptxas|0.9677x     |0.9802x    |        |
|--maxrregcount=200               |ptxas|0.9527x     |0.9552x    |        |
|--disable-nvptx-load-store-      |llc  |0.9319x     |0.9230x    |        |
|vectorizer=true                  |     |            |           |        |
|--unroll-force-peel-count=16     |opt  |0.8832x     |0.7256x    |        |
|--maxrregcount=168               |ptxas|0.8315x     |0.8348x    |        |
|--inline-instr-cost=20           |opt  |no effect   |0.8216x    |        |
|--maxrregcount=128               |ptxas|0.6056x     |0.5746x    |        |
|--unroll-count=16                |opt  |0.2691x     |0.2464x    |        |
|--unroll-count=1                 |opt  |wrong result|-          |        |
|--unroll-peel-count=1            |opt  |wrong result|-          |        |
|--inlinehint-threshold=81        |opt  |no effect   |same       |yes     |
|--inlinehint-threshold=1300      |opt  |no effect   |same       |yes     |
|--slp-max-reg-size=32            |opt  |no effect   |same       |yes     |
|--slp-max-vf=16                  |opt  |no effect   |same       |yes     |
|--slp-min-reg-size=32            |opt  |no effect   |same       |yes     |
|--slp-min-tree-size=1            |opt  |no effect   |same       |        |

Selected for the search (up to 8 options whose best score is ≥ 0.99x): `opt:inline-threshold`, `opt:inlinehint-threshold`, `opt:slp-min-reg-size`, `opt:slp-max-reg-size`, `opt:slp-max-vf`, `opt:slp-threshold`, `opt:vectorize-slp`, `llc:nvptx-sched4reg`. The search tries every candidate value of a selected option, except unsafe or wrong-result values, because a value can matter only in combination.

## Unsafe candidates (compile failure or timeout)

- `--unroll-peel-count=16` (opt): opt: timeout: exceeded 300s

## No effect on this file

114 options produced a bit-identical cubin for every value tried: `llc disable-lsr`, `llc early-ifcvt-limit`, `llc enable-misched`, `llc enable-post-misched`, `llc enable-subreg-liveness`, `llc enable-tail-merge`, `llc lsr-complexity-limit`, `llc lsr-drop-solution`, `llc lsr-exp-narrow`, `llc lsr-insns-cost`, `llc lsr-preferred-addressing-mode`, `llc lsr-setupcost-depth-limit`, `llc lsr-term-fold`, `llc machine-sink-bfi`, `llc machine-sink-cycle-limit`, `llc machine-sink-load-blocks-threshold`, `llc machine-sink-load-instrs-threshold`, `llc machine-sink-split`, `llc misched`, `llc misched-bottomup`, `llc misched-cluster`, `llc misched-cyclicpath`, `llc misched-dcpl`, `llc misched-fusion`, `llc misched-limit`, `llc misched-postra`, `llc misched-regpressure`, `llc misched-resource-cutoff`, `llc misched-topdown`, `llc regalloc`, `llc regalloc-enable-advisor`, `llc regalloc-enable-priority-advisor`, `llc regalloc-eviction-max-interference-cutoff`, `llc tail-dup-indirect-size`, `llc tail-dup-placement`, `llc tail-dup-placement-aggressive-threshold`, `llc tail-dup-placement-penalty`, `llc tail-dup-placement-threshold`, `llc tail-dup-size`, `llc tail-merge-size`, `llc tail-merge-threshold`, `opt enable-dfa-jump-thread`, `opt enable-gvn-hoist`, `opt enable-loop-distribute`, `opt enable-loop-flatten`, `opt enable-loop-versioning-licm`, `opt enable-loopinterchange`, `opt enable-unroll-and-jam`, `opt extra-vectorizer-passes`, `opt force-vector-interleave`, `opt force-vector-width`, `opt gvn-add-phi-translation`, `opt gvn-hoist-max-bbs`, `opt gvn-hoist-max-chain-length`, `opt gvn-hoist-max-depth`, `opt gvn-max-block-speculations`, `opt gvn-max-num-deps`, `opt gvn-max-num-insns`, `opt gvn-max-num-visited-insts`, `opt inline-call-penalty`, `opt inline-call-penalty-sm-change`, `opt inline-caller-superset-nobuiltin`, `opt inline-cold-callsite-threshold`, `opt inline-cost-full`, `opt inline-deferral`, `opt inline-deferral-scale`, `opt inline-enable-cost-benefit-analysis`, `opt inline-memaccess-cost`, `opt inline-priority-mode`, `opt inline-savings-multiplier`, `opt inline-savings-profitable-multiplier`, `opt inline-size-allowance`, `opt inline-synthetic-count`, `opt licm-control-flow-hoisting`, `opt licm-force-thread-model-single`, `opt licm-max-num-uses-traversed`, `opt licm-mssa-max-acc-promotion`, `opt licm-mssa-optimization-cap`, `opt licm-versioning-max-depth-threshold`, `opt pragma-unroll-and-jam-threshold`, `opt slp-max-look-ahead-depth`, `opt slp-max-root-look-ahead-depth`, `opt slp-optimize-identity-hor-reduction-ops`, `opt slp-recursion-max-depth`, `opt slp-schedule-budget`, `opt slp-vectorize-hor`, `opt slp-vectorize-hor-store`, `opt unroll-allow-loop-nests-peeling`, `opt unroll-allow-partial`, `opt unroll-allow-peeling`, `opt unroll-allow-remainder`, `opt unroll-and-jam-count`, `opt unroll-and-jam-threshold`, `opt unroll-full-max-count`, `opt unroll-max-count`, `opt unroll-max-iteration-count-to-analyze`, `opt unroll-max-percent-threshold-boost`, `opt unroll-max-upperbound`, `opt unroll-optsize-threshold`, `opt unroll-partial-threshold`, `opt unroll-peel-max-count`, `opt unroll-remainder`, `opt unroll-threshold`, `opt unroll-threshold-aggressive`, `opt unroll-threshold-default`, `opt vectorize-loops`, `opt vectorize-memory-check-threshold`, `opt vectorize-num-stores-pred`, `opt vectorize-scev-check-threshold`, `ptxas allow-expensive-optimizations`, `ptxas dont-merge-basicblocks`, `ptxas position-independent-code`, `ptxas register-usage-level`, `ptxas return-at-end`.

## Not screened (time budget)

24 lower-priority options (some or all values) did not fit in the 30.0-min screening budget; rerun with a larger `--screen-minutes` and `--redo screen` to include them (compiles already done come from the cache): `opt instcombine-guard-widening-window`, `opt instcombine-lower-dbg-declare`, `opt instcombine-max-copied-from-constant-users`, `opt instcombine-max-num-phis`, `opt instcombine-max-sink-users`, `opt instcombine-maxarray-size`, `opt instcombine-negator-enabled`, `opt jump-threading-across-loop-headers`, `opt jump-threading-implication-search-threshold`, `opt jump-threading-phi-threshold`, `opt jump-threading-threshold`, `opt simplifycfg-branch-fold-common-dest-vector-multiplier`, `opt simplifycfg-branch-fold-threshold`, `opt simplifycfg-hoist-common`, `opt simplifycfg-hoist-common-skip-limit`, `opt simplifycfg-hoist-cond-stores`, `opt simplifycfg-max-small-block-size`, `opt simplifycfg-merge-compatible-invokes`, `opt simplifycfg-merge-cond-stores`, `opt simplifycfg-merge-cond-stores-aggressively`, `opt simplifycfg-require-and-preserve-domtree`, `opt simplifycfg-sink-common`, `opt sroa-skip-mem2reg`, `opt sroa-strict-inbounds`.

## Search result

Recommendation: **validated**, 1.3261x confirmed. Added flags: `opt --inlinehint-threshold=5200 --slp-min-reg-size=512`.

Full report (same format as autotuner): [RECOMMENDATION.md](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/llvm18_kernel_results/flash_fwd_hdim96_fp16_sm80/search/reports/flash_fwd_hdim96_fp16_sm80/cf646b7cda0b/RECOMMENDATION.md).

## Comparison with nvcc

nvcc -O3, -std=c++17, -U__CUDA_NO_HALF_OPERATORS__, -U__CUDA_NO_HALF_CONVERSIONS__, -U__CUDA_NO_HALF2_OPERATORS__, -U__CUDA_NO_BFLOAT16_CONVERSIONS__, --expt-relaxed-constexpr, --expt-extended-lambda, --use_fast_math, `-arch=sm_86` (FlashAttention's setup.py flags; same -D macros as the clang build); compiled in 22 s. Direct paired timing on the confirmation shapes with full validation, 2 fresh processes each.

|Comparison              |Speedup    |Unseen shapes|
|------------------------|-----------|-------------|
|nvcc vs LLVM -O3 default|1.4249x    |1.4919x      |
|tuned LLVM vs nvcc      |**0.9325x**|0.9258x      |
