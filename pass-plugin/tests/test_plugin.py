"""插件的 IR 级测试（不需要 GPU）：在小例子上运行 opt，检查输出。先运行 ../build.sh。"""
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
OPT = HERE.parent / "toolchain" / "llvm-19.1.3" / "bin" / "opt"
PLUGIN = HERE / "libFAPasses.so"

HEAD = """target datalayout = "e-i64:64-i128:128-v16:16-v32:32-n16:32:64"
target triple = "nvptx64-nvidia-cuda"
@smem = external addrspace(3) global [0 x i8], align 1
declare i32 @llvm.nvvm.read.ptx.sreg.tid.x()
%struct.P = type { ptr, ptr, i32 }
"""

# FA2 bwd 中 P/dS 写入共享内存的地址计算（取自真实内核）：下标恒为偶数，但链比 computeKnownBits 的 6 层深
DEEP = HEAD + """
define void @deep(<2 x i16> %val, i1 %c) {
  %t = call i32 @llvm.nvvm.read.ptx.sreg.tid.x()
  %a1 = shl nuw nsw i32 %t, 1
  %a2 = and i32 %a1, 6
  %b1 = lshr i32 %t, 2
  %b2 = shl nuw nsw i32 %b1, 6
  %b3 = and i32 %b2, 448
  %c1 = lshr i32 %t, 4
  %c2 = and i32 %c1, 8
  %d1 = or disjoint i32 %b3, %c2
  %e1 = shl nuw nsw i32 %b1, 3
  %e2 = and i32 %e1, 56
  %x = xor i32 %d1, %e2
  %y = or disjoint i32 %a2, %x
  %f1 = lshr i32 %t, 5
  %f2 = shl nuw nsw i32 %f1, 10
  %f3 = and i32 %f2, 3072
  %idx = or disjoint i32 %y, %f3
  %z = zext nneg i32 %idx to i64
  %base = getelementptr inbounds i16, ptr addrspace(3) getelementptr inbounds (i8, ptr addrspace(3) @smem, i64 24576), i64 %z
  %step = select i1 %c, i32 16, i32 -16
  %s = sext i32 %step to i64
  %p = getelementptr inbounds i16, ptr addrspace(3) %base, i64 %s
  store <2 x i16> %val, ptr addrspace(3) %p, align 2
  %odd = or i64 %z, 1
  %q = getelementptr inbounds i16, ptr addrspace(3) @smem, i64 %odd
  store i16 0, ptr addrspace(3) %q, align 2
  ret void
}
"""

PARAM = HEAD + """
define void @k(ptr byval(%struct.P) align 8 %params, i32 %i) {
  %f = getelementptr inbounds i8, ptr %params, i64 8
  %out = load ptr, ptr %f, align 8
  %p = getelementptr inbounds float, ptr %out, i32 %i
  store float 1.0, ptr %p, align 4
  ret void
}
define void @notkernel(ptr byval(%struct.P) align 8 %params) {
  %out = load ptr, ptr %params, align 8
  store float 1.0, ptr %out, align 4
  ret void
}
!nvvm.annotations = !{!0}
!0 = !{ptr @k, !"kernel", i32 1}
"""


# 全局内存的一行（16 字节）分四段存储，地址在 8 层 GEP 之下：LSV 单独无法合并（getUnderlyingObject 最多 6 层）
ROW = HEAD + "define void @row(ptr addrspace(1) %base, i64 %x, i16 %a, i16 %b, <2 x i16> %c, <4 x i16> %d) {\n" + "".join(
    f"  %g{k} = getelementptr i16, ptr addrspace(1) {'%base' if k == 0 else f'%g{k - 1}'}, i64 %x\n" for k in range(8)) + """
  store i16 %a, ptr addrspace(1) %g7, align 16
  %p2 = getelementptr inbounds i8, ptr addrspace(1) %g7, i64 2
  store i16 %b, ptr addrspace(1) %p2, align 2
  %p4 = getelementptr inbounds i8, ptr addrspace(1) %g7, i64 4
  store <2 x i16> %c, ptr addrspace(1) %p4, align 4
  %p8 = getelementptr inbounds i8, ptr addrspace(1) %g7, i64 8
  store <4 x i16> %d, ptr addrspace(1) %p8, align 8
  ret void
}
"""


# causal 遮蔽的形状：需要遮蔽时才进入的块，limit 在块内计算，每个元素 x = col < limit ? x : -inf
MASK = HEAD + """
define void @mask(ptr %out, i32 %row, i32 %lim0, i32 %c0, i1 %skip, float %x0, float %x1, float %x2, float %x3, ptr %side) {
pre:
  br i1 %skip, label %join, label %mask
mask:
  %l1 = add nsw i32 %row, %lim0
  %limit = call i32 @llvm.smin.i32(i32 %l1, i32 %lim0)
  %c1 = add i32 %c0, 1
  %c2 = add i32 %c0, 8
  %c3 = add i32 %c0, 9
  %k0 = icmp slt i32 %c0, %limit
  %m0 = select i1 %k0, float %x0, float 0xFFF0000000000000
  %k1 = icmp slt i32 %c1, %limit
  %m1 = select i1 %k1, float %x1, float 0xFFF0000000000000
  %k2 = icmp slt i32 %c2, %limit
  %m2 = select i1 %k2, float %x2, float 0xFFF0000000000000
  %k3 = icmp slt i32 %c3, %limit
  %m3 = select i1 %k3, float %x3, float 0xFFF0000000000000
  br label %join
join:
  %y0 = phi float [ %x0, %pre ], [ %m0, %mask ]
  %y1 = phi float [ %x1, %pre ], [ %m1, %mask ]
  %y2 = phi float [ %x2, %pre ], [ %m2, %mask ]
  %y3 = phi float [ %x3, %pre ], [ %m3, %mask ]
  %s01 = fadd float %y0, %y1
  %s23 = fadd float %y2, %y3
  %s = fadd float %s01, %s23
  store float %s, ptr %out
  ret void
}
define void @with_store(ptr %out, i32 %c0, i32 %limit, i1 %skip, float %x0, float %x1, float %x2, float %x3) {
pre:
  br i1 %skip, label %join, label %mask
mask:
  store i32 0, ptr %out
  %k0 = icmp slt i32 %c0, %limit
  %m0 = select i1 %k0, float %x0, float 0xFFF0000000000000
  %m1 = select i1 %k0, float %x1, float 0xFFF0000000000000
  %m2 = select i1 %k0, float %x2, float 0xFFF0000000000000
  %m3 = select i1 %k0, float %x3, float 0xFFF0000000000000
  br label %join
join:
  %y0 = phi float [ %x0, %pre ], [ %m0, %mask ]
  %y1 = phi float [ %x1, %pre ], [ %m1, %mask ]
  %y2 = phi float [ %x2, %pre ], [ %m2, %mask ]
  %y3 = phi float [ %x3, %pre ], [ %m3, %mask ]
  %s = fadd float %y0, %y3
  store float %s, ptr %out
  ret void
}
declare i32 @llvm.smin.i32(i32, i32)
"""


# 越界清零的加载：SROA 把 32 位加载值拆成高低 16 位，在汇合处分别合并（dot_do_o 中的形状，两层边界检查）
LOADZERO = HEAD + """
define i32 @loadzero(ptr addrspace(1) %p, i1 %inm, i1 %ink) {
pre:
  br i1 %inm, label %chk, label %join
chk:
  br i1 %ink, label %ld, label %join
ld:
  %v = load i32, ptr addrspace(1) %p, align 16
  %lo = and i32 %v, 65535
  %hi = and i32 %v, -65536
  br label %join
join:
  %plo = phi i32 [ %lo, %ld ], [ 0, %pre ], [ 0, %chk ]
  %phi = phi i32 [ %hi, %ld ], [ 0, %pre ], [ 0, %chk ]
  %r = or i32 %plo, %phi
  ret i32 %r
}
"""


# 列边界遮蔽：外层 if (需要遮蔽)，内层每组 if (col >= limit) 把 4 个值设为 -inf（空块 + 常量，汇合处 4 个 phi）
def chain_ir():
    lines = [HEAD, "define float @chain(i1 %need, i32 %c0, i32 %c1, i32 %limit, float %x0, float %x1, float %x2, float %x3, "
                   "float %x4, float %x5, float %x6, float %x7) {", "entry:", "  br i1 %need, label %g0, label %out"]
    xs = [f"%x{i}" for i in range(8)]
    for g in range(2):
        lines += [f"g{g}:", f"  %k{g} = icmp sge i32 %c{g}, %limit", f"  br i1 %k{g}, label %m{g}, label %j{g}",
                  f"m{g}:", f"  br label %j{g}", f"j{g}:"]
        for i in range(4 * g, 4 * g + 4):
            src = f"g{g}" if g == 0 else "j0"
            lines.append(f"  %y{g}_{i} = phi float [ {xs[i]}, %g{g} ], [ 0xFFF0000000000000, %m{g} ]")
            xs[i] = f"%y{g}_{i}"
        if g == 0:
            lines.append("  br label %g1")
    lines += ["  br label %out", "out:"]
    for i in range(8):
        lines.append(f"  %z{i} = phi float [ %x{i}, %entry ], [ {xs[i]}, %j1 ]")
    lines += ["  %s0 = fadd float %z0, %z4", "  %s1 = fadd float %z3, %z7", "  %s = fadd float %s0, %s1", "  ret float %s", "}"]
    return "\n".join(lines) + "\n"


CHAIN = chain_ir()


def opt(ir, passes):
    return subprocess.run([str(OPT), f"-load-pass-plugin={PLUGIN}", f"-passes={passes}", "-S", "-o", "-"],
                          input=ir, capture_output=True, text=True, check=True).stdout


class PluginTest(unittest.TestCase):
    def test_smem_align(self):
        self.assertIn("@smem = external addrspace(3) global [0 x i8], align 16", opt(DEEP, "fa-smem-align"))

    def test_deep_align_needs_base_alignment(self):
        out = opt(DEEP, "function(fa-deep-align)")  # 基址只有 align 1：不能提高
        self.assertIn("store <2 x i16> %val, ptr addrspace(3) %p, align 2", out)

    def test_deep_align(self):
        out = opt(DEEP, "fa-smem-align,function(fa-deep-align)")
        self.assertIn("store <2 x i16> %val, ptr addrspace(3) %p, align 4", out)  # 偶数下标 x 2 字节
        self.assertIn("store i16 0, ptr addrspace(3) %q, align 2", out)  # 奇数下标：保持 2
        # LLVM 自己的 infer-alignment 做不到（深度限制）
        self.assertIn("align 2", opt(DEEP, "fa-smem-align,function(infer-alignment)").split("store <2 x i16>")[1][:60])

    def test_flatten_gep_lets_lsv_merge_a_row(self):
        self.assertNotIn("store <8 x i16>", opt(ROW, "function(load-store-vectorizer)"))
        out = opt(ROW, "function(fa-flatten-gep,load-store-vectorizer)")
        self.assertIn("store <8 x i16>", out)
        self.assertEqual(out.count("store "), 1)

    def test_mask_select(self):
        out = opt(MASK, "function(fa-mask-select),verify")
        mask, other = out.split("define void @with_store")
        self.assertNotIn("br i1", mask)       # 分支消失
        self.assertNotIn("phi", mask)
        self.assertEqual(mask.count("select i1 %fa.tomask"), 4)  # 每个元素：保留条件 = 遮蔽 ? cmp : true（不传播毒值）
        self.assertIn("br i1 %skip", other)   # 有存储的块不转换
        # 语义：在 skip 与各种 limit 下与原函数等价（用 opt 常量折叠检查几组输入）
        for skip, row, expect in (("true", 0, "keep all"), ("false", -100, "mask all")):
            ir = MASK + f"""
define float @check(float %x) {{
  %p = alloca float
  call void @mask(ptr %p, i32 {row}, i32 5, i32 3, i1 {skip}, float 1.0, float 2.0, float 3.0, float 4.0, ptr null)
  %r = load float, ptr %p
  ret float %r
}}"""
            for passes in ("always-inline,function(fa-mask-select,instsimplify,sroa,instcombine)",
                           "always-inline,function(sroa,instcombine)"):
                body = opt(ir.replace("define void @mask(", "define void @mask(").replace(
                    "define void @mask", "define internal void @mask") + "", "inline," + passes.split(",", 1)[1])
                ret = body.split("define float @check")[1].split("ret float ")[1].split("\n")[0]
                if expect == "keep all":
                    self.assertEqual(ret, "1.000000e+01", passes)
                else:
                    self.assertEqual(ret, "0xFFF0000000000000", passes)

    def test_phi_sink(self):
        out = opt(LOADZERO, "function(fa-phi-sink),verify")
        join = out.split("join:")[1]
        self.assertEqual(join.count("phi i32"), 1)  # 只合并完整的加载值（两个片段共用）
        self.assertIn("phi i32 [ %v, %ld ], [ 0, %pre ], [ 0, %chk ]", join)
        self.assertEqual(join.count("and i32"), 2)  # 拆分移到汇合之后
        self.assertNotIn("and i32", out.split("ld:")[1].split("join:")[0])

    def test_merge_guards(self):
        out = opt(LOADZERO, "function(fa-merge-guards),verify")
        self.assertNotIn("chk:", out)  # 两层检查合并为一个条件
        self.assertIn("%fa.guard = select i1 %inm, i1 %ink, i1 false", out)
        self.assertIn("br i1 %fa.guard, label %ld, label %join", out)
        # 两条跳过的边给出不同的值：不能合并
        different = LOADZERO.replace("[ 0, %chk ]", "[ 7, %chk ]", 1)
        self.assertIn("chk:", opt(different, "function(fa-merge-guards),verify"))

    def test_if_convert_chain(self):
        self.assertIn("br i1", opt(CHAIN, "function(simplifycfg)"))  # LLVM 自己不转换（汇合处超过 2 个 phi）
        out = opt(CHAIN, "function(fa-if-convert),verify")
        self.assertNotIn("br i1", out)
        self.assertNotIn("phi", out)
        # 语义：几组输入下与原函数相同（opt 常量折叠）
        for need, c0, c1, limit in (("true", 5, 9, 7), ("true", 9, 9, 7), ("false", 9, 9, 7), ("true", 1, 2, 7)):
            call = (f"define float @check() {{\n  %r = call float @chain(i1 {need}, i32 {c0}, i32 {c1}, i32 {limit}, "
                    "float 1.0, float 2.0, float 3.0, float 4.0, float 5.0, float 6.0, float 7.0, float 8.0)\n  ret float %r\n}\n")
            results = []
            for passes in ("function(fa-if-convert),inline,function(instcombine)", "inline,function(instcombine)"):
                body = opt(CHAIN.replace("define float @chain", "define internal float @chain") + call, passes)
                results.append(body.split("define float @check")[1].split("ret float ")[1].split("\n")[0])
            self.assertEqual(results[0], results[1], (need, c0, c1, limit))

    def test_param_global(self):
        out = opt(PARAM, "function(fa-param-global,infer-address-spaces)")
        kernel, other = out.split("define void @notkernel")
        self.assertIn("store float 1.000000e+00, ptr addrspace(1)", kernel)
        self.assertNotIn("addrspace(1)", other)  # 只处理内核


if __name__ == "__main__":
    unittest.main()
