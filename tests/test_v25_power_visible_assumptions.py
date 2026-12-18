"""Synthetic public tests. The visible problem, not merely its key, must be defined."""
from dataclasses import replace

import pytest
import sympy as s

from denken3.engine_foundation import power_calc_blind as independent
from denken3.engine_foundation.power_blueprints import F


@pytest.mark.parametrize(("kind", "clause"), [
    ("short_circuit_mva", "理想電源"),
    ("short_circuit_mva", "故障前の線路末端電圧は基準値"),
    ("short_circuit_mva", "同一の基準電圧"),
    ("short_circuit_mva", "リアクタンス"),
    ("short_circuit_mva", "抵抗と並列アドミタンスは無視"),
    ("short_circuit_mva", "線路末端で三相完全短絡"),
    ("line_drop_pf", "遅れ力率"),
    ("line_drop_pf", "線路の並列アドミタンスは無視"),
    ("line_drop_pf", "近似式"),
    ("sub_eff_max", "二次端子電圧を定格値に保"),
    ("sub_eff_max", "無負荷損は一定"),
    ("sub_eff_max", "負荷損は電流の二乗に比例"),
    ("sub_eff_max", "その他の損失はない"),
    ("sub_eff_max", "定格電流以下"),
])
def test_missing_display_assumption_cannot_self_certify(monkeypatch, kind, clause):
    orig = F[kind]
    target, prompt, working = orig.prompts[0]
    assert (orig.given + prompt).count(clause) == 1
    # Alter even the shared grammar: the independent reader must still reject.
    bad = replace(orig, given=orig.given.replace(clause, ""),
                  prompts=((target, prompt.replace(clause, ""), working),))
    monkeypatch.setitem(F, kind, bad)
    view = {"stem": bad.given.format(*bad.samples[0]) + bad.prompts[0][1], "choices": []}
    with pytest.raises(ValueError, match="required visible modelling assumption"):
        independent.solve_blind(view)


def test_efficiency_optimum_at_rated_is_legal():
    p = tuple(map(s.Rational, (200, 10, 10, "0.8")))
    assert independent._balance("sub_eff_max", 0, p) == s.Rational(160, 180)


@pytest.mark.parametrize(("kind", "raw"), [
    ("sub_eff_max", (200, 16, 4, "0.8")),  # optimum would be above the stated domain
    ("sub_eff_max", (200, 4, 16, "1.1")),
    ("line_drop_pf", (2, 4, 66, 33, "1.1")),
    ("line_drop_pf", (2, 4, 66, 33, 1)),  # specified strictly lagging
])
def test_outside_supported_visible_physics(kind, raw):
    with pytest.raises(ValueError):
        independent._balance(kind, 0, tuple(map(s.Rational, raw)))
