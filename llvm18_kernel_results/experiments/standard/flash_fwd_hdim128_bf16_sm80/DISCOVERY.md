# Option discovery: flash_fwd_hdim128_bf16_sm80

Pipeline: discover → screen → rank → search ([discovery.yaml](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/discovery.yaml)). Updated 2026-10-26 14:38:51.

## Summary

|Stage|Listed|Match filters|Options|Values|Changed binary|Unsafe|
|-----|------|-------------|-------|------|--------------|------|
|opt  |2209  |112          |108    |233   |29            |16    |
|llc  |2183  |59           |53     |96    |7             |0     |
|ptxas|13    |13           |13     |21    |15            |0     |

`Listed`: options the tool exposes; `Options`: options kept after the include/exclude filters that have candidate values; `Values`: candidate values (default omitted); `Changed binary` / `Unsafe`: values.

### Options tested

|Stage|Found|Screened|Values screened|Changed binary|Searched|
|-----|-----|--------|---------------|--------------|--------|
|opt  |108  |108     |233 of 233     |17            |6       |
|llc  |53   |53      |96 of 96       |5             |1       |
|ptxas|13   |13      |21 of 21       |8             |1       |

Screening budget 30.0 min (`screening.minutes`): 350 of 350 candidate values compiled in 1.6 min; every candidate was screened.

`Found`: options that pass the include/exclude filters and have candidate values. `Screened`: options with at least one value compiled; `Values screened` counts values. `Changed binary`: options with a value that changes the cubin. `Searched`: options given to the search (selected by ranking).

Screening: 350 compiles for 350 candidates (1.6 min, one candidate per compile, compile timeout 300 s; baseline cubin `23fc7f69fffc`).

## Ranking on the GPU

`Alone`: each candidate that changed the binary, measured alone against the default build (full validation + paired timing on the search workloads).
`On best`: every safe value of those options added to the best single flag `--inline-threshold=3600` (1.1606x alone), as speedup relative to that flag alone; `same` = the binary did not change. An option's score is the larger of the two.

|Flag                            |Stage|Alone       |On best    |Selected|
|--------------------------------|-----|------------|-----------|--------|
|--inline-threshold=3600         |opt  |1.1606x     |(best flag)|yes     |
|--inlinehint-threshold=5200     |opt  |1.1595x     |0.9991x    |yes     |
|--inline-threshold=14400        |opt  |1.1557x     |-          |yes     |
|--inline-threshold=57600        |opt  |1.1557x     |-          |yes     |
|--inlinehint-threshold=20800    |opt  |1.1557x     |0.9959x    |yes     |
|--inlinehint-threshold=83200    |opt  |1.1557x     |0.9959x    |yes     |
|--slp-min-reg-size=512          |opt  |1.0266x     |1.0286x    |yes     |
|--slp-max-vf=1                  |opt  |1.0228x     |1.0249x    |yes     |
|--slp-min-reg-size=2048         |opt  |1.0228x     |1.0249x    |yes     |
|--slp-threshold=16              |opt  |1.0228x     |1.0249x    |yes     |
|--vectorize-slp=false           |opt  |1.0228x     |1.0249x    |yes     |
|--disable-lsr=true              |llc  |0.9981x     |1.0030x    |yes     |
|--def-store-cache=cg            |ptxas|0.9976x     |1.0021x    |yes     |
|--force-store-cache=cg          |ptxas|0.9976x     |1.0021x    |        |
|--slp-max-reg-size=512          |opt  |1.0020x     |1.0012x    |        |
|--slp-max-reg-size=2048         |opt  |1.0020x     |1.0012x    |        |
|--disable-optimizer-constants   |ptxas|1.0013x     |0.9984x    |        |
|--simplifycfg-hoist-common=false|opt  |0.9997x     |1.0011x    |        |
|--extensible-whole-program      |ptxas|0.9115x     |1.0011x    |        |
|--preserve-relocs               |ptxas|1.0004x     |0.9990x    |        |
|--simplifycfg-max-small-block-  |opt  |1.0002x     |0.9944x    |        |
|size=2                          |     |            |           |        |
|--def-store-cache=cs            |ptxas|0.9995x     |1.0002x    |yes     |
|--force-store-cache=cs          |ptxas|0.9995x     |1.0002x    |        |
|--def-load-cache=cs             |ptxas|1.0000x     |0.9978x    |        |
|--force-load-cache=cs           |ptxas|1.0000x     |0.9978x    |        |
|--inline-instr-cost=80          |opt  |0.9994x     |0.8617x    |        |
|--lsr-exp-narrow=true           |llc  |0.9994x     |0.9979x    |        |
|--pragma-unroll-threshold=65536 |opt  |0.9992x     |0.9990x    |        |
|--pragma-unroll-threshold=262144|opt  |0.9992x     |0.9990x    |        |
|--pre-RA-sched=list-hybrid      |llc  |0.9992x     |0.9845x    |        |
|--nvptx-sched4reg=true          |llc  |0.9990x     |0.9841x    |        |
|--pre-RA-sched=list-burr        |llc  |0.9990x     |0.9841x    |        |
|--unroll-full-max-count=1       |opt  |0.9988x     |0.9988x    |        |
|--pre-RA-sched=list-ilp         |llc  |0.9987x     |0.9873x    |        |
|--enable-gvn-sink=true          |opt  |0.9931x     |0.9975x    |        |
|--def-load-cache=cg             |ptxas|0.9699x     |0.9961x    |        |
|--force-load-cache=cg           |ptxas|0.9699x     |0.9961x    |        |
|--slp-min-tree-size=12          |opt  |0.9951x     |0.9961x    |        |
|--slp-min-tree-size=48          |opt  |0.9951x     |0.9961x    |        |
|--slp-threshold=1               |opt  |0.9956x     |0.9961x    |yes     |
|--inline-instr-cost=1           |opt  |no effect   |0.9959x    |        |
|--unroll-force-peel-count=1     |opt  |0.9939x     |0.9669x    |        |
|--maxrregcount=232              |ptxas|0.9676x     |0.9727x    |        |
|--disable-nvptx-load-store-     |llc  |0.9677x     |0.9635x    |        |
|vectorizer=true                 |     |            |           |        |
|--maxrregcount=200              |ptxas|0.9186x     |0.9284x    |        |
|--unroll-force-peel-count=16    |opt  |0.9005x     |0.7759x    |        |
|--inline-instr-cost=20          |opt  |no effect   |0.8617x    |        |
|--maxrregcount=168              |ptxas|0.7176x     |0.7397x    |        |
|--maxrregcount=128              |ptxas|0.4775x     |0.4718x    |        |
|--unroll-count=16               |opt  |0.2518x     |0.2312x    |        |
|--pragma-unroll-threshold=4096  |opt  |wrong result|-          |        |
|--unroll-count=1                |opt  |wrong result|-          |        |
|--sroa-skip-mem2reg=true        |opt  |wrong result|-          |        |
|--inlinehint-threshold=81       |opt  |no effect   |same       |yes     |
|--inlinehint-threshold=1300     |opt  |no effect   |same       |yes     |
|--slp-max-reg-size=32           |opt  |no effect   |same       |        |
|--slp-max-vf=16                 |opt  |no effect   |same       |yes     |
|--slp-min-reg-size=32           |opt  |no effect   |same       |yes     |
|--slp-min-tree-size=1           |opt  |no effect   |same       |        |
|--unroll-full-max-count=16      |opt  |no effect   |same       |        |
|--simplifycfg-max-small-block-  |opt  |no effect   |same       |        |
|size=40                         |     |            |           |        |
|--simplifycfg-max-small-block-  |opt  |no effect   |same       |        |
|size=160                        |     |            |           |        |
|--pre-RA-sched=source           |llc  |no effect   |same       |        |

Selected for the search (up to 8 options whose best score is ≥ 0.99x): `opt:inline-threshold`, `opt:inlinehint-threshold`, `opt:slp-min-reg-size`, `opt:slp-max-vf`, `opt:slp-threshold`, `opt:vectorize-slp`, `llc:disable-lsr`, `ptxas:def-store-cache`. The search tries every candidate value of a selected option, except unsafe or wrong-result values, because a value can matter only in combination.

## Unsafe candidates (compile failure or timeout)

- `--unroll-max-upperbound=32` (opt): opt: failed: exit -2: /usr/lib/llvm-18/bin/opt
- `--unroll-max-upperbound=128` (opt): opt: failed: exit -2: /usr/lib/llvm-18/bin/opt
- `--unroll-optsize-threshold=1` (opt): opt: failed: exit -2: /usr/lib/llvm-18/bin/opt
- `--unroll-optsize-threshold=16` (opt): opt: failed: exit -2: /usr/lib/llvm-18/bin/opt
- `--unroll-partial-threshold=1` (opt): opt: failed: exit -2: /usr/lib/llvm-18/bin/opt
- `--unroll-partial-threshold=16` (opt): opt: failed: exit -2: /usr/lib/llvm-18/bin/opt
- `--unroll-peel-count=1` (opt): opt: failed: exit -2: /usr/lib/llvm-18/bin/opt
- `--unroll-peel-count=16` (opt): opt: failed: exit -2: /usr/lib/llvm-18/bin/opt
- `--gvn-max-num-insns=400` (opt): opt: failed: exit -2: /usr/lib/llvm-18/bin/opt
- `--gvn-max-num-insns=1600` (opt): opt: failed: exit -2: /usr/lib/llvm-18/bin/opt
- `--gvn-max-num-visited-insts=25` (opt): opt: failed: exit -2: /usr/lib/llvm-18/bin/opt
- `--gvn-max-num-visited-insts=400` (opt): opt: failed: exit -2: /usr/lib/llvm-18/bin/opt
- `--gvn-max-num-visited-insts=1600` (opt): opt: failed: exit -2: /usr/lib/llvm-18/bin/opt
- `--instcombine-code-sinking=false` (opt): opt: failed: exit -2: /usr/lib/llvm-18/bin/opt
- `--instcombine-guard-widening-window=1` (opt): opt: failed: exit -2: /usr/lib/llvm-18/bin/opt
- `--instcombine-guard-widening-window=12` (opt): opt: failed: exit -2: /usr/lib/llvm-18/bin/opt

## No effect on this file

136 options produced a bit-identical cubin for every value tried: `llc disable-sched-critical-path`, `llc disable-sched-cycles`, `llc disable-sched-hazard`, `llc disable-sched-height`, `llc disable-sched-live-uses`, `llc disable-sched-physreg-join`, `llc disable-sched-reg-pressure`, `llc disable-sched-stalls`, `llc disable-sched-vrcycle`, `llc early-ifcvt-limit`, `llc enable-misched`, `llc enable-post-misched`, `llc enable-subreg-liveness`, `llc enable-tail-merge`, `llc lsr-complexity-limit`, `llc lsr-drop-solution`, `llc lsr-insns-cost`, `llc lsr-preferred-addressing-mode`, `llc lsr-setupcost-depth-limit`, `llc lsr-term-fold`, `llc machine-sink-bfi`, `llc machine-sink-cycle-limit`, `llc machine-sink-load-blocks-threshold`, `llc machine-sink-load-instrs-threshold`, `llc machine-sink-split`, `llc misched`, `llc misched-bottomup`, `llc misched-cluster`, `llc misched-cyclicpath`, `llc misched-dcpl`, `llc misched-fusion`, `llc misched-limit`, `llc misched-postra`, `llc misched-regpressure`, `llc misched-resource-cutoff`, `llc misched-topdown`, `llc regalloc`, `llc regalloc-enable-advisor`, `llc regalloc-enable-priority-advisor`, `llc regalloc-eviction-max-interference-cutoff`, `llc tail-dup-indirect-size`, `llc tail-dup-placement`, `llc tail-dup-placement-aggressive-threshold`, `llc tail-dup-placement-penalty`, `llc tail-dup-placement-threshold`, `llc tail-dup-size`, `llc tail-merge-size`, `llc tail-merge-threshold`, `opt enable-dfa-jump-thread`, `opt enable-gvn-hoist`, `opt enable-loop-distribute`, `opt enable-loop-flatten`, `opt enable-loop-versioning-licm`, `opt enable-loopinterchange`, `opt enable-unroll-and-jam`, `opt extra-vectorizer-passes`, `opt force-vector-interleave`, `opt force-vector-width`, `opt gvn-add-phi-translation`, `opt gvn-hoist-max-bbs`, `opt gvn-hoist-max-chain-length`, `opt gvn-hoist-max-depth`, `opt gvn-max-block-speculations`, `opt gvn-max-num-deps`, `opt inline-call-penalty`, `opt inline-call-penalty-sm-change`, `opt inline-caller-superset-nobuiltin`, `opt inline-cold-callsite-threshold`, `opt inline-cost-full`, `opt inline-deferral`, `opt inline-deferral-scale`, `opt inline-enable-cost-benefit-analysis`, `opt inline-memaccess-cost`, `opt inline-priority-mode`, `opt inline-savings-multiplier`, `opt inline-savings-profitable-multiplier`, `opt inline-size-allowance`, `opt inline-synthetic-count`, `opt instcombine-lower-dbg-declare`, `opt instcombine-max-copied-from-constant-users`, `opt instcombine-max-num-phis`, `opt instcombine-max-sink-users`, `opt instcombine-maxarray-size`, `opt instcombine-negator-enabled`, `opt jump-threading-across-loop-headers`, `opt jump-threading-implication-search-threshold`, `opt jump-threading-phi-threshold`, `opt jump-threading-threshold`, `opt licm-control-flow-hoisting`, `opt licm-force-thread-model-single`, `opt licm-max-num-uses-traversed`, `opt licm-mssa-max-acc-promotion`, `opt licm-mssa-optimization-cap`, `opt licm-versioning-max-depth-threshold`, `opt pragma-unroll-and-jam-threshold`, `opt simplifycfg-branch-fold-common-dest-vector-multiplier`, `opt simplifycfg-branch-fold-threshold`, `opt simplifycfg-hoist-common-skip-limit`, `opt simplifycfg-hoist-cond-stores`, `opt simplifycfg-merge-compatible-invokes`, `opt simplifycfg-merge-cond-stores`, `opt simplifycfg-merge-cond-stores-aggressively`, `opt simplifycfg-require-and-preserve-domtree`, `opt simplifycfg-sink-common`, `opt slp-max-look-ahead-depth`, `opt slp-max-root-look-ahead-depth`, `opt slp-optimize-identity-hor-reduction-ops`, `opt slp-recursion-max-depth`, `opt slp-schedule-budget`, `opt slp-vectorize-hor`, `opt slp-vectorize-hor-store`, `opt sroa-strict-inbounds`, `opt unroll-allow-loop-nests-peeling`, `opt unroll-allow-partial`, `opt unroll-allow-peeling`, `opt unroll-allow-remainder`, `opt unroll-and-jam-count`, `opt unroll-and-jam-threshold`, `opt unroll-max-count`, `opt unroll-max-iteration-count-to-analyze`, `opt unroll-max-percent-threshold-boost`, `opt unroll-peel-max-count`, `opt unroll-remainder`, `opt unroll-revisit-child-loops`, `opt unroll-threshold`, `opt unroll-threshold-aggressive`, `opt unroll-threshold-default`, `opt vectorize-loops`, `opt vectorize-memory-check-threshold`, `opt vectorize-num-stores-pred`, `opt vectorize-scev-check-threshold`, `ptxas allow-expensive-optimizations`, `ptxas dont-merge-basicblocks`, `ptxas position-independent-code`, `ptxas register-usage-level`, `ptxas return-at-end`.

## Search result

Recommendation: **validated**, 1.2981x confirmed. Added flags: `opt --inline-threshold=3600 --slp-min-reg-size=512; llc --disable-lsr=true`.

Full report (same format as autotuner): [RECOMMENDATION.md](/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/llvm18_kernel_results/experiments/standard/flash_fwd_hdim128_bf16_sm80/search/reports/flash_fwd_hdim128_bf16_sm80/6b8ff71a918c/RECOMMENDATION.md).

## Comparison with nvcc

nvcc -O3, -std=c++17, -U__CUDA_NO_HALF_OPERATORS__, -U__CUDA_NO_HALF_CONVERSIONS__, -U__CUDA_NO_HALF2_OPERATORS__, -U__CUDA_NO_BFLOAT16_CONVERSIONS__, --expt-relaxed-constexpr, --expt-extended-lambda, --use_fast_math, `-arch=sm_86` (FlashAttention's setup.py flags; same -D macros as the clang build); compiled in 28 s. Direct paired timing on the confirmation shapes with full validation, 2 fresh processes each.

|Comparison              |Speedup    |Unseen shapes|
|------------------------|-----------|-------------|
|nvcc vs LLVM -O3 default|1.3187x    |1.3716x      |
|tuned LLVM vs nvcc      |**0.9848x**|0.9838x      |
