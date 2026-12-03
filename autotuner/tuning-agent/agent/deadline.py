"""可选的全局截止时间；超时时一并结束 evaluator 的 CUDA 子进程。"""
from __future__ import annotations

import os
import signal
import subprocess
import time


class BudgetExpired(RuntimeError):
    pass


def remaining(deadline):
    value = deadline - time.monotonic()
    if value <= 0:
        raise BudgetExpired("global time budget exhausted")
    return value


def run_bounded(command, *, timeout, deadline, **kwargs):
    """启动独立进程组，防止只结束父进程却留下 GPU worker。"""
    limit = min(timeout, remaining(deadline))
    capture = kwargs.pop("capture_output", False)
    if capture:
        kwargs.update(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    with subprocess.Popen(command, start_new_session=True, **kwargs) as process:
        try:
            stdout, stderr = process.communicate(timeout=limit)
        except BaseException as exc:
            try:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=.2)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                pass
            # The parent can exit before its children; always address the group.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.communicate()
            if isinstance(exc, subprocess.TimeoutExpired) and time.monotonic() >= deadline:
                raise BudgetExpired("global time budget exhausted") from None
            raise
        return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
