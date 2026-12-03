# BF16 D96: isolated retests and a fixed 10-build grid

This experiment preserves the existing kernel recommendation, workbook and historical runs.
`LATEST` points to the newest timestamped directory under `runs/`; each run has its own
`SUMMARY.json`, `RESULTS.md`, compiler logs, cubins and evaluator evidence.

From the `fa-option-agent` directory:

```bash
/data1/miniconda3/bin/python3 pass-plugin/investigations/fwd96-bf16-20261117/experiment.py
/data1/miniconda3/bin/python3 pass-plugin/investigations/fwd96-bf16-20261117/report.py
```

To resume an interrupted run, pass its directory with `experiment.py --resume PATH`.
Only stable measurements with clean inner and outer GPU monitors are reused, with artifact
hashes and timing settings checked. Rejected attempts remain separate and are never ranked.
`report.py PATH` regenerates the report for that particular run.

The sequence is:

1. Repeat the pure offset-rematerialization cubin and all four causal MMA order variants
   against the frozen tuned baseline, twice over the complete extended suite. Directly
   compare rematerialization and the best causal variant with NVCC twice.
2. Compile all `fa-ifcvt-max-insts={0,16,32,64,160}` × `inline-threshold={7200,14400}`
   combinations from identical raw IR. The plugin, O3 pipeline, other opt flags, llc flags
   and ptxas flags are fixed. Require the original `(160,14400)` setting to reproduce the
   frozen baseline cubin exactly. Deduplicate identical cubins before GPU screening.
3. Screen on the default six workloads and confirm promising distinct binaries on all
   18 extended workloads, twice against both tuned LLVM and NVCC. Retain an identical-cubin
   self-check and opening/closing baseline-versus-NVCC checks.

Before every GPU invocation, require three consecutive idle samples on GPU0. Poll for
foreign compute processes during the invocation; reject and retry affected attempts without
ending anyone else's work. The shared evaluator uses the same guard for future fresh runs.
This detects observed compute interference; it does not reserve the GPU for exclusive use.

The original causal-scheduling experiment changes the order of independent register-only
MMA bundles. It does not move memory accesses or synchronization across barriers. The new
grid does not enable either experimental pass, so their effects are measured separately.
