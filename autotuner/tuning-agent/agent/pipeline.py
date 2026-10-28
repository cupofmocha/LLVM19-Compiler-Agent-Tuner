"""按阶段的内容寻址编译缓存。

缓存键 = 阶段名 + 输入内容哈希 + 本阶段 flag + 工具链指纹。
FA2 fwd64 中 opt 约占编译时间 95%（38 s），llc/ptxas 合计约 2.3 s：
只改后端 knob 的配置复用 opt 结果，编译成本下降一个数量级。
失败结果同样缓存，确定性的编译失败不会被重复尝试。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass

from .spec import canonical, sha256_bytes, sha256_file


class CompileError(Exception):
    def __init__(self, stage, kind, message, log=None):
        super().__init__(f"{stage}: {kind}: {message}")
        self.stage, self.kind, self.log = stage, kind, log


@dataclass
class Build:
    artifact: str          # 最终产物（缓存中的路径，只读）
    sha: str
    stages: list           # 每阶段 input_sha/output_sha/flags/seconds/cached
    resources: dict        # 诊断日志中解析出的资源指标
    spent_seconds: float   # 本次实际编译耗时（缓存命中不计）
    full_seconds: float    # 若无缓存的总编译耗时

    def stage_output(self, name):
        return next(s["output"] for s in self.stages if s["stage"] == name)


class StageCache:
    def __init__(self, project):
        self.project = project
        self.root = project.state / "cache"
        self._locks = defaultdict(threading.Lock)
        self._guard = threading.Lock()

    def _lock(self, key):
        with self._guard:
            return self._locks[key]

    def build(self, input_path, input_sha, config, toolchain_fp, timeout=None):
        timeout = timeout or self.project.policy["compile_timeout"]
        cur_path, cur_sha = str(input_path), input_sha
        stages, spent, full, resources = [], 0.0, 0.0, {}
        for stage in self.project.stages:
            flags = self.project.stage_flags(stage.name, config)
            key = sha256_bytes(canonical([stage.name, cur_sha, flags, toolchain_fp, stage.args, stage.post]).encode())
            meta, cached = self._get_or_run(stage, key, cur_path, config, timeout)
            entry = str(self._dir(stage.name, key))
            stages.append({
                "stage": stage.name, "input_sha": cur_sha, "output_sha": meta["output_sha"],
                "flags": flags, "seconds": meta["seconds"], "cached": cached,
                "output": os.path.join(entry, stage.output), "log": os.path.join(entry, "log"),
            })
            spent += 0.0 if cached else meta["seconds"]
            full += meta["seconds"]
            for name, values in parse_diagnostics(stage, os.path.join(entry, "log")).items():
                resources[name] = values
            cur_path, cur_sha = os.path.join(entry, stage.output), meta["output_sha"]
        return Build(cur_path, cur_sha, stages, resources, spent, full)

    def _dir(self, stage_name, key):
        return self.root / stage_name / key[:2] / key

    def _get_or_run(self, stage, key, input_path, config, timeout):
        final = self._dir(stage.name, key)
        meta = self._read(final)
        if meta is None:
            with self._lock(key):
                meta = self._read(final)
                if meta is None:
                    meta = self._run(stage, key, final, input_path, config, timeout)
                    cached = False
                else:
                    cached = True
        else:
            cached = True
        if meta["status"] != "ok":
            raise CompileError(stage.name, meta["status"], meta.get("error", ""), str(final / "log"))
        return meta, cached

    @staticmethod
    def _read(folder):
        try:
            return json.loads((folder / "meta.json").read_text())
        except (FileNotFoundError, NotADirectoryError):
            return None

    def _run(self, stage, key, final, input_path, config, timeout):
        tmp = self.root / "tmp" / f"{key}-{uuid.uuid4().hex[:8]}"
        tmp.mkdir(parents=True)
        out = tmp / stage.output
        commands = [self.project.stage_command(stage, input_path, out, config)]
        commands += self.project.post_commands(stage, out)
        meta = {"status": "ok", "commands": commands}
        start = time.perf_counter()
        with open(tmp / "log", "w") as log:
            for cmd in commands:
                log.write(json.dumps(cmd) + "\n")
                log.flush()
                try:
                    proc = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
                except subprocess.TimeoutExpired:
                    meta.update(status="timeout", error=f"exceeded {timeout}s")
                    break
                if proc.returncode:
                    meta.update(status="failed", error=f"exit {proc.returncode}: {cmd[0]}")
                    break
        meta["seconds"] = time.perf_counter() - start
        if meta["status"] == "ok":
            if not out.exists():
                meta.update(status="failed", error="missing output")
            else:
                meta["output_sha"] = sha256_file(out)
        (tmp / "meta.json").write_text(json.dumps(meta, indent=2))
        final.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.rename(tmp, final)
        except OSError:
            # 另一个进程先完成了同一个键；两者内容等价，丢弃本次结果。
            shutil.rmtree(tmp, ignore_errors=True)
            return self._read(final)
        return meta


def parse_diagnostics(stage, log_path):
    if not stage.diagnostics:
        return {}
    try:
        text = open(log_path).read()
    except FileNotFoundError:
        return {}
    return {name: [int(x) for x in re.findall(pattern, text)] for name, pattern in stage.diagnostics.items()}


def summarize_resources(resources):
    """把每个 kernel 入口的列表压缩成可读摘要（最大寄存器、溢出总量、最大栈帧）。"""
    out = {}
    for name, values in resources.items():
        if not values:
            continue
        out[name] = max(values) if name in ("registers", "stack_frame_bytes") else sum(values)
    return out
