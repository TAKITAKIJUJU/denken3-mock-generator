"""Local batch builder. Answer keys and reviewer metadata never enter the question view."""
import argparse,json,random,secrets,sys
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tools.specialist import knowledge_engine as ke
from tools.specialist.generators.calculate import generate
from tools.specialist.generators.verify import certify,Hold,power
from tools.specialist.generators.quality import linked
from tools.specialist.generators.power import block
from tools.specialist.check_engines import save,schema

def balance(rows,r,quota):
    free=[]
    for row in rows:
        for q in row['parts']:
            if q['kind']=='knowledge':free.append(q)
            else:quota[q['answer']]-=1
    if min(quota.values())<0:raise Hold('quota')
    pos=list(quota.elements())
    r.shuffle(pos)
    for q,n in zip(free,pos,strict=True):
        i,j=q['answer']-1,n-1
        for field in ('choices','references','points','reasons'):
            x=q[field];x[i],x[j]=x[j],x[i]
        q['answer']=n
        q['explanation']=' '.join(f'({i}) {s}' for i,s in enumerate(q['reasons'],1))

def validate(paper):
    theory=paper['subject']=='theory'
    rows=paper['rows']
    if len(rows)!=17+theory or len({x['family'] for x in rows})!=len(rows):raise Hold('family')
    if theory and paper.get('edition')!=5 and [x['family'] for x in rows[14:17]]!=['series','star','meters']:raise Hold('required')
    if paper['minutes']!=90 or paper['maximum']!=100:raise Hold('profile')
    keys=[];used=set();points=set()
    for i,row in enumerate(rows,1):
        a=i<=14
        if (row['number'],row['section'],len(row['parts']))!=(i,'A' if a else 'B',1 if a else 2):raise Hold('frame')
        for q in row['parts']:
            if len(set(q["choices"]))!=5:raise Hold("duplicate")
            schema(q)
            if q['kind']=='knowledge':
                for (uid,_),point in zip(q['references'],q['points'],strict=True):
                    if uid in used or (q['topic'],point) in points:raise Hold('overlap')
                    used.add(uid);points.add((q['topic'],point))
                if sum(s.startswith('正しい。')==q['select_true'] for s in q['reasons'])!=1:raise Hold('key')
                if q['reasons'][q['answer']-1].startswith('正しい。')!=q['select_true']:raise Hold('key')
            elif q['kind'] in ('wind','parallel'):certify(q)
            if q['marks']!=5:raise Hold('marks')
            keys.append(q['answer'])
        if row['parts'][0]['kind'] not in ('wind','parallel','knowledge'):
            from tools.specialist.generators import compound,profile
            from tools.specialist.generators.theory.verify import compute
            fn=compute if theory else power
            if row['family'] in compound.THEORY+compound.POWER:fn=compound.verify
            if row['family'] in profile.MODELS:fn=profile.verify
            if a and paper.get('edition')==5:linked(row,lambda f,d:fn(f,d)[:1])
            else:linked(row,fn)
    if any(x==y==z for x,y,z in zip(keys,keys[1:],keys[2:])):raise Hold('positions')
    if theory:
        if paper.get('choose_one')!=[17,18]:raise Hold('optional')
        for chosen in (17,18):
            scored=keys[:18]+keys[18:20] if chosen==17 else keys[:18]+keys[20:22]
            if len(Counter(scored))!=5 or max(Counter(scored).values())>5 or min(Counter(scored).values())<3:raise Hold('optional balance')
            if any(x==y==z for x,y,z in zip(scored,scored[1:],scored[2:])):raise Hold('optional run')
            if sum(q['marks'] for row in rows if row['number']<=16 or row['number']==chosen for q in row['parts'])!=100:raise Hold('total')
    elif len(keys)!=20 or set(Counter(keys).values())!={4}:raise Hold('total')
    return keys

def assemble(parts,seed):
    r=random.Random(seed)
    topics='汽力発電 水力発電 thermal 原子力発電 wind 新エネルギー 変電設備 parallel 送電 capacitor 地中送電 変電設備 配電 電気材料'.split()
    for _ in range(300):
        rows=[];used=set();points=set()
        try:
            for t in topics+['hydro','line','transformer']:
                if t in ('wind','parallel'):
                    q=generate(t,r.getrandbits(60));row=dict(family=t,parts=[q])
                elif t.isascii():row=block(t,r)
                else:
                    pool=[x for x in parts if (x['topic'],x['point']) not in points]
                    q=ke.generate(pool,t,r.getrandbits(60),False,used)
                    used.update(uid for uid,_ in q['references'])
                    points.update((t,s) for s in q['points'])
                    row=dict(family=t+'/'+q['points'][q['answer']-1],parts=[q])
                row.update(number=len(rows)+1,section='A' if len(rows)<14 else 'B')
                for q in row['parts']:q['marks']=5
                rows.append(row)
            balance(rows,r,Counter({i:4 for i in range(1,6)}))
            paper=dict(seed=seed,subject='power',minutes=90,maximum=100,status='candidate',rows=rows)
            validate(paper)
            return paper
        except ValueError:continue
    raise Hold('assembly')

def grade(paper,responses,choice=None):
    validate(paper)
    options=paper.get('choose_one',[])
    if (options and choice not in options) or (not options and choice is not None):raise Hold('selection')
    total=0
    for row in paper['rows']:
        if row['number'] in options and row['number']!=choice:continue
        for j,q in enumerate(row['parts'],1):
            given=responses.get((row['number'],j))
            if given is not None and (type(given)!=int or not 1<=given<=5):raise Hold('response')
            if given==q['answer']:total+=q['marks']
    return total

def run(subject,count,seed):
    if subject=='power':
        raw=ke.extract('data/past_exams/power.jsonl')
        parts=ke.strict(raw)
        print('knowledge',len(raw)-len(parts),'removed',len(parts),'kept')
        batch=[assemble(parts,seed+i) for i in range(count)]
    else:
        from tools.specialist.generators.theory import build
        parts,batch=build(seed,count)
    save(f'data/knowledge_parts/{subject}_parts.jsonl',parts)
    questions=[];stats=Counter()
    for paper in batch:
        stats.update(validate(paper))
        correct={(row['number'],j):q['answer'] for row in paper['rows'] for j,q in enumerate(row['parts'],1)}
        for selected in paper.get('choose_one',[None]):
            if grade(paper,correct,selected)!=100 or grade(paper,{},selected)!=0:raise Hold('scoring')
            if selected:
                partial={k:v for k,v in correct.items() if k[0]!=selected}
                if grade(paper,partial,selected)!=90:raise Hold('option leakage')
        questions.append(dict(subject=subject,minutes=90,maximum=100,choose_one=paper.get('choose_one',[]),rows=[
            dict(number=row['number'],section=row['section'],stem=row.get('stem',''),parts=[
                dict(stem=q['stem'],choices=q['choices'],marks=q['marks']) for q in row['parts']])
            for row in paper['rows']]))
    if subject=='theory' and count%5==0:
        for chosen in (17,18):
            distribution=Counter(q['answer'] for p in batch for x in p['rows'] if x['number']<=16 or x['number']==chosen for q in x['parts'])
            if len(distribution)!=5 or len(set(distribution.values()))!=1:raise Hold('route bias')
    if max(stats.values())-min(stats.values())>1:raise Hold('bias')
    if len({json.dumps(x) for x in questions})!=count:raise Hold('duplicate paper')
    save(f'data/generated/{subject}_mocks.jsonl',batch)
    save(f'data/generated/{subject}_questions.jsonl',questions)
    print('PASS',subject,len(batch),stats)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--seed',type=int);p.add_argument('--count',type=int,default=5)
    p.add_argument('--subject',choices=['power','theory','both'],default='power')
    args=p.parse_args()
    if args.count<1:p.error('positive count required')
    for s in (['power','theory'] if args.subject=='both' else [args.subject]):
        run(s,args.count,args.seed if args.seed is not None else secrets.randbits(60))
