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
