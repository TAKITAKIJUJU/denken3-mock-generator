"""Public synthetic tests; no private corpus bytes or original exam material."""
from copy import deepcopy
from itertools import combinations
from xml.etree import ElementTree as ET

import pytest
import sympy as s

from denken3.engine_foundation import power_calc as pc
from denken3.engine_foundation.bank_engineering import format_choice,too_close

# Test fixture is NOT a lexical benchmark; real private build enforces byte pin.
FIX=tuple(f'架空の語彙照合位置 {i}' for i in range(539))

@pytest.fixture(scope='module')
def bank():
    holds=[];rows=pc.generate_power_groups(20261218,FIX,holds=holds)
    assert not holds
    return {g['kind'][3:]:g for g in rows}

@pytest.mark.parametrize('kind',sorted(pc.F))
def test_each_display_and_all_alternate_parameters(kind,bank):
    f=pc.F[kind];g=bank[kind];assert len(g['parts'])==len(f.prompts)
    for raw in f.samples:
        answers,p=pc._author(kind,raw)
        for i,(target,question,_) in enumerate(f.prompts):
            stem=f.given.format(*raw)+('\n' if len(f.prompts)>1 else '')+question
            model,part,unit,visible=pc._parse({'stem':stem,'choices':[]})
            assert (model,part,unit)==(kind,i,target)
            assert pc._balance(model,part,visible).equals(answers[i])
            assert len(pc._mutations(kind,i,answers[i],p))>=5
    for p in g['parts']:
        view={key:deepcopy(p[key]) for key in ['stem','choices']}
        assert pc.solve_blind(view)==p['answer_id']
        view['choices'].reverse()
        assert pc.solve_blind(view)==p['answer_id']
        assert all(not too_close(a['text'],b['text'],p['unit_target']) for a,b in combinations(p['choices'],2))
        assert len(p['distractor_reasons'])==4 and p['verification']['pint']
        if p['svg']:
            from tools.v25_theory_cbt_svg import project
            assert ET.fromstring(project(p['svg'])).get('role')=='img'

def test_seed_replay_and_corpus_refusal(bank):
    same=pc.generate_power_groups(20261218,FIX)
    assert same==list(bank.values())
    with pytest.raises(ValueError):pc.generate_power_groups(31,FIX[:-1])

def test_repeat_of_past_stem_is_hold(bank):
    g=bank['dist_dc'];past=(g['parts'][0]['stem'],)+FIX[1:]
    holds=[];rows=pc.generate_power_groups(20261218,past,holds=holds)
    assert g['kind'] not in {r['kind'] for r in rows}
    assert any(r['kind']=='dist_dc' and 'lexical' in r['reason'] for r in holds)

@pytest.mark.parametrize('defect',['wrong_voltage_unit','lost_normal_solution','nonexistent_normal_solution','no_unique_choice','near_choice','internal_key'])
def test_visible_only_corruptions(bank,defect):
    p=bank['feeder_pair']['parts'][0]
    v={n:deepcopy(p[n]) for n in ('stem','choices')}
    if defect=='wrong_voltage_unit':v['stem']=v['stem'].replace(' kV',' V')
    elif defect=='lost_normal_solution':v['stem']=v['stem'].replace('受電端は送電端の半分を超える通常電圧で運転する','運転電圧は指定しない')
    elif defect=='nonexistent_normal_solution':
        import re
        v['stem']=re.sub(r'[0-9.]+ MW','999999 MW',v['stem'])
    elif defect=='internal_key':v['answer_id']=p['answer_id']
    else:
        j=p['answer_index'];k=(j+1)%5
        if defect=='no_unique_choice':v['choices'][k]['text']=v['choices'][j]['text']
        else:v['choices'][k]['text']=format_choice(s.Rational(p['exact_answer'])*s.Rational(999,1000),'vout')
    with pytest.raises(ValueError):pc.solve_blind(v)

def test_all_three_dependency_groups(bank):
    pairs=[g for g in bank.values() if g['section']=='B']
    assert len(pairs)==3
    for g in pairs:
        a,b=g['parts']
        assert a['params']==b['params'] and a['target']!=b['target']
        assert a['stem'].splitlines()[0]==b['stem'].splitlines()[0]==g['shared_stem']
        assert g['dependency']==dict(basis='exact_unrounded',verified=True,**{'from':'a','to':'b'})
    result=pc.feeder_sparse(10_000.,2.,4_500_000.)
    assert result['sparse_lu_solves']>0
    assert result['receiving_v']==pytest.approx(9000,rel=1e-10)
    assert result['loss_w']==pytest.approx(500000,rel=1e-10)
