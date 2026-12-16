"""Theory assembly. The two alternative pairs have equal scoring weight."""
from collections import Counter
import random
from .engine import block
from ... import knowledge_engine as ke
from ..verify import Hold

def build(seed,count):
    from ...generate_mock_batch import validate,balance
    parts=ke.theory_parts('data/past_exams/theory.jsonl')
    batch=[]
    rng=random.Random(seed)
    rotation=list(range(1,6));rng.shuffle(rotation)
    for i in range(count):
        r=random.Random(seed+i)
        extra=[rotation[(2*i+j)%5] for j in range(2)]
        # Independent alternative positions, balanced across each five-paper batch.
        other=[rotation[(2*i+j+2)%5] for j in range(2)] if count%5==0 else extra[::-1]
        for _ in range(80):
            rows=[]
            # Five key positions, four each on either scored route.
            keys=list((Counter({k:4 for k in range(1,6)})-Counter(extra)).elements())
            r.shuffle(keys)
            if keys[-1]==keys[-2]==keys[-3]:continue
            names=['静電気','dielectric','電磁気','force','bridge','parallel_dc',
                   r.choice(['rl','rc']),'resonance','delta','過渡現象','電子理論',
                   'induction',r.choice(['shunt','multiplier']),'yd',
                   'series','star','meters',r.choice(['invert','noninvert'])]
            try:
                for n,f in enumerate(names,1):
                    if not f.isascii():
                        q=ke.theory_question(parts,f,r.getrandbits(60),r.choice([True,False]))
                        row=dict(family=f,parts=[q])
                    else:
                        pos=other if n==18 else extra if n==17 else [keys.pop() for _ in range(2 if n>14 else 1)]
                        row=block(f,r,pos)
                    row.update(number=n,section='A' if n<=14 else 'B')
                    rows.append(row)
                balance(rows,r,Counter({j:4 for j in range(1,6)})+Counter(other))
                paper=dict(subject='theory',minutes=90,maximum=100,choose_one=[17,18],
                           status='candidate',seed=seed+i,rows=rows)
                validate(paper)
                for row in rows:
                    for q in row['parts']:
                        if q['kind']=='knowledge':ke.audit_theory(parts,q)
                batch.append(paper)
                break
            except Hold:continue
        else:raise Hold('theory assembly')
    return parts,batch
