# FP16 D96: focused LLVM scheduling experiments

This investigation targets `flash_fwd_hdim96_fp16_sm80`, historically 0.999605x vs nvcc overall, with a clearer deficit on long causal inputs. It uses the existing recommendation as the fixed baseline. All new passes are isolated here; the main agent plugin, discovery space, recommendations, and workbook are unchanged.

The latest run directory is recorded in `LATEST`. Its `RESULTS.md` contains the final interpretation and links to raw evidence; `SUMMARY.json` preserves configurations, binary hashes, incremental compile times, and all measurement paths.

## Reproduce

From the `fa-option-agent` directory, use the project's tuner Python:

```bash
PY=autotuner/tuning-agent/.venv/bin/python
EXP=pass-plugin/investigations/fwd96-fp16-20261120
"$PY" "$EXP/experiment.py" init
"$PY" "$EXP/experiment.py" screen
"$PY" "$EXP/experiment.py" refine
"$PY" "$EXP/experiment.py" interactions
"$PY" "$EXP/experiment.py" scope
"$PY" "$EXP/experiment.py" confirm
"$PY" "$EXP/experiment.py" verify
"$PY" "$EXP/report.py"
```

`init` creates a fresh timestamped directory, checks GPU0 idle once, freezes the tuned/nvcc artifacts and raw/optimized IR, measures controls, and profiles the long causal workload. Later actions inherit this run's startup report. They do not check GPU idle again. GPU measurements use the project's cooperative lock; it cannot prevent unrelated users from starting work.

`screen` builds the standalone LLVM 19 plugin if needed and tests ptxas register-usage levels, backend schedulers, FP16 MMA order, integer/address sinking, and legal unroll requests. `refine` tests scheduler priorities and whole-entry PTX combinations. `interactions` combines the custom passes with BURR and tests LLVM loop rotation. `scope` adds loop/straight-line restrictions to the MMA pass. Byte-identical cubins are not retimed. Existing trial names are preserved on resume.

`confirm` repeats selected candidates twice against tuned and twice against nvcc, with 51 paired rounds × 100 launches. `verify` reproduces the original optimized IR from raw IR, runs 20 IR-level tests, compares every output and LSE element against tuned across 72 executed cases, and profiles the strongest local candidate. All commands and stdout/stderr are retained.

The GPU workers use `/data1/miniconda3/bin/python3`, matching the existing evaluator. Nsight Compute, ptxas, the local LLVM 19.1.3 toolchain, and the saved kernel recommendation must be available.

## Interpretation

Speedup is baseline latency divided by candidate latency; slowdowns stay below 1. Full-suite scores use the geometric mean across 18 timed workloads. The existing correctness evaluator remains unchanged. Maximum-error checks are supplemented with exact elementwise output/LSE comparisons for finalists.

Compile times measure incremental work from the frozen optimized IR. They exclude the shared original opt stage, Python extension builds, and GPU tests. The baseline-control cubin must reproduce byte for byte. A new configuration is not promoted merely because one workload improves; the existing 1.01x aggregate gate and 0.98x per-workload floor remain the reference for a useful overall improvement.

The initial calling-convention-only kernel selector missed Clang kernel metadata. Its nine no-op custom-pass trials are archived in `invalidated-calling-convention-only.json` and `build/invalidated-selector/`, excluded from ranking, and covered by a regression test in the corrected plugin.
