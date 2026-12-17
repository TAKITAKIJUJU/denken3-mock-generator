"""Synthetic fixtures only, not questions for the real bank."""
import hashlib
import json
from copy import deepcopy
from pathlib import Path

import pytest

from denken3.engine_foundation.knowledge import (
    MAX_KNOWLEDGE_BYTES,
    Evidence,
    KnowledgePack,
    decision_digest,
    generate_knowledge_candidate,
    load_knowledge_evidence,
    load_knowledge_pack,
    rule_digest,
)
from denken3.engine_foundation.rules import DecisionTable

AS_OF = "2031-04-01"
SAMPLE = b"synthetic scope-pinned technical proof payload"
UNRELATED = (" unrelated older indexed candidate ", "異なる比較用のトピック")


def payload(subject="power"):
    return {
        "schema_version": "denken3-knowledge-rules/2", "subject": subject,
        "rules": [{
            "id": "test_case", "category": "test_scope",
            "title": "英数字の並べ方（合成）",
            "stem": "合成回路の識別ラベルとして指定された組合せを選ぶ。",
            "source": {
                "source_ref": "urn:denken3:proof:synthetic" if subject == "power"
                else "https://laws.e-gov.go.jp/law/synthetic-example",
                "locator": "synthetic §fixture", "document_sha256": hashlib.sha256(SAMPLE).hexdigest(),
                "as_of": AS_OF, "valid_from": AS_OF, "valid_until": "2031-10-01",
            },
            "options": [{"id": "aa", "text": "A-1"}] + [
                {"id": f"alt_{n}", "text": choice, "trap_id": f"trap_{n}",
                 "reason": f"合成対象と異なる規則 {n}"}
                for n, choice in enumerate(("A-2", "B-1", "B-2", "C-3"))
            ],
        }],
    }


def create(subject="power", *, truth=True, gate_extra=None, pin_override=None, **extra):
    pack = KnowledgePack.model_validate(payload(subject))
    table = DecisionTable.model_validate({
        "schema_version": "denken3-decision-table/1", "subject": subject,
        "rules": [
            {"id": "distinct", "conditions": [
                {"field": "unique_choice_count", "op": "lt", "value": 5}
            ], "decision": "hold", "source_ref": "isolated test"},
            {"id": "reviewed", "conditions": [
                {"field": "test_scope_verified", "op": "eq", "value": True}
            ], "decision": "candidate", "source_ref": "isolated test"},
        ] + (gate_extra or []),
    })
    evidence = Evidence.model_validate(
        {"rule_id": "test_case", "rule_sha256": rule_digest(pack.rules[0]),
         "gate_sha256": decision_digest(table), "source": pack.rules[0].source.model_dump(),
         "correct_option_id": "aa" if truth else "alt_1",
         "rejected_option_ids": ["alt_0", "alt_1" if truth else "aa", "alt_2", "alt_3"],
         "rationale": "Synthetic proof conclusion.",
         "facts": {"test_scope_verified": True}} | (pin_override or {}))
    kwargs = {"as_of": AS_OF, "source_bytes": SAMPLE} | extra
    return pack, "test_case", evidence, table, UNRELATED, kwargs


def run(inputs, **kwargs):
    return generate_knowledge_candidate(*inputs[:-1], **(inputs[-1] | kwargs))


@pytest.mark.parametrize("subject", ["power", "law"])
def test_review_candidate_has_five_unique_choices(subject):
    vals = create(subject)
    first = run(vals, seed=7)
    assert first == run(vals, seed=7)
    assert first.status == "candidate"
    assert first.reason == "review_candidate_only" and first.gate_rule_ids == ("reviewed",)
    assert first.correct_option_id == "aa"
    assert len(first.options) == len({o.id for o in first.options}) == 5
    assert len({run(vals, seed=i).options for i in range(10)}) > 2
    assert len({o.trap_id for o in first.options if o.trap_id}) == 4
    assert first.rationale and first.source_ref and first.as_of == AS_OF


@pytest.mark.parametrize(("mutation", "reason"), [
    ({"as_of": "2031-02-29"}, "invalid_as_of"),
    ({"as_of": "2031-04-02"}, "basis_date_mismatch"),
    ({"as_of": "2031-10-01"}, "basis_date_mismatch"),
    ({"source_bytes": None}, "missing_or_invalid_source_snapshot"),
    ({"source_bytes": b"modified"}, "source_bytes_mismatch"),
    ({"seed": True}, "invalid_seed"),
    ({"seed": -1}, "invalid_seed"),
])
def test_input_boundaries_hold_without_answer(mutation, reason):
    result = run(create(), **mutation)
    assert (result.status, result.reason) == ("hold", reason)
    assert not result.options and result.correct_option_id is None


def test_needs_independent_answer_and_exact_hashes():
    v = create()
    assert run(v[:2] + (None,) + v[3:]).reason == "missing_review_evidence"
    assert run(create(truth=False)).reason == "answer_receipt_conflict"
    assert run(create(pin_override={"rejected_option_ids": ["alt_0", "wrong", "alt_2", "alt_3"]})).reason == "answer_receipt_conflict"
    assert run(create(pin_override={"rule_sha256": "f" * 64})).reason == "review_pin_mismatch"
    assert run(create(pin_override={"gate_sha256": "a" * 64})).reason == "review_pin_mismatch"
    assert run(create(pin_override={"rule_id": "wrong"})).reason == "scope_mismatch"
    v[0].rules[0].options[0].text = "new"
    assert run(v).reason == "review_pin_mismatch"


def test_hold_or_gate_mismatch_never_emits_choices():
    gate_extra = [{"id": "safety_scope", "decision": "hold", "source_ref": "isolated test",
                   "conditions": [{"field": "inspection_missing", "op": "eq", "value": True}]}]
    assert run(create(gate_extra=gate_extra)).reason == "gate_missing_or_invalid_evidence"
    receipt = create(gate_extra=gate_extra,
                     pin_override={"facts": {"test_scope_verified": True, "inspection_missing": True}})
    result = run(receipt)
    assert result.reason == "gate_explicit_hold" and result.gate_rule_ids == ("safety_scope",)
    assert not result.options and result.correct_option_id is None


def test_law_gate_basis_is_derived_and_cannot_be_overridden():
    gate = [{"id": "outside_date", "decision": "hold", "source_ref": "isolated test",
             "conditions": [{"field": "law_as_of", "op": "ne", "value": AS_OF}]}]
    assert run(create("law", gate_extra=gate)).status == "candidate"
    gate[0]["conditions"][0]["value"] = "2031-09-01"
    assert run(create("law", gate_extra=gate)).reason == "gate_explicit_hold"
    with pytest.raises(ValueError, match="cannot provide"):
        create("law", pin_override={"facts": {"law_as_of": "2031-09-01"}})


def test_similarity_requires_nonempty_corpus_and_holds_normalized_duplicate():
    vals = create()
    for corpus in ((), (" ",), ("z" * 3001,), ["x"]):
        assert run(vals[:-2] + (corpus, vals[-1])).reason == "missing_or_invalid_corpus"
    same = (" " + vals[0].rules[0].stem.rstrip("。") + "！",)
    result = run(vals[:-2] + (same, vals[-1]))
    assert result.reason == "similarity_guard" and result.score == 100.0


def test_exact_similarity_boundary_is_inclusive():
    vals = create()
    vals[0].rules[0].stem = "a" * 17 + "b" * 3
    vals[2].rule_sha256 = rule_digest(vals[0].rules[0])
    at = ("a" * 17 + "x" * 3,)
    below = ("a" * 16 + "x" * 4,)
    result = run(vals[:-2] + (at, vals[-1]))
    assert result.reason == "similarity_guard" and result.score == 85
    assert run(vals[:-2] + (below, vals[-1])).status == "candidate"


@pytest.mark.parametrize("defect", ["duplicate_text", "near_duplicate_stem", "duplicate_trap",
                                   "missing_trap_reason", "zero_digest", "exclusive_end",
                                   "unknown_field", "unsafe_host", "arbitrary_url", "control_text"])
def test_malformed_packages_rejected(defect):
    p = payload("law")
    rule = p["rules"][0]
    if defect == "duplicate_text":
        rule["options"][1]["text"] = "Ａ－１"
    elif defect == "near_duplicate_stem":
        p["rules"].append(deepcopy(rule) | {"id": "test_alt", "stem": rule["stem"] + " "})
    elif defect == "duplicate_trap":
        rule["options"][1]["trap_id"] = rule["options"][2]["trap_id"]
    elif defect == "missing_trap_reason":
        del rule["options"][1]["reason"]
    elif defect == "zero_digest":
        rule["source"]["document_sha256"] = "0" * 64
    elif defect == "exclusive_end":
        rule["source"]["valid_until"] = AS_OF
    elif defect == "unknown_field":
        p["prompt"] = "synthetic ignored field"
    elif defect == "unsafe_host":
        rule["source"]["source_ref"] = "https://laws.e-gov.go.jp.example.org/a"
    elif defect == "arbitrary_url":
        rule["source"]["source_ref"] = "https://laws.e-gov.go.jp@example.org/a"
    else:
        rule["options"][0]["text"] = "A\u200b-1"
    with pytest.raises(ValueError):
        KnowledgePack.model_validate(p)


def test_loader_rejects_json_tricks_and_receipt_forgery(tmp_path):
    path = tmp_path / "test.json"
    path.write_text(json.dumps(payload(), ensure_ascii=False), encoding="utf-8")
    assert load_knowledge_pack(path).subject == "power"
    for data in (b'{"rules":[],"rules":[]}', b'{"const": NaN}', b'\xff',
                 b' ' * (MAX_KNOWLEDGE_BYTES + 1)):
        path.write_bytes(data)
        with pytest.raises(ValueError):
            load_knowledge_pack(path)
    with pytest.raises(ValueError):
        create(pin_override={"facts": {"unique_choice_count": 5}})
    path.write_bytes(b'{"correct_option_id":"aa","correct_option_id":"alt_1"}')
    with pytest.raises(ValueError, match="duplicate JSON key"):
        load_knowledge_evidence(path)


def test_schemas_match_model_exports():
    for model, name in ((KnowledgePack, "knowledge-rule.v2"), (Evidence, "knowledge-rule-evidence.v1")):
        path = Path(__file__).parents[1] / "schemas" / (name + ".json")
        assert json.loads(path.read_text(encoding="utf-8")) == model.model_json_schema() | {
            "$schema": "https://json-schema.org/draft/2020-12/schema"}
