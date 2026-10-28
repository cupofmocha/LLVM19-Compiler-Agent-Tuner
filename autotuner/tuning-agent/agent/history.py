"""导入 compiler-options/runs 中已有的 Optuna 实验（只读）作为知识库先验。

历史测量只用于引导搜索（热启动、TPE 先验、已知不正确区域），从不作为推荐证据：
推荐必须经过当前评测器的新鲜确认。
"""
from __future__ import annotations

import json
from pathlib import Path

# 旧实验中这些参数只有在等于默认值时才能映射到当前搜索空间。
FIXED_DEFAULTS = {"llc_O": 3, "ptxas_O": 3}


def map_params(project, params):
    config, representable = {}, True
    for key, value in params.items():
        if key in FIXED_DEFAULTS:
            representable &= value == FIXED_DEFAULTS[key]
            continue
        if key == "max_registers" and value == 0:
            value = None  # 旧脚本中 0 表示不设上限
        if key not in project.knobs or value not in project.knobs[key].values:
            representable = False
        config[key] = value
    return config, representable


def trial_status(row, run_dir):
    status = row.get("status")
    if status == "passed":
        return "passed"
    if status == "duplicate_binary":
        return "duplicate"
    if status == "failed":
        report = run_dir / f"trial-{row['number']:03d}" / "evaluation.json"
        try:
            data = json.loads(report.read_text())
            if data.get("status") == "failed":
                return "infeasible" if data.get("error_type") == "AssertionError" else "failed"
        except Exception:
            pass
    return "failed"


def import_runs(project, kb, runs_dir):
    counts = {"runs": 0, "trials": 0, "representable": 0, "skipped_runs": []}
    for summary_path in sorted(Path(runs_dir).glob("*/summary.json")):
        run_dir = summary_path.parent
        s = json.loads(summary_path.read_text())
        if s.get("status") != "completed" or s.get("mode") == "compile-screen":
            counts["skipped_runs"].append(run_dir.name)
            continue
        stage = s.get("input_stage") or ("optimized" if (run_dir / "input.opt.bc").exists() else "raw")
        if stage == "raw" and s.get("pipeline") not in (None, "default<O3>"):
            counts["skipped_runs"].append(run_dir.name)
            continue
        versions = {k: v for k, v in (s.get("tool_versions") or {}).items()}
        toolchain_fp = project.toolchain_fingerprint(versions) if set(versions) == set(project.toolchain) else None
        counts["runs"] += 1
        # 旧实验的内核名映射到当前项目的目标名（project 的 history_kernels）
        kernel = s.get("kernel", "fwd64-fp16")
        kernel = project.history_kernels.get(kernel, kernel)
        for row in s.get("trials", []):
            config, representable = map_params(project, row.get("params", {}))
            kb.add_history({
                "run": run_dir.name, "trial": f"trial-{row['number']:03d}",
                "kernel": kernel, "input_stage": stage,
                "input_sha": s.get("input_sha256"), "toolchain_fp": toolchain_fp,
                "profile": s.get("workload_profile", "default"), "config": config,
                "representable": int(representable), "status": trial_status(row, run_dir),
                "geomean": row.get("geomean_speedup"), "per_workload": row.get("per_workload_speedups"),
                "cubin_sha": row.get("cubin_sha256"), "evaluator_sha": s.get("evaluator_sha256"),
            })
            counts["trials"] += 1
            counts["representable"] += int(representable)
    return counts
