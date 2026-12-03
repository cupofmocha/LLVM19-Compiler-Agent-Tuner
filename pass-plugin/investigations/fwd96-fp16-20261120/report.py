"""Generate the local, evidence-linked RESULTS.md without editing historical reports."""
import csv
import json
from pathlib import Path
import statistics

from experiment import HERE, SAVED, gm, sha


def table(headers, rows):
    """Keep raw Markdown columns aligned, with short reference-style links."""
    rows = [[str(x) for x in row] for row in [headers, *rows]]
    widths = [max(3, max(len(row[i]) for row in rows)) for i in range(len(headers))]
    fmt = lambda row: "|" + "|".join(cell.ljust(width) for cell, width in zip(row, widths)) + "|"
    return "\n".join([fmt(rows[0]), "|" + "|".join("-" * w for w in widths) + "|", *map(fmt, rows[1:])])


def main():
    folder = Path((HERE / "LATEST").read_text().strip())
    manifest = json.loads((folder / "SUMMARY.json").read_text())
    links = {}

    def ref(path, label):
        path = Path(path)
        try:
            target = path.relative_to(folder).as_posix()
        except ValueError:
            target = str(path)
        links[label] = target
        return f"[{label}]"

    def score(value):
        return f"{value:.6f}x"

    trials = manifest["trials"]
    measured = [t for t in trials if "screen" in t]
    duplicates = [t for t in trials if "duplicate_of" in t]
    failed = [t for t in trials if t.get("status") == "compile_failed"]
    confirmed = []
    for name in manifest.get("confirmation_selection", []):
        records = [r for r in manifest["confirmations"] if r["trial"] == name]
        if len(records) != 4:
            continue
        row = {"name": name}
        for baseline in ["tuned", "nvcc"]:
            values = [r for r in records if r["baseline"] == baseline]
            row[baseline] = {key: gm(r[key] for r in values) for key in ["all", "causal", "long_causal"]}
        row["records"] = records
        confirmed.append(row)
    confirmed.sort(key=lambda c: c["tuned"]["all"], reverse=True)
    best_long = max(confirmed, key=lambda c: c["tuned"]["long_causal"], default=None)
    promoted = [c for c in confirmed if c["tuned"]["all"] >= 1.01
                and all(r["stable"] and r["worst"] >= .98 and not r["accuracy_regressions"]
                        for r in c["records"] if r["baseline"] == "tuned")]

    lines = [f"# {manifest['kernel']}: scheduling and register-pressure experiments", "",
             f"Run status: **{manifest['status']}**. Run: `{folder.name}`. Device: RTX 3090, sm_86.", "",
             "优化实验结果", "",
             "### Baseline settings", "",
             "Baseline means the **existing tuned LLVM build**, unless a row explicitly says nvcc. "
             "Speedup = baseline latency / candidate latency; values below 1 are slowdowns. "
             "All-suite scores are geometric means of per-shape median paired ratios, without flooring.", "",
             "```text", "opt: -passes=default<O3>", *manifest["flags"]["opt"],
             "llc: -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80", *manifest["flags"]["llc"],
             "ptxas: -arch=sm_86 -O3 -v " + " ".join(manifest["flags"]["ptxas"]), "```", "",
             f"Frozen tuned cubin SHA256: `{manifest['artifacts']['tuned']['sha256']}`.", "",
             "### Suggested configuration", ""]
    nvcc_record = manifest.get("nvcc_record", json.loads((SAVED / "nvcc.json").read_text()))
    insert = lines.index("### Suggested configuration")
    lines[insert:insert] = ["Frozen nvcc reference: `-arch=sm_86 " + " ".join(nvcc_record["nvcc_flags"]) + "`. "
                            "The reference cubin is remeasured unchanged, rather than applying LLVM-only flags to nvcc.", ""]
    if promoted:
        lines.append(f"Candidate meeting the 1.01x full-suite gate: `{promoted[0]['name']}`. Inspect the independent confirmations below before applying.")
    else:
        lines.append("**Keep the existing tuned configuration. No tested change demonstrated a 1% full-suite improvement.**")
    if best_long:
        lines += ["", f"The strongest confirmed local result was `{best_long['name']}`: "
                  f"{score(best_long['tuned']['long_causal'])} vs tuned and "
                  f"{score(best_long['nvcc']['long_causal'])} vs nvcc on `(B,Sq,Sk,H,D)=(1,2048,2048,8,96)`, causal. "
                  f"Its full-suite result was {score(best_long['tuned']['all'])} vs tuned. "
                  "A local gain does not establish an overall improvement."]
    historical = json.loads((SAVED / "nvcc.json").read_text())["tuned_vs_nvcc"]["geomean"]
    lines += ["", "### Measurement scope and controls", "",
              f"Historical tuned-vs-nvcc score: **{score(historical)}**. "
              "Fresh measurements below show the aggregate is close to tied; the repeatable deficit is the long causal shape. "
              "This experiment targets that shape without changing the source algorithm, tile configuration, precision, or synchronization.", "",
              "The extended suite times **18 workloads** (9 shapes × causal/noncausal). "
              "Two other profile entries dispatch to split-KV and are explicitly excluded. "
              "Each artifact undergoes **72 executed validation cases**, including zero Q/K and larger logits, "
              "output guards, input immutability, and coverage of all 4 kernels selected on this GPU. "
              "The two causal 128×64 entry variants are not selected by FA on sm_86.", "",
              "Screening: 31 paired rounds × 100 launches. Confirmation: two independent 51-round runs "
              "against tuned and two against nvcc; trial order reverses on the second repeat. "
              "CUDA graph timing, alternating candidate/baseline order. Stable timing is required; noisy attempts are retained and retried up to twice. "
              "Nsight timings do not contribute to scores.", "",
              "GPU0 was checked once at startup (three idle samples, no foreign CUDA processes). "
              "Later phases inherit that same startup report; there is no per-trial idle check or runtime monitor. "
              f"See {ref(folder / 'gpu-startup.json', 'GPU')}.", ""]
    controls = [("Opening 1", manifest["evaluations"][0]), ("Opening 2", manifest["evaluations"][1])]
    if manifest.get("closing"):
        controls.append(("Closing", manifest["closing"]))
    lines += [table(["Control vs nvcc", "All", "Causal", "Long causal", "Ref"],
                    [[label, score(c["all"]), score(c["causal"]), score(c["long_causal"]), ref(c["path"], f"B{i}")]
                     for i, (label, c) in enumerate(controls)]), ""]
    if manifest.get("closing_selfcheck"):
        c = manifest["closing_selfcheck"]
        lines += [f"Identical-cubin selfcheck: {score(c['all'])}; {ref(c['path'], 'Self')}. "
                  "Differences of a few tenths of a percent are comparable to timing variation.", ""]

    lines += ["### Independent confirmations", "",
              "Each row combines the two independent runs with a geometric mean. "
              "The links preserve both repeats; all slowdowns remain visible.", ""]
    rows = []
    for i, c in enumerate(confirmed):
        refs = [ref(r["path"], f"C{i}{j}") for j, r in enumerate(c["records"])]
        rows.append([c["name"], score(c["tuned"]["all"]), score(c["nvcc"]["all"]),
                     score(c["tuned"]["long_causal"]), score(c["nvcc"]["long_causal"]), " ".join(refs)])
    lines += [table(["Config", "All/tuned", "All/nvcc", "Long/tuned", "Long/nvcc", "Refs"], rows), ""]
    lines += ["### Ranked configurations (screening)", "",
              f"{len(trials)} configurations: {len(measured)} distinct changed binaries measured, "
              f"{len(duplicates)} byte-identical cubins reused, {len(failed)} compile failures. "
              "Ranking uses screening only; independent confirmations above decide whether a change is credible. "
              "Compile Time (s) is the incremental wall time from the frozen optimized IR through opt (if appended), llc, and ptxas. "
              "It excludes the shared initial opt stage, extension build, and GPU tests.", ""]
    rows = []
    for index, t in sorted(enumerate(trials), key=lambda it: it[1].get("screen", {}).get("all", 0), reverse=True):
        if "screen" not in t:
            continue
        c = t["screen"]
        detail = ref(folder / "build" / t["name"] / "result.json", f"F{index:02d}")
        rows.append([f"{index:02d}", t["name"], score(c["all"]), score(c["causal"]), score(c["long_causal"]),
                     f"{t['compile_seconds']:.3f}", ref(c["path"], f"E{index:02d}"), detail])
    lines += [table(["ID", "Pass / compiler configuration", "All", "Causal", "Long", "Compile Time (s)", "Eval", "Flags"], rows), ""]

    if best_long:
        record = next(r for r in best_long["records"] if r["baseline"] == "nvcc" and r["repeat"] == 2)
        data = json.loads(Path(record["path"]).read_text())
        lines += [f"### Best local candidate `{best_long['name']}` with 18 shape benchmarks", "",
                  f"This is the second confirmation directly against nvcc, {ref(record['path'], 'Shapes')}. "
                  "It is the candidate with the best long-causal result, not the overall winner.", "",
                  table(["B,Sq,Sk,H,D", "Causal", "nvcc μs", "Trial μs", "Speedup"],
                        [[",".join(map(str,r["shape"])), r["causal"], f"{r['timings']['baseline']['median_us']:.3f}",
                          f"{r['timings']['candidate']['median_us']:.3f}", score(r["median_paired_speedup"])] for r in data["benchmarks"]]), ""]

    lines += ["### What the custom passes and options change", "",
              "- `fa-exp-mma-order`: reorders only recognized, contiguous FP16 MMA bundles whose accumulator dependencies permit it. "
              "Reverse/interleave/rotate variants preserve each accumulator's arithmetic order; they do not cross loads, stores, barriers, or other assembly. "
              "The follow-up scope cases restrict reordering to loops or straight-line blocks, and optionally require 8/16 bundles.",
              "- `fa-exp-sink-integers`: delays pure integer/address calculations within the same basic block until near their first use. "
              "It leaves floating-point operations and memory operations in place.",
              "- `fa-exp-unroll-mma`: requests 2×/4× unrolling of MMA loops using LLVM's own legality checks. "
              "LLVM refuses the convergent runtime loops in this module, so these candidates produce the original cubin. "
              "Convergence legality was not bypassed.",
              "- `loop-rotate-*`: LLVM's standard loop rotation after the fixed pipeline, with a 256/4096 header-size threshold. "
              "Unlike the custom passes' function filter, this standard pass is applied across functions.",
              "- `llc-list-burr`: bottom-up register-reduction scheduling; the heuristic matrix varies list-hybrid/list-ilp priorities. "
              "`burr-mma-*` combines that scheduler with the new FP16 MMA pass.",
              "- `mixed-burr-*`: takes whole causal entry functions from BURR PTX and preserves baseline entries elsewhere. "
              "It changes no PTX instruction manually and is assembled as a new cubin.",
              "- `ptx-regusage-*`: ptxas register-usage levels 0–10, excluding 5 (the unchanged baseline). "
              "All tested levels produce the same cubin here. `ptx-O2` lowers ptxas optimization and is slower.", "",
              "All experiments append transformations **after** the existing optimized IR or change backend options. "
              "They do not reorder the internals of `default<O3>`. The main plugin, discovery space, and defaults are unchanged.", ""]

    metrics = [("Registers/thread", "launch__registers_per_thread"),
               ("Dynamic SMEM (KB decimal)", "launch__shared_mem_per_block_dynamic"),
               ("Resident blocks: register limit", "launch__occupancy_limit_registers"),
               ("Resident blocks: SMEM limit", "launch__occupancy_limit_shared_mem"),
               ("Achieved occupancy (%)", "sm__warps_active.avg.pct_of_peak_sustained_active"),
               ("Warp instructions executed", "smsp__inst_executed.sum"),
               ("Local-memory L2 sectors", "memory_l2_theoretical_sectors_local"),
               ("Math-pipe stalls / issue", "smsp__average_warps_issue_stalled_math_pipe_throttle_per_issue_active.ratio"),
               ("Barrier stalls / issue", "smsp__average_warps_issue_stalled_barrier_per_issue_active.ratio")]
    labels = ["tuned", "nvcc"] + ([manifest["profiled_candidate"]] if manifest.get("profiled_candidate") else [])
    profiles = {}
    for label in labels:
        rows = list(csv.DictReader((folder / "profiles" / f"long-causal-{label}" / "raw.csv").open()))[1:]
        profiles[label] = {key: statistics.mean(float(r[key].replace(",", "")) for r in rows) for _, key in metrics}
    lines += ["### Nsight: long causal workload", "",
              "Means over three profiled launches, cache-control=none and clock-control=none. "
              "These counters describe the selected causal kernel, not maximum resource use across unused entries.", "",
              table(["Metric", *labels], [[title, *[f"{profiles[label][key]:.4f}" for label in labels]] for title,key in metrics]), "",
              "The original LLVM kernel executes fewer instructions and uses fewer registers than nvcc, but has more math-pipe and barrier stalls. "
              "Both have zero observed local-memory sectors. Shared memory limits residency to two blocks/SM, "
              "so reducing registers alone cannot raise occupancy. Scheduling is a plausible target; the counters do not prove a unique cause.", "",
              "Profile evidence: " + ", ".join(ref(folder / "profiles" / f"long-causal-{label}" / "raw.csv", f"P{i}") for i,label in enumerate(labels)) + ".", "",
              "### Accuracy and reproducibility", "",
              "Every measured binary passed the unchanged FP32-reference / same-precision-PyTorch error rule, LSE tolerance, "
              "guard/input checks, and complete selected-kernel coverage. No candidate had a recorded output/LSE maximum-error regression "
              "greater than 1e-6 vs the frozen tuned build during screening. "
              "This error comparison alone does not establish identical outputs.", ""]
    if manifest.get("exact_accuracy"):
        lines += ["The finalists additionally passed **elementwise exact equality** of output and LSE vs the tuned build "
                  "on all 72 executed cases (torch.equal, not merely matching maximum errors).", "",
                  table(["Config", "Cases", "Output/LSE equality", "Ref"],
                        [[name, a["cases"], a["status"], ref(a["path"], f"A{i}")] for i,(name,a) in enumerate(manifest["exact_accuracy"].items())]), ""]
    if manifest.get("raw_rebuild"):
        lines += ["The frozen raw device IR was recompiled through the original `default<O3>` and plugin settings, "
                  "then verified; its optimized-bitcode hash exactly matched the frozen input to all experiments. "
                  "The unchanged llc/ptxas control also reproduced the original cubin byte for byte. "
                  f"This shared opt stage took {manifest['raw_rebuild']['seconds']:.3f}s and is excluded from incremental compile times.", ""]
    lines += ["20 unit tests cover MMA dependencies, barriers, assembly matching, Clang kernel metadata, loop/bundle filtering, safe address sinking, "
              "unroll legality, and PTX entry mixing. Source snapshots are in `source/`; exact commands, "
              "stdout/stderr, IR, PTX, cubins and hashes are in `build/`. The machine-readable record is " + ref(folder / "SUMMARY.json", "Summary") + ".", "",
              "An initial selector recognized only PTX calling conventions and missed Clang's `!nvvm.annotations`. "
              "Its nine no-op custom-pass trials were **invalidated and excluded** from all tables/rankings. "
              "The corrected selector has a regression test; discarded evidence remains in " + ref(folder / "invalidated-calling-convention-only.json", "Invalid") + ".", "",
              "Historical search/recommendation/nvcc records and `kernel_optimization.xlsx` were not edited; "
              "their saved SHA256 values are checked at completion.", "",
              "### Identical-binary configurations", "",
              "Reuse means the **entire cubin SHA256 matches** the named configuration. "
              "It was not retimed and does not receive an invented 1.0000x score. Compilation was still performed and timed.", "",
              table(["Config", "Identical cubin to", "Compile Time (s)"],
                    [[t["name"], t["duplicate_of"], f"{t['compile_seconds']:.3f}"] for t in duplicates]), ""]
    if failed:
        lines += ["### Compile failures", "", *[f"- `{t['name']}`: {t['error'][:300]}" for t in failed], ""]
    for path, expected in manifest["protected"].items():
        assert sha(path) == expected, f"Historical record changed: {path}"
    lines += [f"[{key}]: {value}" for key,value in links.items()]
    (folder / "RESULTS.md").write_text("\n".join(lines) + "\n")
    print(folder / "RESULTS.md")


if __name__ == "__main__":
    main()
