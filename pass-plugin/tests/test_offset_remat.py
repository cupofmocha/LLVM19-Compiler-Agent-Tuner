"""Address rematerialization: immutable inputs, PHI edges and rejected memory cases."""
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OPT = ROOT / "toolchain/llvm-19.1.3/bin/opt"
PLUGIN = ROOT / "pass-plugin/libFAPasses.so"
IR = '''target triple = "nvptx64-nvidia-cuda"
%P = type { i64 }
declare i32 @llvm.nvvm.read.ptx.sreg.ctaid.y()
define ptx_kernel void @kernel(ptr nocapture readonly byval(%P) %p, ptr addrspace(1) %base, i1 %c) {
entry:
  %id = call i32 @llvm.nvvm.read.ptx.sreg.ctaid.y()
  %z = zext i32 %id to i64
  %stride = load i64, ptr %p, align 8
  %off = mul i64 %z, %stride
  %addr = getelementptr i8, ptr addrspace(1) %base, i64 %off
  store volatile i8 1, ptr addrspace(1) %addr
  br i1 %c, label %late, label %out
late:
  store volatile i8 2, ptr addrspace(1) %addr
  br label %out
out:
  ret void
}
'''


def run(ir, *extra):
    return subprocess.run([str(OPT), f"-load-pass-plugin={PLUGIN}",
        "-passes=function(fa-offset-remat),verify", *extra, "-S", "-o", "-"],
        input=ir, text=True, capture_output=True, check=True).stdout


class OffsetRematTest(unittest.TestCase):
    def test_recomputes_only_at_late_use(self):
        out = run(IR)
        late = out.split("late:")[1].split("out:")[0]
        self.assertIn("%off.offset.remat = mul i64", late)
        self.assertIn("load i64, ptr %p", late)
        self.assertEqual(out.count("store volatile i8"), 2)

    def test_parameter_reload_can_be_disabled(self):
        out = run(IR, "--fa-offset-remat-reload-params=false")
        self.assertEqual(out.count("load i64"), 1)
        self.assertIn("%off.offset.remat = mul i64", out)

    def test_mutable_or_volatile_loads_are_not_cloned(self):
        for ir in [IR.replace("nocapture readonly byval", "byval"),
                   IR.replace("nocapture readonly byval", "readonly byval"),
                   IR.replace("load i64", "load volatile i64")]:
            self.assertNotIn("offset.remat", run(ir))

    def test_ordinary_global_loads_are_not_cloned(self):
        ir = IR.replace("%stride = load i64, ptr %p", "%stride = load i64, ptr addrspace(1) %base")
        self.assertNotIn("offset.remat", run(ir))

    def test_phi_edge_and_filter(self):
        ir = IR.replace("  store volatile i8 2, ptr addrspace(1) %addr\n", "")
        ir = ir.replace("out:\n  ret void", "out:\n  %a = phi ptr addrspace(1) [ %addr, %entry ], [ %addr, %late ]\n  store volatile i8 3, ptr addrspace(1) %a\n  ret void")
        out = run(ir)
        self.assertIn("%addr.offset.remat", out.split("late:")[1])
        self.assertNotIn("offset.remat", run(ir, "--fa-offset-remat-function=unrelated"))

    def test_chain_budget(self):
        self.assertNotIn("offset.remat", run(IR, "--fa-offset-remat-max-chain=1"))

    def test_axis_and_field_filters(self):
        self.assertIn("offset.remat", run(IR, "--fa-offset-remat-axis=y", "--fa-offset-remat-fields=0"))
        self.assertNotIn("offset.remat", run(IR, "--fa-offset-remat-axis=x"))
        self.assertNotIn("offset.remat", run(IR, "--fa-offset-remat-fields=32,40"))

    def test_reproducible_ir(self):
        self.assertEqual(run(IR), run(IR))

    def test_nonmatching_function_is_unchanged(self):
        baseline = subprocess.run([str(OPT), "-passes=verify", "-S", "-o", "-"],
            input=IR, text=True, capture_output=True, check=True).stdout
        self.assertEqual(baseline, run(IR, "--fa-offset-remat-function=unrelated"))


if __name__ == "__main__":
    unittest.main()
