"""Self-contained personal copy of the three author-owned D drafts. Not a public release."""
import argparse
import hashlib
import json
from pathlib import Path

from .draft_intake import prepare
from .personal_web import _page


def build(root: Path) -> bytes:
    courses, source_pins = [], []
    topics = json.loads((root / "analysis-topics.json").read_bytes())
    pins = (("theory", "理論", "THX01"), ("power", "電力", "PWX01"), ("law", "法規", "LWX01"))
    if set(topics) != {s for s, _, _ in pins}:
        raise ValueError("要分析分野マップ")
    for subject, caption, exam in pins:
        p, r = root / subject / "blind/paper.json", root / subject / "opened/review.json"
        intake = prepare(p, r, teaching=True)
        paper, review = json.loads(p.read_bytes()), json.loads(r.read_bytes())
        if (intake["release"] != "HOLD" or paper["id"] != exam or paper["subject"] != subject
                or hashlib.sha256(p.read_bytes()).hexdigest() != intake["paper_sha256"]
                or hashlib.sha256(r.read_bytes()).hexdigest() != intake["review_sha256"]):
            raise ValueError("元の3科目のHOLD教材と一致しません")
        source_pins.append((intake["paper_sha256"], intake["review_sha256"]))
        label = f"{caption} D · {exam} v{paper['version']}"
        note = "個人学習用。答案はこのブラウザーにのみ保存。公式試験・正式配信ではありません。"
        questions, keys = [], {}
        for q in paper["questions"]:
            number = str(q["number"])
            item = {"number": number, "stem": q["stem"], "figure": q.get("figure") or "",
                    "optional": bool(q.get("group")), "parts": []}
            for j, part in enumerate(q["parts"]):
                id_ = f"{number}.{j + 1}"
                sub = "" if q["section"] == "A" else "ab"[j]
                proof = review["units"][number + sub]
                steps = proof["steps"] if isinstance(proof["steps"], list) else [
                    line for line in proof["steps"].splitlines() if line.strip()]
                item["parts"].append({"number": f"({sub})" if sub else "", "prompt": part["prompt"],
                                      "columns": [], "points": part["points"], "slot": id_,
                                      "choices": [{"text": text, "cells": [], "math": ""} for text in part["options"]]})
                keys[id_] = {"correct": proof["choice"], "lines": ([proof["idea"]] if proof.get("idea") else []) + steps,
                             "rationales": proof["rationale"], "formula": "", "figure": "",
                             "teaching": intake["teaching"][number + sub]}
            questions.append(item)
        courses.append({"label": label, "note": note, "shuffled": False, "keys": keys,
                        "view": {"label": label, "note": note, "maximum": paper["points"],
                                 "seconds": paper["minutes"] * 60, "questions": questions}})
    token = hashlib.sha256(json.dumps(source_pins, separators=(",", ":")).encode()).hexdigest()[:20]
    return _page({"key": "own-d-" + token, "courses": courses})[0]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("materials", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    with a.output.open("xb") as f:
        f.write(build(a.materials))


if __name__ == "__main__":
    main()
