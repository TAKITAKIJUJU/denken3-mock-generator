from copy import deepcopy
import pytest
from denken3.engine_foundation.annual_workload import AXES, Result, assess_pair, assess_set, digest

S, V = digest('source'), digest('variant')
P = 'power:synthetic:annual:1'

def pair():
    return [dict(sha=h,position=P,parts=[{k:['observed'] for k in AXES}]) for h in (S,V)]

def run(a,b):
    return assess_pair(a,b,source_sha=S,variant_sha=V,position=P)

def test_symmetric_no_empirical_claim():
    assert run(*pair()) == Result('STRUCTURE_MATCH', (), 'UNMEASURED')

@pytest.mark.parametrize('axis', AXES)
def test_check_every_dim_and_shortcuts(axis):
    a,b=pair(); b['parts'][0][axis]=['different']
    assert run(a,b)==Result('HOLD',(f'1:{axis}-drift',))

@pytest.mark.parametrize('bad',[None,[],{},[''],1,['not reviewed']])
def test_unreviewed_or_invalid_never_matches(bad):
    a,b=pair(); b['parts'][0]['operations']=bad
    assert run(a,b).status == 'REVIEW'

def test_digest_identity_and_role():
    a,b=pair(); b['sha']=S; assert run(a,b).status=='HOLD'
    a,b=pair(); b['position']=P+'2'; assert run(a,b).status=='HOLD'

def test_b_chain_part_count_and_precedence():
    a,b=pair(); b['parts']+=deepcopy(b['parts']);assert run(a,b).status=='HOLD'
    a,b=pair(); del a['parts'][0]['cases']; b['parts'][0]['dependency']=['from-a']
    assert run(a,b).status=='HOLD'

def test_set_complete_and_missing():
    r=run(*pair()); assert assess_set({P:r},required_positions=[P])=='STRUCTURE_MATCH'
    assert assess_set({P:r},required_positions=[P,'other'])=='HOLD'
    assert assess_set({P:r},required_positions=[P,P])=='HOLD'
    assert assess_set({},required_positions=[])=='HOLD'
    assert assess_set({P:Result('REVIEW',())},required_positions=[P])=='HOLD'

@pytest.mark.parametrize('exact,printed,valid',[
    ('3/20','0.7',False), ('179/22','8.1',True), ('8.15','8.1',False),
    ('8.1007','8.10',True), ('8.106','8.10',False), ('1.1','1',False),
    ('7/3','7/3',True), ('7/3','8/3',False),
])
def test_source_pinned_display_agreement(exact,printed,valid):
    from denken3.engine_foundation.theory_annual import _source_choice_supported,_num
    assert bool(_source_choice_supported(_num(exact),printed)) is valid

@pytest.mark.parametrize('token',['unknown','unreviewed','unmeasured','pending','none'])
def test_two_unknown_observations_do_not_match(token):
    a,b=pair()
    for x in (a,b): x['parts'][0]['operations']=[token]
    assert run(a,b).status=='REVIEW'

def test_givens_are_not_inflated_or_simplified_away():
    from denken3.engine_foundation.theory_annual import _given_workload,_num
    def v(*x): return tuple(map(_num,x))
    assert _given_workload(v('5.25','0.4'),v('7.25','0.8'))
    assert not _given_workload(v('5.25','0.4'),v('6.5625','0.6'))
    assert not _given_workload(v('5.25','7.35'),v('6','8'))

def archive_fixture():
    from hashlib import sha256
    sitting='theory:fixture:annual'; pdf=b'synthetic paper'; paper=sha256(pdf).hexdigest()
    it={'sitting':sitting,'source_paper':paper,'row':{'number':1,'parts':[{'points':5}]}}
    pkg={'items':[it],'rules':{'sitting':sitting,'slots':[{'number':'1','points':[5]}]}}
    approval={'sitting':sitting,'paperSha':paper,'packageSha':digest(pkg),'state':'active','uses':['C'],
              'policy':'personal_study_approved'}
    s,v=pair(); s['sha']=paper; v['sha']=digest(it); s['position']=v['position']=sitting+':1'
    return ([{'pkg':pkg,'approval':approval}], {sitting:{'positions':[1],'paper_sha':paper,
            'annotations':{'1':{'source':s,'variant':v}}}}, {sitting:pdf})

def test_annual_primary_and_variant_bindings():
    from denken3.engine_foundation.annual_workload import audit_archive
    z,p,b=archive_fixture(); k=next(iter(p))
    assert audit_archive(z,p,paper_bytes=b)[k]['counts']=={'STRUCTURE_MATCH':1}
    b[k]=b'changed paper'
    with pytest.raises(ValueError,match='HOLD'): audit_archive(z,p,paper_bytes=b)

@pytest.mark.parametrize('mutation',['package','archive-duplicate','wrong-policy','unreviewed-slot','wrong-frame','stale-notes'])
def test_faults_never_authorize(mutation):
    from denken3.engine_foundation.annual_workload import audit_archive
    z,p,b=archive_fixture(); k=next(iter(p)); ann=p[k]['annotations']
    if mutation=='package': z[0]['pkg']['items'][0]['extra']='change'
    elif mutation=='archive-duplicate': z.append(z[0])
    elif mutation=='wrong-policy': z[0]['approval']['uses']=[]
    elif mutation=='unreviewed-slot': ann.clear()
    elif mutation=='wrong-frame': p[k]['positions'].append(2)
    else: ann['1']['source']['sha']='0'*64
    try: result=audit_archive(z,p,paper_bytes=b)
    except ValueError as e: assert 'HOLD' in str(e)
    else: assert result[k]['status']=='HOLD'
