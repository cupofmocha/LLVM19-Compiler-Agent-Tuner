"""IR-level legality checks for the opt-in scheduling experiments (no GPU)."""
from pathlib import Path
import re
import os
import subprocess
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OPT = ROOT / "toolchain/llvm-19.1.3/bin/opt"
LATEST = HERE / "LATEST"
FOLDER = Path(LATEST.read_text().strip()) if LATEST.exists() else HERE
PLUGIN = Path(os.environ.get("FA_EXPERIMENT_PLUGIN", FOLDER / "build/libFAExperiment.so"))
ASM = 'mma.sync.aligned.m16n8k16.row.col.f32.f16.f16.f32 {$0,$1,$2,$3},{$4,$5,$6,$7},{$8,$9},{$10,$11,$12,$13};'
CONSTRAINTS = '=f,=f,=f,=f,r,r,r,r,r,r,f,f,f,f'


def setUpModule():
    if not OPT.is_file() or not PLUGIN.is_file():
        raise unittest.SkipTest("Build the optional experiment plugin and set FA_EXPERIMENT_PLUGIN, or run experiment.py init")


def run(text, passes, *flags):
    return subprocess.run([str(OPT), f"-load-pass-plugin={PLUGIN}", f"-passes=function({passes}),verify",
        "--fa-exp-function=", *flags, "-S", "-o", "-"], input=text, text=True, capture_output=True, check=True).stdout


def bundle(name, previous=None):
    accum = [f'float %{previous}{i}' if previous else 'float 0.0' for i in range(4)]
    args = ', '.join(['i32 %x'] * 6 + accum)
    return (f'  %{name} = call {{float,float,float,float}} asm sideeffect "{ASM}", "{CONSTRAINTS}"({args})\n' +
            ''.join(f'  %{name}{i} = extractvalue {{float,float,float,float}} %{name}, {i}\n' for i in range(4)))


def mma_ir(chain=False, barrier=False):
    return ('target triple = "nvptx64-nvidia-cuda"\n'
            'declare void @llvm.nvvm.barrier0()\n'
            'define ptx_kernel void @kernel(i32 %x, ptr addrspace(1) %out) {\nentry:\n' +
            bundle('a') + ('  call void @llvm.nvvm.barrier0()\n' if barrier else '') +
            bundle('b', 'a' if chain else None) + bundle('c') +
            '  %s = fadd float %a0, %b0\n  %t = fadd float %s, %c0\n'
            '  store float %t, ptr addrspace(1) %out\n  ret void\n}\n')


class MmaTest(unittest.TestCase):
    def test_clang_nvvm_kernel_annotations(self):
        text = mma_ir().replace('define ptx_kernel', 'define')
        text += '!nvvm.annotations = !{!0}\n!0 = !{ptr @kernel, !"kernel", i32 1}\n'
        out = run(text, "fa-exp-mma-order")
        self.assertLess(out.index('%c = call'), out.index('%a = call'))

    def test_reverse_preserves_math(self):
        text = mma_ir()
        out = run(text, "fa-exp-mma-order")
        self.assertLess(out.index('%c = call'), out.index('%b = call'))
        self.assertLess(out.index('%b = call'), out.index('%a = call'))
        self.assertEqual(out.count('mma.sync.aligned'), 3)
        self.assertEqual(re.findall(r'\w+ = fadd.*', out), re.findall(r'\w+ = fadd.*', text))

    def test_accumulator_chain(self):
        out = run(mma_ir(chain=True), "fa-exp-mma-order")
        self.assertLess(out.index('%a3 = extractvalue'), out.index('%b = call'))
        self.assertIn('float %a0, float %a1, float %a2, float %a3', out)

    def test_barrier_boundary(self):
        out = run(mma_ir(barrier=True), "fa-exp-mma-order")
        bar = out.index('call void @llvm.nvvm.barrier0()')
        self.assertLess(out.index('%a = call'), bar)
        self.assertGreater(out.index('%b = call'), bar)

    def test_memory_clobber_rejected(self):
        out = run(mma_ir().replace(CONSTRAINTS, CONSTRAINTS + ',~{memory}'), "fa-exp-mma-order")
        self.assertLess(out.index('%a = call'), out.index('%b = call'))

    def test_bf16_and_nonmatching_functions_unchanged(self):
        for text, flags in [(mma_ir().replace('f32.f16.f16.f32', 'f32.bf16.bf16.f32'), []),
                             (mma_ir(), ['--fa-exp-function=other'])]:
            out = run(text, "fa-exp-mma-order", *flags)
            self.assertLess(out.index('%a = call'), out.index('%b = call'))

    def test_loop_scope_preserves_straight_code(self):
        out = run(mma_ir(), "fa-exp-mma-order", '--fa-exp-mma-scope=loop')
        self.assertLess(out.index('%a = call'), out.index('%b = call'))

    def test_loop_scope_changes_only_loop_body(self):
        text = mma_ir().replace('  %s = fadd',
            '  br label %loop\nloop:\n  %i = phi i32 [0, %entry], [%next, %loop]\n' +
            bundle('d') + bundle('e') +
            '  %next = add i32 %i, 1\n  %cond = icmp ult i32 %next, %x\n'
            '  br i1 %cond, label %loop, label %exit\nexit:\n  %s = fadd')
        out = run(text, "fa-exp-mma-order", '--fa-exp-mma-scope=loop')
        self.assertLess(out.index('%a = call'), out.index('%b = call'))
        self.assertLess(out.index('%e = call'), out.index('%d = call'))
        out = run(text, "fa-exp-mma-order", '--fa-exp-mma-scope=straight')
        self.assertLess(out.index('%c = call'), out.index('%a = call'))
        self.assertLess(out.index('%d = call'), out.index('%e = call'))

    def test_minimum_bundle_filter(self):
        out = run(mma_ir(), "fa-exp-mma-order", '--fa-exp-mma-min-bundles=4')
        self.assertLess(out.index('%a = call'), out.index('%b = call'))


SINK = '''target triple = "nvptx64-nvidia-cuda"
define ptx_kernel void @kernel(i32 %x, i32 %y, ptr addrspace(1) %p) {
entry:
  %a = add nuw i32 %x, 4
  %b = mul i32 %y, 3
  %c = xor i32 %b, 11
  store volatile i32 %c, ptr addrspace(1) %p
  %d = add i32 %a, %c
  store volatile i32 %d, ptr addrspace(1) %p
  ret void
}
'''


class SinkTest(unittest.TestCase):
    def test_sinks_pure_integer_without_changing_stores(self):
        out = run(SINK, "fa-exp-sink-integers", '--fa-exp-sink-loop-only=false')
        self.assertGreater(out.index('%a = add nuw'), out.index('store volatile i32 %c'))
        self.assertEqual(out.count('store volatile'), 2)
        self.assertIn('%d = add i32 %a, %c', out)

    def test_does_not_move_loads_or_fp_arithmetic(self):
        text = SINK.replace('%a = add nuw i32 %x, 4', '%a = load volatile i32, ptr addrspace(1) %p')
        out = run(text, "fa-exp-sink-integers", '--fa-exp-sink-loop-only=false')
        self.assertLess(out.index('%a = load volatile'), out.index('%b = mul'))

    def test_cross_block_uses_prevent_movement(self):
        text = SINK.replace('  %d = add i32 %a, %c', '  br label %next\nnext:\n  %d = add i32 %a, %c')
        out = run(text, "fa-exp-sink-integers", '--fa-exp-sink-loop-only=false')
        self.assertLess(out.index('%a = add nuw'), out.index('%b = mul'))

    def test_loop_only_does_not_touch_prologue(self):
        out = run(SINK, "fa-exp-sink-integers")
        self.assertLess(out.index('%a = add nuw'), out.index('%b = mul'))


class UnrollTest(unittest.TestCase):
    def loop_ir(self):
        return ('target triple = "nvptx64-nvidia-cuda"\n'
                'declare void @llvm.nvvm.barrier0()\n'
                'define ptx_kernel void @kernel(i32 %x, ptr addrspace(1) %out, i32 %n) {\n'
                'entry:\n  br label %loop\nloop:\n  %i = phi i32 [0, %entry], [%next, %loop]\n' +
                bundle('a') + '  store volatile float %a0, ptr addrspace(1) %out\n'
                '  call void @llvm.nvvm.barrier0()\n  %next = add i32 %i, 1\n'
                '  %c = icmp ult i32 %next, %n\n  br i1 %c, label %loop, label %exit\n'
                'exit:\n  ret void\n}\n')

    def test_small_unroll_retains_one_barrier_per_mma(self):
        # A known trip count can be unrolled without creating a runtime remainder
        # that changes the convergence region of barrier0.
        text = self.loop_ir().replace('icmp ult i32 %next, %n', 'icmp ult i32 %next, 8')
        out = run(text, "fa-exp-unroll-mma", '--fa-exp-unroll-count=2')
        count = out.count('mma.sync.aligned')
        self.assertGreater(count, 1)
        self.assertEqual(count, out.count('call void @llvm.nvvm.barrier0()'))
        self.assertEqual(count, out.count('store volatile float'))

    def test_runtime_convergent_loop_is_not_forced_unsafely(self):
        out = run(self.loop_ir(), "fa-exp-unroll-mma", '--fa-exp-unroll-count=2')
        self.assertEqual(out.count('mma.sync.aligned'), 1)
        self.assertEqual(out.count('call void @llvm.nvvm.barrier0()'), 1)

    def test_loop_without_mma_is_not_unrolled(self):
        out = run(SINK, "fa-exp-unroll-mma")
        self.assertEqual(out.count('store volatile'), 2)

    def test_filter_leaves_loop_alone(self):
        out = run(self.loop_ir(), "fa-exp-unroll-mma", '--fa-exp-function=other')
        self.assertEqual(out.count('mma.sync.aligned'), 1)


class MixedPtxTest(unittest.TestCase):
    @staticmethod
    def module(value):
        names = ['kILi96ELi64ELi64ELb0ELb1ELb0ELb0ELb1ELb1ELb0',
                 'kILi96ELi64ELi64ELb0ELb1ELb0ELb0ELb0ELb1ELb0',
                 'kILi96ELi128ELi64ELb0ELb0ELb0ELb0ELb1ELb1ELb0']
        prefix = '.version 8.0\n.target sm_86\n.address_size 64\n'
        return prefix + ''.join(f'.visible .entry {n}() {{\n // ignored }} comment\n {{ mov.b32 %r1, {value}; }}\n ret;\n}}\n' for n in names)

    def test_preserves_non_target_entry(self):
        import experiment as e
        base, donor = self.module(1), self.module(2)
        result, names = e.mix_entries(base, donor)
        self.assertEqual(len(names), 2)
        entries = e.ptx_entries(result)
        for name, (left, right) in entries.items():
            self.assertIn('mov.b32 %r1, 2;' if name in names else 'mov.b32 %r1, 1;', result[left:right])

    def test_even_only_selection(self):
        import experiment as e
        result, names = e.mix_entries(self.module(1), self.module(2), True)
        self.assertEqual(len(names), 1)
        self.assertEqual(result.count('mov.b32 %r1, 2;'), 1)

    def test_external_call_dependency_rejected(self):
        import experiment as e
        with self.assertRaises(AssertionError):
            e.mix_entries(self.module(1), self.module(2).replace('ret;', 'call.uni helper;\n ret;'))


if __name__ == '__main__':
    unittest.main()
