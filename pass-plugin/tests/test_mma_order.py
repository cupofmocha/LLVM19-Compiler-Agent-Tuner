"""Independent BF16 MMA scheduling, accumulator dependencies and hard boundaries."""
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OPT = ROOT / "toolchain/llvm-19.1.3/bin/opt"
PLUGIN = ROOT / "pass-plugin/libFAPasses.so"
ASM = 'mma.sync.aligned.m16n8k16.row.col.f32.bf16.bf16.f32 {$0,$1,$2,$3},{$4,$5,$6,$7},{$8,$9},{$10,$11,$12,$13};'
CONSTRAINTS = '=f,=f,=f,=f,r,r,r,r,r,r,f,f,f,f'


def bundle(name, dependency=None):
    accum = [f'float %{dependency}{i}' if dependency else 'float 0.0' for i in range(4)]
    args = ', '.join(['i32 %x'] * 6 + accum)
    return (f'  %{name} = call {{float,float,float,float}} asm sideeffect "{ASM}", "{CONSTRAINTS}"({args})\n' +
            ''.join(f'  %{name}{i} = extractvalue {{float,float,float,float}} %{name}, {i}\n' for i in range(4)))


def ir(chain=False, barrier=False):
    return ('target triple = "nvptx64-nvidia-cuda"\n'
            'declare void @llvm.nvvm.barrier0()\n'
            'define ptx_kernel void @kernel(i32 %x, ptr addrspace(1) %out) {\nentry:\n' +
            bundle('a') + ('  call void @llvm.nvvm.barrier0()\n' if barrier else '') +
            bundle('b', 'a' if chain else None) + bundle('c') +
            '  %s = fadd float %a0, %b0\n  %t = fadd float %s, %c0\n'
            '  store float %t, ptr addrspace(1) %out\n  ret void\n}\n')


def run(text, *args):
    return subprocess.run([str(OPT), f'-load-pass-plugin={PLUGIN}', '-passes=function(fa-mma-order),verify',
        *args, '-S', '-o', '-'], input=text, text=True, capture_output=True, check=True).stdout


class MmaOrderTest(unittest.TestCase):
    def test_independent_reverse(self):
        out = run(ir())
        self.assertLess(out.index('%c = call'), out.index('%b = call'))
        self.assertLess(out.index('%b = call'), out.index('%a = call'))
        self.assertEqual(out.count('mma.sync.aligned'), 3)

    def test_accumulator_dependencies(self):
        out = run(ir(chain=True))
        self.assertLess(out.index('%c = call'), out.index('%a = call'))
        self.assertLess(out.index('%a3 = extractvalue'), out.index('%b = call'))
        self.assertIn('float %a0, float %a1, float %a2, float %a3', out)

    def test_barrier_is_a_boundary(self):
        out = run(ir(barrier=True))
        bar = out.index('call void @llvm.nvvm.barrier0()')
        self.assertLess(out.index('%a = call'), bar)
        self.assertGreater(out.index('%b = call'), bar)
        self.assertGreater(out.index('%c = call'), bar)

    def test_memory_clobber_rejected(self):
        out = run(ir().replace(CONSTRAINTS, CONSTRAINTS + ',~{memory}'))
        self.assertLess(out.index('%a = call'), out.index('%b = call'))
        self.assertLess(out.index('%b = call'), out.index('%c = call'))

    def test_mode_and_function_filter(self):
        out = run(ir(), '--fa-mma-order-mode=rotate', '--fa-mma-order-rotate=1')
        self.assertLess(out.index('%b = call'), out.index('%c = call'))
        self.assertLess(out.index('%c = call'), out.index('%a = call'))
        out = run(ir(), '--fa-mma-order-function=other')
        self.assertLess(out.index('%a = call'), out.index('%b = call'))


if __name__ == '__main__':
    unittest.main()
