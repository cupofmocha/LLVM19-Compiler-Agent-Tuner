"""Summarize paired evaluator runs and Nsight counters without conflating them."""
from pathlib import Path
import collections
import csv
import hashlib
import json
import math
import re
import statistics

HERE = Path(__file__).resolve().parent


def gm(values):
    return math.exp(statistics.mean(map(math.log, values)))


def number(value):
    try:
        return float(value.replace(",", ""))
    except (AttributeError, ValueError):
        return None


def raw(path):
    rows = list(csv.reader(path.open()))
    index = next(i for i, row in enumerate(rows) if row and row[0] == "ID")
    header = rows[index]
    measurements = [dict(zip(header, row)) for row in rows[index + 1:]
                    if len(row) == len(header) and row[0].isdigit()]
    assert len(measurements) == 3, (path, len(measurements))
    metrics = {}
    for key in header:
        values = [number(row[key]) for row in measurements]
        if all(v is not None for v in values):
            metrics[key] = statistics.mean(values)
    return {"launches": len(measurements), "kernels": sorted({r["Kernel Name"] for r in measurements}),
            "units": dict(zip(header, rows[index + 1])), "metrics": metrics,
            "per_launch": [{k: number(v) for k, v in row.items() if number(v) is not None} for row in measurements]}


def source(path):
    """NCU 2022.4 的 SASS CSV 每个启动有一对相同块；核对后每对只计一次。"""
    rows = list(csv.reader(path.open()))
    blocks, header, current = [], None, []
    for row in rows:
        if row and row[0] == "Address":
            if current:
                blocks.append(current)
            header, current = row, []
        elif header and len(row) == len(header) and row[0].startswith("0x"):
            current.append(dict(zip(header, row)))
    if current:
        blocks.append(current)
    original_count = len(blocks)
    # 对连续重复的整个表做字节等价比较，避免把同一启动的导出数据计算两次。
    if len(blocks) == 6:
        assert all(blocks[i] == blocks[i + 1] for i in (0, 2, 4)), "Unexpected duplicate source-page layout"
        blocks = blocks[::2]
    assert len(blocks) == 3, (path, len(blocks))
    stats = []
    for block in blocks:
        instructions = [{**r, "addr": int(r["Address"], 16)} for r in block]
        backedges = set()
        for r in instructions:
            match = re.search(r"\bBRA\b.*?(0x[0-9a-fA-F]+)", r["Source"])
            if match and int(match.group(1), 16) < r["addr"]:
                backedges.add((int(match.group(1), 16), r["addr"]))
        loops = [(lo, hi) for lo, hi in backedges
                 if any(lo <= r["addr"] <= hi and "HMMA" in r["Source"] for r in instructions)]
        hot = [(lo, hi) for lo, hi in loops
               if not any((lo, hi) != (a, b) and lo <= a and b <= hi for a, b in loops)]
        schedules = []
        for lo, hi in sorted(hot):
            part = [r for r in instructions if lo <= r["addr"] <= hi]
            barriers = [r["addr"] for r in part if "BAR.SYNC" in r["Source"]]
            schedules.append({"range": [hex(lo - instructions[0]["addr"]), hex(hi - instructions[0]["addr"])],
                              "hmma": sum("HMMA" in r["Source"] for r in part),
                              "barriers": [hex(a - instructions[0]["addr"]) for a in barriers],
                              "hmma_after_last_barrier": sum("HMMA" in r["Source"] and r["addr"] > barriers[-1] for r in part) if barriers else None})
        regions = collections.defaultdict(collections.Counter)
        opcodes = collections.Counter()
        top = []
        for r in instructions:
            a = r["addr"]
            region = ("all" if not hot else "loop" if any(lo <= a <= hi for lo, hi in hot)
                      else "before" if a < min(lo for lo, _ in hot)
                      else "after" if a > max(hi for _, hi in hot) else "between")
            c = regions[region]
            c["static_instructions"] += 1
            for key in ["Warp Stall Sampling (All Cycles)", "Instructions Executed",
                        "L1 Wavefronts Shared Excessive", "L2 Theoretical Sectors Global Excessive",
                        "L2 Theoretical Sectors Local"]:
                c[key] += number(r.get(key)) or 0
            for key in r:
                if key.startswith("stall_") and "(" not in key:
                    c[key] += number(r[key]) or 0
            opcode = re.search(r"(?:@!?P\d+\s+)?([A-Z][A-Z0-9]*(?:\.[A-Z0-9_]+)*)", r["Source"])
            if opcode:
                opcodes[opcode.group(1)] += number(r.get("Instructions Executed")) or 0
            top.append({"offset": hex(a - instructions[0]["addr"]), "source": r["Source"].strip(),
                        "region": region, "samples": number(r.get("Warp Stall Sampling (All Cycles)")) or 0,
                        "stalls": {k: number(v) or 0 for k, v in r.items() if k.startswith("stall_") and "(" not in k}})
        stats.append({"regions": dict(regions), "opcodes": dict(opcodes),
                      "loop_schedule": schedules,
                      "local_instructions": [{"offset": hex(r["addr"] - instructions[0]["addr"]),
                          "source": r["Source"].strip(), "warp_executions": number(r.get("Instructions Executed")),
                          "local_sectors": number(r.get("L2 Theoretical Sectors Local"))}
                          for r in instructions if re.search(r"\b(?:LDL|STL)\b", r["Source"])],
                      "hmma_loops": [(hex(lo - instructions[0]["addr"]), hex(hi - instructions[0]["addr"])) for lo, hi in hot],
                      "top_stall_locations": sorted(top, key=lambda r: -r["samples"])[:20]})
    return {"export_blocks": original_count, "launches_after_deduplication": len(blocks), "per_launch": stats}


def benchmarks(paths):
    reports = [json.loads(p.read_text()) for p in paths]
    keys = [(tuple(r["shape"]), r["causal"]) for r in reports[0]["benchmarks"]]
    by_report = [{(tuple(r["shape"]), r["causal"]): r for r in x["benchmarks"]} for x in reports]
    out = []
    for shape, causal in keys:
        rows = [x[(shape, causal)] for x in by_report]
        out.append({"shape": shape, "causal": causal,
                    "speedup": gm([r["median_paired_speedup"] for r in rows]),
                    "per_run_speedups": [r["median_paired_speedup"] for r in rows],
                    "nvcc_us": statistics.mean(r["timings"]["baseline"]["median_us"] for r in rows),
                    "tuned_us": statistics.mean(r["timings"]["candidate"]["median_us"] for r in rows)})
    return sorted(out, key=lambda r: r["speedup"])


def table(header, rows):
    rows = [header, *[[str(v) for v in row] for row in rows]]
    widths = [max(len(row[i]) for row in rows) for i in range(len(header))]
    line = lambda row: "|" + "|".join(v.ljust(w) for v, w in zip(row, widths)) + "|"
    return [line(rows[0]), line(["-" * w for w in widths]), *[line(row) for row in rows[1:]]]


def report(data):
    controls = json.loads((HERE / "controls.json").read_text())
    shapes = data.get("precision_benchmarks", data["benchmarks"])
    precision_checks = [r for r in data["additional_checks"] if "/precision-vs-nvcc-" in r["path"]]
    scores = [r["geomean"] for r in precision_checks]
    lines = ["# FA2 forward BF16 D96: LLVM versus NVCC on the worst shapes", "",
        "Run status: **completed**. Measurements and Nsight captures ran in `fa2:0.0` on 2026-11-16.", "",
        f"The saved tuned build remains **{gm(scores):.4f}× NVCC** in two longer-graph confirmation runs. "
        "The largest repeatable loss is the non-causal `(8,256,256,8)` shape. "
        "Two concrete targets were found: setup-only address-offset spills in the non-causal kernel, "
        "and different HMMA placement around synchronization in the causal kernel. "
        "No new pass was implemented or claimed to improve performance in this diagnostic run.", "",
        "## Worst shapes: fresh paired measurements", "",
        "Shapes are `(B,Sq,Sk,H)`; D=96 and BF16 are fixed. Speedup = NVCC time / tuned LLVM time; "
        "values below one preserve slowdowns. Times are means of each process's median latency. "
        "Speedups are geometric means of median paired ratios and need not exactly equal the ratio of rounded times.", ""]
    rows = []
    for name, shape, causal in controls["cases"]:
        r = next(r for r in shapes if tuple(r["shape"][:4]) == tuple(shape) and r["causal"] == causal)
        rows.append([",".join(map(str, shape)), "Y" if causal else "N", f'{r["nvcc_us"]:.3f}',
                     f'{r["tuned_us"]:.3f}', f'{r["speedup"]:.4f}×'])
    lines += table(["B,Sq,Sk,H", "Causal", "NVCC µs", "LLVM µs", "Speedup"], rows)
    lines += ["", "The first three targets were selected from the previous saved result before these measurements. "
        "The fourth is a matched long non-causal control. Complete rankings for all 18 benchmarks are in [SUMMARY.json](SUMMARY.json).", "",
        "## Timing reliability and correctness", ""]
    rows = []
    for r in [*data["runs"], *data["additional_checks"]]:
        name = Path(r["path"]).stem
        rows.append([name, f'{r["geomean"]:.6f}×', "Y" if r["stable"] else "N"])
    lines += table(["Run", "GeoMean", "Stable"], rows)
    lines += ["", "- Initial and closing measurements: 31 alternating paired rounds, 20 calls per CUDA graph, complete extended suite.",
        "- Higher precision confirmations: two fresh evaluator processes, 51 paired rounds, 100 calls per graph. "
        "Two identical-cubin checks use the same longer graphs.",
        "- The initial identical-cubin check flagged noise on the long non-causal shape. Both longer-graph self-checks passed "
        "the stability gate; they are retained separately rather than silently replacing the first result.",
        "- Every evaluator run uses the existing full validator, unchanged tolerances and selected-kernel coverage checks. "
        "Each covers 72 candidate validation records. Output and LSE are checked against FP32 references with the existing "
        "same-precision PyTorch tolerance rule; equal maximum errors do not prove bit-identical outputs.",
        "- Initial runs have identical candidate/NVCC maximum output error: `0.015394210815429688`. "
        "Each confirmation JSON retains full correctness evidence.", "",
        "## Nsight findings", "",
        "Eight build/workload combinations were captured twice, each with three kernel launches: the initial collection "
        "and a warmed-GPU repeat (48 captured launches total). The repeat adds a 1.5-billion-cycle GPU busy-wait before "
        "FA2 warmups; it does not change clock or power settings. The table below uses the warmed repeat.", ""]
    rows = []
    for name, _, _ in controls["cases"]:
        for label in ["nvcc", "tuned"]:
            x = data["warmed_profiles"][name][label]["raw"]
            m = x["metrics"]
            rows.append([name.replace("worst-", "").replace("control-", ""), label,
                         f'{m["launch__registers_per_thread"]:.0f}',
                         f'{m["launch__shared_mem_per_block_dynamic"]:.3f}',
                         f'{m["sm__warps_active.avg.pct_of_peak_sustained_active"]:.2f}',
                         f'{m["memory_l2_theoretical_sectors_local"]:.0f}'])
    lines += table(["Workload", "Build", "Regs", "SMEM kB", "Occ %", "Local sectors"], rows)
    lines += ["", "SMEM is dynamic shared memory in decimal kB. Local sectors are Nsight's theoretical local-memory "
        "L2 sectors (32 bytes per sector), not static ptxas spill bytes or measured DRAM traffic.", "",
        "### 1. Non-causal setup: two address offsets spill", "",
        "The aligned non-causal LLVM kernel uses 255 registers versus NVCC's 253. LLVM emits two `STL` stores "
        "and two `LDL` reloads; NVCC emits none in this selected kernel. The spilled values are 32-bit "
        "block-index × stride address offsets, not BF16-to-FP32 conversion results. "
        "They are written early and reloaded before the main loop. Across each tested non-causal launch, "
        "LLVM has 8,192 theoretical local sectors versus NVCC's zero. These local accesses occur only in setup; "
        "they are not repeated on every attention-loop iteration.", ""]
    ins = data["warmed_profiles"]["worst-noncausal"]["tuned"]["source"]["per_launch"][0]["local_instructions"]
    lines += table(["SASS offset", "Instruction", "Warp executions", "Local sectors"],
                   [[r["offset"], r["source"], f'{r["warp_executions"]:.0f}', f'{r["local_sectors"]:.0f}'] for r in ins])
    lines += ["", "**Next IR experiment:** selectively rematerialize these cheap integer offsets near their late consumers, "
        "or delay their definitions where safe. Require fewer local instructions/sectors and a repeatable unprofiled speedup. "
        "This addresses an observed inefficiency; its contribution to the total ~2.4% loss has not been isolated.", "",
        "### 2. Causal loop: a longer HMMA tail after synchronization", "",
        "Neither selected causal build has local-memory traffic. Both shared-memory allocations limit residency to "
        "two blocks/SM. Although LLVM allocates 202 registers versus NVCC's 168, the lower register count alone "
        "would not increase resident blocks under this shared-memory limit.", ""]
    rows = []
    for label in ["nvcc", "tuned"]:
        schedules = data["warmed_profiles"]["worst-causal-long"][label]["source"]["per_launch"][0]["loop_schedule"]
        r = next(x for x in schedules if x["hmma"] == 48)
        rows.append([label, "–".join(r["range"]), r["hmma"], ",".join(r["barriers"]), r["hmma_after_last_barrier"]])
    lines += table(["Build", "Loop segment", "HMMA", "BAR.SYNC offsets", "HMMA after last BAR"], rows)
    lines += ["", "These are static counts in the corresponding 48-HMMA backward-branch segment. "
        "Both the initial and warmed captures show this layout. It is a scheduling/dependency lead, "
        "not evidence that moving eight instructions across a barrier is automatically legal or profitable.", "",
        "**Next scheduling experiment:** inspect accumulator dependencies and async-copy/shared-memory lifetimes "
        "around the final barrier, then alter only provably independent work. An LLVM IR plugin can affect dependencies "
        "and liveness; direct machine scheduling requires backend work, and PTXAS still determines final SASS.", "",
        "### 3. No global-access vectorization defect found here", "",
        "For all profiled shapes/builds, theoretical global sectors equal ideal global sectors. "
        "The backward kernel's previous split-store repair is therefore not supported as a fix for this BF16 case. "
        "The existing `fa-sink-half-converts` is FP16-specific and does not target the observed integer spills.", "",
        "## Profiling limits", "",
        "- Performance ratios above come only from ordinary evaluator runs. Nsight replay times are diagnostic and are not used as benchmark scores.",
        "- `--cache-control none --clock-control none` preserves normal settings. Nsight warns about uncontrolled caches/clocks; "
        "both initial and warmed captures still have differing boost clocks. The repeat confirms code/traffic patterns but does not eliminate this timing limitation. Per-launch clock metrics are saved. "
        "No small percentage change in a single profiler timing is treated as a win.",
        "- Warp stall samples are statistical, with differing sample totals across launches. Raw sample totals cannot be read as exact elapsed-time contributions. "
        "`SUMMARY.json` retains per-launch counters, source samples and dynamic instruction counts.",
        "- Backward-branch address ranges are a SASS inspection heuristic; overlapping/peeled loop regions are not a reconstructed formal CFG.", "",
        "## Saved evidence and reproduction", "",
        "- [controls.json](controls.json): frozen binary hashes, saved flags, selected shapes, protected original outputs.",
        "- [SUMMARY.json](SUMMARY.json): full timing rankings, initial and warmed per-launch profiles, spill locations and loop layouts.",
        "- `evals/*.json`: unchanged evaluator reports, with command manifests and stdout/stderr alongside them.",
        "- `profiles*/<case>/<build>/main.ncu-rep`, `raw.csv`, `source.csv`: Nsight reports and exports.",
        "- `tuned-sass.stdout`, `nvcc-sass.stdout`, `*-resources.stdout`: full disassembly and static resource data.",
        "- [run.py](run.py): initial collection; `run.py precision`: longer-graph checks; `run.py warm-profile`: warmed captures.",
        "- [analyze.py](analyze.py): rebuild this report and machine-readable summary. NCU 2022.4 exports duplicated SASS tables; "
        "the analyzer verifies each pair is identical and counts it once.", "",
        "Saved recommendations, compiler flags, pass implementations and Excel workbook were not modified.", "",
        "Metric interpretation follows the [NVIDIA Nsight Compute profiling guide](https://docs.nvidia.com/nsight-compute/ProfilingGuide/index.html).", ""]
    if (HERE / "offset-remat/RESULTS.md").exists():
        lines += ["Follow-up: the targeted pass implementation, cleanup ablation and independent confirmations "
                  "are documented in [the offset-rematerialization results](offset-remat/RESULTS.md).", ""]
    if (HERE / "causal-scheduling/RESULTS.md").exists():
        lines += ["The causal-loop follow-up is documented in [the MMA scheduling results](causal-scheduling/RESULTS.md).", ""]
    (HERE / "RESULTS.md").write_text("\n".join(lines))


def main():
    paths = sorted((HERE / "evals").glob("tuned-vs-nvcc-[123].json"))
    data = {"measurements": [str(p.relative_to(HERE)) for p in paths]}
    if paths:
        data["benchmarks"] = benchmarks(paths)
        data["runs"] = []
        for p in paths:
            r = json.loads(p.read_text())
            data["runs"].append({"path": str(p.relative_to(HERE)), "status": r["status"],
                "geomean": gm([x["median_paired_speedup"] for x in r["benchmarks"]]),
                "stable": r["timing_stability_check_passed"], "coverage": r["coverage"]["complete"],
                "candidate_validation_records": sum(v["artifact"] == "candidate" for v in r["validation"]),
                "max_output_error": {a: max(v["max_abs_output_error"] for v in r["validation"] if v["artifact"] == a)
                                     for a in ["candidate", "baseline"]}})
    precision = sorted((HERE / "evals").glob("precision-vs-nvcc-[12].json"))
    if precision:
        data["precision_benchmarks"] = benchmarks(precision)
    data["additional_checks"] = []
    for p in sorted((HERE / "evals").glob("*.json")):
        if p in paths or p.name.endswith(".command.json"):
            continue
        r = json.loads(p.read_text())
        data["additional_checks"].append({"path": str(p.relative_to(HERE)), "status": r["status"],
            "geomean": gm([x["median_paired_speedup"] for x in r["benchmarks"]]),
            "stable": r["timing_stability_check_passed"], "rounds": r["rounds"], "launches_per_graph": r["launches_per_graph"],
            "noisy_shapes": [{"shape": x["shape"], "causal": x["causal"]} for x in r["benchmarks"] if any(t["noisy"] for t in x["timings"].values())]})
    for folder, key in [("profiles", "profiles"), ("profiles-warmed", "warmed_profiles")]:
        profiles = {}
        for p in sorted((HERE / folder).glob("*/*/raw.csv")):
            profiles.setdefault(p.parent.parent.name, {})[p.parent.name] = {
                "raw": raw(p), "source": source(p.with_name("source.csv")) if p.with_name("source.csv").exists() else None}
        data[key] = profiles
    (HERE / "SUMMARY.json").write_text(json.dumps(data, indent=2) + "\n")
    if len(data["warmed_profiles"]) == 4 and all(len(v) == 2 and all(x["source"] for x in v.values()) for v in data["warmed_profiles"].values()):
        report(data)
        protected = json.loads((HERE / "controls.json").read_text())["protected"]
        unchanged = {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() == expected for p, expected in protected.items()}
        assert all(unchanged.values()), unchanged
        (HERE / "status.json").write_text(json.dumps({"status": "completed", "protected_unchanged": unchanged}, indent=2) + "\n")
    print(json.dumps({"runs": data.get("runs"), "worst_shapes": data.get("benchmarks", [])[:5],
                      "profiles_collected": {k: list(v) for k, v in data["profiles"].items()},
                      "warmed_profiles_collected": {k: list(v) for k, v in data["warmed_profiles"].items()}}, indent=2))


if __name__ == "__main__":
    main()
