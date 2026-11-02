"""Nsight Compute 剖析：比较 nvcc 与 LLVM 构建在同一形状下的同一个内核（停顿原因、指令数、流水线利用率）。

  pipelines/ncu_profile.py KERNEL [--cubin 名称=路径 ...] [--shape 2,512,512,8] [--causal] [--kernel-regex RE]
                                  [--out DIR]

默认比较 nvcc 与 lsv+slp（pipeline-experiment 的 D-module-end:lsv+slp），剖析主内核（bwd：dq_dk_dv；
fwd：flash_fwd_kernel）的第 3 次启动（前两次为预热），--set full。需要非管理员也能读 GPU 计数器
（RmProfilingAdminOnly=0）。每个构建得到 DIR/<名称>.ncu-rep、<名称>.raw.csv（全部指标）、
<名称>.sass.csv（逐条 SASS 指令的执行次数与停顿采样），并打印主要指标的对比。
"""
from __future__ import annotations

import argparse
import collections
import csv
import io
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
AUTOTUNER = HERE.parent / "autotuner"
sys.path.insert(0, str(AUTOTUNER))
from kernels import parse  # noqa: E402

NCU = "ncu"
REGEX = {"bwd": "flash_bwd_dq_dk_dv", "fwd": "flash_fwd_kernel", "fwd_split": "flash_fwd_split"}
SHOW = [  # (标签, 指标名)
    ("duration (us)", "gpu__time_duration.sum"),
    ("registers / thread", "launch__registers_per_thread"),
    ("achieved occupancy (%)", "sm__warps_active.avg.pct_of_peak_sustained_active"),
    ("instructions executed", "smsp__inst_executed.sum"),
    ("IPC (issued / cycle / SM)", "sm__inst_issued.avg.per_cycle_active"),
    ("tensor pipe busy (%)", "sm__pipe_tensor_op_hmma_cycles_active.avg.pct_of_peak_sustained_active"),
    ("shared ld bank conflicts", "l1tex__data_bank_conflicts_pipe_lsu_mem_shared_op_ld.sum"),
    ("shared st bank conflicts", "l1tex__data_bank_conflicts_pipe_lsu_mem_shared_op_st.sum"),
    ("dram bytes", "dram__bytes.sum"),
    ("L2 -> L1 bytes", "lts__t_sectors_srcunit_tex_op_read.sum"),
    ("local (spill) ld+st", "l1tex__t_requests_pipe_lsu_mem_local_op_ld.sum"),
]
STALL = ("smsp__average_warps_issue_stalled_", "_per_issue_active.ratio")  # 每条已发射指令的平均停顿周期，按原因


def worker(args, kernel):
    import torch as t

    import evaluate
    ext = evaluate.load(args.so, args.module)
    case = evaluate.Case(t, kernel, tuple(args.shape), args.causal, 123, 1.0)
    out = case.outputs()[0]
    case.verify(case.call(ext, out))  # 第 1 次（同时检查结果）
    for _ in range(3):
        case.call(ext, out)
    t.cuda.synchronize()


def export(rep, page, *extra):
    text = subprocess.run([NCU, "--import", str(rep), "--page", page, "--csv", *extra],
                          capture_output=True, text=True, check=True).stdout
    return text[text.index('"'):] if '"' in text else text  # 去掉开头的 ==PROF== 等提示行


def raw_metrics(text):
    rows = list(csv.reader(io.StringIO(text)))
    header, values = rows[0], rows[2]  # 第 2 行是单位
    return dict(zip(header, values))


def number(value):
    try:
        return float(value.replace(",", ""))
    except (AttributeError, ValueError):
        return None


def regions(sass_csv):
    """按 SASS 位置分区：before / loop（不含其他 HMMA 循环的 HMMA 循环，即热循环）/ between / after。
    返回 {区: Counter(static, executed, samples, shared_excess, global_excess, stall_*)}。"""
    rows = list(csv.reader(io.StringIO(sass_csv)))
    i = next(k for k, r in enumerate(rows) if r and r[0] == "Address")
    ins = [dict(zip(rows[i], r)) for r in rows[i + 1:] if len(r) == len(rows[i])]
    for d in ins:
        d["addr"] = int(d["Address"], 16)
    back = set()
    for d in ins:
        m = re.search(r"\bBRA\b.*?(0x[0-9a-f]+)", d["Source"])
        if m and int(m.group(1), 16) < d["addr"]:
            back.add((int(m.group(1), 16), d["addr"]))
    hmma = [(s, e) for s, e in back if any(s <= d["addr"] <= e and "HMMA" in d["Source"] for d in ins)]
    hot = [(s, e) for s, e in hmma if not any((s2, e2) != (s, e) and s <= s2 and e2 <= e for s2, e2 in hmma)]
    first, last = (min(s for s, _ in hot), max(e for _, e in hot)) if hot else (0, 0)
    out = {}
    for d in ins:
        a = d["addr"]
        region = ("all" if not hot else "loop" if any(s <= a <= e for s, e in hot) else "before" if a < first
                  else "after" if a > last else "between")  # 没有 HMMA 循环的内核（如 dot_do_o）只有 all
        c = out.setdefault(region, collections.Counter())
        c["static"] += 1
        for key, col in (("executed", "Instructions Executed"), ("samples", "Warp Stall Sampling (All Cycles)"),
                         ("shared_excess", "L1 Wavefronts Shared Excessive"),
                         ("global_excess", "L2 Theoretical Sectors Global Excessive")):
            c[key] += number(d.get(col)) or 0
        for col, value in d.items():
            if col.startswith("stall_") and "(" not in col:
                c[col] += number(value) or 0
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("kernel")
    p.add_argument("--cubin", action="append", default=[], metavar="NAME=PATH")
    p.add_argument("--shape", default="2,512,512,8", help="B,Sq,Sk,H")
    p.add_argument("--causal", action="store_true")
    p.add_argument("--kernel-regex")
    p.add_argument("--out", type=Path)
    p.add_argument("--so", help=argparse.SUPPRESS)
    p.add_argument("--module", help=argparse.SUPPRESS)
    p.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = p.parse_args()
    args.shape = [int(x) for x in args.shape.split(",")]
    kernel = parse(args.kernel)
    if args.worker:
        worker(args, kernel)
        return

    import build
    cubins = dict(c.split("=", 1) for c in args.cubin)
    if not cubins:
        exp = json.loads((HERE.parent / "LLVM19_kernel_results" / "pipeline-experiment" / kernel.stem /
                          "candidates.json").read_text())
        cubins = {"nvcc": exp["reference"]["nvcc"]["cubin"],
                  "lsv+slp": next(r["cubin"] for r in exp["candidates"] if r["name"] == "D-module-end:lsv+slp")}
    tag = f"{'x'.join(map(str, args.shape))}{'-causal' if args.causal else ''}"
    out = (args.out or HERE.parent / "LLVM19_kernel_results" / "ncu" / kernel.stem / tag).resolve()  # ncu 在 autotuner/ 中运行
    out.mkdir(parents=True, exist_ok=True)
    regex = args.kernel_regex or REGEX[kernel.family]
    metrics, stalls, parts = {}, {}, {}
    for label, cubin in cubins.items():
        so = build.extension(kernel, Path(cubin), "fa_cand")
        rep = out / f"{label}.ncu-rep"
        cmd = [NCU, "--target-processes", "all", "--kernel-name", f"regex:{regex}", "--launch-skip", "2",
               "--launch-count", "1", "--set", "full", "--import-source", "no", "-f", "-o", str(rep.with_suffix("")),
               sys.executable, __file__, args.kernel, "--worker", "--so", str(so), "--module", "fa_cand",
               "--shape", ",".join(map(str, args.shape)), *(["--causal"] if args.causal else [])]
        proc = subprocess.run(cmd, capture_output=True, text=True, env=build.runtime_env(), cwd=AUTOTUNER)
        if proc.returncode or not rep.exists():
            sys.exit(f"ncu failed for {label}:\n{proc.stdout[-2000:]}\n{proc.stderr[-2000:]}")
        raw = export(rep, "raw")
        sass = export(rep, "source", "--print-source", "sass")
        (out / f"{label}.raw.csv").write_text(raw)
        (out / f"{label}.sass.csv").write_text(sass)
        metrics[label] = raw_metrics(raw)
        parts[label] = regions(sass)
        stalls[label] = {k[len(STALL[0]):-len(STALL[1])]: number(v) for k, v in metrics[label].items()
                         if k.startswith(STALL[0]) and k.endswith(STALL[1])}
    labels = list(cubins)
    print(f"{kernel.stem} shape={args.shape} causal={args.causal} kernel~{regex}  -> {out}")
    print(f"  {'metric':34}" + "".join(f"{label:>16}" for label in labels))
    for name, key in SHOW:
        print(f"  {name:34}" + "".join(f"{metrics[label].get(key, '-'):>16}" for label in labels))
    print("  stall cycles per issued instruction, by reason (largest first):")
    reasons = sorted(set().union(*stalls.values()), key=lambda r: -max(stalls[label].get(r) or 0 for label in labels))
    for r in reasons:
        if max(stalls[label].get(r) or 0 for label in labels) >= 0.05:
            print(f"    {r:32}" + "".join(f"{stalls[label].get(r) or 0:16.2f}" for label in labels))
    print("  stall samples by region (loop = innermost loops with HMMA); top reasons of the last build:")
    for region in ("before", "loop", "between", "after", "all"):
        if not any(region in parts[label] for label in labels):
            continue
        cells = "".join(f"{parts[label].get(region, {}).get('samples', 0):9.0f} ({parts[label].get(region, {}).get('static', 0):4.0f} ins)"
                        for label in labels)
        last = parts[labels[-1]].get(region, collections.Counter())
        top = ", ".join(f"{k[6:]} {v:.0f}" for k, v in sorted(((k, v) for k, v in last.items() if k.startswith("stall_")),
                                                            key=lambda kv: -kv[1])[:4])
        excess = "  global-excess " + "/".join(f"{parts[label].get(region, {}).get('global_excess', 0):.0f}" for label in labels)
        print(f"    {region:8}{cells}{excess} | {top}")


if __name__ == "__main__":
    main()
