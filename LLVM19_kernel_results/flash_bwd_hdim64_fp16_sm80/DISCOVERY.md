# Option discovery: flash_bwd_hdim64_fp16_sm80

Pipeline: discover → screen → rank → search ([discovery.yaml](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/discovery.yaml)). Updated 2026-10-28 15:27:24.

## Summary

|Stage|Listed|Match filters|Options|Values|Changed binary|Unsafe|
|-----|------|-------------|-------|------|--------------|------|
|opt  |2310  |117          |112    |241   |35            |1     |
|llc  |2153  |61           |60     |109   |12            |0     |
|ptxas|13    |13           |13     |21    |16            |0     |

`Listed`: options the tool exposes; `Options`: options kept after the include/exclude filters that have candidate values; `Values`: candidate values (default omitted); `Changed binary` / `Unsafe`: values.

### Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |112  |112     |241 of 241     |21            |7       |
|llc  |60   |60      |109 of 109     |9             |1       |
|ptxas|13   |13      |21 of 21       |9             |0       |

Screening budget 90.0 min (`screening.minutes`): 371 of 371 candidate values compiled in 13.0 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

Screening: 371 compiles for 371 candidates (13.0 min, one candidate per compile, compile timeout 456 s; baseline cubin `3506571d584f`).

## Ranking on the GPU

`Alone`: each candidate that changed the binary, measured alone against the default build (full validation + paired timing on the search workloads).
`On best`: every safe value of those options added to the best single flag `--inline-threshold=3600` (1.5690x alone), as speedup relative to that flag alone; `same` = the binary did not change. An option's score is the larger of the two.

|Flag                              |Stage|Alone       |On best    |Selected|
|----------------------------------|-----|------------|-----------|--------|
|--inline-threshold=3600           |opt  |1.5690x     |(best flag)|yes     |
|--inline-threshold=14400          |opt  |1.5690x     |-          |yes     |
|--inline-threshold=57600          |opt  |1.5690x     |-          |yes     |
|--inlinehint-threshold=5200       |opt  |1.5690x     |same       |yes     |
|--inlinehint-threshold=20800      |opt  |1.5690x     |same       |yes     |
|--inlinehint-threshold=83200      |opt  |1.5690x     |same       |yes     |
|--inline-instr-cost=1             |opt  |1.3022x     |same       |yes     |
|--slp-max-vf=1                    |opt  |1.0491x     |1.0785x    |yes     |
|--slp-min-reg-size=512            |opt  |1.0491x     |1.0785x    |yes     |
|--slp-min-reg-size=2048           |opt  |1.0491x     |1.0785x    |yes     |
|--slp-threshold=16                |opt  |1.0491x     |1.0785x    |yes     |
|--vectorize-slp=false             |opt  |1.0491x     |1.0785x    |yes     |
|--disable-nvptx-load-store-       |llc  |1.0250x     |1.0343x    |yes     |
|vectorizer=true                   |     |            |           |        |
|--pre-RA-sched=list-hybrid        |llc  |1.0086x     |1.0003x    |        |
|--nvptx-sched4reg=true            |llc  |1.0060x     |0.9905x    |        |
|--pre-RA-sched=list-burr          |llc  |1.0060x     |0.9905x    |        |
|--def-store-cache=cs              |ptxas|0.9991x     |1.0053x    |        |
|--force-store-cache=cs            |ptxas|0.9991x     |1.0053x    |        |
|--pre-RA-sched=list-ilp           |llc  |1.0030x     |0.9953x    |        |
|--tail-dup-size=32                |llc  |0.9971x     |1.0022x    |        |
|--tail-dup-size=8                 |llc  |no effect   |1.0022x    |        |
|--def-store-cache=cg              |ptxas|0.9971x     |1.0014x    |        |
|--force-store-cache=cg            |ptxas|0.9971x     |1.0014x    |        |
|--inline-memaccess-cost=16        |opt  |0.9973x     |1.0003x    |        |
|--instcombine-code-sinking=false  |opt  |0.9974x     |1.0003x    |        |
|--slp-max-reg-size=512            |opt  |0.9973x     |1.0003x    |        |
|--slp-max-reg-size=2048           |opt  |0.9973x     |1.0003x    |        |
|--lsr-complexity-limit=262140     |llc  |0.9970x     |1.0001x    |        |
|--lsr-complexity-limit=1048560    |llc  |0.9970x     |1.0001x    |        |
|--lsr-preferred-addressing-       |llc  |0.9970x     |1.0001x    |        |
|mode=postindexed                  |     |            |           |        |
|--extra-vectorizer-passes=true    |opt  |0.9999x     |same       |        |
|--unroll-threshold-aggressive=4800|opt  |0.9978x     |0.9995x    |        |
|--disable-lsr=true                |llc  |0.9976x     |0.9994x    |        |
|--instcombine-negator-            |opt  |0.9984x     |0.9959x    |        |
|enabled=false                     |     |            |           |        |
|--disable-optimizer-constants     |ptxas|0.9980x     |0.9983x    |        |
|--simplifycfg-hoist-common=false  |opt  |0.9980x     |same       |        |
|--lsr-exp-narrow=true             |llc  |0.9974x     |0.9961x    |        |
|--lsr-setupcost-depth-limit=1     |llc  |0.9972x     |0.9955x    |        |
|--def-load-cache=cs               |ptxas|0.9971x     |0.9932x    |        |
|--force-load-cache=cs             |ptxas|0.9971x     |0.9932x    |        |
|--preserve-relocs                 |ptxas|0.9971x     |0.9907x    |        |
|--simplifycfg-sink-common=false   |opt  |0.9954x     |0.9968x    |        |
|--instcombine-max-sink-users=8    |opt  |0.9968x     |0.9956x    |        |
|--inlinehint-threshold=81         |opt  |0.9967x     |same       |yes     |
|--unroll-threshold-aggressive=1200|opt  |0.9964x     |0.9928x    |        |
|--extensible-whole-program        |ptxas|0.9958x     |0.9894x    |        |
|--def-load-cache=cg               |ptxas|0.9929x     |0.9953x    |        |
|--force-load-cache=cg             |ptxas|0.9929x     |0.9953x    |        |
|--register-usage-level=10         |ptxas|0.9947x     |0.9921x    |        |
|--maxrregcount=232                |ptxas|0.9778x     |0.9906x    |        |
|--slp-min-tree-size=12            |opt  |0.9900x     |0.9776x    |        |
|--slp-min-tree-size=48            |opt  |0.9900x     |0.9776x    |        |
|--slp-threshold=1                 |opt  |0.9899x     |0.9838x    |yes     |
|--unroll-force-peel-count=1       |opt  |0.9618x     |0.9864x    |        |
|--maxrregcount=200                |ptxas|0.8940x     |0.9210x    |        |
|--maxrregcount=168                |ptxas|0.7590x     |0.8200x    |        |
|--unroll-force-peel-count=16      |opt  |0.7832x     |0.5839x    |        |
|--inline-instr-cost=20            |opt  |0.7266x     |0.6373x    |yes     |
|--inline-instr-cost=80            |opt  |0.7009x     |0.6356x    |yes     |
|--maxrregcount=128                |ptxas|0.6539x     |0.6493x    |        |
|--unroll-count=16                 |opt  |0.4974x     |0.4539x    |        |
|--unroll-count=1                  |opt  |wrong result|-          |        |
|--unroll-peel-count=1             |opt  |wrong result|-          |        |
|--sroa-skip-mem2reg=true          |opt  |wrong result|-          |        |
|--inlinehint-threshold=1300       |opt  |no effect   |same       |yes     |
|--inline-memaccess-cost=1         |opt  |no effect   |same       |        |
|--slp-max-reg-size=32             |opt  |no effect   |same       |        |
|--slp-max-vf=16                   |opt  |no effect   |same       |yes     |
|--slp-min-reg-size=32             |opt  |no effect   |same       |yes     |
|--slp-min-tree-size=1             |opt  |no effect   |same       |        |
|--unroll-threshold-aggressive=75  |opt  |no effect   |same       |        |
|--instcombine-max-sink-users=128  |opt  |no effect   |same       |        |
|--instcombine-max-sink-users=512  |opt  |no effect   |same       |        |
|--tail-dup-size=1                 |llc  |no effect   |same       |        |
|--lsr-complexity-limit=16383      |llc  |no effect   |same       |        |
|--lsr-preferred-addressing-       |llc  |no effect   |same       |        |
|mode=preindexed                   |     |            |           |        |
|--lsr-setupcost-depth-limit=28    |llc  |no effect   |same       |        |
|--lsr-setupcost-depth-limit=112   |llc  |no effect   |same       |        |
|--pre-RA-sched=source             |llc  |no effect   |same       |        |
|--register-usage-level=0          |ptxas|no effect   |same       |        |

Selected for the search (up to 8 options whose best score is ≥ 0.99x): `opt:inline-threshold`, `opt:inlinehint-threshold`, `opt:inline-instr-cost`, `opt:slp-max-vf`, `opt:slp-min-reg-size`, `opt:slp-threshold`, `opt:vectorize-slp`, `llc:disable-nvptx-load-store-vectorizer`. The search tries every candidate value of a selected option, except unsafe or wrong-result values, because a value can matter only in combination.

## Unsafe candidates (compile failure or timeout)

- `--unroll-peel-count=16` (opt): opt: timeout: exceeded 456s

## No effect on this file

146 options produced a bit-identical cubin for every value tried: `llc disable-sched-critical-path`, `llc disable-sched-cycles`, `llc disable-sched-hazard`, `llc disable-sched-height`, `llc disable-sched-live-uses`, `llc disable-sched-physreg-join`, `llc disable-sched-reg-pressure`, `llc disable-sched-stalls`, `llc disable-sched-vrcycle`, `llc early-ifcvt-limit`, `llc enable-misched`, `llc enable-post-misched`, `llc enable-subreg-liveness`, `llc enable-tail-merge`, `llc lsr-drop-scaled-reg-for-vscale`, `llc lsr-drop-solution`, `llc lsr-enable-vscale-immediates`, `llc lsr-insns-cost`, `llc lsr-term-fold`, `llc machine-sink-bfi`, `llc machine-sink-cycle-limit`, `llc machine-sink-load-blocks-threshold`, `llc machine-sink-load-instrs-threshold`, `llc machine-sink-split`, `llc misched`, `llc misched-bottomup`, `llc misched-cluster`, `llc misched-cyclicpath`, `llc misched-dcpl`, `llc misched-fusion`, `llc misched-limit`, `llc misched-postra`, `llc misched-postra-direction`, `llc misched-regpressure`, `llc misched-resource-cutoff`, `llc misched-topdown`, `llc nvptx-prec-divf32`, `llc nvptx-prec-sqrtf32`, `llc regalloc`, `llc regalloc-enable-advisor`, `llc regalloc-enable-priority-advisor`, `llc regalloc-eviction-max-interference-cutoff`, `llc tail-dup-indirect-size`, `llc tail-dup-placement`, `llc tail-dup-placement-aggressive-threshold`, `llc tail-dup-placement-penalty`, `llc tail-dup-placement-threshold`, `llc tail-dup-pred-size`, `llc tail-dup-succ-size`, `llc tail-merge-size`, `llc tail-merge-threshold`, `opt enable-dfa-jump-thread`, `opt enable-gvn-hoist`, `opt enable-gvn-sink`, `opt enable-loop-distribute`, `opt enable-loop-flatten`, `opt enable-loop-versioning-licm`, `opt enable-loopinterchange`, `opt enable-unroll-and-jam`, `opt force-vector-interleave`, `opt force-vector-width`, `opt gvn-add-phi-translation`, `opt gvn-hoist-max-bbs`, `opt gvn-hoist-max-chain-length`, `opt gvn-hoist-max-depth`, `opt gvn-max-block-speculations`, `opt gvn-max-num-deps`, `opt gvn-max-num-insns`, `opt gvn-max-num-visited-insts`, `opt inline-call-penalty`, `opt inline-call-penalty-sm-change`, `opt inline-caller-superset-nobuiltin`, `opt inline-cold-callsite-threshold`, `opt inline-cost-full`, `opt inline-deferral`, `opt inline-deferral-scale`, `opt inline-enable-cost-benefit-analysis`, `opt inline-priority-mode`, `opt inline-savings-multiplier`, `opt inline-savings-profitable-multiplier`, `opt inline-size-allowance`, `opt inline-synthetic-count`, `opt instcombine-guard-widening-window`, `opt instcombine-lower-dbg-declare`, `opt instcombine-max-copied-from-constant-users`, `opt instcombine-max-num-phis`, `opt instcombine-maxarray-size`, `opt jump-threading-across-loop-headers`, `opt jump-threading-implication-search-threshold`, `opt jump-threading-phi-threshold`, `opt jump-threading-threshold`, `opt licm-control-flow-hoisting`, `opt licm-force-thread-model-single`, `opt licm-max-num-uses-traversed`, `opt licm-mssa-max-acc-promotion`, `opt licm-mssa-optimization-cap`, `opt licm-versioning-max-depth-threshold`, `opt pragma-unroll-and-jam-threshold`, `opt pragma-unroll-threshold`, `opt simplifycfg-branch-fold-common-dest-vector-multiplier`, `opt simplifycfg-branch-fold-threshold`, `opt simplifycfg-hoist-common-skip-limit`, `opt simplifycfg-hoist-cond-stores`, `opt simplifycfg-max-small-block-size`, `opt simplifycfg-merge-compatible-invokes`, `opt simplifycfg-merge-cond-stores`, `opt simplifycfg-merge-cond-stores-aggressively`, `opt simplifycfg-require-and-preserve-domtree`, `opt slp-max-look-ahead-depth`, `opt slp-max-root-look-ahead-depth`, `opt slp-max-stride`, `opt slp-min-strided-loads`, `opt slp-optimize-identity-hor-reduction-ops`, `opt slp-recursion-max-depth`, `opt slp-revec`, `opt slp-schedule-budget`, `opt slp-vectorize-hor`, `opt slp-vectorize-hor-store`, `opt slp-vectorize-non-power-of-2`, `opt unroll-allow-loop-nests-peeling`, `opt unroll-allow-partial`, `opt unroll-allow-peeling`, `opt unroll-allow-remainder`, `opt unroll-and-jam-count`, `opt unroll-and-jam-threshold`, `opt unroll-full-max-count`, `opt unroll-max-count`, `opt unroll-max-iteration-count-to-analyze`, `opt unroll-max-percent-threshold-boost`, `opt unroll-max-upperbound`, `opt unroll-optsize-threshold`, `opt unroll-partial-threshold`, `opt unroll-peel-max-count`, `opt unroll-remainder`, `opt unroll-revisit-child-loops`, `opt unroll-threshold`, `opt unroll-threshold-default`, `opt vectorize-loops`, `opt vectorize-memory-check-threshold`, `opt vectorize-num-stores-pred`, `opt vectorize-scev-check-threshold`, `opt vectorize-use-legacy-cost-model`, `ptxas allow-expensive-optimizations`, `ptxas dont-merge-basicblocks`, `ptxas position-independent-code`, `ptxas return-at-end`.

## Search result

Recommendation: **validated**, 1.7421x confirmed. Added flags: `opt --inline-threshold=3600 --slp-max-vf=1`.

Full report (same format as autotuner): [RECOMMENDATION.md](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/LLVM19_kernel_results/flash_bwd_hdim64_fp16_sm80/search/reports/flash_bwd_hdim64_fp16_sm80/840ffd7d1298/RECOMMENDATION.md).

## Comparison with nvcc

nvcc -O3, -std=c++17, -U__CUDA_NO_HALF_OPERATORS__, -U__CUDA_NO_HALF_CONVERSIONS__, -U__CUDA_NO_HALF2_OPERATORS__, -U__CUDA_NO_BFLOAT16_CONVERSIONS__, --expt-relaxed-constexpr, --expt-extended-lambda, --use_fast_math, `-arch=sm_86` (FlashAttention's setup.py flags; same -D macros as the clang build); compiled in 38 s. Direct paired timing on the confirmation shapes with full validation, 2 fresh processes each.

|Comparison              |Speedup    |Unseen shapes|
|------------------------|-----------|-------------|
|nvcc vs LLVM -O3 default|1.8530x    |1.8726x      |
|tuned LLVM vs nvcc      |**0.9442x**|0.9438x      |
