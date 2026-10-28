#!/usr/bin/env python3
"""误差参照：重现推荐配置误差最大的验证用例，计算同一用例下普通 PyTorch fp16 实现的误差。

  accuracy_context.py <kernel> <evaluator JSON>   → 一行 JSON

用评测器的 Python（带 torch 与 GPU）运行；只计算参考实现，不需要构建 FA 扩展。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "autotuner"))
import torch as t  # noqa: E402

import evaluate  # noqa: E402
import kernels  # noqa: E402


def main(stem, report):
    cases = [x for x in json.loads(Path(report).read_text())["validation"] if x["artifact"] == "candidate"]
    worst = max(cases, key=lambda x: x["max_abs_output_error"])
    kernel = kernels.parse(stem)
    case = evaluate.Case(t, kernel, tuple(worst["shape"][:4]), worst["causal"], worst["seed"], worst["scale"],
                         worst["options"])
    names = ["dq", "dk", "dv"] if kernel.family == "bwd" else ["out"]
    refs = case.ref if kernel.family == "bwd" else [case.ref]
    pts = case.pt if kernel.family == "bwd" else [case.pt]
    errors = {n: worst.get(f"{n}_error", worst["max_abs_output_error"]) for n in names}
    name = max(errors, key=errors.get)  # 误差最大的张量
    i = names.index(name)
    pt_error = (pts[i].float() - refs[i].float()).abs().max().item()
    print(json.dumps({"source": str(report), "tensor": name, "shape": worst["shape"], "causal": worst["causal"],
                      "input_scale": worst["scale"], "kernel_error": errors[name], "pytorch_error": pt_error,
                      "limit": 2 * pt_error + case.atol, "atol": case.atol,
                      "max_value": refs[i].float().abs().max().item()}))


if __name__ == "__main__":
    main(*sys.argv[1:3])
