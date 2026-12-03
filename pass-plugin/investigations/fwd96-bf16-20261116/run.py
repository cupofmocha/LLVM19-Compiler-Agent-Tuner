"""Profile the saved BF16 D96 winner against NVCC without changing either build.

Run in fa2:0.0. Unprofiled evaluator timings determine performance; Nsight is
used separately to diagnose the three previously worst shapes and one control.
"""
from pathlib import Path
import fcntl
import hashlib
import json
import math
import shutil
import statistics
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
AUT = ROOT / "autotuner"
PY = "/data1/miniconda3/bin/python3"
KERNEL = "flash_fwd_hdim96_bf16_sm80"
SAVED = ROOT / "LLVM19_kernel_results" / KERNEL
sys.path.insert(0, str(AUT))
import build
from kernels import parse
from gpu_guard import GpuIsolation

# 固定分析目标，避免看过新的采样结果之后再挑选有利的形状。
CASES = [
    ("worst-noncausal", (8, 256, 256, 8), False),
    ("worst-causal-small", (2, 256, 256, 16), True),
    ("worst-causal-long", (1, 2048, 2048, 8), True),
    ("control-noncausal-long", (1, 2048, 2048, 8), False),
]


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, default=str) + "\n")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def log(message):
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def command(cmd, prefix, gpu=False, env=None, timeout=1800):
    """保存命令与原始日志；GPU 工作持有项目已有的排他锁。"""
    prefix.parent.mkdir(parents=True, exist_ok=True)
    cmd = list(map(str, cmd))
    save(prefix.with_suffix(".command.json"), cmd)
    start = time.monotonic()
    with open(ROOT / "LLVM19_kernel_results/gpu.lock", "a") as lock:
        if gpu:
            fcntl.flock(lock, fcntl.LOCK_EX)
        if gpu:
            guard = GpuIsolation(notify=log)
            try:
                with guard:
                    p = subprocess.run(cmd, cwd=AUT, env=env, capture_output=True,
                                       text=True, timeout=timeout)
            finally:
                save(prefix.with_suffix(".gpu-isolation.json"), guard.report)
        else:
            p = subprocess.run(cmd, cwd=AUT, env=env, capture_output=True,
                               text=True, timeout=timeout)
    prefix.with_suffix(".stdout").write_text(p.stdout)
    prefix.with_suffix(".stderr").write_text(p.stderr)
    if p.returncode:
        raise RuntimeError(f"{cmd[0]} failed ({p.returncode}): {p.stderr[-1800:]} {p.stdout[-1800:]}")
    return p.stdout, time.monotonic() - start


def prepare():
    """冻结两份已验证的 cubin，并记录原结果文件的哈希以便结束时核对。"""
    manifest = HERE / "controls.json"
    if manifest.exists():
        data = json.loads(manifest.read_text())
    else:
        comparison = json.loads((SAVED / "nvcc.json").read_text())
        sources = {"tuned": Path(comparison["tuned_cubin"]),
                   "nvcc": Path(comparison["nvcc_cubin"])}
        artifacts = {}
        for label, source in sources.items():
            target = HERE / "build" / f"{label}.cubin"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            artifacts[label] = {"original": str(source), "path": str(target), "sha256": sha(target)}
        protected = [SAVED / x for x in ["search.json", "nvcc.json", "RECOMMENDATION.md"]]
        protected.append(ROOT / "LLVM19_kernel_results/kernel_optimization.xlsx")
        data = {"kernel": KERNEL, "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                "artifacts": artifacts, "saved_flags": json.loads((SAVED / "search.json").read_text())["flags"],
                "cases": CASES, "protected": {str(p): sha(p) for p in protected},
                "protocol": "3 fresh full evaluator processes, 31 paired rounds, 20 calls/graph; separate Nsight kernel replay, cache-control none, clock-control none, 3 launches per build/case"}
        save(manifest, data)
        for label, item in artifacts.items():
            command(["cuobjdump", "--dump-sass", item["path"]], HERE / f"{label}-sass")
            command(["cuobjdump", "--dump-resource-usage", item["path"]], HERE / f"{label}-resources")
        command(["nvidia-smi", "-q"], HERE / "gpu-before")
        command(["ncu", "--version"], HERE / "nsight-version")
    for item in data["artifacts"].values():
        assert sha(item["path"]) == item["sha256"], "Frozen artifact changed"
    return data


def evaluate(data, label, selfcheck=False, launches=20, rounds=31):
    """复用完整正确性检查和交替配对计时，不把 profiler 时间当作加速比。"""
    output = HERE / "evals" / f"{label}.json"
    if not output.exists():
        log(f"Unprofiled evaluator: {label}")
        candidate = data["artifacts"]["tuned"]["path"]
        baseline = candidate if selfcheck else data["artifacts"]["nvcc"]["path"]
        command([PY, AUT / "evaluate.py", "--file", KERNEL,
                 "--cubin", candidate, "--baseline", baseline,
                 "--workloads", "extended", "--rounds", str(rounds),
                 "--launches", str(launches), "--output", output],
                output.with_suffix(""), gpu=True)
    result = json.loads(output.read_text())
    assert result["status"] == "passed", result.get("error")
    assert result["coverage"]["complete"], "Selected kernel coverage incomplete"
    ratios = [x["median_paired_speedup"] for x in result["benchmarks"]]
    log(f"{label}: geomean={math.exp(statistics.mean(map(math.log, ratios))):.6f}x; "
        f"stable={result['timing_stability_check_passed']}")


def worker(shape, causal, so, warm=False):
    """给 Nsight 提供固定的单一工作负载；预热后捕获三个相同内核启动。"""
    import torch as t
    import evaluate as ev
    t.cuda.set_device(0)
    t.backends.cuda.matmul.allow_tf32 = False
    t.backends.cudnn.allow_tf32 = False
    case = ev.Case(t, parse(KERNEL), tuple(map(int, shape.split(","))), causal == "1", 123, 1.0)
    ext = ev.load(so, "fa_cand")
    out = case.outputs()[0]
    if warm:
        # 单独的忙等待内核预热 GPU，不改变时钟/功耗配置，也不匹配 FA2 的采集过滤器。
        t.cuda._sleep(1_500_000_000)
        t.cuda.synchronize()
    case.verify(case.call(ext, out))
    for _ in range(20):
        case.call(ext, out)
    t.cuda.synchronize()
    case.verify(case.call(ext, out))
    t.cuda.synchronize()


def profile(data, warm=False):
    for index, (name, shape, causal) in enumerate(CASES):
        # 交替构建的采集顺序，避免所有 NVCC 采集总是先运行。
        order = ("nvcc", "tuned") if index % 2 == 0 else ("tuned", "nvcc")
        for label in order:
            folder = HERE / ("profiles-warmed" if warm else "profiles") / name / label
            rep = folder / "main.ncu-rep"
            if not rep.exists():
                log(f"Nsight: {name}, {label}, {shape}, causal={causal}")
                so = build.extension(parse(KERNEL), Path(data["artifacts"][label]["path"]), "fa_cand")
                work = [PY, __file__, "worker-warm" if warm else "worker", ",".join(map(str, shape)), "1" if causal else "0", str(so)]
                cmd = ["ncu", "--cache-control", "none", "--clock-control", "none",
                       "--kernel-name", "regex:flash_fwd_kernel", "--launch-skip", "4", "--launch-count", "3"]
                for section in ["LaunchStats", "Occupancy", "SpeedOfLight", "MemoryWorkloadAnalysis", "WarpStateStats", "SourceCounters"]:
                    cmd += ["--section", section]
                cmd += ["--sampling-interval", "0", "--import-source", "no", "-f", "-o", folder / "main", *work]
                command(cmd, folder / "collect", gpu=True, env=build.runtime_env())
                assert rep.exists(), "Nsight did not produce its report"
            for page, extra in [("raw", []), ("source", ["--print-source", "sass"])]:
                target = folder / f"{page}.csv"
                if not target.exists():
                    stdout, _ = command(["ncu", "--import", rep, "--page", page, "--csv", *extra], folder / f"export-{page}")
                    target.write_text(stdout)


def main():
    save(HERE / "status.json", {"status": "running", "started": time.strftime("%Y-%m-%d %H:%M:%S")})
    data = prepare()
    for i in (1, 2, 3):
        evaluate(data, f"tuned-vs-nvcc-{i}")
    evaluate(data, "identical-cubin-selfcheck", selfcheck=True)
    profile(data)
    evaluate(data, "closing-tuned-vs-nvcc")
    unchanged = {p: sha(p) == expected for p, expected in data["protected"].items()}
    assert all(unchanged.values()), f"Saved project outputs changed: {unchanged}"
    save(HERE / "status.json", {"status": "collected", "completed": time.strftime("%Y-%m-%d %H:%M:%S"), "protected_unchanged": unchanged})
    log("BF16 profiling collection completed; saved recommendation and workbook unchanged")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "worker":
        worker(*sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == "worker-warm":
        worker(*sys.argv[2:], warm=True)
    elif len(sys.argv) > 1 and sys.argv[1] == "warm-profile":
        profile(prepare(), warm=True)
    elif len(sys.argv) > 1 and sys.argv[1] == "precision":
        data = prepare()
        for i in (1, 2):
            evaluate(data, f"precision-vs-nvcc-{i}", launches=100, rounds=51)
            evaluate(data, f"precision-selfcheck-{i}", selfcheck=True, launches=100, rounds=51)
    else:
        try:
            main()
        except Exception as exc:
            save(HERE / "status.json", {"status": "failed", "error": str(exc)})
            raise
