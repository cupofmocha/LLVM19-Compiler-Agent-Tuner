#!/usr/bin/env python3
"""autotuner（fa-option-agent 的组件）：按单个 FA2 内核文件（csrc/flash_attn/src/*.cu）构建、测试与调优。

  fa.py list  [--file PATTERN]                       48 个文件、解析结果与构建/调优状态
  fa.py build --file PATTERN [-j N]                  原始 IR + 默认 cubin + 基线扩展
  fa.py test  --file FILE [--recommended | --cubin C] [--workloads default|extended] [--quick]
                                                     只测一个 .cu 文件：正确性 + 配对计时。候选默认是默认构建
                                                     （与基线同一二进制 = 自检）；--recommended 测调优推荐
  fa.py tune  --file PATTERN [--trials N] [--minutes M] [--workers W] [--retune]
                                                     调优（tuning-agent, project-fa.yaml），然后打印推荐 flag、
                                                     报告路径，以及推荐二进制对默认构建的计时表

--file 接受文件名（带不带 .cu 均可）、路径，build/tune/list 也接受通配符，例如 'flash_bwd_*_bf16_sm80.cu'。
"""
import argparse
import json
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import build
import toolchain
from kernels import HERE, all_kernels, select

AGENTCTL = HERE / "tuning-agent" / "agentctl"
PROJECT = HERE / "project-fa.yaml"


def recommendations():
    db = HERE / "state" / "knowledge.sqlite3"
    if not db.exists():
        return {}
    with sqlite3.connect(db) as conn:
        rows = conn.execute("SELECT kernel, status, evidence FROM recommendations ORDER BY updated").fetchall()
    out = {}
    for kernel, status, evidence in rows:
        gate = (json.loads(evidence or "{}").get("chosen") or {}).get("gate") or {}
        out[kernel] = f"{status} {gate['geomean']:.3f}x" if gate.get("geomean") else status
    return out


# 默认编译命令（与 build.sh 相同）；调优得到的 flag 追加在这些基础参数之后。
DEFAULT_FLAGS = {"opt": "-passes=default<O3>", "llc": "-O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80",
                 "ptxas": "-arch=sm_86 -O3"}


_FINGERPRINTS = {}


def fingerprints():
    """tuning-agent 计算的当前工具链/评测器指纹（每次运行只查询一次）。"""
    if not _FINGERPRINTS:
        out = subprocess.run([str(AGENTCTL), "--project", str(PROJECT), "fingerprints"], capture_output=True, text=True)
        _FINGERPRINTS.update(json.loads(out.stdout) if out.returncode == 0 else {})
    return _FINGERPRINTS


def recommendation(k):
    """该文件最新的调优推荐（tuning-agent 知识库）。

    current：针对当前源码版本验证；evaluator_current：在当前评测器（验证用例/门限）下确认。
    """
    db = HERE / "state" / "knowledge.sqlite3"
    if not db.exists():
        return None
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT r.*, t.input_sha FROM recommendations r JOIN targets t USING (fingerprint) "
                           "WHERE r.kernel=? ORDER BY r.updated DESC LIMIT 1", (k.stem,)).fetchone()
    if row is None:
        return None
    rec = dict(row)
    for key in ("flags", "evidence"):
        rec[key] = json.loads(rec[key] or "null")
    rec["speedup"] = (((rec["evidence"] or {}).get("chosen") or {}).get("gate") or {}).get("geomean")
    raw = build.folder(k) / f"{k.stem}.raw.bc"
    rec["current"] = raw.exists() and build.sha256(raw) == rec["input_sha"]
    rec["evaluator_current"] = rec["evaluator_fp"] == fingerprints().get("evaluator", rec["evaluator_fp"])
    rec["cubin"] = Path(rec["report"]).parent / "recommended.cubin"
    return rec


def flag_text(flags):
    """{'opt': [...], 'llc': [...]} → 'opt --x; llc --y'；None 表示未知。"""
    if flags is None:
        return "unknown (external cubin)"
    parts = [f"{stage} {' '.join(f)}" for stage, f in flags.items() if f]
    return "; ".join(parts) or "none (compiler defaults)"


def cmd_list(args):
    recs = recommendations()
    kernels = select(args.file) if args.file else all_kernels()
    print(f"{'file':<38} {'family':<10} {'hdim':>4} {'dtype':<5} {'raw.bc':<7} {'cubin':<6} {'tuning'}")
    for k in kernels:
        f = build.folder(k)
        mark = lambda p: "yes" if p.exists() else "-"
        print(f"{k.stem + '.cu':<38} {k.family:<10} {k.head_dim:>4} {k.dtype:<5} "
              f"{mark(f / (k.stem + '.raw.bc')):<7} {mark(f / 'default.cubin'):<6} {recs.get(k.stem, '-')}")
    print(f"\n{len(kernels)} files")


def build_one(k):
    start = time.monotonic()
    try:
        paths = build.build_baseline(k.stem)
        return f"{k.stem}: ok in {time.monotonic() - start:.0f}s (cubin {build.sha256(paths['default_cubin'])[:12]})"
    except build.BuildError as exc:
        return f"{k.stem}: FAILED in {time.monotonic() - start:.0f}s: {exc}"


def cmd_build(args):
    kernels = select(args.file)
    for module in build.MODULES:  # 所有文件共用，先串行编好
        build.api_object(module)
    with ThreadPoolExecutor(args.jobs) as pool:
        for line in pool.map(build_one, kernels):
            print(line, flush=True)


def summarize(report):
    print(f"\n{report['file']}  ({report['family']}, hdim {report['head_dim']}, {report['dtype']})  "
          f"status: {report['status'].upper()}")
    for side in ("baseline", "candidate"):
        c = report.get("configs", {}).get(side)
        if c:
            print(f"{side:<9}: {c['source']} [cubin {c['sha256'][:12]}]\n"
                  f"{'':<11}added flags: {flag_text(c['flags'])}")
    if report.get("configs", {}).get("self_check"):
        print(f"{'':<11}(same binary on both sides: the speedup column only shows timing noise)")
    print(f"{'':<11}base command: " + "; ".join(f"{s} {f}" for s, f in DEFAULT_FLAGS.items()))
    if report.get("error"):
        print(f"error ({report.get('error_type')}): {report['error']}")
    cand = [v for v in report.get("validation", []) if v["artifact"] == "candidate"]
    base = [v for v in report.get("validation", []) if v["artifact"] == "baseline"]
    if cand:
        print(f"validation: {len(cand)} cases passed; max output error candidate "
              f"{max(v['max_abs_output_error'] for v in cand):.2e} / baseline "
              f"{max(v['max_abs_output_error'] for v in base):.2e}")
    cov = report.get("coverage")
    if cov:
        notsel = len(cov["not_selected_on_gpu"])
        print(f"kernel coverage: {cov['exercised']}/{cov['kernels']} kernels in the candidate binary ran during "
              f"validation" + (f"; {notsel} use a tile configuration this GPU never selects" if notsel else "")
              + ("" if cov["complete"] else f"; {len(cov['missing'])} NOT VALIDATED:"))
        for name in cov["missing"]:
            print(f"  - {name[:150]}")
    for e in report.get("excluded", []):
        case = f"{e['case']}, " if e.get("case", "standard calls") != "standard calls" else ""
        print(f"excluded ({e['stage']}): {case}shape {e['shape']} causal={e['causal']} -> FA dispatched to "
              f"{e['dispatched_to']}")
    rows = report.get("benchmarks", [])
    if rows:
        print(f"\n{'shape [B,Sq,Sk,H,D]':<26} {'causal':<7} {'baseline us':>12} {'candidate us':>13} {'speedup':>9}")
        for r in rows:
            tm = r["timings"]
            print(f"{str(r['shape']):<26} {str(r['causal']):<7} {tm['baseline']['median_us']:>12.2f} "
                  f"{tm['candidate']['median_us']:>13.2f} {r['median_paired_speedup']:>8.4f}x")
        speedups = [r["median_paired_speedup"] for r in rows]
        gm = 2.718281828459045 ** (sum(map(__import__("math").log, speedups)) / len(speedups))
        print("times: median microseconds per FA call; speedup = baseline / candidate (> 1 = candidate faster)")
        print(f"geomean speedup {gm:.4f}x; timing stable: {report.get('timing_stability_check_passed')}; "
              f"timing mode: {', '.join(sorted({r['timing_mode'] for r in rows}))}")
    print(f"wall time {report.get('evaluation_wall_seconds', 0):.1f}s (build {report.get('build_seconds', 0):.1f}s)")


def run_test(k, candidate="default", workloads="default", rounds=11, quick=False, validate_only=False):
    """测一个文件并打印结果。candidate: "default"（自检）、"recommended" 或 cubin 路径。返回进程退出码。"""
    print(f"building {k.stem} (cached after the first time)...", flush=True)
    default = build.build_baseline(k.stem)["default_cubin"]
    rec = recommendation(k)
    tuned = rec and rec["status"] in ("validated", "accepted") and rec["current"]
    recommended = {"source": f"tuning recommendation ({rec['status']})", "flags": rec["flags"]} if tuned else None
    if candidate == "recommended":
        if not tuned:
            sys.exit(f"no current validated recommendation for {k.stem}; run: ./fa.py tune --file {k.stem}.cu")
        cand_path, cand = rec["cubin"], recommended
    elif candidate != "default":
        cand_path = Path(candidate).resolve()
        sha = build.sha256(cand_path)
        cand = (recommended if tuned and sha == rec["cubin_sha"] else
                {"source": "default build", "flags": {}} if sha == build.sha256(default) else
                {"source": f"external cubin {cand_path}", "flags": None})
    else:
        cand_path, cand = default, {"source": "default build", "flags": {}}
    configs = {"baseline": {"source": "default build", "flags": {}, "sha256": build.sha256(default)},
               "candidate": {**cand, "sha256": build.sha256(cand_path)}}
    configs["self_check"] = configs["baseline"]["sha256"] == configs["candidate"]["sha256"]

    output = build.folder(k) / "tests" / (time.strftime("%Y%m%d-%H%M%S") + ".json")
    cmd = [build.TORCH_PYTHON, str(HERE / "evaluate.py"), "--file", k.stem, "--workloads", workloads,
           "--rounds", str(rounds), "--output", str(output), "--cubin", str(cand_path)]
    if quick:
        cmd.append("--quick")
    if validate_only:
        cmd.append("--validate-only")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if not output.exists():
        sys.exit(f"evaluator produced no report:\n{proc.stdout[-2000:]}\n{proc.stderr[-2000:]}")
    report = json.loads(output.read_text())
    report["configs"] = configs
    report["recommendation"] = rec and {k2: rec[k2] for k2 in ("status", "speedup", "flags", "cubin_sha", "current", "report")}
    output.write_text(json.dumps(report, indent=2, default=str) + "\n")
    summarize(report)
    print("\ntuning recommendation for this file: ", end="")
    if rec is None:
        print(f"none yet (run ./fa.py tune --file {k.stem}.cu)")
    else:
        speed = f", {rec['speedup']:.3f}x confirmed" if rec["speedup"] else ""
        print(f"{rec['status']}{speed}\n  added flags: {flag_text(rec['flags'])}")
        cmds = ((rec["evidence"] or {}).get("commands") or {}).get("suggested")
        if cmds and rec["status"] in ("validated", "accepted"):
            print("  full compiler commands (tuned flags at the end of each):")
            for line in cmds:
                print(f"    {line}")
        if not rec["current"]:
            print("  WARNING: validated on an older version of this file; run fa.py tune again")
        elif not rec["evaluator_current"]:
            print("  NOTE: confirmed under an older evaluator version (validation cases or checks have changed); "
                  f"re-confirm with ./fa.py tune --file {k.stem}.cu")
        elif tuned and cand is not recommended:
            print(f"  test it: ./fa.py test --file {k.stem}.cu --recommended")
        print(f"  full report: {rec['report']}")
    print(f"test report: {output}")
    return proc.returncode


def cmd_test(args):
    kernels = select([args.file])
    if len(kernels) != 1:
        sys.exit(f"test takes exactly one file; {args.file!r} matches {len(kernels)}")
    candidate = "recommended" if args.recommended else (args.cubin or "default")
    sys.exit(run_test(kernels[0], candidate, args.workloads, args.rounds, args.quick, args.validate_only))


# 调优过程中在终端显示的里程碑；完整日志写入 build/<file>/tune-<time>.log。
MILESTONES = ("baseline cubin", "self-check", "adopted", "warm start", "search:", "refine:", "simplify",
              "confirm ", "RECOMMEND", "no configuration", "infeasible", "compile_failed", "Error",
              "Traceback", "GPU busy")


def tune_one(k, args):
    """调优一个文件（已有当前版本的结果则直接复用，除非 --retune），然后打印推荐与计时。"""
    rec = recommendation(k)
    revalidate = args.revalidate or bool(rec and rec["current"] and not rec["evaluator_current"] and not args.retune)
    if rec and rec["current"] and not (args.retune or revalidate):
        print(f"{k.stem}: already tuned ({rec['status']}); showing the stored result. Use --retune to search again.")
    else:
        if revalidate:
            print(f"{k.stem}: re-confirming the stored result under the current evaluator "
                  "(no new exploration; compiles are cached).")
        raw = build.build_baseline(k.stem)["raw_bitcode"]
        agent = [str(AGENTCTL), "--project", str(PROJECT)]
        subprocess.run(agent + ["register", k.stem, "--input", str(raw)], check=True, stdout=subprocess.DEVNULL)
        cmd = agent + ["tune", k.stem, "--trials", str(0 if revalidate else args.trials), "--minutes",
                       str(args.minutes), "--workers", str(args.workers)]
        cmd += (["--no-refine"] if revalidate else []) + (["--force"] if args.retune or revalidate else [])
        log = build.folder(k) / f"tune-{time.strftime('%Y%m%d-%H%M%S')}.log"
        print(f"tuning {k.stem}: up to {args.trials} new configurations / {args.minutes:g} min "
              f"(milestones below; full log: {log})", flush=True)
        start, tail = time.monotonic(), []
        with open(log, "w") as f, subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                                   text=True) as proc:
            for line in proc.stdout:
                f.write(line)
                tail = (tail + [line.rstrip()])[-20:]
                if any(m in line for m in MILESTONES):
                    message = line.split("] ", 1)[-1].rstrip()
                    print(f"  {line[11:19]} {message}" if line[:4].isdigit() else f"  {message}", flush=True)
        print(f"tuning finished in {(time.monotonic() - start) / 60:.1f} min")
        rec = recommendation(k)
        if proc.returncode or rec is None or not rec["current"]:
            print("\n".join(tail))
            print(f"{k.stem}: tuning did not produce a recommendation; see {log}")
            return 1
    print()
    if rec["status"] in ("validated", "accepted"):
        # 推荐的加速比在 extended 形状上确认，这里用同一组形状重新计时，数字可直接比较。
        return run_test(k, "recommended", workloads="extended", rounds=args.rounds)
    print(f"{k.stem}: {rec['status']}: no configuration passed the confirmation gate; keep the compiler defaults.")
    print(f"  full report: {rec['report']}")
    return 0


def cmd_tune(args):
    codes = [tune_one(k, args) for k in select(args.file)]
    sys.exit(max(codes, default=0))


def main():
    toolchain.check()  # 项目固定使用 LLVM 19.1.3
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list", help="show kernel files and their status")
    p.add_argument("--file", nargs="*", help="file names or patterns")
    p.set_defaults(fn=cmd_list)
    p = sub.add_parser("build", help="build raw IR, default cubin and baseline extension")
    p.add_argument("--file", nargs="+", required=True)
    p.add_argument("-j", "--jobs", type=int, default=4)
    p.set_defaults(fn=cmd_build)
    p = sub.add_parser("test", help="validate and time ONE kernel file")
    p.add_argument("--file", required=True)
    which = p.add_mutually_exclusive_group()
    which.add_argument("--recommended", action="store_true",
                       help="candidate = this file's tuning recommendation (from fa.py tune)")
    which.add_argument("--cubin", help="candidate = this cubin (default: the default build, i.e. a self-check)")
    p.add_argument("--workloads", default="default", choices=["default", "extended"])
    p.add_argument("--rounds", type=int, default=11)
    p.add_argument("--quick", action="store_true")
    p.add_argument("--validate-only", action="store_true")
    p.set_defaults(fn=cmd_test)
    p = sub.add_parser("tune", help="tune a file, then print its recommendation and timing table")
    p.add_argument("--file", nargs="+", required=True)
    p.add_argument("--trials", type=int, default=16, help="new configurations to explore")
    p.add_argument("--minutes", type=float, default=30)
    p.add_argument("--workers", type=int, default=4, help="parallel compilations")
    p.add_argument("--rounds", type=int, default=11, help="timing rounds for the final comparison")
    p.add_argument("--retune", action="store_true", help="search again even if a current result exists")
    p.add_argument("--revalidate", action="store_true",
                   help="re-confirm the stored result under the current evaluator without exploring")
    p.set_defaults(fn=cmd_tune)
    args = parser.parse_args()
    try:
        args.fn(args)
    except (ValueError, build.BuildError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
