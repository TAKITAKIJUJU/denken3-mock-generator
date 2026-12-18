"""Public synthetic examples only, with an independent unit/answer bridge."""
import copy
import random
import pytest
import sympy as s

from denken3.engine_foundation import bank_ac, bank_electronics, full_families, law_facility, power_calc
from denken3.engine_foundation.practical_projection import project_document
from denken3.engine_foundation.practical_working import T, number, power_working, render


@pytest.mark.parametrize('kind',sorted(power_calc.F))
def test_all_power_frame_samples_work_in_learner_units(kind):
    frame=power_calc.F[kind]
    for raw in frame.samples:
        answers,_=power_calc._author(kind,raw)
        for i in range(len(frame.prompts)):
            explanation=power_working(kind,i,raw,answers)
            assert 'SI単位' not in explanation and '86400' not in explanation
            assert any(mark in explanation for mark in (' = ',' ≈ '))
            # The code generating learner's expression must not silently print
            # a scaled/rescaled but false identity, even on the dependent part.
            with pytest.raises(ValueError,match='independent SI'):
                power_working(kind,i,raw,tuple(z+1 for z in answers))


def test_daily_load_uses_identical_kilowatt_hour_basis_and_correct_answer():
    raw=(450,10,180);aa,_=power_calc._author('dist_daily',raw)
    assert aa==(s.Rational(13,20),)
    form=power_working('dist_daily',0,raw,aa)
    assert '(450 × 10 + 180 × 14) ÷ (24 × 450) = 0.650' in form
    assert 'kW' in form and ' h' in form and '36000' not in form


def test_ratios_and_grouping_do_not_round_or_drop_denominators():
    assert number(s.Rational(1,3))=='1/3'
    assert number(s.Rational(-1,8))=='−0.125'
    assert render(T(1)/(T(2)*3),1,'',s.Rational(1,6),'実測')=='実測：1 ÷ (2 × 3) ≈ 0.167。'


@pytest.mark.parametrize('kind',sorted(full_families.SPEC))
def test_all_extension_families_have_unit_checked_numeric_working(kind):
    _,_,inputs=full_families.SPEC[kind]
    raw=[p[0] for p in inputs]
    ans,_,steps=full_families._author(kind,raw)
    ref,_=full_families._reference(kind,raw)
    assert s.simplify(ans-ref)==0
    assert any(mark in steps[-1] for mark in (' = ',' ≈ '))


def test_physical_coil_values_use_prompt_prefix_and_opamp_current_is_in_engineering_units():
    case=bank_ac.make_case('parallel_resonance',random.Random(5),0)
    steps=bank_ac.author(case)[2]
    assert 'µF' in steps[1] and 'mH' in steps[1] and '1/' not in steps[1].split(' に ')[1]
    case=bank_electronics.make_case('npn_divider',random.Random(2),0)
    steps=bank_electronics.author(case)[2]
    assert 'kΩ' in steps[0] and any('µA' in x for x in steps)
    assert all('kohm' not in x and 'uA' not in x for x in steps)


def test_law_mixed_unit_efficiency_uses_kw_both_sides_and_depends_on_unrounded_copper_loss():
    x=list(map(s.Rational,(420,1650,55,40)))
    step=law_facility._working('transformer',1,x)
    assert '40 + 0.42 + 1.65 × (55/100)²' in step and '× 1000' not in step
    answer=law_facility._alternative('transformer',1,x)[0]
    assert answer==40/(40+x[0]/1000+(x[1]/1000)*(x[2]/100)**2)


def test_projection_preserves_every_non_step_field_does_not_modify_source_and_rejects_wrong_key():
    frame=power_calc.F['dist_daily'];raw=frame.samples[0]
    a,_=power_calc._author('dist_daily',raw)
    row={'kind':'pw_dist_daily','params':dict(zip(map(str,range(3)),map(str,raw))),
         'stem':frame.given.format(*raw)+frame.prompts[0][1],'exact_answer':str(a[0]),'gates_passed':True,
         'choices':[{'id':'dummy'}], 'answer_id':'dummy','svg':'test-sentinel','steps':['why','old','result']}
    orig={'items':[row]}; frozen=copy.deepcopy(orig)
    new,stats=project_document(orig)
    assert orig==frozen and stats['checked']==stats['changed']==1
    assert {**new['items'][0],'steps':row['steps']}==row
    assert project_document(new)[0]==new
    bad=copy.deepcopy(orig);bad['items'][0]['exact_answer']='0'
    with pytest.raises(ValueError,match='source key'):project_document(bad)
