#!/usr/bin/env python3
"""单个 FA2 内核文件的正确性 + 配对性能评测，通过 FA 自己的扩展接口（fwd / bwd / fwd_kvcache）调用。

  evaluate.py --file flash_bwd_hdim64_fp16_sm80 [--cubin cand.cubin] [--baseline base.cubin] --output r.json

- 构建两个扩展：fa_base（基线 cubin）与 fa_cand（候选 cubin），其余 47 个内核文件为桩函数；
- 正确性（FlashAttention 自身测试的规则）：与 FP32 参考的最大误差 <= 2 x 同精度 PyTorch 的误差 + atol；
  atol = 1e-5（同 test_flash_attn_causal / splitkv / kvcache），反向在放大输入（x3）时梯度用 1e-3
  （同 test_flash_attn_bwd_overflow）；
  前向/split 检查 out 与 LSE，反向检查 dq/dk/dv；并检查输出保护区与输入未被修改；
- 被 FA 分派到其他文件的形状（桩函数抛出 FA_HARNESS_NOT_BUILT）记为 excluded，不参与比较；
- 内核覆盖：列出候选 cubin 中的全部内核，记录验证期间实际运行了哪些（torch.profiler）；
  附加用例（workloads.json 的 extra_validation）触及默认调用不会运行的变体；
- 计时：CUDA graph 中连续调用 FA 接口，交替测量 baseline/candidate，取配对比值中位数；
- 输出 JSON 与 evaluator/evaluate.py 契约一致（status, benchmarks[].median_paired_speedup, validation[]）。
"""
import argparse
import importlib.util
import json
import math
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kernels import NOT_BUILT, entry_kernels, extra_validation, parse, shapes  # noqa: E402

TRIALS = [(0, 1.0), (19, 0.0), (41, 3.0)]  # (seed, 输入幅度)：普通、全零 Q/K、大 logits


class NotBuilt(Exception):
    """该形状被 FA 分派到了另一个内核文件。"""


# ---------------------------------------------------------------------------- 参考实现
def attention(t, q, k, v, causal, upcast):
    """upcast=True：FP32 参考；False：同精度 PyTorch（FA 测试用它确定允许误差）。返回 out[b,s,h,d], lse[b,h,s]。"""
    dtype = q.dtype
    if upcast:
        q, k, v = q.float(), k.float(), v.float()
    qt, kt, vt = (x.transpose(1, 2) for x in (q, k, v))
    scores = (qt @ kt.transpose(-1, -2)) * (q.shape[-1] ** -0.5)
    sq, sk = q.shape[1], k.shape[1]
    if causal:  # FA 对不等长序列的因果遮蔽按右下角对齐
        mask = t.arange(sk, device=q.device)[None, :] <= t.arange(sq, device=q.device)[:, None] + sk - sq
        scores = scores.masked_fill(~mask, float("-inf"))
    lse = scores.float().logsumexp(-1)
    probs = t.softmax(scores.float(), -1).nan_to_num(0.0)
    if not upcast:
        probs = probs.to(dtype)
    out = (probs @ vt).transpose(1, 2)
    return out, t.where(t.isneginf(lse), float("inf"), lse)  # FA 约定：全遮蔽行 LSE=+inf


def tolerance(kernel, amplitude):
    """官方测试的绝对容差：反向 + 放大输入时梯度 1e-3（test_flash_attn_bwd_overflow），否则 1e-5。"""
    return 1e-3 if kernel.family == "bwd" and amplitude > 1 else 1e-5


def compare(name, got, ref, pt, atol):
    err = (got.float() - ref.float()).abs().max().item()
    limit = 2 * (pt.float() - ref.float()).abs().max().item() + atol
    if not err <= limit:  # 同时拒绝 NaN
        raise AssertionError(f"{name}: max error {err:.3e} exceeds {limit:.3e} (2x same-precision PyTorch + {atol:g})")
    return err


def compare_lse(t, lse, ref):
    if not t.equal(t.isinf(lse), t.isinf(ref)):
        raise AssertionError("LSE: fully-masked rows differ")
    finite = t.isfinite(ref)
    t.testing.assert_close(lse[finite], ref[finite], atol=2e-3, rtol=2e-3)
    return (lse[finite] - ref[finite]).abs().max().item() if finite.any() else 0.0


def guarded(t, shape, dtype):
    """输出前后各 256 个保护元素，检测越界写。"""
    n = math.prod(shape)
    storage = t.full((n + 512,), 123.0, device="cuda", dtype=dtype)
    tensor = storage[256:256 + n].view(shape)
    tensor.fill_(float("nan"))
    return tensor, storage


def check_guards(storages):
    for s in storages:
        if not ((s[:256] == 123).all() and (s[-256:] == 123).all()):
            raise AssertionError("output guard region corrupted")


# ---------------------------------------------------------------------------- 一个形状的测试用例
class Case:
    """为一个 (形状, causal, seed, scale, 调用选项) 准备输入、参考结果，以及对各扩展的调用。

    options 用于触及默认调用不会运行的内核变体：
      deterministic    反向使用确定性算法（bwd）
      num_splits       fwd_kvcache 的 split 数（0 = FA 启发式）
      cache_batch_idx  传入 KV cache 批索引（恒等映射），强制走 split 路径
      append           先把新的 K/V（长度 = Sq）写入 cache 一半位置之后，再对 cache 做注意力
    """

    def __init__(self, t, kernel, shape, causal, seed, scale, options=None):
        self.t, self.kernel, self.causal = t, kernel, causal
        self.atol = tolerance(kernel, scale)
        self.options = options = options or {}
        b, sq, sk, h = shape
        d = kernel.head_dim
        dtype = getattr(t, kernel.torch_dtype)
        gen = t.Generator(device="cuda").manual_seed(seed)
        rand = lambda s, a=1.0: t.randn(s, generator=gen, device="cuda", dtype=dtype) * a
        self.q, self.k, self.v = rand((b, sq, h, d), scale), rand((b, sk, h, d), scale), rand((b, sk, h, d))
        self.scale = d ** -0.5
        self.shape = [b, sq, sk, h, d]
        keys, values = self.k, self.v
        self.k_new = self.v_new = self.seqlens = self.batch_idx = self.expected_cache = None
        if options.get("append"):
            cache_len = sk // 2
            if cache_len + sq > sk:
                raise ValueError(f"append case needs Sk >= 2*Sq, got {shape}")
            self.k_new, self.v_new = rand((b, sq, h, d), scale), rand((b, sq, h, d))
            self.seqlens = t.full((b,), cache_len, dtype=t.int32, device="cuda")
            keys = t.cat([self.k[:, :cache_len], self.k_new], 1)
            values = t.cat([self.v[:, :cache_len], self.v_new], 1)
            self.expected_cache = [self.k.clone(), self.v.clone()]
            self.expected_cache[0][:, cache_len:cache_len + sq] = self.k_new
            self.expected_cache[1][:, cache_len:cache_len + sq] = self.v_new
        if options.get("cache_batch_idx"):
            self.batch_idx = t.arange(b, dtype=t.int32, device="cuda")
        if kernel.family == "bwd":
            self.dout = rand((b, sq, h, d))
            leaves = [x.detach().float().requires_grad_() for x in (self.q, self.k, self.v)]
            out, lse = attention(t, *leaves, causal, upcast=True)
            out.backward(self.dout.float())
            self.ref = [x.grad for x in leaves]
            low = [x.detach().clone().requires_grad_() for x in (self.q, self.k, self.v)]
            out_pt, _ = attention(t, *low, causal, upcast=False)
            out_pt.backward(self.dout)
            self.pt = [x.grad for x in low]
            # 反向只依赖前向的 out/LSE：使用参考值，因此不需要构建前向内核文件。
            self.out_in, self.lse_in = out.detach().to(dtype), lse.detach().contiguous()
            inputs = (self.q, self.k, self.v, self.dout, self.out_in, self.lse_in)
        else:
            with t.no_grad():
                self.ref, self.ref_lse = attention(t, self.q, keys, values, causal, upcast=True)
                self.pt, _ = attention(t, self.q, keys, values, causal, upcast=False)
            # append 时 cache 会被有意写入，单独检查其结果
            inputs = (self.q, self.k_new, self.v_new, self.seqlens) if self.expected_cache else (self.q, self.k, self.v)
        self.inputs, self.copies = inputs, [x.clone() for x in inputs]

    def outputs(self, guard=False):
        t, q, k = self.t, self.q, self.k
        alloc = (lambda s, dt: guarded(t, s, dt)) if guard else (lambda s, dt: (t.empty(s, device="cuda", dtype=dt), None))
        names = ("dq", "dk", "dv") if self.kernel.family == "bwd" else ("out",)
        shapes_ = (q.shape, k.shape, k.shape) if self.kernel.family == "bwd" else (q.shape,)
        made = [alloc(s, q.dtype) for s in shapes_]
        return dict(zip(names, (m[0] for m in made))), [m[1] for m in made if m[1] is not None]

    def call(self, ext, out):
        """按 flash_attn_interface.py 的参数顺序调用扩展。返回 out/lse 或梯度。"""
        try:
            if self.kernel.family == "fwd":
                res = ext.fwd(self.q, self.k, self.v, out["out"], None, 0.0, self.scale, self.causal, -1, -1, False, None)
                return res[0], res[5]
            if self.kernel.family == "fwd_split":
                res = ext.fwd_kvcache(self.q, self.k, self.v, self.k_new, self.v_new, self.seqlens, None, None,
                                      self.batch_idx, None, None, out["out"], self.scale, self.causal, -1, -1,
                                      False, self.options.get("num_splits", 0))
                return res[0], res[1]
            ext.bwd(self.dout, self.q, self.k, self.v, self.out_in, self.lse_in, out["dq"], out["dk"], out["dv"],
                    None, 0.0, self.scale, self.causal, -1, -1, bool(self.options.get("deterministic")), None, None)
            return out["dq"], out["dk"], out["dv"]
        except RuntimeError as exc:
            if NOT_BUILT in str(exc):
                raise NotBuilt(str(exc).split(": ", 1)[-1]) from None
            raise

    def verify(self, result):
        t = self.t
        if self.kernel.family == "bwd":
            errs = [compare(n, g, r, p, self.atol) for n, g, r, p in zip(("dq", "dk", "dv"), result, self.ref, self.pt)]
            return {"max_abs_output_error": max(errs), "max_abs_lse_error": 0.0,
                    "dq_error": errs[0], "dk_error": errs[1], "dv_error": errs[2]}
        out, lse = result
        return {"max_abs_output_error": compare("out", out, self.ref, self.pt, self.atol),
                "max_abs_lse_error": compare_lse(t, lse, self.ref_lse)}

    def check_inputs(self):
        for x, copy in zip(self.inputs, self.copies):
            if not self.t.equal(x, copy):
                raise AssertionError("input modified by kernel")
        if self.expected_cache and not all(self.t.equal(a, b) for a, b in zip((self.k, self.v), self.expected_cache)):
            raise AssertionError("KV cache after append differs from the expected cache")


# ---------------------------------------------------------------------------- 验证与计时
def validate(t, kernel, exts, profile, quick):
    standard = [tuple(x) for x in shapes(kernel, "validate")]
    if profile != "default":
        standard += [tuple(x) for x in shapes(kernel, profile)]
    groups = [("standard calls", standard, {})] + extra_validation(kernel)
    results, excluded = [], []
    for what, shape_list, options in groups:
        for shape in dict.fromkeys(shape_list):
            for causal in (False, True):
                for seed, scale in (TRIALS[:1] if quick else TRIALS):
                    case = Case(t, kernel, shape, causal, seed, scale, options)
                    try:
                        for name, ext in exts.items():
                            out, storages = case.outputs(guard=True)
                            result = case.call(ext, out)
                            t.cuda.synchronize()
                            try:
                                metrics = case.verify(result)
                            except AssertionError as exc:
                                raise AssertionError(f"{name}: {what}: shape={case.shape} causal={causal} "
                                                     f"seed={seed} scale={scale} options={options}: {exc}") from None
                            check_guards(storages)
                            case.check_inputs()
                            results.append(dict(artifact=name, case=what, options=options, shape=case.shape,
                                                causal=causal, seed=seed, scale=scale, **metrics))
                    except NotBuilt as exc:
                        excluded.append({"stage": "validation", "case": what, "shape": list(shape), "causal": causal,
                                         "dispatched_to": str(exc)})
                        break
    # 确认判定器确实会拒绝被篡改的结果。
    probe = Case(t, kernel, (1, 64, 64, 1), False, 0, 1.0)
    bad = [x.clone() for x in probe.ref] if kernel.family == "bwd" else [probe.ref.clone(), probe.ref_lse]
    bad[0].flatten()[0] += 1.0
    try:
        probe.verify(bad)
    except AssertionError:
        pass
    else:
        raise AssertionError("correctness oracle accepted a deliberately corrupted result")
    if not results:
        raise AssertionError("no validation shape exercised this kernel file")
    return results, excluded


TRAITS = re.compile(r"Flash_(?:fwd|bwd)_kernel_traits<(?:[^<>]|<[^<>]*>)*>")
# 内核函数模板中 Is_causal 的位置（Kernel_traits 之后的第几个布尔参数）
CAUSAL_ARG = {"flash_fwd_kernel": 1, "flash_fwd_splitkv_kernel": 0,
              "flash_bwd_dq_dk_dv_loop_kernel": 1, "flash_bwd_dq_dk_dv_loop_seqk_parallel_kernel": 1}


def causal_key(name):
    """(内核函数, tile 配置, Is_causal)；没有 Is_causal 参数的内核返回 None。"""
    func = re.search(r"(\w+)<", name)
    match = TRAITS.search(name)
    if not func or not match or func.group(1) not in CAUSAL_ARG:
        return None
    flags = [x.strip() for x in name[match.end():].split(">")[0].split(",") if x.strip()]
    i = CAUSAL_ARG[func.group(1)]
    return (func.group(1), re.sub(r"\s+", "", match.group(0)), flags[i]) if i < len(flags) else None


def coverage(inventory, launched):
    """候选 cubin 中的内核在验证期间是否运行过。

    未运行的内核在以下情况下记为“这块 GPU 不会选择”（not_selected_on_gpu），否则是验证缺口（missing）：
    - 它的 tile 配置（Kernel_traits）在本次运行中从未被选中（FA 按共享内存大小等选择 tile）；或
    - 这个 tile 配置被选中过，但从未与它的 causal 设置一起被选中。验证对每个形状都运行 causal 与
      非 causal，所以这种组合是 FA 在这块 GPU 上不会选择的。例如 hdim96 前向：sm8x 上非 causal 用
      128x64、causal 用 64x64；128x64 的 causal 版本只在其他 GPU（如 A100）上使用。
    """
    norm = lambda name: re.sub(r"\s+", "", name)
    ran = {norm(n) for n in launched}
    used = {norm(m) for n in launched for m in TRAITS.findall(n)}
    used_causal = {causal_key(n) for n in launched} - {None}
    exercised, missing, not_selected = [], [], []
    for name in inventory:
        traits = [norm(m) for m in TRAITS.findall(name)]
        key = causal_key(name)
        if norm(name) in ran:
            exercised.append(name)
        elif traits and not any(tr in used for tr in traits):
            not_selected.append(name)
        elif key is not None and key not in used_causal:
            not_selected.append(name)
        else:
            missing.append(name)
    return {"kernels": len(inventory), "exercised": len(exercised), "missing": missing,
            "not_selected_on_gpu": not_selected, "complete": not missing}


def capture(t, fn, launches, stream):
    """把 launches 次 FA 调用录入一个 CUDA graph；不支持时退回到普通调用（记录在报告中）。"""
    try:
        graph = t.cuda.CUDAGraph()
        with t.cuda.graph(graph, stream=stream):
            for _ in range(launches):
                fn()
        return graph.replay, "cuda_graph"
    except Exception:
        t.cuda.synchronize()
        return (lambda: [fn() for _ in range(launches)]), "eager"


def benchmark(t, kernel, exts, args):
    rows, excluded = [], []
    for shape in shapes(kernel, args.workloads):
        for causal in (False, True):
            case = Case(t, kernel, tuple(shape), causal, 123, 1.0)
            buffers = {name: case.outputs()[0] for name in exts}
            try:
                for name, ext in exts.items():  # 先调用一次：确认分派到本文件，并检查结果
                    case.verify(case.call(ext, buffers[name]))
            except NotBuilt as exc:
                excluded.append({"stage": "benchmark", "shape": list(shape), "causal": causal,
                                 "dispatched_to": str(exc)})
                continue
            stream = t.cuda.Stream()
            stream.wait_stream(t.cuda.current_stream())
            replay, modes = {}, set()
            with t.cuda.stream(stream):
                for name, ext in exts.items():
                    fn = lambda ext=ext, name=name: case.call(ext, buffers[name])
                    for _ in range(3):
                        fn()
                    stream.synchronize()
                    replay[name], mode = capture(t, fn, args.launches, stream)
                    modes.add(mode)
                    for _ in range(args.warmup):
                        replay[name]()
            stream.synchronize()
            events = (t.cuda.Event(enable_timing=True), t.cuda.Event(enable_timing=True))
            samples = {name: [] for name in exts}
            for round_index in range(args.rounds):
                order = list(exts)[::-1] if round_index % 2 else list(exts)  # 交替顺序，配对测量
                for name in order:
                    with t.cuda.stream(stream):
                        events[0].record(stream)
                        replay[name]()
                        events[1].record(stream)
                    events[1].synchronize()
                    samples[name].append(events[0].elapsed_time(events[1]) * 1000 / args.launches)
            for name, ext in exts.items():  # 计时后再检查一次结果
                case.verify(case.call(ext, buffers[name]))
            row = {"shape": case.shape, "causal": causal, "timing_mode": "+".join(sorted(modes)), "timings": {}}
            for name, values in samples.items():
                median = statistics.median(values)
                mad = statistics.median(abs(x - median) for x in values)
                row["timings"][name] = {"median_us": median, "mad_us": mad, "samples_us": values,
                                        "noisy": mad / median > 0.05}
            if "baseline" in samples:
                row["median_paired_speedup"] = statistics.median(
                    b / c for b, c in zip(samples["baseline"], samples["candidate"]))
            rows.append(row)
    if not rows:
        raise AssertionError("no benchmark shape exercised this kernel file")
    return rows, excluded


def snapshot():
    try:
        return subprocess.check_output(
            ["nvidia-smi", "--query-gpu=index,name,driver_version,temperature.gpu,clocks.sm,clocks.mem,power.draw,"
             "utilization.gpu", "--format=csv"], text=True, timeout=10).strip()
    except Exception as exc:
        return str(exc)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _worker(args, kernel):
    import torch as t
    t.cuda.set_device(args.device)
    if t.cuda.get_device_capability() != (8, 6):
        raise ValueError("autotuner targets sm_86 only")
    t.backends.cuda.matmul.allow_tf32 = False
    t.backends.cudnn.allow_tf32 = False
    report = {"torch": t.__version__, "gpu": t.cuda.get_device_name(), "gpu_before": snapshot()}
    try:
        exts = {"candidate": load(args.cand_so, "fa_cand"), "baseline": load(args.base_so, "fa_base")}
        from torch.profiler import ProfilerActivity, profile
        with profile(activities=[ProfilerActivity.CUDA]) as prof:
            report["validation"], excluded = validate(t, kernel, exts, args.workloads, args.quick)
        launched = {e.name for e in prof.events() if e.device_type == t.autograd.DeviceType.CUDA}
        report["coverage"] = coverage(entry_kernels(args.cand_cubin), launched)
        if not args.validate_only:
            report["benchmarks"], more = benchmark(t, kernel, exts, args)
            excluded += more
            report["timing_stability_check_passed"] = not any(
                tm["noisy"] for row in report["benchmarks"] for tm in row["timings"].values())
        report["excluded"] = excluded
        report["status"] = "passed"
    except Exception as exc:
        report.update(status="failed", error=str(exc), error_type=type(exc).__name__)
    report["gpu_after"] = snapshot()
    return report


def worker(args, kernel):
    """复用整个批处理的启动检查；独立调用时只在初始化 CUDA 前检查一次。"""
    from gpu_guard import startup_check
    report = {}
    startup = {"mode": "startup-only", "clean": False, "idle_confirmed": False, "runtime_monitoring": False}
    try:
        startup = startup_check(args.device)
        report = _worker(args, kernel)
    except Exception as exc:
        report.update(status="failed", error=str(exc), error_type=type(exc).__name__,
                      timing_stability_check_passed=False)
    report["gpu_isolation"] = startup
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--file", required=True, help="FA2 kernel file, e.g. flash_bwd_hdim64_fp16_sm80.cu")
    p.add_argument("--cubin", help="candidate cubin (default: default build)")
    p.add_argument("--baseline", help="baseline cubin (default: default build)")
    p.add_argument("--workloads", default="default")
    p.add_argument("--workload-file", type=Path, help="optional workload profiles; default: workloads.json")
    p.add_argument("--output", type=Path)
    p.add_argument("--rounds", type=int, default=11)
    p.add_argument("--launches", type=int, default=20)
    p.add_argument("--warmup", type=int, default=5)
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--device", type=int, default=0)
    p.add_argument("--validate-only", action="store_true")
    p.add_argument("--quick", action="store_true", help="one input distribution instead of three")
    p.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--cand-so", help=argparse.SUPPRESS)
    p.add_argument("--base-so", help=argparse.SUPPRESS)
    p.add_argument("--cand-cubin", help=argparse.SUPPRESS)
    args = p.parse_args()
    kernel = parse(args.file)
    if args.workload_file:
        import kernels
        kernels.WORKLOAD_FILE = args.workload_file.resolve()
    try:
        shapes(kernel, args.workloads)
    except (KeyError, OSError, ValueError) as exc:
        p.error(f"invalid workload profile: {exc}")
    if args.worker:
        print(json.dumps(worker(args, kernel), allow_nan=False))
        return 0

    import build  # 只有父进程需要构建
    start = time.monotonic()
    report = {"schema_version": 1, "file": kernel.stem, "family": kernel.family, "head_dim": kernel.head_dim,
              "dtype": kernel.dtype, "workload_profile": args.workloads, "rounds": args.rounds,
              "launches_per_graph": args.launches,
              "tolerance_rule": "max|x - fp32_ref| <= 2 * max|same_precision_pytorch - fp32_ref| + atol (1e-5; backward gradients with "
                              "x3 inputs: 1e-3); LSE atol=rtol=2e-3",
              "timing_method": "CUDA events around a CUDA graph of repeated FA API calls; paired, alternating order"}
    try:
        from gpu_guard import startup_check
        report["gpu_isolation"] = startup_check(args.device)
        cand = Path(args.cubin) if args.cubin else build.default_cubin(kernel)
        base = Path(args.baseline) if args.baseline else build.default_cubin(kernel)
        report["artifacts"] = {n: {"path": str(c.resolve()), "sha256": build.sha256(c)}
                               for n, c in (("candidate", cand), ("baseline", base))}
        t0 = time.monotonic()
        so = {m: build.extension(kernel, c, m) for m, c in (("fa_cand", cand), ("fa_base", base))}
        report["build_seconds"] = time.monotonic() - t0
        report["extensions"] = {m: str(path) for m, path in so.items()}
    except Exception as exc:  # 构建失败：无法评测
        report.update(status="failed", error=str(exc), error_type=type(exc).__name__)
    else:
        cmd = [sys.executable, str(Path(__file__).resolve()), *sys.argv[1:], "--worker",
               "--cand-so", str(so["fa_cand"]), "--base-so", str(so["fa_base"]), "--cand-cubin", str(cand)]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=args.timeout, env=build.runtime_env())
            try:
                report.update(json.loads(proc.stdout.strip().splitlines()[-1]))
            except Exception:
                report.update(status="failed", error="worker did not return JSON", stdout=proc.stdout[-2000:])
            if proc.stderr:
                report["worker_stderr"] = proc.stderr[-4000:]
            if proc.returncode:
                report["status"] = "failed"
        except subprocess.TimeoutExpired:
            report.update(status="failed", error="evaluator worker timed out", timeout_seconds=args.timeout)
    report["evaluation_wall_seconds"] = time.monotonic() - start
    text = json.dumps(report, indent=2, allow_nan=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n")
    print(text)
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
