import random
import pytest
from tools.specialist.generators.compound import POWER, THEORY, block, verify
from tools.specialist.generators.quality import Hold,linked,check

@pytest.mark.parametrize("family", POWER+THEORY)
def test_compound(family):
    for seed in range(50):
        keys=[seed%5+1,seed//5%5+1]
        row=block(family,random.Random(seed),keys)
        linked(row,verify)
        assert [q['answer'] for q in row['parts']]==keys
        for q in row['parts']:
            with pytest.raises(Hold,match='boundary'):
                check(q,1.2345,q['unit'])
            with pytest.raises(Hold,match='result'):
                check(q|dict(explanation='式'),1,q['unit'])
        row['parts'][1]['stem']+='123'
        with pytest.raises(Hold,match='leak'):
            linked(row,verify)
