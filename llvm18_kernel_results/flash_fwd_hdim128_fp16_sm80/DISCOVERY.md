# Option discovery: flash_fwd_hdim128_fp16_sm80

Pipeline: discover → screen → rank → search ([discovery.yaml](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/discovery.yaml)). Updated 2026-10-26 10:58:31.

## Summary

|Stage|Listed|Match filters|Options|Values|Changed binary|Unsafe|
|-----|------|-------------|-------|------|--------------|------|
|opt  |2209  |112          |108    |229   |27            |1     |
|llc  |2183  |49           |43     |82    |4             |0     |
|ptxas|13    |13           |13     |21    |15            |0     |

`Listed`: options the tool exposes; `Options`: options kept after the include/exclude filters that have candidate values; `Values`: candidate values (default omitted); `Changed binary` / `Unsafe`: values.

### Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |108     |229 of 229     |19            |6       |
|llc  |43   |43      |82 of 82       |4             |0       |
|ptxas|13   |13      |21 of 21       |8             |2       |

Screening budget 30.0 min (`screening.minutes`): 332 of 332 candidate values compiled in 0.1 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

Screening: 332 compiles for 332 candidates (0.1 min, one candidate per compile, compile timeout 300 s; baseline cubin `4655f502c14f`).

## Ranking on the GPU

`Alone`: each candidate that changed the binary, measured alone against the default build (full validation + paired timing on the search workloads).
`On best`: every safe value of those options added to the best single flag `--inline-threshold=3600` (1.1598x alone), as speedup relative to that flag alone; `same` = the binary did not change. An option's score is the larger of the two.

|Flag                            |Stage|Alone       |On best    |Selected|
|--------------------------------|-----|------------|-----------|--------|
|--inline-threshold=3600         |opt  |1.1598x     |(best flag)|yes     |
|--inlinehint-threshold=5200     |opt  |1.1586x     |0.9989x    |yes     |
|--slp-min-reg-size=512          |opt  |1.0260x     |1.0278x    |yes     |
|--slp-max-vf=1                  |opt  |1.0199x     |1.0256x    |yes     |
|--slp-min-reg-size=2048         |opt  |1.0199x     |1.0256x    |yes     |
|--slp-threshold=16              |opt  |1.0199x     |1.0256x    |yes     |
|--vectorize-slp=false           |opt  |1.0199x     |1.0256x    |yes     |
|--def-store-cache=cg            |ptxas|1.0026x     |1.0003x    |yes     |
|--force-store-cache=cg          |ptxas|1.0026x     |1.0003x    |yes     |
|--simplifycfg-max-small-block-  |opt  |1.0024x     |1.0003x    |        |
|size=2                          |     |            |           |        |
|--pragma-unroll-threshold=65536 |opt  |0.9974x     |1.0024x    |        |
|--pragma-unroll-threshold=262144|opt  |0.9974x     |1.0024x    |        |
|--instcombine-code-sinking=false|opt  |0.9995x     |1.0015x    |        |
|--preserve-relocs               |ptxas|1.0003x     |1.0007x    |        |
|--def-load-cache=cs             |ptxas|1.0005x     |0.9995x    |        |
|--force-load-cache=cs           |ptxas|1.0005x     |0.9995x    |        |
|--unroll-full-max-count=1       |opt  |0.9990x     |1.0004x    |        |
|--enable-gvn-sink=true          |opt  |0.9953x     |1.0002x    |        |
|--def-store-cache=cs            |ptxas|0.9999x     |0.9968x    |yes     |
|--force-store-cache=cs          |ptxas|0.9999x     |0.9968x    |yes     |
|--lsr-exp-narrow=true           |llc  |0.9973x     |0.9998x    |        |
|--disable-optimizer-constants   |ptxas|0.9997x     |0.9990x    |        |
|--disable-lsr=true              |llc  |0.9994x     |0.9996x    |        |
|--slp-max-reg-size=512          |opt  |0.9990x     |0.9991x    |        |
|--slp-max-reg-size=2048         |opt  |0.9990x     |0.9991x    |        |
|--slp-threshold=1               |opt  |0.9947x     |0.9990x    |yes     |
|--simplifycfg-hoist-common=false|opt  |0.9988x     |0.9988x    |        |
|--nvptx-sched4reg=true          |llc  |0.9985x     |0.9867x    |        |
|--inline-instr-cost=1           |opt  |no effect   |0.9980x    |        |
|--inline-instr-cost=80          |opt  |0.9978x     |0.8622x    |        |
|--slp-min-tree-size=12          |opt  |0.9969x     |0.9968x    |        |
|--slp-min-tree-size=48          |opt  |0.9969x     |0.9968x    |        |
|--def-load-cache=cg             |ptxas|0.9686x     |0.9961x    |        |
|--force-load-cache=cg           |ptxas|0.9686x     |0.9961x    |        |
|--unroll-force-peel-count=1     |opt  |0.9927x     |0.9642x    |        |
|--extensible-whole-program      |ptxas|0.9097x     |0.9926x    |        |
|--maxrregcount=232              |ptxas|0.9679x     |0.9787x    |        |
|--disable-nvptx-load-store-     |llc  |0.9665x     |0.9655x    |        |
|vectorizer=true                 |     |            |           |        |
|--maxrregcount=200              |ptxas|0.9169x     |0.9264x    |        |
|--unroll-force-peel-count=16    |opt  |0.9025x     |0.7782x    |        |
|--inline-instr-cost=20          |opt  |no effect   |0.8622x    |        |
|--maxrregcount=168              |ptxas|0.7232x     |0.7450x    |        |
|--maxrregcount=128              |ptxas|0.4724x     |0.4733x    |        |
|--unroll-count=16               |opt  |0.2493x     |0.2250x    |        |
|--pragma-unroll-threshold=4096  |opt  |wrong result|-          |        |
|--unroll-count=1                |opt  |wrong result|-          |        |
|--unroll-peel-count=1           |opt  |wrong result|-          |        |
|--sroa-skip-mem2reg=true        |opt  |wrong result|-          |        |
|--inlinehint-threshold=81       |opt  |no effect   |same       |yes     |
|--inlinehint-threshold=1300     |opt  |no effect   |same       |yes     |
|--unroll-full-max-count=16      |opt  |no effect   |same       |        |
|--slp-max-reg-size=32           |opt  |no effect   |same       |        |
|--slp-max-vf=16                 |opt  |no effect   |same       |yes     |
|--slp-min-reg-size=32           |opt  |no effect   |same       |yes     |
|--slp-min-tree-size=1           |opt  |no effect   |same       |        |
|--simplifycfg-max-small-block-  |opt  |no effect   |same       |        |
|size=40                         |     |            |           |        |
|--simplifycfg-max-small-block-  |opt  |no effect   |same       |        |
|size=160                        |     |            |           |        |

Selected for the search (up to 8 options whose best score is ≥ 0.99x): `opt:inline-threshold`, `opt:inlinehint-threshold`, `opt:slp-min-reg-size`, `opt:slp-max-vf`, `opt:slp-threshold`, `opt:vectorize-slp`, `ptxas:def-store-cache`, `ptxas:force-store-cache`. The search tries every candidate value of a selected option, except unsafe or wrong-result values, because a value can matter only in combination.

## Unsafe candidates (compile failure or timeout)

- `--unroll-peel-count=16` (opt): opt: timeout: exceeded 300s

## No effect on this file

133 options produced a bit-identical cubin for every value tried: `llc early-ifcvt-limit`, `llc enable-misched`, `llc enable-post-misched`, `llc enable-subreg-liveness`, `llc enable-tail-merge`, `llc lsr-complexity-limit`, `llc lsr-drop-solution`, `llc lsr-insns-cost`, `llc lsr-preferred-addressing-mode`, `llc lsr-setupcost-depth-limit`, `llc lsr-term-fold`, `llc machine-sink-bfi`, `llc machine-sink-cycle-limit`, `llc machine-sink-load-blocks-threshold`, `llc machine-sink-load-instrs-threshold`, `llc machine-sink-split`, `llc misched`, `llc misched-bottomup`, `llc misched-cluster`, `llc misched-cyclicpath`, `llc misched-dcpl`, `llc misched-fusion`, `llc misched-limit`, `llc misched-postra`, `llc misched-regpressure`, `llc misched-resource-cutoff`, `llc misched-topdown`, `llc regalloc`, `llc regalloc-enable-advisor`, `llc regalloc-enable-priority-advisor`, `llc regalloc-eviction-max-interference-cutoff`, `llc tail-dup-indirect-size`, `llc tail-dup-placement`, `llc tail-dup-placement-aggressive-threshold`, `llc tail-dup-placement-penalty`, `llc tail-dup-placement-threshold`, `llc tail-dup-size`, `llc tail-merge-size`, `llc tail-merge-threshold`, `opt enable-dfa-jump-thread`, `opt enable-gvn-hoist`, `opt enable-loop-distribute`, `opt enable-loop-flatten`, `opt enable-loop-versioning-licm`, `opt enable-loopinterchange`, `opt enable-unroll-and-jam`, `opt extra-vectorizer-passes`, `opt force-vector-interleave`, `opt force-vector-width`, `opt gvn-add-phi-translation`, `opt gvn-hoist-max-bbs`, `opt gvn-hoist-max-chain-length`, `opt gvn-hoist-max-depth`, `opt gvn-max-block-speculations`, `opt gvn-max-num-deps`, `opt gvn-max-num-insns`, `opt gvn-max-num-visited-insts`, `opt inline-call-penalty`, `opt inline-call-penalty-sm-change`, `opt inline-caller-superset-nobuiltin`, `opt inline-cold-callsite-threshold`, `opt inline-cost-full`, `opt inline-deferral`, `opt inline-deferral-scale`, `opt inline-enable-cost-benefit-analysis`, `opt inline-memaccess-cost`, `opt inline-priority-mode`, `opt inline-savings-multiplier`, `opt inline-savings-profitable-multiplier`, `opt inline-size-allowance`, `opt inline-synthetic-count`, `opt instcombine-guard-widening-window`, `opt instcombine-lower-dbg-declare`, `opt instcombine-max-copied-from-constant-users`, `opt instcombine-max-num-phis`, `opt instcombine-max-sink-users`, `opt instcombine-maxarray-size`, `opt instcombine-negator-enabled`, `opt jump-threading-across-loop-headers`, `opt jump-threading-implication-search-threshold`, `opt jump-threading-phi-threshold`, `opt jump-threading-threshold`, `opt licm-control-flow-hoisting`, `opt licm-force-thread-model-single`, `opt licm-max-num-uses-traversed`, `opt licm-mssa-max-acc-promotion`, `opt licm-mssa-optimization-cap`, `opt licm-versioning-max-depth-threshold`, `opt pragma-unroll-and-jam-threshold`, `opt simplifycfg-branch-fold-common-dest-vector-multiplier`, `opt simplifycfg-branch-fold-threshold`, `opt simplifycfg-hoist-common-skip-limit`, `opt simplifycfg-hoist-cond-stores`, `opt simplifycfg-merge-compatible-invokes`, `opt simplifycfg-merge-cond-stores`, `opt simplifycfg-merge-cond-stores-aggressively`, `opt simplifycfg-require-and-preserve-domtree`, `opt simplifycfg-sink-common`, `opt slp-max-look-ahead-depth`, `opt slp-max-root-look-ahead-depth`, `opt slp-optimize-identity-hor-reduction-ops`, `opt slp-recursion-max-depth`, `opt slp-schedule-budget`, `opt slp-vectorize-hor`, `opt slp-vectorize-hor-store`, `opt sroa-strict-inbounds`, `opt unroll-allow-loop-nests-peeling`, `opt unroll-allow-partial`, `opt unroll-allow-peeling`, `opt unroll-allow-remainder`, `opt unroll-and-jam-count`, `opt unroll-and-jam-threshold`, `opt unroll-max-count`, `opt unroll-max-iteration-count-to-analyze`, `opt unroll-max-percent-threshold-boost`, `opt unroll-max-upperbound`, `opt unroll-optsize-threshold`, `opt unroll-partial-threshold`, `opt unroll-peel-max-count`, `opt unroll-remainder`, `opt unroll-revisit-child-loops`, `opt unroll-threshold`, `opt unroll-threshold-aggressive`, `opt unroll-threshold-default`, `opt vectorize-loops`, `opt vectorize-memory-check-threshold`, `opt vectorize-num-stores-pred`, `opt vectorize-scev-check-threshold`, `ptxas allow-expensive-optimizations`, `ptxas dont-merge-basicblocks`, `ptxas position-independent-code`, `ptxas register-usage-level`, `ptxas return-at-end`.

## Search result

Recommendation: **validated**, 1.2846x confirmed. Added flags: `opt --inline-threshold=3600 --slp-min-reg-size=512`.

Full report (same format as autotuner): [RECOMMENDATION.md](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/llvm18_kernel_results/flash_fwd_hdim128_fp16_sm80/search/reports/flash_fwd_hdim128_fp16_sm80/b3511568505d/RECOMMENDATION.md).

## Comparison with nvcc

nvcc -O3, -std=c++17, -U__CUDA_NO_HALF_OPERATORS__, -U__CUDA_NO_HALF_CONVERSIONS__, -U__CUDA_NO_HALF2_OPERATORS__, -U__CUDA_NO_BFLOAT16_CONVERSIONS__, --expt-relaxed-constexpr, --expt-extended-lambda, --use_fast_math, `-arch=sm_86` (FlashAttention's setup.py flags; same -D macros as the clang build); compiled in 30 s. Direct paired timing on the confirmation shapes with full validation, 2 fresh processes each.

|Comparison               |Speedup    |Unseen shapes|
|-------------------------|-----------|-------------|
|nvcc vs clang -O3 default|1.3170x    |1.3684x      |
|tuned clang vs nvcc      |**0.9787x**|0.9769x      |
