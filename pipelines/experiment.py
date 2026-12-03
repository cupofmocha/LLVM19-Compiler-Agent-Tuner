"""流水线顺序实验：在调优结果（search 的推荐 flag）上改变 opt 的 pass 顺序，看能否超过 nvcc。

  pipelines/experiment.py compile KERNEL [--jobs 8]   只用 CPU：生成候选流水线、编译、统计 SASS
  pipelines/experiment.py regs KERNEL [--jobs 8]      只用 CPU：在调优结果和 lsv+slp 上试 32 位共享指针与
                                                       llc/ptxas 的寄存器选项（先运行 compile）
  pipelines/experiment.py measure KERNEL [--top 3] [--only REGEX] [--set regs]
                                                       GPU：筛选（对调优结果 1 次），前 top 个确认
                                                       （对调优结果用 agent 的门限，并与 nvcc 直接比较）；
                                                       --only 只测名称匹配的候选；--set regs 测 regs 的候选

候选：把 default<O3> 展开为显式流水线（tree.expand），把 slp-vectorizer 从原位置移到更晚的位置，
后面接保持访存宽度的 pass。bwd64 的 SASS 对比显示：调优结果（--slp-max-vf=1，原位置不做 SLP）有
880 条 16 位共享内存存储，nvcc 没有；在 O3 之后再做一次 SLP 可以全部消除，但全局存储变窄。
所用 flag：推荐的 opt/llc/ptxas flag，去掉关闭 SLP 的 flag（SLP 的位置由流水线决定）。
结果在 LLVM19_kernel_results/pipeline-experiment/<kernel>/，编译产物在 autotuner/build/.../pipelines/。
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import yaml  # noqa: E402

import optagent  # noqa: E402
import tree  # noqa: E402
from agent.evaluation import EvalError, run_evaluator  # noqa: E402
from agent.spec import Project, sha256_file  # noqa: E402
from agent.tuner import gate  # noqa: E402

OPT = optagent.fa_toolchain.BIN / "opt"
LLC = optagent.fa_toolchain.BIN / "llc"
PTXAS = "/usr/bin/ptxas"
SLP_OFF = re.compile(r"^--(slp-max-vf=1|vectorize-slp=(false|0))$")
# agent 推荐中的流水线选择（插件参数，见 discovery.yaml 的 pipelines）：这里的实验自己改流水线，只用其中的 flag
PIPELINE_ARG = re.compile(r"^(-load-pass-plugin=|--fa-)")
# SLP 之后（或之前）接的块：保持或恢复访存向量宽度
BLOCKS = {
    "slp": ["slp-vectorizer"],
    "slp+vc": ["slp-vectorizer", "vector-combine", "instcombine"],
    "slp+lsv": ["slp-vectorizer", "load-store-vectorizer"],
    "slp+vc+lsv": ["slp-vectorizer", "vector-combine", "instcombine", "load-store-vectorizer"],
    "lsv+slp": ["load-store-vectorizer", "slp-vectorizer"],
    "slp+cse+lsv": ["slp-vectorizer", "early-cse<memssa>", "load-store-vectorizer", "instcombine"],
    # 以下取自同组 xjl-llvmthesis 的 LLM 配方（O3 之后的 pass），接在 lsv+slp 上：目标是降低寄存器压力或加宽访存
    "lsv+slp+sink": ["load-store-vectorizer", "slp-vectorizer", "loop-sink"],
    "lsv+slp+slsr": ["load-store-vectorizer", "slp-vectorizer", "slsr", "nary-reassociate", "instcombine"],
    "unroll128+lsv+slp": ["loop-unroll<O3;full-unroll-max=128>", "load-store-vectorizer", "slp-vectorizer"],
    "align+lsv+slp": ["infer-alignment", "alignment-from-assumptions", "load-store-vectorizer", "slp-vectorizer"],
    "all": ["infer-alignment", "alignment-from-assumptions", "loop-unroll<O3;full-unroll-max=128>",
            "load-store-vectorizer", "slp-vectorizer", "slsr", "nary-reassociate", "instcombine", "loop-sink"],
}
# regs 命令：降低寄存器压力的后端选项。两个内核都用满 255 个寄存器，溢出来自代码本身的寄存器压力。
REG_BASES = {"O3": "O3-tuned", "lsv+slp": "D-module-end:lsv+slp"}
# 共享/局部/常量内存用 32 位指针（nvcc 也是）；LLVM 默认 64 位，每个共享内存地址占两个寄存器。
# 前端与 opt/llc 必须一致（数据布局不同）；discovery.yaml 按目标特性类选项排除了它，所以 agent 没试过。
PTR32 = {"frontend": ["-fcuda-short-ptr"], "opt": ["--nvptx-short-ptr"], "llc": ["--nvptx-short-ptr"]}
REG_LLC = {"": [], "sched4reg": ["--nvptx-sched4reg"], "hybrid": ["--pre-RA-sched=list-hybrid"],
           "ilp": ["--pre-RA-sched=list-ilp"]}
REG_PTXAS = {"": [], **{f"rul{n}": [f"--register-usage-level={n}"] for n in (0, 2, 8, 10)}}


def setup(stem):
    cfg = yaml.safe_load((HERE.parent / "discovery.yaml").read_text())
    run = optagent.Run(cfg, optagent.fa_kernels.parse(stem))
    report = next((run.dir / "search" / "reports" / stem).glob("*/recommendation.json"))
    rec = json.loads(report.read_text())
    rec["flags"] = {st: [f for f in flags if not PIPELINE_ARG.match(f)] for st, flags in rec["flags"].items()}
    out = optagent.RESULTS / "pipeline-experiment" / stem
    build = optagent.fa_build.BUILD / stem / "pipelines"
    out.mkdir(parents=True, exist_ok=True)
    build.mkdir(parents=True, exist_ok=True)
    return run, rec, report.parent / "recommended.cubin", out, build


def candidates(raw, flags):
    """[(名称, 流水线文本, opt flag)]：两个对照 + SLP 的 4 个位置 x BLOCKS 中的每个块。"""
    free = [f for f in flags if not SLP_OFF.match(f)]
    o3 = tree.expand(OPT, raw, flags=free)
    (path, i), = tree.find(o3, "slp-vectorizer")
    kids = tree.children_at(o3, path)
    after = lambda base: next(j for j, n in enumerate(kids) if n.base == base and j > i)  # noqa: E731
    positions = {"A-after-unroll": after("loop-unroll") + 1, "B-before-licm": after("loop-mssa"),
                 "C-function-end": len(kids)}
    out = [("O3-tuned", tree.serialize(o3), flags), ("O3-slp-in-place", tree.serialize(o3), free)]
    without = tree.delete(o3, path, i)
    for pos, index in positions.items():
        for block, passes in BLOCKS.items():
            nodes = tree.insert(without, path, index - 1, [tree.Node(p) for p in passes])  # 删除 SLP 后下标减一
            out.append((f"{pos}:{block}", tree.serialize(nodes), free))
    verify = len(without) - 1 if without[-1].name == "verify" else len(without)  # 模块末尾（verify 之前）
    for block, passes in BLOCKS.items():
        nodes = tree.insert(without, (), verify, [tree.Node("function", tuple(tree.Node(p) for p in passes))])
        out.append((f"D-module-end:{block}", tree.serialize(nodes), free))
    return out


def compile_one(raw, build, rec, name, pipeline, opt_flags):
    key = hashlib.sha256(json.dumps([pipeline, opt_flags, rec["flags"]]).encode()).hexdigest()[:16]
    base = build / key
    return _build({"name": name, "pipeline": pipeline, "opt_flags": opt_flags}, base.with_suffix(".cubin"),
                  [[str(OPT), f"-passes={pipeline}", *opt_flags, str(raw), "-o", f"{base}.bc"],
                   *_backend(f"{base}.bc", f"{base}.ptx", base.with_suffix(".cubin"), rec["flags"])])


def backend_one(bc, build, flags, name, base_name):
    """复用 opt 的输出 bc，只用另一组 llc/ptxas flag 重跑后端。"""
    base = build / hashlib.sha256(json.dumps([str(bc), flags]).encode()).hexdigest()[:16]
    return _build({"name": name, "base": base_name, "llc_flags": flags.get("llc", []),
                   "ptxas_flags": flags.get("ptxas", [])}, base.with_suffix(".cubin"),
                  _backend(bc, f"{base}.ptx", base.with_suffix(".cubin"), flags))


def _backend(bc, ptx, cubin, flags):
    return ([str(LLC), "-O3", "-march=nvptx64", "-mcpu=sm_86", "-mattr=+ptx80", *flags.get("llc", []), str(bc), "-o", ptx],
            [PTXAS, "-arch=sm_86", "-O3", *flags.get("ptxas", []), ptx, "-o", str(cubin)])


def _build(row, cubin, cmds):
    start = time.monotonic()
    try:
        if not cubin.exists():
            for cmd in cmds:
                subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=1800)
    except subprocess.SubprocessError as exc:
        cubin.unlink(missing_ok=True)
        return {**row, "error": (getattr(exc, "stderr", None) or str(exc)).strip()[-300:]}
    return {**row, "cubin": str(cubin),
            "sha": sha256_file(cubin), "seconds": round(time.monotonic() - start, 1), **sass_metrics(cubin)}


def sass_metrics(cubin):
    """全部内核函数合计：指令数、16 位共享存储、全部共享存储、128 位全局存储、全部全局存储、溢出、栈。"""
    sass = subprocess.run(["cuobjdump", "-sass", str(cubin)], capture_output=True, text=True).stdout
    ops = collections.Counter(m.group(1) for m in re.finditer(
        r"^\s+/\*[0-9a-f]{4}\*/\s+(?:@!?U?P\w+\s+)?([A-Z0-9_.]+)", sass, re.M))
    res = subprocess.run(["cuobjdump", "--dump-resource-usage", str(cubin)], capture_output=True, text=True).stdout
    count = lambda pred: sum(n for o, n in ops.items() if pred(o.split(".")))  # noqa: E731
    return {"instructions": sum(ops.values()), "sts16": ops["STS.U16"], "sts": count(lambda o: o[0] == "STS"),
            "stg128": count(lambda o: o[0] == "STG" and "128" in o), "stg": count(lambda o: o[0] == "STG"),
            "spill_ld": count(lambda o: o[0] == "LDL"), "spill_st": count(lambda o: o[0] == "STL"),
            "stack": sum(int(s) for s in re.findall(r"STACK:(\d+)", res))}


def compile_all(stem, jobs):
    run, rec, tuned, out, build = setup(stem)
    raw = run.raw()
    cands = candidates(raw, rec["flags"].get("opt", []))
    print(f"{stem}: {len(cands)} candidate pipelines, {jobs} parallel compiles")
    with ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(lambda c: compile_one(raw, build, rec, *c), cands))
    ref = {"tuned": {"cubin": str(tuned), "sha": sha256_file(tuned), **sass_metrics(tuned)}}
    nvcc, _ = optagent.fa_build.nvcc_cubin(run.kernel)
    ref["nvcc"] = {"cubin": str(nvcc), "sha": sha256_file(nvcc), **sass_metrics(nvcc)}
    (out / "candidates.json").write_text(json.dumps({"kernel": stem, "flags": rec["flags"], "reference": ref,
                                                     "candidates": rows}, indent=1) + "\n")
    show_rows(ref, rows)


def compile_regs(stem, jobs):
    """REG_BASES 的每个流水线 x（64 位、32 位共享指针）各跑一次 opt，再在其输出上试 llc/ptxas 选项的组合。"""
    run, rec, tuned, out, build = setup(stem)
    ref = json.loads((out / "candidates.json").read_text())["reference"]  # 需要先运行 compile
    frontend = tuple(run.cfg.get("frontend_flags") or ())
    bases = []
    for ptr32 in (False, True):
        raw = optagent.fa_build.raw_bitcode(run.kernel, frontend + tuple(PTR32["frontend"])) if ptr32 else run.raw()
        extra = {stage: PTR32[stage] if ptr32 else [] for stage in ("opt", "llc")}
        flags = {**rec["flags"], "llc": [*rec["flags"].get("llc", []), *extra["llc"]]}
        named = {name: (pipeline, opt) for name, pipeline, opt in candidates(raw, [*rec["flags"].get("opt", []), *extra["opt"]])}
        for label, name in REG_BASES.items():
            bases.append((label + ("/ptr32" if ptr32 else ""), raw, flags, *named[name]))
    with ThreadPoolExecutor(jobs) as pool:
        base_rows = list(pool.map(lambda b: compile_one(b[1], build, {"flags": b[2]}, b[0], b[3], b[4]), bases))
        grid = [(row, flags, " ".join(filter(None, (row["name"], llc, ptxas))),
                 {**flags, "llc": [*flags.get("llc", []), *REG_LLC[llc]], "ptxas": [*flags.get("ptxas", []), *REG_PTXAS[ptxas]]})
                for row, (_, _, flags, _, _) in zip(base_rows, bases) if "error" not in row
                for llc in REG_LLC for ptxas in REG_PTXAS if llc or ptxas]
        print(f"{stem}: {len(bases)} opt runs, {len(grid)} llc/ptxas variants, {jobs} parallel compiles")
        rows = list(pool.map(lambda g: backend_one(Path(g[0]["cubin"]).with_suffix(".bc"), build, g[3], g[2], g[0]["name"]),
                             grid))
    (out / "candidates-regs.json").write_text(json.dumps({"kernel": stem, "flags": rec["flags"], "reference": ref,
                                                          "candidates": [*base_rows, *rows]}, indent=1) + "\n")
    show_rows(ref, [*base_rows, *rows])


def show_rows(ref, rows):
    """SASS 统计表；与调优结果或所在基础（base）的二进制相同的行加标记。"""
    show = ("instructions", "sts16", "sts", "stg128", "stg", "spill_ld", "spill_st", "stack")
    shas = {r["name"]: r.get("sha") for r in rows}
    print(f"{'':30}" + "".join(f"{k:>13}" for k in show))
    for name, r in [*ref.items(), *((r["name"], r) for r in rows)]:
        if "error" in r:
            print(f"{name:30} failed: {r['error'][:100]}")
            continue
        same = (" = tuned" if r["sha"] == ref["tuned"]["sha"] and name != "tuned"
                else " = base" if r.get("base") and r["sha"] == shas.get(r["base"]) else "")
        print(f"{name:30}" + "".join(f"{r[k]:>13}" for k in show) + same)


def measure(stem, top, only=None, group=None):
    run, rec, tuned, out, build = setup(stem)
    data = json.loads((out / f"candidates{'-' + group if group else ''}.json").read_text())
    base = Project(run.base_path)
    policy = base.policy
    seen = optagent.search_shapes(base, rec["evidence"])
    nvcc = data["reference"]["nvcc"]["cubin"]
    distinct = {}
    for r in data["candidates"]:  # 同一 cubin 只测一次
        if "error" not in r and r["sha"] != data["reference"]["tuned"]["sha"] and (not only or re.search(only, r["name"])):
            distinct.setdefault(r["sha"], r)
    results = {"kernel": stem, "set": group, "only": only, "screen": {}, "confirmed": {}}

    def evaluate(cand, against, profile, rounds, path):
        try:
            return run_evaluator(base, stem, cand, against, profile, rounds, path)
        except EvalError as exc:
            return {"error": str(exc), "kind": exc.kind}

    with optagent.gpu_turn("nvcc"):
        run.require_idle_gpu(base)
        print(f"{stem}: screening {len(distinct)} distinct binaries against the tuned build")
        for sha, r in distinct.items():
            res = evaluate(r["cubin"], str(tuned), policy["search_profile"], policy["search_rounds"],
                           out / "screen" / f"{sha[:16]}.json")
            results["screen"][r["name"]] = res.get("geomean") or res.get("error")
            print(f"  {r['name']:30} vs tuned " + (f"{res['geomean']:.4f}x" if "geomean" in res else res["error"][:80]))
        ranked = sorted((r for r in distinct.values() if isinstance(results["screen"][r["name"]], float)),
                        key=lambda r: -results["screen"][r["name"]])[:top]
        for r in ranked:
            entry = {}
            for label, against in (("vs_tuned", str(tuned)), ("vs_nvcc", nvcc)):
                runs = [evaluate(r["cubin"], against, policy["holdout_profile"], policy["confirm_rounds"],
                                 out / "confirm" / f"{r['sha'][:16]}-{label}-{i + 1}.json")
                        for i in range(policy["confirmations"])]
                entry[label] = gate(policy, runs, seen)
            results["confirmed"][r["name"]] = entry
            t, n = entry["vs_tuned"], entry["vs_nvcc"]
            print(f"  confirm {r['name']:22} vs tuned {t['geomean'] or 0:.4f}x ({'passed' if t['passed'] else 'not passed'})"
                  f", vs nvcc {n['geomean'] or 0:.4f}x" + (f" — {t['reasons'][0]}" if t["reasons"] else ""))
    suffix = (f"-{group}" if group else "") + (f"-{hashlib.sha256(only.encode()).hexdigest()[:8]}" if only else "")
    (out / f"results{suffix}.json").write_text(json.dumps(results, indent=1, default=str) + "\n")  # 部分测量不覆盖完整结果


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("compile", "regs", "measure"))
    parser.add_argument("kernel")
    parser.add_argument("--jobs", type=int, default=8)
    parser.add_argument("--top", type=int, default=3)
    parser.add_argument("--only", help="measure: 只测名称匹配这个正则的候选")
    parser.add_argument("--set", choices=("regs",), help="measure: 测 regs 命令的候选（candidates-regs.json）")
    args = parser.parse_args()
    if args.command == "compile":
        compile_all(args.kernel, args.jobs)
    elif args.command == "regs":
        compile_regs(args.kernel, args.jobs)
    else:
        measure(args.kernel, args.top, args.only, args.set)


if __name__ == "__main__":
    main()
