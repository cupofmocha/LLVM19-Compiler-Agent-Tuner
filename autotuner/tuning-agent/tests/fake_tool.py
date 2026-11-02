"""假编译器阶段：输出 = 输入 + 本阶段 flag（确定性），用于无 GPU 的端到端测试。

FAKE_KILL="<信号编号>:<标记文件>"：标记文件存在时删除它，然后用该信号杀掉自己（模拟内存不足被杀或编译器崩溃，只发生一次）。
"""
import os
import sys
import time

if os.environ.get("FAKE_KILL"):
    signum, marker = os.environ["FAKE_KILL"].split(":", 1)
    if os.path.exists(marker):
        os.remove(marker)
        os.kill(os.getpid(), int(signum))

stage, args = sys.argv[1], sys.argv[2:]
if "--version" in args:
    print(f"fake-{stage} 1.0")
    sys.exit(0)
if "-disable-output" in args:
    sys.exit(0)
out = args[args.index("-o") + 1]
inp = next(a for a in args if not a.startswith("-") and a != out)
flags = sorted(a for a in args if a.startswith("--"))
if stage == "opt":
    time.sleep(0.3)  # 模拟昂贵阶段
if "--inline-threshold=2000" in flags:
    sys.exit("simulated compiler crash")
text = open(inp).read() + f"\n{stage}: {' '.join(flags)}"
if stage == "llc":
    text += "\n\tld.global.v4 a\n\tmma.sync b\n\tadd.s32 c"
open(out, "w").write(text)
if stage == "ptxas":
    print(f"ptxas info    : Used {232 if '--maxrregcount=232' in flags else 255} registers")
    print("    0 bytes stack frame, 0 bytes spill stores, 0 bytes spill loads")
