# Option discovery: flash_bwd_hdim64_fp16_sm80

Pipeline: discover → screen → rank → search ([discovery.yaml](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/discovery.yaml)). Updated 2026-10-28 13:19:33.

## Summary

|Stage|Listed|Match filters|Options|Values|Changed binary|Unsafe|
|-----|------|-------------|-------|------|--------------|------|
|opt  |2310  |117          |112    |241   |31            |1     |
|llc  |2153  |59           |58     |106   |12            |0     |
|ptxas|13    |13           |13     |21    |16            |0     |

`Listed`: options the tool exposes; `Options`: options kept after the include/exclude filters that have candidate values; `Values`: candidate values (default omitted); `Changed binary` / `Unsafe`: values.

### Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |112  |94      |205 of 241     |17            |7       |
|llc  |58   |58      |106 of 106     |9             |2       |
|ptxas|13   |13      |21 of 21       |9             |1       |

Screening budget 90.0 min (`screening.minutes`): 332 of 368 candidate values compiled in 88.9 min; 36 values of 19 lower-priority options were not screened (raise the budget to include them).

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

Screening: 332 compiles for 368 candidates (88.9 min, one candidate per compile, compile timeout 463 s; baseline cubin `dd2225d90246`).

## Ranking on the GPU

`Alone`: each candidate that changed the binary, measured alone against the default build (full validation + paired timing on the search workloads).
`On best`: every safe value of those options added to the best single flag `--inline-threshold=3600` (1.5420x alone), as speedup relative to that flag alone; `same` = the binary did not change. An option's score is the larger of the two.

|Flag                              |Stage|Alone       |On best    |Selected|
|----------------------------------|-----|------------|-----------|--------|
|--inline-threshold=3600           |opt  |1.5420x     |(best flag)|yes     |
|--inline-threshold=14400          |opt  |1.5420x     |-          |yes     |
|--inline-threshold=57600          |opt  |1.5420x     |-          |yes     |
|--inlinehint-threshold=5200       |opt  |1.5420x     |same       |yes     |
|--inlinehint-threshold=20800      |opt  |1.5420x     |same       |yes     |
|--inlinehint-threshold=83200      |opt  |1.5420x     |same       |yes     |
|--inline-instr-cost=1             |opt  |1.2953x     |same       |yes     |
|--slp-max-vf=1                    |opt  |1.0485x     |1.0931x    |yes     |
|--slp-min-reg-size=512            |opt  |1.0485x     |1.0931x    |yes     |
|--slp-min-reg-size=2048           |opt  |1.0485x     |1.0931x    |yes     |
|--slp-threshold=16                |opt  |1.0485x     |1.0931x    |yes     |
|--vectorize-slp=false             |opt  |1.0485x     |1.0931x    |yes     |
|--disable-nvptx-load-store-       |llc  |1.0242x     |1.0366x    |yes     |
|vectorizer=true                   |     |            |           |        |
|--disable-optimizer-constants     |ptxas|0.9976x     |1.0077x    |yes     |
|--tail-dup-size=32                |llc  |0.9976x     |1.0073x    |yes     |
|--tail-dup-size=8                 |llc  |no effect   |1.0073x    |yes     |
|--nvptx-sched4reg=true            |llc  |1.0062x     |1.0069x    |        |
|--pre-RA-sched=list-burr          |llc  |1.0062x     |1.0069x    |        |
|--inline-memaccess-cost=16        |opt  |0.9986x     |1.0065x    |        |
|--unroll-threshold-aggressive=1200|opt  |0.9974x     |1.0058x    |        |
|--instcombine-max-sink-users=8    |opt  |0.9989x     |1.0053x    |        |
|--unroll-threshold-aggressive=4800|opt  |0.9975x     |1.0052x    |        |
|--def-store-cache=cs              |ptxas|1.0006x     |1.0048x    |        |
|--force-store-cache=cs            |ptxas|1.0006x     |1.0048x    |        |
|--pre-RA-sched=list-hybrid        |llc  |1.0046x     |0.9968x    |        |
|--preserve-relocs                 |ptxas|0.9967x     |1.0033x    |        |
|--pre-RA-sched=list-ilp           |llc  |1.0028x     |1.0012x    |        |
|--def-load-cache=cs               |ptxas|0.9973x     |1.0024x    |        |
|--force-load-cache=cs             |ptxas|0.9973x     |1.0024x    |        |
|--lsr-complexity-limit=262140     |llc  |0.9979x     |1.0023x    |        |
|--lsr-complexity-limit=1048560    |llc  |0.9979x     |1.0023x    |        |
|--lsr-preferred-addressing-       |llc  |0.9979x     |1.0023x    |        |
|mode=postindexed                  |     |            |           |        |
|--maxrregcount=232                |ptxas|0.9673x     |1.0020x    |        |
|--lsr-exp-narrow=true             |llc  |0.9978x     |1.0015x    |        |
|--slp-max-reg-size=512            |opt  |0.9979x     |1.0015x    |        |
|--slp-max-reg-size=2048           |opt  |0.9979x     |1.0015x    |        |
|--extensible-whole-program        |ptxas|0.9963x     |1.0012x    |        |
|--unroll-force-peel-count=1       |opt  |0.9695x     |1.0011x    |        |
|--extra-vectorizer-passes=true    |opt  |1.0007x     |same       |        |
|--disable-lsr=true                |llc  |1.0007x     |1.0002x    |        |
|--register-usage-level=10         |ptxas|0.9954x     |1.0006x    |        |
|--def-store-cache=cg              |ptxas|0.9975x     |1.0002x    |        |
|--force-store-cache=cg            |ptxas|0.9975x     |1.0002x    |        |
|--lsr-setupcost-depth-limit=1     |llc  |0.9969x     |0.9998x    |        |
|--instcombine-code-sinking=false  |opt  |0.9983x     |0.9969x    |        |
|--inlinehint-threshold=81         |opt  |0.9971x     |same       |yes     |
|--def-load-cache=cg               |ptxas|0.9937x     |0.9970x    |        |
|--force-load-cache=cg             |ptxas|0.9937x     |0.9970x    |        |
|--slp-min-tree-size=12            |opt  |0.9909x     |0.9875x    |        |
|--slp-min-tree-size=48            |opt  |0.9909x     |0.9875x    |        |
|--slp-threshold=1                 |opt  |0.9909x     |0.9902x    |yes     |
|--maxrregcount=200                |ptxas|0.8883x     |0.9012x    |        |
|--maxrregcount=168                |ptxas|0.7528x     |0.8261x    |        |
|--unroll-force-peel-count=16      |opt  |0.7794x     |0.5921x    |        |
|--inline-instr-cost=20            |opt  |0.7349x     |0.6485x    |yes     |
|--inline-instr-cost=80            |opt  |0.7039x     |0.6476x    |yes     |
|--maxrregcount=128                |ptxas|0.6362x     |0.6589x    |        |
|--unroll-count=16                 |opt  |0.4997x     |0.4704x    |        |
|--unroll-count=1                  |opt  |wrong result|-          |        |
|--unroll-peel-count=1             |opt  |wrong result|-          |        |
|--inlinehint-threshold=1300       |opt  |no effect   |same       |yes     |
|--inline-memaccess-cost=1         |opt  |no effect   |same       |        |
|--slp-max-reg-size=32             |opt  |no effect   |same       |        |
|--slp-max-vf=16                   |opt  |no effect   |same       |yes     |
|--slp-min-reg-size=32             |opt  |no effect   |same       |yes     |
|--slp-min-tree-size=1             |opt  |no effect   |same       |        |
|--unroll-threshold-aggressive=75  |opt  |no effect   |same       |        |
|--tail-dup-size=1                 |llc  |no effect   |same       |yes     |
|--lsr-complexity-limit=16383      |llc  |no effect   |same       |        |
|--lsr-preferred-addressing-       |llc  |no effect   |same       |        |
|mode=preindexed                   |     |            |           |        |
|--lsr-setupcost-depth-limit=28    |llc  |no effect   |same       |        |
|--lsr-setupcost-depth-limit=112   |llc  |no effect   |same       |        |
|--pre-RA-sched=source             |llc  |no effect   |same       |        |
|--register-usage-level=0          |ptxas|no effect   |same       |        |

Selected for the search (up to 10 options whose best score is ≥ 0.99x): `opt:inline-threshold`, `opt:inlinehint-threshold`, `opt:inline-instr-cost`, `opt:slp-max-vf`, `opt:slp-min-reg-size`, `opt:slp-threshold`, `opt:vectorize-slp`, `llc:disable-nvptx-load-store-vectorizer`, `ptxas:disable-optimizer-constants`, `llc:tail-dup-size`. The search tries every candidate value of a selected option, except unsafe or wrong-result values, because a value can matter only in combination.

## Unsafe candidates (compile failure or timeout)

- `--unroll-peel-count=16` (opt): opt: timeout: exceeded 463s

## No effect on this file

130 options produced a bit-identical cubin for every value tried: `llc disable-sched-critical-path`, `llc disable-sched-cycles`, `llc disable-sched-hazard`, `llc disable-sched-height`, `llc disable-sched-live-uses`, `llc disable-sched-physreg-join`, `llc disable-sched-reg-pressure`, `llc disable-sched-stalls`, `llc disable-sched-vrcycle`, `llc early-ifcvt-limit`, `llc enable-misched`, `llc enable-post-misched`, `llc enable-subreg-liveness`, `llc enable-tail-merge`, `llc lsr-drop-scaled-reg-for-vscale`, `llc lsr-drop-solution`, `llc lsr-enable-vscale-immediates`, `llc lsr-insns-cost`, `llc lsr-term-fold`, `llc machine-sink-bfi`, `llc machine-sink-cycle-limit`, `llc machine-sink-load-blocks-threshold`, `llc machine-sink-load-instrs-threshold`, `llc machine-sink-split`, `llc misched`, `llc misched-bottomup`, `llc misched-cluster`, `llc misched-cyclicpath`, `llc misched-dcpl`, `llc misched-fusion`, `llc misched-limit`, `llc misched-postra`, `llc misched-postra-direction`, `llc misched-regpressure`, `llc misched-resource-cutoff`, `llc misched-topdown`, `llc regalloc`, `llc regalloc-enable-advisor`, `llc regalloc-enable-priority-advisor`, `llc regalloc-eviction-max-interference-cutoff`, `llc tail-dup-indirect-size`, `llc tail-dup-placement`, `llc tail-dup-placement-aggressive-threshold`, `llc tail-dup-placement-penalty`, `llc tail-dup-placement-threshold`, `llc tail-dup-pred-size`, `llc tail-dup-succ-size`, `llc tail-merge-size`, `llc tail-merge-threshold`, `opt enable-dfa-jump-thread`, `opt enable-gvn-hoist`, `opt enable-gvn-sink`, `opt enable-loop-distribute`, `opt enable-loop-flatten`, `opt enable-loop-versioning-licm`, `opt enable-loopinterchange`, `opt enable-unroll-and-jam`, `opt force-vector-interleave`, `opt force-vector-width`, `opt gvn-add-phi-translation`, `opt gvn-hoist-max-bbs`, `opt gvn-hoist-max-chain-length`, `opt gvn-hoist-max-depth`, `opt gvn-max-block-speculations`, `opt gvn-max-num-deps`, `opt gvn-max-num-insns`, `opt gvn-max-num-visited-insts`, `opt inline-call-penalty`, `opt inline-call-penalty-sm-change`, `opt inline-caller-superset-nobuiltin`, `opt inline-cold-callsite-threshold`, `opt inline-cost-full`, `opt inline-deferral`, `opt inline-deferral-scale`, `opt inline-enable-cost-benefit-analysis`, `opt inline-priority-mode`, `opt inline-savings-multiplier`, `opt inline-savings-profitable-multiplier`, `opt inline-size-allowance`, `opt inline-synthetic-count`, `opt instcombine-guard-widening-window`, `opt instcombine-lower-dbg-declare`, `opt instcombine-max-copied-from-constant-users`, `opt instcombine-max-num-phis`, `opt licm-control-flow-hoisting`, `opt licm-force-thread-model-single`, `opt licm-max-num-uses-traversed`, `opt licm-mssa-max-acc-promotion`, `opt licm-mssa-optimization-cap`, `opt licm-versioning-max-depth-threshold`, `opt pragma-unroll-and-jam-threshold`, `opt pragma-unroll-threshold`, `opt slp-max-look-ahead-depth`, `opt slp-max-root-look-ahead-depth`, `opt slp-max-stride`, `opt slp-min-strided-loads`, `opt slp-optimize-identity-hor-reduction-ops`, `opt slp-recursion-max-depth`, `opt slp-revec`, `opt slp-schedule-budget`, `opt slp-vectorize-hor`, `opt slp-vectorize-hor-store`, `opt slp-vectorize-non-power-of-2`, `opt unroll-allow-loop-nests-peeling`, `opt unroll-allow-partial`, `opt unroll-allow-peeling`, `opt unroll-allow-remainder`, `opt unroll-and-jam-count`, `opt unroll-and-jam-threshold`, `opt unroll-full-max-count`, `opt unroll-max-count`, `opt unroll-max-iteration-count-to-analyze`, `opt unroll-max-percent-threshold-boost`, `opt unroll-max-upperbound`, `opt unroll-optsize-threshold`, `opt unroll-partial-threshold`, `opt unroll-peel-max-count`, `opt unroll-remainder`, `opt unroll-revisit-child-loops`, `opt unroll-threshold`, `opt unroll-threshold-default`, `opt vectorize-loops`, `opt vectorize-memory-check-threshold`, `opt vectorize-num-stores-pred`, `opt vectorize-scev-check-threshold`, `opt vectorize-use-legacy-cost-model`, `ptxas allow-expensive-optimizations`, `ptxas dont-merge-basicblocks`, `ptxas position-independent-code`, `ptxas return-at-end`.

## Not screened (time budget)

19 lower-priority options (some or all values) did not fit in the 90.0-min screening budget; rerun with a larger `--screen-minutes` and `--redo screen` to include them (compiles already done come from the cache): `opt instcombine-max-sink-users`, `opt instcombine-maxarray-size`, `opt instcombine-negator-enabled`, `opt jump-threading-across-loop-headers`, `opt jump-threading-implication-search-threshold`, `opt jump-threading-phi-threshold`, `opt jump-threading-threshold`, `opt simplifycfg-branch-fold-common-dest-vector-multiplier`, `opt simplifycfg-branch-fold-threshold`, `opt simplifycfg-hoist-common`, `opt simplifycfg-hoist-common-skip-limit`, `opt simplifycfg-hoist-cond-stores`, `opt simplifycfg-max-small-block-size`, `opt simplifycfg-merge-compatible-invokes`, `opt simplifycfg-merge-cond-stores`, `opt simplifycfg-merge-cond-stores-aggressively`, `opt simplifycfg-require-and-preserve-domtree`, `opt simplifycfg-sink-common`, `opt sroa-skip-mem2reg`.

## Search result

Recommendation: **validated**, 1.7213x confirmed. Added flags: `opt --inline-threshold=3600 --slp-max-vf=1; ptxas --disable-optimizer-constants`.

Full report (same format as autotuner): [RECOMMENDATION.md](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/LLVM19_kernel_results/results/llvm19-agent-tuned-large/flash_bwd_hdim64_fp16_sm80/search/reports/flash_bwd_hdim64_fp16_sm80/806a1732f591/RECOMMENDATION.md).

## Comparison with nvcc

nvcc -O3, -std=c++17, -U__CUDA_NO_HALF_OPERATORS__, -U__CUDA_NO_HALF_CONVERSIONS__, -U__CUDA_NO_HALF2_OPERATORS__, -U__CUDA_NO_BFLOAT16_CONVERSIONS__, --expt-relaxed-constexpr, --expt-extended-lambda, --use_fast_math, `-arch=sm_86` (FlashAttention's setup.py flags; same -D macros as the clang build); compiled in 38 s. Direct paired timing on the confirmation shapes with full validation, 2 fresh processes each.

|Comparison              |Speedup    |Unseen shapes|
|------------------------|-----------|-------------|
|nvcc vs LLVM -O3 default|1.8515x    |1.8715x      |
|tuned LLVM vs nvcc      |**0.9281x**|0.9287x      |
