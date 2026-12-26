from copy import deepcopy

import pint
import pytest
from denken3 import cp43


def fixture():
    return dict(
        schema="explanation-blocks/v2",
        schema_version="2.0.0",
        content_id="past:theory:2026-first:q01",
        subject="theory",
        source_kind="past_exam",
        question_type="calculation",
        sub_question=None,
        default_tab="detailed",
        provenance=dict(
            tier="fixture",
            origin_sources=["fixture"],
            law_reference_date=None,
            revision=1,
            updated_at="2026-12-26",
            audit_status="draft",
            audit_input_hash="a" * 64,
        ),
        assets={},
        tabs={
            k: dict(
                headline=k,
                blocks=[
                    dict(
                        type="concept",
                        title="unit",
                        body=r"符号 $-2\,\mathrm{V}$ と $j^2=-1$",
                    )
                ],
            )
            for k in ("detailed", "fast")
        },
    )


def test_isolated_forever_without_trusted_approval():
    doc = fixture()
    result = cp43.build(doc, None)
    assert result["status"] == "isolated" and "provenance" not in result
    assert "<msup>" in str(result)
    with pytest.raises(ValueError):
        cp43.validate(cp43.compiled, {**result, "seed": 1})
    for key, value in (
        ("content_id", "mock-test:power:01"),
        ("sub_question", "b"),
        ("html", "<p/>"),
    ):
        with pytest.raises(ValueError):
            cp43.build({**doc, key: value}, None)
    with pytest.raises(ValueError):
        cp43.build(doc, None, ledger={doc["content_id"]: {}})


def test_pin_all_content_and_independent_reviews():
    doc = fixture()
    doc["provenance"]["audit_status"] = "approved"
    pin = {k: doc[k] for k in cp43.identity}
    pin.update(
        input="a" * 64,
        author=cp43.digest(doc),
        assets={},
        status="approved",
        revision=1,
        solution=True,
        units=True,
        signs=True,
        equations=True,
        educational=True,
        binding="b" * 64,
    )
    ledger = {doc["content_id"]: pin}
    assert cp43.build(doc, None, ledger=ledger)["binding"] == "b" * 64
    for key in ("solution", "units", "signs", "equations", "educational"):
        with pytest.raises(ValueError):
            cp43.build(doc, None, ledger={doc["content_id"]: {**pin, key: False}})
    changed = deepcopy(doc)
    changed["tabs"]["fast"]["headline"] = "changed"
    with pytest.raises(ValueError):
        cp43.build(changed, None, ledger=ledger)


def test_graphics_and_units_fail_closed():
    for xml in (
        '<svg xmlns="http://www.w3.org/2000/svg"><script/></svg>',
        '<svg xmlns="http://www.w3.org/2000/svg" onload="evil()"/>',
        '<svg xmlns="http://www.w3.org/2000/svg"><path fill="url(#x)"/></svg>',
        '<!DOCTYPE svg><svg xmlns="http://www.w3.org/2000/svg"/>',
    ):
        with pytest.raises(ValueError):
            cp43.markup(xml, False)
    for text in ["<img src=x>", r"$\href{a}{b}$", "$x", "https://example.invalid"]:
        with pytest.raises(ValueError):
            cp43.inline(text)
    u = pint.UnitRegistry()
    cp43.verify_balance(2 * u.volt, 2000 * u.millivolt, "V")
    for other in (2 * u.ampere, -2 * u.volt, 200 * u.millivolt):
        with pytest.raises(ValueError):
            cp43.verify_balance(2 * u.volt, other, "V")
