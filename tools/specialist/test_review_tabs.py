import pytest
from tools.specialist.review_tabs import attach

def test_pilot_and_fallback():
    papers=[{str(i):{'correct':1} for i in range(20)} for _ in range(12)]
    notes={k:dict(easy=['意味'],tactical=['標準','手順','注意']) for k in papers[0]}
    attach(papers[0],notes)
    assert all(x['tabs']==notes[k] and x['correct']==1 for k,x in papers[0].items())
    assert all('tabs' not in x for p in papers[1:] for x in p.values())

@pytest.mark.parametrize('bad',['事したがって','。。','手順','{{x}}','123456'])
def test_reject_bad_review(bad):
    keys={str(i):{} for i in range(20)}
    with pytest.raises(ValueError):
        attach(keys,{k:dict(easy=[bad],tactical=['標準','手順','注意']) for k in keys})

def test_structured_review():
    from tools.specialist.review_tabs import validate_sections
    reasons=['根拠'+str(i) for i in range(5)]
    key=dict(rationales=reasons,formula='')
    easy=dict(goal='目的',originalHint='導入',steps=[dict(idea='考え方')],
              choice_reason=reasons[:],conclusion='結論',checks=['確認'])
    combat=dict(priority='標準',first_glance_cues=['手がかり'],
                combat_steps=[dict(step=1,action='整理'),dict(step=2,action='判定')],
                conditions_and_risks=dict(valid_conditions='条件',error_risks='注意'),
                transfer_to_unseen='応用',what_you_can_ignore=[],fallback_if_blocked='')
    data=dict(easy=easy,tactical=combat)
    validate_sections(key,data)
    for change in (dict(checks=['。。']),dict(choice_reason=reasons[::-1]),dict(goal='整理')):
        with pytest.raises(ValueError):
            validate_sections(key,data|dict(easy=easy|change))
    with pytest.raises(ValueError):
        validate_sections(key,data|dict(tactical=combat|dict(combat_steps=[])))
