"""Narrow the experiment to the two observed batch-stride fields, then confirm."""
import json
import shutil
import remat as m
import run as r


def main():
    m.PLUGIN = m.HERE / "build/libFAPasses-v2.so"
    shutil.copy2(r.ROOT / "pass-plugin/libFAPasses.so", m.PLUGIN)
    shutil.copy2(r.ROOT / "pass-plugin/FAPasses.cpp", m.HERE / "FAPasses-v2.cpp.txt")
    rows = []
    seen = {}
    for fields in [None, "32,40", "32", "40"]:
        name = "y-fields-" + (fields.replace(",", "-") if fields else "all")
        extra = ["--fa-offset-remat-max-chain=8", "--fa-offset-remat-axis=y"]
        if fields:
            extra += ["--fa-offset-remat-fields=" + fields]
        row = m.compile_one(name, extra)
        if row["sha256"] in seen:
            row["duplicate_of"] = seen[row["sha256"]]
        else:
            seen[row["sha256"]] = name
            row["screen"] = m.evaluate(name + "-vs-tuned", row["cubin"], r.prepare()["artifacts"]["tuned"]["path"])
        row["plugin"] = str(m.PLUGIN)
        rows.append(row)
        r.save(m.HERE / "refine.json", rows)
    r.log("Narrow offset-rematerialization screening completed")


if __name__ == "__main__":
    main()
