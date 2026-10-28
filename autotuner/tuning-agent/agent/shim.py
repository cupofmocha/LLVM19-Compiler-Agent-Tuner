"""透明构建 shim：替代构建中的 opt/llc/ptxas 调用（通过 PATH 或工具目录变量接入）。

- 观察：记录每次调用；入口阶段输入匹配内核规则时自动登记为调优目标
  （源码改动 → 新的 IR 指纹 → 进入队列，守护进程空闲时处理）。
- 应用：只有 (阶段, 输入内容哈希, 命令签名, 工具链指纹) 与已接受的推荐完全一致时才追加 flag，
  完成后校验输出哈希与验证过的产物逐位一致；不一致则把推荐标记为 stale 并告警。
- 提示：存在已验证但未接受的推荐时，在入口阶段打印一行提示，不改变构建。
- 失败开放：shim 内部任何异常都退回原命令；TUNING_AGENT=off 完全绕过。
"""
from __future__ import annotations

import os
import subprocess
import sys
import time

from .spec import Project, sha256_file


def say(message):
    print(f"[tuning-agent] {message}", file=sys.stderr, flush=True)


class Plan:
    def __init__(self, args, action, detail, kernel=None, input_sha=None,
                 expected=None, output=None, rec=None):
        self.args, self.action, self.detail = args, action, detail
        self.kernel, self.input_sha = kernel, input_sha
        self.expected, self.output, self.rec = expected, output, rec


def plan(project, kb, tool, args):
    from .store import register

    entry = project.stages[0]
    for stage in project.stages_for_tool(tool):
        signature, input_path, output_path = project.argv_signature(stage, args)
        if input_path is None:
            continue
        input_sha = sha256_file(input_path)
        kernel = project.match_kernel(input_path) if stage is entry else None
        if kernel:
            fp, new = register(project, kb, kernel, input_path, f"observed:{os.path.abspath(input_path)}")
            if new:
                kb.observe(tool, args, input_sha, kernel, "queued", f"new kernel version {fp[:12]}")
        matches = kb.rules_for(stage.name, input_sha)
        if not matches:
            if kernel and any(r["status"] == "accepted" for r in kb.recommendations(kernel)):
                say(f"{kernel} changed since its tuned flags were validated; building with compiler "
                    "defaults until the agent re-validates this version (queued).")
            return Plan(args, "observe", "no validated configuration for this input", kernel, input_sha)
        rec, rule = matches[0]
        if signature != project.template_signature(stage):
            return Plan(args, "pass", "command line differs from the validated pipeline", rec["kernel"], input_sha)
        user = project.user_knob_flags(stage, args)
        if user:
            return Plan(args, "pass", f"user-specified flags take precedence: {' '.join(user)}",
                        rec["kernel"], input_sha)
        if project.toolchain_fingerprint() != rec["toolchain_fp"]:
            kb.set_recommendation_status(rec["fingerprint"], "stale", "toolchain changed (detected by shim)")
            return Plan(args, "pass", "toolchain changed; recommendation marked stale", rec["kernel"], input_sha)
        if rec["status"] == "accepted":
            added = " ".join(rule["flags"]) or "(no flags at this stage)"
            return Plan(args + rule["flags"], "apply", f"{rec['kernel']}: {added}", rec["kernel"], input_sha,
                        expected=rule["output_sha"], output=output_path, rec=rec)
        if stage is entry:
            speed = ((rec["evidence"] or {}).get("chosen") or {}).get("gate", {}).get("geomean")
            say(f"{rec['kernel']}: a validated configuration is available"
                + (f" ({speed:.3f}x confirmed)" if speed else "")
                + f". Review: agentctl show {rec['kernel']}  Apply: agentctl accept {rec['kernel']}")
        return Plan(args, "hint", "validated configuration awaiting acceptance", rec["kernel"], input_sha)
    return Plan(args, "pass", "no recognizable input file")


def finish(project, kb, tool, p, rc):
    if p.action == "apply" and rc == 0:
        actual = sha256_file(p.output)
        if actual == p.expected:
            p.detail += "; output verified bit-identical to the validated artifact"
        else:
            p.action = "mismatch"
            p.detail += f"; OUTPUT MISMATCH {actual[:12]} != {p.expected[:12]}"
            kb.set_recommendation_status(p.rec["fingerprint"], "stale", "shim output hash mismatch")
            say(f"{p.rec['kernel']}: {tool} output differs from the validated artifact; the recommendation "
                "was marked stale. Rebuild to fall back to compiler defaults.")
    kb.observe(tool, p.args, p.input_sha, p.kernel, p.action, p.detail)
    with open(project.state / "shim.log", "a") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {tool:<6} {p.action:<8} {p.detail}\n")


def main(argv=None):
    argv = list(sys.argv if argv is None else argv)
    tool, args = argv[1], argv[2:]
    real = os.environ.get("TUNING_AGENT_REAL")
    project = kb = p = None
    try:
        project = Project()
        real = project.toolchain[tool]
        if os.environ.get("TUNING_AGENT", "").lower() not in ("off", "0", "false"):
            from .store import KB
            kb = KB(project.state)
            p = plan(project, kb, tool, args)
    except Exception as exc:  # 失败开放：智能体的问题绝不能破坏构建
        p = None
        try:
            with open(project.state / "shim.log", "a") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {tool:<6} error    {exc!r}\n")
        except Exception:
            pass
    if not real:
        say(f"cannot locate the real {tool}")
        return 127
    rc = subprocess.call([real] + (p.args if p else args))
    if p is not None:
        try:
            finish(project, kb, tool, p, rc)
        except Exception:
            pass
    return rc


if __name__ == "__main__":
    sys.exit(main())
