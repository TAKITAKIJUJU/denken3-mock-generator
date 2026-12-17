"""Verify the private Drive export, retain rich payloads without rewriting."""
import gzip
import hashlib
import json
import re
import sys
from pathlib import Path


def stage(root):
    manifest = json.loads((root / "manifest.json").read_text())
    inputs = {}
    for f in manifest["files"]:
        name = f["file"]
        if Path(name).name != name:
            raise ValueError("file name")
        raw = gzip.decompress((root / (name+".gz")).read_bytes())
        if len(raw) != f["bytes"] or hashlib.sha256(raw).hexdigest() != f["sha256"]:
            raise ValueError("export digest")
        inputs[name] = json.loads(raw)
    if not inputs["law_svg_figures.json"] or not inputs["assets_manifest.json"]:
        raise ValueError("assets")
    index = {}
    for subject, spec in manifest["subjects"].items():
        rows = inputs[spec["file"]]["problems"]
        if len(rows) != spec["problems"] or len({r["id"] for r in rows}) != len(rows):
            raise ValueError("export count or duplicate")
        for row in rows:
            if row["subject"] != subject:
                raise ValueError("subject")
            for era, n, term, number in re.findall(
                    r"([HR])(\d+)([上下]?)-[AB](\d+)", row["year"] or ""):
                year = int(n) + (1988 if era == "H" else 2018)
                key = (subject, year, {"上":"first","下":"second","":"annual"}[term], int(number))
                index.setdefault(key, []).append(row["id"])
    records = json.loads((root/"verified.json").read_text())
    for r in records:
        if r["subject"] not in ("power","theory") or r["kind"] != "past":
            raise ValueError("out of scope")
        for i in range(1, len(r["keys"])+1):
            # Never silently substitute a fallback over a matching rich explanation.
            if (r["subject"], r["year"], r["term"], i) in index:
                raise ValueError("matched content requires rich review verification")
    (root/"launch.json").write_text(json.dumps(records, ensure_ascii=False))


if __name__ == "__main__":
    stage(Path(sys.argv[1]))
