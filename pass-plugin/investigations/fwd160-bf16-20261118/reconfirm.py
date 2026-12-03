"""Reconfirm the saved D160 BF16 finalists, then refresh NVCC and workbook results.

No discovery, screening, search, refinement or ablation is repeated. GPU availability
is checked once at startup and inherited by all evaluator children.
"""
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import json
import os
import shutil
import sqlite3
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
import optagent as app
from gpu_guard import STARTUP_ENV, startup_check
from agent.pipeline import summarize_resources
from agent.report import write_recommendation
from agent.spec import Project, sha256_file
from agent.store import KB
from agent.tuner import Tuner, choose

KERNEL = "flash_fwd_hdim160_bf16_sm80"


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, default=str) + "\n")


def main():
    started = time.monotonic()
    stamp = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d-%H%M%S")
    folder = app.RESULTS / KERNEL / "reconfirm" / stamp
    folder.mkdir(parents=True, exist_ok=False)
    (HERE / "LATEST").write_text(str(folder) + "\n")
    status = {"status": "starting", "kernel": KERNEL, "run": stamp, "gpu_mode": "startup-only"}
    save(folder / "SUMMARY.json", status)
    try:
        os.environ.pop(STARTUP_ENV, None)
        startup = startup_check(0, folder / "gpu-startup.json", notify=app.log)
        status.update(status="running", startup=startup)
        save(folder / "SUMMARY.json", status)
        cfg = app.yaml.safe_load((ROOT / "discovery.yaml").read_text())
        run = app.Run(cfg, app.fa_kernels.parse(KERNEL))
        search = run.load("search")
        rec_path = Path(search["report"]).parent / "recommendation.json"
        original = json.loads(rec_path.read_text())
        project = Project(run.dir / "search/project.yaml")
        assert original["evaluator_fp"] == project.evaluator_fingerprint(), "Evaluator changed"
        assert original["toolchain_fp"] == project.toolchain_fingerprint(), "Toolchain changed"
        protected = [run.dir / name for name in ["discover.json", "screen.json", "rank.json"]]
        status["protected_sha256"] = {str(p): sha256_file(p) for p in protected}
        # 原报告和 Excel 保留快照；失败的原始 evaluator JSON 不移动、不覆盖。
        for path in [run.dir / name for name in ["search.json", "nvcc.json", "RECOMMENDATION.md", "DISCOVERY.md", "timings.json", "runs.json"]] + [rec_path, rec_path.with_name("RECOMMENDATION.md"), app.RESULTS / "kernel_optimization.xlsx"]:
            if path.exists():
                target = folder / "before" / path.relative_to(ROOT)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)
        with sqlite3.connect(folder / "before/search-knowledge.sqlite3") as backup:
            with sqlite3.connect(project.state / "knowledge.sqlite3") as source:
                source.backup(backup)
        kb = KB(project.state)
        tuner = Tuner(project, kb, original["fingerprint"], workers=1)
        tuner.dir = folder / "runs"
        tuner.dir.mkdir()
        # 先确认所有产物都命中缓存且哈希与原记录一致，再执行任何计时。
        targets = [(project.default_config(), original["baseline_cubin_sha"])]
        targets += [(row["config"], row["cubin_sha"]) for row in original["evidence"]["confirmed"]]
        status["cached_builds"] = []
        for config, expected in targets:
            build = tuner.cache.build(tuner.input_path, tuner.input_sha, project.normalize(config), tuner.toolchain_fp)
            assert build.sha == expected
            assert build.spent_seconds == 0, "Expected a cached build"
            status["cached_builds"].append({"config": project.non_default(config), "sha256": build.sha,
                                           "path": build.artifact, "compile_seconds_spent": build.spent_seconds})
        save(folder / "SUMMARY.json", status)
        app.log(f"Reconfirmation directory: {folder}; all four builds are cached")
        with app.gpu_turn("search"):
            tuner.prepare()
            assert tuner.baseline["cubin_sha"] == original["baseline_cubin_sha"]
            confirmed = []
            for index, old in enumerate(original["evidence"]["confirmed"]):
                fresh = tuner.confirm(project.normalize(old["config"]), f"retest-c{index}")
                confirmed.append(fresh)
                status["confirmed"] = [{"config": project.non_default(c["config"]), "cubin_sha": c["build"].sha,
                                        "gate": c["gate"], "runs": c["runs"]} for c in confirmed]
                save(folder / "SUMMARY.json", status)
        # 资源不足等基础设施错误不再被覆盖写成一次“无收益”的新结论。
        errors = [r for c in confirmed for r in c["runs"] if "error" in r]
        if errors:
            raise RuntimeError(f"Fresh confirmations have {len(errors)} failed measurements; original recommendation preserved")
        passing = [c for c in confirmed if c["gate"]["passed"]]
        chosen = choose(project, passing) if passing else None
        rec = deepcopy(original)
        evidence = rec["evidence"]
        evidence["confirmed"] = status["confirmed"]
        evidence["baseline"]["selfcheck"] = tuner.baseline["selfcheck"]
        evidence["search_shapes"] = [list(s) for s in tuner.baseline["search_shapes"]]
        evidence.setdefault("notes", {})["reconfirmation"] = {"run": str(folder), "source": str(rec_path),
            "startup_only": True, "fresh_gpu_evaluations": tuner.stats["gpu_evaluations"],
            "historical_search_and_ablation_retained": True}
        if chosen:
            build = chosen["build"]
            rec.update(status="validated", config=chosen["config"], flags=project.flags_by_stage(chosen["config"]),
                       cubin_sha=build.sha,
                       stage_rules=[{k: s[k] for k in ("stage", "input_sha", "output_sha", "flags")} for s in build.stages])
            evidence["chosen"] = {"gate": chosen["gate"], "resources": summarize_resources(build.resources),
                                  "compile_seconds": build.full_seconds}
        else:
            evidence.pop("chosen", None)
            rec.update(status="no_gain", config=project.default_config(), flags={},
                       cubin_sha=original["baseline_cubin_sha"], stage_rules=[])
        rec["report"] = str(write_recommendation(project, rec, chosen["build"] if chosen else None))
        kb.put_recommendation(rec)
        kb.set_target(tuner.fp, status="done", note=None)
        shutil.copy2(rec["report"], run.dir / "RECOMMENDATION.md")
        run.save("search", {"status": rec["status"], "speedup": chosen["gate"]["geomean"] if chosen else None,
                            "flags": rec["flags"], "report": rec["report"]})
        status.update(recommendation_status=rec["status"], chosen=evidence.get("chosen"), config=project.non_default(rec["config"]))
        save(folder / "SUMMARY.json", status)
        # NVCC 和 LLVM 默认 cubin 也由既有缓存取得；沿用正常流程的直接配对比较。
        with app.gpu_turn("nvcc"):
            run.nvcc()
        status["nvcc"] = run.load("nvcc")
        for label in ["nvcc_vs_clang", "tuned_vs_nvcc"]:
            if status["nvcc"][label]["errors"]:
                raise RuntimeError(f"Fresh {label} comparison failed: {status['nvcc'][label]['errors']}")
        run.record_time("reconfirm", time.monotonic() - started)
        run.record_run()
        run.record_run(end=True)
        app.summarize()
        assert all(sha256_file(p) == digest for p, digest in status["protected_sha256"].items())
        status.update(status="completed", elapsed_seconds=time.monotonic() - started,
                      discovery_screen_rank_unchanged=True)
        save(folder / "SUMMARY.json", status)
        lines = [f"# {KERNEL}: fresh confirmation", "", "Run status: **completed**.", "",
                 "优化实验结果", "", f"Recommendation: **{rec['status']}**.", "",
                 "GPU0 was checked once at startup. Three saved finalists were confirmed in two fresh processes each; "
                 "the existing gates and numerical tolerances were retained. All four LLVM builds came from the compile cache.", "",
                 "|Candidate|Vs LLVM baseline|Worst workload|Gate|", "|---|---:|---:|---|"]
        for index, row in enumerate(status["confirmed"]):
            g = row["gate"]
            lines.append(f"|c{index}|{g['geomean']:.6f}x|{g['worst_workload']:.6f}x|{'Pass' if g['passed'] else '; '.join(g['reasons'])}|")
        lines += ["", f"NVCC / default LLVM: **{status['nvcc']['nvcc_vs_clang']['geomean']:.6f}x**.", "",
                  f"Selected LLVM / NVCC: **{status['nvcc']['tuned_vs_nvcc']['geomean']:.6f}x**; "
                  f"unseen shapes **{status['nvcc']['tuned_vs_nvcc']['unseen']:.6f}x**.", "",
                  "Search-stage scores and ablation remain historical evidence; only confirmation and NVCC measurements were repeated. "
                  "The original failed reports and workbook are snapshotted under `before/`. "
                  "The current recommendation and workbook have been refreshed.", "",
                  "See [SUMMARY.json](SUMMARY.json), [startup check](gpu-startup.json), and fresh evaluator reports under `runs/evals/`.", ""]
        (folder / "RESULTS.md").write_text("\n".join(lines))
        app.log(f"Completed: {folder / 'RESULTS.md'}")
    except Exception as exc:
        status.update(status="failed", error=str(exc), elapsed_seconds=time.monotonic() - started)
        save(folder / "SUMMARY.json", status)
        raise


if __name__ == "__main__":
    main()
