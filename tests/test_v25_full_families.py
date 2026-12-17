"""Synthetic-only regression tests; no past problem or private corpus is required."""
from itertools import combinations
import re
import random

import pytest
import sympy as s
from hypothesis import given, settings, strategies as st

from denken3.engine_foundation.full_families import (
    SPEC, KINDS, make_extension, generate_extensions, _author, _reference)
from denken3.engine_foundation.full_family_blind import solve_visible
from denken3.engine_foundation.bank_engineering import format_choice, parse_choice, too_close
from denken3.engine_foundation.theory_bank import _format_learner_five

# Only a synthetic local fixture for the gate contract. Private run uses the real 579.
MOCK=('単体試験専用の架空比較文。',)*579


@pytest.fixture(scope='module')
def records():
    return {r['kind']:r for r in generate_extensions(20261218,MOCK)}


@pytest.mark.parametrize('kind',KINDS)
def test_new_skill_end_to_end(kind,records):
    x=records[kind]
    assert x['status']=='candidate' and x['gates_passed']
    assert set(x['gates'])=={'independent','rounded_five','past_similarity','peer_similarity','blind','svg'}
    assert not any(t in x['stem'] for t in ('問い:','回路型:','条件:','_'))
    assert re.search(r'<svg\b',x['svg'])
    # Same answer, even when the five rows are presented in a different order.
    assert solve_visible({'stem':x['stem'],'choices':x['choices'][::-1]})==x['answer_id']
    with pytest.raises(ValueError):
        solve_visible({'stem':x['stem'],'choices':x['choices'],'solution':x['answer_id']})


@pytest.mark.parametrize('kind',KINDS)
def test_visible_corruption_fails_closed(kind,records):
    x=records[kind]
    with pytest.raises(ValueError):
        solve_visible({'stem':x['stem'].replace('。','；',1),'choices':x['choices']})
    wrong=[dict(c) for c in x['choices']];wrong[0]['text']=wrong[1]['text']
    with pytest.raises(ValueError,match='spacing'):
        solve_visible({'stem':x['stem'],'choices':wrong})


@pytest.mark.parametrize('kind,ex,expected',[
 ('cap_series_voltage',(2,8,10),8),('cap_share_voltage',(2,8,10),2),
 ('flux_ramp_emf',(120,4,12),40),('motional_emf',(120,15,3),s.Rational(54,1000)),
 ('loaded_divider',(12,2,4,4),6),('match_power',(24,2),72),
 ('delta_active_power',(200,20),6000),('star_line_current',(120,10),4*s.sqrt(3)),
 ('ammeter_shunt',(40,4,20),10),('voltmeter_multiplier',(200,2,6),2800)])
def test_author_and_physical_oracle(kind,ex,expected):
    assert s.simplify(_author(kind,ex)[0]-expected)==0
    result,method=_reference(kind,ex)
    assert s.simplify(result-expected)==0
    assert method.startswith(('lcapy','sympy_field'))


@pytest.mark.parametrize('kind',KINDS)
@settings(max_examples=9,deadline=None)
@given(data=st.data())
def test_rounding_spacing_including_ranges(kind,data):
    _,target,g=SPEC[kind];v=[data.draw(st.sampled_from(vals)) for vals in g]
    ans,wrong,_=_author(kind,v)
    # A recipe may correctly HOLD when four sufficiently distinct mistakes are
    # unavailable. The published UI must never pull them in via a fallback.
    try:choices,ix,_,_=_format_learner_five(ans,wrong,random.Random(1),target)
    except ValueError as err:
        assert 'four sufficiently separated' in str(err);return
    vals=[x['text'] for x in choices]
    assert all(not too_close(x,y,target) for x,y in combinations(vals,2))
    assert vals[ix]==format_choice(ans,target)


def test_corpus_shape_and_similarity_rejection(records):
    with pytest.raises(ValueError):make_extension('match_power',2,())
    x=records['match_power']
    assert make_extension('match_power',20261218,(x['stem'],)*579)['hold']['stage']=='past_similarity'
    assert make_extension('match_power',20261218,MOCK,(x['stem'],))['hold']['stage']=='peer_similarity'


def test_no_imaginary_resistance_alternative(records):
    x=records['ammeter_shunt'];options=[dict(c) for c in x['choices']];options[1]['text']='10.0 + j4.00 Ω'
    with pytest.raises(ValueError,match='real'):
        solve_visible({'stem':x['stem'],'choices':options})


def test_voltmeter_high_ratio_has_enough_credible_choices():
    ans,wrong,_=_author('voltmeter_multiplier',(100,1,9));choices,ix,_,_=_format_learner_five(ans,wrong,random.Random(10),'z_ohm')
    assert len(choices)==5 and parse_choice(choices[ix]['text'],'z_ohm')==8900
