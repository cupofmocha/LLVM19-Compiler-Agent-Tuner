# FA2 forward BF16 D96: LLVM versus NVCC on the worst shapes

Run status: **completed**. Measurements and Nsight captures ran in `fa2:0.0` on 2026-11-16.

The saved tuned build remains **0.9957× NVCC** in two longer-graph confirmation runs. The largest repeatable loss is the non-causal `(8,256,256,8)` shape. Two concrete targets were found: setup-only address-offset spills in the non-causal kernel, and different HMMA placement around synchronization in the causal kernel. No new pass was implemented or claimed to improve performance in this diagnostic run.

## Worst shapes: fresh paired measurements

Shapes are `(B,Sq,Sk,H)`; D=96 and BF16 are fixed. Speedup = NVCC time / tuned LLVM time; values below one preserve slowdowns. Times are means of each process's median latency. Speedups are geometric means of median paired ratios and need not exactly equal the ratio of rounded times.

|B,Sq,Sk,H    |Causal|NVCC µs|LLVM µs|Speedup|
|-------------|------|-------|-------|-------|
|8,256,256,8  |N     |36.913 |37.816 |0.9764×|
|2,256,256,16 |Y     |14.842 |15.082 |0.9838×|
|1,2048,2048,8|Y     |145.649|147.588|0.9867×|
|1,2048,2048,8|N     |225.556|226.388|0.9958×|

The first three targets were selected from the previous saved result before these measurements. The fourth is a matched long non-causal control. Complete rankings for all 18 benchmarks are in [SUMMARY.json](SUMMARY.json).

## Timing reliability and correctness

|Run                      |GeoMean  |Stable|
|-------------------------|---------|------|
|tuned-vs-nvcc-1          |0.995998×|Y     |
|tuned-vs-nvcc-2          |0.995289×|Y     |
|tuned-vs-nvcc-3          |0.996557×|Y     |
|closing-tuned-vs-nvcc    |0.996530×|Y     |
|identical-cubin-selfcheck|0.998106×|N     |
|precision-selfcheck-1    |0.999682×|Y     |
|precision-selfcheck-2    |0.999355×|Y     |
|precision-vs-nvcc-1      |0.996064×|Y     |
|precision-vs-nvcc-2      |0.995430×|Y     |

- Initial and closing measurements: 31 alternating paired rounds, 20 calls per CUDA graph, complete extended suite.
- Higher precision confirmations: two fresh evaluator processes, 51 paired rounds, 100 calls per graph. Two identical-cubin checks use the same longer graphs.
- The initial identical-cubin check flagged noise on the long non-causal shape. Both longer-graph self-checks passed the stability gate; they are retained separately rather than silently replacing the first result.
- Every evaluator run uses the existing full validator, unchanged tolerances and selected-kernel coverage checks. Each covers 72 candidate validation records. Output and LSE are checked against FP32 references with the existing same-precision PyTorch tolerance rule; equal maximum errors do not prove bit-identical outputs.
- Initial runs have identical candidate/NVCC maximum output error: `0.015394210815429688`. Each confirmation JSON retains full correctness evidence.

## Nsight findings

Eight build/workload combinations were captured twice, each with three kernel launches: the initial collection and a warmed-GPU repeat (48 captured launches total). The repeat adds a 1.5-billion-cycle GPU busy-wait before FA2 warmups; it does not change clock or power settings. The table below uses the warmed repeat.

|Workload      |Build|Regs|SMEM kB|Occ %|Local sectors|
|--------------|-----|----|-------|-----|-------------|
|noncausal     |nvcc |253 |49.152 |12.56|0            |
|noncausal     |tuned|255 |49.152 |12.18|8192         |
|causal-small  |nvcc |168 |36.864 |12.28|0            |
|causal-small  |tuned|202 |36.864 |12.28|0            |
|causal-long   |nvcc |168 |36.864 |13.98|0            |
|causal-long   |tuned|202 |36.864 |13.78|0            |
|noncausal-long|nvcc |253 |49.152 |12.36|0            |
|noncausal-long|tuned|255 |49.152 |12.42|8192         |

SMEM is dynamic shared memory in decimal kB. Local sectors are Nsight's theoretical local-memory L2 sectors (32 bytes per sector), not static ptxas spill bytes or measured DRAM traffic.

### 1. Non-causal setup: two address offsets spill

The aligned non-causal LLVM kernel uses 255 registers versus NVCC's 253. LLVM emits two `STL` stores and two `LDL` reloads; NVCC emits none in this selected kernel. The spilled values are 32-bit block-index × stride address offsets, not BF16-to-FP32 conversion results. They are written early and reloaded before the main loop. Across each tested non-causal launch, LLVM has 8,192 theoretical local sectors versus NVCC's zero. These local accesses occur only in setup; they are not repeated on every attention-loop iteration.

|SASS offset|Instruction          |Warp executions|Local sectors|
|-----------|---------------------|---------------|-------------|
|0x1c0      |STL [R1+0x4], R18    |512            |2048         |
|0x470      |STL [R1], R15        |512            |2048         |
|0x3410     |LDL.LU R190, [R1+0x4]|512            |2048         |
|0x3420     |LDL.LU R191, [R1]    |512            |2048         |

**Next IR experiment:** selectively rematerialize these cheap integer offsets near their late consumers, or delay their definitions where safe. Require fewer local instructions/sectors and a repeatable unprofiled speedup. This addresses an observed inefficiency; its contribution to the total ~2.4% loss has not been isolated.

### 2. Causal loop: a longer HMMA tail after synchronization

Neither selected causal build has local-memory traffic. Both shared-memory allocations limit residency to two blocks/SM. Although LLVM allocates 202 registers versus NVCC's 168, the lower register count alone would not increase resident blocks under this shared-memory limit.

|Build|Loop segment |HMMA|BAR.SYNC offsets|HMMA after last BAR|
|-----|-------------|----|----------------|-------------------|
|nvcc |0x2a10–0x32c0|48  |0x2c10,0x3250   |6                  |
|tuned|0x2bb0–0x32e0|48  |0x2ce0,0x31f0   |14                 |

These are static counts in the corresponding 48-HMMA backward-branch segment. Both the initial and warmed captures show this layout. It is a scheduling/dependency lead, not evidence that moving eight instructions across a barrier is automatically legal or profitable.

**Next scheduling experiment:** inspect accumulator dependencies and async-copy/shared-memory lifetimes around the final barrier, then alter only provably independent work. An LLVM IR plugin can affect dependencies and liveness; direct machine scheduling requires backend work, and PTXAS still determines final SASS.

### 3. No global-access vectorization defect found here

For all profiled shapes/builds, theoretical global sectors equal ideal global sectors. The backward kernel's previous split-store repair is therefore not supported as a fix for this BF16 case. The existing `fa-sink-half-converts` is FP16-specific and does not target the observed integer spills.

## Profiling limits

- Performance ratios above come only from ordinary evaluator runs. Nsight replay times are diagnostic and are not used as benchmark scores.
- `--cache-control none --clock-control none` preserves normal settings. Nsight warns about uncontrolled caches/clocks; both initial and warmed captures still have differing boost clocks. The repeat confirms code/traffic patterns but does not eliminate this timing limitation. Per-launch clock metrics are saved. No small percentage change in a single profiler timing is treated as a win.
- Warp stall samples are statistical, with differing sample totals across launches. Raw sample totals cannot be read as exact elapsed-time contributions. `SUMMARY.json` retains per-launch counters, source samples and dynamic instruction counts.
- Backward-branch address ranges are a SASS inspection heuristic; overlapping/peeled loop regions are not a reconstructed formal CFG.

## Saved evidence and reproduction

- [controls.json](controls.json): frozen binary hashes, saved flags, selected shapes, protected original outputs.
- [SUMMARY.json](SUMMARY.json): full timing rankings, initial and warmed per-launch profiles, spill locations and loop layouts.
- `evals/*.json`: unchanged evaluator reports, with command manifests and stdout/stderr alongside them.
- `profiles*/<case>/<build>/main.ncu-rep`, `raw.csv`, `source.csv`: Nsight reports and exports.
- `tuned-sass.stdout`, `nvcc-sass.stdout`, `*-resources.stdout`: full disassembly and static resource data.
- [run.py](run.py): initial collection; `run.py precision`: longer-graph checks; `run.py warm-profile`: warmed captures.
- [analyze.py](analyze.py): rebuild this report and machine-readable summary. NCU 2022.4 exports duplicated SASS tables; the analyzer verifies each pair is identical and counts it once.

Saved recommendations, compiler flags, pass implementations and Excel workbook were not modified.

Metric interpretation follows the [NVIDIA Nsight Compute profiling guide](https://docs.nvidia.com/nsight-compute/ProfilingGuide/index.html).

Follow-up: the targeted pass implementation, cleanup ablation and independent confirmations are documented in [the offset-rematerialization results](offset-remat/RESULTS.md).

The causal-loop follow-up is documented in [the MMA scheduling results](causal-scheduling/RESULTS.md).
