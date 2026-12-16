"""Private end-to-end tests run only when the private parts have been built."""
from copy import deepcopy
from pathlib import Path
import json
import pytest
from tools.specialist.generate_mock_batch import assemble, validate, Hold

@pytest.fixture(scope='module')
def paper():
    path=Path('data/knowledge_parts/power_parts.jsonl')
    if not path.exists():
        pytest.skip('requires private power parts')
    parts=list(map(json.loads,path.open()))
    first=assemble(parts,20270101)
    assert first==assemble(parts,20270101)
    return first

def test_score_frame(paper):
    assert len(validate(paper))==20
    assert sum(p['marks'] for r in paper['rows'] for p in r['parts'])==100
    for i in (14,16):
        assert '(a) の値' in paper['rows'][i]['parts'][1]['stem']

@pytest.mark.parametrize('mutation',['marks','reuse','count','answer','givens','units','statement'])
def test_bad_paper(paper,mutation):
    changed=deepcopy(paper)
    rows=changed['rows']
    q=rows[4]['parts'][0]
    if mutation=='marks':q['marks']=10
    if mutation=='reuse':rows[1]['family']=rows[0]['family']
    if mutation=='count':rows.pop()
    if mutation=='answer':q['answer']=q['answer']%5+1
    if mutation=='givens':q['givens'][0]+=1
    if mutation=='units':q['choices'][0]+=' X'
    if mutation=='statement':
        a=rows[0]['parts'][0]
        a['answer']=a['answer']%5+1
    with pytest.raises(Hold):validate(changed)

@pytest.mark.parametrize('case',['order','leak','duplicate'])
def test_numeric_gate(paper,case):
    bad=deepcopy(paper)
    a,b=bad['rows'][14]['parts']
    if case=='order':a['choices'].reverse()
    if case=='duplicate':a['choices'][1]=a['choices'][0]
    if case=='leak':b['stem']='(a) '+a['choices'][a['answer']-1]+b['stem']
    with pytest.raises(Hold):validate(bad)

def test_theory_choice_and_carry():
    from tools.specialist.generators.theory import build
    from tools.specialist.generate_mock_batch import grade
    if not Path('data/past_exams/theory.jsonl').exists():
        pytest.skip('requires private catalog')
    _,papers=build(20270101,1)
    p=papers[0]
    all_answers={(r['number'],i):q['answer'] for r in p['rows'] for i,q in enumerate(r['parts'],1)}
    for selected in (17,18):
        assert grade(p,all_answers,selected)==100
        missing={a:b for a,b in all_answers.items() if a[0]!=selected}
        assert grade(p,missing,selected)==90
    for bad in (None,16,19):
        with pytest.raises(Hold):grade(p,all_answers,bad)
    p['rows'][14]['parts'][1]['givens']=list(range(5))
    with pytest.raises(Hold):validate(p)
