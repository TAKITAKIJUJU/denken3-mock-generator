import hashlib,json,random,subprocess,sys
from collections import Counter
from pathlib import Path
from ..display import fmt
from .engine import block,GROUPS,recipe
from ..quality import linked
from .verify import compute
from ... import knowledge_engine as ke
from ...check_engines import save,schema

def cross_check(kernel,rows):
    if hashlib.sha256(kernel.read_bytes()).hexdigest()!='8b5c81a42b895bdd4deb8d7dcf10a4ab066edfedf0e849ce0d928d252abe8b4d':
        raise ValueError('W3 pin')
    inputs=[]
    for row in rows:
        u,r,h,l,c=row['parts'][0]['givens']
        inputs.append(json.dumps(dict(model='series_rlc_v1',quantity='I_rms',circuit='V(+a,-0);R(a,b);L(b,c);C(c,0)',
            phasor='+jwt',reference='a->b',amplitude='rms',places=9,U=[u,'V'],R=[r,'Ω'],L=[l,'mH'],C=[c,'uF'],f=[h,'Hz'])))
    out=subprocess.check_output([sys.executable,'-I',str(kernel)],input=('\n'.join(inputs)+'\n').encode())
    for row,line in zip(rows,out.splitlines(),strict=True):
        q=row['parts'][0];v=json.loads(line)
        assert v['status']=='PASS' and fmt(v['rounded_A'])+' A'==q['choices'][q['answer']-1]

def run(kernel):
    r=random.Random(20270101)
    rows=[]
    for group in GROUPS:
        for f in group:
            for i in range(10):
                pos=[1+(i+j*2)%5 for j in range(len(recipe(f,r)[2]))]
                row=block(f,r,pos)
                linked(row,compute)
                for p in row['parts']:schema(p)
                rows.append(row)
    cross_check(kernel,[x for x in rows if x['family']=='series'])
    parts=ke.theory_parts('data/past_exams/theory.jsonl')
    bank=[]
    for topic in sorted({p['topic'] for p in parts}):
        for i in range(20):
            q=ke.theory_question(parts,topic,i,i%2==0)
            ke.audit_theory(parts,q)
            schema(q);bank.append(q)
    assert len(bank)==180
    save('data/knowledge_parts/theory_parts.jsonl',parts)
    save('data/generated/theory_calculations.jsonl',rows)
    save('data/generated/theory_knowledge.jsonl',bank)
    print('PASS',len(rows),sum(len(x['parts']) for x in rows),len(bank),Counter(p['origin'] for p in parts))
if __name__=='__main__':run(Path(sys.argv[1]))
