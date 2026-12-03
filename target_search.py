"""可选的 nvcc 目标搜索模式：固定基线、全局预算、分批 TPE、局部细化、独立确认。

仅对已经完成普通模式的内核运行；复用其安全搜索空间和编译缓存，结果单独保存。
"""
from __future__ import annotations

from collections import deque
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from dataclasses import asdict, dataclass
from datetime import datetime
import json
import math
import os
from pathlib import Path
import random
import shutil
import time
from zoneinfo import ZoneInfo

import optuna
import yaml

from agent.deadline import BudgetExpired, remaining
from agent.evaluation import EvalError, GpuLock, geomean, run_evaluator
from agent.pipeline import CompileError, StageCache
from agent.spec import Project, canonical, sha256_file
from gpu_guard import STARTUP_ENV, startup_check


@dataclass
class TargetPolicy:
    speedup: float = 1.03
    minutes: float = 300
    reserve_minutes: float | None = None
    workers: int = 4
    batch_size: int = 12
    min_unique: int = 40
    patience_trials: int = 30
    patience_minutes: float = 60
    improvement_epsilon: float = .005
    local_every: int = 3
    local_regression_fraction: float = .10
    local_bad_values: int = 2
    confirmations: int = 3
    finalists: int = 3
    seed: int = 0

    def __post_init__(self):
        for name in ("speedup", "minutes", "patience_minutes", "improvement_epsilon"):
            if not math.isfinite(getattr(self, name)) or getattr(self, name) <= 0:
                raise ValueError(f"target_search.{name} must be finite and positive")
        if self.speedup <= 1:
            raise ValueError("target speedup must exceed 1 (e.g. 1.03)")
        for name in ("workers", "batch_size", "min_unique", "patience_trials", "confirmations", "finalists",
                     "local_every", "local_bad_values"):
            if not isinstance(getattr(self, name), int) or getattr(self, name) < 1:
                raise ValueError(f"target_search.{name} must be a positive integer")
        if self.confirmations < 3:
            raise ValueError("target mode requires at least three independent confirmations")
        if self.local_every < 2:
            raise ValueError("target_search.local_every must leave room for TPE (at least 2)")
        if not math.isfinite(self.local_regression_fraction) or not 0 < self.local_regression_fraction < 1:
            raise ValueError("target_search.local_regression_fraction must be between 0 and 1")
        if self.reserve_minutes is None:
            self.reserve_minutes = min(60, self.minutes * .2)
        if not math.isfinite(self.reserve_minutes) or not 0 < self.reserve_minutes < self.minutes:
            raise ValueError("confirmation reserve must be positive and smaller than the total budget")


def save(path, value):
    """原子更新检查点，避免中断留下半个 JSON。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, allow_nan=False, default=str) + "\n")
    temp.replace(path)


def validation_key(row):
    return canonical([row.get(k) for k in ("case", "options", "shape", "causal", "seed", "scale")])


def error_map(report):
    return {validation_key(r): r for r in report["validation"] if r["artifact"] == "candidate"}


def accuracy_regressions(report, reference):
    """逐个输入对照初始 tuned 误差；不因换成 nvcc 时间基线而放松精度。"""
    rows = error_map(report)
    if rows.keys() != reference.keys():
        return ["validation cases differ from the numerical anchor"]
    return [f"{key}: {metric}" for key, r in rows.items()
            for metric in ("max_abs_output_error", "max_abs_lse_error")
            if r[metric] > reference[key][metric] + 1e-6]


def verdict(runs, expected, target=1.03, floor=.98):
    """每个独立进程都需通过门限，不能靠平均数掩盖失败的一次。"""
    reasons = []
    if len(runs) != expected:
        reasons.append(f"only {len(runs)}/{expected} independent confirmations finished")
    for i, run in enumerate(runs, 1):
        if run.get("error"):
            reasons.append(f"repeat {i}: {run['error']}")
            continue
        if run["geomean"] < target:
            reasons.append(f"repeat {i}: {run['geomean']:.6f}x < {target}")
        if min(r["speedup"] for r in run["rows"]) < floor:
            reasons.append(f"repeat {i}: a workload is below {floor}x")
        if run.get("accuracy_regressions"):
            reasons.append(f"repeat {i}: accuracy regression")
        if not (run.get("coverage") or {}).get("complete", True) or (run.get("coverage") or {}).get("missing"):
            reasons.append(f"repeat {i}: incomplete kernel coverage")
    return {"passed": not reasons and bool(runs), "reasons": reasons,
            "geomean": geomean(r["geomean"] for r in runs if "geomean" in r) if any("geomean" in r for r in runs) else None}


def stalled(policy, unique, since_unique, elapsed):
    return (unique >= policy.min_unique and since_unique >= policy.patience_trials
            and elapsed >= policy.patience_minutes * 60)


def create_project(run, folder, policy):
    """复制已测试的搜索空间；不调用会重建普通 search 目录的 Run.project。"""
    old = run.dir / "search/project.yaml"
    required = [run.dir / f"{p}.json" for p in ("discover", "screen", "rank", "search", "nvcc")]
    if not old.exists() or any(not p.exists() for p in required):
        raise ValueError("--target-nvcc requires a tested kernel; finish the normal run first")
    search = json.loads((run.dir / "search.json").read_text())
    rec = json.loads(Path(search["report"]).with_name("recommendation.json").read_text())
    nvcc = json.loads((run.dir / "nvcc.json").read_text())
    source = Project(old)
    data = yaml.safe_load(old.read_text())
    data.update(root=str(source.root), state_dir=str(folder), project="fa-target-nvcc")
    # The original profiles stay unchanged. Reserved shapes are never timed in search.
    workloads = json.loads(source.resolve(source.evaluator["workloads_file"]).read_text())
    workloads["target_holdout"] = [[1,768,768,8], [2,1536,1536,4], [3,256,384,8], [1,1024,1536,4]]
    workloads["split_target_holdout"] = [[2,2,3072,8], [3,8,6144,4], [1,16,1536,8], [4,1,12288,4]]
    save(folder / "workloads.json", workloads)
    data["evaluator"]["workloads_file"] = str(folder / "workloads.json")
    data["evaluator"]["command"] += ["--workload-file", str(folder / "workloads.json"), "--launches", "100"]
    data["policy"] = {**source.policy, "search_profile": "extended", "require_idle_gpu": False}
    (folder / "project.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
    shared = source.state / "cache"
    (folder / "cache").symlink_to(shared.resolve(), target_is_directory=True)
    (folder / "gpu.lock").symlink_to((run.dir.parent / "gpu.lock").resolve())
    project = Project(folder / "project.yaml")
    raw_sha = rec["evidence"]["input_sha"]
    raw = source.state / "cas" / raw_sha[:2] / raw_sha
    if sha256_file(raw) != raw_sha:
        raise ValueError("saved raw IR hash differs from the recommendation")
    if project.toolchain_fingerprint() != rec["toolchain_fp"]:
        raise ValueError("saved recommendation uses a different toolchain; run the normal mode again")
    copies = {"raw.bc": raw, "nvcc.cubin": Path(nvcc["nvcc_cubin"]), "incumbent.cubin": Path(nvcc["tuned_cubin"])}
    for name, path in copies.items():
        shutil.copy2(path, folder / name)
    if sha256_file(folder / "incumbent.cubin") != rec["cubin_sha"]:
        raise ValueError("saved tuned cubin differs from the recommendation")
    save(folder / "original-recommendation.json", rec)
    save(folder / "original-nvcc.json", nvcc)
    return project, rec


class TargetSearch:
    def __init__(self, run, policy):
        self.run, self.policy = run, policy
        self.started = time.monotonic()
        self.end = self.started + policy.minutes * 60
        self.search_end = self.end - policy.reserve_minutes * 60
        stamp = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d-%H%M%S-%f")
        self.folder = run.dir / "target-runs" / stamp
        self.folder.mkdir(parents=True)
        (self.folder.parent / "LATEST").write_text(str(self.folder) + "\n")
        protected = [run.dir / f"{p}.json" for p in ("discover", "screen", "rank", "search", "nvcc")]
        protected += [run.dir / "RECOMMENDATION.md", run.dir.parent / "kernel_optimization.xlsx"]
        self.record = {"mode": "target-nvcc", "kernel": run.kernel.stem, "status": "preparing",
                       "policy": asdict(policy), "trials": [], "checkpoints": [], "finalists": [],
                       "protected": {str(p): sha256_file(p) for p in protected if p.exists()},
                       "stop_reason": None, "unique_valid_binaries": 0, "proposal_reuses": 0,
                       "holdout_usage": "reserved within this run; not claimed globally unseen"}
        self.configs, self.binaries, self.pending_keys = {}, {}, set()
        self.local, self.queued, self.anchors = deque(), set(), {}
        self.local_history = {}
        self.deprioritized_contexts = set()
        self.unique, self.last_gain_unique = 0, 0
        self.last_gain_time, self.last_gain_score = self.started, 0
        self.broadened = False
        self.random = random.Random(policy.seed)
        self.checkpointed = set()
        self._save()

    def log(self, text):
        line = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%H:%M:%S ") + text
        print(line, flush=True)
        with (self.folder / "agent.log").open("a") as stream:
            stream.write(line + "\n")

    def _save(self):
        self.record["elapsed_seconds"] = time.monotonic() - self.started
        self.record["unique_valid_binaries"] = self.unique
        save(self.folder / "SUMMARY.json", self.record)
        write_report(self.folder, self.record)

    def measure(self, cubin, label, profile="extended", rounds=31, deadline=None, anchor=True):
        deadline = self.end if deadline is None else deadline
        output = self.folder / "evals" / f"{label}.json"
        for attempt in range(3):
            path = output if attempt == 0 else output.with_stem(output.stem + f"-retry{attempt}")
            try:
                with GpuLock(self.project, deadline=deadline):
                    result = run_evaluator(self.project, self.run.kernel.stem, str(cubin), str(self.folder / "nvcc.cubin"),
                                           profile, rounds, path, deadline=deadline)
                break
            except EvalError as exc:
                if exc.kind != "noisy" or attempt == 2:
                    raise
        raw = json.loads(path.read_text())
        if raw["artifacts"]["candidate"]["sha256"] != sha256_file(cubin):
            raise RuntimeError("evaluator measured the wrong candidate")
        if raw["artifacts"]["baseline"]["sha256"] != self.record["nvcc_sha256"]:
            raise RuntimeError("nvcc baseline changed")
        result["accuracy_regressions"] = accuracy_regressions(raw, self.anchors[profile]) if anchor else []
        if (result.get("coverage") or {}).get("missing"):
            raise EvalError("numerical", "selected-kernel coverage is incomplete", str(path))
        return result

    def prepare(self):
        remaining(self.end)
        self.project, self.rec = create_project(self.run, self.folder, self.policy)
        self.cache = StageCache(self.project)
        self.record["raw_sha256"] = sha256_file(self.folder / "raw.bc")
        self.record["nvcc_sha256"] = sha256_file(self.folder / "nvcc.cubin")
        self.record["incumbent_sha256"] = sha256_file(self.folder / "incumbent.cubin")
        self.record["space_sha256"] = sha256_file(self.folder / "project.yaml")
        self.record["toolchain_fp"] = self.rec["toolchain_fp"]
        sources = ["target_search.py", "optagent.py", "discovery.yaml", "autotuner/evaluate.py", "autotuner/kernels.py",
                   "autotuner/gpu_guard.py", "autotuner/tuning-agent/agent/deadline.py",
                   "autotuner/tuning-agent/agent/pipeline.py", "autotuner/tuning-agent/agent/evaluation.py"]
        self.record["source_sha256"] = {}
        for name in sources:
            source = Path(__file__).resolve().parent / name
            destination = self.folder / "source" / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            self.record["source_sha256"][name] = sha256_file(source)
        self._save()
        os.environ.pop(STARTUP_ENV, None)
        startup_check(self.project.evaluator.get("gpu_index", 0), self.folder / "gpu-startup.json",
                      timeout=min(60, remaining(self.end)), notify=self.log)
        # This check is inherited by every evaluator. No per-trial GPU-idle query.
        selfcheck = self.measure(self.folder / "nvcc.cubin", "nvcc-selfcheck", anchor=False, deadline=self.search_end)
        if abs(selfcheck["geomean"] - 1) > .01 or min(r["speedup"] for r in selfcheck["rows"]) < .98:
            raise ValueError("nvcc identical-binary selfcheck is unstable")
        self.record["selfcheck"] = selfcheck
        base = self.measure(self.folder / "incumbent.cubin", "incumbent-opening", anchor=False, deadline=self.search_end)
        self.anchors["extended"] = error_map(json.loads(Path(base["report"]).read_text()))
        self.record["opening"] = base
        self.last_gain_score = base["geomean"]
        # Verify that the saved flags still reproduce the archived binary.
        built = self.cache.build(self.folder / "raw.bc", self.record["raw_sha256"], self.rec["config"],
                                 self.rec["toolchain_fp"], deadline=self.search_end)
        if built.sha != self.record["incumbent_sha256"]:
            raise ValueError("saved configuration does not reproduce the incumbent binary")
        self.record["control_reproduced"] = True
        self.study = optuna.create_study(direction="maximize", study_name="target-nvcc-v1",
            storage=f"sqlite:///{self.folder / 'optuna.sqlite3'}", load_if_exists=True,
            sampler=optuna.samplers.TPESampler(seed=self.policy.seed, multivariate=True, constant_liar=True,
                n_startup_trials=6, constraints_func=lambda t: t.user_attrs.get("constraints", (1.0,))))
        initial = {"id": "incumbent", "config": self.project.normalize(self.rec["config"]), "status": "passed",
                   "cubin_sha": built.sha, "cubin": str(self.folder / "incumbent.cubin"), "geomean": base["geomean"],
                   "compile_seconds": 0, "full_compile_seconds": built.full_seconds, "measurement": base}
        self.binaries[built.sha] = initial
        self.configs[self.project.config_key(initial["config"])] = initial
        self.observe(initial)
        dists = {k: optuna.distributions.CategoricalDistribution(knob.values) for k,knob in self.project.knobs.items()}
        self.study.add_trial(optuna.trial.create_trial(params=initial["config"], distributions=dists,
            value=base["geomean"], user_attrs={"origin": "fresh-incumbent", "constraints": (0.0,)},
            system_attrs={"constraints": (0.0,)}))
        self.center = initial["config"]
        # Historical scores are never mixed with today's nvcc objective; only configurations seed the queue.
        for row in self.rec["evidence"].get("ranked", [])[:6]:
            self.enqueue(row["config"])
        self.neighbours(self.center)
        self.record["status"] = "searching"
        self._save()
        self.log(f"Target {self.policy.speedup:.3f}x nvcc; total {self.policy.minutes:g} min, "
                 f"reserve {self.policy.reserve_minutes:g} min; opening incumbent {base['geomean']:.6f}x")

    def enqueue(self, config):
        config = self.project.normalize(config)
        key = self.project.config_key(config)
        if (key not in self.queued and key not in self.configs and key not in self.pending_keys
                and self.project.representable(config)):
            self.local.append(config)
            self.queued.add(key)

    def neighbours(self, center, broad=False):
        keys = list(self.project.knobs)
        # Cheap backend changes run first; later TPE trials still search all stages jointly.
        keys.sort(key=lambda k: self.project.knobs[k].stage == "opt")
        for key in keys:
            for value in self.project.knobs[key].values:
                if value != center[key]:
                    self.enqueue({**center, key: value})
        if broad:
            for _ in range(self.policy.batch_size * 8):
                config = dict(center)
                for key in self.random.sample(keys, min(3, len(keys))):
                    config[key] = self.random.choice(self.project.knobs[key].values)
                self.enqueue(config)

    def refresh_local(self, center, broad=False):
        """丢弃旧中心的待测邻居；已运行的编译不取消，历史仍交给 TPE。"""
        self.center = self.project.normalize(center)
        self.local.clear()
        self.queued.clear()
        self.neighbours(self.center, broad=broad)

    def context_key(self, config, knob):
        # 除正在改变的选项外，其余值必须完全相同，避免把选项交互误判成全局坏选项。
        return canonical([knob, {k: v for k, v in config.items() if k != knob}])

    def observe(self, row):
        """按上下文索引正确候选；重复二进制可复用分数，但不算两份独立的坏结果。"""
        if row.get("geomean") is None or row["status"] not in ("passed", "duplicate_binary"):
            return
        for knob in self.project.knobs:
            context = self.context_key(row["config"], knob)
            self.local_history.setdefault(context, {})[canonical(row["config"][knob])] = row

    def local_risk(self, config):
        changed = [k for k in config if config[k] != self.center[k]]
        if len(changed) != 1:
            return None  # 多选项组合不能归因到单个选项。
        knob = changed[0]
        history = self.local_history.get(self.context_key(config, knob), {})
        bad = {r["cubin_sha"] for r in history.values()
               if r["config"][knob] != self.center[knob]
               and r["geomean"] < self.last_gain_score * (1 - self.policy.local_regression_fraction)}
        return knob if len(bad) >= self.policy.local_bad_values else None

    def take_local(self):
        """先取无明显风险的邻居；高风险项只延后，不禁止 TPE 或后续局部探索。"""
        available = deque()
        for config in self.local:
            key = self.project.config_key(config)
            if key not in self.configs and key not in self.pending_keys:
                available.append(config)
        self.local = available
        self.queued = {self.project.config_key(c) for c in self.local}
        if not self.local:
            return None
        index = 0
        for i, candidate in enumerate(self.local):
            knob = self.local_risk(candidate)
            if knob is None:
                index = i
                break
            context = self.context_key(candidate, knob)
            if context not in self.deprioritized_contexts:
                self.deprioritized_contexts.add(context)
                self.record.setdefault("local_deprioritizations", []).append(
                    {"knob": knob, "center": dict(self.center), "reference_score": self.last_gain_score})
                self.log(f"Local refinement: lower priority for {knob} neighbours in this context "
                         f"after {self.policy.local_bad_values} values produced distinct binaries with "
                         f">{100 * self.policy.local_regression_fraction:g}% lower scores; TPE remains unrestricted")
        config = self.local[index]
        del self.local[index]
        self.queued.discard(self.project.config_key(config))
        return config

    def best(self):
        return sorted((r for r in self.binaries.values() if r["status"] == "passed"),
                      key=lambda r: r["geomean"], reverse=True)

    def suggest(self, proposal):
        # 停滞后的扩展也遵守比例，不能把后续建议全部变成强制局部试验。
        if proposal % self.policy.local_every == 0:
            local = self.take_local()
            if local is not None:
                self.study.enqueue_trial(local, user_attrs={"origin": "local-refine",
                    "local_center": self.center, "deprioritized_knob": self.local_risk(local)}, skip_if_exists=True)
        trial = self.study.ask()
        config = {k: trial.suggest_categorical(k, knob.values) for k,knob in self.project.knobs.items()}
        origin = trial.user_attrs.get("origin", "tpe")
        counts = self.record.setdefault("proposal_origins", {})
        counts[origin] = counts.get(origin, 0) + 1
        return trial, config

    def tell(self, trial, row):
        if row.get("geomean") is not None:
            trial.set_user_attr("constraints", (0.0,))
            self.study.tell(trial, row["geomean"])
        elif row["status"] in ("compile_failed", "accuracy_regression"):
            trial.set_user_attr("constraints", (1.0,))
            self.study.tell(trial, 0.0)
        else:
            self.study.tell(trial, state=optuna.trial.TrialState.FAIL)

    def consume(self, trial, config, future):
        row = {"id": trial.number, "config": config, "origin": trial.user_attrs.get("origin", "tpe"),
               "flags": self.project.flags_by_stage(config)}
        if row["origin"] == "local-refine":
            row["local_center"] = trial.user_attrs["local_center"]
            row["deprioritized_knob"] = trial.user_attrs["deprioritized_knob"]
        try:
            built = future.result()
            row.update(cubin_sha=built.sha, cubin=built.artifact, compile_seconds=built.spent_seconds,
                       full_compile_seconds=built.full_seconds, stages=built.stages, resources=built.resources)
            prior = self.binaries.get(built.sha)
            if prior:
                row.update(status="duplicate_binary", duplicate_of=prior["id"], geomean=prior.get("geomean"))
            else:
                result = self.measure(built.artifact, f"trial-{trial.number:04d}", deadline=self.search_end)
                row.update(status="accuracy_regression" if result["accuracy_regressions"] else "passed", measurement=result)
                if row["status"] == "passed":
                    row["geomean"] = result["geomean"]
                    self.unique += 1
                self.binaries[built.sha] = row
        except BudgetExpired as exc:
            row.update(status="budget_interrupted", error=str(exc))
        except CompileError as exc:
            row.update(status="compile_interrupted" if exc.kind == "killed" else "compile_failed", error=str(exc))
        except EvalError as exc:
            row.update(status="accuracy_regression" if exc.kind == "numerical" else exc.kind, error=str(exc), report=exc.report)
        self.tell(trial, row)
        self.record["trials"].append(row)
        self.configs[self.project.config_key(config)] = row
        self.observe(row)
        save(self.folder / "trials" / f"{trial.number:04d}.json", row)
        self._save()
        self.log(f"Trial {trial.number:04d}: {row['status']} "
                 + (f"{row['geomean']:.6f}x nvcc" if row.get("geomean") is not None else row.get("error", "")[:180]))

    def checkpoint(self):
        best = self.best()[0]
        if best["cubin_sha"] in self.checkpointed:
            return False
        self.checkpointed.add(best["cubin_sha"])
        count = self.policy.confirmations if best["geomean"] >= self.policy.speedup else 1
        runs = []
        for i in range(count):
            try:
                runs.append(self.measure(best["cubin"], f"checkpoint-{best['id']}-{i}", rounds=51, deadline=self.search_end))
            except EvalError as exc:
                runs.append({"error": str(exc)})
        check = {"trial": best["id"], "runs": runs,
                 "gate": verdict(runs, count, self.policy.speedup, self.project.policy["min_workload_speedup"])}
        self.record["checkpoints"].append(check)
        scores = [r["geomean"] for r in runs if "geomean" in r]
        improved = (verdict(runs, count, .000001, .000001)["passed"]
                    and min(scores) >= self.last_gain_score * (1 + self.policy.improvement_epsilon))
        check["local_center_updated"] = improved
        if improved:
            self.last_gain_score = geomean(scores)
            self.last_gain_unique, self.last_gain_time = self.unique, time.monotonic()
            self.refresh_local(best["config"], broad=self.broadened)
            self.log(f"Local queue refreshed around retested trial {best['id']}: {self.last_gain_score:.6f}x nvcc")
        self._save()
        return count == self.policy.confirmations and check["gate"]["passed"]

    def search(self):
        active, proposals, reuses, next_batch = {}, 0, 0, self.policy.batch_size
        pool = ThreadPoolExecutor(self.policy.workers)
        reason = "budget_exhausted"
        try:
            while time.monotonic() < self.search_end:
                while len(active) < self.policy.workers and reuses < 100:
                    remaining(self.search_end)
                    trial, config = self.suggest(proposals)
                    proposals += 1
                    key = self.project.config_key(config)
                    if key in self.configs:
                        self.tell(trial, self.configs[key])
                        reuses += 1
                        self.record["proposal_reuses"] += 1
                        continue
                    if key in self.pending_keys:
                        self.study.tell(trial, state=optuna.trial.TrialState.PRUNED)
                        reuses += 1
                        continue
                    reuses = 0
                    self.pending_keys.add(key)
                    future = pool.submit(self.cache.build, self.folder / "raw.bc", self.record["raw_sha256"],
                                         config, self.rec["toolchain_fp"], deadline=self.search_end)
                    active[future] = (trial, config)
                if not active:
                    size = math.prod(len(k.values) for k in self.project.knobs.values())
                    if len(self.configs) >= size:
                        reason = "space_exhausted"
                        break
                    if self.broadened:
                        reason = "stagnated"
                        break
                    self.broadened, reuses = True, 0
                    self.refresh_local(self.center, broad=True)
                    self.log("Sampler revisited known configurations; trying a broader local exploration batch")
                    continue
                done, _ = wait(active, timeout=min(1, remaining(self.search_end)), return_when=FIRST_COMPLETED)
                for future in done:
                    trial, config = active.pop(future)
                    self.pending_keys.remove(self.project.config_key(config))
                    self.consume(trial, config, future)
                if self.unique >= next_batch:
                    if self.checkpoint():
                        reason = "target_candidate"
                        break
                    next_batch = self.unique + self.policy.batch_size
                    if stalled(self.policy, self.unique, self.unique - self.last_gain_unique,
                               time.monotonic() - self.last_gain_time):
                        if self.broadened:
                            reason = "stagnated"
                            break
                        self.broadened = True
                        self.last_gain_unique, self.last_gain_time = self.unique, time.monotonic()
                        self.refresh_local(self.center, broad=True)
                        self.log("Plateau detected; trying one broader exploration phase")
        except BudgetExpired:
            reason = "budget_exhausted"
        finally:
            # In-flight compiler subprocesses are bounded by search_end. No GPU worker
            # is started for their late outputs; cancellation is not an infeasible flag.
            for future, (trial, config) in active.items():
                future.cancel()
                self.study.tell(trial, state=optuna.trial.TrialState.FAIL)
            pool.shutdown(wait=True, cancel_futures=True)
            for future, (trial, config) in active.items():
                row = {"id": trial.number, "config": config, "flags": self.project.flags_by_stage(config),
                       "status": "budget_interrupted" if reason == "budget_exhausted" else "not_evaluated",
                       "error": "Search stopped before this candidate could be measured"}
                if not future.cancelled():
                    try:
                        built = future.result()
                        row.update(cubin_sha=built.sha, cubin=built.artifact, compile_seconds=built.spent_seconds,
                                   full_compile_seconds=built.full_seconds, stages=built.stages)
                    except (BudgetExpired, CompileError):
                        pass
                self.record["trials"].append(row)
                save(self.folder / "trials" / f"{trial.number:04d}.json", row)
        self.record["search_stop_reason"] = reason
        self.record["pending_at_search_stop"] = len(active)
        self._save()
        return reason

    def finalize(self, reason):
        self.record["status"] = "confirming"
        self._save()
        ranked = self.best()
        incumbent = self.binaries[self.record["incumbent_sha256"]]
        selected = [incumbent] + [r for r in ranked if r["cubin_sha"] != incumbent["cubin_sha"]][:self.policy.finalists - 1]
        for row in selected:
            runs = []
            for i in range(self.policy.confirmations):
                try:
                    runs.append(self.measure(row["cubin"], f"final-{row['id']}-{i}", rounds=51))
                except EvalError as exc:
                    runs.append({"error": str(exc)})
            self.record["finalists"].append({"trial": row["id"], "cubin": row["cubin"], "config": row["config"],
                                           "runs": runs, "gate": verdict(runs, self.policy.confirmations,
                                               self.policy.speedup, self.project.policy["min_workload_speedup"])})
            self._save()
        valid = [c for c in self.record["finalists"]
                 if verdict(c["runs"], self.policy.confirmations, .000001, .000001)["passed"]]
        if not valid:
            self.record["stop_reason"] = "validation_failed"
            return
        chosen = max(valid, key=lambda c: c["gate"]["geomean"])
        original = next((c for c in valid if c["trial"] == "incumbent"), None)
        if original and chosen["gate"]["geomean"] < original["gate"]["geomean"] * (1 + self.policy.improvement_epsilon):
            chosen = original
            self.record["selection_note"] = "Keep the incumbent: no finalist demonstrated the configured meaningful improvement"
        # Only this frozen choice sees the reserved performance shapes. Never return
        # their measurements to Optuna or select another finalist based on them.
        reference = self.measure(self.folder / "incumbent.cubin", "reserved-anchor", profile="target_holdout", anchor=False)
        self.anchors["target_holdout"] = error_map(json.loads(Path(reference["report"]).read_text()))
        self.record["reserved_anchor"] = reference
        runs = []
        for i in range(self.policy.confirmations):
            try:
                runs.append(self.measure(chosen["cubin"], f"reserved-final-{i}", profile="target_holdout", rounds=51))
            except EvalError as exc:
                runs.append({"error": str(exc)})
        self.record["chosen"] = {**chosen, "flags": self.project.flags_by_stage(chosen["config"]),
                                 "reserved_runs": runs, "reserved_gate": verdict(runs, self.policy.confirmations,
                                     self.policy.speedup, self.project.policy["min_workload_speedup"])}
        if not verdict(runs, self.policy.confirmations, .000001, .000001)["passed"]:
            self.record["stop_reason"] = "validation_failed"
            return
        reached = chosen["gate"]["passed"] and self.record["chosen"]["reserved_gate"]["passed"]
        self.record["stop_reason"] = "target_reached" if reached else ("target_not_confirmed" if reason == "target_candidate" else reason)
        shutil.copy2(chosen["cubin"], self.folder / "best-validated.cubin")
        self.record["best_validated_sha256"] = sha256_file(self.folder / "best-validated.cubin")

    def final_summary(self):
        """终端、日志和报告使用同一份摘要；区分搜索最好分数与最终确认的配置。"""
        summary = {"best_observed": None, "selected": None,
                   "target_reached": self.record["stop_reason"] == "target_reached"}
        ranked = self.best()
        if ranked:
            best = ranked[0]
            rows = best.get("measurement", {}).get("rows", [])
            summary["best_observed"] = {k: best.get(k) for k in
                ("id", "geomean", "config", "cubin_sha", "compile_seconds", "full_compile_seconds")}
            summary["best_observed"].update(flags=self.project.flags_by_stage(best["config"]),
                worst_speedup=min((r["speedup"] for r in rows), default=None))
        chosen = self.record.get("chosen")
        if chosen:
            count = self.policy.confirmations
            valid = (verdict(chosen["runs"], count, .000001, .000001)["passed"]
                     and verdict(chosen["reserved_runs"], count, .000001, .000001)["passed"])
            summary["selected"] = {"id": chosen["trial"], "config": chosen["config"], "flags": chosen["flags"],
                "validation_passed": valid, "cubin_sha": self.record.get("best_validated_sha256"),
                "full_suite": chosen["gate"], "reserved": chosen["reserved_gate"],
                "full_repeats": [r.get("geomean") for r in chosen["runs"]],
                "reserved_repeats": [r.get("geomean") for r in chosen["reserved_runs"]]}
        return summary

    def execute(self):
        try:
            self.prepare()
            reason = "target_candidate" if self.record["opening"]["geomean"] >= self.policy.speedup and self.checkpoint() else self.search()
            self.finalize(reason)
            self.record["status"] = "completed"
        except BudgetExpired:
            self.record.update(status="completed", stop_reason="budget_exhausted")
            self.record["confirmation_incomplete"] = not bool(self.record.get("chosen"))
        except KeyboardInterrupt:
            self.record.update(status="interrupted", stop_reason="interrupted")
            raise
        except Exception as exc:
            self.record.update(status="failed", stop_reason="invalid_baseline" if self.record["status"] == "preparing" else "runtime_failed",
                               error=f"{type(exc).__name__}: {exc}")
            raise
        finally:
            changed = [p for p,s in self.record["protected"].items() if not Path(p).exists() or sha256_file(p) != s]
            self.record["historical_files_unchanged"] = not changed
            if changed:
                self.record["external_changes"] = changed
            self.record["final_summary"] = self.final_summary()
            self._save()
            self.log(f"Stopped: {self.record['stop_reason']}; results: {self.folder / 'RESULTS.md'}")
            for line in final_summary_lines(self.record["final_summary"]):
                self.log(line)
        return self.record


def final_summary_lines(summary):
    """返回可直接写入日志的短摘要，完整配置另存 SUMMARY.json。"""
    x = lambda value: f"{value:.6f}x" if value is not None else "unavailable"
    def flags(row):
        config = {k: v for k, v in row["config"].items() if v is not None}
        return ["Config overrides: " + canonical(config),
                *[f"  {stage}: {' '.join(row['flags'].get(stage, [])) or '(no overrides)'}"
                  for stage in ("opt", "llc", "ptxas")]]
    lines = ["End-of-run best results (all speedups vs fixed nvcc):"]
    best, selected = summary["best_observed"], summary["selected"]
    if best:
        lines += [f"Best observed trial: {best['id']}; search score {x(best['geomean'])}; "
                  f"worst workload {x(best['worst_speedup'])}. Search score is provisional.",
                  f"Compile Time (s): {best['compile_seconds']:.3f}; "
                  f"full including cached stages: {best['full_compile_seconds']:.3f}.",
                  *flags(best)]
    else:
        lines += ["Best observed trial: unavailable; no scored configuration completed preparation/testing."]
    if selected:
        lines += [f"Selected trial: {selected['id']}; full suite {x(selected['full_suite']['geomean'])}; "
                  f"reserved shapes {x(selected['reserved']['geomean'])}.",
                  "Full-suite repeats: " + ", ".join(x(v) for v in selected["full_repeats"]),
                  "Reserved-shape repeats: " + ", ".join(x(v) for v in selected["reserved_repeats"]),
                  "Final accuracy/coverage confirmations: " + ("PASS" if selected["validation_passed"] else "FAIL or incomplete")
                  + "; performance target: " + ("REACHED" if summary["target_reached"] else "NOT REACHED") + "."]
        if not best or selected["config"] != best["config"]:
            lines += ["Selected trial configuration:", *flags(selected)]
    if not selected or not selected["validation_passed"]:
        lines += ["No fully validated final selection; keep the existing recommendation."]
    lines += ["Flags above are overrides of the frozen project.yaml; complete configs are in SUMMARY.json."]
    return lines


def write_report(folder, record):
    """独立运行报告：保留低于 1 的速度、重复二进制解释以及真实编译时间。"""
    def table(headers, rows):
        rows = [[str(v) for v in row] for row in [headers, *rows]]
        widths = [max(3, *(len(r[i]) for r in rows)) for i in range(len(headers))]
        fmt = lambda row: "|" + "|".join(v.ljust(w) for v,w in zip(row,widths)) + "|"
        return "\n".join([fmt(rows[0]), "|"+"|".join("-"*w for w in widths)+"|", *map(fmt, rows[1:])])
    x = lambda v: f"{v:.6f}x" if v is not None else "-"
    chosen = record.get("chosen")
    lines = [f"# Target search: {record['kernel']}", "",
             f"Run status: **{record['status']}**. Stop reason: **{record['stop_reason'] or 'in progress'}**.", "", "优化实验结果", "",
             "### Baseline settings", "",
             "Every speedup is **nvcc latency / candidate latency**. Slowdowns remain below 1. "
             "The nvcc binary and initial tuned numerical anchor are frozen for this run.", "",
             f"Target: {record['policy']['speedup']}x; total budget {record['policy']['minutes']} min, "
             f"including {record['policy']['reserve_minutes']} min reserved for final validation.", "",
             f"Elapsed: {record['elapsed_seconds'] / 60:.2f} min. "
             f"Distinct valid changed binaries: {record['unique_valid_binaries']}.", ""]
    if (folder / "original-recommendation.json").exists():
        old = json.loads((folder / "original-recommendation.json").read_text())
        lines += ["```text", *[f"{s}: {' '.join(flags)}" for s,flags in old["flags"].items()], "```", ""]
    lines += ["### Suggested configuration", ""]
    if chosen and record.get("best_validated_sha256"):
        lines += [f"Best independently validated trial: **{chosen['trial']}**, "
                  f"{x(chosen['gate']['geomean'])} vs nvcc on the full suite; "
                  f"{x(chosen['reserved_gate']['geomean'])} on the reserved shapes.", "",
                  "```text", *[f"{s}: {' '.join(flags)}" for s,flags in chosen["flags"].items()], "```", "",
                  "The validated cubin is `best-validated.cubin`. It is not applied to the normal recommendation or Excel.", ""]
    else:
        lines += ["Keep the existing recommendation. No new configuration completed all final validations.", ""]
    if record.get("final_summary"):
        lines += ["### End-of-run best results", "", "```text",
                  *final_summary_lines(record["final_summary"]), "```", ""]
    lines += ["### Independent confirmations", "",
              "Each finalist uses fresh processes against the fixed nvcc build. The reserved profile is evaluated "
              "only after the final choice is frozen and is never fed back to Optuna. These shapes are reserved "
              "within this invocation; they are not claimed globally unseen.", ""]
    rows = []
    for c in record["finalists"]:
        scores = [r["geomean"] for r in c["runs"] if "geomean" in r]
        rows.append([c["trial"], x(c["gate"]["geomean"]), ", ".join(x(s) for s in scores), c["gate"]["passed"]])
    lines += [table(["Trial", "Full suite", "Repeats", "Target gate"], rows), "",
              "### Ranked configurations", "",
              "Compile Time (s) is actual uncached compiler time, excluding evaluation. Full Compile (s) includes "
              "cached stages' original compile time. Flags are linked per trial. Reuse means an entire cubin "
              "SHA256 match; its score is reused from the same run, not clipped to 1. "
              "Pending configurations interrupted by the budget are not compiler failures.", ""]
    rows = []
    for t in sorted(record["trials"], key=lambda t: t.get("geomean") if t.get("geomean") is not None else -1, reverse=True):
        state = f"Reuse {t['duplicate_of']}" if "duplicate_of" in t else t["status"]
        rows.append([t["id"], state, x(t.get("geomean")), f"{t.get('compile_seconds', 0):.3f}",
                     f"{t.get('full_compile_seconds', 0):.3f}", f"[flags](trials/{t['id']:04d}.json)"])
    lines += [table(["Trial", "GPU result", "Speedup", "Compile Time (s)", "Full Compile (s)", "Config"], rows), "",
              "### Accuracy and stopping", "",
              "The unchanged evaluator checks FP32 references, same-precision PyTorch error limits, LSE, output guards, "
              "input immutability and selected-kernel coverage. Per-case output/LSE errors may not exceed the initial "
              "tuned build's corresponding errors by more than 1e-6. No precision or synchronization option is relaxed.", "",
              "Target success requires every independent full-suite and reserved-shape repeat to reach the target, "
              "with no workload below 0.98x. Plateau stopping counts distinct valid binaries; duplicate binaries and "
              "failures consume time without resetting progress. One broader local phase is attempted before plateau stop. "
              "A plateau is not proof of global optimality.", "",
              f"Local refinement uses at most one in every {record['policy']['local_every']} proposals, including after broadening. "
              "Its queue is refreshed only around an independently retested meaningful improvement. "
              f"After {record['policy']['local_bad_values']} different values produce distinct binaries with scores more than "
              f"{100 * record['policy']['local_regression_fraction']:g}% below the center in the same configuration context, "
              "remaining single-option neighbours of that option are tried later. TPE remains unrestricted.", "",
              "GPU0 is checked once at startup; all workers inherit that report. The cooperative GPU lock and all "
              "compiler/evaluator subprocess groups respect the global deadline. Timing noise is retried at most twice.", "",
              f"Historical files unchanged: **{record.get('historical_files_unchanged', True)}**. "
              "The normal search, nvcc results, recommendation, and workbook are preserved.", "",
              "[Machine-readable results](SUMMARY.json) · [Optuna database](optuna.sqlite3) · "
              "[Frozen project](project.yaml) · [GPU startup check](gpu-startup.json)", ""]
    if record.get("error"):
        lines += ["Error: " + record["error"], ""]
    if record.get("confirmation_incomplete"):
        lines += ["The time budget expired before final validation completed. Search scores are not a validated recommendation.", ""]
    report = folder / "RESULTS.md"
    temporary = report.with_suffix(".md.tmp")
    temporary.write_text("\n".join(lines))
    temporary.replace(report)


def run_target(run, **overrides):
    settings = {**run.cfg.get("target_search", {}), **{k:v for k,v in overrides.items() if v is not None}}
    return TargetSearch(run, TargetPolicy(**settings)).execute()
