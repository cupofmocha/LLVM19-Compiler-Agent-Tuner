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

# 循环外计算、循环内使用的共享内存地址（bwd 写 P/dS 的模式），以及一个全局内存地址（不处理）
REMAT = HEAD + """
define void @remat(i32 %n, i16 %v, ptr addrspace(1) %g) {
entry:
  %t = call i32 @llvm.nvvm.read.ptx.sreg.tid.x()
  %z = zext nneg i32 %t to i64
  %a = getelementptr inbounds i16, ptr addrspace(3) @smem, i64 %z
  %b = getelementptr inbounds i8, ptr addrspace(3) %a, i64 512
  %gp = getelementptr inbounds i16, ptr addrspace(1) %g, i64 %z
  store i16 %v, ptr addrspace(3) %a, align 2
  br label %loop
loop:
  %i = phi i32 [ 0, %entry ], [ %i1, %loop ]
  store i16 %v, ptr addrspace(3) %a, align 2
  store i16 %v, ptr addrspace(3) %b, align 2
  store i16 %v, ptr addrspace(1) %gp, align 2
  %i1 = add i32 %i, 1
  %c = icmp slt i32 %i1, %n
  br i1 %c, label %loop, label %exit
exit:
  store i16 %v, ptr addrspace(3) %b, align 2
  ret void
}
"""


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

    def test_smem_remat(self):
        out = opt(REMAT, "function(fa-smem-remat),verify")
        entry, rest = out.split("loop:")
        loop, exit_ = rest.split("exit:")
        # 循环内重新计算 64 位部分（zext、两个 GEP），循环外只剩 32 位的 %t（复制品的名字带编号）
        self.assertRegex(loop, r"%z\.remat\d* = zext nneg i32 %t to i64")
        self.assertRegex(loop, r"%a\.remat\d* = getelementptr inbounds i16, ptr addrspace\(3\) @smem, i64 %z\.remat")
        self.assertRegex(loop, r"%b\.remat\d* = getelementptr inbounds i8, ptr addrspace\(3\) %a\.remat\d*, i64 512")
        self.assertRegex(loop, r"store i16 %v, ptr addrspace\(3\) %b\.remat")
        self.assertRegex(exit_, r"store i16 %v, ptr addrspace\(3\) %b\.remat")  # 循环后的使用也重新计算
        self.assertIn("store i16 %v, ptr addrspace(3) %a, align 2", entry)  # 同一块中的使用不变
        self.assertNotIn("%b = ", entry)  # 不再使用的原地址被删除
        self.assertIn("store i16 %v, ptr addrspace(1) %gp", loop)  # 全局内存地址不处理

    def test_smem_narrow(self):
        # CuTe 的 32 位共享内存地址：trunc(ptrtoint(gep ...)) → 32 位计算；lshr 不能缩窄（高位会移进来）
        ir = HEAD + """
define i32 @narrow(i32 %t, ptr addrspace(3) %q, ptr addrspace(3) %p) {
  %z = zext nneg i32 %t to i64
  %s = shl nuw nsw i64 %z, 3
  %i = add nuw nsw i64 %s, 5
  %a = getelementptr inbounds i16, ptr addrspace(3) %q, i64 %i
  %b = getelementptr inbounds i8, ptr addrspace(3) %a, i64 64
  %pb = ptrtoint ptr addrspace(3) %b to i64
  %tb = trunc i64 %pb to i32
  store i16 0, ptr addrspace(3) %b, align 2
  %h = lshr i64 %i, 1
  %c = getelementptr inbounds i16, ptr addrspace(3) %p, i64 %h
  %pc = ptrtoint ptr addrspace(3) %c to i64
  %tc = trunc i64 %pc to i32
  %r = add i32 %tb, %tc
  ret i32 %r
}
"""
        out = opt(ir, "function(fa-smem-narrow),verify")
        self.assertNotIn("%tb = trunc", out)
        self.assertIn("%s.lo = shl i32 %t, 3", out)  # 不带 nuw/nsw：32 位运算可能回绕
        self.assertIn("%i.lo = add i32 %s.lo, 5", out)
        self.assertIn("store i16 0, ptr addrspace(3) %b", out)  # 访存的 64 位指针不变
        self.assertIn("trunc i64 %h to i32", out)  # lshr：截断原值
        # 语义：包括 32 位回绕的输入，结果与原函数逐位相同（opt 常量折叠）
        for t in (7, 0x7FFFFFFF, 0xFFFFFFF0):
            call = (f"define i32 @check() {{\n  %r = call i32 @narrow(i32 {t - (1 << 32) if t >= 1 << 31 else t}, "
                    "ptr addrspace(3) inttoptr (i64 4096 to ptr addrspace(3)), "
                    "ptr addrspace(3) inttoptr (i64 81920 to ptr addrspace(3)))\n  ret i32 %r\n}\n")
            results = []
            for passes in ("function(fa-smem-narrow),inline,function(instcombine)", "inline,function(instcombine)"):
                body = opt(ir.replace("define i32 @narrow", "define internal i32 @narrow") + call, passes)
                results.append(body.split("define i32 @check")[1].split("ret i32 ")[1].split("\n")[0])
            self.assertEqual(results[0], results[1], t)
            self.assertRegex(results[0], r"^-?\d+$")  # 折叠成常量

    def test_nneg_sext_lets_the_constant_offset_split(self):
        # FA2 bwd192 的 P/dS 共享内存存储：instcombine 把 sext(add nsw sel, 512) 改成 zext nneg；
        # llc 的 SeparateConstOffsetFromGEP 不能把 512 从 zext 中分离（add 没有 nuw），改回 sext 后可以
        ir = HEAD + """
define void @st(i1 %c, ptr addrspace(3) %base, i32 %v) {
  %sel = select i1 %c, i32 8, i32 -8
  %i = add nsw i32 %sel, 512
  %z = zext nneg i32 %i to i64
  %p = getelementptr inbounds i16, ptr addrspace(3) %base, i64 %z
  store i32 %v, ptr addrspace(3) %p, align 4
  %w = zext i32 %v to i64
  %q = getelementptr inbounds i8, ptr addrspace(3) %base, i64 %w
  store i32 %v, ptr addrspace(3) %q, align 4
  ret void
}
"""
        out = opt(ir, "function(fa-nneg-sext),verify")
        self.assertIn("%z = sext i32 %i to i64", out)
        self.assertIn("%w = zext i32 %v to i64", out)  # 没有 nneg 的 zext 不变
        self.assertNotIn("zext nneg", out)
        before = opt(ir, "function(separate-const-offset-from-gep)")
        after = opt(ir, "function(fa-nneg-sext,separate-const-offset-from-gep)")
        self.assertNotRegex(before, r"i64 1024\b")
        self.assertRegex(after, r"getelementptr inbounds i8, ptr addrspace\(3\) %\w+, i64 1024")

    def test_merge_tail_stores_restores_vectorization(self):
        # 两条分支的第一项 store 留在前驱中，其余项在汇合处；合并后 LSV 能恢复 128 位 store。
        ir = HEAD + """
define void @tail(i1 %c, ptr addrspace(1) %p, i64 %x, i64 %y, i64 %z) {
entry:
  br i1 %c, label %a, label %b
a:
  store i64 %x, ptr addrspace(1) %p, align 16
  br label %join
b:
  store i64 %y, ptr addrspace(1) %p, align 16
  br label %join
join:
  %q = getelementptr i8, ptr addrspace(1) %p, i64 8
  store i64 %z, ptr addrspace(1) %q, align 8
  ret void
}
"""
        merged = opt(ir, "function(fa-merge-tail-stores),verify")
        self.assertEqual(merged.count("store i64"), 2)
        self.assertIn("phi i64", merged)
        self.assertNotIn("store", merged.split("a:")[1].split("join:")[0])
        vectorized = opt(ir, "function(fa-merge-tail-stores,load-store-vectorizer),verify")
        self.assertIn("store <2 x i64>", vectorized)
        self.assertEqual(vectorized.count("\n  store "), 1)
        # 两条路径的对齐保证取较小值，不能人为提高。
        different_align = opt(ir.replace("store i64 %y, ptr addrspace(1) %p, align 16",
                                         "store i64 %y, ptr addrspace(1) %p, align 4"),
                              "function(fa-merge-tail-stores),verify")
        self.assertRegex(different_align, r"store i64 %fa.store, ptr addrspace\(1\) %p, align 4")

    def test_merge_tail_stores_reuses_equivalent_pointer_phi(self):
        # 真实 FA2 模式：两个入边的地址不同，join 已有指针 phi；展平 GEP 需证明与各入值等价。
        ir = HEAD + """
define void @tails(i1 %c, ptr addrspace(1) %p, ptr addrspace(1) %q, i64 %x, i64 %y, i64 %z) {
entry:
  br i1 %c, label %a, label %b
a:
  %a0 = getelementptr i8, ptr addrspace(1) %p, i64 8
  %a1 = getelementptr i8, ptr addrspace(1) %a0, i64 8
  %aflat = getelementptr i8, ptr addrspace(1) %p, i64 16
  store i64 %x, ptr addrspace(1) %aflat, align 16
  br label %join
b:
  %b0 = getelementptr i8, ptr addrspace(1) %q, i64 24
  %b1 = getelementptr i8, ptr addrspace(1) %b0, i64 -8
  %bflat = getelementptr i8, ptr addrspace(1) %q, i64 16
  store i64 %y, ptr addrspace(1) %bflat, align 16
  br label %join
join:
  %base = phi ptr addrspace(1) [ %a1, %a ], [ %b1, %b ]
  %tail = getelementptr i8, ptr addrspace(1) %base, i64 8
  store i64 %z, ptr addrspace(1) %tail, align 8
  ret void
}
"""
        merged = opt(ir, "function(fa-merge-tail-stores),verify")
        self.assertIn("store i64 %fa.store, ptr addrspace(1) %base, align 16", merged)
        vectorized = opt(ir, "function(fa-merge-tail-stores,load-store-vectorizer),verify")
        self.assertIn("store <2 x i64>", vectorized)
        # 仅一个入边的地址不等价时拒绝合并。
        different = opt(ir.replace("%p, i64 16", "%p, i64 32"), "function(fa-merge-tail-stores),verify")
        self.assertNotIn("%fa.store", different)

    def test_merge_tail_stores_rejects_memory_reordering(self):
        ir = HEAD + """
declare void @observe()
define void @tail(i1 %c, ptr addrspace(1) %p, ptr addrspace(1) %q) {
entry:
  br i1 %c, label %a, label %b
a:
  store i32 1, ptr addrspace(1) %p, align 4
  call void @observe()
  br label %join
b:
  store i32 2, ptr addrspace(1) %p, align 4
  br label %join
join:
  ret void
}
"""
        # store 后的调用可能读到原 store，不能把 store 越过调用下沉。
        out = opt(ir, "function(fa-merge-tail-stores),verify")
        self.assertNotIn("fa.store", out)
        self.assertEqual(out.count("store i32"), 2)
        plain = ir.replace("  call void @observe()\n", "")
        for unsafe in (plain.replace("store i32 2, ptr addrspace(1) %p", "store i32 2, ptr addrspace(1) %q"),
                       plain.replace("store i32", "store volatile i32"),
                       plain.replace("store i32 1, ptr addrspace(1) %p, align 4",
                                     "store atomic i32 1, ptr addrspace(1) %p monotonic, align 4")):
            out = opt(unsafe, "function(fa-merge-tail-stores),verify")
            self.assertNotIn("fa.store", out)

    def test_sink_half_converts_only_moves_exact_pure_templates(self):
        ir = HEAD + r'''
define float @converts(i32 %p, float %x) {
entry:
  %lo = call float asm "{.reg .f16 low,high;\0A  mov.b32 {low,high},$1;\0A  cvt.f32.f16 $0, low;}\0A", "=f,r"(i32 %p)
  %hi = call float asm "{.reg .f16 low,high;\0A  mov.b32 {low,high},$1;\0A  cvt.f32.f16 $0, high;}\0A", "=f,r"(i32 %p)
  %other = fmul float %x, 2.0
  %a = fadd float %other, %hi
  %b = fadd float %a, %lo
  ret float %b
}
'''
        out = opt(ir, "function(fa-sink-half-converts),verify")
        self.assertLess(out.index("%other ="), out.index("%hi ="))
        self.assertLess(out.index("%hi ="), out.index("%a ="))
        self.assertLess(out.index("%a ="), out.index("%lo ="))
        self.assertLess(out.index("%lo ="), out.index("%b ="))
        self.assertEqual(out.count("call float asm"), 2)  # 只移动，不改指令或运算次序
        volatile = opt(ir.replace("call float asm", "call float asm sideeffect"),
                       "function(fa-sink-half-converts),verify")
        self.assertLess(volatile.index("%hi ="), volatile.index("%other ="))
        unknown = opt(ir.replace("cvt.f32.f16", "cvt.rn.f32.f16"),
                      "function(fa-sink-half-converts),verify")
        self.assertLess(unknown.index("%hi ="), unknown.index("%other ="))

    def test_preprocess_regcap_is_scoped_and_idempotent(self):
        ir = HEAD + """
define void @flash_bwd_dot_do_o_kernel_test() { ret void }
define void @flash_bwd_dq_dk_dv_main() { ret void }
define void @flash_bwd_dot_do_o_kernel_not_an_entry() { ret void }
!nvvm.annotations = !{!0, !1, !2}
!0 = !{ptr @flash_bwd_dot_do_o_kernel_test, !"kernel", i32 1}
!1 = !{ptr @flash_bwd_dq_dk_dv_main, !"kernel", i32 1}
!2 = !{ptr @flash_bwd_dq_dk_dv_main, !"maxnreg", i32 255}
"""
        out = opt(ir, "fa-preprocess-regcap,fa-preprocess-regcap,verify")
        self.assertEqual(out.count('!"maxnreg", i32 80'), 1)
        self.assertIn('ptr @flash_bwd_dot_do_o_kernel_test, !"maxnreg", i32 80', out)
        self.assertIn('ptr @flash_bwd_dq_dk_dv_main, !"maxnreg", i32 255', out)
        # 目标若已有上限，则替换原值，避免多个冲突标注；其他 key 保留。
        previous = ir.replace('!0 = !{ptr @flash_bwd_dot_do_o_kernel_test, !"kernel", i32 1}',
                             '!0 = !{ptr @flash_bwd_dot_do_o_kernel_test, !"kernel", i32 1, !"maxnreg", i32 112}')
        changed = opt(previous, "fa-preprocess-regcap,verify")
        self.assertNotIn('!"maxnreg", i32 112', changed)
        self.assertIn('!"kernel", i32 1, !"maxnreg", i32 80', changed)
        # 实际 LLVM19 后端输出 .maxnreg，不能只验证 IR 上有文字。
        llc = OPT.with_name("llc")
        ptx = subprocess.run([str(llc), '-march=nvptx64', '-mcpu=sm_86', '-o', '-'],
                             input=out, capture_output=True, text=True, check=True).stdout
        self.assertEqual(ptx.count('.maxnreg 80'), 1)
        self.assertEqual(ptx.count('.maxnreg 255'), 1)

    def test_default_pipeline_edits(self):
        # 两个相邻的 half 加法：O3 的 SLP 合并为 <2 x half>
        ir = HEAD + """
define void @slp(ptr %a, ptr %b) {
  %a1p = getelementptr half, ptr %a, i64 1
  %b1p = getelementptr half, ptr %b, i64 1
  %x0 = load half, ptr %a, align 4
  %x1 = load half, ptr %a1p, align 2
  %s0 = fadd half %x0, 0xH3C00
  %s1 = fadd half %x1, 0xH3C00
  store half %s0, ptr %b, align 4
  store half %s1, ptr %b1p, align 2
  ret void
}
"""

        def o3(*flags, module=ir):
            return subprocess.run([str(OPT), "-mcpu=sm_86", f"-load-pass-plugin={PLUGIN}", *flags,
                                   "-passes=default<O3>", "-S", "-o", "-"],
                                  input=module, capture_output=True, text=True, check=True).stdout
        self.assertIn("<2 x half>", o3())
        self.assertNotIn("<2 x half>", o3("--fa-skip=slp-vectorizer"))  # 原位置跳过
        self.assertIn("<2 x half>", o3("--fa-skip=slp-vectorizer", "--fa-optimizer-last=function(slp-vectorizer)"))
        smem = o3("--fa-pipeline-start=fa-smem-align", module=DEEP).split("@smem = ")[1].split("\n")[0]
        self.assertIn("align 16", smem)  # 扩展点上可以使用本插件的 pass
        bad = subprocess.run([str(OPT), f"-load-pass-plugin={PLUGIN}", "--fa-optimizer-last=function(nope)",
                              "-passes=default<O3>", "-disable-output"], input=ir, capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("--fa-optimizer-last: unknown function pass 'nope'", bad.stderr)

    def test_param_global(self):
        out = opt(PARAM, "function(fa-param-global,infer-address-spaces)")
        kernel, other = out.split("define void @notkernel")
        self.assertIn("store float 1.000000e+00, ptr addrspace(1)", kernel)
        self.assertNotIn("addrspace(1)", other)  # 只处理内核


if __name__ == "__main__":
    unittest.main()
