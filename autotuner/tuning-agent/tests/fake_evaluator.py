"""假评测器：按产物中记录的 flag 合成 speedup；pragma=2048 模拟数值错误。输出格式同 evaluate.py。"""
import argparse
import json
import sys

EFFECTS = {"--inlinehint-threshold=5000": 1.15, "--pragma-unroll-threshold=4096": 1.03,
           "--maxrregcount=232": 0.9, "--unroll-threshold=600": 0.97,
           "--nvptx-prec-divf32=0": 1.02,  # 只在 test_polish 的项目中出现
           "--simplifycfg-sink-common=false": 1.02}
SHAPES = {"default": [[2, 128, 128, 8], [2, 512, 512, 8]],
          "extended": [[2, 128, 128, 8], [2, 512, 512, 8], [1, 1024, 1024, 8]]}

p = argparse.ArgumentParser()
for name in ("kernel", "workloads", "cubin", "baseline", "rounds", "timeout", "output"):
    p.add_argument("--" + name)
args = p.parse_args()


def speed(path):
    text = open(path).read()
    if "--pragma-unroll-threshold=2048" in text:
        return None
    value = 1.0
    for flag, factor in EFFECTS.items():
        if flag in text:
            value *= factor
    return value


c, b = speed(args.cubin), speed(args.baseline)
if c is None:
    report = {"status": "failed", "error": "Tensor-likes are not close! nan", "error_type": "AssertionError"}
else:
    shapes = SHAPES[args.workloads]
    report = {
        "status": "passed", "timing_stability_check_passed": True,
        "benchmarks": [{"shape": s + [64], "causal": causal, "median_paired_speedup": c / b}
                       for s in shapes for causal in (False, True)],
        "validation": [{"artifact": a, "shape": s + [64], "causal": False, "seed": 0, "scale": 1.0,
                        "max_abs_output_error": 1e-3, "max_abs_lse_error": 1e-4}
                       for a in ("candidate", "baseline") for s in shapes],
    }
open(args.output, "w").write(json.dumps(report))
sys.exit(0 if report["status"] == "passed" else 1)
