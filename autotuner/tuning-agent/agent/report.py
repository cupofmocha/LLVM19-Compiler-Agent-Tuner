"""推荐报告（RECOMMENDATION.md）：结构对齐 compiler-options 的 RESULTS.md。

基线设置 → 推荐设置（与基线并列对比，含完整编译命令与工作负载说明）→ 证据 → 消融 → 全部试验 → 逐形状计时
→ 稳定性测试（基线自比、推荐与备选的确认）→ 智能体过程 → 来源与限制。
报告只读取已保存的结果，不编译、不运行 GPU。
"""
from __future__ import annotations

import json
import math
import re
import shlex
import shutil
import time
import unicodedata
from collections import Counter
from pathlib import Path

# 排名表中的列名缩写；未列出的 knob 使用其名称。
SHORT = {"inline_threshold": "Inline", "unroll_threshold": "Unroll", "inlinehint_threshold": "Hint",
         "pragma_unroll_threshold": "Pragma", "nvptx_sched4reg": "Sched",
         "disable_nvptx_load_store_vectorizer": "NoVec", "max_registers": "Regs",
         "allow_expensive_optimizations": "ExpOpt"}
STATE = {"passed": "Pass", "compile_failed": "Compile failed", "compile_killed": "Compile killed (retried next run)",
         "noisy": "Noisy timing"}
# 排名表 Origin 列的含义（只列出表中出现的）
ORIGINS = {
    "baseline": "the default build (compiler defaults)",
    "warm": "warm start, measured before the search: configurations already expected to be good (ranking's best "
            "flag and pair, an earlier recommendation, results of similar kernels)",
    "tpe": "proposed by the TPE search",
    "refine": "grid refinement: the best search results combined with each value of the cheap llc/ptxas options",
    "polish": "the best configuration after refinement with one option changed at a time: cheap llc/ptxas "
              "options and opt on/off flags (also ones that ranking left out of the search)",
    "ablation": "a search winner with flags reverted one at a time, to check that each flag contributes",
    "history": "imported from earlier runs",
}


def _x(value):
    return f"{value:.4f}x" if isinstance(value, (int, float)) else "-"


def _change(speedup):
    return f"{(1 / speedup - 1) * 100:+.2f}%" if isinstance(speedup, (int, float)) and speedup > 0 else "-"


def _cfg(project, config, sep="<br>"):
    flags = [f for fs in project.flags_by_stage(config).values() for f in fs]
    return sep.join(f"`{f}`" for f in flags) or "(defaults)"


def _value(value):
    return "default" if value is None else str(value).lower() if isinstance(value, bool) else str(value)


def _cell(value):
    return "def" if value is None else ("T" if value else "F") if isinstance(value, bool) else str(value)


def commands(project, kernel, config):
    """完整编译命令：与验证时使用的参数完全相同，调优 flag 位于每条命令末尾。文件名为示意。"""
    out, src = [], f"{kernel}.raw.bc"
    for stage in project.stages:
        dst = stage.output.replace("kernel", kernel, 1)
        out.append(shlex.join(project.stage_command(stage, src, dst, config)))
        src = dst
    return out


# 报告中的表格都控制在约 80 字符宽：较长的选项名在连字符处、参数在空格处拆成多行。
NAME_WIDTH, VALUE_WIDTH = 26, 25   # 设置表：26 + 2 x 25 + 分隔符 = 80
FLAGS_WIDTH = 30                   # 排名表的 flag 列：每行一个 flag，过长的在连字符处换行
ABLATION_WIDTH = 36                # 消融表的 flag 列
NAME_BREAKS = r"(?<= )|(?<=[a-z0-9]-)(?=[a-z])"  # 空格之后，或单词中的连字符之后
ARG_BREAKS = r"(?<= )"


def _split(text, width, breaks):
    """在允许的断点处把 text 拆成每行不超过 width 的多行；单个片段过长时保持完整。"""
    lines, current = [], ""
    for piece in re.split(breaks, text):
        if current and len((current + piece).rstrip()) > width:
            lines.append(current.rstrip())
            current = ""
        current += piece
    return lines + [current.rstrip()] if current.strip() else lines


def _wrap_cells(*cells):
    """一个逻辑行 → 若干物理行。cells 为 (文本, 列宽, 断点)；列宽为 None 的单元格不换行。"""
    columns = [text if isinstance(text, list) else [text] if width is None else (_split(text, width, breaks) or [""])
               for text, width, breaks in cells]
    height = max(map(len, columns))
    return ["|" + "|".join(c[i] if i < len(c) else "" for c in columns) + "|" for i in range(height)]


def _rows(name, *values):
    """设置表：第一列是选项名，其余列是取值。"""
    return _wrap_cells((name, NAME_WIDTH, NAME_BREAKS), *((v, VALUE_WIDTH, ARG_BREAKS) for v in values))


def _plain(text):
    return (text, None, None)


def _one_per_line(text, width):
    """以空格分隔的 flag：每行一个；超过 width 的 flag 在单词中的连字符处换行。"""
    return ([line for part in text.split() for line in _split(part, width, NAME_BREAKS)] or [""], None, None)


def _outcome(t):
    """测量结果的简短描述：可用时为加速比，否则为状态。"""
    state = t["status"]
    if state in ("passed", "duplicate"):
        return _x(t.get("geomean"))
    if state == "infeasible":
        return "wrong result" if (t.get("error") or "").startswith("numerical") else "runtime error"
    return STATE.get(state, state).lower()


def _short_flags(project, config):
    parts = []
    for knob, value in project.non_default(config).items():
        name = SHORT.get(knob, knob)
        parts.append(name if value is True else f"{name}={_cell(value)}")
    return " ".join(parts) or "(defaults)"


def settings(project, config, knobs):
    """[(选项, 取值)]：各阶段的固定基础参数，再加 knobs 中列出的选项。"""
    rows = []
    for stage in project.stages:
        base = [a for a in stage.args if "{input}" not in a and "{output}" not in a and a != "-o"]
        rows.append((f"{stage.name} base arguments", " ".join(base)))
    for name in knobs:
        knob = project.knobs[name]
        rows.append((f"{knob.stage} {knob.prefix.rstrip('=')}", _value(config.get(name))))
    return rows


def _option(project, name):
    knob = project.knobs[name]
    return f"{knob.stage} `{knob.prefix.rstrip('=')}`"


def write_recommendation(project, rec, build=None):
    folder = project.state / "reports" / rec["kernel"] / rec["fingerprint"][:12]
    folder.mkdir(parents=True, exist_ok=True)
    if build is not None:
        shutil.copyfile(build.artifact, folder / "recommended.cubin")
    rec["evidence"]["commands"] = {"baseline": commands(project, rec["kernel"], project.default_config()),
                                   "suggested": commands(project, rec["kernel"], rec["config"])}
    (folder / "recommendation.json").write_text(json.dumps(rec, indent=2, default=str) + "\n")
    text = "\n".join(align_tables(render(project, rec).split("\n")))
    (folder / "RECOMMENDATION.md").write_text(text)
    (project.state / "reports" / rec["kernel"] / "LATEST.md").write_text(text)
    return folder / "RECOMMENDATION.md"


def render(project, rec):
    ev, p, kernel, status = rec["evidence"], project.policy, rec["kernel"], rec["status"]
    finalists = ev.get("finalists") or len(ev.get("confirmed", [])) or p["finalists"]
    chosen = ev.get("chosen")
    search = ev.get("search", {})
    headline = {
        "validated": "**VALIDATED**: passed the confirmation gate; not applied to the build yet.",
        "accepted": "**ACCEPTED**: the build shims apply these flags to matching inputs.",
        "no_gain": "**KEEP DEFAULTS**: no configuration passed the confirmation gate.",
    }.get(status, f"**{status.upper()}**")
    lines = [f"# Compiler-option results: {kernel}", "",
             f"Run status: {headline} Search: {search.get('sampler', 'Optuna TPE + grid refinement')}; "
             f"seed: `{search.get('seed', '-')}`. Generated {time.strftime('%Y-%m-%d %H:%M:%S')}.", "",
             "优化实验结果", ""]

    # ------------------------------------------------------------------ 基线
    # 表格只列出推荐改变的选项；其余搜索过的选项保持编译器默认值，在表下注明。
    changed = list(project.non_default(rec["config"]))
    unchanged = [k for k in project.knobs if k not in changed]
    lines += ["## Baseline settings", "", "|Compiler / option|Setting|", "|---|---|"]
    for name, value in settings(project, project.default_config(), changed):
        lines += _rows(name, value)
    lines += ["", "`default` = flag omitted, so the compiler's own default applies (not disabled). Tunable options "
              "appear only where the suggested configuration changes them; every other option is at its "
              "compiler default in both builds.", "",
              "Baseline compiler commands:", "", "```bash", *ev["commands"]["baseline"], "```", "",
              "The reference is the default build with the settings above. Omitted flags use compiler defaults; "
              "they are not disabled.", ""]

    # ------------------------------------------------------------------ 推荐
    lines += ["## Suggested configuration", ""]
    runs = chosen_runs(ev, rec)
    rows = runs[0]["rows"] if runs and "rows" in runs[0] else []
    seen = search_shapes(project, ev)
    lines += workload_lines(ev, runs, rows, seen)
    if chosen:
        g = chosen["gate"]
        lines += [f"**Use the suggested configuration.** Confirmed speedup **{_x(g['geomean'])}**; equivalent "
                  f"geometric-mean runtime change **{_change(g['geomean'])}** (positive means slower).", ""]
    else:
        lines += ["**Keep the baseline.** No configuration passed the confirmation gate.", ""]
    lines += ["|Compiler / option|Baseline|Suggested|", "|---|---|---|"]
    for (name, base), (_, new) in zip(settings(project, project.default_config(), changed),
                                      settings(project, rec["config"], changed)):
        lines += _rows(name, base, f"**{new}**" if new != base else new)
    lines += ["", "Changed settings are in bold." if changed else "No option differs from the baseline."]
    if unchanged:
        lines += ["", "Searched but left at compiler defaults (flag omitted): "
                  + ", ".join(_option(project, k) for k in unchanged) + "."]
    lines.append("")
    if chosen:
        lines += ["Suggested compiler commands (tuned flags are at the end of each command):", "",
                  "```bash", *ev["commands"]["suggested"], "```", ""]

    # ------------------------------------------------------------------ 证据
    if chosen:
        g = chosen["gate"]
        held = [heldout_geomean(r, seen) for r in runs if "error" not in r]
        held_mean = sum(held) / len(held) if held and None not in held else g["heldout_geomean"]
        lines += ["## Evidence", "",
                  f"- Confirmed speedup: **{_x(g['geomean'])}** geometric mean over {p['confirmations']} fresh "
                  f"evaluator processes, {p['confirm_rounds']} paired timing rounds, `{ev['holdout_profile']}` workloads.",
                  f"- On unseen shapes only: **{_x(held_mean)}**; "
                  f"worst single workload {_x(g['worst_workload'])} (gate: ≥ {p['min_workload_speedup']}).",
                  f"- Search score on `{ev['search_profile']}` workloads: "
                  f"{_x(ev['ablation']['final'] if ev.get('ablation') else None)}."]
        acc = (runs or [{}])[0].get("accuracy", {})
        if acc.get("candidate"):
            c, b = acc["candidate"], acc["baseline"]
            lines.append(f"- Accuracy vs FP32 reference over {acc['cases']} validation cases: max output error "
                         f"{c['max_output_error']:.2e} (baseline {b['max_output_error']:.2e}), max LSE error "
                         f"{c['max_lse_error']:.2e} (baseline {b['max_lse_error']:.2e}); gate: ≤ "
                         f"{p['max_error_growth']}x baseline.")
        cov = (runs or [{}])[0].get("coverage")
        if cov:
            notsel = len(cov["not_selected_on_gpu"])
            lines.append(f"- Kernel coverage: {cov['exercised']}/{cov['kernels']} kernels in the binary ran during "
                         "validation" + (f"; the other {notsel} are variants this GPU never selects (tile size, or tile size with that causal setting)"
                                         if notsel else "")
                         + (f"; **{len(cov['missing'])} not validated**" if cov["missing"] else "") + ".")
        br, cr = ev["baseline"]["resources"], chosen["resources"]
        lines.append("- Resources (explanatory, not an objective): "
                     + ", ".join(f"{k} {br.get(k, '-')} → {cr.get(k, '-')}" for k in sorted(set(br) | set(cr))) + ".")
        lines.append(f"- Compile time: {ev['baseline']['compile_seconds']:.1f} s → {chosen['compile_seconds']:.1f} s.")
        lines.append(f"- Binary: `{rec['cubin_sha'][:16]}` (copy: `recommended.cubin`); shims verify builds "
                     "reproduce this exact hash.")
        lines.append("")

    # ------------------------------------------------------------------ 消融
    abl = ev.get("ablation")
    if abl:
        lines += ["## Why these flags (ablation)", "",
                  "Each flag was reverted on its own; flags whose removal cost less than "
                  f"{p['simplify_tolerance'] * 100:.1f}% were dropped to keep the change minimal.", "",
                  "|Flag|Without it|Verdict|", "|---|---|---|"]
        for c in abl["contributions"]:
            lines += _wrap_cells((c["flag"], ABLATION_WIDTH, NAME_BREAKS),
                                 _plain(_outcome({"status": c["status"], "geomean": c["geomean_without"]})),
                                 _plain("kept"))
        for s in abl["steps"]:
            if s["removed"]:
                flag = project.knobs[s["knob"]].label(s["value"])
                lines += _wrap_cells((flag, ABLATION_WIDTH, NAME_BREAKS), _plain(_x(s["geomean_without"])),
                                     _plain("removed (no effect)"))
        lines += ["", "`Without it` is the search-stage speedup after reverting only that flag."]
        lines.append(f"\nWith all kept flags: {_x(abl['final'])} (search winner before simplification "
                     f"{_x(abl['reference'])}).")
        kept = {c["knob"] for c in abl["contributions"]}
        if chosen and kept != set(project.non_default(rec["config"])):
            lines.append("\nThe final choice differs from this table: in the confirmation runs a configuration with "
                         "fewer flags performed within the same tolerance, so the simpler one was recommended "
                         "(see the confirmation section).")
        lines.append("")

    # ------------------------------------------------------------------ 全部试验
    trials = ev.get("trials") or ev["ranked"]
    lines += ["## Coverage and all trials", "",
              f"Trial states: {dict(Counter(t['status'] for t in trials))}.", "",
              f"`Search score` = speedup (baseline time / candidate time) on the `{ev['search_profile']}` search "
              "shapes, measured once; it ranks the configurations against each other. `Confirmed` = speedup measured "
              f"again on all `{ev['holdout_profile']}` shapes (including the unseen ones) in "
              f"{p['confirmations']} fresh processes; only the best {finalists} configurations with different "
              "binaries (the finalists) are confirmed, and the final choice uses this number (see Stability tests). "
              "Values below 1x are slowdowns. Wrong results, compile failures and noisy timings have no valid "
              "speedup. Identical binaries reuse an existing measurement (`Reuse`); baseline duplicates score 1.0 by "
              "identity.", "",
              "### Ranked configurations", ""]
    lines += ["|#|Non-default flags|Result|Search score|Confirmed|Origin|", "|---|---|---|---|---|---|"]
    root = _binary_roots(trials)
    finals = {}  # 每个二进制（复用行追溯到首次测量）对应的确认结果
    for t in trials:
        c = _confirmed_for(project, t, ev)
        if c is not None:
            finals[root(t)] = c
    for t in sorted(trials, key=lambda t: (-(t.get("geomean") or 0), t.get("id") or 0)):
        state = t["status"]
        if state == "duplicate":
            same = t.get("identical_to") or "?"
            state = "Reuse base" if same == "baseline" else f"Reuse {same.replace('trial ', '#')}"
        elif state == "infeasible":
            state = "Wrong result" if (t.get("error") or "").startswith("numerical") else "Runtime error"
        else:
            state = STATE.get(state, state)
        valid = t["status"] in ("passed", "duplicate")
        origin = "history" if t["origin"].startswith("history:") else t["origin"]
        conf = finals.get(root(t))
        conf = "" if conf is None else _x(conf["gate"]["geomean"]) if conf["gate"]["passed"] else "failed"
        lines += _wrap_cells(_plain(str(t.get("id", "-"))), _one_per_line(_short_flags(project, t["config"]), FLAGS_WIDTH),
                             _plain(state), _plain(_x(t.get("geomean")) if valid else "-"), _plain(conf),
                             _plain(origin))
    lines += ["", "Flags use short names: " + "; ".join(f"`{SHORT.get(k, k)}` = {project.knobs[k].stage} "
                                                      f"`{project.knobs[k].prefix.rstrip('=')}`" for k in project.knobs)
              + ". A name without a value means `true`; options not listed are at their defaults. `#` is the "
              "knowledge-base measurement id.", "", "`Origin` (how the configuration was chosen for measurement):", ""]
    present = {"history" if t["origin"].startswith("history:") else t["origin"] for t in trials}
    lines += [f"- `{k}`: {v}." for k, v in ORIGINS.items() if k in present] + [""]
    if ev["infeasible"]:
        lines += ["### Rejected as incorrect or uncompilable", "",
                  "These never count as fast results; TPE treats them as constraint violations.", ""]
        common = _common_factor(ev["infeasible"])
        if common:
            flags = " ".join(f"`{project.knobs[k].label(v)}`" for k, v in common.items())
            lines += [f"Common factor in all {len(ev['infeasible'])} rejected configurations: {flags}.", ""]
        for r in ev["infeasible"][:12]:
            lines.append(f"- {_cfg(project, r['config'], ' ')}: {r['status']}: {r['error'] or r['origin']}")
        lines.append("")

    # ------------------------------------------------------------------ 逐形状计时
    if rows:
        timings = _timings(runs[0])
        lines += [f"### Suggested configuration: {len(rows)} shape benchmarks (confirmation run 1)", "",
                  "Shape columns: B = batch, Sq = query length, Sk = key/value length, H = heads, D = head dimension.", "",
                  "|B,Sq,Sk,H,D|Causal|Baseline µs|Suggested µs|Speedup|Unseen|", "|---|---|---|---|---|---|"]
        for r in rows:
            base, tuned = timings.get((tuple(r["shape"]), r["causal"]), ("-", "-"))
            lines.append(f"|{','.join(map(str, r['shape']))}|{r['causal']}|{base}|{tuned}|{_x(r['speedup'])}|"
                         f"{'yes' if tuple(r['shape'][:4]) not in seen else ''}|")
        lines += ["", "`Unseen` = yes: the search never measured this shape (see Workloads above).", "",
                  "Baseline µs and Suggested µs are median latencies per call. Speedup is the median paired ratio, which "
                  "need not equal the ratio of the two separately computed medians.", ""]

    # ------------------------------------------------------------------ 确认
    lines += ["## Stability tests", "",
              "Each test times two binaries against each other in alternating rounds, in a fresh evaluator process; "
              f"a speedup above 1x means the second binary is faster. The best {finalists} configurations of the "
              "search with different binaries (after dropping flags that do not contribute) are confirmed here.", ""]
    selfcheck = ev["baseline"].get("selfcheck", {}).get("geomean")
    lines += ["### Baseline: the default build against itself", "",
              f"The default build timed against an identical copy of itself on the `{ev['search_profile']}` "
              f"workloads: **{_x(selfcheck)}** (ideal 1.0000x). The deviation is timing noise and shows how small a "
              "difference can still be trusted; it is not an optimization.", ""]
    for c in sorted(ev.get("confirmed", []), key=lambda c: c["cubin_sha"] != rec.get("cubin_sha")):  # 推荐的放在最前
        suggested = c["cubin_sha"] == rec.get("cubin_sha")
        if suggested:
            lines += ["### Suggested configuration against the baseline", ""]
        else:
            if not c["gate"]["passed"]:
                why = "it failed the gate"
            elif chosen and c["gate"]["geomean"] >= chosen["gate"]["geomean"]:
                why = (f"it is within {p['simplify_tolerance'] * 100:.1f}% of the suggested configuration but uses "
                       "more flags, and the simpler configuration is preferred")
            else:
                why = "its confirmed speedup is lower than the suggested configuration's"
            lines += [f"### {'Alternative' if chosen else 'Candidate'} against the baseline (not chosen: {why})", ""]
        lines += [f"Flags: {_cfg(project, c['config'], ' ')}. Compared with the default build in {len(c['runs'])} "
                  f"fresh evaluator processes on the `{ev['holdout_profile']}` workloads ({p['confirm_rounds']} paired "
                  "rounds each):", "",
                  "|Repeat|Speedup vs baseline|Runtime change|Worst shape|Unseen shapes|", "|---|---|---|---|---|"]
        for i, r in enumerate(c["runs"], 1):
            if "error" in r:
                lines.append(f"|{i}|Failed|-|-|-|")
                continue
            hgm = heldout_geomean(r, seen)
            lines.append(f"|{i}|{_x(r['geomean'])}|{_change(r['geomean'])}|"
                         f"{_x(min(x['speedup'] for x in r['rows']))}|{_x(hgm)}|")
        verdict = "passed" if c["gate"]["passed"] else "failed: " + "; ".join(c["gate"]["reasons"])
        lines += ["", f"Gate decision: **{verdict}**.", ""]
    if not ev.get("confirmed"):
        lines += [f"No candidate reached the {p['min_geomean_speedup']}x search threshold, so nothing was confirmed.", ""]
    lines += [f"The gate requires, in every repeat: geomean > {p['min_geomean_speedup']}x overall and on unseen "
              f"shapes, no shape below {p['min_workload_speedup']}x, and output/LSE error ≤ "
              f"{p['max_error_growth']}x the baseline's; when the evaluator reports kernel coverage, every kernel in the "
              "binary that this GPU can select must have run during validation. When candidates pass within "
              f"{p['simplify_tolerance'] * 100:.1f}%, the one with fewer flags is chosen. This is a screening rule, "
              "not a statistical significance test.", ""]

    # ------------------------------------------------------------------ 测试了哪些选项（由 fa-option-agent 提供）
    tested = ev.get("options_tested")
    if tested:
        cols = tested["columns"]
        lines += ["## Options tested", "", "|" + "|".join(cols) + "|", "|" + "---|" * len(cols)]
        lines += ["|" + "|".join(map(str, row)) + "|" for row in tested["rows"]]
        lines += [""] + [x for note in tested["notes"] for x in (note, "")]

    # ------------------------------------------------------------------ 过程
    st = ev["stats"]
    polish_only = ev["split"].get("polish_only") or []
    lines += ["## How the agent got here", "",
              f"- Measurements for this kernel version: {ev['measurements']} configurations "
              f"({st['new_measurements']} new this run, {st['reused']} answered from the knowledge base); "
              f"{st['gpu_evaluations']} GPU evaluations; {ev['duration_seconds'] / 60:.1f} min wall time.",
              "- Stage cost split: " + ", ".join(f"{k} {v:.1f}s" for k, v in ev["split"]["stage_seconds"].items())
              + " → searched "
              + f"{', '.join(k for k in ev['split']['expensive'] if k not in polish_only) or '-'} with TPE, refined "
              f"{', '.join(k for k in ev['split']['cheap'] if k not in polish_only) or '-'} by grid"
              + (f", tried {', '.join(polish_only)} only one change at a time on the best" if polish_only else "")
              + ". Stage cache saved "
              f"{st['compile_seconds_saved'] / 60:.1f} min of compilation ({st['compile_seconds'] / 60:.1f} min spent).",
              f"- Historical measurements adopted as priors: {ev['notes']['history_adopted']}."]
    for w in ev["notes"]["warm_starts"]:
        lines.append(f"- Warm start {_cfg(project, w['config'], ' ')} → {w['status']} {_x(w['geomean'])}; from "
                     + "; ".join(w["reasons"]))

    # ------------------------------------------------------------------ 来源
    versions = project.tool_versions()
    lines += ["", "## Provenance and limits", "",
              f"- Kernel version (input IR + toolchain) fingerprint: `{rec['fingerprint']}`.",
              f"- Input IR SHA256: `{ev.get('input_sha', 'unknown')}`.",
              f"- Baseline cubin SHA256: `{rec['baseline_cubin_sha']}`.",
              f"- Suggested cubin SHA256: `{rec['cubin_sha']}`.",
              "- Tools: " + "; ".join(f"{name}: {(versions.get(name) or '?').strip().splitlines()[0][:60]}"
                                      for name in project.toolchain) + ".",
              f"- Optuna: `{search.get('optuna', 'unknown')}`. Evaluator fingerprint `{rec['evaluator_fp'][:16]}`; "
              "raw measurements are in the evaluator JSON files under `runs/`.",
              "- Fixed workloads and seeds on one GPU; finite numerical tests and timing stability checks do not "
              "prove universal correctness or gains. Numerical-semantics flags are excluded from the search space.",
              "- Report generation reads existing results and performs no compilation or GPU benchmarking.", ""]
    return "\n".join(lines)


def search_shapes(project, ev):
    """搜索时测量的形状（split 内核使用自己的形状表）：运行时记录的形状 → 基线自检的评测器 JSON → 项目的工作负载文件。"""
    shapes = ev.get("search_shapes")
    if not shapes:
        try:
            data = json.loads(Path(ev["baseline"]["selfcheck"]["report"]).read_text())
            shapes = [b["shape"] for b in data.get("benchmarks", [])]
        except (OSError, KeyError, TypeError, ValueError):
            shapes = None
    return {tuple(s[:4]) for s in (shapes or project.workloads(ev["search_profile"]))}


def heldout_geomean(run, seen):
    held = [x["speedup"] for x in run.get("rows", []) if tuple(x["shape"][:4]) not in seen]
    return math.prod(held) ** (1 / len(held)) if held else None


def _shape(s):
    return ",".join(map(str, s[:4]))


def _skipped(run):
    """评测器跳过的确认形状：FA 把它们分派到其他内核文件。读取评测器 JSON；读不到时返回空。"""
    try:
        data = json.loads(Path(run["report"]).read_text())
    except (OSError, KeyError, TypeError, ValueError):
        return {}
    return {tuple(e["shape"][:4]): e.get("dispatched_to") or "another kernel"
            for e in data.get("excluded", []) if e.get("stage") == "benchmark"}


def workload_lines(ev, runs, rows, seen):
    search, hold = ev["search_profile"], ev["holdout_profile"]
    lines = ["Workloads. A shape is `B,Sq,Sk,H` (batch, query length, key/value length, heads; the head dimension "
             "is fixed by the kernel file). Every shape runs causal and non-causal, so one shape gives 2 benchmarks.",
             "",
             f"- `{search}` (search): {len(seen)} shapes, {2 * len(seen)} benchmarks: "
             + "; ".join(_shape(s) for s in sorted(seen)) + ". Every configuration in the search is scored on these."]
    if rows:
        shapes = list(dict.fromkeys(tuple(r["shape"][:4]) for r in rows))
        held = [s for s in shapes if s not in seen]
        lines += [f"- `{hold}` (confirmation): {len(shapes)} shapes, {len(rows)} benchmarks: the "
                  f"{len(shapes) - len(held)} search shapes plus {len(held)} more. Used only for the final "
                  "confirmation of the best configurations, in fresh processes.",
                  f"- Unseen shapes: {len(held)} of the `{hold}` shapes ({2 * len(held)} benchmarks): "
                  + "; ".join(_shape(s) for s in held) + ". The search never measured these shapes, so their speedup "
                  "shows whether the gain carries over to new inputs."]
        skipped = {s: d for s, d in _skipped(runs[0]).items() if s not in shapes}
        if skipped:
            lines.append("- Not benchmarked: " + "; ".join(f"{_shape(s)} (FlashAttention runs it with `{d}`, not "
                                                         "this kernel file)" for s, d in skipped.items()) + ".")
    else:
        lines.append(f"- `{hold}` (confirmation): not run, because no configuration reached the confirmation stage.")
    return lines + [""]


def _confirmed_for(project, t, ev):
    """该试验是否就是某个确认过的配置：按 cubin 匹配；旧记录没有 cubin 时按配置匹配。"""
    for c in ev.get("confirmed", []):
        if t.get("cubin_sha") and t["cubin_sha"] == c["cubin_sha"]:
            return c
        if canonical_flags(project.non_default(t["config"])) == canonical_flags(c["config"]):
            return c
    return None


def _binary_roots(trials):
    """复用行（identical_to = trial N）与 N 是同一个二进制：返回 试验 → 该二进制首次测量的 id。"""
    by_id = {t.get("id"): t for t in trials}

    def root(t):
        for _ in range(5):
            same = t.get("identical_to") or ""
            prior = by_id.get(int(same.split()[1])) if same.startswith("trial ") else None
            if prior is None:
                break
            t = prior
        return t.get("id")
    return root


def canonical_flags(config):
    return json.dumps(config, sort_keys=True, default=str)


def chosen_runs(ev, rec):
    for c in ev.get("confirmed", []):
        if c["cubin_sha"] == rec.get("cubin_sha"):
            return c["runs"]
    return []


def _timings(run):
    """从评测器 JSON 读取中位耗时（µs）；找不到时返回空表。"""
    try:
        data = json.loads(Path(run["report"]).read_text())
    except Exception:
        return {}
    return {(tuple(b["shape"]), b["causal"]): (f"{b['timings']['baseline']['median_us']:.3f}",
                                               f"{b['timings']['candidate']['median_us']:.3f}")
            for b in data.get("benchmarks", []) if "baseline" in b.get("timings", {})}


def _common_factor(rows):
    """所有被拒配置共有的 knob 取值：提示“哪个选项导致了错误结果”。"""
    if not rows:
        return {}
    common = dict(rows[0]["config"])
    for r in rows[1:]:
        common = {k: v for k, v in common.items() if r["config"].get(k) == v}
    return common


def align_tables(lines):
    """对齐 Markdown 源文件中的表格列（中文宽字符按两列计），渲染效果不变。同 compiler-options/report.py。"""
    def width(text):
        return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in ("W", "F") else 1
                   for c in text)

    out, i, fenced = [], 0, False
    while i < len(lines):
        if lines[i].startswith("```"):
            fenced = not fenced
        if fenced or not lines[i].startswith("|"):
            out.append(lines[i])
            i += 1
            continue
        rows = []
        while i < len(lines) and lines[i].startswith("|"):
            rows.append([c.strip() for c in lines[i].strip()[1:-1].split("|")])  # 保留空单元格
            i += 1
        widths = [max(3, *(width(r[c]) for r in rows if c < len(r))) for c in range(len(rows[0]))]
        for n, row in enumerate(rows):
            cells = ["-" * w if n == 1 else cell + " " * (w - width(cell)) for cell, w in zip(row, widths)]
            out.append("|" + "|".join(cells) + "|")
    return out
