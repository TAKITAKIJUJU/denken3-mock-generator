import json

import pytest

from denken3.knowledge.logic import Truth
from denken3.law import BASES, FAMILIES, SLOTS, classify_voltage, inspect_basis
from denken3.subject_candidates import generate, verify_candidate
from denken3.verify import verify


@pytest.mark.parametrize(("volts", "dc", "band"), [
    (600, False, 1), (601, False, 2), (750, True, 1), (751, True, 2),
    (7000, False, 2), (7001, False, 3), (7000, True, 2), (7001, True, 3),
])
def test_statutory_voltage_boundaries(volts, dc, band):
    assert classify_voltage(volts, direct=dc) == band


def test_scope_fixture_retains_exception_and_no_approval():
    for name in ("retail-complaint", "electrician-training"):
        assert FAMILIES[name].truths() == [Truth.TRUE, *([Truth.FALSE] * 4)]
    rules = {"subject": "law", "official_basis_date": None}
    for name, points in SLOTS:
        item = generate("law", name, FAMILIES[name], 731, points)
        verify_candidate(item, FAMILIES[name], points, rules)
        assert verify(item, rules)["status"] != "audit_pending"


def test_current_revision_and_missing_exception_text_are_rejected(tmp_path):
    basis = BASES["electrician-training"]
    data = {
        "law_info": {"law_id": basis.instrument, "promulgation_date": "1960-08-01"},
        "revision_info": {"law_revision_id": basis.version, "amendment_promulgate_date": "2022-06-17",
                          "amendment_enforcement_date": "2025-06-01"},
        "law_full_text": {"tag": "Law", "children": [{"tag": "LawBody", "children": [
            {"tag": "MainProvision", "children": [
                {"tag": "Article", "attr": {"Num": basis.article}, "children": list(basis.fragments)},
            ]},
        ]}]},
    }
    path = tmp_path / "official-shaped-fixture.json"
    path.write_text(json.dumps(data))
    _, result, _ = inspect_basis("electrician-training", path)
    assert result.official_revision_id == basis.version and result.effective is None
    data["revision_info"]["law_revision_id"] = basis.instrument + "_20261211_508AC0000000001"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="historical revision"):
        inspect_basis("electrician-training", path)
    data["revision_info"]["law_revision_id"] = basis.version
    data["law_full_text"]["children"][0]["children"][0]["children"][0]["children"].pop(1)
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="required official clause"):
        inspect_basis("electrician-training", path)


def test_subject_audit_holds_and_rejects_modified_html(tmp_path):
    from denken3.audit import BlindResponse
    from denken3.exam import ENV, public_item
    from denken3.subject_audit import intake
    from denken3.subject_candidates import candidate_hash

    rules = {"subject": "law", "official_basis_date": None}
    pinned, views = [], []
    (tmp_path / "staged").mkdir()
    for index, (name, points) in enumerate(SLOTS, 1):
        item = generate("law", name, FAMILIES[name], 731, points)
        entry = verify_candidate(item, FAMILIES[name], points, rules)
        hash_ = candidate_hash(entry, rules)
        pinned.append({"question": f"Q{index}", "id": name, "hash": hash_})
        views.append(public_item(entry) | {"number": f"Q{index}", "hash": hash_})
        (tmp_path / "staged" / f"{name}.json").write_text(item.model_dump_json())
        if index == 1:
            answer = next(n for n, choice in enumerate(item.parts[0].choices, 1) if choice.id == item.parts[0].answer)
    (tmp_path / "workspace.json").write_text(json.dumps({"rules": rules, "summary": {"status": "hold"}, "inputs": pinned}))
    html = tmp_path / "blind.html"
    published = ENV.get_template("blind.html.j2").render(questions=views)
    html.write_text(published)
    response = BlindResponse(question="Q1", audit_input_hash=pinned[0]["hash"], independent_answer=[answer],
                             reasoning="Fixture reasoning", defects=["Fixture finding"], confidence="high")
    assert intake(tmp_path, "law", [response])["Q1"]["status"] == "review-required"
    html.write_text(published.replace("<h2>Q1</h2>", "<h2>Q9</h2>"))
    with pytest.raises(ValueError, match="projection"):
        intake(tmp_path, "law", [response])
