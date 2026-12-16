"""Extend only isolated test presentation and bind approved native past papers.
Private packets and generated Worker must never be committed or shared.
"""
import argparse,base64,hashlib,html,json,re,sys,xml.etree.ElementTree as X
from pathlib import Path
import ui
here=Path(__file__).resolve().parent
prior_pin='66d43c132cd250f34d8a9303999cc3d4c02e6cf7ce0ebf666f88ccb0c2fd69b7'
def sha(s):return hashlib.sha256(s.encode()).hexdigest()
def js(s):return json.dumps(s,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
def one(s,a,b):
 assert s.count(a)==1,('patch match',a[:52],s.count(a))
 return s.replace(a,b,1)
def obj(s,marker):
 assert s.count(marker)==1,marker
 k=s.index(marker)+len(marker); v,n=json.JSONDecoder().raw_decode(s[k:])
 return k,k+n,v
def value(s,marker):return obj(s,marker)[2]
def assign(s,marker,value):
 a,b,_=obj(s,marker);return s[:a]+js(value)+s[b:]
def check_math_tree(txt):
 assert isinstance(txt,str) and len(txt)<95000
 if not txt.strip():return ''
 assert re.match(r'^\s*<(?:svg|math)\b',txt,re.I)
 assert not re.search(r'<[!?]|<(?:image|img|script|style|foreignObject|iframe|object|use|embed|svg:a)\b|\s(?:src|srcset|href|on[a-z]+)\s*=|javascript:|data:|@import',txt,re.I)
 assert not re.search(r'url\(\s*(?!#)',txt,re.I)
 z=X.fromstring(txt);n=z.tag.split('}')[-1];assert n in {'svg','math'}
 if n=='svg': assert z.get('viewBox')
 return txt
def text(v):
 assert isinstance(v,str) and len(v)<12000 and not re.search(r'<\s*/?\s*(?:script|iframe|object)|https?://',v,re.I)
 return v
def blocks(bt):
 out=[]
 for item in bt or []:
  kind=item['kind']; label=text(item.get('label',''))
  if kind in ('svg','math'): out.append(dict(kind=kind,label=label,markup=check_math_tree(item['markup'])))
  elif kind=='text': out.append(dict(kind=kind,text=text(item['text']),label=label))
  elif kind=='table':
   cols=[text(x) for x in item['headers']]
   rows=[[text(x) for x in r] for r in item['rows']]
   assert cols and all(len(r)==len(cols) for r in rows)
   out.append(dict(kind=kind,label=label,headers=cols,rows=rows))
  else: raise ValueError('unknown block')
 return out
def packet(subject,label,source,info):
 ques=17 if subject=='power' else 13
 n_a=14 if subject=='power' else 10
 secs=5400 if subject=='power' else 3900
 raw=json.loads(source.read_text());points=([5]*20 if subject=='power' else [6]*10+[6,7,6,7,7,7])
 assert len(raw)==ques and len(info['keys'])==len(points) and sum(points)==100
 assert info.get('count')==ques and info.get('minutes')==secs//60 and info.get('points')==points
 assert info.get('total')==100 and not info.get('elective')
 note=f'出典：電気技術者試験センター「令和6年度上期 第三種電気主任技術者試験 {label}（筆記）」。原典の本文・図・数式を画面用に再組版。正式な学習履歴には入りません。'
 if subject=='law':note+=' 法令は令和6年4月1日現在。現行法対応の教材ではありません。'
 rows=[]; entries=[]; i=0
 for n,q in enumerate(raw,1):
  assert str(q['number']).lstrip('Q')==str(n)
  ps=q['parts']; assert len(ps)==(1 if n<=n_a else 2)
  row={'number':str(n),'stem':text(q.get('stem','')),'figure':check_math_tree(q.get('figure','')),
       'parts':[],'solution_figure':'','stemBlocks':blocks(q.get('stemBlocks',[])+[{'kind':'math','markup':v} for v in q.get('stemMath',[])])}
  assert row['stem'] or row['figure'] or row['stemBlocks'] or ps[0].get('prompt')
  rows.append(row)
  order=[]
  for j,p in enumerate(ps):
   cols=[text(x) for x in p.get('columns',[])]
   assert len(p['choices'])==5
   opts=[]
   for k,o in enumerate(p['choices'],1):
    if isinstance(o,str):o={'text':o}
    item=dict(id=f'paper-{k}',text=text(o.get('text','')),cells=[text(x) for x in o.get('cells',[])],math=check_math_tree(o.get('math','')))
    assert len(item['cells'])==len(cols) and (item['text'] or item['cells'] or item['math'])
    opts.append(item)
   assert len({js([o['text'],o['cells'],o['math']]) for o in opts})==5
   correct=info['keys'][i];assert correct in range(1,6) and p.get('correct',correct)==correct and p.get('points',points[i])==points[i]
   row['parts'].append(dict(number='' if n<=n_a else f'({"ab"[j]})',prompt=text(p.get('prompt','')),columns=cols,
     choices=opts,points=points[i],correct=correct,lines=['採点は試験センターの公式正答表に準拠。解説本文は収録していません。'],
     rationales=[],formula='',promptBlocks=blocks(p.get('promptBlocks',[])+[{'kind':'math','markup':v} for v in p.get('promptMath',[])])))
   order.append([o['id'] for o in opts]);i+=1
  uid=f'public-r6-{subject}-upper-{n:02}'
  entries.append({'binding':{'meta':{'id':uid,'topic':'原典・'+label,'revision':1,'family':uid,'secondary':[]}},'order':order,'source':None})
 assert i==len(points)
 sitting=f'{subject}:2024:first'
 course=dict(seconds=secs,maximum=100,count=ques,listed=i,graded=i,optional=0,subject=subject,sitting=sitting,versioned=True,courseIndex=0,mode='A',label=label+' · 令和6年度上期 筆記過去問',note=note)
 return dict(course=course,choices=[],entries=entries,rows=rows,rules=dict(sitting=sitting,profile=dict(subject=subject,revision=1)))
def hide(f):
 return {**f,'rows':[{**{k:v for k,v in q.items() if k in {'number','stem','figure','stemBlocks'}},'parts':[
 {k:v for k,v in p.items() if k in {'number','prompt','columns','choices','points','promptBlocks'}} for p in q['parts']]} for q in f['rows']]}
def attach_subject(script,subject,label,fixture):
 sep='\n"use strict";\nconst formalModeRegistry'
 assert script.count(sep)==1
 a,b=script.split(sep,1)
 a,n=re.subn(r'  const key = "d3\.past-cbt\.v1\.[a-z0-9]+";',lambda _:f'  const key = "d3.past-cbt.v1.{subject}-r6u-{sha(js(fixture))[:10]}";',a);assert n==1
 a=one(a,'window.fetch("/test/past/"+path,',f'window.fetch("/test/r6-{subject}/"+path,')
 # Selected claims, receipts and analysis are scoped to the selected bank. Shared iframe or global records are not required.
 a=one(a,'const result = {subject:"theory",mode:"all"',f'const result = {{subject:"{subject}",mode:"all"')
 a=one(a,'checkedSnapshot({result:JSON.stringify(data.result),snapshot:data.snapshot},"theory")',f'checkedSnapshot({{result:JSON.stringify(data.result),snapshot:data.snapshot}},"{subject}")')
 a=one(a,'analysisSubject:"theory",finished:',f'analysisSubject:"{subject}",finished:')
 a=one(a,'=>subject==="theory" ?',f'=>subject==="{subject}" ?')
 a=one(a,'records(query.get("subject")||"theory",',f'records(query.get("subject")||"{subject}",')
 a=one(a,'checkedSnapshot(rec,"theory")',f'checkedSnapshot(rec,"{subject}")')
 a=one(a,'describeTopic("theory",k)',f'describeTopic("{subject}",k)')
 a=a.replace('令和6年度上期・理論（筆記）の原典再組版',f'令和6年度上期・{label}（筆記）の原典再組版')
 b=one(b,'  const query=new URLSearchParams(preview.url.search);\n  if(formalModes',f'  const query=new URLSearchParams(preview.url.search);\n  if(!query.has("subject")) query.set("subject","{subject}");\n  if(formalModes')
 b=one(b,'studySelect(fields,"誤答の科目",[...studySubjects],"theory")',f'studySelect(fields,"誤答の科目",[...studySubjects],"{subject}")')
 # Mixed HTML combination tables + MathML still need full option names.
 if subject=='power':
  b=one(b,'''    if (p.columns.length && !entry.math) {
      const cells = p.columns.map((column, i) => column + " " + entry.cells[i]);
      radio.setAttribute("aria-label", [radio.value, ...cells].join("、"));
    } else {''','''    if (p.columns.length) {
      const cells = p.columns.map((column, i) => column + " " + entry.cells[i]);
      radio.setAttribute("aria-label", [radio.value, ...cells].join("、"));
    }
    if (!p.columns.length || entry.math) {''')
 return a+sep+b
def patch_page(page,all_subjects=False,subject=None,fixture=None):
 old=page.split('<script>',1)[1].rsplit('</script>',1)[0]
 script=ui.transform(old,all_subjects=all_subjects)
 if subject:script=attach_subject(script,subject,'電力' if subject=='power' else '法規',fixture)
 result=one(page,old,script)
 css=getattr(ui,'CSS','')
 if css:result=one(result,'</style>','\n'+css+'\n</style>')
 pin=base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
 result,n=re.subn(r"sha256-[A-Za-z0-9+/=]+",'sha256-'+pin,result,count=1)
 assert n==1 and 'closedKeys' not in script
 return result
def policy(page):return html.unescape(re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)"',page)[1])
def make_handler(prior,subject,fixture):
 a=prior.index('const pastCBT=');b=prior.index('\nconst appPast=',a);p=prior[a:b]
 p=one(p,'const pastCBT=',f'const r6_{subject}=')
 p=assign(p,'  const page=','')
 p=assign(p,',policy=','')
 p=assign(p,',bank=',hide(fixture))
 p=assign(p,'const fixture=',fixture)
 p=p.replace('/test/past/',f'/test/r6-{subject}/')
 p=one(p,'response.analysisSubject="theory";',f'response.analysisSubject="{subject}";')
 # All B slots are compulsory here; no change to existing theory route/keys.
 p=one(p,'(now<deadline&&selected===null))return reject(400);','(now<deadline&&choices.length>0&&selected===null))return reject(400);')
 return p
def main():
 p=argparse.ArgumentParser();p.add_argument('prior',type=Path);p.add_argument('output',type=Path);p.add_argument('--private',type=Path)
 a=p.parse_args();base=a.prior.read_text();assert sha(base)==prior_pin
 has=bool(a.private);work=base;meta={}
 for n in ('zeroPast','zeroSynthetic'):
  page=patch_page(value(base,'\nconst '+n+'='),all_subjects=(has and n=='zeroPast'))
  work=assign(work,'\nconst '+n+'=',page)
  work=assign(work,'\nconst '+n+'Policy=',policy(page));meta[n]=sha(page)
 orig=value(base,'\nconst thirdFullViews=')
 variants=[patch_page(x,all_subjects=has) for x in orig]
 assert len(set(map(policy,variants)))==1
 work=assign(work,'\nconst thirdFullViews=',variants)
 work=assign(work,'\nconst thirdFullPolicy=',policy(variants[0]))
 for i,pg in enumerate(variants,1):meta[str(i)]=sha(pg)
 if has:
  official=json.loads((a.private/'official.json').read_text())
  subjects={}
  for subject,label in [('power','電力'),('law','法規')]:
   fixture=packet(subject,label,a.private/(subject+'.json'),official[subject])
   endpoints=[value(base,'\nconst zeroPast=')]+orig
   handlers=make_handler(base,subject,fixture)
   key=f'const r6Pages_{subject}'
   pages=[patch_page(x,True,subject,fixture) for x in endpoints]
   subjects[subject]={'questions':fixture['course']['count'],'slots':fixture['course']['graded'],'seconds':fixture['course']['seconds'],'pages':[sha(x) for x in pages]}
   work+='\n'+handlers+'\n'+key+'='+js(pages)+';\n'+f'const r6Policies_{subject}='+js(list(map(policy,pages)))+';\n'
  routes=(here/'routes.mjs').read_text()
  hook='    if(url.pathname.startsWith("/test/past/"))return pastCBT(request,url);'
  work=one(work,hook,routes+'\n'+hook)
  meta['subjects']=subjects
 a.output.write_text(work);print(json.dumps({'prior':prior_pin,'worker':sha(work),'shells':meta},ensure_ascii=False,indent=2))
if __name__=='__main__': main()
