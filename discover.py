"""选项发现：从编译器自身的选项列表中找出可调选项，并为每个选项生成候选取值。

- LLVM 工具（opt、llc）：`--help-hidden` 给出类型（数值 / 枚举 / 布尔），`--print-all-options` 给出默认值。
- ptxas 不输出默认值：在 discovery.yaml 中列出候选（来自 `ptxas --help`）。
- 过滤：只保留 include 正则匹配的选项；排除其他目标、调试/打印类、改变数值语义或 ABI 的选项。
- 取值：布尔取反；数值取默认值的 1/4 与 4 倍（默认为 0 时取 1 与 16）；枚举取其他可选值。
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass

NUMERIC = {"int", "uint", "ulong", "long", "number"}


@dataclass(frozen=True)
class Candidate:
    stage: str        # opt / llc / ptxas
    option: str       # 选项名（不含 --）
    kind: str         # bool / int / enum / flag（无值开关）
    default: object
    value: object     # 候选取值
    description: str = ""

    @property
    def knob(self):
        return f"{self.stage}:{self.option}"

    @property
    def template(self):
        if self.kind == "pipeline":  # 流水线选择：取值对应多个 opt 参数（knobs_for），这里只是显示名
            return "pipeline={}"
        return f"--{self.option}" if self.kind == "flag" else f"--{self.option}={{}}"

    @property
    def flag(self):
        value = str(self.value).lower() if isinstance(self.value, bool) else self.value
        return self.template.replace("{}", str(value))


def parse_help(text):
    """`--help-hidden` → {选项: {"kind", "description", "choices"}}；只保留布尔、数值与枚举选项。"""
    options, current = {}, None
    for line in text.splitlines():
        m = re.match(r"^  --([A-Za-z0-9][\w.-]*)(?:=<(\w+)>)?\s+- (.*)$", line)
        if m:
            name, typ, desc = m.groups()
            kind = "bool" if typ is None else "int" if typ in NUMERIC else "enum" if typ == "value" else None
            current = name if kind == "enum" else None
            if kind:
                options[name] = {"kind": kind, "description": desc.strip(), "choices": []}
            continue
        m = re.match(r"^    =([\w.-]+)\s+-", line)
        if m and current in options:
            options[current]["choices"].append(m.group(1))
    return options


def parse_defaults(text):
    """`--print-all-options` → {选项: 默认值字符串}（无默认值时取当前值）。"""
    defaults = {}
    for line in text.splitlines():
        m = re.match(r"^\s+--([\w.-]+)\s+= (.*?)\s+\(default: (.*)\)\s*$", line)
        if m:
            name, current, default = m.groups()
            defaults[name] = current.strip() if default.strip() == "*no default*" else default.strip()
    return defaults


def llvm_options(tool, extra_args=()):
    help_text = subprocess.run([tool, *extra_args, "--help-hidden"], capture_output=True, text=True).stdout
    dump = subprocess.run([tool, *extra_args, "--print-all-options", "/dev/null", "-o", "/dev/null"],
                          capture_output=True, text=True)
    return parse_help(help_text), parse_defaults(dump.stdout + dump.stderr)


def values_for(kind, default, choices, rules, name=None):
    """候选取值（不含默认值）。返回空列表表示跳过该选项。rules["extra_factors"][name]：该选项额外的倍数；
    rules["explicit"][name]：直接给出取值（例如只接受 0/1/2 的选项）。"""
    if name in rules.get("explicit", {}):
        return [v for v in rules["explicit"][name] if str(v) != str(default)]
    if kind == "bool":
        return [not (str(default).lower() in ("1", "true"))]
    if kind == "int":
        try:
            d = int(default)
        except (TypeError, ValueError):
            return []
        if d < 0 or d >= rules["max_numeric_default"]:  # -1 / UINT_MAX 等通常表示“不限制”，跳过
            return []
        if d == 0:
            return list(rules["zero_default_values"])
        factors = list(rules["numeric_factors"]) + list(rules.get("extra_factors", {}).get(name, []))
        out = sorted({max(1, int(d * f)) for f in factors} - {d})
        return out
    if kind == "enum":
        bad = re.compile(rules["exclude_enum_values"])
        return [c for c in choices if c != default and not bad.search(c)][: rules["max_enum_values"]]
    return []


def pipeline_candidates(spec):
    """discovery.yaml 的 pipelines：每个流水线选择是 opt 选项 pipeline 的一个取值（默认 = default<O3> 不变）。"""
    if not spec:
        return []
    return [Candidate("opt", "pipeline", "pipeline", "default<O3>", name, choice.get("description", ""))
            for name, choice in spec["choices"].items()]


def discover(stage, spec, exclude, rules, tool):
    """返回该阶段的候选列表（每个 (选项, 取值) 一个 Candidate）与统计信息。"""
    stats = {"listed": 0, "matched": 0, "options": 0, "candidates": 0}
    if spec.get("source") == "list":  # 手工列出的候选（ptxas）
        cands = [Candidate(stage, o["option"], o["kind"], o.get("default"), v, o.get("description", ""))
                 for o in spec["options"] for v in o["values"]]
        stats.update(listed=len(spec["options"]), matched=len(spec["options"]), options=len(spec["options"]),
                     candidates=len(cands))
        return cands, stats
    options, defaults = llvm_options(tool, spec.get("tool_args", []))
    stats["listed"] = len(options)
    excluded = re.compile("|".join(f"(?:{p})" for p in exclude))
    chosen = []
    for priority, pattern in enumerate(spec["include"]):  # include 的顺序即优先级
        for name in sorted(options):
            allowed = not excluded.search(name) or name in spec.get("allow", ())  # allow：显式允许被排除规则挡住的选项
            if re.search(pattern, name) and allowed and name not in {c for c, _ in chosen}:
                chosen.append((name, priority))
    stats["matched"] = len(chosen)
    cands = []
    for name, _ in chosen:
        info = options[name]
        default = defaults.get(name)
        vals = values_for(info["kind"], default, info["choices"], rules, name)
        if not vals:
            continue
        cands += [Candidate(stage, name, info["kind"], default, v, info["description"]) for v in vals]
        stats["options"] += 1
        if spec.get("max_options") and stats["options"] >= spec["max_options"]:  # 可选的硬上限
            break
    stats["candidates"] = len(cands)
    return cands, stats
