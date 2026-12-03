"""agentctl：调优智能体命令行。"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .spec import Project
from .store import KB, register

HOME = Path(__file__).resolve().parent.parent


def _when(ts):
    return time.strftime("%m-%d %H:%M", time.localtime(ts)) if ts else "-"


def _target(kb, kernel, fingerprint=None):
    if fingerprint:
        rows = [t for t in kb.targets(kernel) if t["fingerprint"].startswith(fingerprint)]
        target = rows[0] if rows else None
    else:
        target = kb.latest_target(kernel)
    if not target:
        sys.exit(f"no registered target for {kernel}; run: agentctl register {kernel} --input <bitcode>")
    return target


def _speed(rec):
    gate = ((rec or {}).get("evidence") or {}).get("chosen", {}).get("gate", {})
    return f"{gate['geomean']:.3f}x" if gate.get("geomean") else "-"


def cmd_status(project, kb, args):
    print(f"Project {project.name}  ({project.path})")
    print(f"State   {project.state}  apply_mode={project.policy['apply_mode']}\n")
    targets = kb.targets()
    w = max([len(t["kernel"]) for t in targets] + [6])
    print(f"{'kernel':<{w}} {'version':<9} {'input':<9} {'target':<8} {'rec':<10} {'speedup':<8} "
          f"{'seen':<12} flags")
    for t in targets:
        rec = kb.get_recommendation(t["fingerprint"])
        flags = " ".join(f for fs in (rec or {}).get("flags", {}).values() for f in fs) if rec else ""
        print(f"{t['kernel']:<{w}} {t['fingerprint'][:8]:<9} {t['input_sha'][:8]:<9} {t['status']:<8} "
              f"{(rec or {}).get('status', '-'):<10} {_speed(rec):<8} {_when(t['last_seen']):<12} {flags}")
    obs = kb.observations(args.recent)
    if obs:
        print("\nRecent build activity (shims):")
        for o in reversed(obs):
            print(f"  {_when(o['time'])} {o['tool']:<6} {o['action']:<8} {o['detail']}")


def cmd_register(project, kb, args):
    fp, new = register(project, kb, args.kernel, args.input, f"manual:{os.path.abspath(args.input)}")
    if args.requeue:
        kb.set_target(fp, status="queued")
    print(f"{'registered' if new else 'already known'}: {args.kernel} version {fp[:12]} "
          f"(status {kb.get_target(fp)['status']})")


def cmd_import(project, kb, args):
    from .history import import_runs
    counts = import_runs(project, kb, args.runs or project.root / "compiler-options" / "runs")
    print(f"imported {counts['trials']} trials from {counts['runs']} runs "
          f"({counts['representable']} representable in the current search space); "
          f"skipped runs: {', '.join(counts['skipped_runs']) or 'none'}")


def _check_gpu(project, args):
    from .evaluation import gpu_busy
    if project.policy["require_idle_gpu"] and not args.ignore_busy:
        busy = gpu_busy(project)
        if busy:
            sys.exit(f"GPU busy ({busy}); retry later or pass --ignore-busy")


def cmd_tune(project, kb, args):
    from .tuner import Tuner
    target = _target(kb, args.kernel, args.fingerprint)
    rec = kb.get_recommendation(target["fingerprint"])
    if rec and rec["status"] == "accepted" and not args.force:
        sys.exit(f"{args.kernel} {target['fingerprint'][:8]} already has an accepted recommendation; "
                 "use --force to re-tune")
    _check_gpu(project, args)
    rec = Tuner(project, kb, target["fingerprint"], workers=args.workers, seed=args.seed).run(
        trials=args.trials, minutes=args.minutes, refine=not args.no_refine)
    print(f"\n{rec['status']}: {rec['report']}")


def invalidate(project, kb):
    """工具链或评测器变化 → 推荐失效，目标重新排队（工具链变化会产生新的目标指纹）。"""
    toolchain_fp, evaluator_fp = project.toolchain_fingerprint(), project.evaluator_fingerprint()
    for rec in kb.recommendations():
        if rec["status"] not in ("validated", "accepted"):
            continue
        reason = ("toolchain changed" if rec["toolchain_fp"] != toolchain_fp else
                  "evaluator changed" if rec["evaluator_fp"] != evaluator_fp else None)
        if not reason:
            continue
        kb.set_recommendation_status(rec["fingerprint"], "stale", reason)
        target = kb.get_target(rec["fingerprint"])
        if reason == "evaluator changed":
            kb.set_target(rec["fingerprint"], status="queued")
        elif target and kb.blob_path(target["input_sha"]).exists():
            register(project, kb, target["kernel"], kb.blob_path(target["input_sha"]), "revalidate:toolchain")
        print(f"{rec['kernel']} {rec['fingerprint'][:8]}: {reason}; queued for re-validation", flush=True)


def cmd_daemon(project, kb, args):
    from .evaluation import gpu_busy
    from .tuner import Tuner, log
    for t in kb.targets(status="tuning"):  # 上次被中断的任务
        kb.set_target(t["fingerprint"], status="queued")
    log(project, f"daemon started (interval {args.interval}s, budget {args.trials} configs / {args.minutes} min)")
    while True:
        invalidate(project, kb)
        queued = sorted(kb.targets(status="queued"), key=lambda t: t["last_seen"])
        busy = gpu_busy(project) if queued and project.policy["require_idle_gpu"] else None
        if queued and not busy:
            target = queued[0]
            try:
                Tuner(project, kb, target["fingerprint"], workers=args.workers).run(
                    trials=args.trials, minutes=args.minutes)
            except KeyboardInterrupt:
                raise
            except Exception as exc:
                log(project, f"tuning {target['kernel']} failed: {exc!r}")
            continue
        if busy:
            log(project, f"{len(queued)} queued; waiting for idle GPU ({busy})")
        if args.once:
            return
        time.sleep(args.interval)


def cmd_show(project, kb, args):
    target = _target(kb, args.kernel, args.fingerprint)
    rec = kb.get_recommendation(target["fingerprint"])
    if not rec:
        sys.exit(f"{args.kernel} {target['fingerprint'][:8]}: no recommendation yet (target {target['status']})")
    print(Path(rec["report"]).read_text())


def cmd_report(project, kb, args):
    """不编译、不运行 GPU：用知识库中已保存的结果重新生成推荐报告。"""
    from .report import write_recommendation
    from .tuner import trial_summaries
    for rec in kb.recommendations(args.kernel):
        target = kb.get_target(rec["fingerprint"]) or {}
        ev = rec["evidence"]
        ev.setdefault("trials", trial_summaries(kb.trials(rec["fingerprint"], ev["search_profile"])))
        ev.setdefault("input_sha", target.get("input_sha"))
        ev.setdefault("search", {"sampler": "Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, "
                                            "then grid refinement of cheap-stage knobs",
                                 "seed": 0, "optuna": __import__("optuna").__version__})  # 早期运行均为默认 seed
        print(write_recommendation(project, rec))
        kb.put_recommendation(rec)


def cmd_fingerprints(project, kb, args):
    """当前工具链与评测器指纹（供 fa.py 等外部工具判断推荐是否仍然有效）。"""
    print(json.dumps({"toolchain": project.toolchain_fingerprint(), "evaluator": project.evaluator_fingerprint()}))


def cmd_accept(project, kb, args):
    target = _target(kb, args.kernel, args.fingerprint)
    rec = kb.get_recommendation(target["fingerprint"])
    if not rec or rec["status"] != "validated":
        sys.exit(f"nothing to accept (recommendation status: {(rec or {}).get('status', 'none')})")
    kb.set_recommendation_status(rec["fingerprint"], "accepted", args.note or "accepted by user")
    flags = "; ".join(f"{s}: {' '.join(f)}" for s, f in rec["flags"].items() if f)
    print(f"accepted {args.kernel} {rec['fingerprint'][:8]}: {flags}\n"
          "Shims will apply these flags only to bit-identical inputs with the validated command line.")


def cmd_reject(project, kb, args):
    target = _target(kb, args.kernel, args.fingerprint)
    rec = kb.get_recommendation(target["fingerprint"])
    if not rec or rec["status"] not in ("validated", "accepted"):
        sys.exit(f"nothing to reject (recommendation status: {(rec or {}).get('status', 'none')})")
    kb.set_recommendation_status(rec["fingerprint"], "rejected", args.note or "rejected by user")
    print(f"rejected {args.kernel} {rec['fingerprint'][:8]}; builds use compiler defaults")


SHIM = """#!/usr/bin/env bash
# tuning-agent shim for {tool} (generated by `agentctl install-shims`). TUNING_AGENT=off bypasses it.
REAL={real}
PY={python}
if [ "${{TUNING_AGENT:-}}" = off ] || [ ! -x "$PY" ]; then exec "$REAL" "$@"; fi
export TUNING_AGENT_REAL="$REAL" TUNING_AGENT_PROJECT={project}
PYTHONPATH={home}${{PYTHONPATH:+:$PYTHONPATH}} exec "$PY" -m agent.shim {tool} "$@"
"""


def cmd_install_shims(project, kb, args):
    folder = Path(args.dir).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    for tool in sorted({s.tool for s in project.stages}):
        path = folder / tool
        path.write_text(SHIM.format(tool=tool, real=shlex.quote(project.toolchain[tool]),
                                    python=shlex.quote(sys.executable), project=shlex.quote(str(project.path)),
                                    home=shlex.quote(str(HOME))))
        path.chmod(0o755)
        print(f"{path} -> {project.toolchain[tool]}")
    print(f"\nRoute builds through the shims, e.g.  PATH={folder}:$PATH  (tools called by name) or set the "
          f"build's tool directory variable to {folder}.")


def cmd_doctor(project, kb, args):
    ok = True

    def check(cond, label, detail=""):
        nonlocal ok
        ok &= bool(cond)
        print(f"[{'ok' if cond else 'FAIL'}] {label}{(': ' + detail) if detail else ''}")

    for name, tool in project.toolchain.items():
        check(os.access(tool, os.X_OK), f"tool {name}", tool)
    versions = project.tool_versions()
    print("      toolchain fingerprint " + project.toolchain_fingerprint(versions)[:16])
    check(shutil.which(project.evaluator.get("python", "python3")), "evaluator python", project.evaluator.get("python"))
    for rel in project.evaluator.get("fingerprint_files", []):
        check(project.resolve(rel).exists(), f"evaluator file {rel}")
    for k, knob in project.knobs.items():
        check(knob.values, f"knob {k}", f"{knob.stage} {knob.flag} {knob.values}")
    from .evaluation import gpu_busy
    busy = gpu_busy(project)
    print(f"[{'ok' if not busy else 'busy'}] GPU {project.evaluator.get('gpu_index', 0)}{': ' + busy if busy else ' idle'}")
    try:
        out = subprocess.run(["nvidia-smi", "-i", str(project.evaluator.get("gpu_index", 0)),
                              "--query-gpu=name,clocks.sm,temperature.gpu", "--format=csv,noheader"],
                             capture_output=True, text=True, timeout=15).stdout.strip()
        print("      " + out)
    except Exception:
        pass
    mismatches = [o for o in kb.observations(200) if "differs from the validated pipeline" in (o["detail"] or "")]
    check(not mismatches, "build command lines match the tuning pipeline",
          f"{len(mismatches)} recent mismatches" if mismatches else "")
    sys.exit(0 if ok else 1)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="agentctl", description="Non-intrusive compiler-option tuning agent")
    parser.add_argument("--project", help="project file (default: autotuner/project-fa.yaml, or $TUNING_AGENT_PROJECT)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_text):
        p = sub.add_parser(name, help=help_text)
        p.set_defaults(fn=fn)
        return p

    def kernel_args(p):
        p.add_argument("kernel")
        p.add_argument("--fingerprint", help="version prefix (default: most recently seen)")

    def budget_args(p, trials, minutes):
        p.add_argument("--trials", type=int, default=trials, help="new configurations to explore after warm start")
        p.add_argument("--minutes", type=float, default=minutes)
        p.add_argument("--workers", type=int, default=4, help="parallel compilations (GPU use is serialized)")

    p = add("status", cmd_status, "targets, recommendations and recent build activity")
    p.add_argument("--recent", type=int, default=8)
    p = add("register", cmd_register, "register a kernel input (bitcode) as a tuning target")
    p.add_argument("kernel")
    p.add_argument("--input", required=True)
    p.add_argument("--requeue", action="store_true")
    p = add("import-history", cmd_import, "import earlier Optuna runs as priors (read-only)")
    p.add_argument("--runs", help="default: <project root>/compiler-options/runs")
    p = add("tune", cmd_tune, "tune one kernel version now")
    kernel_args(p)
    budget_args(p, 24, 60)
    p.add_argument("--no-refine", action="store_true", help="skip cheap-stage grid refinement and polish")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--force", action="store_true")
    p.add_argument("--ignore-busy", action="store_true")
    p = add("daemon", cmd_daemon, "tune queued kernel versions whenever the GPU is idle")
    budget_args(p, 16, 30)
    p.add_argument("--interval", type=int, default=300)
    p.add_argument("--once", action="store_true", help="process the queue once and exit (cron/CI)")
    p = add("report", cmd_report, "regenerate recommendation reports from saved results (no GPU)")
    p.add_argument("kernel", nargs="?")
    p = add("show", cmd_show, "print the recommendation report")
    kernel_args(p)
    for name, fn, text in (("accept", cmd_accept, "apply a validated recommendation in builds"),
                           ("reject", cmd_reject, "stop recommending/applying")):
        p = add(name, fn, text)
        kernel_args(p)
        p.add_argument("--note")
    p = add("install-shims", cmd_install_shims, "generate transparent tool wrappers")
    p.add_argument("--dir", default=str(HOME / "shims"))
    add("doctor", cmd_doctor, "check toolchain, evaluator, GPU and build integration")
    add("fingerprints", cmd_fingerprints, "print current toolchain and evaluator fingerprints as JSON")

    args = parser.parse_args(argv)
    project = Project(args.project)
    kb = KB(project.state)
    args.fn(project, kb, args)
