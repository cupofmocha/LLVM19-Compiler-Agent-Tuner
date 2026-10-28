# Option discovery: flash_fwd_hdim160_fp16_sm80

Pipeline: discover → screen → rank → search ([discovery.yaml](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/discovery.yaml)). Updated 2026-10-28 12:00:26.

## Summary

|Stage|Listed|Match filters|Options|Values|Changed binary|Unsafe|
|-----|------|-------------|-------|------|--------------|------|
|opt  |2310  |117          |112    |241   |31            |1     |
|llc  |2153  |59           |58     |106   |5             |0     |
|ptxas|13    |13           |13     |21    |15            |0     |

`Listed`: options the tool exposes; `Options`: options kept after the include/exclude filters that have candidate values; `Values`: candidate values (default omitted); `Changed binary` / `Unsafe`: values.

### Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |112  |112     |241 of 241     |19            |7       |
|llc  |58   |58      |106 of 106     |3             |2       |
|ptxas|13   |13      |21 of 21       |8             |1       |

Screening budget 30.0 min (`screening.minutes`): 368 of 368 candidate values compiled in 0.0 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

Screening: 368 compiles for 368 candidates (0.0 min, one candidate per compile, compile timeout 300 s; baseline cubin `b31a43a182e8`).

## Ranking on the GPU

`Alone`: each candidate that changed the binary, measured alone against the default build (full validation + paired timing on the search workloads).
`On best`: every safe value of those options added to the best single flag `--inline-threshold=57600` (1.1459x alone), as speedup relative to that flag alone; `same` = the binary did not change. An option's score is the larger of the two.

|Flag                             |Stage|Alone       |On best    |Selected|
|---------------------------------|-----|------------|-----------|--------|
|--inline-threshold=14400         |opt  |1.1459x     |-          |yes     |
|--inline-threshold=57600         |opt  |1.1459x     |(best flag)|yes     |
|--inlinehint-threshold=20800     |opt  |1.1459x     |same       |yes     |
|--inlinehint-threshold=83200     |opt  |1.1459x     |same       |yes     |
|--inlinehint-threshold=5200      |opt  |1.1372x     |same       |yes     |
|--inline-threshold=3600          |opt  |1.0883x     |-          |yes     |
|--slp-max-reg-size=512           |opt  |1.0092x     |1.0179x    |yes     |
|--slp-max-reg-size=2048          |opt  |1.0092x     |1.0179x    |yes     |
|--pre-RA-sched=list-hybrid       |llc  |1.0112x     |0.9955x    |yes     |
|--pre-RA-sched=list-ilp          |llc  |1.0110x     |0.9974x    |yes     |
|--nvptx-sched4reg=true           |llc  |1.0103x     |0.9966x    |yes     |
|--pre-RA-sched=list-burr         |llc  |1.0103x     |0.9966x    |yes     |
|--slp-max-vf=1                   |opt  |1.0048x     |1.0029x    |yes     |
|--slp-min-reg-size=512           |opt  |1.0048x     |1.0029x    |yes     |
|--slp-min-reg-size=2048          |opt  |1.0048x     |1.0029x    |yes     |
|--slp-threshold=16               |opt  |1.0048x     |1.0029x    |yes     |
|--vectorize-slp=false            |opt  |1.0048x     |1.0029x    |yes     |
|--def-load-cache=cs              |ptxas|1.0042x     |0.9991x    |yes     |
|--force-load-cache=cs            |ptxas|1.0042x     |0.9991x    |        |
|--enable-gvn-sink=true           |opt  |1.0030x     |0.9984x    |        |
|--def-store-cache=cs             |ptxas|1.0023x     |1.0004x    |        |
|--force-store-cache=cs           |ptxas|1.0023x     |1.0004x    |        |
|--extra-vectorizer-passes=true   |opt  |1.0017x     |same       |        |
|--preserve-relocs                |ptxas|1.0013x     |0.9961x    |        |
|--unroll-force-peel-count=1      |opt  |1.0009x     |0.9967x    |        |
|--maxrregcount=232               |ptxas|1.0009x     |0.9999x    |        |
|--maxrregcount=200               |ptxas|1.0006x     |0.9954x    |        |
|--instcombine-code-sinking=false |opt  |1.0005x     |0.9985x    |        |
|--disable-optimizer-constants    |ptxas|0.9990x     |1.0000x    |        |
|--def-store-cache=cg             |ptxas|0.9998x     |0.9986x    |        |
|--force-store-cache=cg           |ptxas|0.9998x     |0.9986x    |        |
|--unroll-revisit-child-loops=true|opt  |0.9990x     |0.9996x    |        |
|--def-load-cache=cg              |ptxas|0.9557x     |0.9995x    |yes     |
|--force-load-cache=cg            |ptxas|0.9557x     |0.9995x    |        |
|--slp-min-tree-size=12           |opt  |0.9992x     |0.9974x    |        |
|--slp-min-tree-size=48           |opt  |0.9992x     |0.9974x    |        |
|--pragma-unroll-threshold=65536  |opt  |0.9991x     |0.9989x    |        |
|--pragma-unroll-threshold=262144 |opt  |0.9991x     |0.9989x    |        |
|--simplifycfg-max-small-block-   |opt  |0.9990x     |0.9986x    |        |
|size=2                           |     |            |           |        |
|--extensible-whole-program       |ptxas|0.9970x     |0.9989x    |        |
|--slp-threshold=1                |opt  |0.9978x     |0.9956x    |yes     |
|--pragma-unroll-threshold=4096   |opt  |0.9927x     |0.9896x    |        |
|--inline-instr-cost=80           |opt  |0.9917x     |0.9497x    |        |
|--unroll-force-peel-count=16     |opt  |0.9659x     |0.9524x    |        |
|--maxrregcount=168               |ptxas|0.9301x     |0.9603x    |        |
|--disable-nvptx-load-store-      |llc  |0.9380x     |0.9359x    |        |
|vectorizer=true                  |     |            |           |        |
|--maxrregcount=128               |ptxas|0.8309x     |0.8740x    |        |
|--unroll-count=16                |opt  |0.2159x     |0.2235x    |        |
|--unroll-count=1                 |opt  |wrong result|-          |        |
|--unroll-peel-count=1            |opt  |wrong result|-          |        |
|--sroa-skip-mem2reg=true         |opt  |wrong result|-          |        |
|--inlinehint-threshold=81        |opt  |no effect   |same       |yes     |
|--inlinehint-threshold=1300      |opt  |no effect   |same       |yes     |
|--inline-instr-cost=1            |opt  |no effect   |same       |        |
|--inline-instr-cost=20           |opt  |no effect   |same       |        |
|--slp-max-reg-size=32            |opt  |no effect   |same       |yes     |
|--slp-max-vf=16                  |opt  |no effect   |same       |yes     |
|--slp-min-reg-size=32            |opt  |no effect   |same       |yes     |
|--slp-min-tree-size=1            |opt  |no effect   |same       |        |
|--simplifycfg-max-small-block-   |opt  |no effect   |same       |        |
|size=40                          |     |            |           |        |
|--simplifycfg-max-small-block-   |opt  |no effect   |same       |        |
|size=160                         |     |            |           |        |
|--pre-RA-sched=source            |llc  |no effect   |same       |yes     |

Selected for the search (up to 10 options whose best score is ≥ 0.99x): `opt:inline-threshold`, `opt:inlinehint-threshold`, `opt:slp-max-reg-size`, `llc:pre-RA-sched`, `llc:nvptx-sched4reg`, `opt:slp-max-vf`, `opt:slp-min-reg-size`, `opt:slp-threshold`, `opt:vectorize-slp`, `ptxas:def-load-cache`. The search tries every candidate value of a selected option, except unsafe or wrong-result values, because a value can matter only in combination.

## Unsafe candidates (compile failure or timeout)

- `--unroll-peel-count=16` (opt): opt: timeout: exceeded 300s

## No effect on this file

153 options produced a bit-identical cubin for every value tried: `llc disable-lsr`, `llc disable-sched-critical-path`, `llc disable-sched-cycles`, `llc disable-sched-hazard`, `llc disable-sched-height`, `llc disable-sched-live-uses`, `llc disable-sched-physreg-join`, `llc disable-sched-reg-pressure`, `llc disable-sched-stalls`, `llc disable-sched-vrcycle`, `llc early-ifcvt-limit`, `llc enable-misched`, `llc enable-post-misched`, `llc enable-subreg-liveness`, `llc enable-tail-merge`, `llc lsr-complexity-limit`, `llc lsr-drop-scaled-reg-for-vscale`, `llc lsr-drop-solution`, `llc lsr-enable-vscale-immediates`, `llc lsr-exp-narrow`, `llc lsr-insns-cost`, `llc lsr-preferred-addressing-mode`, `llc lsr-setupcost-depth-limit`, `llc lsr-term-fold`, `llc machine-sink-bfi`, `llc machine-sink-cycle-limit`, `llc machine-sink-load-blocks-threshold`, `llc machine-sink-load-instrs-threshold`, `llc machine-sink-split`, `llc misched`, `llc misched-bottomup`, `llc misched-cluster`, `llc misched-cyclicpath`, `llc misched-dcpl`, `llc misched-fusion`, `llc misched-limit`, `llc misched-postra`, `llc misched-postra-direction`, `llc misched-regpressure`, `llc misched-resource-cutoff`, `llc misched-topdown`, `llc regalloc`, `llc regalloc-enable-advisor`, `llc regalloc-enable-priority-advisor`, `llc regalloc-eviction-max-interference-cutoff`, `llc tail-dup-indirect-size`, `llc tail-dup-placement`, `llc tail-dup-placement-aggressive-threshold`, `llc tail-dup-placement-penalty`, `llc tail-dup-placement-threshold`, `llc tail-dup-pred-size`, `llc tail-dup-size`, `llc tail-dup-succ-size`, `llc tail-merge-size`, `llc tail-merge-threshold`, `opt enable-dfa-jump-thread`, `opt enable-gvn-hoist`, `opt enable-loop-distribute`, `opt enable-loop-flatten`, `opt enable-loop-versioning-licm`, `opt enable-loopinterchange`, `opt enable-unroll-and-jam`, `opt force-vector-interleave`, `opt force-vector-width`, `opt gvn-add-phi-translation`, `opt gvn-hoist-max-bbs`, `opt gvn-hoist-max-chain-length`, `opt gvn-hoist-max-depth`, `opt gvn-max-block-speculations`, `opt gvn-max-num-deps`, `opt gvn-max-num-insns`, `opt gvn-max-num-visited-insts`, `opt inline-call-penalty`, `opt inline-call-penalty-sm-change`, `opt inline-caller-superset-nobuiltin`, `opt inline-cold-callsite-threshold`, `opt inline-cost-full`, `opt inline-deferral`, `opt inline-deferral-scale`, `opt inline-enable-cost-benefit-analysis`, `opt inline-memaccess-cost`, `opt inline-priority-mode`, `opt inline-savings-multiplier`, `opt inline-savings-profitable-multiplier`, `opt inline-size-allowance`, `opt inline-synthetic-count`, `opt instcombine-guard-widening-window`, `opt instcombine-lower-dbg-declare`, `opt instcombine-max-copied-from-constant-users`, `opt instcombine-max-num-phis`, `opt instcombine-max-sink-users`, `opt instcombine-maxarray-size`, `opt instcombine-negator-enabled`, `opt jump-threading-across-loop-headers`, `opt jump-threading-implication-search-threshold`, `opt jump-threading-phi-threshold`, `opt jump-threading-threshold`, `opt licm-control-flow-hoisting`, `opt licm-force-thread-model-single`, `opt licm-max-num-uses-traversed`, `opt licm-mssa-max-acc-promotion`, `opt licm-mssa-optimization-cap`, `opt licm-versioning-max-depth-threshold`, `opt pragma-unroll-and-jam-threshold`, `opt simplifycfg-branch-fold-common-dest-vector-multiplier`, `opt simplifycfg-branch-fold-threshold`, `opt simplifycfg-hoist-common`, `opt simplifycfg-hoist-common-skip-limit`, `opt simplifycfg-hoist-cond-stores`, `opt simplifycfg-merge-compatible-invokes`, `opt simplifycfg-merge-cond-stores`, `opt simplifycfg-merge-cond-stores-aggressively`, `opt simplifycfg-require-and-preserve-domtree`, `opt simplifycfg-sink-common`, `opt slp-max-look-ahead-depth`, `opt slp-max-root-look-ahead-depth`, `opt slp-max-stride`, `opt slp-min-strided-loads`, `opt slp-optimize-identity-hor-reduction-ops`, `opt slp-recursion-max-depth`, `opt slp-revec`, `opt slp-schedule-budget`, `opt slp-vectorize-hor`, `opt slp-vectorize-hor-store`, `opt slp-vectorize-non-power-of-2`, `opt unroll-allow-loop-nests-peeling`, `opt unroll-allow-partial`, `opt unroll-allow-peeling`, `opt unroll-allow-remainder`, `opt unroll-and-jam-count`, `opt unroll-and-jam-threshold`, `opt unroll-full-max-count`, `opt unroll-max-count`, `opt unroll-max-iteration-count-to-analyze`, `opt unroll-max-percent-threshold-boost`, `opt unroll-max-upperbound`, `opt unroll-optsize-threshold`, `opt unroll-partial-threshold`, `opt unroll-peel-max-count`, `opt unroll-remainder`, `opt unroll-threshold`, `opt unroll-threshold-aggressive`, `opt unroll-threshold-default`, `opt vectorize-loops`, `opt vectorize-memory-check-threshold`, `opt vectorize-num-stores-pred`, `opt vectorize-scev-check-threshold`, `opt vectorize-use-legacy-cost-model`, `ptxas allow-expensive-optimizations`, `ptxas dont-merge-basicblocks`, `ptxas position-independent-code`, `ptxas register-usage-level`, `ptxas return-at-end`.

## Search result

Recommendation: **validated**, 1.2949x confirmed. Added flags: `opt --inlinehint-threshold=5200 --slp-max-reg-size=512`.

Full report (same format as autotuner): [RECOMMENDATION.md](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/LLVM19_kernel_results/results/llvm19-agent-tuned-large/flash_fwd_hdim160_fp16_sm80/search/reports/flash_fwd_hdim160_fp16_sm80/e0747e14578b/RECOMMENDATION.md).

## Comparison with nvcc

nvcc -O3, -std=c++17, -U__CUDA_NO_HALF_OPERATORS__, -U__CUDA_NO_HALF_CONVERSIONS__, -U__CUDA_NO_HALF2_OPERATORS__, -U__CUDA_NO_BFLOAT16_CONVERSIONS__, --expt-relaxed-constexpr, --expt-extended-lambda, --use_fast_math, `-arch=sm_86` (FlashAttention's setup.py flags; same -D macros as the clang build); compiled in 29 s. Direct paired timing on the confirmation shapes with full validation, 2 fresh processes each.

|Comparison              |Speedup    |Unseen shapes|
|------------------------|-----------|-------------|
|nvcc vs LLVM -O3 default|1.2951x    |1.3527x      |
|tuned LLVM vs nvcc      |**0.9987x**|0.9968x      |
