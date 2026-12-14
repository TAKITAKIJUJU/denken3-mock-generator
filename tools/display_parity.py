"""Offline six-paper visible-label comparison, private evidence only.

Run from the repository root: python -m tools.display_parity <six blind JSONs>.
The output has no labels, excerpts, answers or learner data. This is not
a key verifier, a rights assertion or an independent specialist decision.
"""
import argparse
import json
from pathlib import Path
import subprocess

from denken3.display_choices import inspect_choices
from denken3.draft_intake import _read, _rules

ROOT = Path(__file__).resolve().parents[1]
NODE = """
import {inspectDisplayLabels} from "./online/contracts.mjs";
import {readFileSync} from "node:fs";
const rows=JSON.parse(readFileSync(0,"utf8"));
process.stdout.write(JSON.stringify(rows.map(([labels,mode])=>inspectDisplayLabels(labels,mode))));
"""


def compare(paths):
    expected = {(s, mode) for s in ("theory", "power", "law") for mode in ("C", "D")}
    cases, results, papers = [], [], []
    for path in paths:
        doc, sha = _read(path)
        mode, version = doc["mode"], doc["version"]
        subject = doc["subject"] if mode == "D" else version.split("-")[1]
        expected.remove((subject, mode))  # Reject repeated or unknown routes.
        units = numeric = 0
        reviews = []
        questions = doc["questions" if mode == "D" else "items"]
        for q, slot in zip(questions, _rules(subject)["slots"], strict=True):
            if str(q["number"]) != slot["number"]:
                raise ValueError("unexpected_order")
            for index, (p, points) in enumerate(zip(q["parts"], slot["points"], strict=True)):
                if p["points"] != points:
                    raise ValueError("unexpected_points")
                labels = p["options"]
                units += 1
                part = slot["number"] + ("" if len(slot["points"]) == 1 else "ab"[index])
                py = inspect_choices(labels, mode=mode)
                if py["errors"]:
                    raise ValueError((subject, mode, part, py["errors"]))
                if py["review_required"]:
                    reviews.append(part)
                numeric += int(py["kind"] == "numeric")
                cases.append([labels, mode])
                # Key-specific cues are Python authoring diagnostics only.
                results.append({key: value for key, value in py.items() if key != "warnings"})
        papers.append(dict(subject=subject, mode=mode, version=version, sha256=sha,
                           units=units, numeric=numeric, review_slots=reviews))
    if expected:
        raise ValueError("missing_subject")
    node = subprocess.run(
        ["node", "--input-type=module", "-e", NODE], cwd=ROOT, timeout=30,
        input=json.dumps(cases).encode(), capture_output=True, check=True)
    for i, (py, js) in enumerate(zip(results, json.loads(node.stdout), strict=True)):
        if py != js:
            raise ValueError(("display_parity_mismatch", i+1))
    return {"papers": papers, "units_compared": len(cases), "numeric": sum(x["numeric"] for x in papers),
            "display_mismatches": 0, "approval": "not_assessed", "release": "HOLD"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("papers", type=Path, nargs=6)
    print(json.dumps(compare(parser.parse_args().papers), indent=2))
