# BF16 D96: targeted integer-offset rematerialization

Run status: **completed**. Compiler builds, paired GPU measurements and Nsight confirmation ran in `fa2:0.0` on 2026-11-16.

The isolated pass measures **1.000346×** versus the saved tuned LLVM build and **0.996137× NVCC** over the full 18-benchmark suite. Spill removal is verified, but the runtime effect is small and varies by shape. This experiment has not replaced the saved recommendation or been added to the agent's default pipeline choices.

## What the pass changes

`fa-offset-remat` duplicates block-index × immutable-parameter stride address chains in later basic blocks. Its own cleanup deletes only dead address chains left by those rewrites. It does not narrow global pointers, change floating-point arithmetic, move memory operations across barriers, or copy loads from global/shared memory.

The tested scope is kernel names containing `ILi96ELi128`, block index `y`, byval parameter fields at byte offsets `32,40` (the observed K/V batch-stride fields in this FA2 version), with an eight-instruction clone limit. Stride reloads require simple non-atomic/non-volatile loads from a `readonly nocapture byval` argument. Other parameter layouts require rechecking field offsets.

The selected non-causal aligned kernel's static stack frame falls from **8 bytes to 0**. Registers remain **255**; this is spill avoidance rather than a demonstrated occupancy increase.

## Independent confirmations

Each row uses a fresh evaluator process, 51 alternating paired rounds and 100 calls per CUDA graph, with the unchanged full correctness validator and extended workloads. These shapes were already inspected during diagnosis and are not claimed as unseen holdout data.

|Baseline|Run|Speedup  |Stable|
|--------|---|---------|------|
|tuned   |1  |1.000252×|Y     |
|tuned   |2  |1.000360×|Y     |
|tuned   |3  |1.000424×|Y     |
|nvcc    |1  |0.995975×|Y     |
|nvcc    |2  |0.996178×|Y     |
|nvcc    |3  |0.996258×|Y     |

## Shape-dependent effect

Speedups are geometric means of the three runs' median paired speedups; slowdowns remain below one. Rows below cover all 18 benchmarks. Shapes are `(B,Sq,Sk,H)`; D=96, BF16.

|B,Sq,Sk,H    |Causal|Vs tuned|Vs NVCC |NVCC µs|Pass µs|
|-------------|------|--------|--------|-------|-------|
|1,1024,1024,8|N     |0.99655×|0.99716×|64.272 |64.466 |
|2,128,128,8  |N     |0.99689×|0.99283×|10.485 |10.564 |
|1,2048,2048,8|N     |0.99701×|0.99287×|227.465|229.086|
|1,1024,128,8 |N     |0.99731×|0.99716×|11.250 |11.279 |
|2,512,512,8  |N     |0.99823×|0.99699×|34.260 |34.365 |
|1,1024,128,8 |Y     |0.99911×|1.00931×|6.920  |6.858  |
|1,64,64,1    |Y     |0.99928×|1.00987×|4.354  |4.312  |
|2,513,769,8  |N     |0.99954×|1.00422×|54.347 |54.134 |
|1,1024,1024,8|Y     |1.00033×|0.98671×|58.260 |59.031 |
|1,64,64,1    |N     |1.00052×|1.00461×|6.337  |6.306  |
|2,513,769,8  |Y     |1.00070×|0.99978×|51.312 |51.318 |
|2,512,512,8  |Y     |1.00074×|0.98889×|29.513 |29.844 |
|8,256,256,8  |Y     |1.00088×|0.99317×|29.515 |29.707 |
|2,128,128,8  |Y     |1.00235×|1.00660×|6.832  |6.791  |
|2,256,256,16 |Y     |1.00240×|0.98322×|14.884 |15.131 |
|1,2048,2048,8|Y     |1.00262×|0.98661×|146.508|148.488|
|2,256,256,16 |N     |1.00356×|0.99714×|18.898 |18.947 |
|8,256,256,8  |N     |1.00827×|0.98393×|36.948 |37.558 |

## Nsight: observed spill traffic removed

The same `(8,256,256,8)`, non-causal workload was captured for each build with three launches after GPU warmup. Profiler timings are not used as performance scores. Cache and clock control remain disabled, so differing boost clocks still limit interpretation of profiler timing differences.

|Build     |Regs|Local sectors|Static LDL/STL|
|----------|----|-------------|--------------|
|tuned     |255 |8192         |4             |
|nvcc      |253 |0            |0             |
|pure-remat|255 |0            |0             |

Local sectors are theoretical L2 local-memory sectors, not static spill bytes or measured DRAM bytes. The control's two setup stores and two reloads disappear. This does not imply a proportional runtime gain: setup traffic is only part of the kernel, and recomputation changes instruction scheduling/register lifetimes.

## Ablation: distinguish rematerialization from general cleanup

Initial candidates used `function(fa-offset-remat,dce)`. A subsequent SASS audit showed that general DCE could also change functions outside the rematerialization filter. The final pass therefore performs only targeted dead-chain cleanup, and the reported confirmations above use `function(fa-offset-remat)` alone. A separate DCE-only control was measured so combined experiments are not mistaken for isolated-pass results.

|Experiment        |Vs saved tuned|Evidence             |
|------------------|--------------|---------------------|
|DCE only          |0.999494×     |1 run                |
|Offset remat only |1.000346×     |3 runs               |
|final-narrow + DCE|1.000847×     |3 runs               |
|final-broad + DCE |1.000346×     |3 runs; noise flagged|

Initial chain limits 8/16 and reload on/off, axis-y narrowing, and individual stride fields are preserved in [screen.json](screen.json), [refine.json](refine.json) and [confirm.json](confirm.json). Binary duplicates are explicit; no independent timing is invented for them.

The initial ~3.4% gain on `(2,256,256,16)` non-causal included general DCE; it is not an isolated rematerialization gain. The no-parameter-reload binary also matches DCE-only. The final isolated pass preserves four of six functions' exact SASS, including both selected causal-64 variants; only the two selected non-causal variants change. See [pure-sass-comparison.json](pure-sass-comparison.json).

## Correctness and reproduction

- **27 plugin tests passed**, including nonmatching-function preservation, readonly/non-escaping parameter guards, volatile/global-load rejection, PHI edges, clone limits and reproducibility.
- All **24/24** evaluator executions passed correctness checks. One combined broad+DCE timing execution flagged noise; that result is retained, not silently discarded.
- Each final comparison validates 72 candidate cases with complete selected-kernel coverage. FP32-reference and same-precision PyTorch tolerance rules are unchanged. Per-case output comparisons with 1e-6 slack found at most 0 cases with greater candidate error than its paired baseline.
- The full original raw-IR build exactly reproduces the final cubin: `cd19fe1d47e451930a832a7ec874ff53233171c792a239b115d2bd80f08315fe`.
- Original search/NVCC JSON, saved recommendation and Excel workbook hashes remain unchanged.

## Compile Time (s)

|Build       |Scope                           |Compile Time (s)|
|------------|--------------------------------|----------------|
|Control     |llc + ptxas, cached optimized IR|1.744           |
|Offset remat|post-O3 pass + llc + ptxas      |1.770           |
|Offset remat|full opt O3 + pass + llc + ptxas|39.508          |

The first two rows reuse cached optimized IR and must not be compared as complete source compilation. The final row starts from raw bitcode; it excludes Clang frontend generation and host-extension linking.

## Reproduce the isolated transformation

Append `function(fa-offset-remat)` **after** the saved `default<O3>` pipeline, retaining all original flags. The tested additional plugin options are:

```text
--fa-offset-remat-function=ILi96ELi128
--fa-offset-remat-max-chain=8
--fa-offset-remat-axis=y
--fa-offset-remat-fields=32,40
```

Exact full commands are in `build/pure-raw-reproduction/*.command.json`. The frozen plugin and source snapshot are `build/libFAPasses-isolated.so` and `FAPasses-isolated.cpp.txt`. Run `isolate_remat.py` in the parent investigation directory to repeat the isolated controls; `summarize_remat.py` rebuilds this report.

The causal scheduling discrepancy remains a separate experiment. This pass does not attempt to move HMMA instructions across synchronization barriers.
