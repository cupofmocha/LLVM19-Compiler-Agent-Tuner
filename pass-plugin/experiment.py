"""用插件（libFAPasses.so）编译 FA2 内核文件，与 lsv+slp（目前最好的 LLVM 构建）和 nvcc 比较。

  experiment.py compile KERNEL [--jobs 4]      只用 CPU：编译各变体，统计 SASS
  experiment.py backend KERNEL --base 变体      只用 CPU：同一 opt 输出，换 llc 的指令调度器（BACKEND）
  experiment.py measure KERNEL [--only REGEX] [--top N]  GPU：对 lsv+slp 筛选一次，再确认（默认全部）
                                               （对 lsv+slp 用 agent 的门限，并与 nvcc 直接比较）

变体都基于 fa-option-agent 的推荐 flag 与 pipeline-experiment 的流水线（只读使用那边的代码与结果）：
  late:param       最后的 lsv+slp 之前加 fa-param-global、infer-address-spaces、fa-flatten-gep（全局存储合并为 128 位）
  late:all         再加 fa-smem-align（开头）与 fa-deep-align（共享内存访存的对齐）
  early+late:all   在内联（cgscc）之后也运行 fa-param-global、infer-address-spaces、fa-deep-align，
                   使 O3 后续的 pass 都能利用地址空间与对齐
  O3+early+late    同上，但基于调优结果的 O3 流水线（不做 lsv+slp）
  late:all+mask    late:all，最后的块先运行 fa-mask-select（causal 遮蔽改为选择）
  late:all+sink    late:all，最后的块先运行 fa-phi-sink（越界清零的加载在汇合处保持完整）
  late:all+mask+sink  两者都运行
  late:all+sink+cfg   fa-phi-sink 之后运行 simplifycfg（无效：内层条件已被提前，SimplifyCFG 不合并）
  late:all+sink+merge fa-phi-sink + fa-merge-guards（每个越界检查的加载只有一个条件，ptxas 生成带谓词的加载）
  late:all+mask+sink+merge  再加 fa-mask-select
  late:all+ifcvt+sink+merge fa-if-convert（通用 if 转换，遮蔽链变为 select）+ fa-phi-sink + fa-merge-guards
  late:all+ifcvt+sink+ic+merge  同上，fa-phi-sink 之后运行 instcombine：下沉后留下的 (x & 0xffff) | (x & 0xffff0000)
                   （dot_do_o 每个 128 位加载 8 对，ptxas 不化简）折叠为 x
compile 与 measure 都可以用 --only REGEX 只处理名称匹配的变体（compile 只替换这些变体的行）。
结果在 results/<kernel>/，编译产物在 fa-option-agent/autotuner/build/.../pass-plugin/<插件 sha>/。
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
AGENT = HERE.parent
sys.path.insert(0, str(AGENT))
sys.path.insert(0, str(AGENT / "pipelines"))
import optagent  # noqa: E402
import tree  # noqa: E402
from agent.evaluation import EvalError, run_evaluator  # noqa: E402
from agent.spec import Project  # noqa: E402
from agent.tuner import gate  # noqa: E402

spec = importlib.util.spec_from_file_location("pipeline_experiment", AGENT / "pipelines" / "experiment.py")
pexp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pexp)

PLUGIN = HERE / "libFAPasses.so"
TAIL = "function(load-store-vectorizer,slp-vectorizer)"
EARLY = ("fa-param-global", "infer-address-spaces", "fa-deep-align")
LATE = EARLY + ("fa-flatten-gep",)  # 展平放在向量化之前（instcombine 会重新合并 GEP）


def variants(cands):
    """[(名称, 流水线, opt flag)]。cands：pipeline-experiment 的候选（取 lsv+slp 与 O3-tuned）。"""
    lsv = next(r for r in cands if r["name"] == "D-module-end:lsv+slp")
    o3 = next(r for r in cands if r["name"] == "O3-tuned")
    plugin = [f"-load-pass-plugin={PLUGIN}"]

    def late(pipeline, passes, tail=TAIL):
        assert pipeline.count(tail) == 1 or tail is None
        block = f"function({','.join(passes)},load-store-vectorizer,slp-vectorizer)"
        return pipeline.replace(tail, block) if tail else pipeline.replace(",verify", f",{block},verify")

    def early(pipeline):
        nodes = tree.parse(pipeline)
        i = next(i for i, n in enumerate(nodes) if n.base == "cgscc")
        return tree.serialize(tree.insert(nodes, (), i + 1, [tree.Node("function", tuple(tree.Node(p) for p in EARLY))]))

    o3_late = o3["pipeline"].replace(",verify", f",function({','.join(LATE)},load-store-vectorizer),verify")
    return [
        ("late:param", late(lsv["pipeline"], ("fa-param-global", "infer-address-spaces", "fa-flatten-gep")), lsv["opt_flags"] + plugin),
        ("late:all", "fa-smem-align," + late(lsv["pipeline"], LATE), lsv["opt_flags"] + plugin),
        ("early+late:all", "fa-smem-align," + early(late(lsv["pipeline"], LATE)), lsv["opt_flags"] + plugin),
        ("late:all+mask", "fa-smem-align," + late(lsv["pipeline"], ("fa-mask-select",) + LATE), lsv["opt_flags"] + plugin),
        ("late:all+sink", "fa-smem-align," + late(lsv["pipeline"], ("fa-phi-sink",) + LATE), lsv["opt_flags"] + plugin),
        ("late:all+mask+sink", "fa-smem-align," + late(lsv["pipeline"], ("fa-mask-select", "fa-phi-sink") + LATE),
         lsv["opt_flags"] + plugin),
        # simplifycfg：下沉后两层边界检查只剩空分支，可以合并为一个条件（nvcc 每个加载一个谓词）
        ("late:all+sink+cfg", "fa-smem-align," + late(lsv["pipeline"], ("fa-phi-sink", "simplifycfg") + LATE),
         lsv["opt_flags"] + plugin),
        ("late:all+sink+merge", "fa-smem-align," + late(lsv["pipeline"], ("fa-phi-sink", "fa-merge-guards") + LATE),
         lsv["opt_flags"] + plugin),
        ("late:all+ifcvt+sink+merge",
         "fa-smem-align," + late(lsv["pipeline"], ("fa-if-convert", "fa-phi-sink", "fa-merge-guards") + LATE),
         lsv["opt_flags"] + plugin),
        ("late:all+ifcvt+sink+ic+merge",
         "fa-smem-align," + late(lsv["pipeline"],
                                 ("fa-if-convert", "fa-phi-sink", "instcombine", "fa-merge-guards") + LATE),
         lsv["opt_flags"] + plugin),
        ("late:all+mask+sink+merge",
         "fa-smem-align," + late(lsv["pipeline"], ("fa-mask-select", "fa-phi-sink", "fa-merge-guards") + LATE),
         lsv["opt_flags"] + plugin),
        ("O3+early+late", "fa-smem-align," + early(o3_late), o3["opt_flags"] + plugin),
    ]


def paths(stem):
    run, rec, tuned, exp_out, _ = pexp.setup(stem)
    sha = hashlib.sha256(PLUGIN.read_bytes()).hexdigest()[:12]  # 插件变化后重新编译
    build = optagent.fa_build.BUILD / stem / "pass-plugin" / sha
    out = HERE / "results" / stem
    build.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    return run, rec, tuned, exp_out, build, out


def compile_all(stem, jobs, only=None):
    run, rec, tuned, exp_out, build, out = paths(stem)
    exp = json.loads((exp_out / "candidates.json").read_text())
    raw = run.raw()
    vs = [v for v in variants(exp["candidates"]) if not only or re.search(only, v[0])]
    print(f"{stem}: {len(vs)} plugin variants, {jobs} parallel compiles")
    with ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(lambda v: pexp.compile_one(raw, build, rec, *v), vs))
    if only and (out / "candidates.json").exists():  # 只编译了部分变体：保留其他变体的行
        names = {r["name"] for r in rows}
        old = json.loads((out / "candidates.json").read_text())["candidates"]
        rows = [r for r in old if r["name"] not in names] + rows
    ref = dict(exp["reference"])
    lsv = next(r for r in exp["candidates"] if r["name"] == "D-module-end:lsv+slp")
    ref["lsv+slp"] = {k: lsv[k] for k in lsv if k not in ("pipeline", "opt_flags", "name")}
    (out / "candidates.json").write_text(json.dumps({"kernel": stem, "flags": rec["flags"], "plugin": str(PLUGIN),
                                                     "reference": ref, "candidates": rows}, indent=1) + "\n")
    pexp.show_rows(ref, rows)


# backend 命令：只换 llc 的指令调度器（PTX 中的指令顺序），opt 的输出复用
BACKEND = {"list-ilp": ["--pre-RA-sched=list-ilp"], "list-hybrid": ["--pre-RA-sched=list-hybrid"],
           "list-burr": ["--pre-RA-sched=list-burr"], "sched4reg": ["--nvptx-sched4reg"]}


def compile_backend(stem, base_name, jobs):
    """在 candidates.json 中加入 base_name 的各后端变体（替换之前同一基础的后端变体）。"""
    run, rec, tuned, exp_out, build, out = paths(stem)
    data = json.loads((out / "candidates.json").read_text())
    base = next(r for r in data["candidates"] if r["name"] == base_name)
    bc = Path(base["cubin"]).with_suffix(".bc")
    grid = [(f"{base_name} {label}", {**rec["flags"], "llc": [*rec["flags"].get("llc", []), *flags]})
            for label, flags in BACKEND.items()]
    print(f"{stem}: {len(grid)} llc scheduler variants of {base_name}")
    with ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(lambda g: pexp.backend_one(bc, build, g[1], g[0], base_name), grid))
    data["candidates"] = [r for r in data["candidates"] if r.get("base") != base_name] + rows
    (out / "candidates.json").write_text(json.dumps(data, indent=1) + "\n")
    pexp.show_rows(data["reference"], [base, *rows])


def measure(stem, only=None, top=None):
    run, rec, tuned, exp_out, build, out = paths(stem)
    data = json.loads((out / "candidates.json").read_text())
    base = Project(run.base_path)
    policy = base.policy
    seen = optagent.search_shapes(base, rec["evidence"])
    lsv, nvcc = data["reference"]["lsv+slp"], data["reference"]["nvcc"]
    distinct = {}
    for r in data["candidates"]:
        if "error" not in r and r["sha"] != lsv["sha"] and (not only or re.search(only, r["name"])):
            distinct.setdefault(r["sha"], r)
    results = {"kernel": stem, "only": only, "screen": {}, "confirmed": {}}

    def evaluate(cand, against, profile, rounds, path):
        try:
            return run_evaluator(base, stem, cand, against, profile, rounds, path)
        except EvalError as exc:
            return {"error": str(exc), "kind": exc.kind}

    with optagent.gpu_turn("nvcc"):
        run.require_idle_gpu(base)
        print(f"{stem}: {len(distinct)} distinct plugin binaries (lsv+slp itself: vs nvcc 0.97/0.995/0.99 earlier)")
        for sha, r in distinct.items():
            res = evaluate(r["cubin"], lsv["cubin"], policy["search_profile"], policy["search_rounds"],
                           out / "screen" / f"{sha[:16]}.json")
            results["screen"][r["name"]] = res.get("geomean") or res.get("error")
            print(f"  {r['name']:18} vs lsv+slp " + (f"{res['geomean']:.4f}x" if "geomean" in res else res["error"][:120]))
        ranked = sorted((r for r in distinct.values() if isinstance(results["screen"][r["name"]], float)),
                        key=lambda r: -results["screen"][r["name"]])[:top]  # top=None：全部确认
        for r in ranked:
            entry = {}
            for label, against in (("vs_lsv", lsv["cubin"]), ("vs_nvcc", nvcc["cubin"])):
                runs = [evaluate(r["cubin"], against, policy["holdout_profile"], policy["confirm_rounds"],
                                 out / "confirm" / f"{r['sha'][:16]}-{label}-{i + 1}.json")
                        for i in range(policy["confirmations"])]
                entry[label] = gate(policy, runs, seen)
            results["confirmed"][r["name"]] = entry
            t, n = entry["vs_lsv"], entry["vs_nvcc"]
            print(f"  confirm {r['name']:18} vs lsv+slp {t['geomean'] or 0:.4f}x ({'passed' if t['passed'] else 'not passed'})"
                  f", vs nvcc {n['geomean'] or 0:.4f}x ({'passed' if n['passed'] else 'not passed'})"
                  + (f" — {n['reasons'][0]}" if n["reasons"] else ""))
    name = "results.json" if not only else f"results-{hashlib.sha256(only.encode()).hexdigest()[:8]}.json"
    (out / name).write_text(json.dumps(results, indent=1, default=str) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("compile", "backend", "measure"))
    parser.add_argument("kernel")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--only")
    parser.add_argument("--base", help="backend: 变体名（复用它的 opt 输出）")
    parser.add_argument("--top", type=int, help="measure: 只确认筛选最好的 N 个")
    args = parser.parse_args()
    if args.command == "compile":
        compile_all(args.kernel, args.jobs, args.only)
    elif args.command == "backend":
        compile_backend(args.kernel, args.base, args.jobs)
    else:
        measure(args.kernel, args.only, args.top)


if __name__ == "__main__":
    main()
