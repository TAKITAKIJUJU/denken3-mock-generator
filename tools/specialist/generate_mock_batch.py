"""Offline assembly candidates only. No use grants, publication or learner state."""
import argparse, json, random, secrets, sys, re
from pathlib import Path
from collections import Counter
from fractions import Fraction as F
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tools.specialist import knowledge_engine as ke
from tools.specialist.generators.calculate import generate, draw
from tools.specialist.generators.verify import certify,Hold
from tools.specialist.check_engines import schema,save

def pair(family,r):
    seed=lambda:r.getrandbits(60)
    for _ in range(300):
        try:
            if family=='hydro':
                h=r.choice([50,100,150])
                t,g=r.choice([80,90]),r.choice([90,95])
                q=r.choice([5,10,15,20])
                p=F(98*h*t*g*q,100000)
                if p.denominator!=1:continue
                a=generate('flow',seed(),fixed=[h,t,g,int(p)])
                b=generate('hydro',seed(),fixed=[h-10,t,g,q])
                note='同じ水力発電所で、効率と使用水量を保ったまま有効落差だけを変える。'
            elif family=='line':
                d=draw('drop',r)
                a=generate('drop',seed(),fixed=d)
                b=generate('loss',seed(),fixed=d)
                note='同じ線路の同じ運転点について、電圧と電力の両面から考える。'
            else:
                s,l,p,e,c=draw('iron',r)
                e=96
                f=F(s*l*p*(100-e),10000*e)-F(c*l*l,10000)
                if f<=0 or f.denominator not in (1,2,4,5,10,20,25,50,100):continue
                a=generate('iron',seed(),fixed=[s,l,p,e,c])
                b=generate('efficiency',seed(),fixed=[s,100-l//2,p,float(f),c])
                note='同じ変圧器を定格電圧で使い、負荷率を変更する。鉄損は一定とする。'
            # The first result must not appear as a given in the second stem.
            if family=='hydro':
                b['stem']=b['stem'].replace(f'使用水量が {q} m³/s','使用水量が (a) の値')
            if family=='transformer':
                b['stem']=b['stem'].replace(f'鉄損は一定で {float(f)} kW','鉄損は (a) の値')
            return note,[a,b]
        except Hold:continue
    raise Hold(family)

def validate(paper):
    rows=paper['rows']
    if len(rows)!=17 or len({x['family'] for x in rows})!=17:raise Hold('family')
    keys=[];used=set();points=set()
    for i,row in enumerate(rows,1):
        a=i<=14
        if (row['number'],row['section'],len(row['parts']))!=(i,'A' if a else 'B',1 if a else 2):raise Hold('frame')
        for q in row['parts']:
            schema(q)
            if q['kind']=='knowledge':
                for (uid,_),point in zip(q['references'],q['points'],strict=True):
                    if uid in used or (q['topic'],point) in points:raise Hold('overlap')
                    used.add(uid);points.add((q['topic'],point))
                if sum(s.startswith('正しい。')==q['select_true'] for s in q['reasons'])!=1:raise Hold('key')
                if q['reasons'][q['answer']-1].startswith('正しい。')!=q['select_true']:raise Hold('key')
            else:
                check=q
                if '(a) の値' in q['stem']:
                    previous=certify(row['parts'][0])
                    pos,unit=(3,'m³/s') if q['kind']=='hydro' else (3,'kW')
                    if previous!=F(str(q['givens'][pos])):raise Hold('carry')
                    check=q|dict(stem=q['stem'].replace('(a) の値',f'{previous} {unit}'))
                certify(check)
            if q['marks']!=5:raise Hold('marks')
            keys.append(q['answer'])
        if not a:
            u,v=row['parts']; d=u['givens']; z=v['givens']
            if row['family']=='hydro':
                if d[1:3]!=z[1:3] or F(98*d[0]*d[1]*d[2]*z[3],100000)!=d[3]:raise Hold('flow')
            elif row['family']=='line':
                if z!=d:raise Hold('line')
            elif d[0]!=z[0] or d[2]!=z[2] or d[4]!=z[4] or certify(u)!=F(str(z[3])):raise Hold('iron')
    if len(keys)*5!=100 or max(Counter(keys).values())>=8 or any(x==y==z for x,y,z in zip(keys,keys[1:],keys[2:])):raise Hold('positions')
    return keys

def assemble(parts,seed):
    r=random.Random(seed)
    topics='汽力発電 水力発電 汽力発電 原子力発電 wind 新エネルギー 変電設備 parallel 送電 送電 地中送電 変電設備 配電 電気材料'.split()
    for _ in range(200):
        rows=[];used=set();points=set()
        try:
            for t in topics:
                if t in ('wind','parallel'):
                    q=generate(t,r.getrandbits(60));family=t
                else:
                    pool=[x for x in parts if (x['topic'],x['point']) not in points]
                    q=ke.generate(pool,t,r.getrandbits(60),False,used)
                    used.update(uid for uid,_ in q['references'])
                    points.update((t,s) for s in q['points'])
                    family=t+'/'+q['points'][q['answer']-1]
                rows.append(dict(number=len(rows)+1,section='A',family=family,parts=[q]))
            for family in ('hydro','line','transformer'):
                note,qs=pair(family,r)
                rows.append(dict(number=len(rows)+1,section='B',family=family,stem=note,parts=qs))
            for row in rows:
                for q in row['parts']:q['marks']=5
            paper=dict(seed=seed,subject='power',minutes=90,maximum=100,status='candidate',rows=rows)
            validate(paper)
            return paper
        except ValueError:continue
    raise Hold('assembly')
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--seed',type=int);p.add_argument('--count',type=int,default=3)
    args=p.parse_args()
    if args.count<1:p.error('positive count required')
    seed=args.seed if args.seed is not None else secrets.randbits(60)
    parts=list(map(json.loads,Path('data/knowledge_parts/power_parts.jsonl').open()))
    batch=[assemble(parts,seed+i) for i in range(args.count)]
    save('data/generated/power_mocks.jsonl',batch)
    questions=[]
    for paper in batch:
        questions.append(dict(subject='power',minutes=90,maximum=100,rows=[
            dict(number=row['number'],section=row['section'],stem=row.get('stem',''),parts=[
                dict(stem=q['stem'],choices=q['choices'],marks=q['marks']) for q in row['parts']])
            for row in paper['rows']]))
    save('data/generated/power_questions.jsonl',questions)
    if len({json.dumps(x) for x in questions})!=args.count:raise Hold('duplicate paper')
    print('PASS',len(batch),'papers',sum(len(validate(x)) for x in batch),'parts')
if __name__=='__main__':main()
