"""Bounded integer-offset experiment on the frozen, validated D96 pipeline."""
from pathlib import Path
import hashlib
import json
import math
import re
import shutil
import statistics
import sys
import time
import run as r

HERE = r.HERE / "offset-remat"
BIN = r.ROOT / "toolchain/llvm-19.1.3/bin"
CONTROL = r.HERE / "build/control.opt.bc"
PLUGIN = HERE / "build/libFAPasses.so"
FILTER = "ILi96ELi128"


def command(cmd, prefix, **kw):
    return r.command(cmd, HERE / prefix, **kw)


def compile_one(name, extra=None, passes="function(fa-offset-remat,dce)", filter_argument="--fa-offset-remat-function"):
    folder = HERE / "build" / name
    folder.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    if extra is not None:
        command([BIN / "opt", f"-load-pass-plugin={PLUGIN}",
                 f"-passes={passes},verify", "--fa-verbose",
                 f"{filter_argument}={FILTER}", *extra, CONTROL, "-o", folder / "opt.bc"],
                f"build/{name}/opt")
    command([BIN / "llc", "-O3", "-march=nvptx64", "-mcpu=sm_86", "-mattr=+ptx80",
             "--nvptx-prec-divf32=0", CONTROL if extra is None else folder / "opt.bc", "-o", folder / "k.ptx"],
            f"build/{name}/llc")
    command(["ptxas", "-arch=sm_86", "-O3", "-v", folder / "k.ptx", "-o", folder / "k.cubin"],
            f"build/{name}/ptxas")
    seconds = time.monotonic() - start
    output, _ = command(["cuobjdump", "--dump-resource-usage", folder / "k.cubin"], f"build/{name}/resources")
    resources = {}
    for match in re.finditer(r"Function (\S+):\s*\n\s*(REG:.*)", output):
        if "ELb0ELb0ELb0ELb0ELb1ELb1ELb0EEv" in match.group(1):
            resources[match.group(1)] = match.group(2)
    result = {"name": name, "extra": extra, "cubin": str(folder / "k.cubin"),
              "sha256": r.sha(folder / "k.cubin"), "compile_seconds": seconds, "resources": resources}
    r.save(folder / "result.json", result)
    r.log(f"{name}: {resources}; {seconds:.2f}s; sha={result['sha256'][:16]}")
    return result


def evaluate(name, cubin, base, launches=20, rounds=31):
    out = HERE / "evals" / f"{name}.json"
    if not out.exists():
        command([r.PY, r.AUT / "evaluate.py", "--file", r.KERNEL,
                 "--cubin", cubin, "--baseline", base, "--workloads", "extended",
                 "--rounds", str(rounds), "--launches", str(launches), "--output", out],
                f"evals/{name}", gpu=True)
    data = json.loads(out.read_text())
    assert data["artifacts"]["candidate"]["sha256"] == r.sha(cubin), "Existing evaluation belongs to a different candidate; use a new run label"
    assert data["artifacts"]["baseline"]["sha256"] == r.sha(base), "Existing evaluation belongs to a different baseline; use a new run label"
    assert data["status"] == "passed", data.get("error")
    assert data["coverage"]["complete"]
    score = math.exp(statistics.mean(math.log(b["median_paired_speedup"]) for b in data["benchmarks"]))
    result = {"name": name, "path": str(out), "geomean": score,
              "stable": data["timing_stability_check_passed"]}
    r.log(f"{name}: {score:.6f}x stable={result['stable']}")
    return result


def main():
    controls = r.prepare()
    HERE.mkdir(parents=True, exist_ok=True)
    PLUGIN.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(r.ROOT / "pass-plugin/libFAPasses.so", PLUGIN)
    shutil.copy2(r.ROOT / "pass-plugin/FAPasses.cpp", HERE / "FAPasses.cpp.txt")
    r.save(HERE / "manifest.json", {"control_ir": str(CONTROL), "control_sha256": r.sha(CONTROL),
        "plugin_sha256": r.sha(PLUGIN), "filter": FILTER, "original_controls": controls})
    results = [compile_one("control")]
    assert results[0]["sha256"] == controls["artifacts"]["tuned"]["sha256"], "Control does not reproduce the saved winner"
    seen = {results[0]["sha256"]: "control"}
    for limit, reload in [(8, True), (16, True), (8, False), (16, False)]:
        name = f"chain{limit}-reload{int(reload)}"
        row = compile_one(name, [f"--fa-offset-remat-max-chain={limit}",
                                f"--fa-offset-remat-reload-params={str(reload).lower()}"])
        if row["sha256"] in seen:
            row["duplicate_of"] = seen[row["sha256"]]
        else:
            seen[row["sha256"]] = name
            row["screen"] = evaluate(name + "-vs-tuned", row["cubin"], controls["artifacts"]["tuned"]["path"])
        results.append(row)
        r.save(HERE / "screen.json", results)
    r.log("Initial offset-rematerialization experiments completed")


if __name__ == "__main__":
    main()
