from copy import deepcopy
from fractions import Fraction
import io
from zipfile import ZipFile

import pytest

from denken3.choices import shown_number
from denken3.models import digest
from denken3.paper_two import candidates, projection
from denken3.personal_explanations import _archive, _bind_patch, _course_groups, _draft, _positions


@pytest.fixture(scope="module")
def original():
    rules, candidates_by_id, _, _ = candidates("power", 731)
    views, _ = projection(candidates_by_id, rules)
    candidate, view = next((e, v) for e, v in zip(candidates_by_id.values(), views, strict=True)
                           if len(e.item.parts) == 2 and all(p.expected is not None for p in e.item.parts))
    old = _draft(candidate.item, view)
    legacy_hash = digest(old)
    positions = _positions(candidate.item)
    row = {"id": "fixture", "input_hash": view["hash"], "previous_explanation_revision_sha256": legacy_hash,
           "status": "ready", "draft": [p | {"lines": ["定義に従って値を求める。 × √ Ω μ"], "choice_reasons":
                                               [f"合成理由 {i}" for i in range(5)]} for p in old]}
    ref = {"input_hash": view["hash"], "explanation_revision_sha256": legacy_hash, "selected_numbers": positions,
           "law_reference_state": "no-direct-statutory-basis", "legal_evidence": None}
    audit = {"audit_input_hash": view["hash"], "subject": "power", "independent_answer": positions,
             "target_count": 2, "verdict": "pass"}
    reconcile = {"audit_input_hash": view["hash"], "reference_input_hash": view["hash"], "subject": "power",
                 "explanation_revision_sha256": legacy_hash, "subquestion_order_match": True,
                 "matched_targets": 2, "target_count": 2, "stage1_independent_answer": positions,
                 "stage2_reference_answer": positions}
    logs = {(row["id"], shown["part"]): {"matches_reference_key": True, "expected_1based_choice": pos,
               "closest_option_value": float(Fraction(shown_number(part.choices[pos-1], part.places, part.significant))),
               "recalculated_value": float(Fraction(part.expected))}
            for part, shown, pos in zip(candidate.item.parts, old, positions, strict=True)}
    return row, ref, audit, reconcile, candidate, view, logs


def test_explanation_uses_scoped_tier_and_preserves_scoring(original):
    row, ref, audit, reconcile, candidate, view, logs = deepcopy(original)
    personal = _bind_patch(row, ref, audit, reconcile, candidate, view, logs)
    assert personal["proof"]["source"] == "patch-normal"
    assert personal["stem"] == view["stem"] and personal["figure"] == view["figure"]
    assert [p["correct"] for p in personal["parts"]] == _positions(candidate.item)
    assert [p["points"] for p in personal["parts"]] == [p.points for p in candidate.item.parts]
    assert all(len(p["rationales"]) == 5 for p in personal["parts"])
    assert _bind_patch(row | {"status": "practice_only"}, ref, audit, reconcile, candidate, view,
                       logs)["proof"]["source"] == "patch-basic"
    assert _bind_patch(row | {"status": "hold_question", "draft": None}, ref, audit, reconcile,
                       candidate, view, logs) is None


@pytest.mark.parametrize("tamper", ["input", "old", "order", "points", "key", "markup", "numeric", "legal", "hold"])
def test_patch_violations_are_rejected(original, tamper):
    row, ref, audit, reconcile, candidate, view, logs = deepcopy(original)
    if tamper == "input":
        row["input_hash"] = "b" * 64
    elif tamper == "old":
        row["previous_explanation_revision_sha256"] = "b" * 64
    elif tamper == "order":
        row["draft"].reverse()
    elif tamper == "points":
        row["draft"][0]["points"] += 1
    elif tamper == "key":
        audit["independent_answer"][0] = audit["independent_answer"][0] % 5 + 1
    elif tamper == "markup":
        row["draft"][0]["lines"] = ["<script>probe()</script>"]
    elif tamper == "numeric":
        logs[row["id"], row["draft"][0]["part"]]["recalculated_value"] *= 12
    elif tamper == "legal":
        ref["law_reference_state"] = "official-cutoff-unconfirmed"
    else:
        row["status"] = "hold_question"
    with pytest.raises(ValueError):
        _bind_patch(row, ref, audit, reconcile, candidate, view, logs)


def test_archive_rejects_traversal_and_lesson_groups_separate_enemies():
    raw = io.BytesIO()
    with ZipFile(raw, "w") as bundle:
        bundle.writestr("../fixture.txt", "synthetic")
    with pytest.raises(ValueError, match="unsafe"):
        _archive(raw.getvalue())
    assert _course_groups(["one", "two", "three"], {frozenset({"one", "two"})}) == [["one", "three"], ["two"]]
