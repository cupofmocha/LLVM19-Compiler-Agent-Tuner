"""项目统一的 LLVM 工具链：固定为 LLVM 19.1.3（官方发布版，解压在 fa-option-agent/toolchain/llvm-19.1.3）。

所有 LLVM 工具（clang++、opt、llc、llvm-cxxfilt）都从这里取，版本不符时拒绝运行。
环境变量 FA_LLVM_ROOT 可以指向同一版本的其他安装位置（版本仍然检查）。
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

VERSION = "19.1.3"
ROOT = Path(os.environ.get("FA_LLVM_ROOT") or Path(__file__).resolve().parent.parent / "toolchain" / f"llvm-{VERSION}")
BIN = ROOT / "bin"
_checked = []


def check():
    """确认 clang++、opt、llc 都是 LLVM 19.1.3；否则退出并说明原因（每个进程只检查一次）。"""
    if _checked:
        return
    for tool in ("clang++", "opt", "llc", "llvm-cxxfilt"):
        path = BIN / tool
        try:
            out = subprocess.run([str(path), "--version"], capture_output=True, text=True).stdout
        except OSError:
            raise SystemExit(f"LLVM {VERSION} is required but {path} was not found "
                             f"(unpack the official release into {ROOT} or set FA_LLVM_ROOT)")
        m = re.search(r"version (\d+\.\d+\.\d+)", out)
        if tool != "llvm-cxxfilt" and (not m or m.group(1) != VERSION):
            raise SystemExit(f"{path} is LLVM {m.group(1) if m else 'unknown'}; this project requires LLVM {VERSION}")
    _checked.append(True)
