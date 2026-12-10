from copy import deepcopy
from fractions import Fraction
import json

from hypothesis import given, settings, strategies as st
import pytest
from pydantic import ValidationError

from denken3.choices import normalized, numeric_issue
from denken3.circuits import SVG, UnsupportedCircuit, solve, validate_markup
from denken3.exam import ROOT, require_random_availability
from denken3.job import generate, job_lock, run, save_json, verify_staged
from denken3.models import Item, Part, Verification, duplicate_signature
from denken3.recipes import build_numeric
from denken3.verify import CHECKER_VERSION, verify


@pytest.fixture(scope="module")
def dc():
    return build_numeric("series-parallel", 15)


@pytest.fixture(scope="module")
def ac():
    return build_numeric("rl-loop", 15)


def numeric(values, **kwargs):
    return Part(id="main", prompt="値", choices=[
        dict(id=f"choice-{n}", value=value, unit="A", rationale="根拠") for n, value in enumerate(values)
    ], answer="choice-0", points=5, explanation=["手順"], expected="5", unit="A", **kwargs)


def codes(item, **kwargs):
    return {d["code"] for d in verify(item, {}, **kwargs)["diagnostics"]}


@pytest.mark.parametrize(("values", "updates", "expected", "code"), [
    (("5", "7", "10", "13", "18"), {"interval": ["5", "6"]}, "5", "E_DIST_NEAREST_TIE"),
    (("1.01", "1.02", "3", "4", "5"), {}, "1.01", "E_DIST_DISPLAY_DUP"),
    (("1.0", "1.1", "3", "4", "5"), {"places": 2}, "1.06", "E_DIST_NEAREST_TIE"),
    (("0", "-1", "1", "-2", "2"), {}, "0", None),
    (("-2", "-1", "0", "1", "2"), {}, "-2", None),
    (("5", "7", "10", "13", "18"), {"interval": ["7", "5"]}, "5", "E_NUMERIC_TOLERANCE"),
    (("5", "7", "10", "13", "18"), {"margin": "-1"}, "5", "E_NUMERIC_TOLERANCE"),
    (("5", "7", "10", "13", "18"), {"min_rel_gap": "0.9"}, "5", "E_DIST_GAP"),
])
def test_nearest(values, updates, expected, code):
    part = numeric(values, mode="nearest").model_copy(update={**updates, "expected": expected})
    assert numeric_issue(part) == code


@pytest.mark.parametrize("value", ["NaN", "Inf", "1/2", "1e3", "1+1"])
def test_no_expressions_or_non_finite_values(value):
    with pytest.raises(ValidationError):
        numeric((value, "1", "2", "3", "4"))


def test_units_and_ids():
    part = numeric(("5", "5000", "7", "11", "13"))
    part.choices[1].unit = "mA"
    assert numeric_issue(part) == "E_DIST_DISPLAY_DUP"
    part.choices[1].unit = "W"
    assert numeric_issue(part) == "E_NUMERIC_UNIT"
    assert normalized("250", "mA", "A") == Fraction(1, 4)
    data = part.model_dump()
    data["choices"][1]["id"] = data["choices"][0]["id"]
    with pytest.raises(ValidationError):
        Part.model_validate(data)
    with pytest.raises(ValidationError):
        Part.model_validate({k: v for k, v in data.items() if k != "prompt"})


def test_independent_mna_and_qualitative_na(ac, dc):
    for item in (ac, dc):
        result = verify(item, {})
        assert result["status"] == "audit_pending"
        assert result["verification"][0]["status"] == "pass"
        assert result["verification"][1]["status"] == "not_run"
        svg = validate_markup(result["figure"], SVG, "svg")
        text = "".join(svg.itertext())
        assert "R1" in text and "correct" not in text and result["figure"] != result["solution_figure"]
    knowledge = Item.model_validate_json((ROOT / "fixtures/charge.json").read_bytes())
    assert verify(knowledge, {})["verification"][0]["status"] == "not_applicable"
    assert "E_LAW_REF_MISSING" in codes(knowledge.model_copy(update={"kind": "law"}))


def test_negative_cases(dc):
    bad = deepcopy(dc)
    bad.parts[0].expected = "100"
    assert "E_IND_SOLVER_MISMATCH" in codes(bad)
    bad = deepcopy(dc)
    candidate = next(c for c in bad.parts[0].choices if c.id != "correct")
    candidate.value = "23"
    assert "E_DIST_MODEL_MISMATCH" in codes(bad)
    bad = deepcopy(dc)
    bad.parts[0].measurement = "r2"
    assert "E_MEASUREMENT_MISMATCH" in codes(bad)
    bad = deepcopy(dc)
    source = bad.circuit.components[0]
    source.plus, source.minus = source.minus, source.plus
    assert "E_CIRCUIT_CONTRACT" in codes(bad)
    bad.circuit.components[2].kind = "capacitor"
    assert "E_CIRCUIT_UNSUPPORTED" in codes(bad)
    assert "E_FIGURE_MISMATCH" in codes(dc, supplied_svg="<svg>")
    assert "E_FIGURE_MISMATCH" in codes(dc, supplied_svg='<svg xmlns="http://www.w3.org/2000/svg"/>')
    bad = deepcopy(dc)
    source, resistor = bad.circuit.components[:2]
    resistor.plus, resistor.minus = "junction", "branch"
    bad.circuit.components = [source, resistor]
    with pytest.raises(UnsupportedCircuit):
        solve(bad.circuit)


def test_b_rounding_dependency(ac, dc):
    dc = deepcopy(dc)
    dc.parts[1].depends_on = "current"
    assert "E_B_ROUNDING" not in codes(dc)
    ac = deepcopy(ac)
    _, second = ac.parts
    next(c for c in second.choices if c.id != second.answer).value = "81"
    second.depends_on = "current"
    assert "E_B_ROUNDING" in codes(ac)


def test_hash_invalidation(ac):
    original = verify(ac, {})
    all_checks = [Verification.model_validate(v) for v in original["verification"]]
    assert all(c.is_current(original["hashes"], CHECKER_VERSION) for c in all_checks)
    assert not all_checks[1].is_current(original["hashes"], "new-version")
    altered = deepcopy(ac)
    altered.circuit.label_locations["r1"] = "bottom"
    changed = verify(altered, {})["hashes"]
    assert changed["problem_core"] == original["hashes"]["problem_core"]
    assert not all_checks[1].is_current(changed, CHECKER_VERSION)
    assert all_checks[3].is_current(changed, CHECKER_VERSION)
    altered = ac.model_copy(update={"stem": ac.stem + "。"})
    changed = verify(altered, {})["hashes"]
    assert not all_checks[1].is_current(changed, CHECKER_VERSION)
    altered = deepcopy(ac)
    altered.parts[0].explanation.append("補足")
    changed = verify(altered, {})["hashes"]
    assert all_checks[1].is_current(changed, CHECKER_VERSION)
    assert not all_checks[2].is_current(changed, CHECKER_VERSION)
    assert duplicate_signature(ac) == duplicate_signature(ac.model_copy(update={"seed": 0}))


@settings(max_examples=24, derandomize=True, database=None, deadline=None)
@given(st.integers(), st.sampled_from(["rl-loop", "series-parallel"]))
def test_generated_numeric_items(seed, recipe):
    item = build_numeric(recipe, seed)
    assert item == build_numeric(recipe, seed)
    assert not codes(item)


def test_strict_bank_shortage():
    with pytest.raises(ValueError, match="short by 17"):
        require_random_availability(1, 18)


def test_resume_and_immutable_outputs(tmp_path):
    job, out = tmp_path / "job", tmp_path / "output"
    generate(job)
    hits = []

    def stop(item_id):
        hits.append(item_id)
        if len(hits) == 2:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run(job, out, checkpoints=stop)
    assert len(json.loads((job / "state.json").read_text())["items"]) == 2
    report = run(job, out)
    assert report["reused"] == 2 and report["reverified"] == 3
    assert report["items"]["negative-control"]["status"] == "rejected"
    assert run(job, out)["reused"] == 5
    output = out / f"{report['exam']}.html"
    output.write_text("tampered")
    with pytest.raises(ValueError, match="Fixed delivery"):
        run(job, out)
    assert output.read_text() == "tampered"


def test_retry_budget_and_changed_revision(tmp_path):
    generate(tmp_path)
    fixed = tmp_path / "staging" / "negative-control.json"
    original = Item.model_validate_json(fixed.read_text())
    with job_lock(tmp_path):
        assert verify_staged(tmp_path, {})[1]["items"][original.id]["status"] == "rejected"
        for index in (1, 2, 3):
            copy = original.model_copy(update={"stem": f"{original.stem} {index}"})
            save_json(fixed, copy.model_dump())
            status = verify_staged(tmp_path, {})[1]["items"][original.id]
            expected = "E_REVISION_REQUIRED" if index < 3 else "E_RETRY_LIMIT"
            assert status["diagnostics"][0]["code"] == expected
        assert len(status["revisions"]) == 3


def test_audit_reply_requires_current_hash(tmp_path):
    from denken3.audit import BlindResponse, audit_key, record_response

    job, out = tmp_path / "job", tmp_path / "out"
    generate(job)
    report = run(job, out)
    manifest = json.loads((out / f"{report['exam']}.json").read_text())
    items, _, _, _ = verify_staged(job, manifest["definition"]["rules"])
    ref = manifest["definition"]["items"][0]
    response = BlindResponse(question="Q1", audit_input_hash=audit_key(ref["hashes"]),
                             independent_answer=[1], reasoning="test stub", defects=["fixture"], confidence="low")
    result = record_response(manifest, response, items)
    assert result["technical_outcome"] == "review_required"
    assert result["approval_status"] == "audit_pending"
    with pytest.raises(ValueError, match="does not match"):
        record_response(manifest, response.model_copy(update={"audit_input_hash": "0" * 64}), items)
    items[ref["id"]].result["hashes"]["figure"] = "0" * 64
    with pytest.raises(ValueError, match="currently verified"):
        record_response(manifest, response, items)
