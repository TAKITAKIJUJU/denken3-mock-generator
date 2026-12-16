import pytest
from tools.specialist.generators.display import fmt,check_display
from tools.specialist.generators.verify import Hold
from tools.specialist.knowledge_engine import natural

def test_significant():
    assert [fmt(x) for x in (12,1200,12345.1,0.012341,-144.24)]==['12','1200','12350','0.01234','-144.2']
    for v in ('12345','0.12345','-1.2345','NaN'):
        with pytest.raises(Hold):fmt(v)
    assert natural('非零の値')=='0でない値'

def test_numeric_result_required():
    q=dict(stem='(a) の値を使う。',unit='A',choices=[f'{i} A' for i in range(1,6)],answer=1)
    for explanation in ('式のみ','結果 = 1 A。'):
        with pytest.raises(Hold):check_display(q|dict(explanation=explanation))
