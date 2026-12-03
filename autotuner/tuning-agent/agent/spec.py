"""项目配置（compiler adapter）：阶段命令、knob、指纹与命令签名。

该模块不依赖 Optuna，shim 在每次编译调用时都会导入它，因此保持轻量。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
DEFAULT_PROJECT = HERE.parent.parent / "project-fa.yaml"  # autotuner 的项目文件

DEFAULT_POLICY = {
    "search_profile": "default",
    "holdout_profile": "default",
    "search_rounds": 11,
    "confirm_rounds": 21,
    "confirmations": 2,
    "min_geomean_speedup": 1.01,
    "min_workload_speedup": 0.98,
    "max_error_growth": 2.0,
    "simplify_tolerance": 0.005,
    "finalists": 2,
    "expensive_stage_share": 0.25,
    "max_refine_grid": 32,
    "compile_timeout": 600,
    "transfer_min_similarity": 0.8,
    "require_idle_gpu": True,
    "gpu_idle_util_max": 10,
    "apply_mode": "recommend",
}


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical(obj):
    """稳定 JSON 序列化：用于缓存键和指纹。"""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


@dataclass
class Knob:
    name: str
    stage: str
    flag: str
    values: list
    # 取值 → 命令行参数列表：一个取值对应多个参数时使用（例如 opt 的流水线选择）；此时 flag 只用于显示
    args: dict | None = None

    @property
    def prefix(self):
        # "--inline-threshold={}" -> "--inline-threshold="，用于识别用户已显式传入的 flag。
        return self.flag.split("{}")[0]

    def render(self, value):
        """None 表示省略 flag；布尔值输出为 true/false。"""
        if value is None:
            return []
        if self.args is not None:
            return list(self.args[value])
        if isinstance(value, bool):
            value = str(value).lower()
        return [self.flag.replace("{}", str(value))]

    def label(self, value):
        """报告中显示的形式：普通 knob 即 flag 本身；args knob 为 flag 模板填入取值（如 pipeline=late-slp）。"""
        return self.flag.replace("{}", str(value)) if self.args is not None else " ".join(self.render(value))


@dataclass
class Stage:
    name: str
    tool: str
    tool_path: str
    input_ext: str
    output: str
    args: list
    post: list = field(default_factory=list)
    diagnostics: dict = field(default_factory=dict)


class Project:
    def __init__(self, path=None):
        self.path = Path(path or os.environ.get("TUNING_AGENT_PROJECT") or DEFAULT_PROJECT).resolve()
        data = yaml.safe_load(self.path.read_text())
        self.name = data.get("project", self.path.stem)
        self.root = (self.path.parent / data.get("root", ".")).resolve()
        self.state = self.resolve(data.get("state_dir", "state"))
        self.toolchain = {k: str(v) for k, v in data["toolchain"].items()}
        self.stages = [
            Stage(
                name=s["stage"], tool=s["tool"], tool_path=self.toolchain[s["tool"]],
                input_ext=s.get("input_ext", ""), output=s["output"], args=list(s["args"]),
                post=[list(c) for c in s.get("post", [])], diagnostics=dict(s.get("diagnostics", {})),
            )
            for s in data["pipeline"]
        ]
        stage_names = [s.name for s in self.stages]
        self.knobs = {}
        for name, k in data.get("knobs", {}).items():
            if k["stage"] not in stage_names:
                raise ValueError(f"knob {name}: unknown stage {k['stage']}")
            if not k.get("values"):
                raise ValueError(f"knob {name}: empty value list")
            missing = [v for v in k["values"] if v is not None and v not in k["args"]] if "args" in k else []
            if missing:
                raise ValueError(f"knob {name}: no args for values {missing}")
            self.knobs[name] = Knob(name, k["stage"], k["flag"], list(k["values"]), k.get("args"))
        self.features = data.get("features", {})
        self.kernel_rules = data.get("kernels", [])
        self.history_kernels = data.get("history_kernels", {})
        self.evaluator = data["evaluator"]
        self.policy = {**DEFAULT_POLICY, **data.get("policy", {})}

    # ------------------------------------------------------------------ 路径
    def resolve(self, p):
        p = Path(p)
        return p if p.is_absolute() else (self.root / p).resolve()

    def stage(self, name):
        return next(s for s in self.stages if s.name == name)

    def stages_for_tool(self, tool):
        return [s for s in self.stages if s.tool == tool]

    # ------------------------------------------------------------------ 配置
    def normalize(self, config, strict=True):
        """补全所有 knob（缺省为 None）；strict 时拒绝未知 knob。"""
        unknown = set(config) - set(self.knobs)
        if unknown and strict:
            raise KeyError(f"unknown knobs: {sorted(unknown)}")
        return {k: config.get(k) for k in self.knobs}

    def default_config(self):
        return {k: None for k in self.knobs}

    def config_key(self, config):
        return canonical(self.normalize(config))

    def representable(self, config):
        """配置中的每个值都在当前搜索空间内（Optuna 才能接收）。"""
        return all(v in self.knobs[k].values for k, v in self.normalize(config).items())

    def non_default(self, config):
        return {k: v for k, v in self.normalize(config).items() if v is not None}

    def stage_flags(self, stage_name, config):
        config = self.normalize(config)
        flags = []
        for knob in self.knobs.values():
            if knob.stage == stage_name:
                flags += knob.render(config[knob.name])
        return flags

    def flags_by_stage(self, config):
        return {s.name: self.stage_flags(s.name, config) for s in self.stages}

    # ------------------------------------------------------------------ 命令
    @staticmethod
    def _fill(token, **values):
        for key, value in values.items():
            token = token.replace("{" + key + "}", str(value))
        return token

    def stage_command(self, stage, input_path, output_path, config):
        base = [self._fill(a, input=input_path, output=output_path, tool=stage.tool_path) for a in stage.args]
        return [stage.tool_path] + base + self.stage_flags(stage.name, config)

    def post_commands(self, stage, output_path):
        return [[self._fill(a, output=output_path, tool=stage.tool_path) for a in cmd] for cmd in stage.post]

    @staticmethod
    def template_signature(stage):
        """调优流水线中该阶段的基础参数（不含 knob），顺序无关。"""
        return tuple(sorted(stage.args))

    def argv_signature(self, stage, args):
        """从用户命令中识别输入/输出，返回 (签名, 输入路径, 输出路径)。

        输出：-o 后的参数；输入：唯一一个已存在、扩展名匹配的非选项参数。
        识别失败时输入为 None，调用方应原样透传命令。
        """
        out_idx = None
        for i, a in enumerate(args[:-1]):
            if a == "-o":
                out_idx = i + 1
        candidates = [
            i for i, a in enumerate(args)
            if i != out_idx and not a.startswith("-") and a.endswith(stage.input_ext) and os.path.isfile(a)
        ]
        if len(candidates) != 1 or out_idx is None:
            return None, None, None
        in_idx = candidates[0]
        tokens = ["{input}" if i == in_idx else "{output}" if i == out_idx else a for i, a in enumerate(args)]
        return tuple(sorted(tokens)), args[in_idx], args[out_idx]

    def user_knob_flags(self, stage, args):
        prefixes = [k.prefix for k in self.knobs.values() if k.stage == stage.name]
        return [a for a in args if any(a.startswith(p) for p in prefixes)]

    # ------------------------------------------------------------------ 指纹
    def tool_versions(self):
        """各工具 --version 输出；按二进制 mtime/size 缓存，避免 shim 每次都启动工具。"""
        cache_path = self.state / "toolcache.json"
        try:
            cache = json.loads(cache_path.read_text())
        except Exception:
            cache = {}
        versions, dirty = {}, False
        for name, tool in self.toolchain.items():
            st = os.stat(tool)
            stamp = f"{os.path.realpath(tool)}:{st.st_mtime_ns}:{st.st_size}"
            entry = cache.get(name)
            if not entry or entry.get("stamp") != stamp:
                try:
                    text = subprocess.run([tool, "--version"], capture_output=True, text=True, timeout=30).stdout
                except Exception:
                    text = ""
                entry = {"stamp": stamp, "version": text or sha256_file(tool)}
                cache[name], dirty = entry, True
            versions[name] = entry["version"]
        if dirty:
            self.state.mkdir(parents=True, exist_ok=True)
            tmp = cache_path.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_text(json.dumps(cache, indent=2))
            os.replace(tmp, cache_path)
        return versions

    def toolchain_fingerprint(self, versions=None):
        """工具版本 + 各阶段基础参数。任何一项改变，旧推荐都不再适用。"""
        versions = versions if versions is not None else self.tool_versions()
        return sha256_bytes(canonical({
            "versions": {k: versions.get(k, "") for k in sorted(self.toolchain)},
            "stages": [[s.name, s.args, s.post] for s in self.stages],
        }).encode())

    def evaluator_fingerprint(self):
        """评测器身份：命令模板与指纹文件的内容；路径只取文件名，移动或重命名目录不会使测量失效。"""
        command = [Path(a).name if "/" in a else a for a in self.evaluator.get("command", [])]
        h = hashlib.sha256(canonical(command).encode())
        for rel in self.evaluator.get("fingerprint_files", []):
            path = self.resolve(rel)
            h.update(Path(rel).name.encode())
            h.update(sha256_file(path).encode() if path.exists() else b"missing")
        return h.hexdigest()

    @staticmethod
    def kernel_fingerprint(kernel, input_sha, toolchain_fp):
        return sha256_bytes(canonical([kernel, input_sha, toolchain_fp]).encode())

    def match_kernel(self, path):
        for rule in self.kernel_rules:
            m = re.search(rule["pattern"], str(path))
            if m:
                return self._fill(rule["name"], **m.groupdict())
        return None

    def workloads(self, profile):
        path = self.evaluator.get("workloads_file")
        if not path:
            return []
        return json.loads(self.resolve(path).read_text()).get(profile, [])
