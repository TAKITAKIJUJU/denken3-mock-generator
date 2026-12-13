"""Isolated, spoiler-free C and D gates. No approvals, registry or credentials."""
from copy import deepcopy
from dataclasses import replace
import json

import pytest

from denken3 import phase2_review as review


@pytest.fixture(scope="module")
def examples():
    return {key: review.stage_variant(key) for key in review.CASES}


def test_representative_coverage_follows_sitting_not_submission_order(examples):
    summary, rows = review.check_representatives(dict(reversed(examples.items())))
    assert list(rows) == ["A1", "A5", "A12", "B15", "B16", "B17", "B18"]
    assert summary["validated"] == 7 and summary["total"] == 18
    assert summary["missing"] == ["A2", "A3", "A4", "A6", "A7", "A8", "A9", "A10", "A11", "A13", "A14"]
    assert not summary["fullSyntheticSitting"] and summary["realDelivery"] == "HOLD"
    assert summary["realSourceCoverage"] == "not_measured"
    assert len({r["origin"]["sourceVersion"] for r in rows.values()}) == len(rows)
    assert len({r["origin"]["recipeVersion"] for r in rows.values()}) == len(rows)
    assert {r["method"] for r in rows.values()} == {"case", "parameters"}
    for slot, row in rows.items():
        assert row["origin"]["status"] == "synthetic-match" and row["origin"]["position"] == slot
        assert row["changes"] and row["skills"]
        assert set(row["components"]) == {"body", "figures", "explanation", "scoring"}
    # Changed conditions need not change the correct option's ordinal.
    original = review.stage_variant("A12", seed=1)
    assert original.question["parts"][0]["correct"] == examples["A12"].question["parts"][0]["correct"]
    assert review.check_representatives({})[0]["validated"] == 0


@pytest.mark.parametrize("field", ["sitting", "position", "item", "sourceVersion", "recipeVersion", "status"])
def test_stale_or_false_source_binding(examples, field):
    sample = examples["A1"]
    with pytest.raises(ValueError, match="origin_mismatch"):
        review.verify_variant("A1", replace(sample, origin={**sample.origin, field: "other"}))


def test_no_fallback_or_relabelled_substitute(examples):
    with pytest.raises(ValueError, match="unmodelled_slot"):
        review.check_representatives({"A2": examples["A1"]})
    with pytest.raises(ValueError, match="origin_mismatch"):
        review.check_representatives({"B17": examples["B18"]})
    disguised = replace(examples["B18"], origin=examples["B17"].origin)
    with pytest.raises(ValueError, match="recipe_mismatch"):
        review.verify_variant("B17", disguised)
    for slot in ("A1", "A12", "B15"):
        with pytest.raises(ValueError, match="condition_change_missing"):
            review.verify_variant(slot, review.stage_variant(slot, seed=1))
    with pytest.raises(ValueError, match="condition_change_missing"):
        review.verify_variant("A1", replace(examples["A1"], changes=("other",)))


@pytest.mark.parametrize("field", ["choices", "lines", "rationales", "correct", "formula", "points"])
def test_projected_b_part_is_bound(examples, field):
    sample = deepcopy(examples["B18"])
    sample.question["parts"][1][field] = None
    with pytest.raises(ValueError, match="projection_mismatch"):
        review.verify_variant("B18", sample)


def test_solver_scoring_and_figure_rechecked(examples):
    broken = deepcopy(examples["B15"])
    broken.question["figure"] = ""
    with pytest.raises(ValueError, match="verification_failed"):
        review.verify_variant("B15", broken)
    broken = deepcopy(examples["B16"])
    broken.item.parts[1].expected = "0"
    with pytest.raises(ValueError, match="verification_failed"):
        review.verify_variant("B16", broken)
    broken = deepcopy(examples["B17"])
    broken.item.parts[0].points += 1
    with pytest.raises(ValueError, match="slot_shape"):
        review.verify_variant("B17", broken)
    broken = deepcopy(examples["A12"])
    broken.item.parts[0].choices[0].rationale = "stale"
    with pytest.raises(ValueError, match="verification_failed"):
        review.verify_variant("A12", broken)


def test_private_review_pack_has_two_routes_and_no_release(tmp_path):
    report = review.prepare_review(tmp_path)
    pack = json.loads((tmp_path / "phase2-private-review.json").read_text())
    assert pack["report"] == report
    assert report["D"]["count"] == 18 and report["D"]["topics"] == 9
    assert report["D"]["minutes"] == 90 and report["D"]["realDelivery"] == "HOLD"
    assert report["D"]["review"] == "pending"
    assert len(pack["fixed"]["components"]) == 18 and len(pack["fixed"]["routes"]) == 2
    for route in pack["fixed"]["routes"]:
        assert route["graded"] == 20 and route["maximum"] == 100
        assert sum(route["counts"]) == 20 and max(route["counts"]) <= 8
        assert route["longestRun"] < 3 and not route["warnings"]
    assert len(pack["variants"]) == 7 and len(pack["dependencies"]) == 3
    assert all(key not in json.dumps(report) for key in (
        "stem", "figure", "correct", "answer", "choices", "rationale", "seed", "counts", "skills"))
    assert not any((tmp_path / file).exists() for file in ("catalog.json", "signature", "exam.html"))
    (tmp_path / "blind.html").write_text("stale")
    with pytest.raises(ValueError, match="blind_projection"):
        review.check_fixed_pack(tmp_path)
