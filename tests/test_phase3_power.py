"""Synthetic P3-08 only. Do not load the catalog, sign or promote the fixtures."""
from collections import Counter
from dataclasses import replace
from fractions import Fraction
from itertools import product
import json

import pytest

from denken3 import phase3_power as p
from denken3.exam_session import POWER
from denken3.knowledge.logic import Result
from denken3.models import canonical


def test_inventory_distinguishes_old_family_ids_from_checked_fragments():
    report = p.power_summary(8)
    assert report["status"] == "HOLD" and report["rules_state"] == "provisional"
    assert (report["targets"], report["slots_per_profile"]) == (POWER.targets, len(p.power.SLOTS))
    assert report["representative_slots_per_mode"] == {"C": 4, "D": 4}
    assert report["checked_fragments"] == 8 and report["checked_choices"] == 40
    assert report["complete_papers"] == report["real_source_matches"] == report["approved"] == report["released"] == 0
    coverage = report["coverage"]
    assert set(coverage) == set(p.power.TOPICS.values()) and len(coverage) == 9
    assert all(row["legacy_family_ids"] and row["limits"] for row in coverage.values())
    assert sum(sum(r["legacy_family_ids"].values()) for r in coverage.values()) == len(
        p.power.FAMILIES.keys() | p.power_revision2.FAMILIES.keys() | p.paper_two_power.FAMILIES.keys())
    assert [name for name, row in coverage.items() if row["synthetic_routes"]] == [
        "水力発電", "変電設備", "送電", "配電"]
    assert not any(k in json.dumps(report) for k in ("stem", "choices\": [", "answer", "explanation", "rationale"))


@pytest.mark.parametrize("seed", [0, 1, 2, 2**32-1])
def test_staged_cases_replay_all_choices_and_keep_source_gates(seed):
    cases = p.power_candidates(seed)
    assert len({p.digest(c.hashes) for c in cases}) == 8
    assert Counter((c.mode, c.item.kind) for c in cases) == {
        (m, k): 2 for m in ("C", "D") for k in ("numeric", "knowledge")}
    for case in cases:
        entry = p.verify_power(p.PowerCase.model_validate_json(case.model_dump_json()))
        assert entry.result["status"] == "hold" and case.status == "HOLD"
        assert entry.item.source_refs and case.profile.subject == "power" and case.profile.id != POWER.id
        assert case.profile.required_b == POWER.required_b and not case.profile.optional_b
        assert set(case.hashes) == {"problem_core", "figure", "explanation", "scoring_rule"}
        assert case.evidence["rights"] == case.evidence["specialist"] == case.evidence["real_source"] == "HOLD"
        if case.mode == "C":
            assert case.origin["relation"]["class"] == "variant" and case.origin["changes"]
            assert len(case.origin["source_hash"]) == 64
        else:
            assert "source_hash" not in case.origin and case.origin["novelty"] == "unverified"
        if case.item.kind == "numeric":
            assert len(case.evidence["displayed_W"]) == 5
        else:
            assert case.evidence["numeric"] == "not_applicable"
            assert Counter(case.evidence["claims"].values()) == {"FALSE": 4, "TRUE": 1}


def test_blind_review_projection_omits_private_keys_and_solution_ids():
    blind, review = p.power_packs(91)
    assert [r["review_hash"] for r in review] == [b["review_hash"] for b in blind]
    payload = canonical(blind)
    for key in (b'"id"', b'"answer"', b'"explanation"', b'"expected"', b'"rationale"', b'"correct"',
                b'"evidence"', b'"claims"', b'"source_hash"', b'"case-0"'):
        assert key not in payload
    assert all(len(b["parts"][0]["choices"]) == 5 for b in blind)


def test_all_finite_numeric_pools_preserve_displays_and_si_balances():
    count = 0
    for key, family in p._NUMERIC.items():
        for row in product(*family.pools.values()):
            fixed = replace(family, pools={k: (v,) for k, v in zip(family.pools, row, strict=True)})
            item = p.generate("power", key, fixed, 0, (5,))
            svg = fixed.figure(item.parameters) if fixed.figure else ""
            exact, detail, values = p._solve_display(key, item.stem, svg)
            assert tuple(values[k] for k in family.pools) == row
            assert exact == Fraction(item.parts[0].expected)
            item.parts[0].explanation.extend(detail)
            assert p._numeric_check(key, item, svg)["numeric"] == "pass"
            count += 1
    assert count == 138


def test_physical_boundaries_units_display_rounding_figure_and_wrong_key():
    hydro, line, *_ = p.power_candidates()
    for field, replacement in (("eta", 101), ("loss", 100), ("q", 0)):
        data = hydro.item.parameters | {field: replacement}
        with pytest.raises(ValueError):
            p._solve_display(p._HYDRO, p._NUMERIC[p._HYDRO].stem.format(**data), "")
    with pytest.raises(ValueError, match="unit"):
        p._solve_display(p._HYDRO, hydro.item.stem.replace("m³/s", "m³/h"), "")
    with pytest.raises(ValueError, match="labels"):
        p._solve_display(p._LINE, line.item.stem, line.figure.replace("各線 ", "往復 "))
    for defect in ("wrong-key", "duplicate", "unit", "worked-step", "wrong-result", "no-result", "wrong-parameter"):
        item = hydro.item.model_copy(deep=True)
        part = item.parts[0]
        if defect == "wrong-key":
            part.answer = next(o.id for o in part.choices if o.id != part.answer)
        elif defect == "duplicate":
            part.choices[0].value = part.choices[1].value
        elif defect == "unit":
            part.choices[0].unit = "V"
        elif defect == "worked-step":
            part.explanation[-1] += "?"
        elif defect == "wrong-result":
            part.expected = "0"
        elif defect == "no-result":
            part.expected = None
        else:
            item.parameters["q"] = "1"
        with pytest.raises(ValueError):
            p._numeric_check(p._HYDRO, item, "")


def test_independent_equipment_exception_state_and_invalid_output(monkeypatch):
    assert p._simulate(p._RELAY, ["111", "110", "000"]) == (False, True, False)
    assert p._simulate(p._FAN, ["70", "65", "60", "65"]) == (True, True, False, False)
    case = p._stage("C", p._RELAY, 0)
    for damage in ("polarity", "unknown", "ordering", "wrong-key", "duplicate"):
        changed = case.item.model_copy(deep=True)
        part = changed.parts[0]
        if damage == "polarity":
            part.prompt = part.prompt.replace("正しく", "誤って")
        elif damage == "unknown":
            changed.stem = changed.stem.replace("111", "11?")
        elif damage == "ordering":
            part.choice_columns.reverse()
        elif damage == "wrong-key":
            part.answer = next(c.id for c in part.choices if c.id != part.answer)
        else:
            part.choices[0].text = part.choices[1].text
        with pytest.raises(ValueError):
            p._equipment_check(case.recipe, changed)
    for cause in ("timeout", "resource_limit", "insufficient", "contradiction"):
        monkeypatch.setattr(p, "prove", lambda *args: Result(diagnostic=cause))
        with pytest.raises(ValueError, match=f"HOLD: {cause}"):
            p._equipment_check(case.recipe, case.item)


def test_all_staging_components_are_bound_and_non_authoritative():
    case = p._stage("C", p._LINE, 12)
    for defect in ("origin", "authority", "order", "seed", "profile", "hash", "reason", "position", "mode"):
        changed = case.model_copy(deep=True)
        if defect == "origin":
            changed.origin["source_hash"] = "f"*64
        elif defect == "authority":
            changed.evidence["specialist"] = "PASS"
        elif defect == "order":
            changed.item.parts[0].choices.reverse()
        elif defect == "seed":
            changed.seed += 1
        elif defect == "profile":
            changed.profile.minutes -= 1
        elif defect == "hash":
            changed.hashes["scoring_rule"] = "a"*64
        elif defect == "reason":
            changed.item.parts[0].choices[0].rationale = "?"
        elif defect == "position":
            changed.position = "B15"
        else:
            changed.mode = "D"
        with pytest.raises(ValueError):
            p.verify_power(changed)
    for seed in (-1, True, 1.0, 2**32):
        with pytest.raises(ValueError):
            p.power_candidates(seed)
