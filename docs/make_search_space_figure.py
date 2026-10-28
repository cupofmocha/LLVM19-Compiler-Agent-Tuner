#!/usr/bin/env python3
"""生成 README 中的“搜索空间如何缩小”图（docs/search-space-reduction.png）。
数字来自 flash_fwd_hdim64_fp16_sm80 的运行；规则或数字变化时修改下面的表格内容并重新运行本脚本。"""
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

OUT = Path(__file__).resolve().parent / "search-space-reduction.png"
PHASES = {"Discover": "#4C78A8", "Screen": "#E07B24", "Rank": "#3F8F3A", "Search": "#8E5B9E"}

FUNNEL = [  # (阶段, 步骤, 保留下来的, 每个候选的成本)
    ("Discover", "Options listed by the compilers (--help-hidden)", "opt 2,885 · llc 2,363", "free"),
    ("Discover", "Options with an on/off, numeric or choice value", "opt 2,209 · llc 2,183 · ptxas 6 (hand list)", "free"),
    ("Discover", "Match the include patterns, survive the exclusions", "opt 112 · llc 48 · ptxas 6", "free"),
    ("Discover", "Options with usable candidate values", "opt 108 · llc 42 · ptxas 6 options", "free"),
    ("Discover", "Candidate values generated", "319 values (opt 229 · llc 81 · ptxas 9)", "free"),
    ("Screen", "Compiled within the 30-min budget (cheap stages first)", "319 of 319 values in 13.9 min", "1 compile"),
    ("Screen", "Values that change the final binary", "34 (opt 24 · llc 4 · ptxas 6); 284 no effect; 1 unsafe",
     "1 compile"),
    ("Rank", "Correct; ≥ 0.99× alone or on top of the best flag; best 8", "8 options (22 qualified; 3 values gave "
     "wrong results)", "~5 s GPU (+ compile)"),
    ("Search", "Combinations of all safe values of the 8 options", "9,216 possible · 24 measured", "compile + GPU"),
    ("Search", "Confirmed recommendation", "4 flags · 1.387× (held-out shapes 1.404×)", "2 fresh runs"),
]

RULES = [  # (#, 阶段, 规则, 原因, fwd hdim64 上的效果, 风险)
    ("1", "Discover", "Read options from the installed compilers (help text + defaults); ptxas from a hand list",
     "Authoritative and version-matched; works for any LLVM-based compiler", "5,254 options read",
     "ptxas prints no defaults, so it needs the hand list"),
    ("2", "Discover", "Keep on/off, numeric and choice options only",
     "String, file and regex options have no values to step through", "opt 2,885 → 2,209 · llc 2,363 → 2,183", "—"),
    ("3", "Discover", "Include option families by priority: inlining, SLP vectorizer, unrolling, loop passes, LICM; "
     "NVPTX, scheduling, register allocation",
     "They drive code size, register pressure and memory access", "opt → 112 · llc → 48 (with rows 4–6)",
     "Unlisted families are never tried"),
    ("4", "Discover", "Exclude other targets (AMDGPU, x86, ARM, …)", "They cannot affect NVPTX code", "part of row 3", "—"),
    ("5", "Discover", "Exclude debug, printing, profiling and LTO options",
     "No effect on generated code, or they need extra inputs", "part of row 3",
     "A rare performance option with such a name is missed"),
    ("6", "Discover", "Exclude options that change numerics or the ABI",
     "Goal: same results, faster. Finite tests cannot prove numerics unchanged",
     "e.g. --nvptx-prec-divf32, --nvptx-fma-level, --nvptx-short-ptr", "Gains from relaxed numerics are not explored"),
    ("7", "Discover", "Values: flip on/off; numbers at ¼×, 4×, 16× the default; up to 3 other choices",
     "Three points span 2+ orders of magnitude; 16× reaches the known --inlinehint-threshold gain (~5,000)",
     "319 values", "A default of 0 may mean “use the heuristic”, so values can land on the wrong side"),
    ("8", "Screen", "Time budget (default 30 min): llc/ptxas first, then opt by include priority; start a compile "
     "only if it can finish in time",
     "One opt compile costs 39 s (fwd hdim64) to ~250 s (bwd hdim64), so a fixed option count suits no file",
     "All 319 values in 13.9 min (the old 40/20 cap missed the SLP options in the result)",
     "Low-priority options can go unscreened; raise --screen-minutes (done compiles are cached)"),
    ("9", "Screen", "Compile each value alone; keep it if the cubin changes; failure or timeout (≥ 3× the "
     "baseline stage) = unsafe",
     "Same binary ⇒ same speed and results, so no GPU time needed. Grouping values hid --inlinehint-threshold",
     "319 → 34 · 1 unsafe (timeout)", "Options that matter only together with others are dropped"),
    ("10", "Rank", "Round 1: each value alone. Round 2: every safe value of those options on top of the best "
     "round-1 flag. Drop wrong results; keep options ≥ 0.99× in either round, at most 8",
     "Cheap estimate of each option's effect; options inert at the default build can matter once the best flag "
     "changed the code",
     "34 + 39 values → 22 options qualify → 8; found --inline-instr-cost=1 (1.000× alone, 1.035× on best)",
     "Interactions with weaker options are not tested"),
    ("11", "Search", "Search every safe value of the selected options, not only those that changed the binary alone",
     "A value can matter only in combination", "9,216 combinations (earlier run: 1.198× → 1.220×)", "—"),
    ("12", "Search", "TPE over opt options; grid over llc/ptxas for the 2 best; wrong results = constraints",
     "opt costs ~16× more than llc + ptxas; TPE learns to avoid unsafe regions", "24 of 9,216 measured (warm start from ranking's best pair)",
     "A better combination may stay untried at this budget"),
    ("13", "Search", "Drop flags worth < 0.5%; confirm on held-out shapes with accuracy and kernel-coverage checks",
     "Search scores are noisy and can overfit the search shapes", "5 → 4 flags · 1.387× confirmed",
     "Screening-grade evidence: fixed shapes, one GPU"),
]

FONT, LINE, PAD = 10, 0.185, 0.09          # 字号、行高与单元格内边距（英寸）
CHAR = 0.074                               # 每个字符的近似宽度（英寸）
LEFT, WIDTH = 0.3, 15.3


def wrap(text, width_in):
    # 不在连字符处断行，避免把 --inlinehint-threshold 之类的选项名拆成两行
    return textwrap.wrap(text, max(4, int((width_in - 2 * PAD) / CHAR)), break_on_hyphens=False) or [""]


def layout(columns, rows):
    """每行换行后的文本与行高。columns: [(标题, 宽度)]。"""
    out = []
    for row in rows:
        cells = [wrap(str(c), w) for c, (_, w) in zip(row, columns)]
        out.append((cells, max(map(len, cells)) * LINE + 2 * PAD))
    return out


def draw_table(ax, top, title, columns, rows, phase_col):
    ax.text(LEFT, top, title, fontsize=13, fontweight="bold", va="top", color="#1f2430")
    y = top - 0.38
    header_h = LINE + 2 * PAD
    x = LEFT
    for name, w in columns:
        ax.add_patch(Rectangle((x, y - header_h), w, header_h, color="#2f3b52"))
        ax.text(x + PAD, y - PAD, name, fontsize=FONT, color="white", fontweight="bold", va="top")
        x += w
    y -= header_h
    for i, (cells, h) in enumerate(layout(columns, rows)):
        ax.add_patch(Rectangle((LEFT, y - h), sum(w for _, w in columns), h,
                               color="#f3f5f8" if i % 2 else "white", zorder=0))
        x = LEFT
        for j, ((_, w), lines) in enumerate(zip(columns, cells)):
            if j == phase_col:
                color = PHASES[lines[0]]
                ax.add_patch(FancyBboxPatch((x + PAD, y - PAD - LINE * 1.05), w - 2 * PAD, LINE * 1.05,
                                            boxstyle="round,pad=0,rounding_size=0.06", color=color))
                ax.text(x + w / 2, y - PAD - LINE * 0.52, lines[0], fontsize=FONT - 1, color="white",
                        fontweight="bold", ha="center", va="center")
            else:
                ax.text(x + PAD, y - PAD, "\n".join(lines), fontsize=FONT, va="top", color="#1f2430",
                        linespacing=1.32)
            x += w
        ax.plot([LEFT, LEFT + WIDTH], [y - h, y - h], color="#d5dae3", lw=0.6)
        y -= h
    return y


def main():
    funnel_cols = [("Phase", 1.0), ("Step", 5.4), ("What remains after the step", 6.3), ("Cost per candidate", 2.6)]
    rule_cols = [("#", 0.4), ("Phase", 1.0), ("Rule", 3.7), ("Why", 4.0), ("Effect on fwd hdim64", 3.0),
                 ("Risk / mitigation", 3.2)]
    funnel_rows = [(p, s, k, c) for p, s, k, c in FUNNEL]
    height = (1.2 + 0.38 + LINE + 2 * PAD + sum(h for _, h in layout(funnel_cols, funnel_rows))
              + 0.6 + 0.38 + LINE + 2 * PAD + sum(h for _, h in layout(rule_cols, RULES)) + 0.5)
    fig = plt.figure(figsize=(LEFT * 2 + WIDTH, height), dpi=150)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, LEFT * 2 + WIDTH)
    ax.set_ylim(0, height)
    ax.axis("off")
    fig.patch.set_facecolor("white")
    top = height - 0.3
    ax.text(LEFT, top, "How fa-option-agent reduces the compiler-option search space", fontsize=17,
            fontweight="bold", va="top", color="#1f2430")
    ax.text(LEFT, top - 0.42, "Numbers from the flash_fwd_hdim64_fp16_sm80 run (RTX 3090). Each phase is more "
            "expensive per candidate but sees far fewer candidates.", fontsize=11, va="top", color="#4a5263")
    y = draw_table(ax, top - 0.95, "The funnel", funnel_cols, funnel_rows, phase_col=0)
    draw_table(ax, y - 0.45, "Rules and reasoning", rule_cols, RULES, phase_col=1)
    fig.savefig(OUT, facecolor="white")
    print(OUT)


if __name__ == "__main__":
    main()
