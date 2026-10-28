# Option discovery: flash_fwd_hdim128_bf16_sm80

Pipeline: discover → screen → rank → search ([discovery.yaml](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/discovery.yaml)). Updated 2026-10-27 01:09:48.

## Summary

|Stage|Listed|Match filters|Options|Values|Changed binary|Unsafe|
|-----|------|-------------|-------|------|--------------|------|
|opt  |2209  |112          |108    |233   |26            |1     |
|llc  |2183  |61           |55     |99    |9             |0     |
|ptxas|13    |13           |13     |21    |15            |0     |

`Listed`: options the tool exposes; `Options`: options kept after the include/exclude filters that have candidate values; `Values`: candidate values (default omitted); `Changed binary` / `Unsafe`: values.

### Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |56      |129 of 233     |14            |6       |
|llc  |55   |55      |99 of 99       |6             |1       |
|ptxas|13   |13      |21 of 21       |8             |3       |

Screening budget 30.0 min (`screening.minutes`): 249 of 353 candidate values compiled in 31.9 min; 104 values of 52 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

Screening: 249 compiles for 353 candidates (31.9 min, one candidate per compile, compile timeout 300 s; baseline cubin `c1d2d067129d`).

## Ranking on the GPU

`Alone`: each candidate that changed the binary, measured alone against the default build (full validation + paired timing on the search workloads).
`On best`: every safe value of those options added to the best single flag `--inline-threshold=3600` (1.1660x alone), as speedup relative to that flag alone; `same` = the binary did not change. An option's score is the larger of the two.

|Flag                            |Stage|Alone       |On best    |Selected|
|--------------------------------|-----|------------|-----------|--------|
|--inline-threshold=3600         |opt  |1.1660x     |(best flag)|yes     |
|--inline-threshold=14400        |opt  |1.1632x     |-          |yes     |
|--inline-threshold=57600        |opt  |1.1632x     |-          |yes     |
|--inlinehint-threshold=20800    |opt  |1.1632x     |0.9976x    |yes     |
|--inlinehint-threshold=83200    |opt  |1.1632x     |0.9976x    |yes     |
|--inlinehint-threshold=5200     |opt  |1.1631x     |0.9975x    |yes     |
|--slp-min-reg-size=512          |opt  |1.0289x     |1.0409x    |yes     |
|--slp-max-vf=1                  |opt  |1.0246x     |1.0349x    |yes     |
|--slp-min-reg-size=2048         |opt  |1.0246x     |1.0349x    |yes     |
|--slp-threshold=16              |opt  |1.0246x     |1.0349x    |yes     |
|--vectorize-slp=false           |opt  |1.0246x     |1.0349x    |yes     |
|--nvptx-prec-divf32=0           |llc  |1.0012x     |1.0040x    |yes     |
|--nvptx-prec-divf32=1           |llc  |1.0012x     |1.0040x    |yes     |
|--extensible-whole-program      |ptxas|0.9316x     |1.0023x    |yes     |
|--def-load-cache=cs             |ptxas|1.0020x     |1.0000x    |yes     |
|--force-load-cache=cs           |ptxas|1.0020x     |1.0000x    |yes     |
|--lsr-exp-narrow=true           |llc  |1.0019x     |0.9973x    |        |
|--disable-optimizer-constants   |ptxas|1.0016x     |1.0014x    |        |
|--def-store-cache=cs            |ptxas|1.0012x     |0.9959x    |        |
|--force-store-cache=cs          |ptxas|1.0012x     |0.9959x    |        |
|--pre-RA-sched=list-ilp         |llc  |1.0009x     |0.9870x    |        |
|--preserve-relocs               |ptxas|1.0008x     |0.9981x    |        |
|--inline-instr-cost=80          |opt  |1.0008x     |0.8576x    |        |
|--slp-max-reg-size=512          |opt  |1.0006x     |0.9990x    |        |
|--slp-max-reg-size=2048         |opt  |1.0006x     |0.9990x    |        |
|--pragma-unroll-threshold=65536 |opt  |1.0005x     |0.9997x    |        |
|--pragma-unroll-threshold=262144|opt  |1.0005x     |0.9997x    |        |
|--def-store-cache=cg            |ptxas|1.0002x     |0.9983x    |        |
|--force-store-cache=cg          |ptxas|1.0002x     |0.9983x    |        |
|--disable-lsr=true              |llc  |1.0001x     |0.9985x    |        |
|--def-load-cache=cg             |ptxas|0.9636x     |1.0001x    |yes     |
|--force-load-cache=cg           |ptxas|0.9636x     |1.0001x    |yes     |
|--pre-RA-sched=list-hybrid      |llc  |0.9998x     |0.9911x    |        |
|--slp-threshold=1               |opt  |0.9994x     |0.9938x    |yes     |
|--nvptx-sched4reg=true          |llc  |0.9993x     |0.9829x    |        |
|--pre-RA-sched=list-burr        |llc  |0.9993x     |0.9829x    |        |
|--slp-min-tree-size=12          |opt  |0.9993x     |0.9965x    |        |
|--slp-min-tree-size=48          |opt  |0.9993x     |0.9965x    |        |
|--unroll-full-max-count=1       |opt  |0.9982x     |0.9991x    |        |
|--inline-instr-cost=1           |opt  |no effect   |0.9976x    |        |
|--unroll-force-peel-count=1     |opt  |0.9968x     |0.9640x    |        |
|--maxrregcount=232              |ptxas|0.9783x     |0.9842x    |        |
|--disable-nvptx-load-store-     |llc  |0.9682x     |0.9612x    |        |
|vectorizer=true                 |     |            |           |        |
|--maxrregcount=200              |ptxas|0.9342x     |0.9449x    |        |
|--unroll-force-peel-count=16    |opt  |0.9375x     |0.8040x    |        |
|--inline-instr-cost=20          |opt  |no effect   |0.8576x    |        |
|--maxrregcount=168              |ptxas|0.7631x     |0.7680x    |        |
|--maxrregcount=128              |ptxas|0.5076x     |0.4672x    |        |
|--unroll-count=16               |opt  |0.2538x     |0.2303x    |        |
|--pragma-unroll-threshold=4096  |opt  |wrong result|-          |        |
|--unroll-count=1                |opt  |wrong result|-          |        |
|--unroll-peel-count=1           |opt  |wrong result|-          |        |
|--inlinehint-threshold=81       |opt  |no effect   |same       |yes     |
|--inlinehint-threshold=1300     |opt  |no effect   |same       |yes     |
|--slp-max-reg-size=32           |opt  |no effect   |same       |        |
|--slp-max-vf=16                 |opt  |no effect   |same       |yes     |
|--slp-min-reg-size=32           |opt  |no effect   |same       |yes     |
|--slp-min-tree-size=1           |opt  |no effect   |same       |        |
|--unroll-full-max-count=16      |opt  |no effect   |same       |        |
|--pre-RA-sched=source           |llc  |no effect   |same       |        |

Selected for the search (up to 10 options whose best score is ≥ 0.99x): `opt:inline-threshold`, `opt:inlinehint-threshold`, `opt:slp-min-reg-size`, `opt:slp-max-vf`, `opt:slp-threshold`, `opt:vectorize-slp`, `llc:nvptx-prec-divf32`, `ptxas:extensible-whole-program`, `ptxas:def-load-cache`, `ptxas:force-load-cache`. The search tries every candidate value of a selected option, except unsafe or wrong-result values, because a value can matter only in combination.

## Unsafe candidates (compile failure or timeout)

- `--unroll-peel-count=16` (opt): opt: timeout: exceeded 300s

## No effect on this file

96 options produced a bit-identical cubin for every value tried: `llc disable-sched-critical-path`, `llc disable-sched-cycles`, `llc disable-sched-hazard`, `llc disable-sched-height`, `llc disable-sched-live-uses`, `llc disable-sched-physreg-join`, `llc disable-sched-reg-pressure`, `llc disable-sched-stalls`, `llc disable-sched-vrcycle`, `llc early-ifcvt-limit`, `llc enable-misched`, `llc enable-post-misched`, `llc enable-subreg-liveness`, `llc enable-tail-merge`, `llc lsr-complexity-limit`, `llc lsr-drop-solution`, `llc lsr-insns-cost`, `llc lsr-preferred-addressing-mode`, `llc lsr-setupcost-depth-limit`, `llc lsr-term-fold`, `llc machine-sink-bfi`, `llc machine-sink-cycle-limit`, `llc machine-sink-load-blocks-threshold`, `llc machine-sink-load-instrs-threshold`, `llc machine-sink-split`, `llc misched`, `llc misched-bottomup`, `llc misched-cluster`, `llc misched-cyclicpath`, `llc misched-dcpl`, `llc misched-fusion`, `llc misched-limit`, `llc misched-postra`, `llc misched-regpressure`, `llc misched-resource-cutoff`, `llc misched-topdown`, `llc nvptx-prec-sqrtf32`, `llc regalloc`, `llc regalloc-enable-advisor`, `llc regalloc-enable-priority-advisor`, `llc regalloc-eviction-max-interference-cutoff`, `llc tail-dup-indirect-size`, `llc tail-dup-placement`, `llc tail-dup-placement-aggressive-threshold`, `llc tail-dup-placement-penalty`, `llc tail-dup-placement-threshold`, `llc tail-dup-size`, `llc tail-merge-size`, `llc tail-merge-threshold`, `opt extra-vectorizer-passes`, `opt force-vector-interleave`, `opt force-vector-width`, `opt inline-call-penalty`, `opt inline-call-penalty-sm-change`, `opt inline-caller-superset-nobuiltin`, `opt inline-cold-callsite-threshold`, `opt inline-cost-full`, `opt inline-deferral`, `opt inline-deferral-scale`, `opt inline-enable-cost-benefit-analysis`, `opt inline-memaccess-cost`, `opt inline-priority-mode`, `opt inline-savings-multiplier`, `opt inline-savings-profitable-multiplier`, `opt inline-size-allowance`, `opt inline-synthetic-count`, `opt pragma-unroll-and-jam-threshold`, `opt slp-max-look-ahead-depth`, `opt slp-max-root-look-ahead-depth`, `opt slp-optimize-identity-hor-reduction-ops`, `opt slp-recursion-max-depth`, `opt slp-schedule-budget`, `opt slp-vectorize-hor`, `opt slp-vectorize-hor-store`, `opt unroll-allow-loop-nests-peeling`, `opt unroll-allow-partial`, `opt unroll-allow-peeling`, `opt unroll-allow-remainder`, `opt unroll-and-jam-count`, `opt unroll-and-jam-threshold`, `opt unroll-max-count`, `opt unroll-max-iteration-count-to-analyze`, `opt unroll-max-percent-threshold-boost`, `opt unroll-max-upperbound`, `opt unroll-optsize-threshold`, `opt unroll-partial-threshold`, `opt unroll-peel-max-count`, `opt vectorize-loops`, `opt vectorize-memory-check-threshold`, `opt vectorize-num-stores-pred`, `opt vectorize-scev-check-threshold`, `ptxas allow-expensive-optimizations`, `ptxas dont-merge-basicblocks`, `ptxas position-independent-code`, `ptxas register-usage-level`, `ptxas return-at-end`.

## Not screened (time budget)

52 lower-priority options (some or all values) did not fit in the 30.0-min screening budget; rerun with a larger `--screen-minutes` and `--redo screen` to include them (compiles already done come from the cache): `opt unroll-remainder`, `opt unroll-revisit-child-loops`, `opt unroll-threshold`, `opt unroll-threshold-aggressive`, `opt unroll-threshold-default`, `opt enable-dfa-jump-thread`, `opt enable-gvn-hoist`, `opt enable-gvn-sink`, `opt enable-loop-distribute`, `opt enable-loop-flatten`, `opt enable-loop-versioning-licm`, `opt enable-loopinterchange`, `opt enable-unroll-and-jam`, `opt licm-control-flow-hoisting`, `opt licm-force-thread-model-single`, `opt licm-max-num-uses-traversed`, `opt licm-mssa-max-acc-promotion`, `opt licm-mssa-optimization-cap`, `opt licm-versioning-max-depth-threshold`, `opt gvn-add-phi-translation`, `opt gvn-hoist-max-bbs`, `opt gvn-hoist-max-chain-length`, `opt gvn-hoist-max-depth`, `opt gvn-max-block-speculations`, `opt gvn-max-num-deps`, `opt gvn-max-num-insns`, `opt gvn-max-num-visited-insts`, `opt instcombine-code-sinking`, `opt instcombine-guard-widening-window`, `opt instcombine-lower-dbg-declare`, `opt instcombine-max-copied-from-constant-users`, `opt instcombine-max-num-phis`, `opt instcombine-max-sink-users`, `opt instcombine-maxarray-size`, `opt instcombine-negator-enabled`, `opt jump-threading-across-loop-headers`, `opt jump-threading-implication-search-threshold`, `opt jump-threading-phi-threshold`, `opt jump-threading-threshold`, `opt simplifycfg-branch-fold-common-dest-vector-multiplier`, `opt simplifycfg-branch-fold-threshold`, `opt simplifycfg-hoist-common`, `opt simplifycfg-hoist-common-skip-limit`, `opt simplifycfg-hoist-cond-stores`, `opt simplifycfg-max-small-block-size`, `opt simplifycfg-merge-compatible-invokes`, `opt simplifycfg-merge-cond-stores`, `opt simplifycfg-merge-cond-stores-aggressively`, `opt simplifycfg-require-and-preserve-domtree`, `opt simplifycfg-sink-common`, `opt sroa-skip-mem2reg`, `opt sroa-strict-inbounds`.

## Search result

Recommendation: **validated**, 1.3064x confirmed. Added flags: `opt --inline-threshold=3600 --inlinehint-threshold=83200 --slp-min-reg-size=512; llc --nvptx-prec-divf32=0`.

Full report (same format as autotuner): [RECOMMENDATION.md](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/llvm18_kernel_results/experiments/exp2-nvccmath/flash_fwd_hdim128_bf16_sm80/search/reports/flash_fwd_hdim128_bf16_sm80/93b6a8049994/RECOMMENDATION.md).

## Comparison with nvcc

nvcc -O3, -std=c++17, -U__CUDA_NO_HALF_OPERATORS__, -U__CUDA_NO_HALF_CONVERSIONS__, -U__CUDA_NO_HALF2_OPERATORS__, -U__CUDA_NO_BFLOAT16_CONVERSIONS__, --expt-relaxed-constexpr, --expt-extended-lambda, --use_fast_math, `-arch=sm_86` (FlashAttention's setup.py flags; same -D macros as the clang build); compiled in 28 s. Direct paired timing on the confirmation shapes with full validation, 2 fresh processes each.

|Comparison              |Speedup    |Unseen shapes|
|------------------------|-----------|-------------|
|nvcc vs LLVM -O3 default|1.3169x    |1.3686x      |
|tuned LLVM vs nvcc      |**0.9960x**|0.9960x      |
