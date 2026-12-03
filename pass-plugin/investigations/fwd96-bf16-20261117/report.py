"""Generate a compact, source-linked report for any saved guarded experiment run."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics

HERE = Path(__file__).resolve().parent
REFERENCES = {}


def gm(values):
    values = list(values)
    return math.exp(statistics.mean(map(math.log, values))) if values else None


def score(value):
    return f"{value:.6f}x" if value is not None else "—"


def table(headers, rows):
    rows = [list(map(str, row)) for row in [headers, *rows]]
    widths = [max(len(row[i]) for row in rows) for i in range(len(headers))]
    line = lambda row: "|" + "|".join(cell.ljust(w) for cell, w in zip(row, widths)) + "|"
    return [line(rows[0]), line(["-" * w for w in widths]), *map(line, rows[1:])]


def evidence(folder, measurement, label="JSON"):
    path = str(Path(measurement["path"]).relative_to(folder))
    REFERENCES.setdefault(path, f"E{len(REFERENCES) + 1:02d}")
    return f"[{REFERENCES[path]}]"


def generate(folder):
    REFERENCES.clear()
    data = json.loads((folder / "SUMMARY.json").read_text())
    evaluations = data["evaluations"]
    accepted = [r for r in evaluations if r.get("gpu_clean") and r.get("stable")]
    latest = {r["label"]: r for r in accepted}
    controls = [r for name, r in latest.items() if name.startswith("control-vs-nvcc") or name == "closing-control-vs-nvcc"]
    confirmations = data["confirmations"]

    def comparison(row, baseline, metric="all"):
        measurements = [m for m in row["measurements"] if m["baseline"] == baseline]
        if not measurements or not all(m["stable"] for m in measurements):
            return None
        return gm(m[metric] for m in measurements)

    confirmed = [r for r in confirmations if comparison(r, "tuned") is not None]
    best = max(confirmed, key=lambda r: comparison(r, "tuned")) if confirmed else None
    lines = ["# FA2 BF16 D96: guarded retests and if-conversion/inlining", "",
             f"Run status: **{data['status']}**. Run `{data['run']}` in `fa2:0.0`; times use Asia/Shanghai.", "",
             "优化实验结果", "", "## Baseline settings", "",
             "Kernel: `flash_fwd_hdim96_bf16_sm80`, RTX 3090 (`sm_86`), LLVM 19.1.3. "
             "Baseline means the previously selected tuned LLVM build, not unmodified LLVM O3.", "",
             "```text", "opt: -passes=default<O3>,verify",
             "     --inline-threshold=14400 --fa-ifcvt-max-insts=160",
             *[f"     {f}" for f in data["protocol"]["other_flags"]["opt"][1:] if not f.startswith("--inline-threshold=")],
             "llc: -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80 --nvptx-prec-divf32=0",
             "ptxas: -arch=sm_86 -O3", "```", "",
             "The grid uses the frozen original plugin; offset rematerialization and MMA scheduling are not enabled in it. "
             "Raw IR, plugin and cubin SHA256 hashes, commands and fixed settings are recorded in [SUMMARY.json](SUMMARY.json).", "",
             f"Fresh baseline versus NVCC: **{score(gm(r['all'] for r in controls))}** "
             f"across {len(controls)} stable full-suite measurements.", "", "## Suggested configuration", ""]
    if best and comparison(best, "tuned") > 1.002 and all(m["all"] > 1.0 for m in best["measurements"] if m["baseline"] == "tuned"):
        lines += [f"Candidate **`{best['name']}`** confirmed at **{score(comparison(best, 'tuned'))} versus tuned** "
                  f"and **{score(comparison(best, 'nvcc'))} versus NVCC** over the complete suite. "
                  "The existing recommendation and workbook have not been changed."]
    elif data["status"] != "completed":
        lines += ["Pending completion of all grid builds and full-suite confirmations. No configuration has been promoted."]
    else:
        lines += ["**Keep the existing tuned baseline.** The retests did not establish a clear overall gain, "
                  "and the grid produced no confirmed improvement. No saved recommendation or workbook was changed."]
    lines += ["", "## Retests: offset rematerialization and causal scheduling", "",
              "All entries use two fresh full-suite evaluator processes: 18 timed workloads (9 shapes × causal/non-causal). "
              "Scores aggregate the per-workload median paired speedups geometrically across both runs. "
              "Causal-only scores are the relevant scheduling subset; non-causal functions are controls. "
              "The extended profile lists 20 benchmarks, but `(1,128,1024,8)` in both causal modes dispatches to the separate "
              "split-KV file and is excluded. These runs cover this kernel file, not every FA2 kernel or an unseen holdout suite.", ""]
    rows = []
    for name, row in data["retests"].items():
        valid = all(m["stable"] for m in row["vs_tuned"])
        rows.append([name, score(gm(m["all"] for m in row["vs_tuned"])),
                     score(gm(m["causal"] for m in row["vs_tuned"])),
                     score(gm(m["noncausal"] for m in row["vs_tuned"])),
                     score(gm(m["all"] for m in row["vs_nvcc"])),
                     "Y" if valid else "N", evidence(folder, row["vs_tuned"][0], "1") + " " + evidence(folder, row["vs_tuned"][1], "2")])
    lines += table(["Variant", "All/tuned", "Causal/tuned", "Other/tuned", "All/NVCC", "Stable", "Ref"], rows)
    lines += ["", "A dash means no direct NVCC measurement for that variant; ratios are not inferred by multiplying other runs. "
              "Tiny changes on unchanged functions show the remaining measurement variation.", ""]
    rows = []
    for name, row in data["retests"].items():
        if not row["vs_nvcc"]:
            continue
        reports = {base: [json.loads(Path(m["path"]).read_text()) for m in row[base]] for base in ["vs_tuned", "vs_nvcc"]}
        for shape, causal in [((8, 256, 256, 8), False), ((2, 256, 256, 16), True),
                              ((1, 2048, 2048, 8), True), ((1, 2048, 2048, 8), False)]:
            values = {base: gm(next(b["median_paired_speedup"] for b in run["benchmarks"]
                                   if tuple(b["shape"][:4]) == shape and b["causal"] == causal)
                               for run in runs) for base, runs in reports.items()}
            rows.append([name, ",".join(map(str, shape)), "Y" if causal else "N", score(values["vs_tuned"]), score(values["vs_nvcc"])])
    if rows:
        lines += ["### Previously selected worst shapes and long control", "",
                  "These four workloads were selected in the earlier Nsight investigation, before this retest. "
                  "Offset rematerialization's local gain should be assessed alongside its long-sequence tradeoff and full-suite result.", ""]
        lines += table(["Variant", "B,Sq,Sk,H", "Causal", "Vs tuned", "Vs NVCC"], rows)
    lines += ["",
              "## Ranked configurations", "",
              "Exactly 10 builds: if-conversion limits `0,16,32,64,160` × inline thresholds `7200,14400`. "
              "All other compilation settings and the source IR remain fixed. "
              "Distinct binaries are screened on 6 timed workloads, 31 paired rounds, 100 calls per CUDA graph. "
              "A duplicate has the exact same cubin SHA256 and reuses that identity; it is not a new measured 1.0000x score. "
              "Compile time includes opt + llc + ptxas, excluding frontend IR generation and extension linkage.", ""]
    grid = data["grid"]
    by_name = {r["name"]: r for r in grid}

    def resolved(row):
        target = row.get("duplicate_of")
        return by_name.get(target, row) if target else row

    rows = []
    for row in sorted(grid, key=lambda r: -resolved(r).get("screen", {}).get("all", 1.0)):
        measure = resolved(row).get("screen")
        rows.append([row["ifcvt"], row["inline"], f"{row['compile_seconds']:.2f}",
                     ("Same baseline" if row.get("duplicate_of") == "baseline" else "Same " + row["duplicate_of"] if row.get("duplicate_of") else "Measured"),
                     score(measure["all"]) if measure else "Identity", score(measure["causal"]) if measure else "Identity",
                     evidence(folder, measure) if measure else "SHA256"])
    lines += table(["IfCvt", "Inline", "Compile Time (s)", "Binary/result", "All/tuned", "Causal/tuned", "Ref"], rows)
    lines += ["", f"Builds: {len(grid)}/10; distinct grid cubins: {len({r['sha256'] for r in grid})}.", "",
              "## Full-suite confirmations", "",
              "Promising screens: >1.002x overall, or >1.005x on either causal subset with overall ≥0.998x. "
              "Up to three distinct binaries are selected by overall, causal and non-causal score. If none crosses these "
              "thresholds, the best distinct alternative is still checked. Each finalist is run twice against each baseline "
              "on all 18 workloads, 51 paired rounds and 100 calls per graph; reference order is reversed on the second repeat.", ""]
    if data["status"] == "completed" and not confirmations and all(r.get("duplicate_of") == "baseline" for r in grid):
        ir_hashes = {hashlib.sha256(Path(row["cubin"]).with_name("opt.bc").read_bytes()).hexdigest() for row in grid}
        ptx_hashes = {hashlib.sha256(Path(row["cubin"]).with_name("k.ptx").read_bytes()).hexdigest() for row in grid}
        lines += [f"**No distinct candidate to confirm.** All {len(grid)} configurations reproduced the baseline cubin. "
                  f"Unique optimized-bitcode hashes: {len(ir_hashes)}; unique PTX hashes: {len(ptx_hashes)}. "
                  "The full-suite opening/closing runs validate the shared binary; duplicate configurations are not timed as independent candidates.", ""]
    rows = []
    for row in confirmations:
        rows.append([row["name"], score(comparison(row, "tuned")), score(comparison(row, "nvcc")),
                     score(comparison(row, "tuned", "causal")), score(comparison(row, "tuned", "noncausal")),
                     ", ".join(score(m["all"]) for m in row["measurements"] if m["baseline"] == "tuned")])
    if rows:
        lines += table(["Candidate", "All/tuned", "All/NVCC", "Causal/tuned", "Other/tuned", "Tuned repeats"], rows)
    if best:
        runs = [json.loads(Path(m["path"]).read_text()) for m in best["measurements"] if m["baseline"] == "tuned"]
        nvcc_runs = [json.loads(Path(m["path"]).read_text()) for m in best["measurements"] if m["baseline"] == "nvcc"]
        nvcc_rows = [{(tuple(r["shape"]), r["causal"]): r for r in run["benchmarks"]} for run in nvcc_runs]
        rows = []
        for index, bench in enumerate(runs[0]["benchmarks"]):
            parts = [run["benchmarks"][index] for run in runs]
            key = (tuple(bench["shape"]), bench["causal"])
            rows.append([",".join(map(str, bench["shape"][:4])), "Y" if bench["causal"] else "N",
                         f"{statistics.mean(r['timings']['baseline']['median_us'] for r in parts):.3f}",
                         f"{statistics.mean(r['timings']['candidate']['median_us'] for r in parts):.3f}",
                         score(gm(r["median_paired_speedup"] for r in parts)),
                         score(gm(run[key]["median_paired_speedup"] for run in nvcc_rows))])
        lines += ["", f"### Best confirmed grid trial `{best['name']}`: 18 shape benchmarks", "",
                  "Best refers to the tested grid alternatives, even if the baseline remains faster. "
                  "D=96, BF16; times average each confirmation process's median. Speedups aggregate median paired ratios; "
                  "they need not equal ratios of the rounded times.", ""]
        lines += table(["B,Sq,Sk,H", "Causal", "Base µs", "Trial µs", "Trial/tuned", "Trial/NVCC"], rows)
    rejected = [r for r in evaluations if r.get("status") == "rejected"]
    unstable = [r for r in evaluations if r.get("gpu_clean") and not r.get("stable")]
    lines += ["", "## GPU isolation, accuracy and measurement evidence", "",
              "- Before every GPU invocation: three consecutive samples one second apart, no foreign compute process "
              "(including idle allocations), utilization ≤5%. The selected GPU is GPU0.",
              "- During every invocation: parent and evaluator poll once per second. Own process descendants are allowed; "
              "foreign compute activity or query failure rejects the attempt. This observes interference rather than reserving the GPU.",
              f"- Recorded attempts: {len(evaluations)}; rejected for isolation/execution: {len(rejected)}; "
              f"unstable timings retained separately: {len(unstable)}. Only stable accepted repeats support conclusions.",
              "- Rejected outputs remain on disk for audit and are excluded even if their inner evaluator JSON says passed. "
              "The outer `*.gpu-isolation.json` guard must also be clean. An unclassified PID at worker shutdown is handled "
              "conservatively; it is not proof that another colleague ran a task.",
              "- Full validation uses the unchanged FA2 tolerance rule: compare with the FP32 reference and require errors "
              "≤2× same-precision PyTorch error + atol; output and LSE, input/output guards and selected-kernel coverage are checked. "
              "These are numerical validation tests, not an assertion of bit-identical outputs.",
              "- An identical-cubin self-check and opening/closing baseline versus NVCC measurements are retained below.", ""]
    rows = [[name, score(r["all"]), "Y" if r["stable"] else "N", evidence(folder, r)]
            for name, r in latest.items() if "control" in name]
    lines += table(["Check", "Speedup", "Stable", "Ref"], rows)
    if rejected:
        lines += ["", "Rejected attempts:", ""]
        for row in rejected:
            lines.append(f"- `{row['label']}` attempt {row['attempt']}: {row['reason']}")
    lines += ["", "## Preserved artifacts", "",
              "The historical `search.json`, `nvcc.json`, `RECOMMENDATION.md` and `kernel_optimization.xlsx` "
              + ("passed end-of-run SHA256 checks and remain unchanged." if data.get("protected_unchanged") and all(data["protected_unchanged"].values()) else "are protected by saved SHA256 hashes; the final check is pending."), "",
              "Generated by [report.py](../../report.py) from this run's [SUMMARY.json](SUMMARY.json).", ""]
    if (folder / "AUDIT.json").exists():
        lines += ["Independent artifact, command, GPU-guard and measurement checks: [AUDIT.json](AUDIT.json).", ""]
    lines += [f"[{key}]: {path}" for path, key in REFERENCES.items()]
    lines.append("")
    (folder / "RESULTS.md").write_text("\n".join(lines))
    print(folder / "RESULTS.md")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", nargs="?", type=Path)
    args = parser.parse_args()
    generate((args.run or Path((HERE / "LATEST").read_text().strip())).resolve())
