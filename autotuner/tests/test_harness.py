"""无 GPU 测试：文件名解析、选择、桩代码、构建命令与 build.sh 一致。"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import build  # noqa: E402
import kernels  # noqa: E402


class KernelNamesTest(unittest.TestCase):
    def test_all_48_files_parse(self):
        found = kernels.all_kernels()
        self.assertEqual(len(found), 48)
        self.assertEqual({k.family for k in found}, {"fwd", "fwd_split", "bwd"})
        k = kernels.parse("csrc/flash_attn/src/flash_fwd_split_hdim128_bf16_sm80.cu")
        self.assertEqual((k.family, k.head_dim, k.dtype, k.torch_dtype), ("fwd_split", 128, "bf16", "bfloat16"))
        self.assertTrue(k.source.exists())
        with self.assertRaises(ValueError):
            kernels.parse("flash_api.cpp")

    def test_select_names_and_globs(self):
        self.assertEqual([k.stem for k in kernels.select(["flash_bwd_hdim64_fp16_sm80.cu"])],
                         ["flash_bwd_hdim64_fp16_sm80"])
        self.assertEqual(len(kernels.select(["flash_bwd_*_bf16_sm80.cu"])), 8)
        with self.assertRaises(ValueError):
            kernels.select(["flash_fwd_hdim48_fp16_sm80"])

    def test_stubs_cover_every_other_entry(self):
        for k in kernels.all_kernels():
            text = kernels.stub_source(k)
            entry, _ = kernels.ENTRY[k.family]
            ctype = kernels.DTYPES[k.dtype]
            self.assertEqual(text.count("template<>"), 47)
            self.assertNotIn(f"{entry}<{ctype}, {k.head_dim}>(", text)  # 被测文件自己的入口不能被替换

    def test_split_uses_decode_shapes(self):
        split, fwd = kernels.parse("flash_fwd_split_hdim64_fp16_sm80"), kernels.parse("flash_fwd_hdim64_fp16_sm80")
        self.assertTrue(all(s[1] <= 16 for s in kernels.shapes(split, "default")))
        self.assertNotEqual(kernels.shapes(split, "default"), kernels.shapes(fwd, "default"))


class CoverageCasesTest(unittest.TestCase):
    def test_extra_validation_cases(self):
        self.assertEqual(kernels.extra_validation(kernels.parse("flash_fwd_hdim64_fp16_sm80")), [])
        bwd = kernels.extra_validation(kernels.parse("flash_bwd_hdim64_fp16_sm80"))
        self.assertTrue(any(opts.get("deterministic") for _, _, opts in bwd))
        split = kernels.extra_validation(kernels.parse("flash_fwd_split_hdim128_bf16_sm80"))
        splits = sorted(opts["num_splits"] for _, _, opts in split if opts.get("num_splits", 0) > 1)
        self.assertEqual(splits, [2, 4, 8, 16, 32, 64, 128])  # 每个 combine 内核一次
        for what, shape_list, opts in split:
            if opts.get("append"):  # 追加的新 token 必须放得进 cache
                self.assertTrue(all(sk >= 2 * sq for _, sq, sk, _ in shape_list), what)

    def test_entry_kernels_from_cubin(self):
        cubin = build.BUILD / "flash_fwd_hdim64_fp16_sm80/default.cubin"  # 当前 LLVM 版本的构建目录
        if not cubin.exists():
            self.skipTest("fwd64 not built")
        names = kernels.entry_kernels(cubin)
        self.assertEqual(len(names), 4)
        self.assertTrue(all(n.startswith("void flash_fwd_kernel<") for n in names))


class BuildCommandTest(unittest.TestCase):
    def test_device_compile_matches_build_sh(self):
        calls = []

        def fake_run(cmd, log, cwd=None):
            calls.append(([str(c) for c in cmd], cwd))
            log.parent.mkdir(parents=True, exist_ok=True)  # 与真实 _run 相同
            Path(str(cmd[-1])).write_bytes(b"ir")

        with tempfile.TemporaryDirectory() as tmp, patch.object(build, "BUILD", Path(tmp)), \
                patch.object(build, "_run", fake_run), \
                patch.object(build, "torch_flags", lambda: {"includes": ["-I/t"], "abi": "-D_GLIBCXX_USE_CXX11_ABI=0"}):
            build.raw_bitcode(kernels.parse("flash_bwd_hdim64_fp16_sm80"))
        cmd, cwd = calls[0]
        self.assertEqual(cwd, kernels.REPO)  # 相对路径与 build.sh 一致（会经 __FILE__ 进入二进制）
        for flag in ("--cuda-device-only", "-O3", "-disable-llvm-passes", "--cuda-gpu-arch=sm_86",
                     "-DFLASHATTENTION_DISABLE_DROPOUT", "-DFLASHATTENTION_DISABLE_UNEVEN_K",
                     "csrc/flash_attn/src/flash_bwd_hdim64_fp16_sm80.cu"):
            self.assertIn(flag, cmd)

    def test_staleness_follows_headers(self):
        with tempfile.TemporaryDirectory() as tmp:
            target, header, dep = Path(tmp, "x.bc"), Path(tmp, "h.h"), Path(tmp, "x.d")
            header.write_text("a")
            target.write_text("b")
            dep.write_text(f"x.bc: {header} \\\n {header}\n")
            self.assertFalse(build._stale(target, dep))
            import os
            os.utime(header, (target.stat().st_mtime + 10,) * 2)
            self.assertTrue(build._stale(target, dep))




class CoverageTest(unittest.TestCase):
    """hdim96 前向（RTX 3090 = sm8x）：非 causal 用 128x64，causal 用 64x64；128x64 的 causal 版本只在其他 GPU 上使用。"""
    @staticmethod
    def kernel(tile, causal, even_mn):
        t = (f"Flash_fwd_kernel_traits<96, {tile}, 4, false, false, cutlass::half_t, "
             f"Flash_kernel_traits<96, {tile}, 4, cutlass::half_t>>")
        return f"void flash_fwd_kernel<{t}, false, {causal}, false, false, {even_mn}, true, false>(Flash_fwd_params)"

    def test_tile_never_paired_with_this_causal_setting_is_not_selected(self):
        import evaluate
        k = self.kernel
        inventory = [k(tile, c, e) for tile in ("128, 64", "64, 64") for c in ("false", "true") for e in ("true", "false")
                     if not (tile == "64, 64" and c == "false")]
        launched = [k("128, 64", "false", "true"), k("128, 64", "false", "false"),
                    k("64, 64", "true", "true"), k("64, 64", "true", "false")]
        cov = evaluate.coverage(inventory, launched)
        self.assertEqual((cov["exercised"], len(cov["missing"]), len(cov["not_selected_on_gpu"])), (4, 0, 2))
        self.assertTrue(all("128, 64" in n and "false, true, false" in n for n in cov["not_selected_on_gpu"]))

    def test_unvalidated_shape_variant_is_still_missing(self):
        import evaluate
        k = self.kernel
        inventory = [k("128, 64", "false", "true"), k("128, 64", "false", "false")]
        cov = evaluate.coverage(inventory, [k("128, 64", "false", "true")])  # 只运行过 Is_even_MN=true
        self.assertEqual(cov["missing"], [k("128, 64", "false", "false")])
        self.assertFalse(cov["complete"])

if __name__ == "__main__":
    unittest.main()
