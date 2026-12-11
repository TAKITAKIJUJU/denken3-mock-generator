"""Check external blind responses for held electrical power or law candidates."""

import argparse
import json
import os
from pathlib import Path

from pydantic import TypeAdapter

from .audit import BlindResponse
from .exam import ENV, public_item
from .models import Item
from .job import save_json
from .subject_candidates import candidate_hash, verify_candidate


def _positions(item):
    return [next(n for n, choice in enumerate(part.choices,1) if choice.id == part.answer)
            for part in item.parts]


def intake(directory, subject, responses):
    directory = Path(directory)
    workspace = json.loads((directory / "workspace.json").read_bytes())
    pinned = workspace["inputs"]
    rules = workspace["rules"]
    if rules.get("campaign") == 2:
        from .paper_two import readback
        entries, views = readback(directory,subject)
        if not 0 < len(responses) <= len(views):
            raise ValueError("audit response count differs")
        expected = {view["number"]: (view["hash"], _positions(entry.item))
                    for view,entry in zip(views,entries.values(),strict=True)}
    else:
        if subject == "power" and rules.get("revision") == 2:
            from .power_revision2 import FAMILIES, SLOTS
        elif subject == "law" and rules.get("id") == "law-r7-upper":
            from .law_fixed import FAMILIES, SLOTS
        elif subject == "power":
            from .power import FAMILIES, SLOTS
        elif subject == "law":
            from .law import FAMILIES, SLOTS
        else:
            raise ValueError("unsupported audit subject")
        if (rules["subject"] != subject or workspace["summary"]["status"] != "hold"
                or len(pinned) != len(SLOTS) or not 0 < len(responses) <= len(SLOTS)):
            raise ValueError("audit inputs do not match the candidate blueprint")
        expected = {}
        projections = []
        for index, ((name, points), reference) in enumerate(zip(SLOTS, pinned, strict=True), 1):
            label = f"Q{index}"
            if reference["question"] != label or reference["id"] != name:
                raise ValueError("audit slot differs from the candidate blueprint")
            item = Item.model_validate_json((directory / "staged" / f"{name}.json").read_bytes())
            if item.id != name or item.subject != subject:
                raise ValueError("staged item differs from the candidate blueprint")
            entry = verify_candidate(item, FAMILIES[name], points, rules)
            audit_hash = candidate_hash(entry, rules)
            if audit_hash != reference["hash"]:
                raise ValueError("staged candidate differs from pinned audit hash")
            positions = _positions(item)
            expected[label] = audit_hash, positions
            projections.append(public_item(entry) | {"number": label, "hash": audit_hash})
        html = (directory / "blind.html").read_text()
        if html != ENV.get_template("blind.html.j2").render(questions=projections):
            raise ValueError("blind projection does not match the staged audit hashes")
    reports = {}
    for response in responses:
        reference = expected.get(response.question)
        if (reference is None or reference[0] != response.audit_input_hash or response.question in reports
                or len(response.independent_answer) != len(reference[1])):
            raise ValueError("unexpected, duplicate or mismatched audit response")
        matches = response.independent_answer == reference[1]
        reports[response.question] = {
            "answer_agrees": matches,
            "status": "agrees" if matches and not response.defects and response.confidence != "low" else "review-required",
            "response": response.model_dump(mode="json"),
        }
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("subject", choices=["theory", "power", "law"])
    for name in ("directory", "responses", "receipt"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    if ".catalog-data" not in args.receipt.resolve().parts:
        parser.error("choose a private receipt below .catalog-data")
    try:
        responses = TypeAdapter(list[BlindResponse]).validate_json(args.responses.read_bytes())
        reports = intake(args.directory, args.subject, responses)
        save_json(args.receipt, reports, immutable=True)
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(1, f"{type(exc).__name__}: blind response or frozen workspace could not be verified\n")
    print(json.dumps({"received": len(reports), "recheck": sum(r["status"] != "agrees" for r in reports.values()),
                      "status": "hold"}))


if __name__ == "__main__":
    main()
