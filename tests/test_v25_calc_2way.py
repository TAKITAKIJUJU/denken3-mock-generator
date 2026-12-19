"""Original synthetic parameter snapshots. No external samples or past corpus."""
import copy
import random
import pytest
import sympy as s
from hypothesis import given, settings, strategies as st
from denken3.engine_foundation import full_families as fam, power_calc as pw, bank_ac, bank_electronics as el
from denken3.engine_foundation.bank_engineering import format_choice
from denken3.engine_foundation.bank_learner import render_learner
from denken3.engine_foundation.practical_projection import project_calculation_2way, project_document
from denken3.engine_foundation.twoway_calculation import _ac,_theory,_power,_electronics
from denken3.engine_foundation.explanation2way import validate_explanation2way
from denken3.engine_foundation.practical_working import T


THEORY=('cap_series_voltage','cap_share_voltage','cap_charge_current_ramp','voltmeter_multiplier','ammeter_shunt',
        'ammeter_true_res','voltmeter_true_res','delta_active_power','star_line_current','loaded_divider')
POWER=('water_net','hydro_pump','hydro_cf','dist_daily','line_loss','sub_copper','dist_dc','steam_input',
       'sub_ct','sub_tap','turbine_pair','heat_pair')


def evidence(part,expected,target):
    ix=2; key=format_choice(expected,target)
    scale=abs(expected) if expected else s.Integer(1)
    labels=[format_choice(expected+scale*q,target) if q else key for q in (1,2,0,3,4)]
    return dict(part,status='candidate',gates_passed=True,answer_index=ix, answer_id=str(ix),
                exact_answer=str(expected),choices=[{'id':str(i),'text':v} for i,v in enumerate(labels)],steps=['fixture'])


def theory(k,raw):
    expected=fam._author(k,raw)[0];target=fam.SPEC[k][1]
    return evidence(dict(kind=k,target=target,params={'x'+str(i):str(n) for i,n in enumerate(raw)},
                         stem=fam._stem(k,raw)),expected,target)


def power(k,raw,i=0):
    f=pw.F[k];t=f.prompts[i][0];z=pw._author(k,raw)[0][i]
    semantic={'turbine_pair':('generator_terminal_p','net_export_p'),'heat_pair':('steam_shaft_p','generator_terminal_p')}.get(k,[q[0] for q in f.prompts])[i]
    return evidence(dict(kind='pw_'+k,target=semantic,unit_target=t,params={str(i):str(n) for i,n in enumerate(raw)},
        stem=f.given.format(*raw)+('\n' if len(f.prompts)>1 else '')+f.prompts[i][1]),z,t)


@pytest.mark.parametrize('k',THEORY)
def test_each_theory_recipe_verifies_against_independent_reference(k):
    raw=[a[0] for a in fam.SPEC[k][2]]
    z=fam._reference(k,raw)[0]
    part=theory(k,raw)
    assert str(z)==part['exact_answer'] or s.simplify(z-fam._author(k,raw)[0])==0
    assert project_calculation_2way(part)['explanation2way']['kind']=='calculation'


@pytest.mark.parametrize('k',POWER)
def test_all_declared_power_frames_each_prompt_and_sample(k):
    for raw in pw.F[k].samples:
        for i,(target,_,_) in enumerate(pw.F[k].prompts):
            part=power(k,raw,i)
            pk,pi,_,pv=pw._parse({key:part[key] for key in ('stem','choices')})
            z=pw._balance(pk,pi,pv)
            assert s.simplify(z-pw._author(k,raw)[0][i])==0
            assert project_calculation_2way(part)['explanation2way']['fast']['steps'][-1].startswith('選ぶ値は')


@pytest.mark.parametrize('kind',sorted(bank_ac.TARGETS))
def test_ac_targets_checked_against_independent_solver(kind):
    for j in range(3):
        c=bank_ac.make_case(kind,random.Random(11),j)
        ans=bank_ac.author(c)[0]; assert s.simplify(ans-bank_ac.verify(c))==0
        assert project_calculation_2way(evidence(dict(c,stem=render_learner(c)),ans,c['target']))


@pytest.mark.parametrize('kind',sorted(el.SCHEMA))
def test_electronic_targets_from_actual_case(kind):
    for j in range(len(el.SCHEMA[kind][1].split())):
        c=el.make_case(kind,random.Random(3),j); ans=el.author(c)[0];assert s.simplify(ans-el.verify(c))==0
        p=evidence(dict(c,stem=render_learner(c)),ans,c['target'])
        if kind=='opamp_noninv' and c['target']=='iin':
            with pytest.raises(ValueError,match='ZERO_INPUT'):project_calculation_2way(p)
        else:assert project_calculation_2way(p)


@given(st.sampled_from((100,150,200)),st.sampled_from((1,2,3)),st.sampled_from((5,6,9)))
@settings(max_examples=12,deadline=None)
def test_exact_input_and_kohm_bridge(r,ig,v):
    p=theory('voltmeter_multiplier',(r,ig,v)); orig=copy.deepcopy(p)
    result=project_calculation_2way(p)
    eq=[row['math'] for row in result['explanation2way']['detailed']['steps']]
    assert eq[0].startswith(f'R = {v} ÷ {ig} ') and eq[1].startswith(f'Rg = {r} ÷ 1000 ')
    assert eq[-1].endswith(' kΩ') and p==orig


def test_real_kwh_working_and_post_submission_opt_in():
    p=power('dist_daily',(450,10,180))
    result,stats=project_document({"items":[p],"mode":"practice"},two_way=True)
    eq=[r['math'] for r in result['items'][0]['explanation2way']['detailed']['steps']]
    assert eq[0]=='tb = 24 − 10 = 14.0 h' and eq[-1]=='u = E ÷ Emax = 0.650'
    assert '36000' not in str(eq) and 'explanation2way' not in p and stats['explanation2way_checked']==1


@pytest.mark.parametrize('key,val',[('exact_answer','INVALID'),('answer_id','4'),('gates_passed',False),
    ('status','HOLD'),('stem','changed'),('target','p_w'),('kind','missing-family')])
def test_tampering_blocks_without_content_leak(key,val):
    p=theory('voltmeter_multiplier',(100,2,6));p[key]=val
    with pytest.raises(ValueError,match='^HOLD:2WAY_'):project_calculation_2way(p)


def test_no_explanation_fabricated_from_knowledge_key():
    p=power('dist_daily',(450,10,180));p['knowledge']=True
    with pytest.raises(ValueError):project_document({"items":[p],"mode":"practice"},two_way=True)


def test_only_optional_generator_switch_holds_unwritten_route():
    p=theory('flux_ramp_emf',(80,2,12))
    unknown={**p,'kind':'synthetic_unwritten_route'}
    with pytest.raises(ValueError,match='2WAY_FAMILY'):
        project_document({"items":[unknown],"mode":"practice"},two_way=True)
    assert 'explanation2way' not in project_document([p])[0][0]
    written,_=project_document({"items":[p],"mode":"practice"},two_way=True)
    assert written['items'][0]['explanation2way']['kind']=='calculation'



@pytest.mark.parametrize('payload',[None,[],{}, {'items':[],'mode':'original'},
    {'items':[{}],'mode':'practice'},{'items':[{'parts':[]}],'mode':'annual_partial'},
    {'items':[{'parts':[{'status':'candidate','answer_index':0}]}],'mode':'practice'},
    {'items':[{'choices':[],'parts':[]}],'mode':'original'},{'mode':'past','items':[{}]}])
def test_strict_document_holds_malformed_shapes(payload):
    with pytest.raises(ValueError):project_document(payload,two_way=True)


def test_review_policy_applies_all_subparts_and_preserves_order():
    a=power('water_net',(85,5,8)); b=power('line_loss',(2,80));d={'mode':'original','items':[{'parts':[a,b]}]}
    ans,audit=project_document(d,two_way=True)
    assert audit['checked']==2 and ans['explanationPolicy']=='explanation-2way/v1'
    assert [p['kind'] for p in ans['items'][0]['parts']]==[a['kind'],b['kind']]
    assert 'explanationPolicy' not in d
    d['items'][0]['parts'].append({'kind':'broken','answer_index':0})
    with pytest.raises(ValueError):project_document(d,two_way=True)


def test_knowledge_without_legacy_steps_needs_actual_display_order_and_polarity():
    from copy import deepcopy
    p=power('line_loss',(2,80));p.pop('steps')
    # Generic editorial fixture only, no existing source passages or questions.
    p['explanation2way']={'schema':'explanation-2way/v1','kind':'knowledge','select':'false',
        'fast':{'look':'条件の対象を読む。','steps':['対象外の記述を一つ探す。'],'shortcut':'単位の換算は不要。','conditions':'対象の範囲が明記されている。','pitfalls':'すべてが同じ条件とは限らない。'},
        'detailed':{'intuition':'対象をグループに分けて考える。','symbols':[],'steps':[{'text':'各行の条件を照合する。'}]},
        'choices':[{'index':i,'correct':i!=2,'reason':f'合成事例 {i+1} の対象範囲と照合した。','correction':None if i!=2 else '対象外の範囲を取り除く。'} for i in range(5)]}
    d={'mode':'annual_partial','items':[{'source_type':'knowledge','parts':[p]}]}
    got,stats=project_document(d,two_way=True);assert stats['knowledge_checked']==1 and 'steps' not in got['items'][0]['parts'][0]
    pp=deepcopy(p);pp['answer_index']=1;pp['answer_id']=pp['choices'][1]['id']
    d['items'][0]['parts']=[pp]
    with pytest.raises(ValueError):project_document(d,two_way=True)


def test_paired_target_and_parameter_shape_are_bound_independently_of_stored_text():
    p=power('heat_pair',pw.F['heat_pair'].samples[0],0)
    p['target']='generator_terminal_p'
    with pytest.raises(ValueError,match='HOLD:2WAY_TARGET'):project_calculation_2way(p)
    p=theory('voltmeter_multiplier',(100,2,6));p['params']['unexpected']='irrelevant'
    with pytest.raises(ValueError,match='HOLD:2WAY_PARAMETERS'):project_calculation_2way(p)


@pytest.mark.parametrize('k,v',[('coil',(40,2,'1/100')),('cell',(2,3,5,'3/2')),('load',(120,12,6,8))])
def test_actual_annual_record_shape_uses_visible_blind_and_forward_not_legacy_values(k,v):
    from denken3.engine_foundation import theory_annual as annual
    raw=tuple(map(s.Rational,v));z=annual._solve(k,raw);stem=annual._content(k,raw,z)[0];t=annual.KINDS[k][1]
    p=evidence({'kind':k,'target':t,'stem':stem},z,t);del p['exact_answer']
    p['evidence']=dict(independent="exact-forward-response",blind="display-only-unique",rounding="3sf-pairwise-2pct",
                       changed_parameters=2,source_answer_changed=True)
    doc={'mode':'annual_partial','items':[{'parts':[p]}]}; ans,stats=project_document(doc,two_way=True)
    assert stats['checked']==1 and ans['explanationPolicy']=='explanation-2way/v1'
    p['evidence']['source_answer_changed']=False
    with pytest.raises(ValueError,match='ANNUAL_EVIDENCE'):project_document(doc,two_way=True)
