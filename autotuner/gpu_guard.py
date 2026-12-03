"""GPU 空闲检查与外部进程监控；不结束其他用户的任务，也不改变时钟或功耗。"""
from __future__ import annotations

import csv
import io
import json
import os
import subprocess
import threading
import time
from pathlib import Path

STARTUP_ENV = "FA_GPU_STARTUP_REPORT"


class GpuIsolationError(RuntimeError):
    pass


def _query(device, fields, kind):
    proc = subprocess.run(["nvidia-smi", "-i", str(device), f"--query-{kind}={fields}",
                           "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10)
    if proc.returncode:
        raise GpuIsolationError(f"GPU{device} inspection failed: {proc.stderr.strip() or proc.stdout.strip()}")
    return list(csv.reader(io.StringIO(proc.stdout.strip()))) if proc.stdout.strip() else []


def snapshot(device=0):
    apps = _query(device, "pid,process_name", "compute-apps")
    gpu = _query(device, "utilization.gpu", "gpu")
    try:
        processes = [{"pid": int(row[0].strip()), "name": row[1].strip()} for row in apps]
        utilization = float(gpu[0][0].strip())
    except (ValueError, IndexError) as exc:
        raise GpuIsolationError(f"GPU{device} returned unparseable inspection data") from exc
    return {"time": time.time(), "compute_processes": processes, "utilization_percent": utilization}


def descendant(pid, root):
    """允许当前评测进程及其后代；同用户的其他任务仍然算外部进程。"""
    seen = set()
    while pid > 0 and pid not in seen:
        if pid == root:
            return True
        seen.add(pid)
        try:
            pid = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            return False
    return False


class GpuIsolation:
    def __init__(self, device=0, timeout=60, samples=3, interval=1.0, util_max=5.0, notify=None):
        self.device, self.timeout, self.samples = device, timeout, samples
        self.interval, self.util_max, self.notify = interval, util_max, notify
        self.root = os.getpid()
        self.owned_pids = set()
        self.stop = threading.Event()
        self.thread = None
        self.report = {"device": device, "required_idle_samples": samples, "utilization_limit": util_max,
                       "startup_samples": [], "monitor_checks": 0, "foreign_process_events": [],
                       "monitor_errors": [], "owned_compute_pids": [], "exited_owned_pids": [], "clean": False}

    def foreign(self, data):
        foreign = []
        for process in data["compute_processes"]:
            pid = process["pid"]
            if descendant(pid, self.root):
                self.owned_pids.add(pid)
                if pid not in self.report["owned_compute_pids"]:
                    self.report["owned_compute_pids"].append(pid)
            elif pid in self.owned_pids and not Path(f"/proc/{pid}").exists():
                # NVML 可能在子进程退出后短暂保留其 PID；只放行曾确认属于自己的已退出进程。
                # 若 PID 已被另一个活进程复用，/proc 仍存在，必须按外部进程处理。
                if pid not in self.report["exited_owned_pids"]:
                    self.report["exited_owned_pids"].append(pid)
            else:
                foreign.append(process)
        return foreign

    def wait_idle(self):
        deadline, consecutive = time.monotonic() + self.timeout, 0
        while True:
            data = snapshot(self.device)
            foreign = self.foreign(data)
            idle = not foreign and data["utilization_percent"] <= self.util_max
            self.report["startup_samples"].append({**data, "foreign": foreign, "idle": idle})
            consecutive = consecutive + 1 if idle else 0
            if consecutive >= self.samples:
                return
            if not idle and self.notify:
                self.notify(f"Waiting for GPU{self.device}: processes={foreign}, utilization={data['utilization_percent']}%")
            if time.monotonic() >= deadline:
                raise GpuIsolationError(f"GPU{self.device} not idle: processes={foreign}, utilization={data['utilization_percent']}%")
            time.sleep(self.interval)

    def observe(self):
        try:
            data = snapshot(self.device)
            self.report["monitor_checks"] += 1
            foreign = self.foreign(data)
            if foreign:
                self.report["foreign_process_events"].append({**data, "foreign": foreign})
        except Exception as exc:
            self.report["monitor_errors"].append(str(exc))

    def _monitor(self):
        while not self.stop.wait(self.interval):
            self.observe()

    def __enter__(self):
        self.wait_idle()
        self.thread = threading.Thread(target=self._monitor, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, kind, value, traceback):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=25)
            if self.thread.is_alive():
                self.report["monitor_errors"].append("GPU monitor did not stop")
        self.observe()
        self.report["clean"] = not (self.report["foreign_process_events"] or self.report["monitor_errors"])
        if not self.report["clean"] and kind is None:
            raise GpuIsolationError(f"GPU{self.device} timing invalidated by foreign compute activity or monitoring failure")


def startup_check(device=0, output=None, notify=None, timeout=None):
    """批处理开始时检查一次；子进程继承检查记录，不再查询 GPU 或启动监控线程。"""
    inherited = os.environ.get(STARTUP_ENV)
    if inherited:
        try:
            report = json.loads(Path(inherited).read_text())
            valid = (isinstance(report, dict) and report.get("mode") == "startup-only" and report.get("device") == device
                     and report.get("idle_confirmed") is True and report.get("clean") is True)
        except (OSError, ValueError, TypeError) as exc:
            raise GpuIsolationError(f"Cannot read inherited GPU startup check: {inherited}") from exc
        if not valid:
            raise GpuIsolationError(f"Inherited startup check is not a successful GPU{device} check")
        return {**report, "startup_report": inherited, "reused_startup_check": True}

    guard = GpuIsolation(device=device, notify=notify, **({"timeout": timeout} if timeout is not None else {}))
    guard.wait_idle()  # 只进行启动前的连续空闲采样；不进入监控上下文。
    path = Path(output) if output else Path(__file__).resolve().parent / "state/gpu-checks" / f"{time.time_ns()}-{os.getpid()}.json"
    path = path.resolve()
    report = {**guard.report, "mode": "startup-only", "idle_confirmed": True, "clean": True,
              "runtime_monitoring": False, "checked_at": time.time(), "startup_pid": os.getpid(),
              "startup_report": str(path), "reused_startup_check": False}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n")
    os.environ[STARTUP_ENV] = str(path)
    if notify:
        notify(f"GPU{device} idle at process startup; no per-trial checks or monitoring ({path})")
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Check GPU availability once at process/batch startup.")
    parser.add_argument("--device", type=int, default=0)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    print(json.dumps(startup_check(args.device, args.output), indent=2))
