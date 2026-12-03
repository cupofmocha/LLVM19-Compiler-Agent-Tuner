"""Focused D96 FP16 experiments with a frozen tuned build and startup-only GPU check."""
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import argparse
import fcntl
import hashlib
import itertools
import json
import math
import os
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
AUT = ROOT / "autotuner"
sys.path[:0] = [str(ROOT), str(AUT), str(AUT / "tuning-agent")]
import build
import kernels
from gpu_guard import STARTUP_ENV, startup_check
from agent.pipeline import StageCache
from agent.spec import Project

KERNEL = "flash_fwd_hdim96_fp16_sm80"
SAVED = ROOT / "LLVM19_kernel_results" / KERNEL
BIN = ROOT / "toolchain/llvm-19.1.3/bin"
PY = "/data1/miniconda3/bin/python3"


def log(message):
    print(time.strftime("%H:%M:%S ") + message, flush=True)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, default=str) + "\n")


def gm(values):
    return math.exp(statistics.mean(math.log(v) for v in values))


def command(cmd, prefix, gpu=False, env=None, timeout=1200):
    prefix = Path(prefix)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    cmd = list(map(str, cmd))
    save(prefix.with_suffix(".command.json"), cmd)
    with open(ROOT / "LLVM19_kernel_results/gpu.lock", "a") as lock:
        if gpu:
            fcntl.flock(lock, fcntl.LOCK_EX)
        started = time.monotonic()
        proc = subprocess.run(cmd, cwd=AUT, env=env, capture_output=True, text=True, timeout=timeout)
    prefix.with_suffix(".stdout").write_text(proc.stdout)
    prefix.with_suffix(".stderr").write_text(proc.stderr)
    if proc.returncode:
        raise RuntimeError(f"Command failed: {cmd[0]}: {proc.stderr[-2000:]} {proc.stdout[-1200:]}")
    return proc.stdout, time.monotonic() - started


def evaluate(folder, label, candidate, baseline, rounds=31, workloads="extended"):
    path = folder / "evals" / f"{label}.json"
    for attempt in range(1, 4):
        output = path if attempt == 1 else path.with_stem(path.stem + f"-retry{attempt}")
        command([PY, AUT / "evaluate.py", "--file", KERNEL, "--cubin", candidate, "--baseline", baseline,
                 "--workloads", workloads, "--rounds", rounds, "--launches", 100, "--output", output], output.with_suffix(""), gpu=True)
        data = json.loads(output.read_text())
        assert data["status"] == "passed" and data["coverage"]["complete"]
        assert data["artifacts"]["candidate"]["sha256"] == sha(candidate)
        assert data["artifacts"]["baseline"]["sha256"] == sha(baseline)
        rows = data["benchmarks"]
        cases = {}
        for record in data["validation"]:
            key = json.dumps([record.get(k) for k in ["case", "shape", "causal", "seed", "scale"]])
            cases.setdefault(key, {})[record["artifact"]] = record
        regressions = []
        for key, records in cases.items():
            if "candidate" not in records or "baseline" not in records:
                continue
            for metric in ["max_abs_output_error", "max_abs_lse_error"]:
                if records["candidate"].get(metric, 0) > records["baseline"].get(metric, 0) + 1e-6:
                    regressions.append({"case": key, "metric": metric})
        result = {"path": str(output), "all": gm(r["median_paired_speedup"] for r in rows),
                  "causal": gm(r["median_paired_speedup"] for r in rows if r["causal"]),
                  "noncausal": gm(r["median_paired_speedup"] for r in rows if not r["causal"]),
                  "long_causal": next(r["median_paired_speedup"] for r in rows if r["shape"][:4] == [1,2048,2048,8] and r["causal"]),
                  "worst": min(r["median_paired_speedup"] for r in rows), "stable": data["timing_stability_check_passed"],
                  "accuracy_regressions": regressions}
        log(f"{label}: all={result['all']:.6f} causal={result['causal']:.6f} long-causal={result['long_causal']:.6f} stable={result['stable']}")
        if result["stable"]:
            return result
    return result


def profile(folder, label, cubin, shape=(1,2048,2048,8), causal=True):
    so = build.extension(kernels.parse(KERNEL), Path(cubin), "fa_cand")
    target = folder / "profiles" / label
    target.mkdir(parents=True, exist_ok=True)
    cmd = ["ncu", "--cache-control", "none", "--clock-control", "none", "--kernel-name", "regex:flash_fwd_kernel",
           "--launch-skip", 4, "--launch-count", 3]
    for section in ["LaunchStats", "Occupancy", "SpeedOfLight", "MemoryWorkloadAnalysis", "WarpStateStats", "SourceCounters"]:
        cmd += ["--section", section]
    cmd += ["--sampling-interval", 0, "--import-source", "no", "-f", "-o", target / "main",
            PY, __file__, "worker", "--shape", ",".join(map(str, shape)), "--causal", str(int(causal)), "--so", so]
    log(f"Nsight {label}: {shape}, causal={causal}")
    command(cmd, target / "collect", gpu=True, env=build.runtime_env())
    for page, extra in [("raw", []), ("source", ["--print-source", "sass"])]:
        text, _ = command(["ncu", "--import", target / "main.ncu-rep", "--page", page, "--csv", *extra], target / f"export-{page}")
        (target / f"{page}.csv").write_text(text)


def worker(shape, causal, so):
    import torch as t
    import evaluate as ev
    t.cuda.set_device(0)
    t.backends.cuda.matmul.allow_tf32 = False
    t.backends.cudnn.allow_tf32 = False
    case = ev.Case(t, kernels.parse(KERNEL), tuple(map(int, shape.split(","))), bool(int(causal)), 123, 1.0)
    ext = ev.load(so, "fa_cand")
    out = case.outputs()[0]
    t.cuda._sleep(1_500_000_000)
    t.cuda.synchronize()
    case.verify(case.call(ext, out))
    for _ in range(20):
        case.call(ext, out)
    t.cuda.synchronize()


def accuracy_worker(so, baseline_so, output):
    """逐元素比较候选与 tuned 的 output/LSE，并复用原有参考值和边界检查。"""
    import torch as t
    import evaluate as ev
    t.set_num_threads(1)
    t.cuda.set_device(0)
    t.backends.cuda.matmul.allow_tf32 = False
    t.backends.cudnn.allow_tf32 = False
    kernel = kernels.parse(KERNEL)
    candidate = ev.load(so, "fa_cand")
    baseline = ev.load(baseline_so, "fa_base")
    shapes = list(dict.fromkeys(tuple(x) for profile in ["validate", "extended"] for x in ev.shapes(kernel, profile)))
    records, excluded = [], []
    for shape in shapes:
        for causal in [False, True]:
            for seed, scale in ev.TRIALS:
                case = ev.Case(t, kernel, shape, causal, seed, scale)
                try:
                    results = []
                    for extension in [candidate, baseline]:
                        out, guards = case.outputs(guard=True)
                        result = case.call(extension, out)
                        t.cuda.synchronize()
                        case.verify(result)
                        ev.check_guards(guards)
                        case.check_inputs()
                        results.append(tuple(x.clone() for x in result))
                except ev.NotBuilt:
                    excluded.append({"shape": shape, "causal": causal, "seed": seed, "scale": scale})
                    break
                equal = [t.equal(a, b) for a, b in zip(*results)]
                record = {"shape": shape, "causal": causal, "seed": seed, "scale": scale,
                          "output_equal": equal[0], "lse_equal": equal[1]}
                records.append(record)
    assert records, "No accuracy case executed"
    report = {"status": "passed" if all(r["output_equal"] and r["lse_equal"] for r in records) else "different",
              "comparison": "torch.equal on every output and LSE element, candidate vs frozen tuned build",
              "cases": len(records), "records": records, "excluded": excluded}
    save(Path(output), report)
    assert report["status"] == "passed", "Outputs differ; inspect accuracy report before promotion"
    log(f"Exact output/LSE equality passed: {len(records)} cases")


def initialize():
    stamp = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d-%H%M%S")
    folder = HERE / "runs" / stamp
    folder.mkdir(parents=True, exist_ok=False)
    (HERE / "LATEST").write_text(str(folder) + "\n")
    os.environ.pop(STARTUP_ENV, None)
    startup_check(0, folder / "gpu-startup.json", notify=log)
    search = json.loads((SAVED / "search.json").read_text())
    nvcc = json.loads((SAVED / "nvcc.json").read_text())
    rec = json.loads(Path(search["report"]).with_name("recommendation.json").read_text())
    project = Project(SAVED / "search/project.yaml")
    raw = project.state / "cas" / rec["evidence"]["input_sha"][:2] / rec["evidence"]["input_sha"]
    built = StageCache(project).build(raw, rec["evidence"]["input_sha"], rec["config"], rec["toolchain_fp"])
    assert built.sha == rec["cubin_sha"] == sha(nvcc["tuned_cubin"])
    copies = {"tuned": Path(nvcc["tuned_cubin"]), "nvcc": Path(nvcc["nvcc_cubin"]),
              "optimized": Path(built.stage_output("opt")), "ptx": Path(built.stage_output("llc")), "raw": raw}
    manifest = {"kernel": KERNEL, "folder": str(folder), "status": "profiling", "artifacts": {},
                "original_record": rec, "nvcc_record": nvcc, "flags": search["flags"], "evaluations": [], "trials": [], "confirmations": [],
                "protected": {str(p): sha(p) for p in [SAVED / "search.json", SAVED / "nvcc.json", SAVED / "RECOMMENDATION.md", ROOT / "LLVM19_kernel_results/kernel_optimization.xlsx"]}}
    for label, path in copies.items():
        suffix = {"tuned":".cubin","nvcc":".cubin","optimized":".bc","raw":".bc","ptx":".ptx"}[label]
        dest = folder / "build" / (label + suffix)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
        manifest["artifacts"][label] = {"path": str(dest), "sha256": sha(dest), "source": str(path)}
    save(folder / "SUMMARY.json", manifest)
    log(f"Experiment directory: {folder}")
    for label in ["tuned", "nvcc"]:
        command(["cuobjdump", "--dump-resource-usage", manifest["artifacts"][label]["path"]], folder / f"build/{label}-resources")
        command(["cuobjdump", "--dump-sass", manifest["artifacts"][label]["path"]], folder / f"build/{label}-sass")
    for i in (1,2):
        manifest["evaluations"].append(evaluate(folder, f"opening-vs-nvcc-{i}", copies["tuned"], copies["nvcc"], rounds=51))
        save(folder / "SUMMARY.json", manifest)
    manifest["selfcheck"] = evaluate(folder, "selfcheck", copies["tuned"], copies["tuned"], rounds=51)
    save(folder / "SUMMARY.json", manifest)
    finish_profile(folder)


def finish_profile(folder):
    manifest = json.loads((folder / "SUMMARY.json").read_text())
    os.environ[STARTUP_ENV] = str(folder / "gpu-startup.json")
    for label in ["tuned", "nvcc"]:
        profile(folder, "long-causal-" + label, manifest["artifacts"][label]["path"])
    manifest["status"] = "profiled"
    save(folder / "SUMMARY.json", manifest)
    log("Initial full-suite measurements and long-causal profiles completed")


def build_plugin(folder):
    text, _ = command([BIN / "llvm-config", "--cxxflags"], folder / "build/llvm-config")
    output = folder / "build/libFAExperiment.so"
    temporary = output.with_name("libFAExperiment-next.so")
    command(["c++", *shlex.split(text), "-O2", "-fPIC", "-shared", "-Wall", "-Wno-unused-parameter",
             HERE / "ExperimentPasses.cpp", "-o", temporary], folder / "build/plugin-build")
    temporary.replace(output)
    return output


def compile_trial(folder, manifest, spec):
    name = spec["name"]
    out = folder / "build" / name
    out.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    ir = Path(manifest["artifacts"]["optimized"]["path"])
    passes = spec.get("passes")
    if passes:
        target = out / "opt.bc"
        command([BIN / "opt", f"-load-pass-plugin={folder / 'build/libFAExperiment.so'}",
                 f"-passes=function({passes}),verify", f"--fa-exp-function={spec.get('filter', 'ILi96ELi64ELi64')}",
                 "--fa-exp-verbose", *spec.get("opt_flags", []), ir, "-o", target], out / "opt")
        ir = target
    else:
        shutil.copy2(ir, out / "opt.bc")
    overrides = spec.get("llc_flags", [])
    keys = {flag.split("=", 1)[0] for flag in overrides}
    flags = [flag for flag in manifest["flags"]["llc"] if flag.split("=", 1)[0] not in keys] + overrides
    if spec.get("ptx_mix"):
        donor = next(t for t in manifest["trials"] if t["name"] == spec["ptx_mix"]["donor"])
        text, replaced = mix_entries(Path(manifest["artifacts"]["ptx"]["path"]).read_text(),
                                     Path(donor["cubin"]).with_name("k.ptx").read_text(), spec["ptx_mix"].get("even_only", False))
        (out / "k.ptx").write_text(text)
        save(out / "replaced-entries.json", replaced)
    else:
        command([BIN / "llc", "-O3", "-march=nvptx64", "-mcpu=sm_86", "-mattr=+ptx80", *flags,
                 ir, "-o", out / "k.ptx"], out / "llc")
    command(["ptxas", "-arch=sm_86", f"-O{spec.get('ptxas_level', 3)}", "-v",
             *manifest["flags"]["ptxas"], *spec.get("ptxas_flags", []), out / "k.ptx", "-o", out / "k.cubin"], out / "ptxas")
    log_text = (out / "ptxas.stderr").read_text()
    resources = {}
    for key, pattern in {"registers": r"Used (\d+) registers", "spill_stores": r"(\d+) bytes spill stores", "spill_loads": r"(\d+) bytes spill loads"}.items():
        values = list(map(int, re.findall(pattern, log_text)))
        resources[key] = max(values) if values else None
    row = {**spec, "cubin": str(out / "k.cubin"), "sha256": sha(out / "k.cubin"),
           "optimized_sha256": sha(ir), "ptx_sha256": sha(out / "k.ptx"),
           "compile_seconds": time.monotonic() - started, "resources_max_across_module": resources}
    save(out / "result.json", row)
    return row


def ptx_entries(text):
    # Mask comments and strings without changing offsets before matching braces.
    masked = re.sub(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/',
                    lambda m: ' ' * len(m.group()), text, flags=re.S)
    entries = {}
    for match in re.finditer(r'(?m)^\s*\.visible\s+\.entry\s+([^\s(]+)\s*\(', masked):
        begin = masked.index('{', match.end())
        depth, end = 1, begin + 1
        while depth:
            if masked[end] == '{':
                depth += 1
            elif masked[end] == '}':
                depth -= 1
            end += 1
        entries[match[1]] = (match.start(), end)
    return entries


def mix_entries(base, donor, even_only=False):
    # Compile each entry with an existing scheduler; keep the original module ABI,
    # shared declarations and all non-target entries. No PTX instruction is edited.
    base_entries, donor_entries = ptx_entries(base), ptx_entries(donor)
    assert base_entries.keys() == donor_entries.keys()
    patches = []
    for name, (start, end) in base_entries.items():
        if "ILi96ELi64ELi64" not in name:
            continue
        if even_only and re.findall(r'ELb([01])', name)[-3] != '1':
            continue
        left, right = donor_entries[name]
        function = donor[left:right]
        assert not re.search(r'\bcall(?:\.uni)?\s', function), "Entry has an external helper dependency"
        patches.append((start, end, function, name))
    assert len(patches) == (1 if even_only else 2)
    result = base
    for start, end, function, _ in sorted(patches, reverse=True):
        result = result[:start] + function + result[end:]
    return result, [p[3] for p in patches]


def refine_schedulers(folder):
    manifest = json.loads((folder / "SUMMARY.json").read_text())
    os.environ[STARTUP_ENV] = str(folder / "gpu-startup.json")
    manifest["status"] = "scheduler-refinement"
    names = ["reg-pressure", "stalls", "live-uses", "cycles"]
    plan = []
    for backend in ["list-hybrid", "list-ilp"]:
        for bits in itertools.product([False, True], repeat=4):
            plan.append({"name": f"sched-{'H' if backend == 'list-hybrid' else 'I'}-{''.join(str(int(b)) for b in bits)}",
                         "llc_flags": [f"--pre-RA-sched={backend}", *[f"--disable-sched-{name}={str(b).lower()}" for name, b in zip(names, bits)]]})
    plan += [{"name": "mixed-burr-causal", "ptx_mix": {"donor": "llc-list-burr"}},
             {"name": "mixed-burr-causal-even", "ptx_mix": {"donor": "llc-list-burr", "even_only": True}}]
    seen = {manifest["artifacts"]["tuned"]["sha256"]: "baseline"}
    for row in manifest["trials"]:
        if row.get("sha256"):
            seen.setdefault(row["sha256"], row["name"])
    for spec in plan:
        if any(r["name"] == spec["name"] for r in manifest["trials"]):
            continue
        log(f"Compile and screen {spec['name']}")
        try:
            row = compile_trial(folder, manifest, spec)
        except RuntimeError as exc:
            row = {**spec, "status": "compile_failed", "error": str(exc)}
        else:
            if row["sha256"] in seen:
                row["duplicate_of"] = seen[row["sha256"]]
                log(f"{row['name']}: identical cubin to {row['duplicate_of']}")
            else:
                seen[row["sha256"]] = row["name"]
                row["screen"] = evaluate(folder, f"screen-{row['name']}", row["cubin"], manifest["artifacts"]["tuned"]["path"])
        manifest["trials"].append(row)
        save(folder / "SUMMARY.json", manifest)
    manifest["status"] = "refined"
    save(folder / "SUMMARY.json", manifest)
    log("Scheduler refinement completed")


def screen(folder):
    manifest = json.loads((folder / "SUMMARY.json").read_text())
    os.environ[STARTUP_ENV] = str(folder / "gpu-startup.json")
    manifest["status"] = "screening"
    if not (folder / "build/libFAExperiment.so").exists():
        build_plugin(folder)
    control = compile_trial(folder, manifest, {"name": "control-rebuild"})
    assert control["sha256"] == manifest["artifacts"]["tuned"]["sha256"], "Baseline rebuild changed"
    manifest["control_reproduced"] = control
    plan = [{"name": f"ptx-regusage-{level}", "ptxas_flags": [f"--register-usage-level={level}"]}
            for level in range(11) if level != 5]
    plan += [{"name": "ptx-O2", "ptxas_level": 2}]
    plan += [{"name": f"llc-{mode}", "llc_flags": [f"--pre-RA-sched={mode}"]} for mode in ["source", "list-burr", "list-ilp"]]
    plan += [{"name": f"mma-{mode}", "passes": "fa-exp-mma-order", "opt_flags": options}
             for mode, options in [("reverse", ["--fa-exp-mma-mode=reverse"]), ("interleave", ["--fa-exp-mma-mode=interleave"]),
                ("rotate1", ["--fa-exp-mma-mode=rotate", "--fa-exp-mma-rotate=1"]),
                ("rotate4", ["--fa-exp-mma-mode=rotate", "--fa-exp-mma-rotate=4"])]]
    plan += [{"name": f"sink-{name}", "passes": "fa-exp-sink-integers", "filter": fn,
              "opt_flags": [f"--fa-exp-sink-loop-only={str(loop).lower()}", f"--fa-exp-sink-min-gap={gap}"]}
             for name, fn, loop, gap in [("causal-loop2", "ILi96ELi64ELi64", True, 2), ("causal-loop8", "ILi96ELi64ELi64", True, 8),
                ("causal-all2", "ILi96ELi64ELi64", False, 2), ("all-loop2", "", True, 2), ("all-all2", "", False, 2)]]
    plan += [{"name": f"unroll-causal-{count}", "passes": "fa-exp-unroll-mma", "opt_flags": [f"--fa-exp-unroll-count={count}"]}
             for count in [2, 4]]
    seen = {manifest["artifacts"]["tuned"]["sha256"]: "baseline"}
    for prior in manifest["trials"]:
        if prior.get("sha256"):
            seen.setdefault(prior["sha256"], prior["name"])
    for spec in plan:
        if any(row["name"] == spec["name"] for row in manifest["trials"]):
            continue
        log(f"Compile and screen {spec['name']}")
        row = compile_trial(folder, manifest, spec)
        if row["sha256"] in seen:
            row["duplicate_of"] = seen[row["sha256"]]
            log(f"{spec['name']}: identical cubin to {row['duplicate_of']}")
        else:
            seen[row["sha256"]] = row["name"]
            row["screen"] = evaluate(folder, f"screen-{row['name']}", row["cubin"], manifest["artifacts"]["tuned"]["path"])
        manifest["trials"].append(row)
        save(folder / "SUMMARY.json", manifest)
    manifest["status"] = "screened"
    save(folder / "SUMMARY.json", manifest)
    log("Initial option and custom-pass screen completed")


def interactions(folder):
    """只增加有明确动机的组合：MMA/地址计算与 BURR，以及循环旋转。"""
    manifest = json.loads((folder / "SUMMARY.json").read_text())
    os.environ[STARTUP_ENV] = str(folder / "gpu-startup.json")
    manifest["status"] = "interaction-screening"
    plan = []
    for backend in ["list-hybrid", "list-ilp"]:
        for critical, height in itertools.product([False, True], repeat=2):
            plan.append({"name": f"priority-{backend}-{int(critical)}{int(height)}",
                         "llc_flags": [f"--pre-RA-sched={backend}",
                                       f"--disable-sched-critical-path={str(critical).lower()}",
                                       f"--disable-sched-height={str(height).lower()}"]})
    for mode in ["reverse", "interleave", "rotate1", "rotate4"]:
        source = next(t for t in manifest["trials"] if t["name"] == f"mma-{mode}")
        plan.append({"name": f"burr-mma-{mode}", "passes": source["passes"],
                     "opt_flags": source["opt_flags"], "llc_flags": ["--pre-RA-sched=list-burr"]})
    for scope in ["causal", "all"]:
        plan.append({"name": f"burr-sink-{scope}", "passes": "fa-exp-sink-integers",
                     "filter": "ILi96ELi64ELi64" if scope == "causal" else "",
                     "opt_flags": ["--fa-exp-sink-loop-only=false", "--fa-exp-sink-min-gap=2"],
                     "llc_flags": ["--pre-RA-sched=list-burr"]})
    for size in [256, 4096]:
        plan.append({"name": f"loop-rotate-{size}", "passes": "loop-simplify,lcssa,loop(loop-rotate)",
                     "opt_flags": [f"--rotation-max-header-size={size}"]})
    seen = {manifest["artifacts"]["tuned"]["sha256"]: "baseline"}
    for row in manifest["trials"]:
        if row.get("sha256"):
            seen.setdefault(row["sha256"], row["name"])
    for spec in plan:
        if any(r["name"] == spec["name"] for r in manifest["trials"]):
            continue
        log(f"Compile and screen {spec['name']}")
        try:
            row = compile_trial(folder, manifest, spec)
        except RuntimeError as exc:
            row = {**spec, "status": "compile_failed", "error": str(exc)}
        else:
            if row["sha256"] in seen:
                row["duplicate_of"] = seen[row["sha256"]]
                log(f"{row['name']}: identical cubin to {row['duplicate_of']}")
            else:
                seen[row["sha256"]] = row["name"]
                row["screen"] = evaluate(folder, f"screen-{row['name']}", row["cubin"], manifest["artifacts"]["tuned"]["path"])
        manifest["trials"].append(row)
        save(folder / "SUMMARY.json", manifest)
    manifest["status"] = "interactions-screened"
    save(folder / "SUMMARY.json", manifest)
    log("Interaction screen completed")


def scope_screen(folder):
    """保留短路径的顺序，只针对循环内/外 MMA 组分别测试，最多六组。"""
    manifest = json.loads((folder / "SUMMARY.json").read_text())
    os.environ[STARTUP_ENV] = str(folder / "gpu-startup.json")
    manifest["status"] = "mma-scope-screening"
    shutil.copy2(folder / "build/libFAExperiment.so", folder / "build/libFAExperiment-before-scope.so")
    build_plugin(folder)
    command([sys.executable, HERE / "test_experiment.py"], folder / "build/unit-tests-scope")
    source = next(t for t in manifest["trials"] if t["name"] == "burr-mma-reverse")
    control = compile_trial(folder, manifest, {"name": "scope-control-mma", "passes": source["passes"],
                                              "opt_flags": source["opt_flags"], "llc_flags": source["llc_flags"]})
    assert control["sha256"] == source["sha256"], "New scope options changed the old default"
    manifest["scope_plugin_reproduced"] = control
    if manifest.get("closing"):
        manifest.setdefault("interim_controls", []).append(manifest.pop("closing"))
    if manifest.get("closing_selfcheck"):
        manifest.setdefault("interim_selfchecks", []).append(manifest.pop("closing_selfcheck"))
    plan = []
    for mode, scope, minimum in [("reverse", "loop", 2), ("reverse", "straight", 2),
                                  ("rotate", "loop", 2), ("rotate", "straight", 2),
                                  ("reverse", "loop", 8), ("reverse", "loop", 16)]:
        plan.append({"name": f"mma-scope-{mode}-{scope}-{minimum}", "passes": "fa-exp-mma-order",
                     "opt_flags": [f"--fa-exp-mma-mode={mode}", "--fa-exp-mma-rotate=4",
                                   f"--fa-exp-mma-scope={scope}", f"--fa-exp-mma-min-bundles={minimum}"],
                     "llc_flags": ["--pre-RA-sched=list-burr"]})
    seen = {manifest["artifacts"]["tuned"]["sha256"]: "baseline"}
    for row in manifest["trials"]:
        if row.get("sha256"):
            seen.setdefault(row["sha256"], row["name"])
    for spec in plan:
        if any(t["name"] == spec["name"] for t in manifest["trials"]):
            continue
        log(f"Compile and screen {spec['name']}")
        row = compile_trial(folder, manifest, spec)
        if row["sha256"] in seen:
            row["duplicate_of"] = seen[row["sha256"]]
            log(f"{row['name']}: identical cubin to {row['duplicate_of']}")
        else:
            seen[row["sha256"]] = row["name"]
            row["screen"] = evaluate(folder, f"screen-{row['name']}", row["cubin"], manifest["artifacts"]["tuned"]["path"])
        manifest["trials"].append(row)
        save(folder / "SUMMARY.json", manifest)
    manifest["status"] = "mma-scope-screened"
    save(folder / "SUMMARY.json", manifest)


def confirm(folder):
    """独立复测筛选出的候选，直接对比 tuned 和 nvcc，保留低于 1 的结果。"""
    manifest = json.loads((folder / "SUMMARY.json").read_text())
    os.environ[STARTUP_ENV] = str(folder / "gpu-startup.json")
    manifest["status"] = "confirming"
    valid = [t for t in manifest["trials"] if t.get("screen", {}).get("stable")
             and not t["screen"]["accuracy_regressions"]]
    selected = list(manifest.get("confirmation_selection", []))
    for metric in ["all", "causal", "long_causal"]:
        best = max(valid, key=lambda t: t["screen"][metric])
        if best["name"] not in selected:
            selected.append(best["name"])
    # BURR is the original targeted hypothesis; retain it even when a PTX mix
    # is a few tenths of a percent faster in a single screening measurement.
    if "llc-list-burr" not in selected:
        selected.append("llc-list-burr")
    manifest["confirmation_selection"] = selected
    save(folder / "SUMMARY.json", manifest)
    for repeat in [1, 2]:
        names = selected if repeat == 1 else list(reversed(selected))
        for name in names:
            trial = next(t for t in manifest["trials"] if t["name"] == name)
            for baseline in (["tuned", "nvcc"] if repeat == 1 else ["nvcc", "tuned"]):
                label = f"confirm-{name}-vs-{baseline}-{repeat}"
                if any(c["label"] == label for c in manifest["confirmations"]):
                    continue
                result = evaluate(folder, label, trial["cubin"], manifest["artifacts"][baseline]["path"], rounds=51)
                manifest["confirmations"].append({"label": label, "trial": name, "baseline": baseline, "repeat": repeat, **result})
                save(folder / "SUMMARY.json", manifest)
    if "closing" not in manifest:
        manifest["closing"] = evaluate(folder, "closing-tuned-vs-nvcc", manifest["artifacts"]["tuned"]["path"],
                                        manifest["artifacts"]["nvcc"]["path"], rounds=51)
        save(folder / "SUMMARY.json", manifest)
    if "closing_selfcheck" not in manifest:
        manifest["closing_selfcheck"] = evaluate(folder, "closing-selfcheck", manifest["artifacts"]["tuned"]["path"],
                                                  manifest["artifacts"]["tuned"]["path"], rounds=51)
    for path, expected in manifest["protected"].items():
        assert sha(path) == expected, f"Historical result was changed: {path}"
    manifest["status"] = "confirmed"
    save(folder / "SUMMARY.json", manifest)
    log("Independent full-suite confirmation completed; historical records unchanged")


def verify_candidates(folder):
    manifest = json.loads((folder / "SUMMARY.json").read_text())
    os.environ[STARTUP_ENV] = str(folder / "gpu-startup.json")
    manifest["status"] = "verifying"
    manifest.setdefault("nvcc_record", json.loads((SAVED / "nvcc.json").read_text()))
    snapshot = folder / "source"
    snapshot.mkdir(exist_ok=True)
    for name in ["experiment.py", "ExperimentPasses.cpp", "test_experiment.py", "report.py", "README.md"]:
        shutil.copy2(HERE / name, snapshot / name)
    manifest["source_sha256"] = {p.name: sha(p) for p in snapshot.iterdir() if p.is_file()}
    manifest["plugin_sha256"] = sha(folder / "build/libFAExperiment.so")
    test_env = {**os.environ, "FA_EXPERIMENT_PLUGIN": str(folder / "build/libFAExperiment.so")}
    command([sys.executable, HERE / "test_experiment.py"], folder / "build/unit-tests", env=test_env)
    # Rebuild the frozen opt stage from the raw device IR, not a cache lookup.
    raw_opt = folder / "build/raw-rebuild.opt.bc"
    _, raw_seconds = command([BIN / "opt", *manifest["flags"]["opt"], "-passes=default<O3>",
                              manifest["artifacts"]["raw"]["path"], "-o", raw_opt], folder / "build/raw-rebuild")
    command([BIN / "opt", "-passes=verify", "-disable-output", raw_opt], folder / "build/raw-rebuild-verify")
    assert sha(raw_opt) == manifest["artifacts"]["optimized"]["sha256"], "Raw IR rebuild differs"
    manifest["raw_rebuild"] = {"path": str(raw_opt), "sha256": sha(raw_opt), "seconds": raw_seconds}
    manifest.setdefault("exact_accuracy", {})
    baseline_so = build.extension(kernels.parse(KERNEL), Path(manifest["artifacts"]["tuned"]["path"]), "fa_base")
    for name in manifest["confirmation_selection"]:
        trial = next(t for t in manifest["trials"] if t["name"] == name)
        output = folder / "accuracy" / f"{name}.json"
        candidate_so = build.extension(kernels.parse(KERNEL), Path(trial["cubin"]), "fa_cand")
        command([PY, __file__, "accuracy", "--so", candidate_so, "--baseline-so", baseline_so, "--output", output],
                output.with_suffix(""), gpu=True, env=build.runtime_env())
        manifest["exact_accuracy"][name] = {"path": str(output), "candidate_sha256": trial["sha256"],
                                            "baseline_sha256": manifest["artifacts"]["tuned"]["sha256"],
                                            **json.loads(output.read_text())}
        save(folder / "SUMMARY.json", manifest)
    targeted = max((t for t in manifest["trials"] if t["name"] in manifest["confirmation_selection"]),
                   key=lambda t: t["screen"]["long_causal"])
    profile(folder, "long-causal-" + targeted["name"], targeted["cubin"])
    manifest["profiled_candidate"] = targeted["name"]
    for path, expected in manifest["protected"].items():
        assert sha(path) == expected, f"Historical result was changed: {path}"
    manifest["status"] = "completed"
    save(folder / "SUMMARY.json", manifest)
    log("Raw-IR reproduction, exact output comparison and candidate profiling completed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["init", "profile", "screen", "refine", "interactions", "scope", "confirm", "verify", "accuracy", "worker"])
    parser.add_argument("--shape")
    parser.add_argument("--causal")
    parser.add_argument("--so")
    parser.add_argument("--baseline-so")
    parser.add_argument("--output")
    args = parser.parse_args()
    if args.action == "worker":
        worker(args.shape, args.causal, args.so)
    elif args.action == "accuracy":
        accuracy_worker(args.so, args.baseline_so, args.output)
    elif args.action == "profile":
        finish_profile(Path((HERE / "LATEST").read_text().strip()))
    elif args.action == "screen":
        screen(Path((HERE / "LATEST").read_text().strip()))
    elif args.action == "refine":
        refine_schedulers(Path((HERE / "LATEST").read_text().strip()))
    elif args.action == "interactions":
        interactions(Path((HERE / "LATEST").read_text().strip()))
    elif args.action == "scope":
        scope_screen(Path((HERE / "LATEST").read_text().strip()))
    elif args.action == "confirm":
        confirm(Path((HERE / "LATEST").read_text().strip()))
    elif args.action == "verify":
        verify_candidates(Path((HERE / "LATEST").read_text().strip()))
    else:
        initialize()
