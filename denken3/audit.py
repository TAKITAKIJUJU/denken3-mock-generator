"""Read back external blind responses against the pinned question and figure."""

from typing import Annotated, Literal

from pydantic import Field

from .models import FixedRules, Model, Text, digest
from .verify import CHECKER_VERSION, require_current_result


class BlindResponse(Model):
    question: Text
    audit_input_hash: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    independent_answer: list[Annotated[int, Field(ge=1, le=5)]] = Field(min_length=1, max_length=2)
    reasoning: Text
    defects: list[Text]
    confidence: Literal["low", "medium", "high"]


def audit_key(hashes):
    return digest([CHECKER_VERSION, hashes["problem_core"], hashes["figure"]])


def fixed_definition(manifest):
    definition = manifest.get("definition")
    if not isinstance(definition, dict):
        raise ValueError("Missing fixed exam definition.")
    if manifest.get("exam_hash") != digest(definition):
        raise ValueError("The fixed exam definition does not match its digest.")
    if definition.get("checker_version") != CHECKER_VERSION:
        raise ValueError("The fixed blind-review pack uses a stale checker.")
    FixedRules.model_validate(definition.get("rules"))
    return definition


def record_response(manifest, response, items):
    definition = fixed_definition(manifest)
    refs = definition["items"]
    by_number = {f"Q{n}": ref for n, ref in enumerate(refs, 1)}
    ref = by_number.get(response.question)
    if ref is None or response.audit_input_hash != audit_key(ref["hashes"]):
        raise ValueError("Response does not match this fixed blind-review input.")
    entry = items.get(ref["id"])
    if (entry is None or entry.item.id != ref["id"] or entry.item.revision != ref["revision"]
            or require_current_result(entry.item, definition["rules"], entry.result) != ref["hashes"]
            or [[c.id for c in part.choices] for part in entry.item.parts] != ref["choice_order"]):
        raise ValueError("The currently verified item differs from the fixed revision.")
    expected = [part.choices.index(next(c for c in part.choices if c.id == part.answer)) + 1
                for part in entry.item.parts]
    outcome = "agrees" if expected == response.independent_answer and not response.defects else "review_required"
    return {"id": ref["id"], "revision": ref["revision"], "technical_outcome": outcome,
            "approval_status": "audit_pending", "response": response.model_dump()}
