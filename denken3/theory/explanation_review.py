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
from .release import load_items


def review_pack(candidate, receipt, freeze):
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
        parts = []
        for part, shown, independent_answer in zip(item.parts, public["parts"], response["independent_answer"], strict=True):
            expected = option_id(item.id, part.id, part.answer)
            correct = next(n for n, choice in enumerate(shown["choices"], 1) if choice["id"] == expected)
            if correct != independent_answer:
                raise ValueError("independent response disagrees; hold the explanation review")
            teaching = explanation(entry, part)
            if not all(teaching["rationales"]) or not teaching["lines"]:
                raise ValueError("frozen explanation or choice rationale is missing")
            parts.append(shown | teaching | {"answer": correct, "review_hash": digest({
                "input": response["audit_input_hash"], "part": part.id, "answer": correct,
                "display": str(teaching["formula"]), "explanation": teaching["lines"],
                "rationales": teaching["rationales"], "solution_figure": result["solution_figure"],
            })})
        questions.append(public | {
            "number": number, "hash": response["audit_input_hash"], "parts": parts,
            "independent": response["reasoning"], "defects": response["defects"],
            "solution_figure": trusted(result["solution_figure"], SVG, "svg"),
            "sources": [(link["code"], link["official_scope"]) for link in sources if link["candidate"] == item.id],
        })
    return ENV.get_template("explanation-review.html.j2").render(revision=4, questions=questions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("candidate", "receipt", "freeze", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    # Keep answer-bearing output in the ignored private workspace by default.
    if ".catalog-data" not in args.output.resolve().parts:
        parser.error("choose a private output below .catalog-data")
    try:
        write_atomic(args.output, review_pack(args.candidate, args.receipt, args.freeze).encode(), immutable=True)
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(1, f"{type(exc).__name__}: private explanation review could not be generated\n")


if __name__ == "__main__":
    main()
