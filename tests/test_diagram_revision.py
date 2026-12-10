"""Shared geometry and terminology regressions from the r2 blind review."""

import json

import pytest

from denken3.audit import BlindResponse, record_response
from denken3.circuits import SVG, circuit_geometry, diagram, solve, validate_markup
from denken3.exam import ROOT, answer_position_warnings
from denken3.job import generate, run, verify_staged
from denken3.models import Position, Route, hashes
from denken3.recipes import build_numeric
from denken3.verify import verify


@pytest.mark.parametrize("recipe", ["rl-loop", "series-parallel"])
def test_reference_node_does_not_draw_earth(recipe):
    item = build_numeric(recipe, 15)
    circuit = item.circuit
    before = diagram(circuit)
    baseline = solve(circuit)
    circuit.ground = "supply"
    assert diagram(circuit) == before
    assert solve(circuit) == baseline
    circuit.ground_symbol = "gnd"
    after = diagram(circuit)
    assert after != before
    assert solve(circuit) == baseline
    plain = item.model_copy(deep=True)
    plain.circuit.ground_symbol = None
    assert hashes(plain, before, {})["problem_core"] == hashes(item, after, {})["problem_core"]
    assert hashes(plain, before, {})["figure"] != hashes(item, after, {})["figure"]


@pytest.mark.parametrize("recipe, part_terms", [
    ("rl-loop", ("実効値", "平均消費電力")),
    ("series-parallel", ("電流の大きさ", "消費電力")),
])
def test_circuit_terms_and_symbol_labels(recipe, part_terms):
    item = build_numeric(recipe, 32)
    circuit = item.circuit
    _, plans = circuit_geometry(circuit)
    assert all((a[0] == b[0]) != (a[1] == b[1])
               for _, points, *_ in plans for a, b in zip(points, points[1:]))
    root = validate_markup(diagram(circuit), SVG, "svg")
    labels = ["".join(e.itertext()) for e in root.iter(f"{{{SVG}}}text")]
    assert len(labels) == len(circuit.components)
    assert all(any(text.startswith(comp.id.upper() + " = ") for text in labels) for comp in circuit.components)
    assert not any("rms" in label or label in ("+", "−") for label in labels)
    for term, part in zip(part_terms, item.parts, strict=True):
        assert term in part.prompt
    if recipe == "series-parallel":
        assert all("平均" not in part.prompt and "実効" not in part.prompt for part in item.parts)
    assert verify(item, {})["status"] == "audit_pending"


def test_reject_diagonal_crossed_and_ambiguous_routes():
    circuit = build_numeric("series-parallel", 15).circuit
    diagonal = circuit.model_copy(deep=True)
    del diagonal.routes["r3"]
    with pytest.raises(ValueError, match="orthogonal"):
        diagram(diagonal)

    crossing = circuit.model_copy(deep=True)
    crossing.routes["r3"] = Route(bends=[Position(x=4, y=2)], symbol_segment=1)
    crossing.label_locations["r3"] = "top"
    with pytest.raises(ValueError, match="wires cross or overlap"):
        diagram(crossing)

    label = circuit.model_copy(deep=True)
    label.label_locations["r3"] = "bottom"
    with pytest.raises(ValueError, match="beside"):
        diagram(label)

    label = circuit.model_copy(deep=True)
    label.components[2].value = "12345678.12345678"
    with pytest.raises(ValueError, match="overlap"):
        diagram(label)


def test_r2_blind_responses_are_historical_only(tmp_path):
    job, out = tmp_path / "job", tmp_path / "out"
    old = json.loads((ROOT / "output/phase0-r2.json").read_text())
    path = ROOT / "jobs/phase0/audits/phase0-r2-gemini-neon/response.json"
    replies = [BlindResponse.model_validate(raw) for raw in json.loads(path.read_text())]
    assert len(replies) == 4 and sum(len(r.independent_answer) for r in replies) == 6
    generate(job)
    report = run(job, out)
    new = json.loads((out / f"{report['exam']}.json").read_text())
    rules = new["definition"]["rules"]
    entries, *_ = verify_staged(job, rules)
    for reply in replies:
        with pytest.raises(ValueError, match="stale checker"):
            record_response(old, reply, entries)
        with pytest.raises(ValueError, match="fixed blind-review input"):
            record_response(new, reply, entries)
    assert all(entry.result["status"] == "audit_pending" for entry in entries.values())


def test_answer_positions_flag_edits_without_reordering(tmp_path):
    rules = json.loads((ROOT / "config/exam_rules.json").read_text())["technical_prototype"]
    generate(tmp_path)
    entries, *_ = verify_staged(tmp_path, rules)
    for entry in entries.values():
        for part in entry.item.parts:
            part.choices.sort(key=lambda c: c.id != part.answer)
    prior = [[c.id for c in part.choices] for entry in entries.values() for part in entry.item.parts]
    warnings = answer_position_warnings(rules, entries)
    assert all(codes == ["W_ANSWER_POSITION_CONCENTRATION", "W_ANSWER_POSITION_RUN"]
               for codes in warnings.values())
    assert set(warnings) == set(rules["select_one"])
    assert prior == [[c.id for c in part.choices] for entry in entries.values() for part in entry.item.parts]
