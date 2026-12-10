"""Regressions from the follow-up review of the Phase 0 prototype."""

import pytest

from denken3.recipes import build_numeric
from denken3.verify import verify


def test_numeric_text_cannot_override_verified_value():
    item = build_numeric("rl-loop", 15)
    part = item.parts[0]
    choice = next(c for c in part.choices if c.id == part.answer)
    choice.text = "表示だけ差し替えた選択肢"
    result = verify(item, {})
    assert result["status"] == "rejected"
    assert "E_CHOICE_FORMAT" in {d["code"] for d in result["diagnostics"]}


def test_mixed_staging_cannot_enter_exam(tmp_path):

    from denken3.job import generate, run, save_json

    job = tmp_path / "job"
    out = tmp_path / "output"
    generate(job)
    staged = job / "staging" / "ac-loop.json"
    from denken3.models import Item
    item = Item.model_validate_json(staged.read_bytes())
    item.parts[0].choices[0].text = "0 A"
    save_json(staged, item.model_dump())
    with pytest.raises(ValueError, match="complete selection group"):
        run(job, out)
    assert not out.exists()


@pytest.mark.parametrize("updates", [
    {"text": "文字", "value": "1", "unit": "A"},
    {"text": "文字", "unit": "A"},
    {"text": "文字", "model_id": "bogus"},
    {"value": "1"},
    {"unit": "A"},
    {"text": "   "},
    {},
])
def test_schema_rejects_ambiguous_or_incomplete_choice(updates):
    from pydantic import ValidationError

    from denken3.models import Choice

    with pytest.raises(ValidationError, match="requires either text or value"):
        Choice.model_validate({"id": "choice", "rationale": "根拠", **updates})


def test_text_option_with_numeric_unit_rejected_after_mutation():
    from denken3.exam import ROOT
    from denken3.models import Item

    item = Item.model_validate_json((ROOT / "fixtures/charge.json").read_bytes())
    item.parts[0].choices[0].unit = "A"
    result = verify(item, {})
    assert result["status"] == "rejected"
    assert "E_CHOICE_FORMAT" in {d["code"] for d in result["diagnostics"]}


def test_provenance_claims_do_not_pass_quality_gate():
    from denken3.exam import ROOT
    from denken3.models import Item

    item = Item.model_validate_json((ROOT / "fixtures/charge.json").read_bytes())
    item.source_refs = ["架空の公式原典"]
    assert verify(item, {})["status"] == "hold"
    item.law_refs = ["unknown-law"]
    assert verify(item, {})["status"] == "rejected"


@pytest.fixture
def fixed(tmp_path):
    import json

    from denken3.exam import ROOT
    from denken3.job import generate, verify_staged

    rules = json.loads((ROOT / "config/exam_rules.json").read_text())["technical_prototype"]
    job = tmp_path / "job"
    generate(job)
    entries, _, _, _ = verify_staged(job, rules)
    return rules, entries


@pytest.mark.parametrize("mutation", ["stem", "choice_order", "revision", "checker", "figure", "rules"])
def test_fixed_builder_refuses_stale_results(fixed, mutation):
    from denken3.exam import build

    rules, entries = fixed
    entry = entries["ac-loop"]
    if mutation == "stem":
        entry.item.stem += "補足"
    elif mutation == "choice_order":
        entry.item.parts[0].choices.reverse()
    elif mutation == "revision":
        entry.item.revision += 1
    elif mutation == "checker":
        entry.result["checker_version"] = "1"
    elif mutation == "figure":
        entry.result["figure"] += "\n"
    elif mutation == "rules":
        rules["title"] += "別版"
    with pytest.raises(ValueError, match="currently verified"):
        build(rules, entries)


@pytest.mark.parametrize("artifact", ["html", "blind", "manifest"])
def test_fixed_delivery_does_not_replace_modified_file(tmp_path, fixed, artifact):
    from denken3.job import deliver

    rules, entries = fixed
    deliver(tmp_path, entries, rules)
    suffix = {"html": ".html", "blind": "-blind.html", "manifest": ".json"}[artifact]
    modified = tmp_path / (rules["id"] + suffix)
    modified.write_text("modified")
    before = {file.name: file.read_bytes() for file in tmp_path.iterdir() if file.is_file()}
    with pytest.raises(ValueError, match="Fixed delivery differs"):
        deliver(tmp_path, entries, rules)
    assert {file.name: file.read_bytes() for file in tmp_path.iterdir() if file.is_file()} == before


@pytest.mark.parametrize("mutation", ["manifest_checksum", "old_checker", "choice_order", "changed_item"])
def test_audit_response_cannot_bind_to_changed_input(tmp_path, fixed, mutation):
    from denken3.audit import BlindResponse, audit_key, record_response
    from denken3.job import deliver
    from denken3.models import digest

    rules, entries = fixed
    manifest = deliver(tmp_path, entries, rules)
    definition = manifest["definition"]
    ref = definition["items"][0]
    response = BlindResponse(question="Q1", audit_input_hash=audit_key(ref["hashes"]),
                             independent_answer=[1], reasoning="fixture", defects=[], confidence="low")
    if mutation == "manifest_checksum":
        ref["revision"] += 1
    elif mutation == "old_checker":
        definition["checker_version"] = "1"
        manifest["exam_hash"] = digest(definition)
    elif mutation == "choice_order":
        ref["choice_order"][0].reverse()
        manifest["exam_hash"] = digest(definition)
    elif mutation == "changed_item":
        entries[ref["id"]].item.stem += "補足"
    with pytest.raises(ValueError):
        record_response(manifest, response, entries)
