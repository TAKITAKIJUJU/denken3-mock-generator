from copy import deepcopy
from fractions import Fraction as F
from hashlib import sha256
import pytest
from denken3.engine_foundation import power_second_a as p

@pytest.mark.parametrize('y',[F(1,200),F(1,25),F(7,100),F(13,100)])
def test_independent_dry_balance(y):
    fuel=F(2-y,2-10*y)
    assert p.exact_air(y)==fuel
    assert F(2)*fuel-2==y*(10*fuel-1)

@pytest.mark.parametrize('k',[F(1,20),F(1,10),F(1,4),F(1,2)])
def test_grounded_chain_against_drop_recurrence(k):
    drops=[F(1)]
    twice=1+k;drops.append(twice);drops.append(twice+k*(1+twice))
    assert p.exact_string(k)==sum(drops)/(3*max(drops))

@pytest.mark.parametrize('func,arg',[(p.exact_air,0),(p.exact_air,F(1,5)),(p.exact_air,F(-1,10)),(p.exact_string,0),(p.exact_string,-1)])
def test_bad_network_or_exhaust_held(func,arg):
    with pytest.raises(ValueError,match='HOLD'):func(arg)

def _receipt():
    xs=[{'n':88,'stem':'synthetic diagnostic','svg':'','options':list('abcde'),'correct':'b'}]
    return xs,dict(sha256=sha256(p.canonical(p.learner(xs))).hexdigest(),independent_run_no_answer_access=True,
                   solutions=[dict(number=88,choice1=2,reason='independently derived')])

def test_unseen_review_binds_image_and_display_order():
    xs,receipt=_receipt();p.check_blind(xs,receipt)
    for key,value in [('svg','changed'),('options',list('abced')),('correct','d')]:
        altered=deepcopy(xs);altered[0][key]=value
        with pytest.raises(ValueError,match='HOLD'):p.check_blind(altered,receipt)

@pytest.mark.parametrize('field,value',[('choice1',True),('choice1',0),('reason',''),('number',3)])
def test_reject_incomplete_or_misaligned_review(field,value):
    xs,receipt=_receipt();receipt['solutions'][0][field]=value
    with pytest.raises(ValueError,match='HOLD'):p.check_blind(xs,receipt)

def test_task_contract():
    assert sorted(p.SLOTS)==list(range(1,12))+[13,14] and len({v[0] for v in p.SLOTS.values()})==13
    assert sum(v[2][0]=='C' for v in p.SLOTS.values())==2

def test_semantic_workcode_cannot_be_used_on_another_position():
    g=dict(kind='p2a_'+p.SLOTS[1][0],domain=p.SLOTS[1][1],section='A',parts=[{'target':'p2a_'+p.SLOTS[1][0]}],number=1)
    assert p.work_code(g)=='K2'
    g['number']=8
    with pytest.raises(ValueError,match='HOLD'):p.work_code(g)

def numeric_case():
    # Non-bank synthetic dry-product fraction; only independent-model invariants are tested.
    from denken3.engine_foundation.bank_engineering import format_choice
    val=p.exact_air(F(1,25));right=format_choice(val,'gain')
    return {'n':2,'stem':'1：4; 4.00 %','options':['0.700','0.900',right,'1.60','2.00'],'correct':right}

def test_numeric_projection_rechecked():
    x=numeric_case();assert p.check_numeric(x)==p.exact_air(F(1,25))
    y=deepcopy(x);y['options'][0]='0.901'
    with pytest.raises(ValueError,match='HOLD'):p.check_numeric(y)
    z=deepcopy(x);z['stem']=z['stem'].replace('4.00','8.00')
    with pytest.raises(ValueError,match='HOLD'):p.check_numeric(z)
