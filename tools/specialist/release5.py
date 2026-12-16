"""Build separated private practice and review packages from approved local inputs."""
import hashlib,json,random,sys,zipfile
from collections import Counter
from pathlib import Path
from .generate_mock_batch import validate,grade,balance,ke,Hold,generate,block
from .generators import compound,profile
from .generators.theory import engine
from .associations import match,BANK
from functools import lru_cache

ORIGINAL={
'power':[
'汽力発電 pump 原子力発電 heat 変電設備 wind 送電 sag 地中送電 capacitor 配電 parallel 電気材料 feeder hydro fault dispatch',
'汽力発電 hydro 原子力発電 wind 変電設備 parallel 送電 fault 地中送電 dispatch 配電 line 電気材料 heat pump sag feeder',
'汽力発電 sag 原子力発電 wind 変電設備 pump 送電 feeder 地中送電 fault 配電 transformer 電気材料 parallel heat dispatch line'],
'theory':[
'静電気 coulomb force induction bridge parallel_dc 単相交流 tuned decay shunt 電子理論 electron 電子回路 yd sources watts share cascade',
'dielectric share 電磁気 magnet 直流回路 sources bridge rc star multiplier 電子理論 electron 電子回路 decay watts tuned capacitors cascade',
'静電気 share force 電磁気 sources parallel_dc rl tuned 三相交流 shunt 電子理論 electron 電子回路 delta watts decay magnet cascade']}
def plan(subject,index,style):
    if style=='A':
        return json.loads(Path('data/patterns/'+subject+'_profile.json').read_text())[index]
    return dict(slots=[dict(model=t if t.isascii() else '@' if subject=='power' else '-',
                            topic=t) for t in ORIGINAL[subject][index].split()])

def make(spec,subject,r,keys,pool,used,points):
    f,t=spec['model'],spec['topic']
    if f in ('-','@'):
        if f=='@':q=match(t,r)
        elif subject=='theory':
            q=ke.theory_question(pool,t,r.getrandbits(60),bool(r.getrandbits(1)))
            ke.audit_theory(pool,q)
        else:
            q=ke.generate([p for p in pool if (t,p['point']) not in points],t,r.getrandbits(60),False,used)
        used.update(x for x,_ in q['references'])
        points.update((t,x) for x in q['points'])
        return dict(family=t+'/'+q['points'][q['answer']-1],parts=[q])
    if f in compound.POWER+compound.THEORY:return compound.block(f,r,keys)
    if f in profile.MODELS:return profile.single(f,r,keys[0])
    if subject=='theory':
        n=len(engine.recipe(f,r)[2])
        row=engine.block(f,r,keys+[None]*(n-len(keys)))
    elif f in ('wind','parallel'):
        row=dict(family=f,parts=[generate(f,r.getrandbits(60))])
    else:row=block(f,r)
    row['parts']=row['parts'][:len(keys)]
    return row

def assemble(subject,index,style,seed):
    theory=subject=='theory'
    pool=list(map(json.loads,Path('data/knowledge_parts/'+subject+'_parts.jsonl').read_text().splitlines()))
    p=plan(subject,index,style)
    r=random.Random(seed)
    extras=[1+(2*index+j+(style=='B'))%5 for j in range(2)]
    counts=Counter()
    for _ in range(600):
        keys=[k for k in range(1,6) for _ in range(4-(theory and k in extras))]
        r.shuffle(keys)
        if theory:keys+=extras+extras[::-1]
        rows=[]
        used={x['anchor'] for x in p['slots'] if 'anchor' in x}
        points=set()
        try:
            for n,spec in enumerate(p['slots'],1):
                length=1 if n<=14 else 2
                row=make(spec,subject,r,keys[:length],pool,used,points)
                del keys[:length]
                row.update(number=n,section='A' if n<=14 else 'B')
                for q in row['parts']:q['marks']=5
                rows.append(row)
            quota=Counter({k:4 for k in range(1,6)})
            if theory:quota.update(extras)
            balance(rows,r,quota)
            paper=dict(edition=5,style=style,seed=seed,subject=subject,minutes=90,maximum=100,
                       status='candidate',rows=rows,profile=p,choose_one=[17,18] if theory else [])
            audit(paper)
            return paper
        except ValueError as e:counts[str(e)]+=1
    raise Hold((subject,index,style,counts.most_common(4)))

@lru_cache(None)
def sources(subject):
    files=Path('data')
    raw=map(json.loads,(files/'past_exams'/(subject+'.jsonl')).read_text().splitlines())
    index={(x['catalog_source_id'],x['year'],x['period'],x['question_no'],x['topic']) for x in raw if x['parts']}
    parts=list(map(json.loads,(files/'knowledge_parts'/(subject+'_parts.jsonl')).read_text().splitlines()))
    return index,parts

def verify_text(q,model,subject,parts):
    assert ke.natural(q['choices'])==q['choices']
    if model=='@':
        terms=dict(x.split(' ',1) for x in BANK[q['topic']].split('|'))
        for j,choice in enumerate(q['choices'],1):
            t,u=choice.split(' ― ')
            assert (terms[t]==u)==(j==q['answer'])
            assert terms[t] in q['reasons'][j-1]
    elif subject=='theory':
        ke.audit_theory(parts,q)
    else:
        for j,(choice,(uid,pos)) in enumerate(zip(q['choices'],q['references'],strict=True),1):
            assert any(x['source']==uid and x['position']==pos and x['text']==choice
                       and x['basis'] in q['reasons'][j-1] and x['topic']==q['topic']
                       and (x['truth']==q['select_true'])==(j==q['answer']) for x in parts)

def audit(paper):
    keys=validate(paper)
    subject=paper['subject']
    index,parts=sources(subject)
    template=paper['profile']
    if paper['style']=='B':
        expected=compound.POWER if subject=='power' else compound.THEORY
        assert set(expected)<={row['family'] for row in paper['rows']}
        assert not any(x['model']=='-' and subject=='power' for x in template['slots'])
    else:
        assert all('anchor' in s for s in template['slots'])
    options=paper['choose_one']
    responses={}
    anchors=set()
    for row,spec in zip(paper['rows'],paper['profile']['slots'],strict=True):
        if 'anchor' in spec:
            assert spec['anchor'] not in anchors
            anchors.add(spec['anchor'])
            assert (spec['anchor'],template['year'],template['period'],row['number'],spec['topic']) in index
        q=row['parts'][0]
        if q['kind']=='knowledge':
            assert spec['model'] in ('-','@') and q['topic']==spec['topic']
            verify_text(q,spec['model'],subject,parts)
        else:assert spec['model']==row['family']
        for j,q in enumerate(row['parts'],1):
            responses[row['number'],j]=q['answer']
    assert not anchors.intersection(uid for row in paper['rows'] for q in row['parts'] for uid,_ in q.get('references',[]))
    for option in options or [None]:
        selected=keys if not options else keys[:18]+keys[18+(option-17)*2:20+(option-17)*2]
        assert Counter(selected)==Counter({k:4 for k in range(1,6)})
        assert grade(paper,responses,option)==100 and grade(paper,{},option)==0
    return keys

def encode(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()

def view(paper):
    result={k:paper[k] for k in ('subject','minutes','maximum','choose_one','status','style')}
    result['rows']=[dict(number=x['number'],section=x['section'],stem=x.get('stem',''),
        parts=[{k:q[k] for k in ('stem','choices','marks')} for q in x['parts']]) for x in paper['rows']]
    return result

def build(path,seed=51000):
    files={}
    for source in Path('data/patterns').glob('*.json'):
        if source.stem in ('power','law','theory','power_profile','theory_profile'):
            files['patterns/'+source.name]=source.read_bytes()
    assert len(files)==5
    for subject in ('power','theory'):
        for item in ('past_exams/'+subject+'.jsonl','knowledge_parts/'+subject+'_parts.jsonl'):
            files['data/'+item]=Path('data',item).read_bytes()
    meta=[]
    for subject in ('power','theory'):
        for style in 'AB':
            for i in range(3):
                paper=assemble(subject,i,style,seed+len(meta))
                k=audit(paper)
                name=f'{style}/{subject}/{i+1}'
                files[name+'/review.json']=encode(paper)
                files[name+'/exam.json']=encode(view(paper))
                numbers=sum(q['kind']!='knowledge' for x in paper['rows'] for q in x['parts'])
                meta.append(dict(name=name,slots=len(k),calculated=numbers,positions=Counter(k),score=100,
                    year=paper['profile'].get('year'),period=paper['profile'].get('period')))
                print(name,numbers,'PASS',flush=True)
    files['metadata.json']=encode(dict(edition=5,seed=seed,papers=meta,
        notice='非公開・未承認。Aは年度構成に合わせた改変候補、Bは独自作問。理論の問17と18は一方のみ解答。法規は設計のみ。'))
    files['SHA256SUMS']=''.join(hashlib.sha256(b).hexdigest()+'  '+n+'\n' for n,b in sorted(files.items())).encode()
    with zipfile.ZipFile(path,'w') as z:
        for n,b in files.items():z.writestr(zipfile.ZipInfo(n),b,compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        for n,b in files.items():
            assert z.read(n)==b
            if n.endswith('review.json'):audit(json.loads(z.read(n)))
if __name__=='__main__':build(*sys.argv[1:])
