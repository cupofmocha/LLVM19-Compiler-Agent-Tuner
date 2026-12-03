"""Fresh longer-graph confirmations, raw-IR reproduction and dynamic spill proof."""
import json
import shutil
import remat as m
import run as r


def main():
    controls = r.prepare()
    m.PLUGIN = m.HERE / "build/libFAPasses-final.so"
    shutil.copy2(r.ROOT / "pass-plugin/libFAPasses.so", m.PLUGIN)
    shutil.copy2(r.ROOT / "pass-plugin/FAPasses.cpp", m.HERE / "FAPasses-final.cpp.txt")
    configs = [
        ("final-narrow", ["--fa-offset-remat-axis=y", "--fa-offset-remat-fields=32,40"]),
        ("final-broad", []),
    ]
    rows = []
    for name, opts in configs:
        extra = ["--fa-offset-remat-max-chain=8", *opts]
        row = m.compile_one(name, extra)
        row["plugin"] = str(m.PLUGIN)
        row["confirmations"] = []
        for i in (1, 2, 3):
            for label in (["tuned", "nvcc"] if i % 2 else ["nvcc", "tuned"]):
                result = m.evaluate(f"{name}-vs-{label}-{i}", row["cubin"],
                    controls["artifacts"][label]["path"], launches=100, rounds=51)
                row["confirmations"].append({"baseline": label, **result})
        rows.append(row)
        r.save(m.HERE / "confirm.json", rows)
    # Rebuild the narrow transformation directly from the saved original raw IR.
    narrow = rows[0]
    raw = r.ROOT / "LLVM19_kernel_results" / r.KERNEL / "search/cas/c5/c500abbefea1a3de2908e5accc307b4604a518cf972541d217ee64c8e5b040f2"
    flags = list(controls["saved_flags"]["opt"])
    flags[0] = f"-load-pass-plugin={m.PLUGIN}"
    folder = m.HERE / "build/raw-reproduction"
    m.command([m.BIN / "opt", "-passes=default<O3>,function(fa-offset-remat,dce),verify", raw,
        "-o", folder / "opt.bc", *flags, f"--fa-offset-remat-function={m.FILTER}", *narrow["extra"]],
        "build/raw-reproduction/opt")
    m.command([m.BIN / "llc", "-O3", "-march=nvptx64", "-mcpu=sm_86", "-mattr=+ptx80",
        "--nvptx-prec-divf32=0", folder / "opt.bc", "-o", folder / "k.ptx"], "build/raw-reproduction/llc")
    m.command(["ptxas", "-arch=sm_86", "-O3", "-v", folder / "k.ptx", "-o", folder / "k.cubin"],
        "build/raw-reproduction/ptxas")
    assert r.sha(folder / "k.cubin") == narrow["sha256"], "Raw reproduction mismatch"
    r.log("Narrow candidate exactly reproduced from original raw IR")
    builds = {"tuned": controls["artifacts"]["tuned"]["path"], "nvcc": controls["artifacts"]["nvcc"]["path"],
              "remat": narrow["cubin"]}
    for label, cubin in builds.items():
        folder = m.HERE / "profiles" / label
        so = r.build.extension(r.parse(r.KERNEL), m.Path(cubin), "fa_cand")
        work = [r.PY, r.__file__, "worker-warm", "8,256,256,8", "0", so]
        cmd = ["ncu", "--cache-control", "none", "--clock-control", "none",
            "--kernel-name", "regex:flash_fwd_kernel", "--launch-skip", "4", "--launch-count", "3"]
        for section in ["LaunchStats", "Occupancy", "SpeedOfLight", "MemoryWorkloadAnalysis", "WarpStateStats", "SourceCounters"]:
            cmd += ["--section", section]
        cmd += ["--sampling-interval", "0", "--import-source", "no", "-f", "-o", folder / "main", *work]
        r.log(f"Nsight spill confirmation: {label}")
        m.command(cmd, f"profiles/{label}/collect", gpu=True, env=r.build.runtime_env())
        for page, extra in [("raw", []), ("source", ["--print-source", "sass"])]:
            text, _ = m.command(["ncu", "--import", folder / "main.ncu-rep", "--page", page, "--csv", *extra],
                                f"profiles/{label}/export-{page}")
            (folder / f"{page}.csv").write_text(text)
    r.save(m.HERE / "complete.json", {"status": "completed", "raw_reproduced": True,
        "plugin_sha256": r.sha(m.PLUGIN), "narrow_candidate": narrow})
    r.log("Offset-rematerialization confirmation completed")


if __name__ == "__main__":
    main()
