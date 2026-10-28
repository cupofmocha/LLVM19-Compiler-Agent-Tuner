"""单文件构建：编译参数与 build.sh 逐字相同；宿主侧链接为“只含被测文件”的 FA 扩展。

  raw_bitcode(k)            clang --cuda-device-only -O3 -disable-llvm-passes  → build/<stem>/<stem>.raw.bc
  default_cubin(k)          opt default<O3> → verify → llc → ptxas（与 build.sh 相同） → build/<stem>/default.cubin
  extension(k, cubin, mod)  fatbinary → 宿主编译（嵌入该 cubin）+ 47 个桩函数 + flash_api.cpp → <mod>.so

- 编译在仓库根目录下、使用与 build.sh 相同的相对路径（路径会经 __FILE__ 进入二进制）。
- 依赖文件（-MD）记录头文件：FA 源码改动后自动重建，调优智能体随之看到新的 IR 版本。
- 扩展用系统工具链（GCC 13 的 libstdc++）构建；Conda 的 libstdc++ 太旧，因此加载扩展的进程
  需要 RUNTIME_ENV（预加载系统 libstdc++，向后兼容 torch）。评测器只对自己的 worker 进程设置它。
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
import uuid
from pathlib import Path

from kernels import HERE, REPO, parse, stub_source
from toolchain import BIN as LLVM, VERSION as LLVM_VERSION, check as check_llvm

TORCH_PYTHON = "/data1/miniconda3/bin/python3"
RUNTIME_ENV = {"LD_PRELOAD": "/usr/lib/x86_64-linux-gnu/libstdc++.so.6"}
# soname libcudart.so.12：运行时复用 torch 已加载的 CUDA 12 运行时。
CUDART = "/usr/lib/x86_64-linux-gnu/libcudart.so.12"
BUILD = HERE / "build" / f"llvm-{LLVM_VERSION}"  # 每个 LLVM 版本各自的构建输出
DISABLE = ["-DFLASHATTENTION_DISABLE_DROPOUT", "-DFLASHATTENTION_DISABLE_ALIBI",
           "-DFLASHATTENTION_DISABLE_LOCAL", "-DFLASHATTENTION_DISABLE_UNEVEN_K"]
# nvcc（用户默认的编译器）：FA setup.py 中的 nvcc 参数；目标与 -D 宏与 clang 流程相同（sm_86、DISABLE）。
# --use_fast_math（FTZ、近似超越函数、近似除法/开方）：LLVM 流程默认使用相同的数值设置（discovery.yaml 的
# frontend_flags，搜索可尝试 llc --nvptx-prec-divf32/sqrtf32），比较的才是同一数值语义下的编译器。
# 实验（LLVM 19.1.3，LLVM19_kernel_results/RESULTS.md）：bwd_hdim64 的 tuned/nvcc 从 0.928 提高到 0.954，
# fwd 内核变化 ≤ 0.5%，误差与 nvcc 相同；只加大搜索预算（llvm19-agent-tuned-large）仍为 0.928，
# 即提升来自数值设置而不是搜索预算。
NVCC_FLAGS = ["-O3", "-std=c++17", "-U__CUDA_NO_HALF_OPERATORS__", "-U__CUDA_NO_HALF_CONVERSIONS__",
              "-U__CUDA_NO_HALF2_OPERATORS__", "-U__CUDA_NO_BFLOAT16_CONVERSIONS__",
              "--expt-relaxed-constexpr", "--expt-extended-lambda", "--use_fast_math"]
# CUDA 12.0 的 nvcc 只支持到 GCC 12（系统默认是 GCC 13）
NVCC_HOST = os.environ.get("NVCC_CCBIN", "g++-12")
# 同一进程内同时加载基线与候选扩展，两者需要不同的 Python 模块名（PyInit_<name>）。
MODULES = ("fa_base", "fa_cand")


class BuildError(RuntimeError):
    pass


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def runtime_env():
    env = dict(os.environ)
    env["LD_PRELOAD"] = " ".join(filter(None, [RUNTIME_ENV["LD_PRELOAD"], env.get("LD_PRELOAD")]))
    return env


def _run(cmd, log, cwd=None):
    if str(cmd[0]).startswith(str(LLVM)):
        check_llvm()  # 项目固定使用 LLVM 19.1.3
    log.parent.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    with open(log, "w") as f:
        f.write(json.dumps([str(c) for c in cmd]) + "\n")
        f.flush()
        proc = subprocess.run([str(c) for c in cmd], stdout=f, stderr=subprocess.STDOUT, cwd=cwd)
    if proc.returncode:
        errors = [line for line in log.read_text().splitlines() if "error" in line.lower()]
        raise BuildError(f"{Path(str(cmd[0])).name} failed (log: {log}): " + " | ".join(errors[:3])[:800])
    return time.perf_counter() - start


def _tmp(path):
    return path.with_name(f".{uuid.uuid4().hex[:8]}.{path.name}")


def _stale(target, depfile=None, inputs=()):
    """目标不存在，或任一输入/依赖头文件比它新。"""
    if not target.exists():
        return True
    mtime = target.stat().st_mtime
    deps = [Path(p) for p in inputs]
    if depfile is not None:
        if not depfile.exists():
            return True
        text = depfile.read_text().replace("\\\n", " ")
        deps += [Path(REPO, p) for p in text.split(":", 1)[1].split()]
    return any(not d.exists() or d.stat().st_mtime > mtime for d in deps)


def torch_flags():
    """torch 的头文件路径、ABI、pybind11 ABI 标志与库目录（缓存到 build/torch-flags.json）。"""
    cache = BUILD / "torch-flags.json"
    if cache.exists():
        return json.loads(cache.read_text())
    code = (
        "import json, sysconfig, torch\n"
        "from torch.utils import cpp_extension as ce\n"
        "print(json.dumps({\n"
        " 'includes': ['-I' + p for p in ce.include_paths()] + ['-I' + sysconfig.get_paths()['include']],\n"
        " 'abi': '-D_GLIBCXX_USE_CXX11_ABI=%d' % int(torch._C._GLIBCXX_USE_CXX11_ABI),\n"
        " 'pybind': [f.replace(chr(92) + chr(34), chr(34)) for f in ce._get_pybind11_abi_build_flags()],\n"
        " 'lib': ce.TORCH_LIB_PATH, 'torch': torch.__version__}))\n")
    flags = json.loads(subprocess.check_output([TORCH_PYTHON, "-c", code], text=True))
    BUILD.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(flags, indent=2))
    return flags


def common():
    """与 build.sh 的 COMMON 完全一致（顺序与相对路径相同）。"""
    t = torch_flags()
    return ["--cuda-path=/usr/lib/cuda", "--cuda-gpu-arch=sm_86", "-std=c++17", *t["includes"], t["abi"],
            "-Icsrc/cutlass/include", "-Icsrc/flash_attn", "-Icsrc/flash_attn/src", *DISABLE]


def folder(k):
    return BUILD / k.stem


def raw_bitcode(k, extra=()):
    """extra：额外的前端参数（例如 -fgpu-flush-denormals-to-zero）；不同的参数组合各存一份原始 IR。"""
    tag = "-" + hashlib.sha256(" ".join(extra).encode()).hexdigest()[:8] if extra else ""
    out = folder(k) / f"{k.stem}{tag}.raw.bc"
    dep = folder(k) / f"device{tag}.d"
    if _stale(out, dep):
        tmp = _tmp(out)
        _run([LLVM / "clang++", *common(), *extra, "--cuda-device-only", "-O3", "-Xclang", "-disable-llvm-passes",
              "-emit-llvm", "-MD", "-MF", dep, "-c", f"csrc/flash_attn/src/{k.stem}.cu", "-o", tmp],
             folder(k) / f"device{tag}.log", cwd=REPO)
        os.replace(tmp, out)
    return out


def default_cubin(k):
    """默认编译选项（与 build.sh 相同），作为基线。"""
    raw = raw_bitcode(k)
    out = folder(k) / "default.cubin"
    if _stale(out, inputs=[raw]):
        f = folder(k)
        _run([LLVM / "opt", "-passes=default<O3>", raw, "-o", f / "default.opt.bc"], f / "opt.log")
        _run([LLVM / "opt", "-passes=verify", "-disable-output", f / "default.opt.bc"], f / "verify.log")
        _run([LLVM / "llc", "-O3", "-march=nvptx64", "-mcpu=sm_86", "-mattr=+ptx80",
              f / "default.opt.bc", "-o", f / "default.ptx"], f / "llc.log")
        tmp = _tmp(out)
        _run(["ptxas", "-arch=sm_86", "-O3", "-v", f / "default.ptx", "-o", tmp], f / "ptxas.log")
        os.replace(tmp, out)
    return out


def nvcc_cubin(k):
    """nvcc 编译同一个内核文件（只编译，不调优），用于与 clang 流程比较。返回 (cubin, 编译秒数)。"""
    out, dep, seconds = folder(k) / "nvcc.cubin", folder(k) / "nvcc.d", folder(k) / "nvcc.seconds"
    if _stale(out, dep) or not seconds.exists():
        t = torch_flags()
        tmp = _tmp(out)
        start = time.time()
        _run(["nvcc", "-ccbin", NVCC_HOST, "-cubin", "-arch=sm_86", *NVCC_FLAGS, *t["includes"], t["abi"],
              "-Icsrc/cutlass/include", "-Icsrc/flash_attn", "-Icsrc/flash_attn/src", *DISABLE,
              "-MD", "-MF", dep, f"csrc/flash_attn/src/{k.stem}.cu", "-o", tmp], folder(k) / "nvcc.log", cwd=REPO)
        os.replace(tmp, out)
        seconds.write_text(f"{time.time() - start:.1f}\n")
    return out, float(seconds.read_text())


def host_object(k, cubin):
    """宿主编译该文件并嵌入给定 cubin（同 build.sh 的 -fcuda-include-gpubinary）。按 cubin 哈希缓存。"""
    key = sha256(cubin)[:16]
    d = folder(k) / "host"
    out, dep, fatbin = d / f"{key}.o", d / f"{key}.d", d / f"{key}.fatbin"
    if _stale(out, dep, inputs=[cubin]):
        _run(["fatbinary", "--64", f"--create={fatbin}", f"--image=profile=sm_86,file={cubin}"], d / f"{key}.fatbin.log")
        tmp = _tmp(out)
        _run([LLVM / "clang++", *common(), "--cuda-host-only", "-O3", "-fPIC",
              "-Xclang", "-fcuda-include-gpubinary", "-Xclang", fatbin, "-MD", "-MF", dep,
              "-c", f"csrc/flash_attn/src/{k.stem}.cu", "-o", tmp], d / f"{key}.log", cwd=REPO)
        os.replace(tmp, out)
    return out


def stubs_object(k):
    src, out, dep = folder(k) / "stubs.cu", folder(k) / "stubs.o", folder(k) / "stubs.d"
    text = stub_source(k)
    if not src.exists() or src.read_text() != text:
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_text(text)
    if _stale(out, dep, inputs=[src]):
        tmp = _tmp(out)
        _run([LLVM / "clang++", *common(), "--cuda-host-only", "-O3", "-fPIC", "-MD", "-MF", dep,
              "-c", src, "-o", tmp], folder(k) / "stubs.log", cwd=REPO)
        os.replace(tmp, out)
    return out


def api_object(module):
    """flash_api.cpp（FA 的 Python 绑定），按模块名各编译一次，所有内核文件共用。"""
    d = BUILD / "api"
    out, dep = d / f"flash_api_{module}.o", d / f"flash_api_{module}.d"
    if _stale(out, dep):
        t = torch_flags()
        tmp = _tmp(out)
        _run([LLVM / "clang++", "-x", "c++", "-std=c++17", "-O3", "-fPIC", *t["includes"], t["abi"],
              *t["pybind"], "-DTORCH_API_INCLUDE_EXTENSION_H", f"-DTORCH_EXTENSION_NAME={module}",
              "-Icsrc/cutlass/include", "-Icsrc/flash_attn", "-Icsrc/flash_attn/src", *DISABLE,
              "-MD", "-MF", dep, "-c", "csrc/flash_attn/flash_api.cpp", "-o", tmp], d / f"{module}.log", cwd=REPO)
        os.replace(tmp, out)
    return out


def extension(k, cubin, module):
    """链接 FA 扩展：flash_api + 被测文件（嵌入 cubin）+ 其余 47 个入口的桩函数。"""
    if module not in MODULES:
        raise ValueError(module)
    parts = [api_object(module), host_object(k, cubin), stubs_object(k)]
    out = folder(k) / "ext" / sha256(cubin)[:16] / f"{module}.so"
    if _stale(out, inputs=parts):
        lib = torch_flags()["lib"]
        tmp = _tmp(out)
        _run([LLVM / "clang++", "-shared", *parts, "-o", tmp, f"-L{lib}", "-lc10", "-ltorch", "-ltorch_cpu",
              "-ltorch_python", "-lc10_cuda", "-ltorch_cuda", CUDART, f"-Wl,-rpath,{lib}", "-Wl,-Bsymbolic"],
             out.parent / f"{module}.link.log")
        os.replace(tmp, out)
    return out


def build_baseline(name):
    """fa.py build：原始 IR、默认 cubin 与基线扩展。"""
    k = parse(name)
    raw = raw_bitcode(k)
    cubin = default_cubin(k)
    return {"raw_bitcode": raw, "default_cubin": cubin, "extension": extension(k, cubin, "fa_base")}
