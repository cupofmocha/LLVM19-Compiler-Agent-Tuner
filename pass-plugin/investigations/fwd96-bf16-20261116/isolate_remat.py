"""Separate generic DCE from the actual rematerialization transformation."""
from pathlib import Path
import json
import re
import shutil
import time
import remat as m
import run as r


def main():
    controls = r.prepare()
    m.PLUGIN = m.HERE / "build/libFAPasses-isolated.so"
    shutil.copy2(r.ROOT / "pass-plugin/libFAPasses.so", m.PLUGIN)
    shutil.copy2(r.ROOT / "pass-plugin/FAPasses.cpp", m.HERE / "FAPasses-isolated.cpp.txt")
    cleanup = m.compile_one("dce-only", [], passes="function(dce)")
    cleanup["evaluation"] = m.evaluate("dce-only-vs-tuned", cleanup["cubin"], controls["artifacts"]["tuned"]["path"], 100, 51)
    pure = m.compile_one("pure-remat", ["--fa-offset-remat-max-chain=8", "--fa-offset-remat-axis=y",
                                       "--fa-offset-remat-fields=32,40"], passes="function(fa-offset-remat)")
    pure["plugin"] = str(m.PLUGIN)
    pure["confirmations"] = []
    for i in (1, 2, 3):
        for label in (["tuned", "nvcc"] if i % 2 else ["nvcc", "tuned"]):
            result = m.evaluate(f"pure-remat-vs-{label}-{i}", pure["cubin"],
                controls["artifacts"][label]["path"], launches=100, rounds=51)
            pure["confirmations"].append({"baseline": label, **result})
            r.save(m.HERE / "isolated.json", {"cleanup": cleanup, "pure": pure})
    # Reproduce the entire pipeline, with no extra generic cleanup.
    raw = r.ROOT / "LLVM19_kernel_results" / r.KERNEL / "search/cas/c5/c500abbefea1a3de2908e5accc307b4604a518cf972541d217ee64c8e5b040f2"
    flags = list(controls["saved_flags"]["opt"])
    flags[0] = f"-load-pass-plugin={m.PLUGIN}"
    folder = m.HERE / "build/pure-raw-reproduction"
    start = time.monotonic()
    m.command([m.BIN / "opt", "-passes=default<O3>,function(fa-offset-remat),verify", raw,
        "-o", folder / "opt.bc", *flags, f"--fa-offset-remat-function={m.FILTER}", *pure["extra"]],
        "build/pure-raw-reproduction/opt")
    m.command([m.BIN / "llc", "-O3", "-march=nvptx64", "-mcpu=sm_86", "-mattr=+ptx80",
        "--nvptx-prec-divf32=0", folder / "opt.bc", "-o", folder / "k.ptx"], "build/pure-raw-reproduction/llc")
    m.command(["ptxas", "-arch=sm_86", "-O3", "-v", folder / "k.ptx", "-o", folder / "k.cubin"],
        "build/pure-raw-reproduction/ptxas")
    pure["full_compile_seconds"] = time.monotonic() - start
    assert r.sha(folder / "k.cubin") == pure["sha256"], "Pure-pass raw reproduction mismatch"
    # A fresh exact rebuild also checks determinism in a separate opt/llc process.
    r.log(f"Pure candidate reproduced from raw IR in {pure['full_compile_seconds']:.2f}s")
    folder = m.HERE / "profiles/pure-remat"
    so = r.build.extension(r.parse(r.KERNEL), Path(pure["cubin"]), "fa_cand")
    work = [r.PY, r.__file__, "worker-warm", "8,256,256,8", "0", so]
    cmd = ["ncu", "--cache-control", "none", "--clock-control", "none", "--kernel-name", "regex:flash_fwd_kernel",
           "--launch-skip", "4", "--launch-count", "3"]
    for section in ["LaunchStats", "Occupancy", "SpeedOfLight", "MemoryWorkloadAnalysis", "WarpStateStats", "SourceCounters"]:
        cmd += ["--section", section]
    cmd += ["--sampling-interval", "0", "--import-source", "no", "-f", "-o", folder / "main", *work]
    m.command(cmd, "profiles/pure-remat/collect", gpu=True, env=r.build.runtime_env())
    for page, extra in [("raw", []), ("source", ["--print-source", "sass"])]:
        text, _ = m.command(["ncu", "--import", folder / "main.ncu-rep", "--page", page, "--csv", *extra],
                            f"profiles/pure-remat/export-{page}")
        (folder / f"{page}.csv").write_text(text)
    unchanged = {p: r.sha(p) == expected for p, expected in controls["protected"].items()}
    assert all(unchanged.values()), unchanged
    r.save(m.HERE / "isolated.json", {"status": "completed", "cleanup": cleanup, "pure": pure,
        "raw_reproduced": True, "protected_unchanged": unchanged, "plugin_sha256": r.sha(m.PLUGIN)})
    r.log("Isolated rematerialization experiment completed")


if __name__ == "__main__":
    main()
