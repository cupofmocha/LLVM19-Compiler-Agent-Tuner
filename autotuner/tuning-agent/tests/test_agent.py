"""无 GPU 的端到端测试：假工具链 + 假评测器覆盖搜索、精简、门限、迁移、历史导入与 shim。"""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
HOME = HERE.parent
sys.path.insert(0, str(HOME))

from agent.pipeline import REUSE, CompileError, StageCache  # noqa: E402
from agent.spec import Project, sha256_file  # noqa: E402
from agent.store import KB, register  # noqa: E402
from agent.tuner import Tuner, choose, gate  # noqa: E402
from agent.history import import_runs  # noqa: E402

KNOBS = {
    "inline_threshold": {"stage": "opt", "flag": "--inline-threshold={}", "values": [None, 500, 2000]},
    "unroll_threshold": {"stage": "opt", "flag": "--unroll-threshold={}", "values": [None, 600]},
    "inlinehint_threshold": {"stage": "opt", "flag": "--inlinehint-threshold={}", "values": [None, 5000]},
    "pragma_unroll_threshold": {"stage": "opt", "flag": "--pragma-unroll-threshold={}",
                                "values": [None, 2048, 4096]},
    "nvptx_sched4reg": {"stage": "llc", "flag": "--nvptx-sched4reg={}", "values": [None, True]},
    "max_registers": {"stage": "ptxas", "flag": "--maxrregcount={}", "values": [None, 232]},
}
WINNER = {"inlinehint_threshold": 5000, "pragma_unroll_threshold": 4096}


def make_project(tmp):
    tmp = Path(tmp)
    (tmp / "bin").mkdir()
    for tool in ("opt", "llc", "ptxas"):
        path = tmp / "bin" / tool
        path.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{HERE / "fake_tool.py"}" {tool} "$@"\n')
        path.chmod(0o755)
    (tmp / "workloads.json").write_text(json.dumps({
        "default": [[2, 128, 128, 8], [2, 512, 512, 8]],
        "extended": [[2, 128, 128, 8], [2, 512, 512, 8], [1, 1024, 1024, 8]]}))
    real = yaml.safe_load((HOME.parent / "project-fa.yaml").read_text())  # 真实流水线定义
    config = {
        "project": "test", "root": str(tmp), "state_dir": "state",
        "toolchain": {t: str(tmp / "bin" / t) for t in ("opt", "llc", "ptxas")},
        "pipeline": real["pipeline"], "knobs": KNOBS, "features": real["features"],
        "kernels": [{"pattern": r"k(?P<n>\d)\.raw\.bc$", "name": "k{n}"}],
        "evaluator": {
            "python": sys.executable,
            "command": ["{python}", str(HERE / "fake_evaluator.py"), "--kernel", "{kernel}",
                        "--workloads", "{profile}", "--cubin", "{candidate}", "--baseline", "{baseline}",
                        "--rounds", "{rounds}", "--timeout", "{timeout}", "--output", "{output}"],
            "workloads_file": "workloads.json", "fingerprint_files": ["workloads.json"], "timeout": 60},
        "policy": {"search_profile": "default", "holdout_profile": "extended", "search_rounds": 3,
                   "confirm_rounds": 3, "require_idle_gpu": False, "apply_mode": "recommend"},
    }
    (tmp / "project.yaml").write_text(yaml.safe_dump(config))
    (tmp / "k1.raw.bc").write_text("kernel one IR")
    (tmp / "k2.raw.bc").write_text("kernel two IR (edited)")
    return Project(tmp / "project.yaml")


def shim(project, tool, args, env=None, cwd=None):
    full = {**os.environ, "TUNING_AGENT_PROJECT": str(project.path), "PYTHONPATH": str(HOME),
            "TUNING_AGENT_REAL": project.toolchain[tool], **(env or {})}
    return subprocess.run([sys.executable, "-m", "agent.shim", tool, *args], env=full, cwd=cwd,
                          capture_output=True, text=True)


def build_like_buildsh(project, src, out, env=None):
    """与 build.sh 相同的阶段参数，经过 shim 调用。"""
    out = Path(out)
    out.mkdir(exist_ok=True)
    logs = [shim(project, "opt", ["-passes=default<O3>", str(src), "-o", str(out / "x.opt.bc")], env),
            shim(project, "llc", ["-O3", "-march=nvptx64", "-mcpu=sm_86", "-mattr=+ptx80",
                                  str(out / "x.opt.bc"), "-o", str(out / "x.ptx")], env),
            shim(project, "ptxas", ["-arch=sm_86", "-O3", "-v", str(out / "x.ptx"), "-o", str(out / "x.cubin")], env)]
    for proc in logs:
        assert proc.returncode == 0, proc.stderr
    return sha256_file(out / "x.cubin"), "".join(p.stderr for p in logs)


class SpecTest(unittest.TestCase):
    def test_commands_and_signatures(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp)
            opt = p.stage("opt")
            cmd = p.stage_command(opt, "in.bc", "out.bc", {"inlinehint_threshold": 5000})
            self.assertEqual(cmd[1:], ["-passes=default<O3>", "in.bc", "-o", "out.bc", "--inlinehint-threshold=5000"])
            self.assertEqual(p.stage_flags("llc", {"nvptx_sched4reg": True}), ["--nvptx-sched4reg=true"])
            self.assertEqual(p.stage_flags("ptxas", {}), [])  # None 表示省略，而不是 0
            src = str(Path(tmp) / "k1.raw.bc")
            sig, inp, out = p.argv_signature(opt, ["-passes=default<O3>", src, "-o", "o.bc"])
            self.assertEqual((sig, inp, out), (p.template_signature(opt), src, "o.bc"))
            sig2, _, _ = p.argv_signature(opt, ["-passes=default<O3>", "-verify-each", src, "-o", "o.bc"])
            self.assertNotEqual(sig2, p.template_signature(opt))
            self.assertEqual(p.match_kernel("/x/k7.raw.bc"), "k7")

    def test_knob_value_with_several_arguments(self):
        # 例如 opt 的流水线选择：一个取值 = 插件 + 它的选项（顺序不变），报告中显示为 pipeline=<名称>
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp)
            data = yaml.safe_load(p.path.read_text())
            data["knobs"] = {"pipe": {"stage": "opt", "flag": "pipeline={}", "values": [None, "late"],
                                      "args": {"late": ["-load-pass-plugin=x.so", "--x-last=f(a,b)"]}},
                             **KNOBS}
            p.path.write_text(yaml.safe_dump(data, sort_keys=False))
            p = Project(p.path)
            self.assertEqual(p.stage_flags("opt", {"pipe": "late", "inline_threshold": 500}),
                             ["-load-pass-plugin=x.so", "--x-last=f(a,b)", "--inline-threshold=500"])
            self.assertEqual(p.stage_flags("opt", {"pipe": None}), [])
            self.assertEqual(p.knobs["pipe"].label("late"), "pipeline=late")
            self.assertEqual(p.knobs["inline_threshold"].label(500), "--inline-threshold=500")
            data["knobs"]["pipe"]["values"].append("other")  # 没有参数的取值：拒绝
            p.path.write_text(yaml.safe_dump(data, sort_keys=False))
            with self.assertRaisesRegex(ValueError, "no args for values"):
                Project(p.path)

    def test_gate(self):
        policy = {"min_geomean_speedup": 1.01, "min_workload_speedup": 0.98, "max_error_growth": 2.0}
        acc = {"candidate": {"max_output_error": 1e-3, "max_lse_error": 1e-4},
               "baseline": {"max_output_error": 1e-3, "max_lse_error": 1e-4}}
        rows = [{"shape": [2, 128, 128, 8, 64], "causal": False, "speedup": 1.2},
                {"shape": [1, 1024, 1024, 8, 64], "causal": False, "speedup": 1.1}]
        seen = {(2, 128, 128, 8)}
        ok = {"geomean": 1.15, "rows": rows, "accuracy": acc}
        self.assertTrue(gate(policy, [ok, ok], seen)["passed"])
        regress = {**ok, "rows": rows[:1] + [{**rows[1], "speedup": 0.97}]}
        self.assertFalse(gate(policy, [ok, regress], seen)["passed"])
        drift = {**ok, "accuracy": {**acc, "candidate": {"max_output_error": 4e-3, "max_lse_error": 1e-4}}}
        self.assertFalse(gate(policy, [ok, drift], seen)["passed"])
        self.assertFalse(gate(policy, [ok, {"error": "numerical: nan"}], seen)["passed"])
        full = {**ok, "coverage": {"kernels": 4, "exercised": 2, "missing": [], "not_selected_on_gpu": ["a", "b"]}}
        self.assertTrue(gate(policy, [full, full], seen)["passed"])  # GPU 不会选择的内核不算缺口
        gap = {**ok, "coverage": {"kernels": 4, "exercised": 3, "missing": ["k"], "not_selected_on_gpu": []}}
        self.assertFalse(gate(policy, [ok, gap], seen)["passed"])  # 未验证的内核阻止推荐

    def test_choose_prefers_fewer_flags_within_tolerance(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp)
            simple = {"config": WINNER, "gate": {"geomean": 1.6606}}
            complex_ = {"config": {**WINNER, "inline_threshold": 500}, "gate": {"geomean": 1.6614}}
            self.assertIs(choose(p, [complex_, simple]), simple)  # 0.05% 差距：噪声，取更少的 flag
            better = {"config": {**WINNER, "inline_threshold": 500}, "gate": {"geomean": 1.70}}
            self.assertIs(choose(p, [better, simple]), better)  # 超过容差：取更快的

    def test_reuse_counts_earlier_cache_entries_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp)
            src = Path(tmp) / "k1.raw.bc"
            sha, fp, cache = sha256_file(src), p.toolchain_fingerprint(), StageCache(p)
            try:
                REUSE.update(known=set(), since=time.time(), seconds=0.0)  # 第一次运行：编译，不算复用
                first = cache.build(src, sha, {}, fp)
                cache.build(src, sha, {}, fp)
                self.assertEqual(REUSE["seconds"], 0.0)
                REUSE.update(known=set(), since=time.time(), seconds=0.0)  # 新的运行：命中更早的缓存项
                cache.build(src, sha, {}, fp)
                cache.build(src, sha, {}, fp)  # 同一项只算一次
                cache.build(src, sha, {"max_registers": 232}, fp)  # opt、llc 已算过；ptxas 新编译
                self.assertAlmostEqual(REUSE["seconds"], first.full_seconds)
                REUSE.update(known=set(REUSE["known"]), since=time.time(), seconds=0.0)  # 后续阶段：前面用过的不算
                cache.build(src, sha, {}, fp)
                self.assertEqual(REUSE["seconds"], 0.0)
            finally:
                REUSE["known"] = None

    def test_polish_tries_cheap_values_left_out_of_the_grid_on_the_best(self):
        # polish_only 的 knob（排序没有选中的廉价选项）不进入细化网格，只逐个叠加在最好的配置上测量
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp)
            data = yaml.safe_load(p.path.read_text())
            data["knobs"] = {**KNOBS, "fast_div": {"stage": "llc", "flag": "--nvptx-prec-divf32={}",
                                                   "values": [None, 0]}}
            p.path.write_text(yaml.safe_dump(data, sort_keys=False))
            p = Project(p.path)
            kb = KB(p.state)
            fp, _ = register(p, kb, "k1", Path(tmp) / "k1.raw.bc", "test")
            rec = Tuner(p, kb, fp, workers=3).run(trials=6, minutes=2, seeds=[(WINNER, "test")],
                                                  polish_only=["fast_div"])
            rows = kb.trials(fp)
            self.assertFalse([r for r in rows if r["origin"] == "refine" and r["config"]["fast_div"] is not None])
            polish = [r["config"] for r in rows if r["origin"] == "polish"]
            self.assertTrue(any(c["fast_div"] == 0 and WINNER.items() <= c.items() for c in polish))
            self.assertEqual(p.non_default(rec["config"]), {**WINNER, "fast_div": 0})
            self.assertEqual(rec["evidence"]["split"]["polish_only"], ["fast_div"])
            self.assertIn("tried fast_div only one change at a time", Path(rec["report"]).read_text())

    def test_polish_flips_expensive_on_off_flags_on_the_best(self):
        # 昂贵阶段的开关：polish_only 的（排序没有选中）不进入 TPE，与 TPE 搜索的开关一起在最好的配置上逐个翻转
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp)
            data = yaml.safe_load(p.path.read_text())
            data["knobs"] = {**KNOBS,
                             "sink_common": {"stage": "opt", "flag": "--simplifycfg-sink-common={}",
                                             "values": [None, False]},
                             "negator": {"stage": "opt", "flag": "--instcombine-negator-enabled={}",
                                         "values": [None, False]}}
            p.path.write_text(yaml.safe_dump(data, sort_keys=False))
            p = Project(p.path)
            kb = KB(p.state)
            fp, _ = register(p, kb, "k1", Path(tmp) / "k1.raw.bc", "test")
            tuner = Tuner(p, kb, fp, workers=3)
            self.assertEqual([k for k in p.knobs if tuner.on_off(k)], ["nvptx_sched4reg", "sink_common", "negator"])
            rec = tuner.run(trials=6, minutes=2, seeds=[(WINNER, "test")], polish_only=["sink_common"])
            rows = kb.trials(fp)
            self.assertFalse([r for r in rows if r["origin"] not in ("polish", "ablation")  # ablation：精简胜者
                              and r["config"]["sink_common"] is not None])
            polish = [r["config"] for r in rows if r["origin"] == "polish"]
            self.assertTrue(any(c["sink_common"] is False and WINNER.items() <= c.items() for c in polish))
            log = (p.state / "agent.log").read_text()  # TPE 搜索的开关（negator）也翻转；llc 的开关在廉价部分
            self.assertIn("expensive-stage on/off (sink_common, negator)", log)
            self.assertEqual(p.non_default(rec["config"]), {**WINNER, "sink_common": False})
            report = Path(rec["report"]).read_text()
            self.assertIn("tried sink_common only one change at a time", report)
            self.assertNotIn("sink_common with TPE", report)

    def test_killed_compile_is_not_cached_but_crash_is(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = make_project(tmp)
            src = Path(tmp) / "k1.raw.bc"
            sha, fp, cache = sha256_file(src), p.toolchain_fingerprint(), StageCache(p)
            marker = Path(tmp) / "kill-once"
            cases = ((signal.SIGKILL, {}, "killed"),                              # 内存不足被杀：不缓存
                     (signal.SIGSEGV, {"inlinehint_threshold": 5000}, "failed"))  # 编译器崩溃：缓存
            try:
                for signum, config, kind in cases:
                    marker.touch()
                    os.environ["FAKE_KILL"] = f"{int(signum)}:{marker}"
                    with self.assertRaises(CompileError) as caught:
                        cache.build(src, sha, config, fp)
                    self.assertEqual(caught.exception.kind, kind)
                    self.assertFalse(marker.exists())  # 只杀一次：再编译就会成功
                    if kind == "killed":
                        self.assertIn("SIGKILL", str(caught.exception))
                        self.assertEqual(cache.build(src, sha, config, fp).stages[0]["cached"], False)
                    else:
                        with self.assertRaises(CompileError):  # 缓存的失败，不重新编译
                            cache.build(src, sha, config, fp)
            finally:
                os.environ.pop("FAKE_KILL", None)


class AgentEndToEndTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.p = make_project(cls.tmp.name)
        cls.kb = KB(cls.p.state)
        cls.fp1, _ = register(cls.p, cls.kb, "k1", Path(cls.tmp.name) / "k1.raw.bc", "test")
        # 历史实验：一个已知好配置、一个已知错误配置（同一 IR、同一工具链）
        runs = Path(cls.tmp.name) / "runs" / "old-run"
        runs.mkdir(parents=True)
        versions = cls.p.tool_versions()
        (runs / "summary.json").write_text(json.dumps({
            "status": "completed", "kernel": "k1", "input_stage": "raw", "pipeline": "default<O3>",
            "input_sha256": cls.kb.get_target(cls.fp1)["input_sha"], "tool_versions": versions,
            "trials": [
                {"number": 0, "params": {"llc_O": 3, "ptxas_O": 3, "max_registers": 0, "inlinehint_threshold": 5000},
                 "status": "passed", "geomean_speedup": 1.15, "per_workload_speedups": [1.15] * 4},
                {"number": 1, "params": {"llc_O": 3, "ptxas_O": 3, "max_registers": 0,
                                         "pragma_unroll_threshold": 2048}, "status": "failed"},
                {"number": 2, "params": {"llc_O": 2, "ptxas_O": 3, "max_registers": 128}, "status": "passed",
                 "geomean_speedup": 0.4, "per_workload_speedups": [0.4] * 4}]}))
        (runs / "trial-001").mkdir()
        (runs / "trial-001" / "evaluation.json").write_text(json.dumps(
            {"status": "failed", "error_type": "AssertionError"}))
        cls.history = import_runs(cls.p, cls.kb, runs.parent)
        cls.tuner = Tuner(cls.p, cls.kb, cls.fp1, workers=3)
        cls.rec = cls.tuner.run(trials=30, minutes=5)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_1_history_import_and_adoption(self):
        self.assertEqual(self.history["trials"], 3)
        self.assertEqual(self.history["representable"], 2)
        self.assertEqual(self.tuner.notes["history_adopted"], 2)
        origins = {r["origin"] for r in self.kb.trials(self.fp1)}
        self.assertIn("history:old-run/trial-001", origins)

    def test_2_recommendation_is_minimal_and_validated(self):
        self.assertEqual(self.rec["status"], "validated")
        self.assertEqual(self.p.non_default(self.rec["config"]), WINNER)
        chosen = self.rec["evidence"]["chosen"]["gate"]
        self.assertAlmostEqual(chosen["geomean"], 1.15 * 1.03, places=6)
        self.assertIsNotNone(chosen["heldout_geomean"])
        kept = {c["knob"] for c in self.rec["evidence"]["ablation"]["contributions"]}
        self.assertEqual(kept, set(WINNER))
        text = Path(self.rec["report"]).read_text()
        for section in ("## Baseline settings", "## Suggested configuration", "## Why these flags",
                        "## Coverage and all trials", "## Stability tests", "## Provenance"):
            self.assertIn(section, text)
        flat = text.replace(" ", "")
        self.assertIn("|opt--inlinehint-threshold|default|**5000**|", flat)
        self.assertNotIn("|opt--inline-threshold|", flat)  # 未改变的选项不进入表格
        self.assertIn("|llcbasearguments|-O3-march=nvptx64|", flat)  # 长参数拆成两行
        self.assertIn("||-mcpu=sm_86-mattr=+ptx80|", flat)
        tables = [l for l in text.splitlines() if l.startswith("|")]
        self.assertLessEqual(max(map(len, tables)), 80)  # 所有表格不超过约 80 字符
        self.assertIn("|1,1024,1024,8,64|False|-|-|1.1845x|yes|", text.replace(" ", ""))
        self.assertIn("|2,128,128,8,64|False|-|-|1.1845x||", text.replace(" ", ""))  # 空单元格保留
        self.assertNotIn("## Apply or revert", text)
        ranked = text.split("### Ranked configurations")[1].split("Flags use short names")[0]
        confirmed = f"{chosen['geomean']:.4f}x"
        self.assertIn(confirmed, ranked)  # 确认过的配置在排名表中显示确认值
        for part in ("### Baseline: the default build against itself", "### Suggested configuration against the baseline",
                     "- Unseen shapes: ", "- `tpe`: proposed by the TPE search", "|Speedup vs baseline|",
                     "|Search score|Confirmed|"):
            self.assertIn(part, text)
        from agent.report import render
        extra = {"columns": ["Stage", "Found"], "rows": [["opt", 108]], "notes": ["note"]}
        again = render(self.p, {**self.rec, "evidence": {**self.rec["evidence"], "options_tested": extra}})
        self.assertIn("## Options tested", again)  # fa-option-agent 提供的部分
        suggested = self.rec["evidence"]["commands"]["suggested"]
        self.assertTrue(suggested[0].endswith("--inlinehint-threshold=5000 --pragma-unroll-threshold=4096"))
        self.assertNotIn("--inlinehint", " ".join(self.rec["evidence"]["commands"]["baseline"]))

    def test_3_incorrect_and_broken_configs_are_rejected(self):
        t = self.tuner
        self.assertEqual(t.measure({"pragma_unroll_threshold": 2048}, "test", "T")["status"], "infeasible")
        self.assertEqual(t.measure({"inline_threshold": 2000}, "test", "T")["status"], "compile_failed")
        statuses = {r["status"] for r in self.kb.trials(self.fp1)}
        self.assertNotIn("noisy", statuses)

    def test_4_stage_cache_reuses_expensive_stage(self):
        rows = [r for r in self.kb.trials(self.fp1) if r.get("stages")]
        opt_outputs = {r["stages"][0]["output_sha"] for r in rows}
        self.assertLess(len(opt_outputs), len(rows))  # 后端细化复用了 opt 结果
        self.assertGreater(self.tuner.stats["compile_seconds_saved"], 0)
        self.assertEqual(set(self.tuner.split_knobs()[1]), {"nvptx_sched4reg", "max_registers"})

    def test_5_shim_hint_accept_apply_verify(self):
        src = Path(self.tmp.name) / "k1.raw.bc"
        default_sha, err = build_like_buildsh(self.p, src, Path(self.tmp.name) / "b0")
        self.assertEqual(default_sha, self.rec["baseline_cubin_sha"])
        self.assertIn("validated configuration is available", err)
        self.kb.set_recommendation_status(self.fp1, "accepted", "test")
        tuned_sha, _ = build_like_buildsh(self.p, src, Path(self.tmp.name) / "b1")
        self.assertEqual(tuned_sha, self.rec["cubin_sha"])
        self.assertIn("verified bit-identical", (self.p.state / "shim.log").read_text())
        # 绕过与失败开放：结果回到默认二进制
        off_sha, _ = build_like_buildsh(self.p, src, Path(self.tmp.name) / "b2", {"TUNING_AGENT": "off"})
        self.assertEqual(off_sha, default_sha)
        broken = build_like_buildsh(self.p, src, Path(self.tmp.name) / "b3",
                                    {"TUNING_AGENT_PROJECT": "/nonexistent/project.yaml"})[0]
        self.assertEqual(broken, default_sha)
        # 命令行与验证时不同 → 不注入
        out = Path(self.tmp.name) / "b4.opt.bc"
        shim(self.p, "opt", ["-passes=default<O3>", "-verify-each", str(src), "-o", str(out)])
        self.assertNotIn("inlinehint", out.read_text())
        # 用户显式 flag 优先
        shim(self.p, "opt", ["-passes=default<O3>", str(src), "-o", str(out), "--inlinehint-threshold=1000"])
        self.assertNotIn("pragma", out.read_text())
        self.kb.set_recommendation_status(self.fp1, "validated", "test reset")

    def test_6_observed_new_version_and_transfer(self):
        src = Path(self.tmp.name) / "k2.raw.bc"
        build_like_buildsh(self.p, src, Path(self.tmp.name) / "b5")
        queued = [t for t in self.kb.targets(kernel="k2") if t["status"] == "queued"]
        self.assertEqual(len(queued), 1)  # shim 观察到新内核并排队
        tuner = Tuner(self.p, self.kb, queued[0]["fingerprint"], workers=2)
        rec = tuner.run(trials=0, minutes=1, refine=False)  # 不探索：只靠迁移
        reasons = [r for w in tuner.notes["warm_starts"] for r in w["reasons"]]
        self.assertTrue(any(r.startswith("transfer: k1") for r in reasons), reasons)
        self.assertEqual(rec["status"], "validated")
        self.assertEqual(self.p.non_default(rec["config"]), WINNER)


if __name__ == "__main__":
    unittest.main()
