"""评测适配器：调用项目自己的 evaluator（正确性 + 配对计时），以及 GPU 互斥与空闲检测。

evaluator 契约（JSON）：
- status: "passed" / "failed"（数值错误时 error_type=AssertionError）
- timing_stability_check_passed: bool
- benchmarks[]: shape, causal, median_paired_speedup（baseline 时间 / candidate 时间）
- validation[]: artifact(candidate/baseline), max_abs_output_error, max_abs_lse_error
"""
from __future__ import annotations

import fcntl
import json
import math
import subprocess
import threading
import time
from pathlib import Path
from .deadline import BudgetExpired, remaining, run_bounded


class EvalError(Exception):
    """kind: numerical（结果错误）、runtime（崩溃/超时）、noisy（计时不稳定）。"""

    def __init__(self, kind, message, report=None):
        super().__init__(f"{kind}: {message}")
        self.kind, self.report = kind, report


def geomean(values):
    values = list(values)
    return math.exp(sum(map(math.log, values)) / len(values)) if values else float("nan")


class GpuLock:
    """进程内 + 跨进程（flock）互斥：同一时刻只有一个评测占用 GPU，避免计时互相干扰。"""

    _thread_lock = threading.Lock()

    def __init__(self, project, deadline=None):
        self.path = project.state / "gpu.lock"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.deadline = deadline

    def __enter__(self):
        if self.deadline is None:
            self._thread_lock.acquire()
        elif not self._thread_lock.acquire(timeout=remaining(self.deadline)):
            raise BudgetExpired("time budget exhausted waiting for GPU lock")
        self._fh = open(self.path, "w")
        try:
            if self.deadline is None:
                fcntl.flock(self._fh, fcntl.LOCK_EX)
            else:
                while True:
                    remaining(self.deadline)
                    try:
                        fcntl.flock(self._fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        time.sleep(min(.1, remaining(self.deadline)))
        except BaseException:
            self._fh.close()
            self._thread_lock.release()
            raise
        return self

    def __exit__(self, *exc):
        fcntl.flock(self._fh, fcntl.LOCK_UN)
        self._fh.close()
        self._thread_lock.release()


def gpu_busy(project):
    """返回 GPU 忙碌原因；空闲时返回 None。只在空闲时调优，不干扰用户的工作负载。"""
    index = str(project.evaluator.get("gpu_index", 0))
    try:
        apps = subprocess.run(
            ["nvidia-smi", "-i", index, "--query-compute-apps=pid,process_name", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=15).stdout.strip()
        util = subprocess.run(
            ["nvidia-smi", "-i", index, "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=15).stdout.strip()
    except Exception as exc:
        return f"nvidia-smi unavailable: {exc}"
    if apps:
        return "compute processes running: " + "; ".join(apps.splitlines())
    if util and float(util) > project.policy["gpu_idle_util_max"]:
        return f"utilization {util}%"
    return None


def run_evaluator(project, kernel, candidate, baseline, profile, rounds, output, deadline=None):
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    timeout = int(project.evaluator.get("timeout", 240))
    values = {
        "python": project.evaluator.get("python", "python3"), "root": project.root, "kernel": kernel,
        "profile": profile, "candidate": candidate, "baseline": baseline, "rounds": rounds,
        "timeout": timeout, "output": output,
    }
    command = [project._fill(a, **values) for a in project.evaluator["command"]]
    try:
        if deadline is None:
            proc = subprocess.run(command, capture_output=True, text=True, timeout=timeout + 60,
                                  cwd=str(project.root))
        else:
            proc = run_bounded(command, capture_output=True, text=True, timeout=timeout + 60,
                               deadline=deadline, cwd=str(project.root))
    except subprocess.TimeoutExpired:
        raise EvalError("runtime", "evaluator timed out")
    try:
        data = json.loads(output.read_text())
    except Exception:
        raise EvalError("runtime", f"no JSON report (exit {proc.returncode}): {proc.stderr[-500:]}")
    if data.get("status") != "passed":
        kind = "numerical" if data.get("error_type") == "AssertionError" else "runtime"
        raise EvalError(kind, str(data.get("error", "unknown"))[:400], str(output))
    if not data.get("timing_stability_check_passed", False):
        raise EvalError("noisy", "timing stability check failed", str(output))
    rows = [{"shape": b["shape"], "causal": b["causal"], "speedup": b["median_paired_speedup"]}
            for b in data["benchmarks"]]
    return {
        "geomean": geomean(r["speedup"] for r in rows),
        "rows": rows,
        "accuracy": summarize_accuracy(data.get("validation", [])),
        "coverage": data.get("coverage"),  # 评测器报告的内核覆盖（可选）
        "report": str(output),
        "wall_seconds": data.get("evaluation_wall_seconds"),
    }


def summarize_accuracy(validation):
    """候选与基线在相同输入上的最大误差（相对 FP32 参考），用于检测数值漂移。"""
    out = {"cases": 0}
    per_case = {}
    for v in validation:
        name = v.get("artifact")
        stats = out.setdefault(name, {"max_output_error": 0.0, "max_lse_error": 0.0})
        stats["max_output_error"] = max(stats["max_output_error"], v.get("max_abs_output_error", 0.0))
        stats["max_lse_error"] = max(stats["max_lse_error"], v.get("max_abs_lse_error", 0.0))
        key = json.dumps([v.get("shape"), v.get("causal"), v.get("seed"), v.get("scale")])
        per_case.setdefault(key, {})[name] = v.get("max_abs_output_error", 0.0)
    out["cases"] = len(per_case)
    out["candidate_worse_cases"] = sum(
        1 for c in per_case.values()
        if "baseline" in c and "candidate" in c and c["candidate"] > c["baseline"] + 1e-6)
    return out
