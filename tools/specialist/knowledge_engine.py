"""Conservative extraction of self-contained assertions, without inference APIs."""
import json, random, re, unicodedata
from pathlib import Path
from collections import defaultdict
from difflib import SequenceMatcher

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
    return [v[0] for v in candidates.values() if len({a['truth'] for a in v})==1]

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
