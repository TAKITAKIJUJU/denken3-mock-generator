"""Isolated original-candidate practice assembly: balanced or unavailable."""
from collections import Counter
from importlib.util import find_spec
import os
import random

import pytest

from denken3.engine_foundation.bank_assembly import assemble


@pytest.fixture(autouse=True)
def _profile():
    if find_spec("ortools") is None:
        if os.environ.get("V25_REQUIRE_ALL") == "1":
            pytest.fail("required v2.5 dependency missing: ortools")
        pytest.skip("optional v2.5 profile not installed")


def bank(n=7):
    return [
        dict(id=f"{domain}-{i}", domain=domain, kind=f"family-{i % 4}",
             target=f"quantity-{i % 3}", answer_index=i % 5, status="PASS",
             case_fingerprint=f"case:{domain}:{i}")
        for domain in ("electronics", "ac") for i in range(n)
    ]


def test_two_disjoint_balanced_sets_stable_under_shuffle():
    rows = bank()
    lookup = {r["id"]: r for r in rows}
    result = assemble(rows)
    assert result["status"] == "PASS"
    assert result["evidence"]["solver_status"] == "OPTIMAL"
    seen = set()
    for domain, ids in result["sets"].items():
        assert len(ids) == 5 and len(set(ids)) == 5 and seen.isdisjoint(ids)
        seen.update(ids)
        chosen = [lookup[i] for i in ids]
        assert all(r["domain"] == domain for r in chosen)
        kinds = Counter(r["kind"] for r in chosen)
        assert len(kinds) >= 3 and max(kinds.values()) <= 2
        assert len({r["target"] for r in chosen}) >= 3
        assert max(Counter(r["answer_index"] for r in chosen).values()) <= 2
    random.Random(9).shuffle(rows)
    assert assemble(rows) == result


@pytest.mark.parametrize("change", [
    {"status": "HOLD"}, {"status": "UNAVAILABLE"}, {"status": "candidate"},
    {"status": "candidate", "gates_passed": 1}, {"status": None},
])
def test_one_missing_gate_does_not_create_partial_sets(change):
    rows = bank(5)
    rows[0].update(change)
    result = assemble(rows)
    assert result["status"] == "UNAVAILABLE" and not result["sets"]
    assert result["reason"] == "INSUFFICIENT_ELIGIBLE_POOL"


def test_explicit_gate_summary_accepted():
    rows = bank(5)
    for row in rows:
        row.update(status="candidate", gates_passed=True)
    assert assemble(rows)["status"] == "PASS"


@pytest.mark.parametrize("field,constant", [
    ("kind", "same"), ("target", "same"), ("answer_index", 0),
    ("case_fingerprint", "same"), ("series_fingerprint", "same"),
])
def test_no_fake_diversity_or_known_equivalent_cases(field, constant):
    rows = bank(5)
    for row in rows[:4]:
        row[field] = constant
    result = assemble(rows)
    assert result["status"] == "UNAVAILABLE" and not result["sets"]
    assert result["reason"] == "INFEASIBLE_BALANCE"


def test_same_numeric_skill_pair_rejected_despite_distinct_ids_cases_and_series():
    rows = bank(5)
    rows[0].update(kind=rows[1]["kind"], target=rows[1]["target"], series_fingerprint="variant-a")
    rows[1].update(series_fingerprint="variant-b")
    assert assemble(rows)["reason"] == "INFEASIBLE_BALANCE"


def test_case_cannot_appear_in_both_sets():
    rows = bank(5)
    rows[0]["case_fingerprint"] = rows[5]["case_fingerprint"]
    assert assemble(rows)["reason"] == "INFEASIBLE_BALANCE"


def test_duplicate_id_even_across_hold_and_pass_is_ambiguous():
    rows = bank()
    rows.append(dict(rows[0], status="HOLD"))
    assert assemble(rows)["reason"] == "DUPLICATE_ID"


@pytest.mark.parametrize("change", [{"answer_index": True}, {"answer_index": 5},
                                    {"case_fingerprint": ""}, {"domain": "power"}])
def test_malformed_pass_evidence_fails_closed(change):
    rows = bank()
    rows[0].update(change)
    assert assemble(rows)["reason"] == "INVALID_PASS_ROW"
