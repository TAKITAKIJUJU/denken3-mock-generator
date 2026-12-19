"""Private input directory only. No generated material in the checkout."""
import argparse, base64, collections, gzip, hashlib, io, json, re
from pathlib import Path
from html import escape
from functools import lru_cache
import pymupdf
from PIL import Image
from tools.specialist.japanese import normalize_reason, lint_knowledge
from tools.owner_past_law_review import load_review

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("root", type=Path)
parser.add_argument("pdfdir", type=Path)
parser.add_argument("law_links", type=Path)
parser.add_argument("--extend31", action="store_true")
parser.add_argument("--law-review-zip", type=Path, help="audited private review; separate staging outputs")
parser.add_argument("--html-explanations-only", action="store_true",
                    help="post-cutover private staging only; suppress all non-HTML explanation channels")
parser.add_argument("--html-export-manifest-sha256",
                    help="independently verified raw SHA-256 of the owner's 550-source manifest.json")
args = parser.parse_args()
root, pdfdir, extend = args.root, args.pdfdir, args.extend31

with args.law_links.open() as source:
    links = list(map(json.loads, source))
registry = {r['source_id']: r for r in links if 'I' in r['instrument_refs']}
if len(registry) != 119 or len(links) != 253:
    raise ValueError('law registry mismatch')
review = load_review(args.law_review_zip, registry) if args.law_review_zip else None
protected = registry.keys() - (review.released if review else set())
strict = args.html_explanations_only
if bool(args.html_export_manifest_sha256) != strict:
    parser.error("--html-explanations-only and --html-export-manifest-sha256 must be supplied together")

SUBJECTS = (("power", "電力"), ("theory", "理論"), ("law", "法規"))
HTML_MAJOR_COUNTS = {"theory":306, "power":153, "law":91}

def verified_export():
    """Pin original HTML-derived packet, not a count from the DB. No ID list in Git."""
    raw = (root/"manifest.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != args.html_export_manifest_sha256:
        raise ValueError("HTML export manifest digest")
    manifest = json.loads(raw)
    files = {row["file"]:row for row in manifest["files"]}
    needed = {"law_svg_figures.json", "assets_manifest.json",
              *(sub+"_explanations.json" for sub in HTML_MAJOR_COUNTS)}
    if (set(files) != needed or len(files) != len(manifest["files"]) or
        manifest["total_problems"] != sum(HTML_MAJOR_COUNTS.values()) or
        set(manifest["subjects"]) != set(HTML_MAJOR_COUNTS)):
        raise ValueError("HTML export inventory")
    docs = {}
    for name in sorted(needed):  # fixed allowlist, never paths from export
        payload = gzip.decompress((root/(name+".gz")).read_bytes())
        if len(payload) != files[name]["bytes"] or hashlib.sha256(payload).hexdigest() != files[name]["sha256"]:
            raise ValueError("HTML source digest")
        docs[name[:-5]] = json.loads(payload)
    for sub, expected in HTML_MAJOR_COUNTS.items():
        name = sub+"_explanations"
        spec = manifest["subjects"][sub]
        rows = docs[name]["problems"]
        if (spec["file"] != name+".json" or spec["problems"] != expected or
            len(rows) != expected or any(r.get("subject") != sub or not isinstance(r.get("id"),str)
                or not r["id"].strip() for r in rows) or len({r["id"] for r in rows}) != expected):
            raise ValueError("HTML source identities or counts")
    return docs

verified = verified_export() if strict else {}
# Never overwrite the fixed release pack, previously frozen attempts or another staged run.
target = root
if strict:
    target = root/("html-only-"+("31" if extend else "15")+("-reviewed" if review else ""))
    target.mkdir(mode=0o700, exist_ok=False)
out = target/"owner"
out.mkdir(exist_ok=True)
def read(n):
    if strict:
        return verified[n]
    return json.loads(gzip.decompress((root/(n+'.json.gz')).read_bytes()))
def flatten(x):
    if isinstance(x,str):return [normalize_reason(x.strip())] if x.strip() else []
    if isinstance(x,dict):return flatten(list(x.values()))
    if isinstance(x,list):return [t for y in x for t in flatten(y)]
    return []
@lru_cache(4)
def pdf(name):
    return pymupdf.open(pdfdir/name)
def image(r):
    if not r['has_figure'] and not re.search('図|表[にのを]|回路は',str(r['choices'])+r['stem']):return ''
    page=pdf(r['source_pdf'])[r['source_pages'][0]-1]
    im=page.get_pixmap(matrix=pymupdf.Matrix(1.8,1.8),colorspace=pymupdf.csGRAY).pil_image()
    im.thumbnail((920,1350))
    buf=io.BytesIO()
    im.save(buf,'WEBP',quality=68,method=2)
    return 'data:image/webp;base64,'+base64.b64encode(buf.getvalue()).decode()

def paras(v):
    return ''.join('<p>'+escape(s)+'</p>' for s in flatten(v))
figs=read('law_svg_figures')
def lawtabs(p,blocks):
    a=paras([p.get(k) for k in ('goal','originalHint','prerequisites')])
    if 'intro' in p:
        intro=p['intro']
        a+=paras([intro.get(k) for k in ('one_line_summary','plain_japanese_concepts','step_by_step','choice_reasons','checks','common_pitfalls')])
        a+=paras([p['standard']['summary_steps'],p['standard']['final_answer_text']])
    for group in (['B','A'] if 'tabs' in p else []):
        for step in p['tabs'][group]:
            a+=paras(step.get('title'))
            for id in step.get('block_ids',[]):
                block=blocks[id]
                s=block['content']
                if block['kind']=='math':a+=math_block(s)
                elif block['kind']=='text':a+=paras(s)
                else:a+=figs.get(s,{}).get('svg','')
    a+=paras([p.get(k) for k in ('choice_reason','result','checks','law')])
    c=p.get('combat') or {}
    b=''
    for label,keys in [('最初に見るところ',['strategy_name','first_glance_cues','minimal_knowledge']),
        ('最短手順',['what_you_can_ignore','combat_steps','skipped_calculations','option_elimination']),
        ('成立条件と落とし穴',['conditions_and_risks','fallback_if_blocked']),
        ('初見の類題に使う',['transfer_to_unseen','tactics'])]:
        b+='<h3>'+label+'</h3>'+paras([c.get(k) for k in keys])
    for name in p.get('figures',[]):a+=figs.get(name,{}).get('svg','')
    aid=c.get('aid') or {}
    if isinstance(aid,dict):b+=figs.get(aid.get('figure'),{}).get('svg','')
    ref=r'&lt;(?:span|div) class=&quot;[^&]*&quot; data-m=&quot;(\d+)&quot;&gt;&lt;/(?:span|div)&gt;'
    def replace(m):
        return math_block('<div class="math-display" data-m="'+m[1]+'"></div>')
    tabs=[re.sub(ref,replace,v) for v in (a,b)]
    if any('data-m=' in v for v in tabs):
        raise ValueError("unresolved inline formula")
    return tabs

def index(data):
    ret=collections.defaultdict(list)
    for x in data['problems']:
        for e,n,t,section,q in re.findall(r'([HR])(\d+)([上下]?)-([AB])(\d+)',x['year'] or ''):
            k=(int(n)+(1988 if e=='H' else 2018),{'上':'first','下':'second','':'annual'}[t],int(q))
            if x not in ret[k]:ret[k].append(x)
    return ret

def match(x,law):
    if law:return [p.get('key') for p in x['subquestions']]
    return [v[0] if len(v)==1 else None for _,v in x['answers']]

from tools.law_math import dictionary, resolve
math_data=dictionary(root)

def math_block(s):
    return resolve(s,math_data)

active=json.loads((root/'active.json').read_text())
pin=active[0]['pin']
def official_html_free(record):
    """The four nonarchive courses otherwise bypass this importer and expose static lessons."""
    sub, year, term = record["subject"], record["year"], record["term"]
    if sub not in ("power", "theory") or record.get("kind") != "past" or record.get("archive"):
        raise ValueError("unexpected launch edition")
    matches = [a for a in active if a["p"]["subject"] == sub and a["year"] == year and a["term"] == term]
    if (len(matches) != 1 or matches[0]["pin"] != record["catalog"] or
        matches[0]["keys"] != record["keys"] or matches[0]["index"] != record["index"]):
        raise ValueError("unverified launch binding")
    src = matches[0]
    day = str(src["p"]["session"]).replace("-","")
    key = day+"-"+sub
    pins = json.loads((Path(__file__).resolve().parents[1]/"online"/"official-digests.json").read_text())
    if key not in pins:
        raise ValueError("unrecognized official asset")
    raw = (root/(key+".json")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != pins[key]:
        raise ValueError("official asset digest")
    data = json.loads(raw)
    qs = data["questions"]
    if (data["subject"] != sub or str(data["day"]) != day or
        not len(qs) == len(src["answers"]) == len(record["keys"]) == (18 if sub=="theory" else 17)):
        raise ValueError("official edition shape")
    found = index(read(sub+"_explanations"))
    rows = []
    for i,q in enumerate(qs,1):
        # This legacy key-only path is verified rich-free by past_launch.stage.
        if found.get((year,term,i)) or q["number"] != i:
            raise ValueError("unresolved official HTML source or order")
        answers = src["answers"][i-1]
        if [p["correct"] for p in q["parts"]] != answers or len(answers) != (1 if i<=14 else 2):
            raise ValueError("official answer drift")
        parts = []
        for j,qp in enumerate(q["parts"]):
            n = "" if i<=14 else ("(a)","(b)")[j]
            if qp["number"] != n or qp["points"] != 5 or type(qp["correct"]) is not int or not 1<=qp["correct"]<=5:
                raise ValueError("official rubric drift")
            parts.append(dict(number=n,points=5,correct=qp["correct"],prompt="原図"+n+"の選択肢番号を選んでください。",
                columns=[],choices=[dict(id="printed-"+str(k),text="原図の（"+str(k)+"）",cells=[],math="") for k in range(1,6)],
                lines=[],rationales=[],formula="",conclusion="",imported=None))
        stem = ("出典：令和"+str(year-2018)+"年度"+("上期" if term=="first" else "下期")+
                " 第三種電気主任技術者試験（筆記）"+dict(SUBJECTS)[sub]+" 問"+str(i)+"（電気技術者試験センター）")
        rows.append(dict(number=str(i),stem=stem,figure=q["figure"],solution_figure="",parts=parts))
    blob = gzip.compress(json.dumps(rows,ensure_ascii=False,separators=(",",":")).encode(),mtime=0)
    digest = hashlib.sha256(blob).hexdigest()
    (out/(digest+".gz")).write_bytes(blob)
    choices = [16,17] if sub=="theory" else []
    counts = [len(q["parts"]) for q in rows]
    return dict(index=record["index"],catalog=record["catalog"],subject=sub,year=year,term=term,title=record["title"],
                kind="past",archive=digest,choices=choices,maximum=100,count=len(rows),listed=sum(counts),graded=20,
                seconds=5400,optional=len(choices),numbers=[q["number"] for q in rows],partCounts=counts)

if strict:
    # Rebuild from origin for both year windows; never inherit resolved/old archive explanations.
    manifest = [official_html_free(r) for r in json.loads((root/"launch.json").read_text())]
elif args.law_review_zip and extend:
    # The first reviewed pass resolves displayed MathML directly. Do not run the
    # historical 239-reference retrofit or reuse the unreviewed resolved.json.
    manifest=json.loads((root/'papers-reviewed.json').read_text())
else:
    manifest=json.loads((root/('resolved.json' if extend else 'launch.json')).read_text())
    if extend and (len(manifest)!=57 or sum(len(r.get('renderedMath',[])) for r in manifest)!=239):
        raise ValueError('expected released 15-year base with restored math')
holds=[]
stats=collections.Counter()
windows = (False,True) if strict and extend else (extend,)
for old,sub,ja in ((window,s,j) for window in windows for s,j in SUBJECTS):
    law=sub=='law'
    data=read(sub+'_explanations')
    rich=index(data)
    db=collections.defaultdict(list)
    with Path('data/past_exams', sub+'.jsonl').open() as source:
        for r in map(json.loads,source):
            y,t,n=r['year'],r['period'],r['question_no']
            if ((1996<=(y or 0)<=2011) if old else (2012<=(y or 0)<=2026)) and t!='unknown':
                db[y,t,n].append(r)
    courses=collections.defaultdict(list)
    for k,rows in sorted(db.items()):
        y,t,n=k
        if law and any(r['catalog_source_id'] in protected for r in rows):
            holds.append([sub,*k,'METI']);continue
        if sub=='power' and k==(2023,'first',8):rows=[r for r in rows if r['answer']==3]
        if len(rows)!=1:
            holds.append([sub,*k,'duplicate']);continue
        r=rows[0]
        official=r.get('official')
        if official and not law:continue
        src=next((v for v in active if v['p']['subject']==sub and v['year']==y and v['term']==t),None)
        keys=src['answers'][n-1] if official else [p['answer'] for p in r['parts']]
        if not all(type(a)==int and a in range(1,6) for a in keys):
            holds.append([sub,*k,'multi']);continue
        options=rich[k]
        if len(options)>1:
            holds.append([sub,*k,'ambiguous']);continue
        x=options[0] if options else None
        if law and review and x and x.get('id') in review.explanation_holds:
            holds.append([sub,*k,'hold']);continue
        valid=set()
        if x:
            given=match(x,law)
            if len(keys)==1 and len(given)>1 and len(set(given))==1:given=given[:1]
            if len(keys)==2 and not law and len(given)==1 and x['answers'][0][0] in ('a','b'):
                given=given+[None] if x['answers'][0][0]=='a' else [None]+given
            if len(given)!=len(keys) or any(v is not None and v!=keys[i] for i,v in enumerate(given)):
                holds.append([sub,*k,'mismatch']);continue
            valid={i for i,v in enumerate(given) if v==keys[i]}
            if not valid:x=None
        if law and x and any(not p.get('allowed') or p.get('hold') for p in x['subquestions']):
            holds.append([sub,*k,'hold']);continue
        if official:
            label='公式筆記'
            q=json.loads((root/(str(official['day'])+'-law.json')).read_text())['questions'][n-1]
            lesson=([None]*(len(keys)+2) if strict else
                    json.loads(Path('online/official-lessons.json').read_text())[str(official['day'])+'-law'][n-1])
            parts=[dict(prompt='',choices=['原図の（'+str(i)+'）' for i in range(1,6)],explanation=lesson[2+j]) for j in range(len(keys))]
            stem='電気技術者試験センター　'+str(y)+'年度'+('上期' if t=='first' else '下期')+' 筆記 法規 問'+str(n)
            figure=q['figure']
        else:
            label='DB原典（公式PDF未照合）'
            parts=r['parts'];stem=r['stem'];figure=image(r)
        if y<2003:label+='　旧形式・演習配点（1欄5点）'
        if law:label+='　現行法令未確認（改正注意）'
        assert len(keys)==len(parts) and len(figure)<=500000
        body=[]
        for j,(key,p) in enumerate(zip(keys,parts)):
            lines=[] if strict else (flatten(p['explanation']) or flatten(p.get('reasons')) or ['DB収録解説なし'])
            tabs=None
            # Non-law HTML tabs are major-wide, not per subpart. Do not show a sibling's
            # explanation for partial/multiple/held grading or ambiguous subpart order.
            covered = True
            if strict and x and law:
                part = x['subquestions'][j]
                covered = (review is not None and len(x['subquestions'])==len(keys) and
                           part.get('allowed') is True and not part.get('hold') and
                           type(part.get('key')) is int and part['key']==key)
            if strict and x and not law:
                ans = x['answers']
                labels = [str(a[0]).strip('()').lower() for a in ans]
                covered = (len(ans)==len(keys) and len(valid)==len(keys) and
                           ((len(keys)==1 and labels[0] not in ('a','b')) or labels==['a','b']) and
                           all(len(a[1])==1 and type(a[1][0]) is int for a in ans))
            if x and j in valid and covered:
                tabs=lawtabs(x['subquestions'][j],data['common_blocks']) if law else [x['tabs'][a+'_html'] for a in ['easy','tactical']]
                assert all(tabs)
            points=([6] if n<=10 else [6,7] if n<13 else [7,7])[j] if law and y>=2003 else 5
            conclusion='正答は'+chr(0x245f+key)+'です。'
            lint_knowledge(key,conclusion,[])
            if strict: conclusion=''
            assert len(p['choices'])==5 and all(p['choices'])
            body.append(dict(number=('(a)','(b)')[j] if len(keys)>1 else '',correct=key,points=points,
                choices=[dict(text=s,cells=[],math='') for s in p['choices']],columns=[],prompt=p['prompt'] or '',
                lines=lines,formula='',rationales=[],imported=tabs,conclusion=conclusion,**({"day":src["p"]["legal_reference_day"]} if official else {})))
        stats[sub,any(part["imported"] for part in body) if strict else bool(x)]+=1
        if y<2003:label+='　'+r['section']+'問題'
        courses[y,t].append(dict(number=str(n),stem=label+'　'+stem,figure=figure,solution_figure='',parts=body))
    for (year,term),rows in courses.items():
        choices=[i for i,q in enumerate(rows) if sub=='theory' and int(q['number'])>=17]
        if len(choices)<2:choices=[]
        listed=sum(len(q['parts']) for q in rows)
        maximum=sum(p['points'] for q in rows for p in q['parts'])-(10 if choices else 0)
        title=ja+' '+str(year)+'年度'+{'annual':'','first':'上期','second':'下期'}[term]
        if maximum!=100:title+='（収録分）'
        blob=gzip.compress(json.dumps(rows,ensure_ascii=False,separators=(',',':')).encode(),mtime=0)
        digest=hashlib.sha256(blob).hexdigest()
        (out/(digest+'.gz')).write_bytes(blob)
        manifest.append(dict(index=10000+len(manifest),catalog=pin,subject=sub,year=year,term=term,title=title,kind='past',
            archive=digest,choices=choices,maximum=maximum,count=len(rows),listed=listed,graded=listed-(2 if choices else 0),
            seconds=3900 if law else 5400,optional=len(choices),numbers=[r['number'] for r in rows],partCounts=[len(r['parts']) for r in rows]))
suffix = "-reviewed" if args.law_review_zip else ""
(target/(('all31' if extend else 'papers')+suffix+'.json')).write_text(json.dumps(manifest,ensure_ascii=False))
(target/(('holds31extra' if extend else 'holds')+suffix+'.json')).write_text(json.dumps(holds))
print(stats,collections.Counter((x[0],x[-1])for x in holds))
