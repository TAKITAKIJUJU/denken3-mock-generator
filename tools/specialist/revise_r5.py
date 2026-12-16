"""Reconcile a duplicated sitting using a local answer sheet. No question generation."""
import json,hashlib,re,zipfile,sys,unicodedata,subprocess
from pathlib import Path
from .release5 import audit,view,encode
from .knowledge_engine import distinct

def digest(data):
    return hashlib.sha256(data).hexdigest()

def resolve(rows,key):
    text=unicodedata.normalize('NFKC',subprocess.check_output(['pdftotext','-layout',key,'-']).decode())
    assert re.search('令和 *5 *年度 *上期',text) and re.search('理 *論.*電 *力',text)
    ans=int(re.search(r'問8\s+\d\s+問8\s+(\d)',text)[1])
    candidates=[x for x in rows if (x['year'],x['period'],x['question_no'])==(2023,'first',8)]
    assert len(candidates)==2
    right,=[x for x in candidates if x['answer']==ans]
    assert right['topic']=='配電'
    for x in candidates:rows.remove(x)
    right['quality_flags']=[s for s in right['quality_flags'] if s not in ('official_unverified','duplicate')]
    right['answer_sheet_sha256']=digest(Path(key).read_bytes())
    rows.append(right)
    return right

def reconcile(files,source):
    name='A/power/1/'
    p=json.loads(files[name+'review.json'])
    rows=p['rows']
    spec=p['profile']['slots'][7]
    spec.update(topic=source['topic'],anchor=source['catalog_source_id'],ambiguous=False,model='@')
    p['profile']['classification']='式導出・数値は計算。問8は公式正答表と分野照合済み。'
    # Reuse a complete equipment matching question. Move its sole correct pair
    # to the previous key position, preserving the paper's scoring balance.
    item=json.loads(files['B/power/1/review.json'])['rows'][10]
    item['number']=8
    q=item['parts'][0]
    assert q['topic']==spec['topic']
    i,j=q['answer']-1,rows[7]['parts'][0]['answer']-1
    for field in ('points','choices','references','reasons'):
        q[field][i],q[field][j]=q[field][j],q[field][i]
    q['answer']=j+1
    rows[7]=item
    # Replace only one conflicting true distractor with a checked existing
    # statement already used elsewhere in this private release.
    old=rows[10]['parts'][0]
    overlap,=set(q['points'])&set(old['points'])
    k=old['points'].index(overlap)
    assert old['reasons'][k].startswith('正しい。')
    refs={a for row in rows for t in row['parts'] for a,_ in t.get('references',[])}
    refs.update(s['anchor'] for s in p['profile']['slots'])
    topics={a for row in rows for t in row['parts'] for a in t.get('points',[])}
    bank=[x for x in map(json.loads,files['data/knowledge_parts/power_parts.jsonl'].splitlines()) if x['topic']==q['topic']]
    peers=[x for x in bank if x['text'] in old['choices']]
    elsewhere={s for f,b in files.items() if f.endswith('review.json') and '/power/' in f for row in json.loads(b)['rows'] for t in row['parts'] for s in t['choices']}
    alt=next(x for x in bank if x['truth'] and x['source'] not in refs and x['point'] not in topics and x['text'] in elsewhere and all(distinct(x,y) for y in peers))
    for f,v in zip(('points','choices','references','reasons'),(alt['point'],alt['text'],[alt['source'],alt['position']],'正しい。'+alt['basis'])):
        old[f][k]=v
    for t in (q,old):t['explanation']=' '.join(f'({i}) {s}' for i,s in enumerate(t['reasons'],1))
    files[name+'review.json']=encode(p)
    files[name+'exam.json']=encode(view(p))
    profiles=json.loads(files['patterns/power_profile.json'])
    profiles[0]=p['profile']
    files['patterns/power_profile.json']=encode(profiles)

DOMAINS={'原子力発電':'reactor','水力発電':'hydro','汽力発電':'heat','変電設備':'fault transformer dispatch',
         '送電':'sag','配電':'feeder line dispatch','静電気':'coulomb dielectric capacitors share',
         '電磁気':'force induction magnet','直流回路':'parallel_dc bridge sources thevenin',
         '単相交流':'rl rc parallel_ac','電子理論':'electron','電子回路':'invert noninvert cascade',
         '三相交流':'star','電気計測':'multiplier meters'}
def classify(x):
    t=x['parts'][0]
    if t.get('knowledge'):return False
    s=x['stem']+str(t['prompt'])
    if '最も近い' in s or '求め' in s or '計算' in s:return True
    if '波形' in s or '記述' in s or '誤って' in s:return False
    return '式' in s or '値' in s

def report(p,raw):
    a=p['profile']
    matched=types=original=actual=0
    errors=[]
    for row in p['rows']:
        n=row['number']
        x,=[x for x in raw if (x['year'],x['period'],x['question_no'])==(a['year'],a['period'],n)]
        q=row['parts'][0]
        c=q['kind']!='knowledge'
        domain=row['family'] in DOMAINS[x['topic']].split() if c else q['topic']==x['topic']
        assert row['section']==x['section']
        matched+=domain
        actual+=c
        original+=classify(x)
        types+=c==classify(x)
        if not domain or c!=classify(x):errors.append(n)
    return dict(year=a['year'],period=a['period'],topic=matched,mode=types,source_calc=original,exam_calc=actual,total=len(p['rows']),differences=errors)

def run(src,key,dest):
    with zipfile.ZipFile(src) as z:files={n:z.read(n) for n in z.namelist()}
    for line in files.pop('SHA256SUMS').decode().splitlines():
        sha,n=line.split('  ')
        assert digest(files[n])==sha
    raw={s:list(map(json.loads,files['data/past_exams/'+s+'.jsonl'].splitlines())) for s in ('power','theory')}
    source=resolve(raw['power'],key)
    files['data/past_exams/power.jsonl']=b''.join(encode(x)+b'\n' for x in raw['power'])
    reconcile(files,source)
    results={}
    for n,b in files.items():
        if n.endswith('review.json'):
            p=json.loads(b)
            audit(p)
            assert json.loads(files[n.replace('review','exam')])==view(p)
            if n.startswith('A/'):
                results[n]=report(p,raw[p['subject']])
                print(n[:10],list(results[n].values()))
    assert len(results)==6
    files['annual_audit.json']=encode(results)
    files['metadata.json']=encode(json.loads(files['metadata.json'])|dict(revision='5b',source_sha256=digest(Path(src).read_bytes())))
    files['SHA256SUMS']=''.join(digest(x)+'  '+n+'\n' for n,x in sorted(files.items())).encode()
    with zipfile.ZipFile(dest,'w') as z:
        for n,b in files.items():z.writestr(zipfile.ZipInfo(n),b,compress_type=zipfile.ZIP_DEFLATED)
if __name__=='__main__':run(*sys.argv[1:])
