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
    key=dict(correct=1,rationales=reasons,formula='')
    easy=dict(goal='目的',originalHint='導入',steps=[dict(idea='考え方')],
              choice_reason=reasons[:],conclusion='正答は①です。',checks=['確認'])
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

@pytest.mark.parametrize('n',range(1,6))
def test_circled_key(n):
    from tools.specialist.japanese import lint_knowledge
    symbol=chr(0x245f+n)
    lint_knowledge(n,'正答は'+symbol+'です。',[])
    for bad in ['合わないはです。','合わない「です。','',symbol+'②','⑤' if n!=5 else '③']:
        with pytest.raises(ValueError):
            lint_knowledge(n,bad,[])

@pytest.mark.parametrize('prefix',['正しい。正しい記述。','正しい。正しい。','誤り。 誤り記述。','誤り。誤り。誤り。'])
def test_verdict(prefix):
    from tools.specialist.japanese import normalize_reason,lint_knowledge
    text=prefix+'根拠。'
    with pytest.raises(ValueError):
        lint_knowledge(1,'①',[text])
    clean=normalize_reason(text)
    assert clean==prefix.split('。')[0]+'。根拠。'
    assert normalize_reason(clean)==clean

def test_build_repairs_legacy_knowledge():
    keys={i:dict(correct=i%5+1,formula='',rationales=['正しい。正しい記述。根拠']*5) for i in range(20)}
    easy=dict(goal='目的',originalHint='導入',steps=[dict(idea='考え方')],
              choice_reason=keys[0]['rationales'],conclusion='合わない「です。',checks=['確認'])
    combat=dict(priority='標準',first_glance_cues=['手がかり'],
                combat_steps=[dict(step=1,action='整理'),dict(step=2,action='判定')],
                conditions_and_risks=dict(valid_conditions='条件',error_risks='注意'),
                transfer_to_unseen='応用',what_you_can_ignore=[],fallback_if_blocked='')
    attach(keys,{i:dict(easy=easy,tactical=combat) for i in keys})
    for i,key in keys.items():
        result=key['tabs']['easy']
        assert chr(0x2460+i%5) in result['conclusion']
        assert result['choice_reason']==['正しい。根拠']*5
