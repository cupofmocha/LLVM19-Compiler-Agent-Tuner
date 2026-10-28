"""内核特征与相似度：用于跨内核迁移（新内核先尝试相似内核上验证过的配置）。

特征取自基线配置的汇编（PTX）指令直方图，与编译器无关：自定义编译器只需在
项目文件中给出汇编阶段与助记符正则。资源指标仅随特征一起记录，便于解释。
"""
from __future__ import annotations

import math
import re
from collections import Counter

from .pipeline import summarize_resources


def extract(project, build):
    spec = project.features or {}
    stage = spec.get("stage", project.stages[-1].name)
    pattern = re.compile(spec.get("opcode_regex", r"^\s+([a-z][a-z0-9_.]*)"))
    counts = Counter()
    try:
        with open(build.stage_output(stage), errors="replace") as f:
            for line in f:
                m = pattern.match(line)
                if m:
                    counts[m.group(1)] += 1
    except (OSError, StopIteration):
        pass
    total = sum(counts.values()) or 1
    return {
        "opcodes": {op: n / total for op, n in counts.most_common(200)},
        "instructions": sum(counts.values()),
        "resources": summarize_resources(build.resources),
    }


def similarity(a, b):
    """指令频率向量的余弦相似度（0~1）。"""
    if not a or not b:
        return 0.0
    x, y = a.get("opcodes", {}), b.get("opcodes", {})
    dot = sum(v * y.get(k, 0.0) for k, v in x.items())
    nx = math.sqrt(sum(v * v for v in x.values()))
    ny = math.sqrt(sum(v * v for v in y.values()))
    return dot / (nx * ny) if nx and ny else 0.0
