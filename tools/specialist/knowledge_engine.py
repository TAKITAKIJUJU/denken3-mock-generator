"""Conservative extraction of self-contained assertions, without inference APIs."""
import json, random, re, unicodedata
from pathlib import Path
from collections import defaultdict
from difflib import SequenceMatcher

def natural(s):
    if isinstance(s,list):return [natural(x) for x in s]
    if isinstance(s,dict):return {k:natural(v) for k,v in s.items()}
    if not isinstance(s,str):return s
    for old,new in [('非零である','0にならない'),('非零の値','0でない値'),('非零','0でない'),('の一乗に比例','に比例'),('であるところの','である'),('故に','したがって'),('零である','0である'),('零になる','0になる'),('零となる','0となる'),('に於いて','において')]:
        s=s.replace(old,new)
    return s

def norm(s):
    return re.sub(r'[\s。、，,.]','',unicodedata.normalize('NFKC',s))

def extract(path):
    candidates=defaultdict(list)
    for q in map(json.loads,Path(path).open()):
        if q['section']!='A' or len(q['parts'])!=1 or set(q['quality_flags'])-{'official_unverified','duplicate'}:continue
        t=q['parts'][0]
        info=t.get('knowledge') or {}
        if info.get('format')!='statement_selection':continue
        polarity=info.get('statement_polarity')
        if polarity not in ('true','false'):continue
        if not re.search('誤|不適切' if polarity=='false' else '正しい|適切',q['stem']):continue
        if len(q['stem'])>145 or re.search('ただし|図|次の条件|表の|場合に限',q['stem']):continue
        for j,(raw,why) in enumerate(zip(t['choices'],t['reasons']),1):
            s=re.sub(r'^\s*[（(][1-5１-５][)）]\s*','',raw).strip()
            if not why or not 26<=len(s)<=170 or len(why)<14:continue
            if re.search(r'^(その|この|これ|それ|また|したがって|ただし|一方)|図[のに示中]|上記|前記|下記|[（(][ア-オ][)）]|当該|下線|前問|同図',s):continue
            if not re.search('は|では|には|において|の場合|すると|により',s):continue
            if re.search(r'他の選択肢|選択肢[（(0-9]|[①-⑤]|前述',why):continue
            why=re.sub(r'[^。]*(?:本問|除外|正解肢|正答肢|選ぶべき)[^。]*。?','',why).strip()
            if len(why)<12:continue
            truth=(t['answer']==j)==(polarity=='true')
            if re.search(r'^(?:記述は)?'+('誤り|誤って' if truth else '正しい記述|記述は正しい'),why):continue
            point=re.split('では|には|は、|は，|は|について|において|の場合|により|が、|を',norm(s))[0][:12]
            if len(point)<3:continue
            candidates[norm(s)].append(dict(topic=q['topic'],point=point,text=s,truth=truth,basis=why,
                source=q['catalog_source_id'],position=j,year=q['year'],period=q['period'],number=q['question_no']))
    return [natural(v[0]) for v in candidates.values() if len({a['truth'] for a in v})==1]

def distinct(a,b):
    if similar(a['text'],b['text']) or a['source']==b['source'] or a['point'] in b['point'] or b['point'] in a['point']:return False
    return SequenceMatcher(None,norm(a['text']),norm(b['text'])).ratio()<.57

def generate(parts,topic,seed,correct=False,used=()):
    r=random.Random(seed)
    pool=[p for p in parts if p['topic']==topic and p['source'] not in used]
    for _ in range(60):
        r.shuffle(pool)
        group=[]
        for truth in [correct]+[not correct]*4:
            p=next((p for p in pool if p['truth']==truth and all(distinct(p,x) for x in group)),None)
            if not p:break
            group.append(p)
        if len(group)!=5:continue
        r.shuffle(group)
        matches=[i for i,p in enumerate(group,1) if p['truth']==correct]
        if len(matches)!=1:raise ValueError('ambiguous')
        reasons=[('正しい。' if p['truth'] else '誤り。')+p['basis'] for p in group]
        return dict(kind='knowledge',topic=topic,seed=seed,stem=topic+'に関する記述で、'+('正しい' if correct else '誤っている')+'ものを一つ選べ。',
            choices=[p['text'] for p in group],answer=matches[0],reasons=reasons,explanation=' '.join(f'({j}) {reason}' for j,reason in enumerate(reasons,1)),
            references=[(p['source'],p['position']) for p in group],points=[p['point'] for p in group],select_true=correct)
    raise ValueError('insufficient independent statements: '+topic)

def standalone(s):
    return (isinstance(s,str) and len(s)>=15 and s.rstrip().endswith(('。','．'))
            and not re.search(r'[�□■◆※@{}<>]|[a-zA-Z]{8,}|[、。，]{2}|上記|下記|前述|後述|前項|この|その|これら|それら|図[のに示中]|表[のに示中]|同方式|当該|前者|後者|選択肢|本問|空欄|^なお|^ただし|^また|^したがって',s)
            and all(s.count(a)==s.count(b) for a,b in [('（','）'),('(',')'),('「','」')]))

def strict(parts):
    return [p for p in parts if standalone(p['text']) and standalone(p['basis'])
            and re.search(r'^.{3,45}(?:は|では|が|には|において|の場合)',p['text'])
            and not re.match('^(?:同|この|これ|それ|その|一方|以上|以下|特に、)',p['text'])]

def similar(s,t):
    def grams(x):
        x=norm(x)
        return {x[i:i+3] for i in range(len(x)-2)}
    a,b=grams(s),grams(t)
    return len(a & b) > .34*min(len(a),len(b))

def theory_parts(path):
    """Extract complete statements where possible. Keep authored rule variants distinct."""
    from .generators.theory.facts import RULES
    rows=defaultdict(list)
    direct={}
    for q in map(json.loads,Path(path).open()):
        if not q['parts'] or not q['stem'] or 'answer' in q['quality_flags']:continue
        rows[q['topic']].append(q)
        if len(q['parts'])!=1 or q['section']!='A' or q['has_figure']:continue
        t=q['parts'][0]
        stem=q['stem']
        if not re.search('誤っているもの|正しいもの',stem) or re.search('組合|組み合|空欄|ただし',stem):continue
        if not all(standalone(s) for s in t['choices']):continue
        for i,s in enumerate(t['choices'],1):
            truth=(i==q['answer'])==('正しいもの' in stem)
            direct.setdefault((q['topic'],norm(s)),dict(topic=q['topic'],text=s,truth=truth,
                source=q['catalog_source_id'],position=i,origin='catalog_statement',
                basis=t['explanation'],context=stem,eligible=False))
    result=list(direct.values())
    for topic,rules in RULES.items():
        for point,anchor,context,yes,no,why in rules:
            matches=[q for q in rows[topic] if re.search(anchor,q['stem']+' '.join(str(t['prompt'])+' '.join(t['choices']) for t in q['parts']))]
            if not matches:continue
            for truth,claim in enumerate([no,yes]):
                result.append(dict(topic=topic,point=point,text=context+claim+'。',truth=bool(truth),basis=why,
                    source=matches[0]['catalog_source_id'],sources=sorted({q['catalog_source_id'] for q in matches}),
                    position=truth+1,origin='concept_rule',eligible=True))
    return natural(result)

def theory_question(parts,topic,seed,positive=False):
    r=random.Random(seed)
    pool=[p for p in parts if p['topic']==topic and p['eligible']]
    groups=defaultdict(dict)
    for p in pool:groups[p['point']][p['truth']]=p
    for _ in range(100):
        keys=r.sample(sorted(groups),5)
        selection=[groups[k][positive if i==0 else not positive] for i,k in enumerate(keys)]
        chosen=[];used=set()
        for p in sorted(selection,key=lambda p:len(p['sources'])):
            candidates=sorted(set(p['sources'])-used)
            if not candidates or any(similar(p['text'],q['text']) for q in chosen):break
            uid=r.choice(candidates)
            used.add(uid)
            chosen.append(p|dict(source=uid))
        if len(chosen)==5:break
    else:raise ValueError('theory overlap '+topic)
    r.shuffle(chosen)
    reasons=[('正しい。' if p['truth'] else '誤り。')+p['basis'] for p in chosen]
    return dict(kind='knowledge',topic=topic,marks=5,stem=topic+'に関する記述で、'+('正しい' if positive else '誤っている')+'ものを一つ選べ。',
        choices=[p['text'] for p in chosen],answer=next(i for i,p in enumerate(chosen,1) if p['truth']==positive),
        reasons=reasons,explanation=' '.join(f'({i}) {s}' for i,s in enumerate(reasons,1)),
        references=[(p['source'],p['position']) for p in chosen],points=[p['point'] for p in chosen],select_true=positive)

def audit_theory(parts,q):
    valid=[]
    for s,point,(uid,pos),reason in zip(q['choices'],q['points'],q['references'],q['reasons'],strict=True):
        item,=[p for p in parts if p['eligible'] and p['topic']==q['topic'] and
               p['point']==point and p['text']==s and p['position']==pos and uid in p['sources']]
        assert reason==('正しい。' if item['truth'] else '誤り。')+item['basis']
        valid.append(item['truth']==q['select_true'])
    assert sum(valid)==1 and valid[q['answer']-1] and len(set(q['points']))==5
