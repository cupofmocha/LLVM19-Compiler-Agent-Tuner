"""调优智能体核心循环。

prepare      编译默认配置 + 基线自检（同一二进制两侧配对，确认评测器与 GPU 状态）
history      采纳同一内核/同一 IR/同一工具链的历史测量作为先验（不作为最终证据）
warm start   上一版本推荐、历史优胜配置、相似内核的优胜配置 —— 先测
search       Optuna TPE，只搜索“昂贵阶段”的 knob；数值错误/编译失败作为约束违例，
             TPE 会学习避开这些区域
refine       对决赛配置网格扫描“廉价阶段”的 knob（编译缓存使其几乎免费）
simplify     逐个回退 knob，删除对性能无贡献的 flag，并给出每个 flag 的贡献
confirm      独立进程、更多计时轮次、held-out 形状、精度对比 —— 通过门限才推荐
"""
from __future__ import annotations

import itertools
import random
import threading
import time
import uuid
import warnings
from concurrent.futures import ThreadPoolExecutor

import optuna

from . import features as feats
from .evaluation import EvalError, GpuLock, geomean, run_evaluator
from .pipeline import CompileError, StageCache, summarize_resources
from .report import write_recommendation
from .spec import canonical
from .store import FEASIBLE, INFEASIBLE

optuna.logging.set_verbosity(optuna.logging.WARNING)
warnings.filterwarnings("ignore", category=optuna.exceptions.ExperimentalWarning)


def log(project, message):
    line = time.strftime("%Y-%m-%d %H:%M:%S") + " " + message
    print(line, flush=True)
    project.state.mkdir(parents=True, exist_ok=True)
    with open(project.state / "agent.log", "a") as f:
        f.write(line + "\n")


def describe(project, config):
    """日志中的配置：按阶段列出 flag；一个取值对应多个参数的 knob 显示为它的标签（如 pipeline=late-slp）。"""
    config = project.normalize(config)
    labels = [k.label(config[k.name]) for s in project.stages for k in project.knobs.values()
              if k.stage == s.name and config[k.name] is not None]
    return " ".join(labels) or "(defaults)"


def search_shapes(project, recorded=None):
    """搜索使用的形状。recorded：基线自检实际测量的形状（split 内核使用自己的形状表），优先于项目的工作负载文件。"""
    return {tuple(s[:4]) for s in (recorded or project.workloads(project.policy["search_profile"]))}


def gate(policy, runs, seen_shapes):
    """确认门限：整体、held-out 子集、单 workload 退化、数值误差增长，全部满足才通过。"""
    reasons, gms, held, worst = [], [], [], []
    min_gm, min_wl = policy["min_geomean_speedup"], policy["min_workload_speedup"]
    growth = policy["max_error_growth"]
    for i, run in enumerate(runs, 1):
        if "error" in run:
            reasons.append(f"confirmation {i} failed: {run['error']}")
            continue
        gms.append(run["geomean"])
        if run["geomean"] < min_gm:
            reasons.append(f"confirmation {i}: geomean {run['geomean']:.4f} < {min_gm}")
        low = min(run["rows"], key=lambda r: r["speedup"])
        worst.append(low["speedup"])
        if low["speedup"] < min_wl:
            reasons.append(f"confirmation {i}: shape {low['shape']} causal={low['causal']} "
                           f"{low['speedup']:.4f} < {min_wl}")
        heldout = [r["speedup"] for r in run["rows"] if tuple(r["shape"][:4]) not in seen_shapes]
        if heldout:
            held.append(geomean(heldout))
            if held[-1] < min_gm:
                reasons.append(f"confirmation {i}: held-out geomean {held[-1]:.4f} < {min_gm}")
        cov = run.get("coverage")
        if cov and cov.get("missing"):
            reasons.append(f"confirmation {i}: {len(cov['missing'])} of {cov['kernels']} kernels in the binary "
                           "were not exercised by validation")
        cand, base = run["accuracy"].get("candidate"), run["accuracy"].get("baseline")
        if cand and base:
            for metric in ("max_output_error", "max_lse_error"):
                if cand[metric] > growth * base[metric] + 1e-4:
                    reasons.append(f"confirmation {i}: {metric} {cand[metric]:.2e} vs baseline {base[metric]:.2e}")
    return {
        "passed": bool(gms) and len(gms) == len(runs) and not reasons,
        "reasons": reasons,
        "geomean": sum(gms) / len(gms) if gms else None,
        "heldout_geomean": sum(held) / len(held) if held else None,
        "worst_workload": min(worst) if worst else None,
    }


def trial_summaries(rows):
    """报告中“全部试验”表所需的字段。"""
    keys = ("id", "config", "status", "geomean", "compile_seconds", "origin", "identical_to", "cubin_sha")
    return [{**{k: r.get(k) for k in keys}, "error": " ".join((r.get("error") or "").split())[:160]} for r in rows]


def choose(project, passing):
    """在通过门限的候选中选择：差距在 simplify_tolerance 以内时，取 flag 更少的配置（简约优先）。"""
    best = max(c["gate"]["geomean"] for c in passing)
    tol = project.policy["simplify_tolerance"]
    close = [c for c in passing if c["gate"]["geomean"] >= best * (1 - tol)]
    return min(close, key=lambda c: (len(project.non_default(c["config"])), -c["gate"]["geomean"]))


class Tuner:
    def __init__(self, project, kb, fingerprint, workers=4, seed=0):
        self.p, self.kb, self.fp = project, kb, fingerprint
        self.target = kb.get_target(fingerprint)
        if not self.target:
            raise KeyError(f"unknown target {fingerprint}")
        self.kernel = self.target["kernel"]
        self.input_sha = self.target["input_sha"]
        self.input_path = str(kb.blob_path(self.input_sha))
        self.toolchain_fp = self.target["toolchain_fp"]
        if project.toolchain_fingerprint() != self.toolchain_fp:
            raise RuntimeError("toolchain changed since this target was registered; register it again")
        self.evaluator_fp = project.evaluator_fingerprint()
        self.policy = project.policy
        self.profile = self.policy["search_profile"]
        self.workers = max(1, workers)
        self.seed = seed
        self.cache = StageCache(project)
        self.gpu = GpuLock(project)
        self.dir = project.state / "runs" / self.kernel / fingerprint[:12]
        self.dir.mkdir(parents=True, exist_ok=True)
        self.stats = {"new_measurements": 0, "reused": 0, "gpu_evaluations": 0,
                      "compile_seconds": 0.0, "compile_seconds_saved": 0.0}
        self._stats_lock = threading.Lock()
        self.baseline = None
        self.notes = {"warm_starts": [], "history_adopted": 0}

    def log(self, message):
        log(self.p, f"[{self.kernel}:{self.fp[:8]}] {message}")

    def _bump(self, **values):
        with self._stats_lock:
            for k, v in values.items():
                self.stats[k] += v

    def _evaluate(self, cubin, profile, rounds, label, retries=1):
        """调用项目 evaluator；计时噪声/崩溃重试，确定性的数值错误不重试。调用方持有 GPU 锁。"""
        last = None
        for _ in range(retries + 1):
            out = self.dir / "evals" / f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}-{label}-{profile}.json"
            self._bump(gpu_evaluations=1)
            try:
                return run_evaluator(self.p, self.kernel, cubin, self.baseline["artifact"], profile, rounds, out)
            except EvalError as exc:
                last = exc
                if exc.kind == "numerical":
                    break
        raise last

    def _record(self, row):
        row["id"] = self.kb.add_trial(row)
        self._bump(new_measurements=1)
        value = f"{row['geomean']:.4f}x" if row.get("geomean") is not None else ""
        self.log(f"[{row['phase']}] {row['origin']:<10} {describe(self.p, row['config'])} -> {row['status']} {value}")
        return row

    # ------------------------------------------------------------------ 测量
    def measure(self, config, origin, phase, fresh=False):
        """编译 + 去重 + 评测一个配置；结果写入知识库并返回。可在多个线程中并发调用。

        fresh=True 时不复用历史导入的测量：消融比较必须来自同一评测器、同一时期。
        """
        config = self.p.normalize(config)
        key = canonical(config)
        hit = self.kb.find_trial(self.fp, key, self.profile, self.evaluator_fp, allow_history=not fresh)
        if hit:
            self._bump(reused=1)
            return hit
        row = {"fingerprint": self.fp, "kernel": self.kernel, "config_key": key, "config": config,
               "origin": origin, "phase": phase, "profile": self.profile,
               "rounds": self.policy["search_rounds"], "evaluator_fp": self.evaluator_fp}
        try:
            build = self.cache.build(self.input_path, self.input_sha, config, self.toolchain_fp)
        except CompileError as exc:
            # 被外部信号杀掉（如内存不足）：不是对配置的结论，同 noisy 不复用、不算不可行
            row.update(status="compile_killed" if exc.kind == "killed" else "compile_failed", error=str(exc))
            return self._record(row)
        self._bump(compile_seconds=build.spent_seconds,
                   compile_seconds_saved=build.full_seconds - build.spent_seconds)
        row.update(cubin_sha=build.sha, resources=summarize_resources(build.resources),
                   stages=[{k: s[k] for k in ("stage", "input_sha", "output_sha", "seconds", "cached")}
                           for s in build.stages],
                   compile_seconds=build.full_seconds)
        if self.baseline and build.sha == self.baseline["cubin_sha"]:
            row.update(status="duplicate", geomean=1.0, identical_to="baseline")
            return self._record(row)
        with self.gpu:
            prior = self.kb.find_cubin(self.fp, build.sha, self.profile, self.evaluator_fp,
                                       allow_history=not fresh)
            if prior:
                row.update(status="duplicate" if prior["status"] == "passed" else prior["status"],
                           geomean=prior["geomean"], rows=prior["rows"], accuracy=prior["accuracy"],
                           error=prior["error"], identical_to=f"trial {prior['id']}")
                return self._record(row)
            try:
                m = self._evaluate(build.artifact, self.profile, self.policy["search_rounds"], "search")
                row.update(status="passed", geomean=m["geomean"], rows=m["rows"],
                           accuracy=m["accuracy"], report=m["report"])
            except EvalError as exc:
                status = "noisy" if exc.kind == "noisy" else "infeasible"
                row.update(status=status, error=str(exc), report=exc.report)
            return self._record(row)

    # ------------------------------------------------------------------ 阶段
    def prepare(self):
        config = self.p.default_config()
        build = self.cache.build(self.input_path, self.input_sha, config, self.toolchain_fp)
        self.baseline = {"cubin_sha": build.sha, "artifact": build.artifact, "build": build}
        self.stage_seconds = {s["stage"]: s["seconds"] for s in build.stages}
        features = feats.extract(self.p, build)
        self.target["features"] = features
        self.kb.set_target(self.fp, features=features)
        self.log(f"baseline cubin {build.sha[:12]}; stage seconds "
                 + ", ".join(f"{k}={v:.1f}" for k, v in self.stage_seconds.items()))
        # 基线自检：同一二进制放在两侧。数值失败说明基线本身/评测器有问题，直接终止。
        with self.gpu:
            check = self._evaluate(build.artifact, self.profile, self.policy["search_rounds"],
                                   "baseline-selfcheck", retries=2)
        self.baseline["selfcheck"] = {k: check[k] for k in ("geomean", "accuracy", "report")}
        self.baseline["search_shapes"] = sorted({tuple(r["shape"][:4]) for r in check.get("rows", [])})
        self.log(f"baseline self-check passed: same-binary ratio {check['geomean']:.4f}")
        if not self.kb.find_trial(self.fp, canonical(config), self.profile, self.evaluator_fp):
            self._record({
                "fingerprint": self.fp, "kernel": self.kernel, "config_key": canonical(config),
                "config": config, "origin": "baseline", "phase": "0", "profile": self.profile,
                "rounds": self.policy["search_rounds"], "evaluator_fp": self.evaluator_fp,
                "status": "duplicate", "geomean": 1.0, "identical_to": "baseline", "cubin_sha": build.sha,
                "resources": summarize_resources(build.resources), "compile_seconds": build.full_seconds,
                "accuracy": check["accuracy"], "report": check["report"]})

    def split_knobs(self):
        """按实测阶段耗时把 knob 分为昂贵（先搜索）与廉价（对决赛者网格细化）。"""
        total = sum(self.stage_seconds.values()) or 1.0
        share = self.policy["expensive_stage_share"]
        expensive = {s for s, t in self.stage_seconds.items() if t / total >= share}
        a = [k for k, knob in self.p.knobs.items() if knob.stage in expensive]
        b = [k for k in self.p.knobs if k not in a]
        return (a, b) if a else (b, [])

    def adopt_history(self):
        """采纳与当前目标完全对应的历史测量（同一 IR 或同一默认 opt 输出、同一工具链）。"""
        first = self.baseline["build"].stages[0]
        first_knobs = [k for k, kn in self.p.knobs.items() if kn.stage == first["stage"]]
        adopted = 0
        for h in self.kb.history(self.kernel):
            same_raw = h["input_stage"] == "raw" and h["input_sha"] == self.input_sha
            same_opt = h["input_stage"] == "optimized" and h["input_sha"] == first["output_sha"]
            if h["toolchain_fp"] != self.toolchain_fp or not (same_raw or same_opt):
                continue
            if not h["representable"] or h["profile"] != self.profile or h["status"] not in FEASIBLE + INFEASIBLE:
                continue
            config = self.p.normalize(h["config"])
            if same_opt and any(config[k] is not None for k in first_knobs):
                continue
            key = canonical(config)
            if self.kb.find_trial(self.fp, key, self.profile, self.evaluator_fp):
                continue
            self.kb.add_trial({
                "fingerprint": self.fp, "kernel": self.kernel, "config_key": key, "config": config,
                "origin": f"history:{h['run']}/{h['trial']}", "phase": "H", "profile": self.profile,
                "status": h["status"], "geomean": h["geomean"], "cubin_sha": h["cubin_sha"],
                "rows": [{"speedup": x} for x in h["per_workload"] or []], "evaluator_fp": "history"})
            adopted += 1
        self.notes["history_adopted"] = adopted
        if adopted:
            self.log(f"adopted {adopted} historical measurements as search priors")

    def warm_starts(self, seeds=()):
        """热启动候选：调用方给出的种子 → 上一版本推荐 → 历史优胜 → 相似内核迁移。返回 [(config, [原因])]。"""
        out = {}
        min_gm = self.policy["min_geomean_speedup"]

        def add(config, reason):
            config = self.p.normalize(config, strict=False)
            if self.p.representable(config) and self.p.non_default(config):
                out.setdefault(canonical(config), (config, []))[1].append(reason)

        for config, reason in seeds:  # 例如 fa-option-agent 排序阶段测得的最佳组合
            add(config, reason)

        # 评测器或门限改变后：先在当前评测器下重新确认现有推荐，以及旧评测器下最好的几个配置。
        current = self.kb.get_recommendation(self.fp)
        if current and current["status"] in ("validated", "accepted", "stale"):
            add(current["config"], f"current {current['status']} recommendation, re-confirmed under the current evaluator")
        earlier = {}
        for r in self.kb.trials(self.fp, self.profile):
            if (r["status"] == "passed" and r["evaluator_fp"] not in (self.evaluator_fp, "history")
                    and (r["geomean"] or 0) >= min_gm and r["cubin_sha"]):
                old = earlier.get(r["cubin_sha"])
                if old is None or len(self.p.non_default(r["config"])) < len(self.p.non_default(old["config"])):
                    earlier[r["cubin_sha"]] = r
        for r in sorted(earlier.values(), key=lambda r: -r["geomean"])[:3]:
            add(r["config"], f"{r['geomean']:.3f}x under a previous evaluator version")
        for rec in self.kb.recommendations(self.kernel):
            if rec["fingerprint"] != self.fp and rec["status"] in ("validated", "accepted", "stale"):
                add(rec["config"], f"previous {rec['status']} recommendation for an older build "
                                   f"({rec['fingerprint'][:8]})")
        for h in self.kb.history(self.kernel):
            if h["status"] == "passed" and (h["geomean"] or 0) >= min_gm:
                same = "same IR" if h["input_sha"] == self.input_sha else "older IR"
                add(h["config"], f"history {h['run']} ({h['geomean']:.3f}x, {h['profile']} profile, {same})")
        scored = []
        for t in self.kb.targets():
            if t["fingerprint"] != self.fp and t.get("features") and t["kernel"]:
                sim = feats.similarity(self.target["features"], t["features"])
                if sim >= self.policy["transfer_min_similarity"]:
                    scored.append((sim, t))
        for sim, t in sorted(scored, key=lambda x: -x[0])[:3]:
            rec = self.kb.get_recommendation(t["fingerprint"])
            if rec and rec["status"] in ("validated", "accepted"):
                add(rec["config"], f"transfer: {t['kernel']} recommendation (similarity {sim:.3f})")
            simplest = {}  # 每个二进制取 flag 最少的配置，避免迁移无效 flag
            for r in self.kb.trials(t["fingerprint"], self.profile):
                if r["status"] in FEASIBLE and (r["geomean"] or 0) >= min_gm and r["cubin_sha"]:
                    old = simplest.get(r["cubin_sha"])
                    if old is None or len(self.p.non_default(r["config"])) < len(self.p.non_default(old["config"])):
                        simplest[r["cubin_sha"]] = r
            for r in sorted(simplest.values(), key=lambda r: -r["geomean"])[:2]:
                add(r["config"], f"transfer: {t['kernel']} {r['geomean']:.3f}x (similarity {sim:.3f})")
        return list(out.values())

    def run_warm_starts(self, warm):
        if not warm:
            return
        self.log(f"warm start: {len(warm)} candidate configs from knowledge base")
        with ThreadPoolExecutor(self.workers) as pool:
            rows = list(pool.map(lambda w: self.measure(w[0], "warm", "W"), warm))
        for (config, reasons), row in zip(warm, rows):
            self.notes["warm_starts"].append({
                "config": self.p.non_default(config), "reasons": reasons,
                "status": row["status"], "geomean": row.get("geomean")})

    # 创建 Optuna Study 以及一些超参选项 (TPE sampler 、objective 目标函数等)
    def search(self, a, b, trials, minutes):
        space = {k: self.p.knobs[k].values for k in a}
        storage = optuna.storages.RDBStorage(
            f"sqlite:///{self.p.state / 'optuna.sqlite3'}", engine_kwargs={"connect_args": {"timeout": 60}})
        sampler = optuna.samplers.TPESampler(
            seed=self.seed, multivariate=True, constant_liar=self.workers > 1, n_startup_trials=6,
            constraints_func=lambda t: t.user_attrs.get("constraints", (0.0,)))
        study = optuna.create_study(
            study_name=f"{self.kernel}:{self.fp[:12]}:{self.evaluator_fp[:8]}:A",
            storage=storage, sampler=sampler, direction="maximize", load_if_exists=True)
        self._seed_study(study, a, b)
        if trials <= 0 or not a:
            return study
        fixed = {k: None for k in self.p.knobs if k not in a}  # 廉价 knob 与只在 polish 中尝试的 knob

        def objective(trial):
            params = {k: trial.suggest_categorical(k, space[k]) for k in a}
            row = self.measure({**params, **fixed}, trial.user_attrs.get("origin", "tpe"), "A")
            trial.set_user_attr("kb_id", row["id"])
            trial.set_user_attr("status", row["status"])
            if row["status"] in FEASIBLE:
                trial.set_user_attr("constraints", (0.0,))
                return row["geomean"]
            if row["status"] in INFEASIBLE:
                trial.set_user_attr("constraints", (1.0,))
                return 0.0
            raise RuntimeError(row.get("error") or row["status"])

        start, t0 = self.stats["new_measurements"], time.monotonic()

        def stopper(study, trial):
            if self.stats["new_measurements"] - start >= trials or time.monotonic() - t0 > minutes * 60:
                study.stop()

        self.log(f"search: TPE over {len(a)} expensive-stage knobs, budget {trials} new configs / "
                 f"{minutes} min, {self.workers} parallel compiles")
        study.optimize(objective, n_trials=trials * 6, n_jobs=self.workers, callbacks=[stopper],
                       catch=(RuntimeError,), gc_after_trial=False)
        return study

    def _seed_study(self, study, a, b):
        """把知识库中已有的测量（历史、热启动、以往运行）注入 TPE，使搜索从已知信息出发。"""
        known = {t.user_attrs.get("kb_id") for t in study.trials}
        dists = {k: optuna.distributions.CategoricalDistribution(self.p.knobs[k].values) for k in a}
        added = 0
        for r in self.kb.trials(self.fp, self.profile):
            config = self.p.normalize(r["config"], strict=False)
            if (r["id"] in known or any(v is not None for k, v in config.items() if k not in a)
                    or not self.p.representable(config)):
                continue
            if r["status"] in FEASIBLE and r["geomean"] is not None:
                value, constraint = r["geomean"], (0.0,)
            elif r["status"] in INFEASIBLE:
                value, constraint = 0.0, (1.0,)
            else:
                continue
            study.add_trial(optuna.trial.create_trial(
                params={k: config[k] for k in a}, distributions=dists, value=value,
                user_attrs={"kb_id": r["id"], "status": r["status"], "origin": r["origin"]},
                system_attrs={"constraints": constraint}))
            added += 1
        if added:
            self.log(f"seeded TPE with {added} known measurements")

    def ranked(self):
        """可行测量按二进制去重（同一 cubin 取 flag 最少的配置），按搜索分数降序。"""
        best = {}
        for r in self.kb.trials(self.fp, self.profile):
            if r["status"] not in FEASIBLE or r["geomean"] is None:
                continue
            if r["evaluator_fp"] != self.evaluator_fp and not r["origin"].startswith("history:"):
                continue
            key = r["cubin_sha"] or r["config_key"]
            simpler = (len(self.p.non_default(r["config"])), r["id"])
            if key not in best or simpler < (len(self.p.non_default(best[key]["config"])), best[key]["id"]):
                best[key] = r
        return sorted(best.values(), key=lambda r: -r["geomean"])

    def refine(self, a, b):
        if not b:
            return
        finalists, seen = [], set()
        for r in self.ranked():
            proj = {k: r["config"][k] for k in a}
            if canonical(proj) not in seen:
                seen.add(canonical(proj))
                finalists.append(proj)
            if len(finalists) >= self.policy["finalists"]:
                break
        grid = list(itertools.product(*[self.p.knobs[k].values for k in b]))
        if len(grid) > self.policy["max_refine_grid"]:
            grid = random.Random(self.seed).sample(grid, self.policy["max_refine_grid"])
        jobs = [{**f, **dict(zip(b, combo))} for f in finalists for combo in grid]
        self.log(f"refine: {len(finalists)} finalists x {len(grid)} cheap-stage combinations ({', '.join(b)})")
        with ThreadPoolExecutor(self.workers) as pool:
            list(pool.map(lambda c: self.measure(c, "refine", "B"), jobs))

    def on_off(self, knob):
        """取值只有省略与 true/false 的 knob（开关）。"""
        values = [v for v in self.p.knobs[knob].values if v is not None]
        return bool(values) and all(isinstance(v, bool) for v in values)

    def polish(self, b, flips=()):
        """把目前最好的配置的每个廉价阶段 knob 逐个改为它的其他取值，各测一次。网格细化在组合多时随机
        抽样，run(polish_only=...) 的 knob 也不在网格中；而廉价选项的作用常常只在调优后的配置上出现：
        fwd32 上 --nvptx-prec-divf32=0 单独 +0.6%，叠加在调优配置上 +1.7%，排序因此没有选中它。
        flips：昂贵阶段的开关，也逐个翻转（每个需要完整编译 opt，所以只翻转开关、不试数值）。TPE 不一定在
        最好的流水线上试过它们：bwd256 的 --simplifycfg-sink-common=false 只与插件流水线一起才有效（+0.9%）。
        只加一个 knob 的噪声赢家由 simplify 去掉（贡献 < simplify_tolerance）。"""
        best = next(iter(self.ranked()), None)
        knobs = list(flips) + list(b)  # 开关在前：opt 编译最慢，先开始
        if not knobs or not best:
            return
        config = self.p.normalize(best["config"])
        jobs = [{**config, k: v} for k in knobs for v in self.p.knobs[k].values if v != config[k]]
        self.log(f"polish: {len(jobs)} single changes to the best configuration so far: cheap-stage "
                 f"({', '.join(b) or '-'})" + (f", expensive-stage on/off ({', '.join(flips)})" if flips else ""))
        with ThreadPoolExecutor(self.workers) as pool:
            list(pool.map(lambda c: self.measure(c, "polish", "P"), jobs))

    def simplify(self, row):
        """贪心消融：按阶段成本从低到高逐个回退 knob，性能损失 < tolerance 即删除。

        所有比较都使用本评测器的新鲜测量（必要时重测胜者），不与历史数值混比。
        """
        config = self.p.normalize(row["config"])
        ref = self.measure(config, "ablation", "S", fresh=True)["geomean"]
        tol = self.policy["simplify_tolerance"]
        cost = lambda k: self.stage_seconds.get(self.p.knobs[k].stage, 0.0)
        steps = []
        for knob in sorted(self.p.non_default(config), key=cost):
            r = self.measure({**config, knob: None}, "ablation", "S", fresh=True)
            removable = r["status"] in FEASIBLE and r["geomean"] >= ref * (1 - tol)
            steps.append({"knob": knob, "value": config[knob], "status": r["status"],
                          "geomean_without": r.get("geomean"), "removed": removable})
            if removable:
                config = {**config, knob: None}
        final = self.measure(config, "ablation", "S", fresh=True)
        contributions = []
        for knob, value in self.p.non_default(config).items():
            r = self.measure({**config, knob: None}, "ablation", "S", fresh=True)
            contributions.append({"knob": knob, "value": value, "flag": self.p.knobs[knob].label(value),
                                  "status": r["status"], "geomean_without": r.get("geomean")})
        removed = [s["knob"] for s in steps if s["removed"]]
        if removed:
            self.log(f"simplify: removed {', '.join(removed)} (no measurable contribution)")
        return config, {"reference": ref, "final": final.get("geomean"), "steps": steps,
                        "contributions": contributions}

    def confirm(self, config, label):
        build = self.cache.build(self.input_path, self.input_sha, config, self.toolchain_fp)
        runs = []
        for i in range(self.policy["confirmations"]):
            with self.gpu:
                try:
                    runs.append(self._evaluate(build.artifact, self.policy["holdout_profile"],
                                               self.policy["confirm_rounds"], f"confirm-{label}-{i + 1}"))
                except EvalError as exc:
                    runs.append({"error": str(exc), "kind": exc.kind})
        verdict = gate(self.policy, runs, search_shapes(self.p, self.baseline.get("search_shapes")))
        self.log(f"confirm {describe(self.p, config)}: "
                 + ("PASS" if verdict["passed"] else "FAIL " + "; ".join(verdict["reasons"]))
                 + (f" geomean {verdict['geomean']:.4f}" if verdict["geomean"] else ""))
        return {"config": config, "build": build, "runs": runs, "gate": verdict}

    # ------------------------------------------------------------------ 主流程
    def run(self, trials=24, minutes=60, refine=True, seeds=(), polish_only=()):
        """polish_only：只在 polish 中逐个尝试的 knob（不进入 TPE 与细化网格），例如排序没有选中的选项。
        昂贵阶段的开关（排序没有选中的，以及 TPE 搜索的）也在 polish 中逐个翻转。"""
        started = time.time()
        self.kb.set_target(self.fp, status="tuning")
        self.polish_only = sorted(polish_only)
        try:
            self.prepare()
            a, b = self.split_knobs()
            self.adopt_history()
            self.run_warm_starts(self.warm_starts(seeds))
            self.search([k for k in a if k not in self.polish_only], b, trials, minutes)
            if refine:
                self.refine(a, [k for k in b if k not in self.polish_only])
                self.polish(b, [k for k in a if self.on_off(k) or k in self.polish_only])
            rec = self.decide(a, b, started)
        except KeyboardInterrupt:
            self.kb.set_target(self.fp, status="queued")
            raise
        except Exception as exc:
            self.kb.set_target(self.fp, status="failed", note=str(exc)[:500])
            raise
        self.kb.set_target(self.fp, status="done", note=None)
        return rec

    def decide(self, a, b, started):
        ranked = self.ranked()
        base_sha = self.baseline["cubin_sha"]
        min_gm = self.policy["min_geomean_speedup"]
        candidates = [r for r in ranked if r["geomean"] >= min_gm and r["cubin_sha"] != base_sha]
        ablation, confirmed, chosen = None, [], None
        if candidates:
            simplified, ablation = self.simplify(candidates[0])
            seen = {base_sha}
            for config in [simplified] + [r["config"] for r in candidates[1:]]:
                if len(confirmed) >= self.policy["finalists"]:
                    break
                sha = self.cache.build(self.input_path, self.input_sha, config, self.toolchain_fp).sha
                if sha not in seen:
                    seen.add(sha)
                    confirmed.append(self.confirm(config, f"c{len(confirmed)}"))
            passing = [c for c in confirmed if c["gate"]["passed"]]
            if passing:
                chosen = choose(self.p, passing)

        all_rows = self.kb.trials(self.fp, self.profile)
        evidence = {
            "search_profile": self.profile, "holdout_profile": self.policy["holdout_profile"],
            "search_shapes": [list(s) for s in self.baseline.get("search_shapes", [])],
            "finalists": self.policy["finalists"],
            "split": {"expensive": a, "cheap": b, "polish_only": getattr(self, "polish_only", []),
                      "stage_seconds": self.stage_seconds},
            "baseline": {"cubin_sha": base_sha, "selfcheck": self.baseline["selfcheck"],
                         "resources": summarize_resources(self.baseline["build"].resources),
                         "compile_seconds": self.baseline["build"].full_seconds},
            "ranked": [{k: r.get(k) for k in ("id", "config", "geomean", "status", "origin", "cubin_sha",
                                              "resources", "compile_seconds")} for r in ranked[:12]],
            "infeasible": [{"config": self.p.non_default(r["config"]), "status": r["status"],
                            "error": " ".join((r.get("error") or "").split())[:160], "origin": r["origin"]}
                           for r in all_rows if r["status"] in INFEASIBLE],
            "measurements": len(all_rows),
            "trials": trial_summaries(all_rows),
            "input_sha": self.input_sha,
            "search": {"sampler": "Optuna TPE (multivariate, constraint-aware) on expensive-stage knobs, then grid "
                                  "refinement of cheap-stage knobs, then one change at a time on the best "
                                  "(cheap-stage values and expensive-stage on/off flags)",
                       "seed": self.seed, "optuna": optuna.__version__},
            "ablation": ablation,
            "confirmed": [{"config": self.p.non_default(c["config"]), "cubin_sha": c["build"].sha,
                           "gate": c["gate"], "runs": c["runs"]} for c in confirmed],
            "notes": self.notes, "stats": self.stats, "duration_seconds": time.time() - started,
        }
        rec = {"fingerprint": self.fp, "kernel": self.kernel, "baseline_cubin_sha": base_sha,
               "evaluator_fp": self.evaluator_fp, "toolchain_fp": self.toolchain_fp, "evidence": evidence}
        if chosen:
            build = chosen["build"]
            status = "accepted" if self.policy["apply_mode"] == "auto" else "validated"
            rec.update(status=status, config=chosen["config"], flags=self.p.flags_by_stage(chosen["config"]),
                       cubin_sha=build.sha,
                       stage_rules=[{k: s[k] for k in ("stage", "input_sha", "output_sha", "flags")}
                                    for s in build.stages])
            evidence["chosen"] = {"gate": chosen["gate"], "resources": summarize_resources(build.resources),
                                  "compile_seconds": build.full_seconds}
            self.log(f"RECOMMEND ({status}): {describe(self.p, chosen['config'])} "
                     f"confirmed {chosen['gate']['geomean']:.4f}x")
        else:
            rec.update(status="no_gain", config=self.p.default_config(), flags={}, cubin_sha=base_sha,
                       stage_rules=[])
            self.log("no configuration passed the confirmation gate; keep compiler defaults")
        rec["report"] = str(write_recommendation(self.p, rec, chosen["build"] if chosen else None))
        self.kb.put_recommendation(rec)
        return rec
