"""LLVM19_kernel_results/RESULTS.md：每个内核在标准配置与各实验配置下的结果对比（重点：调优后的 LLVM vs nvcc）。
包括 LLVM 18.1.3 时的实验（存档在 llvm18_kernel_results/experiments/）与 LLVM 19.1.3 的实验（results/）。"""
import json
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
ARCHIVE = HERE.parent / "llvm18_kernel_results" / "experiments"  # LLVM 18.1.3 时的实验（结果与配置在同一目录）


def load(folder):
    def read(name):
        path = folder / name
        return json.loads(path.read_text()) if path.exists() else None
    srch, cmp = read("search.json") or {}, read("nvcc.json") or {}
    vs = cmp.get("tuned_vs_nvcc") or {}
    acc = (vs.get("accuracy") or {}).get("candidate") or {}
    flags = "; ".join(f"{stage} {' '.join(f)}" for stage, f in (srch.get("flags") or {}).items() if f)
    project = folder / "search" / "project.yaml"  # 这次运行用的 LLVM（opt 的路径里有版本）
    opt = str(((yaml.safe_load(project.read_text()) or {}).get("toolchain") or {}).get("opt", "")) if project.exists() else ""
    llvm = "19.1.3" if "19.1.3" in opt else "18.1.3" if "llvm-18" in opt else "-"
    return {"llvm": llvm, "speedup": srch.get("speedup"), "vs_nvcc": vs.get("geomean"), "unseen": vs.get("unseen"),
            "error": acc.get("max_output_error"), "flags": flags or "none", "status": srch.get("status", "-")}


def x(v):
    return f"{v:.4f}x" if isinstance(v, (int, float)) else "-"


def main():
    exps = []  # (结果目录, 配置目录, 实验名)：先 LLVM 18 的存档，再 LLVM 19；每组中 standard 在前
    for root, cfg_dir in ((ARCHIVE, ARCHIVE), (RESULTS, HERE)):
        if root.exists():
            names = sorted(p.name for p in root.iterdir() if p.is_dir() and p.name != "probe")
            exps += [(root, cfg_dir, e) for e in sorted(names, key=lambda n: n != "standard")]
    kernels = sorted({k.name for root, _, e in exps for k in (root / e).iterdir() if k.is_dir()})
    lines = ["# Experiments: can the tuned LLVM build surpass nvcc?", "",
             "`Tuned LLVM vs nvcc` > 1 means the tuned LLVM build is faster than nvcc (FlashAttention's setup.py "
             "flags); measured head to head with full validation, 2 fresh processes, confirmation shapes. "
             "`Speedup` is relative to that experiment's own LLVM -O3 baseline (same front-end flags).", ""]
    lines.append("- `standard`: the default settings (`discovery.yaml`), no extra front-end flags")
    for _, cfg_dir, e in exps:
        config = cfg_dir / f"{e}.yaml"
        if e != "standard":
            lines.append(f"- `{e}`: config `{config.relative_to(HERE.parent)}`" if config.exists() else f"- `{e}`")
    lines += ["", "| Kernel | Experiment | LLVM | Speedup | **Tuned LLVM vs nvcc** | Unseen shapes | Max error | Flags |",
              "|---|---|---|---|---|---|---|---|"]
    for k in kernels:
        for root, _, e in exps:
            folder = root / e / k
            if not folder.exists():
                continue
            r = load(folder)
            err = f"{r['error']:.2e}" if r["error"] else "-"
            lines.append(f"| {k.replace('flash_', '').replace('_sm80', '')} | {e} | {r['llvm']} | {x(r['speedup'])} | "
                         f"**{x(r['vs_nvcc'])}** | {x(r['unseen'])} | {err} | {r['flags']} |")
    (HERE / "RESULTS.md").write_text("\n".join(lines) + "\n")
    print(HERE / "RESULTS.md")


if __name__ == "__main__":
    main()
