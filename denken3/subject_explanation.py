"""Private explanation projection for a locally held subject candidate."""

import json
from pathlib import Path

from .exam import ENV, public_item
from .subject_candidates import candidate_hash, verify_candidate
from .models import Item


def export(directory, families, slots):
    directory = Path(directory)
    pinned = json.loads((directory / "workspace.json").read_bytes())
    if pinned["summary"]["status"] != "hold":
        raise ValueError("expected a held assessment")
    rules = pinned["rules"]
    views = []
    for (name, points), reference in zip(slots, pinned["inputs"], strict=True):
        item = Item.model_validate_json((directory / "staged" / f"{name}.json").read_bytes())
        if item.id != name or item.subject != rules["subject"]:
            raise ValueError("staged subject does not match the slot")
        entry = verify_candidate(item, families[name], points, rules)
        if candidate_hash(entry, rules) != reference["hash"]:
            raise ValueError("staged explanation does not match the review hash")
        view = public_item(entry) | {"number": reference["question"], "hash": reference["hash"],
                                  "lead": pinned["leads"][name]["occurrence"]}
        for shown, part in zip(view["parts"], item.parts, strict=True):
            shown["answer"] = next(i for i,c in enumerate(part.choices,1) if c.id == part.answer)
            shown["lines"] = part.explanation
            shown["reasons"] = [choice.rationale for choice in part.choices]
        views.append(view)
    return ENV.get_template("subject-explanation.html.j2").render(subject=rules["subject"], questions=views)
