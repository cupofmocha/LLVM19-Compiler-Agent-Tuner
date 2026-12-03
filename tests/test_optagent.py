"""无 GPU 测试：选项列表解析、取值规则、过滤规则、分组测试、生成的项目文件。"""
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import yaml  # noqa: E402

import optagent  # noqa: E402  （同时把 tuning-agent 与 autotuner 加入 sys.path）
from discover import Candidate, discover, parse_defaults, parse_help, values_for  # noqa: E402
from screen import (CHANGED, EFFECTIVE, FAILED, INTERRUPTED, KILLED, NO_EFFECT, NOT_SCREENED, SAME, UNSAFE,  # noqa: E402
                    group_test, pack, plan, screen_within)

CFG = yaml.safe_load((HERE / "discovery.yaml").read_text())
HELP = """\
  --inline-threshold=<int>                     - Control the amount of inlining to perform (default = 225)
  --enable-loop-distribute                     - Enable the new, experimental LoopDistribution Pass
  --misched=<value>                            - Machine instruction scheduler to use
    =default                                   -   Use the target's default scheduler choice.
    =ilpmax                                    -   Schedule bottom-up for max ILP
    =si                                        -   Run SI's custom scheduler
  --pass-remarks-output=<filename>             - Output filename for pass remarks
"""
DEFAULTS = """\
  --inline-threshold                           = 225      (default: 225)
  --enable-loop-distribute                     = 0        (default: 0)
  --disable-machine-licm                       = 0        (default: *no default*)
"""


class DiscoverTest(unittest.TestCase):
    def test_parse_help_and_defaults(self):
        opts = parse_help(HELP)
        self.assertEqual(opts["inline-threshold"]["kind"], "int")
        self.assertEqual(opts["enable-loop-distribute"]["kind"], "bool")
        self.assertEqual(opts["misched"]["choices"], ["default", "ilpmax", "si"])
        self.assertNotIn("pass-remarks-output", opts)  # 文件名类选项不可调
        self.assertEqual(parse_defaults(DEFAULTS),
                         {"inline-threshold": "225", "enable-loop-distribute": "0", "disable-machine-licm": "0"})

    def test_value_rules(self):
        rules = CFG["values"]
        self.assertEqual(values_for("bool", "0", [], rules), [True])
        self.assertEqual(values_for("bool", "1", [], rules), [False])
        self.assertEqual(values_for("int", "325", [], rules), [81, 1300, 5200])  # 覆盖已知有效的 5000 量级
        self.assertEqual(values_for("int", "0", [], rules), [1, 16])
        self.assertEqual(values_for("int", "4294967295", [], rules), [])  # “不限制”哨兵值跳过
        self.assertEqual(values_for("enum", "default", ["default", "ilpmax", "si", "ml"], rules), ["ilpmax"])

    def test_real_tools_respect_filters(self):
        opt, _ = discover("opt", CFG["stages"]["opt"], CFG["exclude"], CFG["values"], str(optagent.fa_toolchain.BIN / "opt"))
        llc, _ = discover("llc", CFG["stages"]["llc"], CFG["exclude"], CFG["values"], str(optagent.fa_toolchain.BIN / "llc"))
        names = {c.option for c in opt + llc}
        self.assertIn("inlinehint-threshold", names)
        self.assertIn(5200, [c.value for c in opt if c.option == "inlinehint-threshold"])
        self.assertIn("disable-nvptx-load-store-vectorizer", names)  # bwd64：手选配方中的关键选项（1.589x → 1.654x）
        first = {}
        for i, c in enumerate(opt, 1):
            first.setdefault(c.option, i)
        self.assertLess(first["slp-min-reg-size"], 70)  # SLP 提前：原先第 131 个取值；30 分钟约能筛选 134 个
        for banned in ("nvptx-fma-level", "nvptx-short-ptr", "misched-verbose-level", "nvptx-no-f16-math"):
            self.assertNotIn(banned, names)  # 改变数值语义 / ABI / 调试类选项被排除
        self.assertLessEqual({"nvptx-prec-divf32", "nvptx-prec-sqrtf32"}, names)  # 例外：与 nvcc --use_fast_math 相同
        self.assertEqual(CFG["frontend_flags"], ["-fgpu-flush-denormals-to-zero", "-fcuda-approx-transcendentals"])
        capped, stats = discover("opt", {**CFG["stages"]["opt"], "max_options": 5}, CFG["exclude"], CFG["values"],
                                 str(optagent.fa_toolchain.BIN / "opt"))
        self.assertEqual(len({c.option for c in capped}), 5)  # 可选的硬上限
        self.assertGreater(len({c.option for c in opt}), 5)   # 默认不设上限（由筛选时间预算决定）


class ScreenTest(unittest.TestCase):
    def items(self, n):
        return [Candidate("opt", f"o{i // 2}", "int", 1, i, "") for i in range(n)]  # 每个选项两个取值

    def test_pack_never_puts_one_option_twice(self):
        for group in pack(self.items(40), 12):
            self.assertEqual(len({c.knob for c in group}), len(group))
            self.assertLessEqual(len(group), 12)

    def test_group_testing_finds_effective_and_unsafe(self):
        items = self.items(60)
        effective, unsafe = {items[7], items[33], items[50]}, {items[20]}
        calls = []

        def build(group):
            calls.append(len(group))
            if unsafe & set(group):
                return FAILED
            return CHANGED if effective & set(group) else SAME

        result, compiles = group_test(items, build, batch=12, workers=4)
        self.assertEqual({c for c, v in result.items() if v == EFFECTIVE}, effective)
        self.assertEqual({c for c, v in result.items() if v == UNSAFE}, unsafe)
        self.assertEqual(sum(v == NO_EFFECT for v in result.values()), 56)
        self.assertLess(compiles, len(items))  # 比逐个编译少

    def test_killed_compile_is_not_unsafe(self):
        items = self.items(10)
        killed = items[3]
        build = lambda group: KILLED if killed in group else SAME  # noqa: E731
        grouped, _ = group_test(items, build, batch=4, workers=1)
        group = next(g for g in pack(items, 4) if killed in g)
        self.assertEqual({grouped[c] for c in group}, {INTERRUPTED})  # 整组没有结论，不拆分、不判 unsafe
        self.assertNotIn(UNSAFE, grouped.values())
        single, _ = screen_within(items, build, workers=1, deadline=1e9, estimate=1)
        self.assertEqual(single[killed], INTERRUPTED)
        self.assertEqual(sum(v == NO_EFFECT for v in single.values()), 9)


    def test_individual_screening_is_exact_when_options_cancel(self):
        # fwd64 实测：--inlinehint-threshold=5200 与同组的其他内联选项相互抵消，分组测试误判为“无效果”。
        a, b = self.items(4)[0], self.items(4)[2]

        def build(group):
            present = {a, b} & set(group)
            return SAME if len(present) != 1 else CHANGED  # 单独改变二进制，同时出现则抵消

        grouped, _ = group_test([a, b], build, batch=2, workers=1)
        exact, _ = group_test([a, b], build, batch=1, workers=1)
        self.assertEqual(set(grouped.values()), {NO_EFFECT})
        self.assertEqual(set(exact.values()), {EFFECTIVE})
        self.assertEqual(CFG["screening"]["batch"], 1)  # 默认逐个测试


class BudgetTest(unittest.TestCase):
    def test_screening_stops_starting_compiles_that_cannot_finish(self):
        clock = [0.0]

        def build(group):  # 每次编译 10 s（模拟时钟）
            clock[0] += 10
            return CHANGED if group[0].value == 0 else SAME

        items = [Candidate("opt", f"o{i}", "int", 1, i, "") for i in range(10)]
        result, compiles = screen_within(items, build, workers=1, deadline=35, estimate=10, now=lambda: clock[0])
        self.assertEqual(compiles, 3)  # 0、10、20 时启动；30 + 10 > 35 不再启动
        self.assertEqual(result[items[0]], EFFECTIVE)
        self.assertEqual([result[c] for c in items[1:3]], [NO_EFFECT] * 2)
        self.assertEqual({result[c] for c in items[3:]}, {NOT_SCREENED})

    def test_observed_compile_time_replaces_a_low_estimate(self):
        clock = [0.0]

        def build(group):  # 实际 30 s，而初始估计只有 10 s
            clock[0] += 30
            return SAME

        items = [Candidate("opt", f"o{i}", "int", 1, i, "") for i in range(10)]
        _, compiles = screen_within(items, build, workers=1, deadline=100, estimate=10, now=lambda: clock[0])
        self.assertEqual(compiles, 3)  # 0、30、60 时启动；90 + 30 > 100 不再启动（而不是按 10 s 估计启动到 90）

    def test_progress_callback_counts_every_finished_compile(self):
        ticks = []
        items = [Candidate("opt", f"o{i}", "int", 1, i, "") for i in range(5)]
        screen_within(items, lambda g: SAME, workers=2, deadline=1e9, estimate=1, on_done=lambda: ticks.append(1))
        self.assertEqual(len(ticks), 5)

    def test_plan_and_default_budget(self):
        self.assertEqual(plan(1800, 8, 38.7, 1.25), 297)  # fwd hdim64：30 min 约 297 次 opt 编译（实测 8 路并行慢 1.19 倍）
        self.assertEqual(CFG["screening"]["minutes"], 30)
        self.assertNotIn("max_options", CFG["stages"]["opt"])


class SearchSelectionTest(unittest.TestCase):
    def test_search_uses_all_safe_values_of_selected_options(self):
        import json
        from dataclasses import asdict
        cands = [Candidate("opt", "pragma-unroll-threshold", "int", "16384", v) for v in (4096, 65536)] + \
                [Candidate("opt", "unroll-count", "int", "0", v) for v in (1, 16)] + \
                [Candidate("opt", "unroll-peel-count", "int", "0", 16)]
        run = optagent.Run(CFG, optagent.fa_kernels.parse("flash_fwd_hdim64_fp16_sm80"))
        with tempfile.TemporaryDirectory() as tmp:
            run.dir = Path(tmp)
            (run.dir / "discover.json").write_text(json.dumps({"stats": {}, "candidates": [asdict(c) for c in cands]}))
            outcome = {4096: "no effect", 65536: "changes binary", 1: "changes binary", 16: "changes binary"}
            (run.dir / "screen.json").write_text(json.dumps({"results": [
                {**asdict(c), "outcome": "unsafe" if c.option == "unroll-peel-count" else outcome[c.value]}
                for c in cands]}))
            (run.dir / "rank.json").write_text(json.dumps({"selected": {"opt:pragma-unroll-threshold": [65536],
                                                                        "opt:unroll-count": [16]},
                "rows": [{**asdict(cands[1]), "status": "passed"}, {**asdict(cands[2]), "status": "infeasible"},
                         {**asdict(cands[3]), "status": "passed"}]}))
            values = optagent.knobs_for(run.search_candidates())
            # 4096 单独无效果，但属于被选中的选项 → 进入搜索；unroll-count=1 结果错误 → 排除
            self.assertEqual({k: v["values"] for k, v in values.items()},
                             {"opt:pragma-unroll-threshold": [None, 4096, 65536], "opt:unroll-count": [None, 16]})

    def test_values_that_passed_ranking_but_were_not_selected_go_to_polish(self):
        # fwd64 实测：--nvptx-prec-divf32=0 单独 0.995x、叠加在最佳 flag 上 +0.7%，没进前 8；叠加在调优配置上 +0.9%。
        # bwd256 实测：--simplifycfg-sink-common=false 在排序中（无插件）0.99996，叠加在插件流水线上 +0.9%
        import json
        from dataclasses import asdict
        inline = Candidate("opt", "inline-threshold", "int", "225", 14400)
        gvn = Candidate("opt", "enable-gvn-sink", "bool", "0", True)
        sink = Candidate("opt", "simplifycfg-sink-common", "bool", "1", False)
        wrong = Candidate("opt", "instcombine-code-sinking", "bool", "1", False)
        unroll = Candidate("opt", "unroll-count", "int", "0", 4)
        lsr = Candidate("llc", "disable-lsr", "bool", "0", True)
        div = [Candidate("llc", "nvptx-prec-divf32", "int", "2", v) for v in (0, 1)]
        slow = Candidate("ptxas", "maxrregcount", "int", "0", 128)
        bad = Candidate("ptxas", "def-load-cache", "enum", "ca", "cv")
        cands = [inline, gvn, sink, wrong, unroll, lsr, *div, slow, bad]
        run = optagent.Run(CFG, optagent.fa_kernels.parse("flash_fwd_hdim64_fp16_sm80"))
        row = lambda c, g, status="passed": {**asdict(c), "status": status, "geomean": g}  # noqa: E731
        with tempfile.TemporaryDirectory() as tmp:
            run.dir = Path(tmp)
            (run.dir / "discover.json").write_text(json.dumps({"stats": {}, "candidates": [asdict(c) for c in cands]}))
            (run.dir / "screen.json").write_text(json.dumps({
                "stage_seconds": {"opt": 24.9, "llc": 0.3, "ptxas": 1.6},
                "results": [{**asdict(c), "outcome": EFFECTIVE} for c in cands]}))
            (run.dir / "rank.json").write_text(json.dumps({
                "selected": {"opt:inline-threshold": [14400], "llc:disable-lsr": [True]},
                "rows": [row(inline, 1.218), row(gvn, 1.0), row(sink, 0.98), row(wrong, None, "infeasible"),
                         row(unroll, 1.0), row(lsr, 1.01), row(div[0], 0.9946),
                         row(div[1], 0.9946, "duplicate"), row(slow, 0.95), row(bad, None, "infeasible")]}))
            sel = run.search_candidates()
            # 廉价阶段：慢于 min_speedup、结果错误的不算；opt（昂贵）阶段只算开关，不看速度，结果错误的不算
            self.assertEqual(run.polish_candidates(sel), [gvn, sink, *div])
            self.assertEqual(run.polish_candidates(sel + div + [gvn, sink]), [])  # 已在搜索中（例如上一次的推荐用到）


    def test_options_tested_counts_and_unscreened_values(self):
        import json
        from dataclasses import asdict
        cands = [Candidate("opt", "inline-threshold", "int", "225", v) for v in (56, 900)] + \
                [Candidate("opt", "licm-mssa-cap", "int", "100", 25), Candidate("llc", "misched", "enum", "x", "y")]
        run = optagent.Run(CFG, optagent.fa_kernels.parse("flash_fwd_hdim64_fp16_sm80"))
        with tempfile.TemporaryDirectory() as tmp:
            run.dir = Path(tmp)
            stats = {"opt": {"options": 2, "candidates": 3}, "llc": {"options": 1, "candidates": 1}}
            (run.dir / "discover.json").write_text(json.dumps({"stats": stats,
                                                               "candidates": [asdict(c) for c in cands]}))
            outcome = [EFFECTIVE, NOT_SCREENED, NOT_SCREENED, NO_EFFECT]
            (run.dir / "screen.json").write_text(json.dumps({"minutes": 30, "seconds": 1800, "results": [
                {**asdict(c), "outcome": o} for c, o in zip(cands, outcome)]}))
            (run.dir / "rank.json").write_text(json.dumps({"selected": {"opt:inline-threshold": [56]},
                                                           "rows": [{**asdict(cands[0]), "status": "passed"}]}))
            # 未筛选的取值（900）不进入搜索
            self.assertEqual([c.value for c in run.search_candidates()], [56])
            summary = run.tested()
            self.assertEqual(summary["rows"], [["opt", 2, 1, "1 of 3", 1, 1], ["llc", 1, 1, "1 of 1", 0, 0]])
            self.assertIn("2 values of 2 lower-priority options were not screened", summary["notes"][0])
            self.assertIn("|Stage|Found|Screened|", "\n".join(optagent.tested_lines(summary)))


class ContextRankingTest(unittest.TestCase):
    def test_option_inert_alone_is_selected_when_it_helps_on_top_of_the_best_flag(self):
        # fwd64 实测：--inline-instr-cost=1 单独时二进制不变；叠加在 --inlinehint-threshold=5200 上快 3.1%
        row = lambda option, value, status, g, **kw: {"stage": "opt", "option": option, "value": value,
                                                       "status": status, "geomean": g, **kw}
        rows = [row("inlinehint-threshold", 5200, "passed", 1.146), row("inline-instr-cost", 80, "passed", 0.985),
                row("slp-max-vf", 1, "passed", 1.066), row("unroll-count", 1, "infeasible", None)]
        context_rows = [row("inline-instr-cost", 1, "passed", 1.181, relative=1.031),
                        row("inline-instr-cost", 80, "passed", 1.130, relative=0.986),
                        row("licm-mssa-cap", 25, "duplicate", 1.146, relative=1.0, same_as_context=True),
                        row("enable-gvn-sink", True, "passed", 1.20, relative=1.047, same_as_context=False)]
        alone_only = optagent.select_options(rows, [], 0.99, 8)
        self.assertNotIn("opt:inline-instr-cost", alone_only)  # 只看单独测量时被漏掉
        sel = optagent.select_options(rows, context_rows, 0.99, 8)
        self.assertEqual(list(sel), ["opt:inlinehint-threshold", "opt:slp-max-vf", "opt:enable-gvn-sink",
                                     "opt:inline-instr-cost"])
        self.assertEqual(sel["opt:inline-instr-cost"], [1])  # 取值 80 两轮都低于阈值
        self.assertNotIn("opt:licm-mssa-cap", sel)            # 叠加后二进制不变：不算证据
        self.assertEqual(list(optagent.select_options(rows, context_rows, 0.99, 2)),
                         ["opt:inlinehint-threshold", "opt:slp-max-vf"])
        self.assertTrue(CFG["ranking"]["context"])

    def test_options_that_build_the_same_binary_take_one_slot(self):
        # fwd64 实测：四个关闭 SLP 的 flag 二进制相同（1.100x），占去 8 个名额中的 4 个，
        # --nvptx-prec-divf32=0（+0.7%）因此没有进入搜索
        ctx = lambda stage, option, value, rel, sha: {"stage": stage, "option": option, "value": value,  # noqa: E731
                                                      "status": "passed", "relative": rel, "cubin_sha": sha}
        rows = [{"stage": "opt", "option": "inline-threshold", "value": 14400, "status": "passed", "geomean": 1.219,
                 "cubin_sha": "ctx"}]
        context_rows = [ctx("opt", "slp-max-vf", 1, 1.100, "noslp"), ctx("opt", "slp-min-reg-size", 256, 1.100, "noslp"),
                        ctx("opt", "slp-threshold", 1000, 1.100, "noslp"), ctx("opt", "slp-threshold", -10, 1.02, "x"),
                        ctx("opt", "vectorize-slp", False, 1.100, "noslp"), ctx("llc", "disable-lsr", True, 1.019, "lsr"),
                        ctx("llc", "nvptx-prec-divf32", 0, 1.007, "div")]
        sel = optagent.select_options(rows, context_rows, 0.99, 4)
        self.assertEqual(list(sel), ["opt:inline-threshold", "opt:slp-max-vf", "llc:disable-lsr",
                                     "llc:nvptx-prec-divf32"])
        # 没有 cubin_sha 的旧 rank.json：与以前相同
        old = [{k: v for k, v in r.items() if k != "cubin_sha"} for r in context_rows]
        self.assertEqual(list(optagent.select_options(rows, old, 0.99, 4))[2:], ["opt:slp-min-reg-size", "opt:slp-threshold"])


class DiscoveryFingerprintTest(unittest.TestCase):
    def test_changing_the_candidate_settings_changes_the_fingerprint(self):
        import copy
        base = optagent.discovery_fingerprint(CFG)
        more = copy.deepcopy(CFG)
        more["stages"]["ptxas"]["options"].append({"option": "x", "kind": "flag", "values": [True]})
        budget = copy.deepcopy(CFG)
        budget["screening"]["minutes"] = 90
        self.assertNotEqual(optagent.discovery_fingerprint(more), base)   # 新增候选 → 重新 discover
        self.assertEqual(optagent.discovery_fingerprint(budget), base)    # 只改预算 → 不需要
        pipes = copy.deepcopy(CFG)
        pipes["pipelines"]["choices"]["late-slp"]["args"].append("--fa-verbose")
        self.assertNotEqual(optagent.discovery_fingerprint(pipes), base)  # 流水线选择改变 → 重新 discover
        none = copy.deepcopy(CFG)
        del none["pipelines"]
        self.assertNotEqual(optagent.discovery_fingerprint(none), base)


class ResumeTest(unittest.TestCase):
    def test_a_rerun_that_fails_midway_does_not_keep_old_later_phases(self):
        # 设置改变 → 重新运行全部阶段；rank 失败（GPU 忙碌）。下次运行时 discover 的指纹已匹配，
        # 但 rank、search、nvcc 必须重新运行，不能沿用改变设置之前的旧结果（bwd160 曾经如此）
        import json
        from unittest import mock
        ran = []

        def phase_method(phase, fail):
            def method(self):
                if phase in fail:
                    sys.exit("GPU busy; retry later")
                ran.append(phase)
                data = {"config": optagent.discovery_fingerprint(CFG)} if phase == "discover" else {}
                (self.dir / f"{phase}.json").write_text(json.dumps(data))
            return method

        def main(fail=(), *extra):
            with mock.patch.multiple(optagent.Run, tested=lambda self: None,
                                     **{p: phase_method(p, fail) for p in optagent.PHASES}), \
                    mock.patch.object(optagent, "summarize", lambda: ("summary", 0, 0)), \
                    mock.patch.object(optagent, "startup_check", return_value={"mode": "startup-only"}), \
                    mock.patch.object(sys, "argv", ["optagent", "run", "--file", "flash_fwd_hdim64_fp16_sm80.cu", *extra]):
                optagent.main()

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(optagent, "RESULTS", Path(tmp)):
            folder = Path(tmp) / "flash_fwd_hdim64_fp16_sm80"
            folder.mkdir()
            for phase in optagent.PHASES:  # 旧设置下完成的运行
                (folder / f"{phase}.json").write_text(json.dumps({"config": "old"} if phase == "discover" else {}))
            with self.assertRaises(SystemExit):
                main(fail=("rank",))
            self.assertEqual(ran, ["discover", "screen"])
            self.assertEqual(sorted(p.stem for p in folder.glob("*.json") if p.stem in optagent.PHASES),
                             ["discover", "screen"])  # 旧的 rank/search/nvcc 已删除
            main()
            self.assertEqual(ran, ["discover", "screen", "rank", "search", "nvcc"])
            # --redo rank 中途失败：rank 自己的旧检查点也不能留下
            ran.clear()
            with self.assertRaises(SystemExit):
                main(("rank",), "--redo", "rank")
            main()
            self.assertEqual(ran, ["rank", "search", "nvcc"])


class PipelineChoiceTest(unittest.TestCase):
    def run_for(self, tmp, cfg=CFG):
        run = optagent.Run(cfg, optagent.fa_kernels.parse("flash_fwd_hdim64_fp16_sm80"))
        run.dir = Path(tmp)
        return run

    def test_choices_are_opt_candidates_rendered_with_the_plugin(self):
        import subprocess
        from discover import pipeline_candidates
        pipes = pipeline_candidates(CFG["pipelines"])
        self.assertEqual([c.value for c in pipes], list(CFG["pipelines"]["choices"]))
        self.assertEqual(pipes[0].flag, "pipeline=late-slp")
        with tempfile.TemporaryDirectory() as tmp:
            run = self.run_for(tmp)
            args = run.pipeline_args()
            plugin = Path(args["late-slp"][0].split("=", 1)[1])
            # 按内容复制的插件：路径（即编译缓存的键）随插件内容变化
            self.assertEqual(plugin.read_bytes(), (HERE / CFG["pipelines"]["plugin"]).read_bytes())
            self.assertEqual(plugin.parent.name, optagent.sha256_file(plugin)[:16])
            inline = Candidate("opt", "inline-threshold", "int", "225", 3600)
            project = run.project("test", optagent.knobs_for(pipes + [inline], args))
            flags = project.stage_flags("opt", {"opt:pipeline": "late-slp+mem", "opt:inline-threshold": 3600})
            choice = CFG["pipelines"]["choices"]["late-slp+mem"]["args"]
            self.assertEqual(flags, [f"-load-pass-plugin={plugin}", *choice, "--inline-threshold=3600"])
            self.assertEqual(project.knobs["opt:pipeline"].label("late-slp+mem"), "pipeline=late-slp+mem")
            # 真实的 opt 接受每个选择的参数（插件的选项在 -load-pass-plugin 之后、pass 名称能解析）
            ir = 'target triple = "nvptx64-nvidia-cuda"\ndefine void @f() {\n  ret void\n}\n'
            for name in args:
                cmd = [str(optagent.fa_toolchain.BIN / "opt"), "-passes=default<O3>", "-disable-output",
                       *project.stage_flags("opt", {"opt:pipeline": name})]
                proc = subprocess.run(cmd, input=ir, capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, (name, proc.stderr))

    def test_discover_puts_choices_first_and_search_always_gets_them(self):
        import copy
        import json
        from dataclasses import asdict
        from discover import pipeline_candidates
        pipes = pipeline_candidates(CFG["pipelines"])[:3]
        inline = Candidate("opt", "inline-threshold", "int", "225", 3600)
        cands = pipes + [inline]
        with tempfile.TemporaryDirectory() as tmp:
            run = self.run_for(tmp)
            (run.dir / "discover.json").write_text(json.dumps({"stats": {}, "candidates": [asdict(c) for c in cands]}))
            outcome = [EFFECTIVE, EFFECTIVE, UNSAFE, EFFECTIVE]
            (run.dir / "screen.json").write_text(json.dumps({"results": [
                {**asdict(c), "outcome": o} for c, o in zip(cands, outcome)]}))
            (run.dir / "rank.json").write_text(json.dumps({"selected": {"opt:inline-threshold": [3600]}, "rows": [
                {**asdict(c), "status": "passed"} for c in cands]}))
            # 排序没有选中流水线，但 always_search：安全的取值进入搜索（编译失败的不进入）
            self.assertEqual([c.value for c in run.search_candidates()], [pipes[0].value, pipes[1].value, 3600])
            off = copy.deepcopy(CFG)
            off["pipelines"]["always_search"] = False
            run.cfg = off
            self.assertEqual([c.value for c in run.search_candidates()], [3600])

    def test_seed_adds_the_best_choice_to_the_best_pair(self):
        import json
        from dataclasses import asdict
        from discover import pipeline_candidates
        pipe = pipeline_candidates(CFG["pipelines"])
        row = lambda c, g, rel: {**asdict(c), "status": "passed", "geomean": g, "relative": rel,  # noqa: E731
                                 "same_as_context": False}
        slp = Candidate("opt", "slp-max-vf", "int", "0", 1)
        with tempfile.TemporaryDirectory() as tmp:
            run = self.run_for(tmp)
            (run.dir / "rank.json").write_text(json.dumps({
                "context": {"knob": "opt:inline-threshold", "value": 3600, "geomean": 1.6, "flag": "x"},
                "context_rows": [row(slp, 1.70, 1.0625), row(pipe[0], 1.65, 1.03), row(pipe[3], 1.68, 1.05)]}))
            seeds = [s for s, _ in run.seeds()]
            pair = {"opt:inline-threshold": 3600, "opt:slp-max-vf": 1}
            self.assertEqual(seeds, [{"opt:inline-threshold": 3600}, pair, {**pair, "opt:pipeline": pipe[3].value}])

    def test_rerun_measures_the_previous_recommendation_and_its_pipeline_extensions_first(self):
        # fwd128 重新运行时排序没有再选中 llc --nvptx-prec-divf32（上一次推荐用到）：搜索仍然包含这个取值，
        # 并先测上一次的推荐，以及只多一个部分的流水线（late-slp+mem → +guards、+remat、+narrow）
        import json
        from dataclasses import asdict
        from discover import pipeline_candidates
        inline = Candidate("opt", "inline-threshold", "int", "225", 57600)
        prec = Candidate("llc", "nvptx-prec-divf32", "int", "2", 1)
        cands = pipeline_candidates(CFG["pipelines"]) + [inline, prec]
        with tempfile.TemporaryDirectory() as tmp:
            run = self.run_for(tmp)
            (run.dir / "discover.json").write_text(json.dumps({"stats": {}, "candidates": [asdict(c) for c in cands]}))
            (run.dir / "screen.json").write_text(json.dumps({"results": [
                {**asdict(c), "outcome": EFFECTIVE} for c in cands]}))
            (run.dir / "rank.json").write_text(json.dumps({"selected": {"opt:inline-threshold": [57600]}, "rows": []}))
            self.assertIsNone(run.previous_best())
            self.assertEqual(run.seeds(), [])
            previous = {"opt:pipeline": "late-slp+mem", "opt:inline-threshold": 57600, "llc:nvptx-prec-divf32": 1}
            report = run.dir / "search" / "reports" / run.kernel.stem / "0123abcd"
            report.mkdir(parents=True)
            (report / "recommendation.json").write_text(json.dumps({
                "status": "validated", "config": {**previous, "opt:slp-max-vf": None}}))
            self.assertEqual(run.previous_best(), previous)
            self.assertNotIn(prec, run.search_candidates())
            self.assertIn(prec, run.search_candidates(previous))
            seeds = [s for s, _ in run.seeds(previous)]
            self.assertEqual(seeds, [previous] + [{**previous, "opt:pipeline": f"late-slp+mem+{p}"}
                                                  for p in ("guards", "remat", "narrow")])


class ProjectTest(unittest.TestCase):
    def test_generated_project_renders_flags(self):
        cands = [Candidate("opt", "inlinehint-threshold", "int", "325", 5200),
                 Candidate("llc", "misched", "enum", "default", "ilpmax"),
                 Candidate("llc", "enable-misched", "bool", "1", False),
                 Candidate("ptxas", "extensible-whole-program", "flag", False, True)]
        run = optagent.Run(CFG, optagent.fa_kernels.parse("flash_fwd_hdim64_fp16_sm80"))
        with tempfile.TemporaryDirectory() as tmp:
            run.dir = Path(tmp)
            project = run.project("test", optagent.knobs_for(cands))
            config = {c.knob: c.value for c in cands}
            self.assertEqual(project.stage_flags("opt", config), ["--inlinehint-threshold=5200"])
            self.assertEqual(project.stage_flags("llc", config), ["--misched=ilpmax", "--enable-misched=false"])
            self.assertEqual(project.stage_flags("ptxas", config), ["--extensible-whole-program"])
            self.assertEqual(project.root, HERE.parent)  # 与 autotuner 使用同一个根目录（llvm-experiment）
            # 与 autotuner 共用：评测器、构建目录、编译缓存（不再有重复的副本）
            self.assertIn("{root}/fa-option-agent/autotuner/evaluate.py", project.evaluator["command"])
            self.assertEqual(optagent.fa_build.BUILD, HERE / "autotuner" / "build" / "llvm-19.1.3")
            self.assertEqual((Path(tmp) / "test" / "cache").resolve(), HERE / "autotuner" / "state" / "cache")


class SummaryTest(unittest.TestCase):
    def test_rebuild_keeps_sheets_added_by_hand(self):
        from openpyxl import Workbook
        import summary
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "kernel_optimization.xlsx"
            wb = Workbook()
            wb.active.title = "Kernels"
            wb.create_sheet("Effect of Plugin LLVM passes")["A1"] = "bwd64 0.998"
            wb.create_sheet("Notes")
            wb.save(path)
            wb, order = summary.base_workbook(path)
            self.assertEqual(wb.sheetnames, ["Effect of Plugin LLVM passes"])  # 只去掉生成的工作表
            self.assertEqual(wb["Effect of Plugin LLVM passes"]["A1"].value, "bwd64 0.998")
            wb.create_sheet("Kernels", order["Kernels"])
            wb.create_sheet("Notes", order["Notes"])
            self.assertEqual(wb.sheetnames, ["Kernels", "Effect of Plugin LLVM passes", "Notes"])  # 位置不变
            fresh, order = summary.base_workbook(Path(tmp) / "missing.xlsx")
            self.assertEqual((fresh.sheetnames, order), ([], {}))
        self.assertTrue(summary.PLUGIN_ARG.match("--fa-skip=slp-vectorizer"))
        self.assertFalse(summary.PLUGIN_ARG.match("--inline-threshold=3600"))


if __name__ == "__main__":
    unittest.main()
