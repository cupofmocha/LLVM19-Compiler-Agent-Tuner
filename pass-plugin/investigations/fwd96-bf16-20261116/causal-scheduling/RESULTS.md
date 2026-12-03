# BF16 D96: causal-loop scheduling experiment

Run status: **completed**. CPU compilation, GPU timing and Nsight profiling ran in `fa2:0.0` on 2026-11-16.

Of four bounded input-order variants, `rotate1` ranked best in screening. Independent confirmation gives **0.995530×** versus the saved tuned LLVM build and **0.992520× NVCC**, on the nine causal benchmarks. **None of these candidates improves the current causal baseline. Keep the existing configuration.** The pass remains opt-in; the saved recommendation, agent pipeline choices and workbook are unchanged.

## Where the scheduling difference originates

Inspection of the saved winner shows its final MMA work already precedes `cp.async.wait_group 0` and `bar.sync 0` in both LLVM IR and emitted PTX. PTXAS moves part of that work after the barrier in SASS. The corresponding 48-HMMA loop segment has 14 HMMA after its final barrier in the tuned LLVM build, versus 6 for NVCC. Merely moving the same IR instructions before that barrier cannot fix an ordering that is already present in emitted PTX.

The count after a barrier is a clue, not a performance objective or exact wait-time measurement. Input register lifetimes, instruction dependencies and scheduling across the whole iteration also matter.

## The bounded transformation

`fa-mma-order` recognizes only the exact synchronous FA2 BF16 `mma.sync.aligned.m16n8k16.row.col.f32.bf16.bf16.f32` template and register-only constraints. It groups each call with its four immediate result extractions, then topologically orders independent bundles. SSA accumulator dependencies keep the operation order for each output unchanged. Windows stop at all other instructions, including memory operations, barriers, branches and unrecognized inline assembly. No CFG or synchronization changes are made.

The tested scope is function names containing `ILi96ELi64ELi64`. Four priority orders are compared: reverse, even/odd interleave, and rotations by one/four. The input is the original winner's optimized IR, without offset rematerialization or generic DCE. All four nontarget functions retain identical SASS in the confirmed candidate.

## Screening: causal objective, full correctness validation

|Ordering  |HMMA tail|Causal / tuned|All18 / tuned|Compile Time (s)|
|----------|---------|--------------|-------------|----------------|
|reverse   |12       |0.991361×     |0.995691×    |1.725           |
|interleave|14       |0.996026×     |0.997827×    |1.758           |
|rotate1   |14       |0.996646×     |0.998060×    |1.747           |
|rotate4   |14       |0.994884×     |0.997303×    |1.769           |

Screening uses 31 paired alternating rounds, 100 calls per CUDA graph, nine causal and nine non-causal benchmarks. Timing still includes full FA2 calls through the existing evaluator; only the ranking objective is restricted to causal cases. Screening compile times cover the appended pass plus llc and ptxas from cached optimized IR; they exclude the fixed O3 pipeline and frontend.

## Independent confirmation

|Baseline|Run|Causal speedup|All18 speedup|Stable|
|--------|---|--------------|-------------|------|
|tuned   |1  |0.995526×     |0.997188×    |Y     |
|tuned   |2  |0.995534×     |0.997409×    |Y     |
|nvcc    |1  |0.992580×     |0.994122×    |Y     |
|nvcc    |2  |0.992461×     |0.994127×    |Y     |

Confirmation uses fresh evaluator processes, 51 paired rounds and 100 calls per graph. These are previously inspected shapes, not an unseen holdout suite.

## Causal per-shape results

|B,Sq,Sk,H    |Vs tuned|Vs NVCC |NVCC µs|Pass µs|
|-------------|--------|--------|-------|-------|
|1,64,64,1    |0.99237×|1.00321×|4.423  |4.408  |
|2,256,256,16 |0.99257×|0.97988×|14.904 |15.206 |
|2,128,128,8  |0.99355×|1.00230×|6.541  |6.524  |
|1,1024,128,8 |0.99394×|1.00361×|6.927  |6.895  |
|8,256,256,8  |0.99587×|0.98851×|29.492 |29.792 |
|2,512,512,8  |0.99633×|0.98436×|29.898 |30.382 |
|1,1024,1024,8|0.99658×|0.98264×|59.655 |60.719 |
|2,513,769,8  |0.99917×|0.99876×|52.049 |52.120 |
|1,2048,2048,8|0.99944×|0.98978×|146.450|147.879|

D=96, BF16 and causal=true for all rows. Times are means of run medians; speedups are geometric means of median paired ratios. Slowdowns remain below one.

## Nsight: long causal shape `(1,2048,2048,8)`

|Build    |HMMA tail|Regs|Local sectors|Executed inst|
|---------|---------|----|-------------|-------------|
|tuned    |14       |202 |0            |7327520      |
|nvcc     |6        |168 |0            |7653408      |
|candidate|14       |204 |0            |7359264      |

Each profile contains three launches with the same GPU warmup and capture settings. Clocks and caches remain uncontrolled; Nsight replay timing is not used as a performance score. Raw source samples and counters are retained in `profiles/`. Backward-branch segments are SASS inspection heuristics rather than a formal reconstructed CFG.

## Correctness, scope and reproduction

- **32 plugin tests pass**, including new accumulator-dependency, barrier-boundary and memory-clobber rejection checks.
- Each confirmation passes 72 candidate validation cases with complete selected-kernel coverage and unchanged FP32/PyTorch tolerance rules.
- Full original raw-IR reproduction matches cubin `19b922824fbde22a0517804997e8a2d2feb41d3a33c8e4b55293f5bdfaf2ffa7` exactly. Compile time is **39.399 s** for opt O3 + pass + llc + ptxas, excluding frontend and host linking.
- Existing recommendation/search/NVCC result files and Excel workbook hashes remain unchanged.
- No HMMA instruction is forced across a synchronization barrier. PTXAS remains free to schedule the emitted PTX.

Tested appended pipeline: `function(fa-mma-order)` after the original `default<O3>` and its existing plugin extensions. Additional flags:

```text
--fa-mma-order-function=ILi96ELi64ELi64
--fa-mma-order-mode=rotate
--fa-mma-order-rotate=1
```

See [screen.json](screen.json), [selected.json](selected.json), [SUMMARY.json](SUMMARY.json), `build/raw-reproduction/*.command.json` and `profiles/*/main.ncu-rep`. From the parent investigation directory, `causal.py` repeats the experiment; `summarize_causal.py` rebuilds this report.
