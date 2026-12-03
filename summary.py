"""汇总表：LLVM19_kernel_results/kernel_optimization.xlsx，每个已完成搜索的内核文件与设置一行：
普通运行（LLVM19_kernel_results/<kernel>/，设置 agent-tuned）与实验（LLVM19_kernel_results/results/<实验>/<kernel>/，
设置 = 实验名）。

读取已保存的结果（各内核的 search.json、推荐记录与 timings.json），不编译。
例外：普通 PyTorch fp16 误差（参照）需要在 GPU 上重现最差的验证用例；每个内核只算一次，
缓存在 LLVM19_kernel_results/<kernel>/accuracy_context.json。
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path

import yaml

from effect_catalog import sync_effect_catalog
from openpyxl import Workbook, load_workbook
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Color, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from agent.report import chosen_runs, heldout_geomean, search_shapes
from agent.spec import Project
from toolchain import VERSION as LLVM_VERSION

FONT = "Arial"
MAIN_SETUP = "agent-tuned"  # 普通运行（./batch.sh、./optagent run，默认设置 discovery.yaml）的设置名
AGENT_TUNED_EXPERIMENT = "llvm19-agent-tuned"  # 之前的默认设置（没有 nvcc 数值设置）作为实验运行的结果
# Result 列的可选值（下拉列表）；前两个是有结果的内核，后两个是还没有结果的内核
RESULTS_FINISHED = ("use suggested", "keep baseline")
RESULTS_PENDING = ("not run yet", "started (not finished)")
STAGES = ("opt", "llc", "ptxas")
# 推荐中的流水线选择（插件参数，discovery.yaml 的 pipelines）：单独一列，不与编译器选项混在一起
PLUGIN_ARG = re.compile(r"^(-load-pass-plugin=|--fa-)")
GENERATED = ("Kernels", "Notes")  # 重建这两页；Effect 页仅补齐右侧目录，保留手工历史与说明
# 表头文字颜色：主题颜色“红色，个性色 2”（工作簿的 Office 主题 accent2 = C0504D）
HEADER_COLORS = {"tuned_vs_nvcc": Color(theme=5)}
# 插件流水线一列的字体：名称（粗体）、标签、pass（小号等宽灰色）；各 pass 的作用见 Effect of Plugin LLVM passes 表
PIPELINE_FONTS = {"name": InlineFont(rFont=FONT, b=True, sz=11, color="1F3864"),
                  "label": InlineFont(rFont=FONT, b=True, sz=9, color="7F7F7F"),
                  "passes": InlineFont(rFont="Consolas", sz=9, color="595959")}
FAMILY = {"fwd": "forward", "fwd_split": "forward (split-KV)", "bwd": "backward"}
# (表头, 字段, 列宽, 数字格式)；字段 None = 运行时间变化（公式）
COLUMNS = [
    ("Kernel file", "kernel", 36, None),
    ("Setup", "setup", 20, None),
    ("Direction", "family", 18, None),
    ("Result", "result", 16, None),
    ("Suggested best configuration: compiler options (flags added to each compiler)", "flags", 46, None),
    ("Suggested pass plugin pipeline (opt -load-pass-plugin=libFAPasses.so)", "pipeline", 52, None),
    ("Tuned speedup vs baseline (all confirmation shapes)", "speedup", 15, '0.000"x"'),
    ("Tuned speedup on unseen shapes", "unseen", 13, '0.000"x"'),
    ("Runtime change", None, 11, "0.0%"),
    ("nvcc vs LLVM -O3 baseline", "nvcc_vs_base", 13, '0.000"x"'),
    ("Tuned LLVM vs nvcc", "tuned_vs_nvcc", 13, '0.000"x"'),
    ("Tuned LLVM vs nvcc, unseen shapes", "tuned_vs_nvcc_unseen", 13, '0.000"x"'),
    ("", "spacer", 3, None),                       # 空列：把速度比较与编译时间分开
    ("Compile time, baseline (s)", "compile_base", 13, "0.0"),
    ("Compile time, suggested (s)", "compile_new", 13, "0.0"),
    ("Compile time, nvcc (s)", "compile_nvcc", 12, "0.0"),
    ("Kernel error, baseline", "err_base", 13, "0.00E+00"),
    ("Kernel error, suggested", "err_new", 13, "0.00E+00"),
    ("Kernel error, nvcc", "err_nvcc", 13, "0.00E+00"),
    ("Plain PyTorch error, same precision (same case)", "err_pt", 15, "0.00E+00"),
    ("Accuracy", "accuracy", 30, None),
    ("Agent run time, from scratch (min)", "minutes", 12, "0.0"),
    ("Generated result", "generated", 14, None),   # 隐藏：生成时的 Result，用来识别用户手动改过的值
]


def kernel_row(folder, kernel, setup=MAIN_SETUP):
    """一个内核文件在一种设置下的汇总值；没有搜索结果时返回 None。"""
    srch = json.loads((folder / "search.json").read_text()) if (folder / "search.json").exists() else None
    if not srch or srch.get("status") == "skipped" or not srch.get("report"):
        return None
    rec = json.loads((Path(srch["report"]).parent / "recommendation.json").read_text())
    ev = rec["evidence"]
    chosen = ev.get("chosen")
    added = rec.get("flags") or {}  # 每个编译器一行（包括没有添加 flag 的编译器）
    flags = "\n".join(f"{stage}: {' '.join(f for f in added.get(stage) or [] if not PLUGIN_ARG.match(f)) or 'none'}"
                      for stage in STAGES)
    plugin = [f for f in added.get("opt") or [] if PLUGIN_ARG.match(f) and not f.startswith("-load-pass-plugin=")]
    pipeline, pipeline_rich, pipeline_height = pipeline_cell((rec.get("config") or {}).get("opt:pipeline"), plugin)
    runs = json.loads((folder / "runs.json").read_text()) if (folder / "runs.json").exists() else []
    # 排序用的时间：普通运行 = 首次运行；实验 = 实验本身的运行（最后一条，之前的记录是复制来的历史）
    first = (runs[0 if setup == MAIN_SETUP else -1]["start"] if runs else
             time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime((folder / "discover.json").stat().st_mtime)))
    row = {"kernel": kernel.stem, "setup": setup, "first": first, "family": FAMILY.get(kernel.family, kernel.family),
           "result": RESULTS_FINISHED[0] if chosen else RESULTS_FINISHED[1],
           "flags": flags, "pipeline": pipeline, "pipeline_rich": pipeline_rich, "pipeline_height": pipeline_height,
           "compile_base": ev["baseline"]["compile_seconds"],
           "compile_new": chosen["compile_seconds"] if chosen else ev["baseline"]["compile_seconds"],
           "speedup": chosen["gate"]["geomean"] if chosen else None, "unseen": None,
           "err_new": None, "err_base": None, "err_pt": None, "case": None, "accuracy": "-", "minutes": None,
           "nvcc_vs_base": None, "tuned_vs_nvcc": None, "tuned_vs_nvcc_unseen": None, "compile_nvcc": None,
           "err_nvcc": None}
    runs = [r for r in chosen_runs(ev, rec) if "error" not in r] if chosen else []
    if runs:
        project = Project(folder / "search" / "project.yaml")
        seen = search_shapes(project, ev)
        held = [heldout_geomean(r, seen) for r in runs]
        row["unseen"] = sum(held) / len(held) if None not in held else None
        acc = runs[0].get("accuracy") or {}
        cand, base = acc.get("candidate") or {}, acc.get("baseline") or {}
        if cand and base:
            row["err_new"], row["err_base"] = cand["max_output_error"], base["max_output_error"]
            same = all(cand[k] == base[k] for k in cand if k in base)
            growth = project.policy["max_error_growth"]
            row["accuracy"] = (f"passed: {'identical to baseline' if same else f'within {growth:g}x of baseline'} "
                               f"({acc.get('cases', '?')} validation cases)")
        ctx = accuracy_context(folder, kernel, runs[0].get("report"), project.evaluator.get("python"))
        if ctx:
            row["err_pt"] = ctx["pytorch_error"]
            b, sq, sk, h, d = ctx["shape"]
            row["case"] = (f"Worst validation case: {ctx['tensor']}, B,Sq,Sk,H,D = {b},{sq},{sk},{h},{d}, "
                           f"{'causal' if ctx['causal'] else 'non-causal'}, inputs x{ctx['input_scale']:g}. "
                           f"Kernel error {ctx['kernel_error']:.2e}; plain PyTorch fp16 {ctx['pytorch_error']:.2e}; "
                           f"allowed {ctx['limit']:.2e}; largest |value| {ctx['max_value']:.3g}.")
    cmp = folder / "nvcc.json"  # 与 nvcc 的比较（nvcc 阶段）
    if cmp.exists():
        c = json.loads(cmp.read_text())
        acc = (c["nvcc_vs_clang"].get("accuracy") or {}).get("candidate") or {}
        row.update(nvcc_vs_base=c["nvcc_vs_clang"]["geomean"], tuned_vs_nvcc=c["tuned_vs_nvcc"]["geomean"],
                   tuned_vs_nvcc_unseen=c["tuned_vs_nvcc"]["unseen"], compile_nvcc=c["compile_seconds"],
                   err_nvcc=acc.get("max_output_error"))
    timings = folder / "timings.json"
    if timings.exists():
        t = json.loads(timings.read_text())  # 各阶段耗时 + 从更早运行的编译缓存复用的部分（折算的墙钟时间）
        row["minutes"] = (sum(v for v in t.values() if not isinstance(v, dict))
                          + sum((t.get("reused") or {}).values())) / 60
    return row


def accuracy_context(folder, kernel, report, python):
    """误差参照（见 accuracy_context.py）；结果按评测器 JSON 缓存，失败时返回 None。"""
    if not report or not python:
        return None
    cache = folder / "accuracy_context.json"
    if cache.exists():
        data = json.loads(cache.read_text())
        if data.get("source") == str(report) and "atol" in data:
            return data
    script = Path(__file__).resolve().parent / "accuracy_context.py"
    proc = subprocess.run([python, str(script), kernel.stem, str(report)], capture_output=True, text=True)
    if proc.returncode:
        print(f"{kernel.stem}: plain PyTorch error not computed: {proc.stderr.strip().splitlines()[-1:]}")
        return None
    data = json.loads(proc.stdout.strip().splitlines()[-1])
    cache.write_text(json.dumps(data, indent=1) + "\n")
    return data


def pipeline_cell(name, args):
    """插件流水线一列：名称（粗体）与加给 opt 的插件参数（小号等宽灰色；pass 列表用 “, ” 分隔，Excel 在 pass
    之间折行）。返回 (纯文本, 富文本, 行高)；没有插件参数时为 “none (default<O3>)”。"""
    if not args:
        return "none (default<O3>)", None, 0
    shown = []
    for a in args:  # --fa-optimizer-last=function(a,b,c) → --fa-optimizer-last: a, b, c
        option, _, value = a.partition("=")
        inner = re.fullmatch(r"function\((.*)\)", value)
        shown.append(f"{option}: {(inner.group(1) if inner else value).replace(',', ', ')}")
    blocks = [("name", (name or "(unnamed)") + "\n"), ("label", "opt: -load-pass-plugin=libFAPasses.so\n"),
              ("passes", "\n".join(shown))]
    rich = CellRichText(*(TextBlock(PIPELINE_FONTS[k], text) for k, text in blocks))
    # 行高（磅）：名称一行约 15 磅；9 号等宽字每行约 11.5 磅，列宽 52 时约 62 个字符
    height = 15 + 11.5 * (1 + text_lines(blocks[2][1], 62))
    return "".join(text for _, text in blocks), rich, height


def manual_results(path):
    """上一版汇总表中用户手动改过的 Result {(内核文件, 设置): 值}：Result 与隐藏的 Generated result 不同的行。
    文件不存在、无法读取或没有 Generated result 列（旧版本）时为空；没有 Setup 列（旧版本）时设置为 agent-tuned。"""
    try:
        ws = load_workbook(path, read_only=True)["Kernels"]
        rows = ws.iter_rows(values_only=True)
        header = list(next(rows))
        k, r, g = header.index("Kernel file"), header.index("Result"), header.index("Generated result")
        st = header.index("Setup") if "Setup" in header else None
        return {(row[k], row[st] if st is not None else MAIN_SETUP): row[r]
                for row in rows if row and row[k] and row[r] != row[g]}
    except Exception:
        return {}


def pending_rows(results_dir, kernels, done):
    """还没有结果的 FA2 内核文件（放在表的最后，灰色）：前向、split-KV、反向，按头维度与数据类型排序。"""
    order = {"fwd": 0, "fwd_split": 1, "bwd": 2}
    rows = []
    for k in sorted(kernels, key=lambda k: (order.get(k.family, 3), k.head_dim, k.dtype != "fp16")):
        if k.stem in done:
            continue
        started = (results_dir / k.stem / "discover.json").exists()
        rows.append({"kernel": k.stem, "setup": "-", "family": FAMILY.get(k.family, k.family),
                     "result": RESULTS_PENDING[1] if started else RESULTS_PENDING[0], "flags": "-", "pipeline": "-",
                     "generated": RESULTS_PENDING[1] if started else RESULTS_PENDING[0],
                     "case": None, "pending": True, **{key: None for key in
                     ("speedup", "unseen", "compile_base", "compile_new", "err_new", "err_base", "err_pt",
                      "accuracy", "minutes", "nvcc_vs_base", "tuned_vs_nvcc", "tuned_vs_nvcc_unseen",
                      "compile_nvcc", "err_nvcc")}})
    return rows


def text_lines(text, width=40):
    """单元格中折行后的大约行数（列宽 46 时每行约 40 个字符）。"""
    return sum(max(1, -(-len(line) // width)) for line in text.split("\n"))


def base_workbook(path):
    """在上一版汇总表上重新生成 GENERATED 中的工作表：用户自己加的工作表
    保留，位置不变；Effect 页的目录稍后只补齐缺少的项目。返回 (工作簿, 原来的工作表顺序)；文件不存在或无法读取时新建。"""
    try:
        wb = load_workbook(path, rich_text=True)
    except Exception:
        wb = Workbook()
        wb.remove(wb.active)
        return wb, {}
    order = {name: i for i, name in enumerate(wb.sheetnames)}
    for name in GENERATED:
        if name in wb.sheetnames:
            wb.remove(wb[name])
    return wb, order


def write_summary(results_dir, parse_kernel, all_kernels=None):
    # 只列出 agent 调优：普通运行，以及还没有普通运行的内核文件在 results/llvm19-agent-tuned/ 中的结果
    # （之前的默认设置作为实验运行）；其他实验（nvccmath、预算消融）只在 RESULTS.md 中比较
    sources = [(results_dir, MAIN_SETUP), (results_dir / "results" / AGENT_TUNED_EXPERIMENT, AGENT_TUNED_EXPERIMENT)]
    rows = []
    for root, setup in sources:
        for folder in sorted(p for p in root.iterdir() if p.is_dir()) if root.is_dir() else ():
            try:
                kernel = parse_kernel(folder.name)
            except Exception:  # 不是内核文件目录
                continue
            row = None if kernel.stem in {r["kernel"] for r in rows} else kernel_row(folder, kernel, setup)
            if row:
                rows.append(row)
    # 同一内核文件的各设置排在一起：内核文件按最早的运行排序，同一内核文件内按运行的先后顺序
    earliest = {}
    for r in rows:
        earliest[r["kernel"]] = min(earliest.get(r["kernel"], r["first"]), r["first"])
    rows.sort(key=lambda r: (earliest[r["kernel"]], r["kernel"], r["first"]))
    manual = manual_results(results_dir / "kernel_optimization.xlsx")
    for row in rows:  # 有结果的内核：保留用户在下拉列表中改过的结论（例如决定不采用：keep baseline）
        row["generated"] = row["result"]
        if manual.get((row["kernel"], row["setup"])) in RESULTS_FINISHED:
            row["result"] = manual[(row["kernel"], row["setup"])]
    finished = len({r["kernel"] for r in rows})
    if all_kernels:
        rows += pending_rows(results_dir, all_kernels(), {r["kernel"] for r in rows})
    out = results_dir / "kernel_optimization.xlsx"
    wb, order = base_workbook(out)
    ws = wb.create_sheet("Kernels", order.get("Kernels", 0))
    wb.active = ws
    thin = Side(style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for col, (title, key, width, _) in enumerate(COLUMNS, 1):
        ws.column_dimensions[get_column_letter(col)].width = width
        if key == "spacer":  # 空列：无表头、无边框
            continue
        cell = ws.cell(row=1, column=col, value=title)
        cell.font = Font(name=FONT, bold=True, color=HEADER_COLORS.get(key))
        cell.fill = PatternFill("solid", fgColor="D9E1F2")
        cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
        cell.border = border
    ws.row_dimensions[1].height = 62
    speedup = get_column_letter([key for _, key, _, _ in COLUMNS].index("speedup") + 1)
    for i, row in enumerate(rows, 2):
        for col, (_, key, _, fmt) in enumerate(COLUMNS, 1):
            if key == "spacer":
                continue
            if key is None:  # 运行时间变化 = 1/加速比 - 1（公式，随加速比更新）
                value = f'=IF(ISNUMBER({speedup}{i}),1/{speedup}{i}-1,"")'
            else:
                value = row.get(f"{key}_rich") or (row[key] if row[key] is not None else "-")
            cell = ws.cell(row=i, column=col, value=value)
            cell.font = Font(name=FONT, bold=key in ("speedup", "tuned_vs_nvcc"),
                             color="808080" if row.get("pending") else None)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            cell.border = border
            if fmt:
                cell.number_format = fmt
            if key == "err_pt" and row["case"]:
                cell.comment = Comment(row["case"], "optagent summary", width=320, height=110)
        ws.row_dimensions[i].height = (15 if row.get("pending") else
                                       max(45, 15 * (text_lines(row["flags"]) + 1), row["pipeline_height"]))
    ws.freeze_panes = "B2"
    last = len(rows) + 1
    ws.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS) - 1)}{last}"  # 第一行：筛选（不含隐藏列）
    ws.column_dimensions[get_column_letter(len(COLUMNS))].hidden = True
    result_col = get_column_letter([key for _, key, _, _ in COLUMNS].index("result") + 1)
    choice = DataValidation(type="list", formula1='"' + ",".join(RESULTS_FINISHED + RESULTS_PENDING) + '"',
                            allow_blank=False, showDropDown=False)
    choice.error, choice.errorTitle = "Pick a value from the list.", "Result"
    ws.add_data_validation(choice)
    choice.add(f"{result_col}2:{result_col}{last}")
    ws.page_setup.orientation = "landscape"  # 打印：横向，所有列缩放到一页宽
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0

    notes = wb.create_sheet("Notes", order.get("Notes", len(wb.sheetnames)))
    lines = [
        ("Generated", time.strftime("%Y-%m-%d %H:%M") + " by ./optagent summary, from saved results (no "
         "compilation; the plain PyTorch error is computed once per kernel on the GPU)."),
        ("Setup", f"{MAIN_SETUP}: a normal run (./batch.sh or ./optagent run) with the default settings "
         "(discovery.yaml), which use nvcc --use_fast_math numerics (clang -fgpu-flush-denormals-to-zero "
         "-fcuda-approx-transcendentals; approximate division and square root, llc --nvptx-prec-divf32 / "
         "--nvptx-prec-sqrtf32, offered to the search); results in LLVM19_kernel_results/<kernel>/. "
         f"{AGENT_TUNED_EXPERIMENT}: the earlier default settings without these numerics, run as an experiment "
         f"(LLVM19_kernel_results/results/{AGENT_TUNED_EXPERIMENT}/<kernel>/), listed only for kernel files without "
         "a normal run. Other experiments (llvm19-nvccmath, llvm19-agent-tuned-large) are compared in "
         "LLVM19_kernel_results/RESULTS.md. Tuned speedup vs baseline is against LLVM -O3 with the same front-end "
         "flags as the setup. The LLVM 18.1.3 results are archived in llvm18_kernel_results/."),
        ("Source per kernel", "<result folder>/search.json, the recommendation record next to "
         "<result folder>/RECOMMENDATION.md, <result folder>/nvcc.json and <result folder>/timings.json."),
        ("Hardware / toolchain", f"NVIDIA RTX 3090 (sm_86). LLVM {LLVM_VERSION} pipeline: clang (CUDA front end) → opt (LLVM "
         "optimizer) → llc (LLVM NVPTX backend) → NVIDIA ptxas; 'Tuned LLVM' = this pipeline with the suggested flags "
         "for opt, llc and ptxas. nvcc 12.0 uses NVIDIA's own front end/optimizer (cicc) and the same ptxas."),
        ("Suggested best configuration", "Compiler options added to each compiler on top of the baseline commands "
         "(opt -passes=default<O3>; llc -O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80; ptxas -arch=sm_86 -O3), one "
         "line per compiler ('none' = the baseline command). The clang front-end flags of the setup (see Setup) are "
         "the same for the baseline and the suggested build. The pass plugin's arguments are in the next column."),
        ("Suggested pass plugin pipeline", "The pipeline choice the search picked (discovery.yaml pipelines): its "
         "name (bold) and, under 'opt: -load-pass-plugin=libFAPasses.so', its arguments, one per line, with "
         "the pass lists written as 'a, b, c' (in the command: --fa-optimizer-last=function(a,b,c)). They are "
         "added to opt after "
         "-load-pass-plugin=libFAPasses.so (the out-of-tree pass plugin in pass-plugin/, built against LLVM "
         f"{LLVM_VERSION}): --fa-skip skips passes of default<O3>, --fa-pipeline-start / --fa-optimizer-last insert "
         "passes, including the plugin's own fa-* passes, at its start / end. 'none (default<O3>)' = no plugin. "
         "The exact command lines are in RECOMMENDATION.md; what each fa-* pass does is listed on the sheet "
         "'Effect of Plugin LLVM passes' (columns I-J)."),
        ("Compile time", "Full opt + llc + ptxas compile of the kernel file, without cache, in seconds."),
        ("Tuned speedup vs baseline", "Confirmed speedup: geometric mean over all confirmation shapes (causal and "
         "non-causal), median of paired timing rounds, averaged over 2 fresh evaluator processes. >1 = faster."),
        ("Tuned speedup on unseen shapes", "The same, over only the confirmation shapes the search never measured."),
        ("Runtime change", "Formula: 1 / speedup − 1 (negative = faster)."),
        ("nvcc comparison", "nvcc 12.0 with FlashAttention's setup.py flags (-O3 -std=c++17 -U__CUDA_NO_HALF*… "
         "--expt-relaxed-constexpr --expt-extended-lambda --use_fast_math), -arch=sm_86, the same -D macros as the "
         "LLVM build; compiled only, not tuned. Measured with the same evaluator: direct paired timing on the "
         "confirmation shapes with full validation, 2 fresh processes each. 'nvcc vs LLVM -O3 baseline' > 1 = nvcc "
         "faster than the untuned LLVM pipeline; 'Tuned LLVM vs nvcc' > 1 = the tuned LLVM build is faster than nvcc."),
        ("Kernel error", "Largest absolute difference from an FP32 reference over all validation cases "
         "(forward: output; backward: dq, dk, dv), for the suggested and the baseline build. The worst case is a "
         "stress test with inputs scaled x3 (large attention logits), where values reach about 4 (forward) to 13 "
         "(backward); fp16 itself can only represent such values in steps of 0.004 to 0.008."),
        ("Plain PyTorch error", "For the same worst case and tensor: the error of a plain PyTorch attention "
         "computed at the kernel's precision (fp16 or bf16, no FP32 upcast) against the same FP32 reference; recomputed once on the GPU and cached "
         "in <result folder>/accuracy_context.json. The cell comment gives the case, the allowed error and "
         "the largest value."),
        ("Accuracy checks", "Per case (FlashAttention's own test rules): kernel error ≤ 2 x plain PyTorch error "
         "+ 1e-5, or + 1e-3 for backward gradients with inputs scaled x3 (as in test_flash_attn_bwd_overflow); any "
         "failing case rejects the configuration. Tuning gate: suggested kernel error ≤ 2 x baseline "
         "kernel error."),
        ("Result", "use suggested / keep baseline (kernel files with results; generated, and a value you pick "
         "from the dropdown is kept when the sheet is rebuilt) · not run yet / started (not finished). "
         "The header row has filters."),
        ("Row order", "Kernel files in the order the agent was first run on them (runs.json in each result "
         "folder); the setups of one kernel file are next to each other, in the order they were run. Below them, in gray: "
         "the FA2 kernel files without a result yet (forward, split-KV, backward; by head dimension, fp16 before bf16). "
         "./optagent summary moves a file up when its run finishes."),
        ("Agent run time", "Estimated time of the whole process run from scratch: wall time of discover + screen + "
         "rank + search + nvcc (timings.json), plus the compiles a phase took from the compile cache of earlier runs "
         "(their original compile time divided by the phase's parallel compiles, \"reused\" in timings.json; "
         "screening at most its time budget). Without this, a rerun would look faster because its screening takes "
         "seconds."),
        ("Other sheets", "Custom sheets and historical results are preserved. The Effect sheet receives missing "
         "pass/pipeline catalog entries from discovery.yaml and a marked latest-result note; existing manual descriptions are kept."),
    ]
    for r, (k, v) in enumerate(lines, 1):
        notes.cell(row=r, column=1, value=k).font = Font(name=FONT, bold=True)
        cell = notes.cell(row=r, column=2, value=v)
        cell.font = Font(name=FONT)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        notes.cell(row=r, column=1).alignment = Alignment(vertical="top")
    notes.column_dimensions["A"].width = 28
    notes.column_dimensions["B"].width = 100
    choices = yaml.safe_load((Path(__file__).resolve().parent / "discovery.yaml").read_text()).get("pipelines", {}).get("choices", {})
    latest = next((r for r in rows if r["kernel"] == "flash_bwd_hdim256_fp16_sm80" and not r.get("pending")), None)
    sync_effect_catalog(wb, choices, latest)
    wb.save(out)
    return out, finished, sum(1 for r in rows if r.get("pending"))
