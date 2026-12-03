#!/usr/bin/env python3
"""fa-option-agent：为一个 FA2 内核文件自动发现、筛选、排序并搜索编译选项。

  ./optagent discover [--file F]          列出候选选项（只读取编译器的选项列表，不编译）
  ./optagent run --file F [--redo PHASE] [--until PHASE] [--screen-minutes M]
                                          全流程 discover → screen → rank → search（已完成的阶段会复用）
  ./optagent run --file F --target-nvcc [--target-speedup 1.03] [--target-minutes 300]
                                          已测试内核：在全局预算内循环搜索，独立确认是否达到 nvcc 目标
  ./optagent show --file F                打印 DISCOVERY.md 与 RECOMMENDATION.md 的位置
  ./optagent summary                      更新 LLVM19_kernel_results/kernel_optimization.xlsx（所有内核的汇总表）
  ./optagent progress [--once]            batch.sh 的实时进度条（每秒刷新；Ctrl-C 停止批处理）

阶段：
  discover  从 opt / llc 的 --help-hidden 与 --print-all-options（ptxas 用配置列表）生成候选 (选项, 取值)
  screen    只编译：候选是否改变最终 cubin（在 screening.minutes 的时间预算内按优先级逐个测试）
  rank      GPU：逐个测量改变了二进制的候选；再把这些选项的每个取值叠加在单独最好的 flag 上测量
            （发现只在组合中起作用的选项），选出前 N 个选项
  search    tuning-agent：TPE + 细化 + 精简 + 确认（同 autotuner 的门限），生成同格式的 RECOMMENDATION.md
  nvcc      与 nvcc（用户默认的编译器，FA setup.py 的参数）比较：nvcc vs clang -O3，调优后的 clang vs nvcc
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import shutil
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
FA = HERE / "autotuner"  # 构建、评测器、项目文件与 tuning-agent 引擎
RESULTS = HERE / "LLVM19_kernel_results"  # 所有运行结果（LLVM 19.1.3）；LLVM 18 的旧结果在 llvm18_kernel_results/（只读存档）
sys.path[:0] = [str(HERE), str(FA / "tuning-agent"), str(FA)]

import yaml  # noqa: E402

import build as fa_build  # noqa: E402  autotuner：按 build.sh 参数生成原始 IR
import kernels as fa_kernels  # noqa: E402
import toolchain as fa_toolchain  # noqa: E402  项目固定的 LLVM 版本（19.1.3）
from agent.evaluation import EvalError, run_evaluator  # noqa: E402
from gpu_guard import startup_check  # noqa: E402
from agent.pipeline import REUSE, CompileError, StageCache  # noqa: E402
from agent.report import (NAME_BREAKS, _plain, _wrap_cells, align_tables, heldout_geomean,  # noqa: E402
                          search_shapes, write_recommendation)
from agent.spec import Project, sha256_file  # noqa: E402
from agent.store import KB, register  # noqa: E402
from agent.tuner import Tuner  # noqa: E402
from discover import Candidate, discover, pipeline_candidates  # noqa: E402
from screen import (CHANGED, EFFECTIVE, FAILED, INTERRUPTED, KILLED, NO_EFFECT, NOT_SCREENED, SAME, UNSAFE,  # noqa: E402
                    group_test, plan, screen_within)

PHASES = ("discover", "screen", "rank", "search", "nvcc")


def log(message):
    print(time.strftime("%H:%M:%S ") + message, flush=True)


@contextmanager
def gpu_turn(phase):
    """rank 与 search 在 GPU 上计时：多个内核并行运行时（batch.sh），这两个阶段排队，一次只有一个内核使用 GPU。
    筛选只编译，不需要等待。"""
    if phase not in ("rank", "search", "nvcc"):
        yield
        return
    path = RESULTS / "gpu.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log(f"{phase}: waiting for the GPU (another kernel file is measuring)")
            fcntl.flock(fh, fcntl.LOCK_EX)
            log(f"{phase}: got the GPU")
        yield


def require_toolchain(cfg):
    """项目固定使用 LLVM 19.1.3：版本不符，或 base_project 的 opt/llc 不是这一套工具时拒绝运行。"""
    fa_toolchain.check()
    tools = Project((HERE / cfg["base_project"]).resolve()).toolchain
    for name in ("opt", "llc"):
        if Path(tools[name]).resolve() != (fa_toolchain.BIN / name).resolve():
            sys.exit(f"{cfg['base_project']}: {name} is {tools[name]}, but this project requires "
                     f"{fa_toolchain.BIN / name} (LLVM {fa_toolchain.VERSION})")


def discovery_fingerprint(cfg):
    """决定候选列表的设置（stages / exclude / values / pipelines）的指纹；改变后必须重新运行 discover。"""
    data = {k: cfg.get(k) for k in ("stages", "exclude", "values", "frontend_flags", "pipelines")
            if k not in ("frontend_flags", "pipelines") or cfg.get(k)}
    data["llvm"] = fa_toolchain.VERSION  # 换了 LLVM 版本：选项列表与结果都不同，所有阶段重新运行
    if cfg.get("pipelines"):  # 插件重新构建（内容改变）：流水线选择的二进制不同，同样重新运行
        data["plugin"] = sha256_file(plugin_file(cfg))
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()[:16]


def plugin_file(cfg):
    path = HERE / cfg["pipelines"]["plugin"]
    if not path.exists():
        sys.exit(f"{path} not found (discovery.yaml pipelines.plugin); build it with pass-plugin/build.sh")
    return path


def knobs_for(cands, pipelines=None):
    # 候选 tuning-agent 的 knob 定义（每个选项一个 knob，取值 = [省略] + 候选值）；
    # 流水线选择的取值对应多个 opt 参数（pipelines：名称 → 参数，见 Run.pipeline_args）
    knobs = {}
    for c in cands:
        knob = knobs.setdefault(c.knob, {"stage": c.stage, "flag": c.template, "values": [None]})
        if c.value not in knob["values"]:
            knob["values"].append(c.value)
        if c.kind == "pipeline":
            knob.setdefault("args", {})[c.value] = pipelines[c.value]
    return knobs


def value_key(r):
    return (r["stage"], r["option"], json.dumps(r["value"]))


def select_options(rows, context_rows, min_speedup, top):
    """每个选项的分数 = 单独测量的加速比与“叠加在最佳 flag 上”的相对加速比中的最大值；取前 top 个。
    叠加后二进制与最佳 flag 单独时相同（same_as_context）的取值不算证据。最佳取值的二进制（cubin_sha）与分数
    更高的已选选项相同的选项不占名额：fwd64 的 --slp-max-vf=1、--slp-min-reg-size、--slp-threshold、
    --vectorize-slp=false 都只是关闭 SLP，曾占去 8 个名额中的 4 个，把 --nvptx-prec-divf32（+0.9%）挤出了搜索。
    返回 {knob: [按分数排序的取值]}。"""
    good, top_sha = {}, {}
    for r, score in [(r, r["geomean"]) for r in rows] + [(r, r.get("relative")) for r in context_rows]:
        if r["status"] in ("passed", "duplicate") and not r.get("same_as_context") and (score or 0) >= min_speedup:
            k = f"{r['stage']}:{r['option']}"
            vals = good.setdefault(k, {})
            if not vals or score > max(max(s) for s in vals.values()):
                top_sha[k] = r.get("cubin_sha")
            vals.setdefault(json.dumps(r["value"]), []).append(score)
    best = {k: {v: max(s) for v, s in vals.items()} for k, vals in good.items()}
    order, seen = [], set()
    for k in sorted(best, key=lambda k: -max(best[k].values())):
        if top_sha[k] and top_sha[k] in seen:
            continue
        seen.add(top_sha[k])
        order.append(k)
        if len(order) == top:
            break
    return {k: [json.loads(v) for v, _ in sorted(best[k].items(), key=lambda x: -x[1])] for k in order}


class Run:
    #一个内核文件的一次 option-agent 运行；状态保存在 LLVM19_kernel_results/<file>/

    def __init__(self, cfg, kernel):
        self.cfg, self.kernel = cfg, kernel
        self.dir = RESULTS / kernel.stem
        self.dir.mkdir(parents=True, exist_ok=True)
        self.base_path = (HERE / cfg["base_project"]).resolve()

    def load(self, phase):
        path = self.dir / f"{phase}.json"
        return json.loads(path.read_text()) if path.exists() else None

    def save(self, phase, data):
        (self.dir / f"{phase}.json").write_text(json.dumps(data, indent=1, default=str) + "\n")
        self.write_discovery_md()

    def forget_from(self, phase):
        """删除 phase 及之后各阶段的检查点（之后的阶段依赖 phase 的结果）。重新运行 phase 之前调用：
        中途失败（例如 GPU 忙碌）后，下次运行会重新运行它们，而不是把旧结果当作已完成。"""
        for p in PHASES[PHASES.index(phase):]:
            (self.dir / f"{p}.json").unlink(missing_ok=True)

    def record_run(self, end=False):
        """运行记录（runs.json）：每次 run 的开始与结束时间；第一条是首次运行（汇总表按它排序）。"""
        path = self.dir / "runs.json"
        runs = json.loads(path.read_text()) if path.exists() else []
        now = time.strftime("%Y-%m-%dT%H:%M:%S")
        if end and runs:
            runs[-1]["end"] = now
        else:
            runs.append({"start": now, "end": None})
        path.write_text(json.dumps(runs, indent=1) + "\n")

    def record_time(self, phase, seconds, reused=0.0):
        """每个阶段的实际耗时（秒），用于汇总表中的总运行时间。reused：该阶段从更早运行的编译缓存中复用的
        编译耗时，按该阶段的并行编译数折算为墙钟时间，另存在 "reused" 下；两者之和 ≈ 不用缓存时的耗时
        （筛选不超过它的时间预算）。"""
        path = self.dir / "timings.json"
        data = json.loads(path.read_text()) if path.exists() else {}
        data[phase] = round(seconds, 1)
        workers = {"screen": self.cfg["screening"]["workers"], "rank": self.cfg["ranking"]["workers"],
                   "search": self.cfg["search"]["workers"]}.get(phase, 1)
        extra = reused / workers
        if phase == "screen":  # 预算取自 screen.json（可能被 --screen-minutes 改过）
            scr, sc = self.load("screen") or {}, self.cfg["screening"]
            budget = scr.get("minutes", sc["minutes"]) * 60 * (sc["parallel_max_factor"] if scr.get("parallel") else 1)
            extra = min(extra, max(0.0, budget - seconds))
        data.setdefault("reused", {})[phase] = round(extra, 1)
        path.write_text(json.dumps(data, indent=1) + "\n")

    def cache_keys(self, phase):
        """之前各阶段用过的编译缓存项（各阶段目录下的 cache_keys.json）：这些不算从更早运行复用。"""
        keys = set()
        for p in PHASES[:PHASES.index(phase)]:
            path = self.dir / p / "cache_keys.json"
            if path.exists():
                keys.update(json.loads(path.read_text()))
        return keys

    def save_cache_keys(self, phase, keys):
        if (self.dir / phase).is_dir():
            (self.dir / phase / "cache_keys.json").write_text(json.dumps(sorted(keys)) + "\n")

    def project(self, phase, knobs, policy=None):
        """为某阶段生成 tuning-agent 项目文件：流水线、评测器与门限取自 base_project，knobs 为该阶段的选项。
        各阶段的知识库分开（knob 集合不同）；编译缓存与 autotuner 共用（按内容寻址）。"""
        data = yaml.safe_load(self.base_path.read_text())
        data["root"] = str((self.base_path.parent / data.get("root", ".")).resolve())
        state = self.dir / phase
        if state.exists():  # 重新运行该阶段：知识库从头开始（knob 集合可能不同）；编译缓存是共享的，不受影响
            shutil.rmtree(state)
        state.mkdir()
        shared = Project(self.base_path).state / "cache"
        shared.mkdir(parents=True, exist_ok=True)
        (state / "cache").symlink_to(shared)
        data.update(project=f"fa-option-agent-{phase}", state_dir=str(state), knobs=knobs)
        data.pop("history_kernels", None)
        data["policy"] = {**data.get("policy", {}), **(policy or {})}
        path = state / "project.yaml"
        path.write_text("# 由 fa-option-agent 生成；不要手工编辑。\n" + yaml.safe_dump(data, sort_keys=False))
        return Project(path)

    def raw(self):
        # frontend_flags（可选）：clang 前端参数，例如与 nvcc --use_fast_math 相当的数值设置
        return fa_build.raw_bitcode(self.kernel, tuple(self.cfg.get("frontend_flags") or ()))

    def pipeline_args(self):
        """流水线选择的名称 → opt 参数（discovery.yaml 的 pipelines）。插件按内容复制到
        autotuner/state/plugins/<sha>/ 并从那里加载：重新构建插件后参数（即编译缓存的键）随之改变，
        推荐中的参数也一直指向测量时的那个插件。"""
        spec = self.cfg.get("pipelines")
        if not spec:
            return {}
        src = plugin_file(self.cfg)
        dst = Project(self.base_path).state / "plugins" / sha256_file(src)[:16] / src.name
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_suffix(f".{uuid.uuid4().hex[:8]}.tmp")  # 并行运行的内核可能同时复制
            shutil.copyfile(src, tmp)
            tmp.replace(dst)
        return {name: [f"-load-pass-plugin={dst}", *choice["args"]] for name, choice in spec["choices"].items()}

    def candidates(self, outcome=None):
        disc, scr = self.load("discover"), self.load("screen")
        if outcome is None:
            return [Candidate(**c) for c in disc["candidates"]]
        return [Candidate(**{k: r[k] for k in Candidate.__dataclass_fields__}) for r in scr["results"]
                if r["outcome"] == outcome]

    def require_idle_gpu(self, project):
        if not project.policy["require_idle_gpu"]:
            return
        # 复用入口处的检查记录，不在 rank/search/nvcc 阶段重新查询 GPU。
        startup_check(project.evaluator.get("gpu_index", 0), notify=log)

    # discover 阶段
    def discover(self):
        base = Project(self.base_path)
        cands, stats = [], {}
        pipes = pipeline_candidates(self.cfg.get("pipelines"))
        for stage, spec in self.cfg["stages"].items():
            found, stats[stage] = discover(stage, spec, self.cfg["exclude"], self.cfg["values"], base.toolchain[stage])
            if stage == "opt" and pipes:  # 流水线选择排在 opt 候选的最前面（时间预算内最先筛选）
                found = pipes + found
                stats[stage]["options"] += 1
                stats[stage]["candidates"] += len(pipes)
                stats[stage]["pipelines"] = len(pipes)
            cands += found
            log(f"discover {stage}: {stats[stage]['listed']} options listed, {stats[stage]['matched']} match the "
                f"filters, {stats[stage]['options']} with {stats[stage]['candidates']} candidate values"
                + (f" (including {len(pipes)} pipeline choices)" if stage == "opt" and pipes else ""))
        self.save("discover", {"stats": stats, "config": discovery_fingerprint(self.cfg),
                               "candidates": [asdict(c) for c in cands]})

    def screen(self):
        """时间预算内的筛选：先测便宜的阶段（llc、ptxas 复用缓存的 opt 输出），再按优先级测 opt 候选；
        预计在截止时间前完成不了的编译不再启动，这些候选记为 NOT_SCREENED。

        并行模式（--parallel，其他内核同时在筛选）：预算按编译数而不是时间计算——筛选单独运行时预算内
        能完成的那些候选，不论竞争使编译慢多少（实测三个内核同时筛选时每次编译慢约 2 倍）；
        墙钟时间上限为预算的 parallel_max_factor 倍。"""
        cands = self.candidates()
        sc = self.cfg["screening"]
        start = time.monotonic()
        deadline = start + sc["minutes"] * 60
        project = self.project("screen", knobs_for(cands, self.pipeline_args()),
                               {"compile_timeout": sc["compile_timeout"]})
        cache, toolchain_fp = StageCache(project), project.toolchain_fingerprint()
        raw = self.raw()
        raw_sha = sha256_file(raw)
        base = cache.build(raw, raw_sha, {}, toolchain_fp, timeout=Project(self.base_path).policy["compile_timeout"])
        cost = {s["stage"]: s["seconds"] for s in base.stages}
        names = list(cost)
        # 候选的编译从它所在的阶段开始（之前阶段的输出来自缓存）；并行编译时单次耗时会变长（load_factor）
        estimate = {st: sum(cost[n] for n in names[names.index(st):]) * sc["load_factor"] for st in self.cfg["stages"]}
        # 编译超时随文件变化：至少 compile_timeout，且不低于基线最慢阶段的 timeout_factor 倍
        timeout = max(sc["compile_timeout"], round(sc["timeout_factor"] * max(cost.values())))
        errors = {}

        def build(group):
            try:
                out = cache.build(raw, raw_sha, {c.knob: c.value for c in group}, toolchain_fp, timeout=timeout)
                return SAME if out.sha == base.sha else CHANGED
            except CompileError as exc:
                if len(group) == 1:
                    errors[group[0]] = str(exc)
                return KILLED if exc.kind == "killed" else FAILED  # 被外部信号杀掉：没有结论，不是 unsafe

        order = sorted(self.cfg["stages"], key=lambda st: estimate[st])  # 便宜的阶段先测
        items = {st: [c for c in cands if c.stage == st] for st in order}
        parallel = self.cfg.get("parallel", False)
        # 并行模式：可用时间按单独运行计算（基线编译用未受竞争的耗时），与此刻的竞争无关
        left = sc["minutes"] * 60 - sum(cost.values()) if parallel else deadline - time.monotonic()
        fits = {}
        for st in order:
            fits[st] = min(len(items[st]), plan(left, sc["workers"], estimate[st], 1.0))
            left -= fits[st] * estimate[st] / sc["workers"]
        log(f"screen budget {sc['minutes']} min, {sc['workers']} parallel compiles, compile timeout {timeout} s; "
            "per compile ≈ " + ", ".join(f"{st} {estimate[st]:.1f} s" for st in order)
            + f" → about {sum(fits.values())} of {len(cands)} candidate values fit ("
            + ", ".join(f"{st} {fits[st]}/{len(items[st])}" for st in order) + ")"
            + (f"; parallel mode: screening exactly these, as if running alone "
               f"(at most {sc['minutes'] * sc['parallel_max_factor']:g} min)" if parallel else ""))
        if parallel:
            deadline = start + sc["minutes"] * 60 * sc["parallel_max_factor"]
        planned, done = sum(fits.values()), [0]
        progress = self.dir / "screen.progress"  # 给 ./optagent progress：已完成 / 计划的编译数

        def tick():
            done[0] += 1
            tmp = progress.with_suffix(".tmp")
            tmp.write_text(f"{done[0]} {planned}\n")
            tmp.replace(progress)
        progress.write_text(f"0 {planned}\n")
        results, compiles = {}, 0
        for st in order:
            if sc["batch"] == 1:
                todo = items[st][:fits[st]] if parallel else items[st]
                res, n = screen_within(todo, build, sc["workers"], deadline, estimate[st], on_done=tick)
                res.update({c: NOT_SCREENED for c in items[st] if c not in res})
            else:  # 分组测试（不受时间预算限制）
                res, n = group_test(items[st], build, sc["batch"], sc["workers"])
            results.update(res)
            compiles += n
            counts = {k: sum(v == k for v in res.values())
                      for k in (EFFECTIVE, NO_EFFECT, UNSAFE, NOT_SCREENED, INTERRUPTED)}
            log(f"screen {st}: {n} compiles; {counts[EFFECTIVE]} change the binary, {counts[NO_EFFECT]} no effect, "
                f"{counts[UNSAFE]} unsafe" + (f", {counts[NOT_SCREENED]} not screened (time budget)"
                                              if counts[NOT_SCREENED] else "")
                + (f", {counts[INTERRUPTED]} not screened (compile killed by a signal, e.g. out of memory)"
                   if counts[INTERRUPTED] else ""))
        self.save("screen", {
            "baseline_cubin": base.sha, "stage_seconds": cost, "estimate_seconds": estimate, "timeout": timeout,
            "minutes": sc["minutes"], "workers": sc["workers"], "compiles": compiles, "parallel": parallel,
            "seconds": time.monotonic() - start, "batch": sc["batch"],
            "results": [{**asdict(c), "outcome": results[c], "error": errors.get(c, "")} for c in cands]})

    def rank(self):
        """第 1 轮：每个改变了二进制的候选单独测量。第 2 轮（ranking.context）：以第 1 轮最好的候选为
        “上下文”，把其他选项的每个安全取值叠加在它上面测量，按相对上下文的加速比打分。
        编译选项之间相互影响：例如 fwd64 上 --inline-instr-cost=1 单独时二进制不变，叠加在
        --inlinehint-threshold=5200 上却快 3%。上下文由数据决定，不针对任何特定选项。"""
        effective = self.candidates(EFFECTIVE)
        rk = self.cfg["ranking"]
        if not effective:
            self.save("rank", {"rows": [], "context_rows": [], "selected": {}})
            return log("rank: no candidate changed the binary; nothing to measure")
        # 第 2 轮的候选：至少有一个取值改变二进制的选项的全部已筛选取值（包括单独无效果的取值）
        options = {c.knob for c in effective}
        pool = [c for c in self.candidates(NO_EFFECT) + effective if c.knob in options]
        project = self.project("rank", knobs_for(pool, self.pipeline_args()))
        self.require_idle_gpu(project)
        kb = KB(project.state)
        fp, _ = register(project, kb, self.kernel.stem, self.raw(), "fa-option-agent")
        tuner = Tuner(project, kb, fp, workers=rk["workers"])
        tuner.prepare()
        log(f"rank: measuring {len(effective)} candidates one at a time")
        with ThreadPoolExecutor(rk["workers"]) as ex:
            measured = list(ex.map(lambda c: tuner.measure({c.knob: c.value}, "rank", "R"), effective))
        rows = [{**asdict(c), "status": r["status"], "geomean": r.get("geomean"), "cubin_sha": r.get("cubin_sha"),
                 "error": " ".join((r.get("error") or "").split())[:200]} for c, r in zip(effective, measured)]
        context, context_rows = None, []
        passed = [(r, m) for r, m in zip(rows, measured) if r["status"] == "passed"]
        if rk.get("context", True) and passed:
            best, best_m = max(passed, key=lambda x: x[0]["geomean"])
            ctx = Candidate(**{k: best[k] for k in Candidate.__dataclass_fields__})
            wrong = {value_key(r) for r in rows if r["status"] not in ("passed", "duplicate")}
            items = [c for c in pool if c.knob != ctx.knob and value_key(asdict(c)) not in wrong]
            context = {"flag": ctx.flag, "knob": ctx.knob, "value": ctx.value, "geomean": best["geomean"]}
            log(f"rank: measuring {len(items)} values on top of the best single flag {ctx.flag} "
                f"({best['geomean']:.4f}x)")

            def build(c):  # 先并行编译（编译比 GPU 测量慢）；失败的编译由 measure 记录
                try:
                    tuner.cache.build(tuner.input_path, tuner.input_sha, {ctx.knob: ctx.value, c.knob: c.value},
                                      tuner.toolchain_fp)
                except CompileError:
                    pass
            with ThreadPoolExecutor(self.cfg["screening"]["workers"]) as ex:
                list(ex.map(build, items))
            with ThreadPoolExecutor(rk["workers"]) as ex:
                measured2 = list(ex.map(lambda c: tuner.measure({ctx.knob: ctx.value, c.knob: c.value},
                                                                "rank-context", "C"), items))
            for c, m in zip(items, measured2):
                g = m.get("geomean")
                context_rows.append({**asdict(c), "status": m["status"], "geomean": g,
                                     "relative": g / best["geomean"] if g else None,
                                     "same_as_context": m.get("cubin_sha") == best_m["cubin_sha"],
                                     "cubin_sha": m.get("cubin_sha"),
                                     "error": " ".join((m.get("error") or "").split())[:200]})
        selected = select_options(rows, context_rows, rk["min_speedup"], rk["top_options"])
        log(f"rank: selected {len(selected)} options for the search: {', '.join(selected) or '-'}")
        self.save("rank", {"rows": rows, "context": context, "context_rows": context_rows, "selected": selected,
                           "selfcheck": tuner.baseline["selfcheck"]["geomean"]})

    def previous_best(self):
        """上一次搜索通过门限的推荐配置（{knob: 值}），没有则为 None。project() 会删除 search/ 目录，
        所以在重新搜索之前读取。重新运行（例如加入新的流水线选择后）时搜索先测它和它的流水线扩展
        （见 seeds），不会因为排序换了选项或 TPE 的随机性丢掉已经找到的配置：fwd128、fwd64 在加入
        +remat/+narrow 后重新运行时，排序没有再选中上一次推荐用到的选项，结果比之前差。"""
        reports = sorted((self.dir / "search" / "reports").glob("*/*/recommendation.json"),
                         key=lambda p: p.stat().st_mtime)
        for path in reversed(reports):
            rec = json.loads(path.read_text())
            if rec.get("status") in ("validated", "accepted") and rec.get("config"):
                return {k: v for k, v in rec["config"].items() if v is not None}
        return None

    def search_candidates(self, previous=None):
        """筛选与排序决定“哪些选项”重要；搜索使用这些选项的全部候选值（不安全或结果错误的值除外），
        因为一个取值可能只在组合中起作用（例如 --pragma-unroll-threshold=4096 单独不改变 fwd64 的二进制）。
        未筛选（时间预算）的取值不进入搜索。pipelines.always_search：流水线选择不经排序的选择也进入搜索。
        previous（上一次的推荐）的取值也进入搜索，即使这次排序没有选中，热启动才能测它。"""
        rank, bad = self.load("rank"), self.unusable()
        always = (self.cfg.get("pipelines") or {}).get("always_search")
        previous = previous or {}
        return [c for c in self.candidates()
                if ((c.knob in rank["selected"] or always and c.kind == "pipeline") and value_key(asdict(c)) not in bad)
                or (c.knob in previous and previous[c.knob] == c.value)]

    def unusable(self):
        """不安全、未筛选或排序中结果错误的取值（value_key 集合），不进入搜索。"""
        rank, scr = self.load("rank"), self.load("screen")
        bad = {value_key(r) for r in scr["results"] if r["outcome"] in (UNSAFE, NOT_SCREENED, INTERRUPTED)}
        return bad | {value_key(r) for r in rank["rows"] + rank.get("context_rows", [])
                      if r["status"] not in ("passed", "duplicate")}

    def polish_candidates(self, sel):
        """排序通过（单独或叠加在最佳 flag 上不慢于 ranking.min_speedup）但没有进入前 top_options、
        也不在 sel 中的廉价阶段选项的取值。它们不进入 TPE 与网格，只在 polish 中逐个叠加在最好的配置上
        测量（每个几秒：opt 的输出来自缓存）。廉价选项的作用常常只在调优后的配置上出现：fwd32、fwd64 的
        --nvptx-prec-divf32=0 单独 +0.6%、-0.5%，叠加在调优配置上 +1.7%、+0.9%，排序没有选中它。
        昂贵阶段（opt）的开关（bool）只要排序中结果正确就算，不看速度：排序不带插件流水线，而开关的作用常常
        取决于流水线（bwd256 的 --simplifycfg-sink-common=false 在排序中 0.99996，叠加在插件流水线上 +0.9%）。
        每个开关在 polish 中需要完整编译一次 opt，每个 kernel 4-6 个（4 个并行编译时 1-2 轮）。
        廉价阶段的划分与 tuner.split_knobs 相同（阶段耗时占比 < expensive_stage_share）。"""
        rank, scr = self.load("rank"), self.load("screen")
        cost = scr.get("stage_seconds") or {}
        total = sum(cost.values()) or 1.0
        share = Project(self.base_path).policy["expensive_stage_share"]
        cheap = {s for s, t in cost.items() if t / total < share}
        min_speedup, have, bad = self.cfg["ranking"]["min_speedup"], {c.knob for c in sel}, self.unusable()
        passed = [(value_key(r), score or 0) for r, score in [(r, r["geomean"]) for r in rank["rows"]]
                  + [(r, r.get("relative")) for r in rank.get("context_rows", [])]
                  if r["status"] in ("passed", "duplicate") and not r.get("same_as_context")]
        ok, fast = {k for k, _ in passed}, {k for k, score in passed if score >= min_speedup}

        def wanted(c):
            key = value_key(asdict(c))
            if c.knob in have or key in bad:
                return False
            return key in fast if c.stage in cheap else c.kind == "bool" and key in ok
        return [c for c in self.candidates() if wanted(c)]

    def seeds(self, previous=None):
        """搜索的热启动：上一次的推荐（previous）及其只多一个部分的流水线（例如 late-slp+mem →
        late-slp+mem+narrow；流水线名称由各部分以 + 连接），排序阶段最好的单个 flag，以及它与叠加后
        最好的取值组成的组合。"""
        first = []
        if previous:
            first.append((previous, "previous recommendation"))
            pipe = previous.get("opt:pipeline")
            for name in (self.cfg.get("pipelines") or {}).get("choices", {}):
                if pipe and name.startswith(pipe + "+") and "+" not in name[len(pipe) + 1:]:
                    first.append(({**previous, "opt:pipeline": name}, f"previous recommendation with pipeline={name}"))
        rank = self.load("rank")
        ctx = rank.get("context")
        if not ctx:
            return first
        out = [({ctx["knob"]: ctx["value"]}, f"best single flag in ranking ({ctx['geomean']:.3f}x)")]
        good = [r for r in rank.get("context_rows", []) if r["status"] in ("passed", "duplicate")
                and not r.get("same_as_context") and (r["relative"] or 0) > 1]
        if good:
            r = max(good, key=lambda r: r["relative"])
            out.append(({ctx["knob"]: ctx["value"], f"{r['stage']}:{r['option']}": r["value"]},
                        f"best pair in ranking ({r['geomean']:.3f}x)"))
        # 流水线选择与 flag 的作用基本独立：最好的流水线也叠加在最好的一对上（一对中还没有流水线时）
        pipes = [r for r in good if r["kind"] == "pipeline"]
        if pipes and len(out) > 1 and "opt:pipeline" not in out[1][0]:
            p = max(pipes, key=lambda r: r["relative"])
            out.append(({**out[1][0], "opt:pipeline": p["value"]},
                        f"best pair in ranking + best pipeline choice (pipeline={p['value']} {p['geomean']:.3f}x)"))
        return first + out

    def search(self):
        previous = self.previous_best()
        sel = self.search_candidates(previous)
        if previous:
            missing = [k for k, v in previous.items() if not any(c.knob == k and c.value == v for c in sel)]
            log(f"search: previous recommendation {previous} measured first"
                + (f"; not representable (values no longer discovered: {', '.join(missing)})" if missing else ""))
        if not sel:
            self.save("search", {"status": "skipped", "reason": "no option was selected by ranking"})
            return log("search: nothing selected; keep the compiler defaults")
        extra = self.polish_candidates(sel)
        if extra:
            log(f"search: {len(extra)} more values (cheap-stage, opt on/off) passed ranking but were not selected; "
                f"tried one at a time on the best configuration ({', '.join(sorted({c.knob for c in extra}))})")
        se = self.cfg["search"]
        project = self.project("search", knobs_for(sel + extra, self.pipeline_args()),
                               {"finalists": se["finalists"]} if "finalists" in se else None)
        self.require_idle_gpu(project)
        kb = KB(project.state)
        fp, _ = register(project, kb, self.kernel.stem, self.raw(), "fa-option-agent")
        rec = Tuner(project, kb, fp, workers=se["workers"]).run(trials=se["trials"], minutes=se["minutes"],
                                                                seeds=self.seeds(previous),
                                                                polish_only={c.knob for c in extra})
        rec["evidence"]["options_tested"] = self.tested()  # 写入推荐记录：重新生成报告时也保留
        rec["report"] = str(write_recommendation(project, rec))
        kb.put_recommendation(rec)
        latest = self.dir / "RECOMMENDATION.md"   # 复制而不是符号链接：结果文件夹被复制或移动后仍然有效
        latest.unlink(missing_ok=True)
        shutil.copyfile(Path(rec["report"]).parent.parent / "LATEST.md", latest)
        gate = ((rec["evidence"] or {}).get("chosen") or {}).get("gate") or {}
        self.save("search", {"status": rec["status"], "speedup": gate.get("geomean"), "flags": rec["flags"],
                             "report": rec["report"]})

    def nvcc(self):
        """与 nvcc 比较（不调优 nvcc，只测量）。用户通常用 nvcc 构建项目，调优后的 clang 需要与它比。
        nvcc 使用 FA setup.py 的参数（含 --use_fast_math），目标 sm_86，-D 宏与 clang 流程相同。
        两组直接配对计时（同一评测器、确认用的形状、完整验证），各 policy.confirmations 个新进程：
          nvcc vs clang -O3 默认（候选 nvcc，基线 clang 默认）；调优后的 clang vs nvcc（候选调优结果，基线 nvcc）。"""
        base = Project(self.base_path)
        self.require_idle_gpu(base)
        policy = base.policy
        cubin, seconds = fa_build.nvcc_cubin(self.kernel)
        default = fa_build.default_cubin(self.kernel)
        log(f"nvcc: compiled in {seconds:.0f} s (clang -O3 baseline: {default.name})")
        if set(fa_kernels.entry_kernels(cubin)) != set(fa_kernels.entry_kernels(default)):
            raise RuntimeError("nvcc and clang produce different kernel names; the clang-built host code cannot "
                               "launch the nvcc kernels")
        srch = self.load("search") or {}
        tuned, rec = default, None
        if srch.get("report"):
            folder = Path(srch["report"]).parent
            rec = json.loads((folder / "recommendation.json").read_text())
            if rec.get("evidence", {}).get("chosen") and (folder / "recommended.cubin").exists():
                tuned = folder / "recommended.cubin"
        seen = search_shapes(base, rec["evidence"]) if rec else None
        out = self.dir / "nvcc"
        out.mkdir(exist_ok=True)
        result = {"nvcc_flags": fa_build.NVCC_FLAGS, "arch": "sm_86", "compile_seconds": seconds,
                  "nvcc_cubin": str(cubin), "tuned_cubin": str(tuned), "tuned_is_default": tuned == default}
        for label, cand, against in (("nvcc_vs_clang", cubin, default), ("tuned_vs_nvcc", tuned, cubin)):
            runs = []
            for i in range(policy["confirmations"]):
                log(f"nvcc: measuring {label.replace('_', ' ')} ({i + 1}/{policy['confirmations']})")
                try:
                    runs.append(run_evaluator(base, self.kernel.stem, str(cand), str(against),
                                              policy["holdout_profile"], policy["confirm_rounds"],
                                              out / f"{label}-{i + 1}.json"))
                except EvalError as exc:
                    runs.append({"error": str(exc), "kind": exc.kind})
            ok = [r for r in runs if "error" not in r]
            unseen = [heldout_geomean(r, seen) for r in ok] if seen else []
            result[label] = {
                "geomean": sum(r["geomean"] for r in ok) / len(ok) if ok else None,
                "unseen": sum(unseen) / len(unseen) if unseen and None not in unseen else None,
                "accuracy": ok[0]["accuracy"] if ok else None,
                "errors": [r["error"] for r in runs if "error" in r]}
            g = result[label]["geomean"]
            log(f"nvcc: {label.replace('_', ' ')} = " + (f"{g:.4f}x" if g else "failed: " + result[label]["errors"][0]))
        self.save("nvcc", result)

    # 报告
    def tested(self):
        """每个编译器实际测试了多少选项（终端、DISCOVERY.md 与 RECOMMENDATION.md 共用）。"""
        disc, scr, rank = self.load("discover"), self.load("screen"), self.load("rank")
        if not disc:
            return None
        searched = {c.knob for c in self.search_candidates()} if rank and scr else set()
        rows = []
        for stage, st in disc["stats"].items():
            res = [r for r in (scr or {}).get("results", []) if r["stage"] == stage]
            done = [r for r in res if r["outcome"] not in (NOT_SCREENED, INTERRUPTED)]
            changed = {r["option"] for r in res if r["outcome"] == EFFECTIVE}
            rows.append([stage, st["options"], len({r["option"] for r in done}) if scr else "-",
                         f"{len(done)} of {st['candidates']}" if scr else "-", len(changed) if scr else "-",
                         sum(k.startswith(stage + ":") for k in searched) if rank else "-"])
        notes = []
        if scr:
            skipped = [r for r in scr["results"] if r["outcome"] == NOT_SCREENED]
            budget = (f"Screening budget {scr['minutes']} min (`screening.minutes`): "
                      if "minutes" in scr else "Screening: ")
            notes.append(budget + f"{len(scr['results']) - len(skipped)} of {len(scr['results'])} candidate values "
                         f"compiled in {scr['seconds'] / 60:.1f} min"
                         + (f"; {len(skipped)} values of {len({(r['stage'], r['option']) for r in skipped})} "
                            "lower-priority options were not screened (raise the budget to include them)."
                            if skipped else "; every candidate was screened."))
        return {"columns": ["Stage", "Found", "Screened", "Values screened", "Changed binary", "Searched"],
                "rows": rows, "notes": notes + [
                    "`Found`: options that pass the include/exclude filters and have candidate values. "
                    "`Screened`: options with at least one value compiled; `Values screened` counts values. "
                    "`Changed binary`: options with a value that changes the cubin. `Searched`: options given to "
                    "the search (selected by ranking"
                    + ("; opt `pipeline` = the pipeline choices of discovery.yaml, always searched"
                       if (self.cfg.get("pipelines") or {}).get("always_search") else "") + ")."]}

    def write_discovery_md(self):
        disc, scr, rank, srch, cmp = (self.load(p) for p in PHASES)
        lines = [f"# Option discovery: {self.kernel.stem}", "",
                 f"Pipeline: discover → screen → rank → search ([discovery.yaml]({HERE / 'discovery.yaml'})). "
                 f"Updated {time.strftime('%Y-%m-%d %H:%M:%S')}.", ""]
        if disc:
            outcome = {}
            for r in (scr or {}).get("results", []):
                outcome.setdefault(r["stage"], []).append(r["outcome"])
            lines += ["## Summary", "", "|Stage|Listed|Match filters|Options|Values|Changed binary|Unsafe|",
                      "|---|---|---|---|---|---|---|"]
            for stage, st in disc["stats"].items():
                o = outcome.get(stage, [])
                lines.append(f"|{stage}|{st['listed']}|{st['matched']}|{st['options']}|{st['candidates']}|"
                             f"{sum(x == EFFECTIVE for x in o) if scr else '-'}|"
                             f"{sum(x == UNSAFE for x in o) if scr else '-'}|")
            lines += ["", "`Listed`: options the tool exposes; `Options`: options kept after the include/exclude "
                      "filters that have candidate values; `Values`: candidate values (default omitted); "
                      "`Changed binary` / `Unsafe`: values.", ""]
            lines += ["### Options tested", ""] + tested_lines(self.tested()) + [""]
        if scr:
            how = ("one candidate per compile" if scr.get("batch", 1) == 1 else
                   f"group testing, up to {scr['batch']} candidates per compile")
            timeout = f", compile timeout {scr['timeout']} s" if "timeout" in scr else ""
            lines += [f"Screening: {scr['compiles']} compiles for {len(scr['results'])} candidates "
                      f"({scr['seconds'] / 60:.1f} min, {how}{timeout}; baseline cubin "
                      f"`{scr['baseline_cubin'][:12]}`).", ""]
        if rank is not None:
            ctx = rank.get("context")
            lines += ["## Ranking on the GPU", "",
                      "`Alone`: each candidate that changed the binary, measured alone against the default build (full "
                      "validation + paired timing on the search workloads)."]
            if ctx:
                lines.append(f"`On best`: every safe value of those options added to the best single flag "
                             f"`{ctx['flag']}` ({ctx['geomean']:.4f}x alone), as speedup relative to that flag alone; "
                             "`same` = the binary did not change. An option's score is the larger of the two.")
            lines += ["", "|Flag|Stage|Alone|On best|Selected|", "|---|---|---|---|---|"]

            def shown(r, score):
                if r is None:
                    return "-"
                if r["status"] not in ("passed", "duplicate"):
                    return "wrong result" if r["error"].startswith("numerical") else r["status"]
                return "same" if r.get("same_as_context") else f"{score:.4f}x"
            alone = {value_key(r): r for r in rank["rows"]}
            onbest = {value_key(r): r for r in rank.get("context_rows", [])}
            keys = list(dict.fromkeys(list(alone) + list(onbest)))

            def score(k):
                vals = [r["geomean"] for r in [alone.get(k)] if r and r["status"] in ("passed", "duplicate")]
                vals += [r["relative"] for r in [onbest.get(k)] if r and r["status"] in ("passed", "duplicate")
                         and not r.get("same_as_context")]
                return max(vals, default=0)
            for k in sorted(keys, key=lambda k: -score(k)):
                r = alone.get(k) or onbest.get(k)
                cand = Candidate(**{f: r[f] for f in Candidate.__dataclass_fields__})
                a = shown(alone.get(k), (alone.get(k) or {}).get("geomean")) if k in alone else "no effect"
                if ctx and cand.knob == ctx["knob"]:
                    b = "(best flag)" if cand.value == ctx["value"] else "-"
                else:
                    b = shown(onbest.get(k), (onbest.get(k) or {}).get("relative"))
                lines += _wrap_cells((cand.flag, 34, NAME_BREAKS), _plain(r["stage"]), _plain(a), _plain(b),
                                     _plain("yes" if cand.knob in rank["selected"] else ""))
            lines += ["", f"Selected for the search (up to {self.cfg['ranking']['top_options']} options whose best "
                      f"score is ≥ {self.cfg['ranking']['min_speedup']}x): "
                      + (", ".join(f"`{k}`" for k in rank["selected"]) or "none") + ". The search tries every "
                      "candidate value of a selected option, except unsafe or wrong-result values, because a value "
                      "can matter only in combination."
                      + (" The pipeline choices (`pipeline=…`, discovery.yaml `pipelines`) go to the search whether "
                         "selected or not (`always_search`)." if (self.cfg.get("pipelines") or {}).get("always_search")
                         else ""), ""]
        if scr:
            unsafe = [r for r in scr["results"] if r["outcome"] == UNSAFE]
            if unsafe:
                lines += ["## Unsafe candidates (compile failure or timeout)", ""]
                lines += [f"- `{Candidate(**{k: r[k] for k in Candidate.__dataclass_fields__}).flag}` ({r['stage']}): "
                          f"{' '.join(r['error'].split())[:120]}" for r in unsafe]
                lines.append("")
            none = sorted({f"{r['stage']} {r['option']}" for r in scr["results"] if r["outcome"] == NO_EFFECT}
                          - {f"{r['stage']} {r['option']}" for r in scr["results"] if r["outcome"] != NO_EFFECT})
            lines += ["## No effect on this file", "",
                      f"{len(none)} options produced a bit-identical cubin for every value tried: "
                      + ", ".join(f"`{n}`" for n in none) + ".", ""]
            skipped = list(dict.fromkeys(f"{r['stage']} {r['option']}" for r in scr["results"]
                                         if r["outcome"] == NOT_SCREENED))
            if skipped:
                lines += ["## Not screened (time budget)", "",
                          f"{len(skipped)} lower-priority options (some or all values) did not fit in the "
                          f"{scr['minutes']}-min screening budget; rerun with a larger `--screen-minutes` and "
                          "`--redo screen` to include them (compiles already done come from the cache): "
                          + ", ".join(f"`{n}`" for n in skipped) + ".", ""]
            killed = [r for r in scr["results"] if r["outcome"] == INTERRUPTED]
            if killed:
                lines += ["## Not screened (compile killed)", "",
                          f"{len(killed)} compiles were killed from outside (e.g. out of memory), so these values "
                          "have no verdict; they are not cached and `--redo screen` compiles them again: "
                          + ", ".join(f"`{Candidate(**{k: r[k] for k in Candidate.__dataclass_fields__}).flag}` "
                                      f"({r['stage']})" for r in killed) + ".", ""]
        if srch:
            lines += ["## Search result", ""]
            if srch["status"] == "skipped":
                lines.append(f"Skipped: {srch['reason']}.")
            else:
                flags = "; ".join(f"{s} {' '.join(f)}" for s, f in (srch["flags"] or {}).items() if f) or "none"
                speed = f", {srch['speedup']:.4f}x confirmed" if srch.get("speedup") else ""
                lines += [f"Recommendation: **{srch['status']}**{speed}. Added flags: `{flags}`.", "",
                          f"Full report (same format as autotuner): [RECOMMENDATION.md]({srch['report']})."]
            lines.append("")
        if cmp:
            x = lambda v: f"{v:.4f}x" if v else "-"
            lines += ["## Comparison with nvcc", "",
                      f"nvcc {', '.join(cmp['nvcc_flags'])}, `-arch={cmp['arch']}` (FlashAttention's setup.py flags; "
                      f"same -D macros as the clang build); compiled in {cmp['compile_seconds']:.0f} s. Direct "
                      "paired timing on the confirmation shapes with full validation, 2 fresh processes each.", "",
                      "|Comparison|Speedup|Unseen shapes|", "|---|---|---|",
                      f"|nvcc vs LLVM -O3 default|{x(cmp['nvcc_vs_clang']['geomean'])}|"
                      f"{x(cmp['nvcc_vs_clang']['unseen'])}|",
                      f"|tuned LLVM vs nvcc|**{x(cmp['tuned_vs_nvcc']['geomean'])}**|"
                      f"{x(cmp['tuned_vs_nvcc']['unseen'])}|", ""]
            if cmp["tuned_is_default"]:
                lines += ["No validated recommendation: the LLVM build is the -O3 default.", ""]
        (self.dir / "DISCOVERY.md").write_text("\n".join(align_tables(lines)))


def summarize():
    """更新 LLVM19_kernel_results/kernel_optimization.xlsx（每个已完成搜索的内核文件一行）。"""
    from summary import write_summary
    return write_summary(RESULTS, fa_kernels.parse, fa_kernels.all_kernels)


def tested_lines(summary):
    """“实际测试的选项数”表格（Markdown；终端中按对齐后的文本打印）。"""
    if not summary:
        return []
    cols = summary["columns"]
    lines = ["|" + "|".join(cols) + "|", "|" + "---|" * len(cols)]
    lines += ["|" + "|".join(map(str, row)) + "|" for row in summary["rows"]]
    return lines + [""] + [n for note in summary["notes"] for n in (note, "")][:-1]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["discover", "run", "show", "summary", "progress"])
    parser.add_argument("--file", help="FA2 kernel file (default: discovery.yaml default_file)")
    parser.add_argument("--config", default=str(HERE / "discovery.yaml"))
    parser.add_argument("--redo", choices=PHASES, help="rerun this phase and every later one")
    parser.add_argument("--until", choices=PHASES, help="stop after this phase")
    parser.add_argument("--only", choices=PHASES,
                        help="run only this phase on the existing results (e.g. --only nvcc to add the nvcc "
                             "comparison without re-tuning, even if discovery settings changed since)")
    parser.add_argument("--screen-minutes", type=float, help="screening time budget (default: screening.minutes)")
    parser.add_argument("--parallel", action="store_true",
                        help="other kernel files screen at the same time: count the screening budget in compiles "
                             "(the coverage the budget gives when running alone) instead of wall time")
    parser.add_argument("--target-nvcc", action="store_true", help="opt-in budgeted target search for an already tested kernel")
    parser.add_argument("--target-speedup", type=float, help="target vs nvcc, e.g. 1.03; default: 1.03")
    parser.add_argument("--target-minutes", type=float, help="total target-mode budget including final validation; default: 300")
    parser.add_argument("--target-seed", type=int, help="target-mode Optuna/random seed; default: 0")
    parser.add_argument("--once", action="store_true", help="progress: print once instead of refreshing")
    parser.add_argument("--interval", type=float, default=1, help="progress: refresh interval in seconds")
    args = parser.parse_args()
    if args.target_nvcc and (args.command != "run" or args.redo or args.until or args.only or args.parallel or args.screen_minutes is not None):
        parser.error("--target-nvcc needs 'run' and cannot be combined with --redo/--until/--only/--parallel/--screen-minutes")
    if not args.target_nvcc and any(v is not None for v in (args.target_speedup, args.target_minutes, args.target_seed)):
        parser.error("--target-speedup/--target-minutes/--target-seed require --target-nvcc")
    cfg = yaml.safe_load(Path(args.config).read_text())
    if args.command in ("discover", "run"):
        require_toolchain(cfg)
    if args.screen_minutes is not None:
        cfg["screening"]["minutes"] = args.screen_minutes
    cfg["parallel"] = args.parallel
    if args.command == "progress":  # batch.sh 的实时进度（只读日志）
        from progress import main as show_progress
        return show_progress(args.once, args.interval)
    if args.command == "summary":
        out, n, pending = summarize()
        print(f"{out} ({n} kernel files with results, {pending} not run yet)")
        return
    run = Run(cfg, fa_kernels.parse(args.file or cfg["default_file"]))
    if args.target_nvcc:
        from target_search import run_target
        result = run_target(run, speedup=args.target_speedup, minutes=args.target_minutes, seed=args.target_seed)
        return 0 if result["status"] == "completed" else 1
    if args.command == "show":
        print(f"{run.dir / 'DISCOVERY.md'}\n{run.dir / 'RECOMMENDATION.md'}")
        return
    if args.command == "run":
        run.require_idle_gpu(Project(run.base_path))
    phases = ["discover"] if args.command == "discover" else list(PHASES)
    if args.only:  # 只运行这一个阶段（使用已有的结果）
        missing = [p for p in PHASES[:PHASES.index(args.only)] if run.load(p) is None]
        if missing:
            sys.exit(f"--only {args.only} needs the earlier phases first: {', '.join(missing)}")
        phases, args.redo = [args.only], args.only
    if args.command == "run":
        run.record_run()
    redo = PHASES.index(args.redo) if args.redo else len(PHASES)
    disc = run.load("discover")
    if disc and disc.get("config") != discovery_fingerprint(cfg) and redo > 0 and not args.only:
        log("discovery settings (stages / exclude / values / pipelines or the plugin) changed since the last discover: "
            "rerunning all phases")
        redo = 0
    for phase in phases:
        rerun = PHASES.index(phase) >= redo or run.load(phase) is None
        if rerun or args.command == "discover":
            if rerun and not args.only:  # --only 只运行这一个阶段，保留之后的结果
                run.forget_from(phase)
            log(f"=== {phase}")
            with gpu_turn(phase):  # 等待 GPU 的时间不计入阶段耗时
                started = time.monotonic()
                REUSE.update(known=run.cache_keys(phase), since=time.time(), seconds=0.0)
                getattr(run, phase)()
                run.record_time(phase, time.monotonic() - started, REUSE["seconds"])
                run.save_cache_keys(phase, REUSE["known"])
        else:
            log(f"=== {phase}: done earlier (use --redo {phase} to rerun)")
        if phase == args.until:
            break
    if args.command == "run":
        print("\nOptions tested:\n\n" + "\n".join(align_tables(tested_lines(run.tested()))))
    if args.command == "run":
        run.record_run(end=True)
    if args.command == "run" and run.load("search"):
        print(f"\n{summarize()[0]}")
    print(f"\n{run.dir / 'DISCOVERY.md'}")
    if (run.dir / "RECOMMENDATION.md").exists():
        print(run.dir / "RECOMMENDATION.md")


if __name__ == "__main__":
    main()
