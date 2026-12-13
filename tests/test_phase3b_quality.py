from fractions import Fraction as F
from hashlib import sha256
import json

import pytest

from denken3.phase3b_quality import compare, freeze, nearest

BLIND = b"synthetic sample"
EXPERT = b"expert sample"


def _sample(**changes):
    return dict({"unit": "fixture-a", "pick": 4, "work": "private derivation",
                 "skills": ["conversion", "boundary"], "transformations": 2, "branches": 1,
                 "arithmetic": 3, "diagram": "absent", "distractors": "plausible",
                 "cue": "none-seen", "estimate_seconds": 125}, **changes)


def _reading(**changes):
    return dict({"unit": "fixture-a", "expected": 4, "rationale": "consistent",
                 "option_reasons": 5, "conditions": "stated", "units": "consistent",
                 "note": "private finding"}, **changes)


def _freeze(*rows, reviewer="internal"):
    return freeze("law-d", BLIND, sha256(EXPERT).hexdigest(), author="maker",
                  reviewer=reviewer, sample=list(rows) or [_sample()])


def _compare(pair, *, blind=BLIND, expert=EXPERT, readings=None):
    return compare(*pair, blind=blind, expert=expert,
                   readings=[_reading()] if readings is None else readings)


def test_display_interval_unordered_and_affine_bound():
    positions = [F(29), F(-10), F(0), F(17), F(71)]
    assert nearest(positions, F(9), F(22)) == 4
    for a, b in [(9, 23), (-5, 0), (-100, 100), (22, 24)]:
        with pytest.raises(ValueError, match="ambiguous"):
            nearest(positions, F(a), F(b))


def test_display_domain_refuses_rounded_duplicates_and_inverted_uncertainty():
    v = [F(i) for i in range(5)]
    for vals, a, b in [(v[:4], F(1), F(1)), (v, F(2), F(1)), (v, 0.1, F(1)),
                       (v[:-1] + [F(1)], F(1), F(1))]:
        with pytest.raises(ValueError, match="domain"):
            nearest(vals, a, b)


def test_all_agree_is_never_approval_or_calibration():
    r = _compare(_freeze())
    assert r["agreed"] == 1 and r["requires_attention"] == 0
    assert r["eligibility"] == "HOLD" and not r["external_approval"]
    assert r["approval"] == "pending" and not r["difficulty_proxy"]["measured"]
    assert r["difficulty_proxy"]["sample_estimated_seconds"] == 125
    for text in ("private derivation", "private finding", "fixture-a", "expected", "pick"):
        assert text not in json.dumps(r)


def test_missing_or_unreliable_evidence_cannot_silently_pass():
    for row in [_sample(pick=None), _sample(distractors="weak"), _sample(cue="uncertain"),
                _sample(skills=["rule", "rule"]), _sample(pick=True), _sample(work=" ")]:
        with pytest.raises(ValueError):
            _freeze(row)
    with pytest.raises(ValueError):
        _freeze(reviewer="maker")
    with pytest.raises(ValueError):
        _freeze(_sample(), _sample())


def test_frozen_record_binding_covers_body_and_expert():
    data, fingerprint = _freeze()
    with pytest.raises(ValueError, match="changed"):
        _compare((data + b" ", fingerprint))
    with pytest.raises(ValueError, match="version"):
        _compare((data, fingerprint), blind=b"other order")
    with pytest.raises(ValueError, match="version"):
        _compare((data, fingerprint), expert=b"other key")
    with pytest.raises(ValueError, match="order"):
        _compare((data, fingerprint), readings=[_reading(unit="fixture-b")])


def test_sibling_mismatch_and_defect_preserved_even_with_correct_pick():
    receipt = _freeze(_sample(), _sample(unit="fixture-b"), _sample(unit="fixture-c", pick=None,
                      concern="missing condition"))
    r = _compare(receipt, readings=[_reading(option_reasons=4), _reading(unit="fixture-b", expected=1),
                                 _reading(unit="fixture-c")])
    assert (r["agreed"], r["disagreed"], r["unresolved"]) == (1, 1, 1)
    assert r["requires_attention"] == 3 and r["all_five_reasons"] == 2
    with pytest.raises(ValueError, match="size"):
        _compare(receipt)
