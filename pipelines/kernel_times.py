"""每个内核（__global__ 函数）的 GPU 时间：找出一个内核文件里差距来自哪个内核。

  pipelines/kernel_times.py KERNEL [--cubin 名称=路径 ...] [--workloads extended] [--reps 20] [--output r.json]

默认比较 nvcc、调优结果（tuned）与 lsv+slp（pipeline-experiment 的 D-module-end:lsv+slp）。
用 torch.profiler（CUPTI 活动记录，不需要 GPU 计数器权限）记录每次 FA 调用中各内核的时间，
取 reps 次调用的中位数；各构建按形状交替运行。输入与调用方式来自 autotuner/evaluate.py 的 Case。
"""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
AUTOTUNER = HERE.parent / "autotuner"
sys.path.insert(0, str(AUTOTUNER))
from kernels import parse, shapes  # noqa: E402

MODULES = ("fa_cand", "fa_base")  # build.extension 只接受这两个模块名，所以每个子进程最多两个构建


def short(name):
    return name.split("<", 1)[0].split("(", 1)[0].removeprefix("void ").strip()


def worker(args, kernel):
    import torch as t
    from torch.profiler import ProfilerActivity, profile

    import evaluate
    exts = {label: evaluate.load(so, module) for label, so, module in args.ext}
    rows = []
    for shape in shapes(kernel, args.workloads):
        for causal in (False, True):
            case = evaluate.Case(t, kernel, tuple(shape), causal, 123, 1.0)
            out = case.outputs()[0]
            try:
                for ext in exts.values():
                    case.verify(case.call(ext, out))
            except evaluate.NotBuilt:
                continue
            row = {"shape": case.shape, "causal": causal, "kernels": {}}
            for label, ext in exts.items():
                for _ in range(3):
                    case.call(ext, out)
                t.cuda.synchronize()
                times = {}
                for _ in range(args.reps):  # 每次调用单独记录，取中位数
                    with profile(activities=[ProfilerActivity.CUDA]) as prof:
                        case.call(ext, out)
                        t.cuda.synchronize()
                    per = {}
                    for e in prof.events():
                        if e.device_type == t.autograd.DeviceType.CUDA:
                            per[short(e.name)] = per.get(short(e.name), 0.0) + e.time_range.elapsed_us()
                    for name, us in per.items():
                        times.setdefault(name, []).append(us)
                for name, values in times.items():
                    row["kernels"].setdefault(name, {})[label] = statistics.median(values)
            rows.append(row)
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("kernel")
    p.add_argument("--cubin", action="append", default=[], metavar="NAME=PATH")
    p.add_argument("--workloads", default="extended", choices=["default", "extended"])
    p.add_argument("--reps", type=int, default=20)
    p.add_argument("--output", type=Path)
    p.add_argument("--ext", action="append", nargs=3, help=argparse.SUPPRESS)
    p.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = p.parse_args()
    kernel = parse(args.kernel)
    if args.worker:
        print(json.dumps(worker(args, kernel)))
        return

    import build
    cubins = dict(c.split("=", 1) for c in args.cubin)
    if not cubins:
        exp = json.loads((HERE.parent / "LLVM19_kernel_results" / "pipeline-experiment" / kernel.stem /
                          "candidates.json").read_text())
        cubins = {"nvcc": exp["reference"]["nvcc"]["cubin"], "tuned": exp["reference"]["tuned"]["cubin"],
                  "lsv+slp": next(r["cubin"] for r in exp["candidates"] if r["name"] == "D-module-end:lsv+slp")}
    labels = list(cubins)
    rows = None
    for i in range(0, len(labels), len(MODULES)):  # 每个子进程两个构建；各子进程用相同的输入（固定种子）
        group = labels[i:i + len(MODULES)]
        ext = [x for label, module in zip(group, MODULES)
               for x in ("--ext", label, str(build.extension(kernel, Path(cubins[label]), module)), module)]
        proc = subprocess.run([sys.executable, __file__, args.kernel, "--workloads", args.workloads, "--reps",
                               str(args.reps), "--worker", *ext], capture_output=True, text=True,
                              env=build.runtime_env(), cwd=AUTOTUNER)
        if proc.returncode:
            sys.exit(proc.stderr[-3000:])
        part = json.loads(proc.stdout.strip().splitlines()[-1])
        if rows is None:
            rows = part
        else:
            for row, more in zip(rows, part):
                for name, values in more["kernels"].items():
                    row["kernels"].setdefault(name, {}).update(values)
    if args.output:
        args.output.write_text(json.dumps({"kernel": kernel.stem, "cubins": cubins, "rows": rows}, indent=1) + "\n")
    ref = labels[0]
    for row in rows:
        print(f"{row['shape']} causal={row['causal']}")
        for name, values in sorted(row["kernels"].items(), key=lambda kv: -kv[1].get(ref, 0)):
            cells = "".join(f"{values.get(label, 0):10.1f}" for label in labels)
            ratios = "".join(f"{values[ref] / values[label]:8.3f}" if values.get(label) and values.get(ref) else f"{'':8}"
                             for label in labels[1:])
            print(f"  {name[:48]:48}{cells}  {ratios}")
    print(f"columns: us per call for {', '.join(labels)}; then {ref} time / build time (> 1 = faster than {ref})")


if __name__ == "__main__":
    main()
