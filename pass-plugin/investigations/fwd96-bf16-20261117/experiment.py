"""Idle-GPU retests, then the fixed 5×2 if-conversion/inlining experiment.

The old binaries/results are preserved. Every new score must pass both the
shared evaluator's GPU guard and the parent process's GPU guard.
"""
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import argparse
import json
import shutil
import sys
import time

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "fwd96-bf16-20261116"
sys.path.insert(0, str(PREVIOUS))
import run as p
import analyze as a
from gpu_guard import GpuIsolation, GpuIsolationError

BIN = p.ROOT / "toolchain/llvm-19.1.3/bin"
THRESHOLDS = [0, 16, 32, 64, 160]
INLINING = [7200, 14400]


class Experiment:
    def __init__(self, resume=None):
        stamp = Path(resume).name if resume else datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d-%H%M%S")
        self.folder = Path(resume).resolve() if resume else HERE / "runs" / stamp
        if not resume:
            self.folder.mkdir(parents=True, exist_ok=False)
        (HERE / "LATEST").write_text(str(self.folder) + "\n")
        self.control = p.prepare()
        self.cubins = {name: Path(x["path"]) for name, x in self.control["artifacts"].items()}
        self.raw = p.ROOT / "LLVM19_kernel_results" / p.KERNEL / "search/cas/c5/c500abbefea1a3de2908e5accc307b4604a518cf972541d217ee64c8e5b040f2"
        self.plugin = self.folder / "build/libFAPasses-grid.so"
        self.plugin.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(self.control["saved_flags"]["opt"][0].split("=", 1)[1]), self.plugin)
        saved = json.loads((self.folder / "SUMMARY.json").read_text()) if resume else None
        self.protected = saved["protected"] if saved else {path: p.sha(path) for path in self.control["protected"]}
        self.data = {"status": "running", "run": stamp, "kernel": p.KERNEL, "timezone": "Asia/Shanghai",
            "protected": self.protected, "original_controls": self.control, "raw_sha256": p.sha(self.raw),
            "grid_plugin_sha256": p.sha(self.plugin), "thresholds": THRESHOLDS, "inline_thresholds": INLINING,
            "retests": {}, "grid": [], "confirmations": [], "evaluations": [],
            "protocol": {"screen_workloads": "default (6 benchmarks)", "confirm_workloads": "extended (18 benchmarks)",
                "retest_rounds": 51, "screen_rounds": 31, "confirm_rounds": 51, "launches_per_graph": 100,
                "other_flags": self.control["saved_flags"], "gpu_device": 0,
                "promising": "screen >1.002x overall, or >1.005x causal/noncausal with overall >=0.998; at most 3 unique binaries"}}
        if saved:
            self.data = saved
            self.data["status"] = "running"
        self.save()
        p.log(f"Run directory: {self.folder}")

    def save(self):
        p.save(self.folder / "SUMMARY.json", self.data)

    def command(self, command, label, gpu=False):
        return p.command(command, self.folder / label, gpu=gpu)

    def evaluate(self, label, candidate, baseline, workloads="extended", rounds=51):
        # 恢复时只复用有完整内外 GPU 检查、且计时稳定的本次实验记录。
        for result in reversed(self.data["evaluations"]):
            if result["label"] == label and result.get("gpu_clean") and result.get("stable"):
                report = json.loads(Path(result["path"]).read_text())
                assert report["artifacts"]["candidate"]["sha256"] == p.sha(candidate)
                assert report["artifacts"]["baseline"]["sha256"] == p.sha(baseline)
                assert report["workload_profile"] == workloads and report["rounds"] == rounds
                assert report["launches_per_graph"] == 100
                return result
        attempt = 0
        while True:
            attempt += 1
            out = self.folder / "evals" / f"{label}-a{attempt}.json"
            prefix = out.with_suffix("")
            if out.exists() or prefix.with_suffix(".gpu-isolation.json").exists():
                continue
            p.log(f"Evaluate {label}, attempt {attempt}; checking GPU0 idle first")
            try:
                self.command([p.PY, p.AUT / "evaluate.py", "--file", p.KERNEL,
                    "--cubin", candidate, "--baseline", baseline, "--workloads", workloads,
                    "--rounds", str(rounds), "--launches", "100", "--output", out],
                    prefix.relative_to(self.folder), gpu=True)
            except Exception as exc:
                report = json.loads(out.read_text()) if out.exists() else {}
                guard_path = prefix.with_suffix(".gpu-isolation.json")
                guard = json.loads(guard_path.read_text()) if guard_path.exists() else {}
                isolation_failure = (isinstance(exc, GpuIsolationError) or
                    report.get("error_type") == "GpuIsolationError" or
                    (guard and not guard.get("clean")))
                self.data["evaluations"].append({"label": label, "attempt": attempt, "status": "rejected",
                    "reason": str(exc), "report": str(out), "gpu_isolation_failure": isolation_failure})
                self.save()
                if isolation_failure:
                    p.log(f"Rejected shared-GPU attempt; waiting and retrying {label}: {exc}")
                    continue
                raise
            report = json.loads(out.read_text())
            assert report["status"] == "passed", report.get("error")
            assert report["coverage"]["complete"]
            assert report["gpu_isolation"]["clean"]
            assert report["artifacts"]["candidate"]["sha256"] == p.sha(candidate)
            assert report["artifacts"]["baseline"]["sha256"] == p.sha(baseline)
            parent_guard = json.loads(prefix.with_suffix(".gpu-isolation.json").read_text())
            assert parent_guard["clean"]
            rows = report["benchmarks"]
            result = {"label": label, "path": str(out), "all": a.gm(x["median_paired_speedup"] for x in rows),
                "causal": a.gm(x["median_paired_speedup"] for x in rows if x["causal"]),
                "noncausal": a.gm(x["median_paired_speedup"] for x in rows if not x["causal"]),
                "worst": min(x["median_paired_speedup"] for x in rows),
                "stable": report["timing_stability_check_passed"], "gpu_clean": True, "workloads": workloads}
            self.data["evaluations"].append(result)
            self.save()
            p.log(f"{label}: all={result['all']:.6f}x causal={result['causal']:.6f}x noncausal={result['noncausal']:.6f}x stable={result['stable']}")
            if not result["stable"] and attempt < 3:
                p.log("Timing stability failed; retaining result and taking another independent measurement")
                continue
            return result

    def retest(self):
        self.data["phase"] = "retest"
        self.save()
        for i in (1, 2):
            self.evaluate(f"control-vs-nvcc-{i}", self.cubins["tuned"], self.cubins["nvcc"])
        self.evaluate("identical-control-selfcheck", self.cubins["tuned"], self.cubins["tuned"])
        variants = {"offset-remat": PREVIOUS / "offset-remat/build/pure-remat/k.cubin"}
        variants.update({f"mma-{name}": PREVIOUS / "causal-scheduling/build" / name / "k.cubin"
                         for name in ["reverse", "interleave", "rotate1", "rotate4"]})
        for name, source in variants.items():
            destination = self.folder / "build/retest" / f"{name}.cubin"
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            row = {"source": str(source), "cubin": str(destination), "sha256": p.sha(destination), "vs_tuned": [], "vs_nvcc": []}
            for i in (1, 2):
                row["vs_tuned"].append(self.evaluate(f"retest-{name}-vs-tuned-{i}", destination, self.cubins["tuned"]))
            self.data["retests"][name] = row
            self.save()
        best_mma = max((name for name in variants if name.startswith("mma-")),
            key=lambda name: a.gm(x["causal"] for x in self.data["retests"][name]["vs_tuned"]))
        for name in ["offset-remat", best_mma]:
            row = self.data["retests"][name]
            for i in (1, 2):
                row["vs_nvcc"].append(self.evaluate(f"retest-{name}-vs-nvcc-{i}", row["cubin"], self.cubins["nvcc"]))
            self.save()

    def compile(self, threshold, inline):
        name = f"ifcvt{threshold}-inline{inline}"
        folder = self.folder / "build" / name
        flags = [f"-load-pass-plugin={self.plugin}",
                 *[f for f in self.control["saved_flags"]["opt"][1:] if not f.startswith("--inline-threshold=")],
                 f"--inline-threshold={inline}", f"--fa-ifcvt-max-insts={threshold}"]
        start = time.monotonic()
        p.log(f"Compile {name}: fixed O3 pipeline, llc and ptxas flags")
        self.command([BIN / "opt", "-passes=default<O3>,verify", self.raw, "-o", folder / "opt.bc", *flags],
            f"build/{name}/opt")
        self.command([BIN / "llc", "-O3", "-march=nvptx64", "-mcpu=sm_86", "-mattr=+ptx80", "--nvptx-prec-divf32=0",
            folder / "opt.bc", "-o", folder / "k.ptx"], f"build/{name}/llc")
        self.command(["ptxas", "-arch=sm_86", "-O3", "-v", folder / "k.ptx", "-o", folder / "k.cubin"], f"build/{name}/ptxas")
        row = {"name": name, "ifcvt": threshold, "inline": inline, "flags": flags,
               "cubin": str(folder / "k.cubin"), "sha256": p.sha(folder / "k.cubin"),
               "compile_seconds": time.monotonic() - start}
        p.save(folder / "result.json", row)
        return row

    def search(self):
        self.data["phase"] = "ifcvt-inline-grid"
        self.save()
        # Rebuild the exact current configuration first, then all nine alternatives.
        pairs = [(160, 14400)] + [(t, i) for i in INLINING for t in THRESHOLDS if (t, i) != (160, 14400)]
        seen = {p.sha(self.cubins["tuned"]): "baseline"}
        for threshold, inline in pairs:
            existing = next((r for r in self.data["grid"] if r["ifcvt"] == threshold and r["inline"] == inline), None)
            if existing:
                assert p.sha(existing["cubin"]) == existing["sha256"]
                seen.setdefault(existing["sha256"], existing["name"])
                continue
            row = self.compile(threshold, inline)
            if (threshold, inline) == (160, 14400):
                assert row["sha256"] == p.sha(self.cubins["tuned"]), "Exact control build mismatch"
            if row["sha256"] in seen:
                row["duplicate_of"] = seen[row["sha256"]]
                p.log(f"{row['name']}: identical cubin to {row['duplicate_of']}")
            else:
                seen[row["sha256"]] = row["name"]
                row["screen"] = self.evaluate(f"screen-{row['name']}", row["cubin"], self.cubins["tuned"], workloads="default", rounds=31)
            self.data["grid"].append(row)
            self.save()
        eligible = [row for row in self.data["grid"] if row.get("screen", {}).get("stable") and
            (row["screen"]["all"] > 1.002 or (max(row["screen"]["causal"], row["screen"]["noncausal"]) > 1.005 and row["screen"]["all"] >= 0.998))]
        finalists = []
        for metric in ["all", "causal", "noncausal"]:
            if eligible:
                row = max(eligible, key=lambda row: row["screen"][metric])
                if row not in finalists:
                    finalists.append(row)
        # If no configuration crosses the promising threshold, still check the best distinct alternative.
        if not finalists:
            measured = [row for row in self.data["grid"] if row.get("screen", {}).get("stable")]
            if measured:
                finalists = [max(measured, key=lambda row: row["screen"]["all"])]
        self.data["phase"] = "full-suite-confirmation"
        self.save()
        for candidate in finalists:
            row = {"name": candidate["name"], "cubin": candidate["cubin"], "screen": candidate["screen"], "measurements": []}
            for i in (1, 2):
                for base in (["tuned", "nvcc"] if i == 1 else ["nvcc", "tuned"]):
                    measurement = self.evaluate(f"confirm-{candidate['name']}-vs-{base}-{i}", candidate["cubin"], self.cubins[base])
                    row["measurements"].append({"baseline": base, **measurement})
            self.data["confirmations"].append(row)
            self.save()
        self.evaluate("closing-control-vs-nvcc", self.cubins["tuned"], self.cubins["nvcc"])

    def run(self):
        self.retest()
        self.search()
        unchanged = {path: p.sha(path) == digest for path, digest in self.protected.items()}
        assert all(unchanged.values()), unchanged
        self.data.update(status="completed", protected_unchanged=unchanged)
        self.save()
        self.command([sys.executable, HERE / "report.py", self.folder], "report")
        p.log(f"Completed: {self.folder}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", type=Path, help="reuse only clean, stable measurements from an interrupted run")
    experiment = Experiment(parser.parse_args().resume)
    try:
        experiment.run()
    except Exception as exc:
        experiment.data.update(status="failed", error=str(exc))
        experiment.save()
        raise
