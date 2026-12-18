"""Genuine display projection and guarded candidate selection; no exam corpus in Git."""
from copy import deepcopy

import pytest

from denken3.engine_foundation import theory_breadth as tb
from denken3.engine_foundation.full_family_blind import solve_visible
from denken3.engine_foundation.workload_calibration import _code


SYNTHETIC = ("Temporary fictional comparison passage for unit testing.",) * 579


@pytest.fixture(scope="module")
def slot():
    return {"section": "A", "kind": "flux_ramp_emf", "domain": "magnetism", "number": 5,
            "choice_group": None, "parts": [{"answer_index": 4, "points": 5}]}


def test_actual_driver_inserts_a_different_solved_problem_in_the_same_position(slot):
    frozen = deepcopy(slot)
    out = tb._standard_magnetic_substitute(slot, (), SYNTHETIC, {})
    p, = out["parts"]
    assert slot == frozen
    assert out["number"] == slot["number"] and out["domain"] == slot["domain"]
    assert out["source_type"] == "calculation" and out["section"] == "A"
    assert _code(out) == "C2" and p["kind"] == out["kind"] != slot["kind"]
    assert p["points"] == 5 and p["answer_index"] == slot["parts"][0]["answer_index"]
    assert solve_visible({"stem": p["stem"], "choices": p["choices"]}) == p["answer_id"]
    assert p["gates_passed"] is True and len(p["steps"]) >= 3


def test_no_renumber_or_reword_escape_from_the_peer_gate(slot, monkeypatch):
    actual = tb.make_extension("series_aiding_inductance", 20261221, SYNTHETIC)
    monkeypatch.setattr(tb, "make_extension", lambda *args: deepcopy(actual))
    peer = {**actual, "id": "distinct-id", "case_fingerprint": "distinct-case"}
    with pytest.raises(ValueError, match="HOLD: no independently checked"):
        tb._standard_magnetic_substitute(slot, (peer,), SYNTHETIC, {})


def test_missing_corpus_or_incorrect_section_is_not_rebuilt(slot):
    with pytest.raises(ValueError, match="HOLD: incompatible"):
        tb._standard_magnetic_substitute(slot, (), (), {})
    with pytest.raises(ValueError, match="HOLD: incompatible"):
        tb._standard_magnetic_substitute({**slot, "section": "B"}, (), SYNTHETIC, {})
