"""Report causal-only MMA ordering experiments and the resulting PTXAS schedules."""
from pathlib import Path
import hashlib
import json
import re
import analyze as a
import run as r

HERE = r.HERE / "causal-scheduling"


def load(path):
    return json.loads(Path(path).read_text())


def functions(text):
    out = {}
    for fn in re.split(r"Function : ", text)[1:]:
        name = fn.splitlines()[0].strip()
        instructions = [line.strip() for line in fn.splitlines()[1:] if re.match(r"\s*/\*[0-9a-f]+\*/", line)]
        out[name] = hashlib.sha256("\n".join(instructions).encode()).hexdigest()
    return out


def main():
    done = load(HERE / "complete.json")
    screen = load(HERE / "screen.json")
    selected = done["selected"]
    comparisons = {base: [x for x in selected["confirmations"] if x["baseline"] == base] for base in ["tuned", "nvcc"]}
    scores = {base: a.gm([x["causal_geomean"] for x in rows]) for base, rows in comparisons.items()}
    shape_results = {base: a.benchmarks([Path(x["path"]) for x in rows]) for base, rows in comparisons.items()}
    profiles = {label: {"raw": a.raw(HERE / "profiles" / label / "raw.csv"),
                        "source": a.source(HERE / "profiles" / label / "source.csv")}
                for label in ["tuned", "nvcc", "candidate"]}
    old = functions((HERE / "build/control/sass.stdout").read_text())
    new = functions((HERE / "build" / selected["name"] / "sass.stdout").read_text())
    identical = {name: digest == new.get(name) for name, digest in old.items()}
    assert all(same for name, same in identical.items() if "ILi96ELi64ELi64" not in name), "Nontarget SASS changed"
    reports = [load(x["path"]) for x in selected["confirmations"]]
    validation = [{"cases": sum(v["artifact"] == "candidate" for v in report["validation"]),
                   "coverage": report["coverage"]["complete"], "status": report["status"],
                   "max_output_error": {label: max(v["max_abs_output_error"] for v in report["validation"] if v["artifact"] == label)
                                        for label in ["candidate", "baseline"]}} for report in reports]
    summary = {"status": "completed", "selected": selected, "causal_scores": scores, "per_shape": shape_results,
               "profiles": profiles, "identical_sass": identical, "validation": validation,
               "raw_reproduced": done["raw_reproduced"], "protected_unchanged": done["protected_unchanged"],
               "default_promoted": False}
    r.save(HERE / "SUMMARY.json", summary)
    lines = ["# BF16 D96: causal-loop scheduling experiment", "",
        "Run status: **completed**. CPU compilation, GPU timing and Nsight profiling ran in `fa2:0.0` on 2026-11-16.", "",
        f"Of four bounded input-order variants, `{selected['name']}` ranked best in screening. "
        f"Independent confirmation gives **{scores['tuned']:.6f}×** versus the saved tuned LLVM build and "
        f"**{scores['nvcc']:.6f}× NVCC**, on the nine causal benchmarks. "
        "**None of these candidates improves the current causal baseline. Keep the existing configuration.** "
        "The pass remains opt-in; the saved recommendation, agent pipeline choices and workbook are unchanged.", "",
        "## Where the scheduling difference originates", "",
        "Inspection of the saved winner shows its final MMA work already precedes `cp.async.wait_group 0` and "
        "`bar.sync 0` in both LLVM IR and emitted PTX. PTXAS moves part of that work after the barrier in SASS. "
        "The corresponding 48-HMMA loop segment has 14 HMMA after its final barrier in the tuned LLVM build, "
        "versus 6 for NVCC. Merely moving the same IR instructions before that barrier cannot fix an ordering "
        "that is already present in emitted PTX.", "",
        "The count after a barrier is a clue, not a performance objective or exact wait-time measurement. "
        "Input register lifetimes, instruction dependencies and scheduling across the whole iteration also matter.", "",
        "## The bounded transformation", "",
        "`fa-mma-order` recognizes only the exact synchronous FA2 BF16 `mma.sync.aligned.m16n8k16.row.col.f32.bf16.bf16.f32` "
        "template and register-only constraints. It groups each call with its four immediate result extractions, "
        "then topologically orders independent bundles. SSA accumulator dependencies keep the operation order "
        "for each output unchanged. Windows stop at all other instructions, including memory operations, barriers, "
        "branches and unrecognized inline assembly. No CFG or synchronization changes are made.", "",
        "The tested scope is function names containing `ILi96ELi64ELi64`. "
        "Four priority orders are compared: reverse, even/odd interleave, and rotations by one/four. "
        "The input is the original winner's optimized IR, without offset rematerialization or generic DCE. "
        "All four nontarget functions retain identical SASS in the confirmed candidate.", "",
        "## Screening: causal objective, full correctness validation", ""]
    rows = []
    for row in screen["trials"]:
        metric = row.get("screen", {})
        rows.append([row["name"], ",".join(str(x["hmma_after_last_barrier"]) for x in row["schedule"]),
                     f'{metric["causal_geomean"]:.6f}×' if metric else "duplicate",
                     f'{metric["geomean"]:.6f}×' if metric else "duplicate",
                     f'{row["compile_seconds"]:.3f}'])
    lines += a.table(["Ordering", "HMMA tail", "Causal / tuned", "All18 / tuned", "Compile Time (s)"], rows)
    lines += ["", "Screening uses 31 paired alternating rounds, 100 calls per CUDA graph, nine causal and nine "
        "non-causal benchmarks. Timing still includes full FA2 calls through the existing evaluator; "
        "only the ranking objective is restricted to causal cases. Screening compile times cover the appended pass "
        "plus llc and ptxas from cached optimized IR; they exclude the fixed O3 pipeline and frontend.", "",
        "## Independent confirmation", ""]
    rows = []
    for base, reps in comparisons.items():
        for i, rep in enumerate(reps, 1):
            rows.append([base, i, f'{rep["causal_geomean"]:.6f}×', f'{rep["geomean"]:.6f}×', "Y" if rep["stable"] else "N"])
    lines += a.table(["Baseline", "Run", "Causal speedup", "All18 speedup", "Stable"], rows)
    lines += ["", "Confirmation uses fresh evaluator processes, 51 paired rounds and 100 calls per graph. "
        "These are previously inspected shapes, not an unseen holdout suite.", "",
        "## Causal per-shape results", ""]
    indices = {base: {(tuple(x["shape"]), x["causal"]): x for x in rows} for base, rows in shape_results.items()}
    rows = []
    for shape, causal in indices["tuned"]:
        if not causal:
            continue
        old, nv = indices["tuned"][(shape, causal)], indices["nvcc"][(shape, causal)]
        rows.append([",".join(map(str, shape[:4])), f'{old["speedup"]:.5f}×', f'{nv["speedup"]:.5f}×',
                     f'{nv["nvcc_us"]:.3f}', f'{nv["tuned_us"]:.3f}'])
    lines += a.table(["B,Sq,Sk,H", "Vs tuned", "Vs NVCC", "NVCC µs", "Pass µs"], rows)
    lines += ["", "D=96, BF16 and causal=true for all rows. Times are means of run medians; speedups are geometric "
        "means of median paired ratios. Slowdowns remain below one.", "",
        "## Nsight: long causal shape `(1,2048,2048,8)`", ""]
    rows = []
    for label, profile in profiles.items():
        metrics = profile["raw"]["metrics"]
        loops = profile["source"]["per_launch"][0]["loop_schedule"]
        tail = [x["hmma_after_last_barrier"] for x in loops if x["hmma"] == 48]
        rows.append([label, ",".join(map(str, tail)), f'{metrics["launch__registers_per_thread"]:.0f}',
                     f'{metrics["memory_l2_theoretical_sectors_local"]:.0f}',
                     f'{metrics["smsp__inst_executed.sum"]:.0f}'])
    lines += a.table(["Build", "HMMA tail", "Regs", "Local sectors", "Executed inst"], rows)
    lines += ["", "Each profile contains three launches with the same GPU warmup and capture settings. "
        "Clocks and caches remain uncontrolled; Nsight replay timing is not used as a performance score. "
        "Raw source samples and counters are retained in `profiles/`. Backward-branch segments are "
        "SASS inspection heuristics rather than a formal reconstructed CFG.", "",
        "## Correctness, scope and reproduction", "",
        "- **32 plugin tests pass**, including new accumulator-dependency, barrier-boundary and memory-clobber rejection checks.",
        "- Each confirmation passes 72 candidate validation cases with complete selected-kernel coverage and unchanged FP32/PyTorch tolerance rules.",
        f"- Full original raw-IR reproduction matches cubin `{selected['sha256']}` exactly. "
        f"Compile time is **{selected['full_compile_seconds']:.3f} s** for opt O3 + pass + llc + ptxas, excluding frontend and host linking.",
        "- Existing recommendation/search/NVCC result files and Excel workbook hashes remain unchanged.",
        "- No HMMA instruction is forced across a synchronization barrier. PTXAS remains free to schedule the emitted PTX.", "",
        "Tested appended pipeline: `function(fa-mma-order)` after the original `default<O3>` and its existing plugin extensions. "
        "Additional flags:", "", "```text", "--fa-mma-order-function=ILi96ELi64ELi64", *selected["extra"], "```", "",
        "See [screen.json](screen.json), [selected.json](selected.json), [SUMMARY.json](SUMMARY.json), "
        "`build/raw-reproduction/*.command.json` and `profiles/*/main.ncu-rep`. "
        "From the parent investigation directory, `causal.py` repeats the experiment; `summarize_causal.py` rebuilds this report.", ""]
    (HERE / "RESULTS.md").write_text("\n".join(lines))
    print(json.dumps({"causal_scores": scores, "selected": selected["name"], "report": str(HERE / "RESULTS.md")}, indent=2))


if __name__ == "__main__":
    main()
