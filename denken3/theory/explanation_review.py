"""Build a private, answer-bearing explanation review of a frozen theory candidate."""

import argparse
import json
import os
from pathlib import Path

from ..audit import audit_key
from ..catalog.checkpoint import sha256_file
from ..circuits import SVG
from ..exam import ENV, VerifiedItem, explanation, option_id, public_item, trusted
from ..job import write_atomic
from ..models import digest
from ..verify import verify
from . import teaching_revision
from .release import load_items


def review_questions(candidate, receipt, freeze, *, revised=False):
    candidate, receipt, freeze = map(Path, (candidate, receipt, freeze))
    frozen = json.loads(freeze.read_bytes())
    workspace = json.loads((candidate / "review-workspace.json").read_bytes())
    if (frozen["revision"] != 4 or frozen["inputs"] != workspace["inputs"]
            or frozen["html_sha256"] != sha256_file(candidate / "blind.html")
            or frozen["workspace_sha256"] != sha256_file(candidate / "review-workspace.json")):
        raise ValueError("review requires the frozen revision 4 candidate")
    reviews = json.loads(receipt.read_bytes())
    if reviews.keys() != {entry["question"] for entry in frozen["inputs"]}:
        raise ValueError("receipt does not cover the frozen candidate")
    items = load_items(candidate)
    sources = workspace["sources"]
    questions = []
    for frozen_item in frozen["inputs"]:
        number = frozen_item["question"]
        review = reviews[number]
        item = items[frozen_item["item"]]
        result = verify(item, workspace["rules"])
        response = review["response"]
        if (result["status"] != "audit_pending" or number != response["question"]
                or digest(item.model_dump(mode="json")) != review["input_sha256"]
                or review["input_sha256"] != frozen_item["input_sha256"]
                or audit_key(result["hashes"]) != response["audit_input_hash"]
                or response["audit_input_hash"] != frozen_item["audit_sha256"]):
            raise ValueError("receipt does not match verified frozen inputs")
        entry = VerifiedItem(item, result)
        public = public_item(entry)
        review_input = (digest(["theory-teaching", teaching_revision.VERSION, response["audit_input_hash"]])
                        if revised else response["audit_input_hash"])
        parts = []
        for part, shown, independent_answer in zip(item.parts, public["parts"], response["independent_answer"], strict=True):
            expected = option_id(item.id, part.id, part.answer)
            correct = next(n for n, choice in enumerate(shown["choices"], 1) if choice["id"] == expected)
            if correct != independent_answer:
                raise ValueError("independent response disagrees; hold the explanation review")
            teaching = explanation(entry, part)
            if revised:
                teaching = teaching_revision.revise(item, part, teaching)
            if not all(teaching["rationales"]) or not teaching["lines"]:
                raise ValueError("frozen explanation or choice rationale is missing")
            parts.append(shown | teaching | {"answer": correct, "review_hash": digest({
                "input": review_input, "part": part.id, "answer": correct,
                "display": str(teaching["formula"]), "explanation": teaching["lines"],
                "rationales": teaching["rationales"], "solution_figure": result["solution_figure"],
            })})
        questions.append(public | {
            "number": number, "hash": review_input, "parts": parts,
            "independent": response["reasoning"], "defects": response["defects"],
            "solution_figure": trusted(result["solution_figure"], SVG, "svg"),
            "sources": [(link["code"], link["official_scope"]) for link in sources if link["candidate"] == item.id],
        })
    return questions


def review_pack(candidate, receipt, freeze, *, revised=False):
    questions = review_questions(candidate, receipt, freeze, revised=revised)
    revision = f"4 / 解説版 {teaching_revision.VERSION}" if revised else 4
    return ENV.get_template("explanation-review.html.j2").render(revision=revision, questions=questions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("candidate", "receipt", "freeze", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--revised", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    # Keep answer-bearing output in the ignored private workspace by default.
    if ".catalog-data" not in args.output.resolve().parts:
        parser.error("choose a private output below .catalog-data")
    try:
        write_atomic(args.output, review_pack(args.candidate, args.receipt, args.freeze, revised=args.revised).encode(), immutable=True)
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(1, f"{type(exc).__name__}: private explanation review could not be generated\n")


if __name__ == "__main__":
    main()
