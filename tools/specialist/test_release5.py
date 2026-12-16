import random
from collections import Counter
import pytest
from tools.specialist.associations import BANK,match
from tools.specialist.release5 import balance,verify_text,view
from tools.specialist.generators import profile
from tools.specialist.generators.quality import linked,Hold

@pytest.mark.parametrize('f',profile.MODELS)
def test_profile_solver(f):
    for seed in range(20):
        row=profile.single(f,random.Random(seed),seed%5+1)
        linked(row,profile.verify)
        row['parts'][0]['givens'][0]+=1
        with pytest.raises(Hold):linked(row,profile.verify)

def test_matching():
    for topic in BANK:
        for key in range(1,6):
            r=random.Random(key)
            q=match(topic,r)
            rows=[dict(parts=[q],number=1,section='A')]
            balance(rows,r,Counter([key]))
            verify_text(q,'@','power',[])
            paper=dict(subject='power',minutes=90,maximum=100,choose_one=[],status='candidate',style='B',rows=rows)
            assert set(view(paper)['rows'][0]['parts'][0])=={'stem','choices','marks'}
