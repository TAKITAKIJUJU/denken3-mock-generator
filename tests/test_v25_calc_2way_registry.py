"""Integrated regression of synthetic authoring data; no books or private cases."""
import itertools
from collections import Counter
import pytest
from denken3.engine_foundation import full_families as theory_registry, power_calc as power_registry
from denken3.engine_foundation import twoway_calculation as projection
from denken3.engine_foundation import twoway_theory_a, twoway_theory_b, twoway_theory_c
from denken3.engine_foundation import twoway_power_a, twoway_power_b
from test_v25_calc_2way import THEORY, POWER, theory, power


THEORY_ADDED = tuple(sorted(twoway_theory_a.KINDS | twoway_theory_b.KINDS | twoway_theory_c.KINDS))
POWER_ADDED = tuple(sorted(twoway_power_a.KINDS | twoway_power_b.KINDS))


def test_register_all_authoring_families_once():
    for old, groups, real in (
        (THEORY, (twoway_theory_a.KINDS, twoway_theory_b.KINDS, twoway_theory_c.KINDS), theory_registry.SPEC),
        (POWER, (twoway_power_a.KINDS, twoway_power_b.KINDS), power_registry.F),
    ):
        seen = Counter(itertools.chain(old, *groups))
        assert set(seen) == set(real)
        assert all(n == 1 for n in seen.values())


@pytest.mark.parametrize("kind", THEORY_ADDED)
def test_theory_extension_corners_and_middle_have_complete_review(kind):
    grids=theory_registry.SPEC[kind][2]
    for ix in (0,1,-1):
        raw=[col[ix] for col in grids]
        p=theory(kind,raw)
        q=projection.project_calculation_2way(p)
        z=q.pop("explanation2way")
        assert q==p
        assert len([s for s in z["detailed"]["steps"] if "math" in s])>=2


@pytest.mark.parametrize("kind", POWER_ADDED)
def test_power_extension_variation_and_paired_subparts_have_complete_review(kind):
    for raw in power_registry.F[kind].samples:
        for i in range(len(power_registry.F[kind].prompts)):
            p=power(kind,raw,i)
            q=projection.project_calculation_2way(p)
            assert q["answer_index"]==p["answer_index"]
            assert q["exact_answer"]==p["exact_answer"]
            assert len(q["explanation2way"]["detailed"]["steps"])>=2


def test_independent_model_disagreement_is_not_hidden_by_correct_authored_answer(monkeypatch):
    kind="cap_dielectric_voltage"; raw=[c[0] for c in theory_registry.SPEC[kind][2]]
    row=theory(kind,raw)
    monkeypatch.setattr(theory_registry,"_reference",lambda *x:(0,"intentional-negative-control"))
    with pytest.raises(ValueError,match="^HOLD:2WAY_INDEPENDENT_RESULT$"):
        projection.project_calculation_2way(row)


def test_power_b_subpart_semantics_are_bound_not_only_numeric_unit():
    kind="feeder_pair"
    row=power(kind,power_registry.F[kind].samples[0],1)
    row["target"]="vout"
    with pytest.raises(ValueError,match="^HOLD:2WAY_TARGET$"):
        projection.project_calculation_2way(row)


def test_power_authoring_opt_in_keeps_legacy_shape_and_both_verified_subparts():
    stems=tuple("合成・語形比較の対照 "+str(i) for i in range(539))
    original=power_registry.generate_power_groups(42,stems)
    holds=[]
    converted=power_registry.generate_power_groups(42,stems,holds=holds,require_2way=True)
    assert len(converted)==len(power_registry.F)
    assert len(original)==len(converted)
    assert any(g['dependency']['verified'] and len(g['parts'])==2
               for g in converted if g.get('dependency'))
    for old,new in zip(original,converted,strict=True):
        assert old['id']==new['id']
        assert old.get('dependency')==new.get('dependency')
        for p,q in zip(old['parts'],new['parts'],strict=True):
            assert "explanation2way" not in p
            assert q['gates']['explanation2way']=="validated"
            assert all(q[name]==p[name] for name in ['answer_id','answer_index','exact_answer','choices','points'] if name in p)


def test_theory_authoring_opt_in_composes_with_visible_and_independent_checks():
    stems=tuple("合成・理論の語形比較対照 "+str(i) for i in range(579))
    k="cap_dielectric_voltage"
    old=theory_registry.make_extension(k,41,stems)
    new=theory_registry.make_extension(k,41,stems,require_2way=True)
    assert old['status']==new['status']=='candidate'
    assert "explanation2way" not in old
    assert new['gates']['explanation2way']=='validated'
    assert new['gates']['independent']=='exact_match'
    assert new['answer_id']==old['answer_id'] and new['choices']==old['choices']
