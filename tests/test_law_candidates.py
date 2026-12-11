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
