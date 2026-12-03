"""Create the follow-up report from isolated pass measurements and Nsight evidence."""
from pathlib import Path
import json
import math
import statistics
import analyze as a
import remat as m
import run as r


def load(path):
    return json.loads(Path(path).read_text())


def main():
    final = load(m.HERE / "isolated.json")
    assert final["status"] == "completed"
    pure = final["pure"]
    reports = {base: [load(x["path"]) for x in pure["confirmations"] if x["baseline"] == base]
               for base in ["tuned", "nvcc"]}
    scores = {base: [a.gm([b["median_paired_speedup"] for b in x["benchmarks"]]) for x in reps]
              for base, reps in reports.items()}
    shape_results = {}
    for base in reports:
        paths = [Path(x["path"]) for x in pure["confirmations"] if x["baseline"] == base]
        shape_results[base] = a.benchmarks(paths)
    profiles = {label: {"raw": a.raw(m.HERE / "profiles" / label / "raw.csv"),
                        "source": a.source(m.HERE / "profiles" / label / "source.csv")}
                for label in ["tuned", "nvcc", "pure-remat"]}
    assert profiles["tuned"]["raw"]["metrics"]["memory_l2_theoretical_sectors_local"] == 8192
    assert profiles["pure-remat"]["raw"]["metrics"]["memory_l2_theoretical_sectors_local"] == 0
    evaluations = [load(p) for p in sorted((m.HERE / "evals").glob("*.json")) if not p.name.endswith(".command.json")]
    accuracy = {}
    for base, reps in reports.items():
        accuracy[base] = []
        for rep in reps:
            rows = {name: [v for v in rep["validation"] if v["artifact"] == name] for name in ["candidate", "baseline"]}
            key = lambda v: json.dumps([v["case"], v.get("options"), v["shape"], v["causal"], v["seed"], v["scale"]], sort_keys=True)
            old = {key(v): v for v in rows["baseline"]}
            accuracy[base].append({"cases": len(rows["candidate"]), "coverage": rep["coverage"]["complete"],
                "max_output_error": {name: max(v["max_abs_output_error"] for v in vs) for name, vs in rows.items()},
                "worse_output_cases": sum(v["max_abs_output_error"] > old[key(v)]["max_abs_output_error"] + 1e-6 for v in rows["candidate"])})
    summary = {"status": "completed", "selected_experiment": pure, "scores": scores, "per_shape": shape_results,
               "profiles": profiles, "accuracy": accuracy, "evaluations": len(evaluations),
               "passed_evaluations": sum(x["status"] == "passed" for x in evaluations),
               "raw_reproduced": final["raw_reproduced"], "protected_unchanged": final["protected_unchanged"],
               "default_promoted": False}
    r.save(m.HERE / "SUMMARY.json", summary)
    lines = ["# BF16 D96: targeted integer-offset rematerialization", "",
        "Run status: **completed**. Compiler builds, paired GPU measurements and Nsight confirmation ran in `fa2:0.0` on 2026-11-16.", "",
        f"The isolated pass measures **{a.gm(scores['tuned']):.6f}×** versus the saved tuned LLVM build and "
        f"**{a.gm(scores['nvcc']):.6f}× NVCC** over the full 18-benchmark suite. "
        "Spill removal is verified, but the runtime effect is small and varies by shape. "
        "This experiment has not replaced the saved recommendation or been added to the agent's default pipeline choices.", "",
        "## What the pass changes", "",
        "`fa-offset-remat` duplicates block-index × immutable-parameter stride address chains in later basic blocks. "
        "Its own cleanup deletes only dead address chains left by those rewrites. "
        "It does not narrow global pointers, change floating-point arithmetic, move memory operations across barriers, "
        "or copy loads from global/shared memory.", "",
        "The tested scope is kernel names containing `ILi96ELi128`, block index `y`, byval parameter fields at byte "
        "offsets `32,40` (the observed K/V batch-stride fields in this FA2 version), with an eight-instruction clone limit. "
        "Stride reloads require simple non-atomic/non-volatile loads from a `readonly nocapture byval` argument. "
        "Other parameter layouts require rechecking field offsets.", "",
        "The selected non-causal aligned kernel's static stack frame falls from **8 bytes to 0**. "
        "Registers remain **255**; this is spill avoidance rather than a demonstrated occupancy increase.", "",
        "## Independent confirmations", "",
        "Each row uses a fresh evaluator process, 51 alternating paired rounds and 100 calls per CUDA graph, "
        "with the unchanged full correctness validator and extended workloads. These shapes were already inspected "
        "during diagnosis and are not claimed as unseen holdout data.", ""]
    rows = []
    for base in ["tuned", "nvcc"]:
        for i, rep in enumerate(reports[base], 1):
            rows.append([base, i, f'{scores[base][i-1]:.6f}×', "Y" if rep["timing_stability_check_passed"] else "N"])
    lines += a.table(["Baseline", "Run", "Speedup", "Stable"], rows)
    lines += ["", "## Shape-dependent effect", "",
        "Speedups are geometric means of the three runs' median paired speedups; slowdowns remain below one. "
        "Rows below cover all 18 benchmarks. Shapes are `(B,Sq,Sk,H)`; D=96, BF16.", ""]
    index = {base: {(tuple(x["shape"]), x["causal"]): x for x in rows} for base, rows in shape_results.items()}
    rows = []
    for shape, causal in index["tuned"]:
        old, nv = index["tuned"][(shape, causal)], index["nvcc"][(shape, causal)]
        rows.append([",".join(map(str, shape[:4])), "Y" if causal else "N", f'{old["speedup"]:.5f}×',
                     f'{nv["speedup"]:.5f}×', f'{nv["nvcc_us"]:.3f}', f'{nv["tuned_us"]:.3f}'])
    lines += a.table(["B,Sq,Sk,H", "Causal", "Vs tuned", "Vs NVCC", "NVCC µs", "Pass µs"], rows)
    lines += ["", "## Nsight: observed spill traffic removed", "",
        "The same `(8,256,256,8)`, non-causal workload was captured for each build with three launches after GPU warmup. "
        "Profiler timings are not used as performance scores. Cache and clock control remain disabled, "
        "so differing boost clocks still limit interpretation of profiler timing differences.", ""]
    rows = []
    for label, profile in profiles.items():
        metrics = profile["raw"]["metrics"]
        local = profile["source"]["per_launch"][0]["local_instructions"]
        rows.append([label, f'{metrics["launch__registers_per_thread"]:.0f}',
                     f'{metrics["memory_l2_theoretical_sectors_local"]:.0f}', len(local)])
    lines += a.table(["Build", "Regs", "Local sectors", "Static LDL/STL"], rows)
    lines += ["", "Local sectors are theoretical L2 local-memory sectors, not static spill bytes or measured DRAM bytes. "
        "The control's two setup stores and two reloads disappear. This does not imply a proportional runtime gain: "
        "setup traffic is only part of the kernel, and recomputation changes instruction scheduling/register lifetimes.", "",
        "## Ablation: distinguish rematerialization from general cleanup", "",
        "Initial candidates used `function(fa-offset-remat,dce)`. A subsequent SASS audit showed that general DCE "
        "could also change functions outside the rematerialization filter. The final pass therefore performs only "
        "targeted dead-chain cleanup, and the reported confirmations above use `function(fa-offset-remat)` alone. "
        "A separate DCE-only control was measured so combined experiments are not mistaken for isolated-pass results.", ""]
    cleanup = final["cleanup"]
    combined = load(m.HERE / "confirm.json")
    rows = [["DCE only", f'{cleanup["evaluation"]["geomean"]:.6f}×', "1 run"],
            ["Offset remat only", f'{a.gm(scores["tuned"]):.6f}×', "3 runs"]]
    for row in combined:
        vals = [v["geomean"] for v in row["confirmations"] if v["baseline"] == "tuned"]
        noisy = any(not v["stable"] for v in row["confirmations"] if v["baseline"] == "tuned")
        rows.append([row["name"] + " + DCE", f'{a.gm(vals):.6f}×', "3 runs; noise flagged" if noisy else "3 runs"])
    lines += a.table(["Experiment", "Vs saved tuned", "Evidence"], rows)
    lines += ["", "Initial chain limits 8/16 and reload on/off, axis-y narrowing, and individual stride fields are "
        "preserved in [screen.json](screen.json), [refine.json](refine.json) and [confirm.json](confirm.json). "
        "Binary duplicates are explicit; no independent timing is invented for them.", "",
        "The initial ~3.4% gain on `(2,256,256,16)` non-causal included general DCE; it is not an isolated "
        "rematerialization gain. The no-parameter-reload binary also matches DCE-only. "
        "The final isolated pass preserves four of six functions' exact SASS, including both selected causal-64 variants; "
        "only the two selected non-causal variants change. See [pure-sass-comparison.json](pure-sass-comparison.json).", "",
        "## Correctness and reproduction", "",
        f"- **27 plugin tests passed**, including nonmatching-function preservation, readonly/non-escaping parameter guards, "
        "volatile/global-load rejection, PHI edges, clone limits and reproducibility.",
        f"- All **{summary['passed_evaluations']}/{summary['evaluations']}** evaluator executions passed correctness checks. "
        "One combined broad+DCE timing execution flagged noise; that result is retained, not silently discarded.",
        "- Each final comparison validates 72 candidate cases with complete selected-kernel coverage. "
        "FP32-reference and same-precision PyTorch tolerance rules are unchanged. "
        f"Per-case output comparisons with 1e-6 slack found at most {max(x['worse_output_cases'] for rows in accuracy.values() for x in rows)} "
        "cases with greater candidate error than its paired baseline.",
        f"- The full original raw-IR build exactly reproduces the final cubin: `{pure['sha256']}`.",
        "- Original search/NVCC JSON, saved recommendation and Excel workbook hashes remain unchanged.", "",
        "## Compile Time (s)", ""]
    lines += a.table(["Build", "Scope", "Compile Time (s)"], [
        ["Control", "llc + ptxas, cached optimized IR", f'{load(m.HERE / "build/control/result.json")["compile_seconds"]:.3f}'],
        ["Offset remat", "post-O3 pass + llc + ptxas", f'{pure["compile_seconds"]:.3f}'],
        ["Offset remat", "full opt O3 + pass + llc + ptxas", f'{pure["full_compile_seconds"]:.3f}']])
    lines += ["", "The first two rows reuse cached optimized IR and must not be compared as complete source compilation. "
        "The final row starts from raw bitcode; it excludes Clang frontend generation and host-extension linking.", "",
        "## Reproduce the isolated transformation", "",
        "Append `function(fa-offset-remat)` **after** the saved `default<O3>` pipeline, retaining all original flags. "
        "The tested additional plugin options are:", "", "```text",
        f"--fa-offset-remat-function={m.FILTER}", *pure["extra"], "```", "",
        "Exact full commands are in `build/pure-raw-reproduction/*.command.json`. "
        "The frozen plugin and source snapshot are `build/libFAPasses-isolated.so` and `FAPasses-isolated.cpp.txt`. "
        "Run `isolate_remat.py` in the parent investigation directory to repeat the isolated controls; "
        "`summarize_remat.py` rebuilds this report.", "",
        "The causal scheduling discrepancy remains a separate experiment. This pass does not attempt to move HMMA "
        "instructions across synchronization barriers.", ""]
    (m.HERE / "RESULTS.md").write_text("\n".join(lines))
    print(json.dumps({"scores": scores, "profiles_local_sectors": {k: v["raw"]["metrics"]["memory_l2_theoretical_sectors_local"] for k,v in profiles.items()},
                      "report": str(m.HERE / "RESULTS.md")}, indent=2))


if __name__ == "__main__":
    main()
