"""Bounded causal-only register-MMA scheduling experiment; no barrier movement."""
from pathlib import Path
import json
import re
import shutil
import time
import remat as m
import run as r
import analyze as a

HERE = r.HERE / "causal-scheduling"


def schedule(cubin, name):
    text, _ = m.command(["cuobjdump", "--dump-sass", cubin], f"build/{name}/sass")
    for fn in re.split(r"Function : ", text)[1:]:
        if "ILi96ELi64ELi64" not in fn.splitlines()[0] or "ELb0ELb1ELb0ELb0ELb1ELb1ELb0EEv" not in fn.splitlines()[0]:
            continue
        instructions = []
        for line in fn.splitlines()[1:]:
            match = re.match(r"\s*/\*([0-9a-f]+)\*/\s*(.*?)\s*;", line)
            if match:
                instructions.append((int(match.group(1), 16), match.group(2)))
        loops = []
        for addr, source in instructions:
            match = re.search(r"\bBRA\b.*?(0x[0-9a-f]+)", source)
            if not match:
                continue
            start = int(match.group(1), 16)
            part = [(x, s) for x, s in instructions if start <= x <= addr]
            if start >= addr or sum("HMMA" in s for _, s in part) != 48:
                continue
            bars = [x for x, s in part if "BAR.SYNC" in s]
            loops.append({"start": hex(start), "end": hex(addr), "hmma": 48,
                          "hmma_after_last_barrier": sum("HMMA" in s and x > bars[-1] for x, s in part) if bars else None})
        return loops
    raise RuntimeError("Selected causal kernel not found")


def evaluate(label, cubin, baseline, rounds=31):
    result = m.evaluate(label, cubin, baseline, launches=100, rounds=rounds)
    report = json.loads(Path(result["path"]).read_text())
    result["causal_geomean"] = a.gm([x["median_paired_speedup"] for x in report["benchmarks"] if x["causal"]])
    r.log(f"{label}: causal-only={result['causal_geomean']:.6f}x")
    return result


def main():
    controls = r.prepare()
    HERE.mkdir(parents=True, exist_ok=True)
    m.HERE = HERE
    m.PLUGIN = HERE / "build/libFAPasses.so"
    m.FILTER = "ILi96ELi64ELi64"
    m.PLUGIN.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(r.ROOT / "pass-plugin/libFAPasses.so", m.PLUGIN)
    shutil.copy2(r.ROOT / "pass-plugin/FAPasses.cpp", HERE / "build/FAPasses.cpp")
    r.save(HERE / "manifest.json", {"kernel": r.KERNEL, "plugin_sha256": r.sha(m.PLUGIN),
        "source_sha256": r.sha(HERE / "build/FAPasses.cpp"), "input_sha256": r.sha(m.CONTROL),
        "original_controls": controls, "objective": "causal geometric mean; all 18 shapes checked for regression"})
    control = m.compile_one("control")
    assert control["sha256"] == controls["artifacts"]["tuned"]["sha256"]
    control["schedule"] = schedule(control["cubin"], "control")
    rows = []
    seen = {control["sha256"]: "control"}
    for name, options in [("reverse", ["--fa-mma-order-mode=reverse"]),
                          ("interleave", ["--fa-mma-order-mode=interleave"]),
                          ("rotate1", ["--fa-mma-order-mode=rotate", "--fa-mma-order-rotate=1"]),
                          ("rotate4", ["--fa-mma-order-mode=rotate", "--fa-mma-order-rotate=4"])]:
        row = m.compile_one(name, options, passes="function(fa-mma-order)", filter_argument="--fa-mma-order-function")
        row["schedule"] = schedule(row["cubin"], name)
        r.log(f"{name} HMMA tail: {row['schedule']}")
        if row["sha256"] in seen:
            row["duplicate_of"] = seen[row["sha256"]]
        else:
            seen[row["sha256"]] = name
            row["screen"] = evaluate(name + "-vs-tuned", row["cubin"], controls["artifacts"]["tuned"]["path"])
        rows.append(row)
        r.save(HERE / "screen.json", {"control": control, "trials": rows})
    candidates = [x for x in rows if x.get("screen", {}).get("stable")]
    if not candidates:
        r.save(HERE / "complete.json", {"status": "completed", "trials": rows, "all_duplicate": True})
        return
    best = max(candidates, key=lambda x: x["screen"]["causal_geomean"])
    best["confirmations"] = []
    for i in (1, 2):
        for label in (["tuned", "nvcc"] if i == 1 else ["nvcc", "tuned"]):
            best["confirmations"].append({"baseline": label, **evaluate(f"best-vs-{label}-{i}", best["cubin"],
                controls["artifacts"][label]["path"], rounds=51)})
    r.save(HERE / "selected.json", best)
    # Rebuild from original raw IR to verify the entire pipeline, not only the cached tail.
    raw = r.ROOT / "LLVM19_kernel_results" / r.KERNEL / "search/cas/c5/c500abbefea1a3de2908e5accc307b4604a518cf972541d217ee64c8e5b040f2"
    flags = list(controls["saved_flags"]["opt"])
    flags[0] = f"-load-pass-plugin={m.PLUGIN}"
    folder = HERE / "build/raw-reproduction"
    start = time.monotonic()
    m.command([m.BIN / "opt", "-passes=default<O3>,function(fa-mma-order),verify", raw,
        "-o", folder / "opt.bc", *flags, f"--fa-mma-order-function={m.FILTER}", *best["extra"]], "build/raw-reproduction/opt")
    m.command([m.BIN / "llc", "-O3", "-march=nvptx64", "-mcpu=sm_86", "-mattr=+ptx80", "--nvptx-prec-divf32=0",
        folder / "opt.bc", "-o", folder / "k.ptx"], "build/raw-reproduction/llc")
    m.command(["ptxas", "-arch=sm_86", "-O3", "-v", folder / "k.ptx", "-o", folder / "k.cubin"], "build/raw-reproduction/ptxas")
    best["full_compile_seconds"] = time.monotonic() - start
    assert r.sha(folder / "k.cubin") == best["sha256"]
    r.save(HERE / "selected.json", best)
    # Capture long causal shape using the same profiler protocol as the earlier diagnosis.
    for label, cubin in [("tuned", controls["artifacts"]["tuned"]["path"]),
                          ("nvcc", controls["artifacts"]["nvcc"]["path"]), ("candidate", best["cubin"])]:
        folder = HERE / "profiles" / label
        so = r.build.extension(r.parse(r.KERNEL), Path(cubin), "fa_cand")
        work = [r.PY, r.__file__, "worker-warm", "1,2048,2048,8", "1", so]
        cmd = ["ncu", "--cache-control", "none", "--clock-control", "none", "--kernel-name", "regex:flash_fwd_kernel",
               "--launch-skip", "4", "--launch-count", "3"]
        for section in ["LaunchStats", "Occupancy", "SpeedOfLight", "MemoryWorkloadAnalysis", "WarpStateStats", "SourceCounters"]:
            cmd += ["--section", section]
        cmd += ["--sampling-interval", "0", "--import-source", "no", "-f", "-o", folder / "main", *work]
        r.log(f"Causal Nsight confirmation: {label}")
        m.command(cmd, f"profiles/{label}/collect", gpu=True, env=r.build.runtime_env())
        for page, extra in [("raw", []), ("source", ["--print-source", "sass"])]:
            text, _ = m.command(["ncu", "--import", folder / "main.ncu-rep", "--page", page, "--csv", *extra], f"profiles/{label}/export-{page}")
            (folder / f"{page}.csv").write_text(text)
    protected = {p: r.sha(p) == digest for p, digest in controls["protected"].items()}
    assert all(protected.values()), protected
    r.save(HERE / "complete.json", {"status": "completed", "selected": best, "raw_reproduced": True,
                                   "protected_unchanged": protected})
    r.log("Causal scheduling experiment completed")


if __name__ == "__main__":
    main()
