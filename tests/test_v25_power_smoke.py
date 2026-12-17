"""Explicit six-library optional profile: run with requirements-v25.txt installed."""
from decimal import Decimal
from importlib.util import find_spec
import os
from math import hypot, sqrt

import pytest
from hypothesis import example, given, settings, strategies as st

from denken3.engine_foundation import power_smoke as foundation


def require_optional(package):
    """Skip only true absences on the base profile; never hide broken imports."""
    if find_spec(package) is None:
        if os.environ.get("V25_REQUIRE_ALL") == "1":
            pytest.fail(f"required v2.5 dependency missing: {package}")
        pytest.skip(f"optional v2.5 dependency missing: {package}")


def test_pint_voltage_and_dimension_guard():
    from pint import DimensionalityError
    u = foundation.units()
    v = foundation.voltage_drop(2 * u.kiloampere, 30 * u.milliohm)
    assert v.magnitude == Decimal(60) and v.to("kilovolt").magnitude == Decimal("0.06")
    with pytest.raises(DimensionalityError):
        foundation.voltage_drop(2 * u.kilovolt, 30 * u.milliohm)


def test_sympy_mutation_and_degenerate_example():
    x = foundation.sympy_mutation()
    assert (x["correct_W"], x["mutant_number"]) == (18, 6)
    assert x["same_when_i1"] is True  # a distractor collision, not an admissible choice


@settings(max_examples=64, derandomize=True, database=None)
@given(limit=st.integers(1, 10**9), delta=st.integers(-1, 1))
@example(limit=1, delta=-1)
@example(limit=1, delta=0)
@example(limit=1, delta=1)
def test_hypothesis_exact_boundary(limit, delta):
    result = foundation.threshold_band(limit + delta, limit)
    assert result == {-1: "within", 0: "within", 1: "over"}[delta]


def test_threshold_domain_errors():
    for value in (-1, True, 0.5):
        with pytest.raises(ValueError):
            foundation.threshold_band(value, 10)


def test_ortools_exam_budget_and_unsat():
    require_optional("ortools")
    x = foundation.assemble()
    assert x["status"] in ("OPTIMAL", "FEASIBLE")
    assert len(x["ids"]) == len(set(x["ids"])) == 17
    assert sum([4, 5, 6, 7][i % 4] for i in x["ids"]) == x["minutes"] <= 90
    assert all(sum(i % 3 == k for i in x["ids"]) >= 3 for k in range(3))
    assert foundation.assemble(30) == {"status": "infeasible"}


def test_pandapower_voltage_flow_and_short_circuit():
    require_optional("pandapower")
    x = foundation.radial_grid()
    # Independent receiving-end equation, three-phase total power, line-line volts.
    r, reactance, p, vs = 2, 0.2, 100_000, 20_000
    term = vs**2 - 2*r*p
    vr = sqrt((term + sqrt(term**2 - 4*(r*r+reactance**2)*p*p))/2)
    assert x["drop_V"] == pytest.approx(vs - vr, abs=1e-5)
    assert 0.99 < x["voltage_pu"] < 1 and x["loss_MW"] > 0
    assert x["source_MW"] == pytest.approx(0.1 + x["loss_MW"], abs=1e-10)
    # Independent Thevenin estimate for this no-transformer, balanced bolted fault.
    cmax = 1.1
    zs = cmax * 20**2 / 1000
    xs = zs / hypot(1, 0.1)
    ik = cmax * 20 / (sqrt(3) * hypot(r + 0.1*xs, reactance + xs))
    assert x["ikss_kA"] == pytest.approx(ik, rel=1e-5)


def test_rapidfuzz_synthetic_lexical_evidence():
    require_optional("rapidfuzz")
    a = "系統Aの電圧を比較する"
    assert foundation.similarity(a, a) == 100
    assert 0 < foundation.similarity(a, "系統Bの電圧を比較する") < 100
    assert foundation.similarity(a, "期限と届出") < foundation.similarity(a, "系統Bの電圧を比較する")
