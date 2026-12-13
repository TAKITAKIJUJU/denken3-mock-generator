"""Synthetic controls only. No actual student papers or private inputs."""
from dataclasses import replace
from fractions import Fraction as F
import json

import pytest

from denken3 import phase3b_theory as t


@pytest.mark.parametrize("name", t.FAMILIES)
def test_all_explicit_parameter_tuples_are_solvable_from_visible_projection(name):
    frozen = set()
    for d in t.DOMAIN[name]:
        probe = t._assemble(name, d, 17)
        shown = probe.blind()
        received, exact, index, models, gap = t.solve_blind(name, shown)
        t._diagram_check(name, probe.solution, d, solution=True)
        part, = probe.item.parts
        assert received == d and len(set(exact)) == 5 and len(models) == 5
        assert part.choices[index].id == part.answer
        assert gap > F(1, 100000)
        assert F(part.interval[0]) <= exact[0] <= F(part.interval[1])
        if name == t.CORE:
            assert exact[0].denominator == 1 and all(
                F(text.split()[0]).denominator == 1 for text in shown["parts"][0]["choices"])
        frozen.add(t.digest(shown))
    assert len(frozen) == 12


@pytest.mark.parametrize("name", t.FAMILIES)
def test_replay_all_modes_and_no_blind_key(name):
    p = t.build_probe(name, 123)
    q = t.check_probe(p)
    assert q == t.check_probe(t.build_probe(name, 123))
    assert not q["approved"] and q["status"] == "HOLD"
    assert q["difficulty"]["actualSeconds"] is None
    assert not any(key in json.dumps(p.blind()) for key in ("correct", "model-", "rationale", "seed", "explanation"))


@pytest.mark.parametrize("name,old,new", [
    (t.CORE, "24.00,36.00 24.00,140.00", "24.00,36.00 24.00,120.00"),
    (t.DRIFT, "47.00,64.00", "33.00,64.00"), (t.STEP, "265.00,47.00", "260.00,47.00"),
    (t.STEP, "156.00,90.00", "156.00,89.00"),
])
def test_blind_diagram_reader_does_not_rely_on_text_hash(name, old, new):
    blind = t.build_probe(name, 1).blind()
    assert old in blind["figure"]
    blind["figure"] = blind["figure"].replace(old, new)
    with pytest.raises(ValueError):
        t.solve_blind(name, blind)


@pytest.mark.parametrize("name,old,new", [(t.STEP, "2R", "R"), (t.DRIFT, "左へ", "右へ"),
                                         (t.CORE, "mWb", "Wb"), (t.DRIFT, "×10²⁰", "×10⁻²⁰")])
def test_blind_condition_basis_and_polarity(name, old, new):
    blind = t.build_probe(name, 1).blind()
    blind["stem"] = blind["stem"].replace(old, new)
    with pytest.raises(ValueError, match="displayed"):
        t.solve_blind(name, blind)


@pytest.mark.parametrize("mutation", ["rekey", "rationale", "unit", "formula", "proof", "key-point",
                                     "seed", "unseen", "range", "solution"])
def test_actual_semantic_and_replay_rejection(mutation):
    q = t.build_probe(t.DRIFT, 4)
    part = q.item.parts[0]
    other = next(c for c in part.choices if c.id != part.answer)
    if mutation == "rekey":
        part.answer = other.id
        part.expected = other.value
        part.interval = [other.value]*2
        assert t.numeric_issue(part) is None
    elif mutation == "rationale":
        other.rationale += "?"
    elif mutation == "unit":
        other.unit = "A"
    elif mutation == "formula":
        q = replace(q, formula=(t.convert("I=0"),))
    elif mutation == "proof":
        part.explanation[-1] = "unverified"
    elif mutation == "key-point":
        part.points = 6
    elif mutation == "seed":
        q.item.seed = -1
    elif mutation == "unseen":
        other.value = "0.2"
    elif mutation == "range":
        part.interval = ["0", "99999"]
    else:
        q = replace(q, solution=q.figure)
    with pytest.raises(ValueError):
        t.check_probe(q)


def test_separate_inventory_and_history_preserve_old_skill_semantics():
    before = t.digest(t.fixed.RULES_V4.model_dump())
    _, matrix = t.inventory()
    assert len(matrix) == 48 and len({r["name"] for r in matrix}) == 48
    second = {r["name"] for r in matrix if r["source"] == "second-pass"}
    assert second == set(t.REVIEW) and len(second) == 24
    for record in matrix:
        assert record["evidence"] and record["targets"] and record["skills"] and record["stages"]
        if record["name"] in second:
            with pytest.raises(KeyError):
                t.skills.demand(record["name"])
    assert {r["name"] for r in matrix if r["historyOnly"]} == t.HISTORICAL_ONLY
    assert t.digest(t.fixed.RULES_V4.model_dump()) == before


def test_control_denominators_defer_ambiguous_labels():
    rows, report = t.experiment()
    assert report["syntheticPairs"] == len(rows) == len({r["case"] for r in rows}) == 27
    assert sum(report["prediction"].values()) == 27
    assert sum(report["truth"].values()) == 27
    assert report["falseNegative"] == report["falsePositive"] == 0
    assert report["deferred"]["unknown"] == report["truth"]["unknown"]
    case = {r["case"]: r for r in rows}
    assert case["velocity-sign"]["class"] == "review"
    # An ID change alone is a duplicate, not a new measuring point.
    assert case["unknown-port"]["class"] == "exact" and case["unknown-port"]["hold"]
    base = t.build_probe(t.CORE, 0).item
    other = base.model_copy(deep=True)
    other.parts[0].measurement = "different-branch"
    assert t.screen(base, other)["class"] == "review"
    assert case["unsupported"]["hold"]
    assert case["shared-method-prime"]["enemy"]
    assert case["source-polarity"]["topology"] is False
    assert case["same-formula-different-limit"]["class"] != "distinct"


def test_structures_and_variant_count_are_separate():
    blind, expert = t.theory_packs(0)
    summary = expert["summary"]
    assert len(blind) == len(expert["items"]) == summary["distinctTopics"] == 3
    assert summary["uniqueAlternatives"] > summary["distinctTopics"]
    assert sum(summary["bankPairs"].values()) == 3*(48+2)+3
    assert summary["approved"] == summary["newFixedPapers"] == 0
    assert summary["status"] == summary["novelty"] == summary["realDelivery"] == "HOLD"
    assert summary["catalog"]["scope"] == "absent"
    assert not any(word in json.dumps(summary) for word in ("stem", "solution", "answer", "choices", "explanation"))
    assert not any(word in json.dumps(blind) for word in ("answer", "correct", "expert", "rationale", "seed"))
    for exam, record in zip(blind, expert["items"], strict=True):
        pack = t.prior.Probe(t.Item.model_validate(record["item"]), exam["figure"],
                             record["solutionFigure"], tuple(record["formula"]))
        assert pack.blind() == exam
        assert t.check_probe(pack)["binding"] == record["evidence"]["binding"]
        assert all(pair["class"] not in {"exact", "variant"} for pair in record["pairs"])


def test_finite_selection_and_input_guards():
    for seed in (True, -1, 2**32):
        with pytest.raises(ValueError):
            t.theory_packs(seed)
    for budget in (False, 0, t.LIMIT+1):
        with pytest.raises(ValueError):
            t.select(t.STEP, 1, budget)
    (_, checks), log = t.select(t.CORE, 2**32-1, budget=1)
    assert log["attempts"] == log["limit"] == 1 and log["comparisonBudgetReached"]
    assert checks["status"] == "HOLD"
