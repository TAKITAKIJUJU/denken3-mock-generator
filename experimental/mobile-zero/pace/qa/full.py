"""Spoiler-safe Pace full regressions. Args: private worker, proof-file, JSON output, [pace[/power|/law]:width]...
Uses private anonymous local browser contexts and a loopback worker. No materials or proof in output.
This file and local.mjs/geometry.js/actual-math-geometry.js must stay together; all are QA only.
"""
from pathlib import Path
import os,sys,subprocess,re,json,traceback,hashlib,base64,collections
from playwright.sync_api import sync_playwright,expect
B=Path(__file__).resolve().parents[1]
shared=Path(__file__).resolve().parent
layout=(shared/"geometry.js").read_text()
math_geometry=(shared/"actual-math-geometry.js").read_text()
(B/'tmp').mkdir(exist_ok=True)
os.environ['TMPDIR']=str(B/'tmp')
worker=Path(sys.argv[1]);token=Path(sys.argv[2]).read_text().strip()
proof=os.environ.get('PROOF_KIND','past')
assert re.fullmatch(r'[a-z-]+',proof)
out=Path(sys.argv[3])
cases=sys.argv[4:] or [f'pace{suffix}:{w}' for w in (320,360,390,412) for suffix in ('','/power','/law')]
assert all(re.fullmatch(r'(?:pace|[123])(?:/(?:power|law))?:(?:320|360|390|412)',p) for p in cases)
classes={'power':(17,14,20,90),'law':(13,10,16,65),'theory':(18,14,20,90)}
worker_hash=hashlib.sha256(worker.read_bytes()).hexdigest()
base=None
results={'worker':worker_hash,'status':'RUNNING','routes':[]}
def save():
 raw=json.dumps(results,ensure_ascii=False,indent=2)+'\n'
 assert token not in raw and not re.search(r'https?://|#past=|<svg|<math', raw)
 tmp=out.with_suffix('.tmp')
 tmp.write_text(raw)
 tmp.replace(out)
def sha(s):return hashlib.sha256(s).hexdigest()
def route(r):
 req=r.request
 options={base+'/test/'+path.split('/')[0]+'/'+suffix:'GET' for suffix in ('','power/','law/')}
 options.update({base+'/test/'+bank+'/bank':'GET' for bank in ('past','r6-law','r6-power')})
 options[base+api+'submit']='POST'
 href=req.url.split('#')[0]
 if (href not in options or req.method!=options[href] or token in href or 'cookie' in req.all_headers()):
  rep['network']['blocked']+=1;r.abort();return
 rep['network'][href.rsplit('/',1)[-1] or 'shell']+=1
 if href.endswith('/bank'):
  response=r.fetch()
  def contains_answer(v):
   if isinstance(v,list):return any(contains_answer(x) for x in v)
   if isinstance(v,dict):
    return any(k in {'correct','review','keys','rationales','solution','explanation','solution_figure','correctKey','answerKey'} and bool(item) or contains_answer(item) for k,item in v.items())
   return False
  if response.status!=200 or contains_answer(response.json()):
   rep['errors'].append('bad-bank');r.abort();return
  rep['screenedBanks']+=1
  r.fulfill(response=response)
  return
 r.continue_()
def btn(name):return page.get_by_role('button',name=name,exact=True).first
def tap(name):btn(name).tap()
def wait_question(n):
 page.wait_for_function(r"n=>document.querySelector('.question-head h2')?.innerText.replace(/\s/g,'')==='問'+n",arg=n)
def saved():page.wait_for_function("()=>document.querySelector('#save-status')?.textContent.trim()==='保存済'")
def stage(label):
 rep['status']='RUNNING'
 rep['stage']=label
 save()
def answer(i):
 row=page.locator('label.choice').nth(i);row.tap();expect(row.locator('input')).to_be_checked()
 rep['choiceTaps']+=1
def current():
 return page.evaluate("()=>Object.values(JSON.parse(Object.entries(localStorage).find(([k])=>k.startsWith('d3.past-cbt.v'))?.[1]||'{}'))[0]")
def jump(n):
 tap('問題一覧');page.locator('.jump-grid button').nth(n-1).tap();wait_question(n)
def flush():
 page.evaluate('()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done())))')
def plain():
 assert page.evaluate("()=>document.documentElement.scrollWidth<=innerWidth+1")
def noDialog():
 page.wait_for_function("()=>!document.querySelector('dialog[open]')")
def zooms(roots):
 zoom=roots.locator('.media-frame button[aria-label$="を拡大"],button.choice-zoom')
 for x in range(zoom.count()):
  b=zoom.nth(x); b.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})"); flush()
  before=page.locator('.workspace-scroll').evaluate('e=>e.scrollTop')
  b.tap()
  art=page.locator('dialog[open] .zoom-art');art.wait_for()
  page.wait_for_function("()=>document.querySelector('dialog[open] .zoom-tools [role=status]')?.textContent.includes('%')");flush()
  typ=art.evaluate("e=>['svg','math','table'].find(t=>e.querySelector(t))||'other'")
  assert typ!='other'
  if typ=='svg':
   minima=art.locator('svg text').evaluate_all("""a=>a.map(t=>{const m=t.getScreenCTM();return Math.round(parseFloat(getComputedStyle(t).fontSize)*Math.hypot(m.c,m.d)*10)/10})""")
   if minima:rep['minZoomSvgPx']=min(rep.get('minZoomSvgPx',999),min(minima))
  if typ=='math':assert not art.evaluate(math_geometry)
  plain()
  if not rep['zoom'][typ]:
   w=art.bounding_box()['width']
   tap('拡大');flush();assert art.bounding_box()['width']>w
   assert page.locator('dialog[open] .zoom-pan').evaluate("e=>{e.scrollTop=e.scrollHeight;e.scrollLeft=e.scrollWidth;return e.scrollHeight-e.clientHeight-e.scrollTop<2&&e.scrollWidth-e.clientWidth-e.scrollLeft<2}")
   tap('縮小');tap('原寸');tap('全体');flush()
   assert page.locator('dialog[open] .zoom-pan').evaluate("e=>Math.max(e.scrollWidth-e.clientWidth,e.scrollHeight-e.clientHeight)<=2")
   page.keyboard.press('Escape')
  else:tap('閉じる')
  noDialog();flush()
  expect(b).to_be_focused()
  delta=abs(before-page.locator('.workspace-scroll').evaluate('e=>e.scrollTop'))
  rep['maxScrollDeltaPx']=max(rep.get('maxScrollDeltaPx',0),delta)
  assert delta<=2
  rep['zoom'][typ]+=1
def media_snapshot():
 roots=page.locator('.practice-question')
 assert not btn('回答を選ぶ').count()
 assert not roots.evaluate(math_geometry)
 info=roots.evaluate(layout)
 if info['bad']:rep['layoutProblems']=info['bad']
 assert not info['bad']
 for group in ('visibleChoices','choiceLong','choiceGraphics','labelSample'):
  rep[group]=rep.get(group,0)+info[group]
 if info['svgMin']:rep['minSvgPx']=min(rep.get('minSvgPx',999),info['svgMin'])
 rep['minChoicePx']=min(rep.get('minChoicePx',999),info['minTap'])
 rep['minExamPaneHeight']=min(rep.get('minExamPaneHeight',999),info['availableHeight'])
 rep['noSheetQuestionCount']+=1
 assert roots.locator('img,iframe,object,embed,a[href*=".pdf"]').count()==0
 assert roots.evaluate("""r=>[...r.querySelectorAll('math')].every(m=> {
 const q=m.getBoundingClientRect(), row=m.children.length===1&&m.firstElementChild.localName==='mrow'?m.firstElementChild:m;
 const xs=[...row.children].filter(e=>e.localName!=='mspace').map(e=>e.getBoundingClientRect());
 return q.height>0&&q.width>0&&getComputedStyle(m).display.includes('math')&&xs.every((x,i)=>!i||x.left>=xs[i-1].right-.5||x.top<xs[i-1].bottom-.01);
 })""")
 assert page.evaluate("()=>document.documentElement.scrollWidth<=innerWidth+1")
 zooms(roots)
 if roots.locator('.question-figure-tools').count():
  tap('回答欄へ');flush()
  assert page.evaluate("()=>{let l=document.querySelector('fieldset legend'),v=document.querySelector('.workspace-scroll').getBoundingClientRect(),r=l.getBoundingClientRect();return l===document.activeElement&&r.top>=v.top-1&&r.bottom<=v.bottom+1}")
  rep['jumpToAnswer']+=1
 return {k:roots.locator(sel).count() for k,sel in [('math','figure math'),('svg','figure svg'),('table','table')]}
def check_home():
 plain()
 nav=page.get_by_role('navigation',name='学習モード')
 nav.locator('summary').nth(3).wait_for()
 assert nav.locator('summary').count()==4 and not page.locator('.z-engraving').count()
 for i,(letter,label) in enumerate(zip('ABCD',('年度別過去問改変模試','完全オリジナル模試','分野別演習','弱点補強演習'))):
  summary=nav.locator('summary').nth(i)
  assert summary.locator('b').inner_text()==letter
  assert label in summary.inner_text()
  assert '準備中' in summary.inner_text()
  if not i:
   summary.tap();assert nav.locator('details[open]').count()==1
   summary.tap();assert nav.locator('details[open]').count()==0
 assert nav.get_by_role('link',name=re.compile('その他の模試')).count()==1
 assert btn('再開').count()==0
 rep['homeModePicker']=True
def check_subject_nav():
 plain()

 nav=page.get_by_role('navigation',name='科目を選ぶ')
 assert nav.locator(':scope > *').count()==3
 for (key,label) in zip(('theory','power','law'),('理論','電力','法規')):
  if key==subject:expect(nav.locator('[aria-current=page]')).to_have_text(label)
  else:
   want='/test/'+path.split('/')[0]+'/'+(key+'/' if key!='theory' else '')+'#/mock'
   expect(nav.get_by_role('link',name=label,exact=True)).to_have_attribute('href',want)
 assert btn('再開').count()==0
 rep['otherPapersSubjectSwitch']=True
def switch_cycle(view):
 # Only this subject has data. Round-trip via both other subjects.
 labels={'theory':'理論','power':'電力','law':'法規'}
 original=current()
 transitions=[]
 for k in [u for u in labels if u!=subject]+[subject]:
  nav=page.get_by_role('navigation',name='科目を選ぶ')
  nav.get_by_role('link',name=labels[k],exact=True).tap()
  expect(nav.locator('[aria-current=page]')).to_have_text(labels[k])
  assert page.evaluate('()=>location.hash')=='#/'+view and token not in page.url
  plain()
  if view=='analysis':
   page.locator('.z-summary' if k==subject else '.study-empty').first.wait_for()
   assert page.locator('.z-summary').count()==int(k==subject)
   if k==subject:assert int(page.locator('.z-summary .z-score strong').first.inner_text())==original['result']['score']
  elif view=='history':
   page.locator('.z-journal').first.wait_for()
   assert btn('結果を表示').count()==int(k==subject)
   assert not btn('再開').count()
  else:
   page.get_by_role('button',name=re.compile('開始')).first.wait_for()
   assert not btn('再開').count()
  assert current()==original
  transitions.append(k)
 rep['subjectTransitions'][view]=transitions
def exercise():
 stage('launched new isolated context')
 response=page.goto(base+f'/test/{path}/#'+proof+'='+token,wait_until='domcontentloaded')
 assert response.status==200
 text=response.text()
 csp=response.headers['content-security-policy']
 rawStyle=re.search(r'<style[^>]*>(.*?)</style>',text,re.S).group(1).encode()
 scripts=re.findall(r'<script[^>]*>(.*?)</script>',text,re.S)
 assert scripts and all('sha256-'+base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() in csp for s in scripts)
 assert "default-src 'none'" in csp and "connect-src 'self'" in csp and "'unsafe-eval'" not in csp
 assert 'no-store' in response.headers['cache-control'] and 'noindex' in response.headers.get('x-robots-tag','')
 assert token not in text
 rep['styleSha']=sha(rawStyle);rep['scriptSha']=sha('\n'.join(scripts).encode())
 stage('preview served, CSP validated')
 check_home()
 page.get_by_role('link',name=re.compile('その他の模試')).tap()
 page.wait_for_function("()=>location.hash.startsWith('#/mock')")
 check_subject_nav()
 switch_cycle('mock')
 page.get_by_role('button',name=re.compile('開始')).first.tap()
 tap('開始する');wait_question(1);saved()
 assert token not in page.url and rep['network']['submit']==0 and rep['screenedBanks']>=1
 assert not btn('回答を選ぶ').count() and not page.locator('dialog[open]').count()
 assert re.search(r'/\s*'+str(slots)+r'欄',page.locator('#unanswered').inner_text())
 assert re.match(r'残り ?'+str(minutes)+r':00|残り ?'+str(minutes-1)+r':59',page.locator('#remaining').inner_text()),'initial clock'
 for key in ('snapshot','review','correct','keys'):assert key not in current()
 answer(1);tap('見直し');saved();tap('次へ');wait_question(2)
 tap('メニュー');tap('保存して中断');tap('保存して一覧へ')
 page.get_by_role('link',name='模試',exact=True).first.tap()
 page.wait_for_function("()=>location.hash.startsWith('#/mock')")
 assert btn('再開').count()==0
 check_subject_nav()
 state=current();assert state is not None and len(state['answers'])==len(state['flags'])==1
 page.get_by_role('link',name='ホーム',exact=True).first.tap()
 page.wait_for_function("()=>location.hash==='#/'")
 assert btn('再開').count()==0 and current()==state
 check_home()
 page.get_by_role('link',name='履歴',exact=True).first.tap()
 tap('再開');wait_question(2);assert current()==state
 page.reload();wait_question(2);assert current()==state;tap('前へ');wait_question(1);expect(page.locator('.review-flag')).to_have_attribute('aria-pressed','true')
 expect(page.locator('label.choice').nth(1).locator('input')).to_be_checked()
 stage('persisted answer, review flag and cursor through history + reload')
 media=collections.Counter()
 for n in range(1,(count if mandatory else 16)+1):
  wait_question(n);rep['atQ']=n
  assert page.locator('label.choice').count()==(5 if n<=n_a else 10)
  assert not btn('このB問題を選ぶ').count()
  media.update(media_snapshot())
  answer(4)
  if n>n_a:answer(9)
  if n<(count if mandatory else 16):tap('次へ')
 if not mandatory:
  tap('問題一覧');tap('終了確認へ')
  btn('選択Bへ移動').wait_for();assert btn('提出して採点').count()==0
  tap('受験を続ける')
  selected=17 if width in (320,390) else 18;other=35-selected;rep['finalRoute']=selected
  for i,n in enumerate((other,selected)):
   jump(n);rep['atQ']=n
   assert page.locator('input[type=radio]:disabled').count()==10
   media.update(media_snapshot())
   tap('このB問題を選ぶ')
   if i:
    tap('閉じる');assert current()['selected']==str(other)
    tap('このB問題を選ぶ');tap('回答を消して変更')
   saved();assert current()['selected']==str(n)
   answer(4);answer(9);saved()
   rep['electiveVisited'].append(n)
  assert not any(k.startswith(str(other)+'.') for k in current()['answers'])
 else:
  saved();assert current()['selected'] is None
  assert len(current()['answers'])==slots
 stage('all required questions and B sections reached')
 rep['visits']=count;rep['media']=dict(media);rep['slots']=slots;rep['minutes']=minutes
 if not mandatory:assert media=={'math':27,'svg':22,'table':5}
 elif subject=='power':assert media=={'math':11,'svg':3,'table':5}
 else:assert media=={'math':3,'svg':2,'table':9}
 assert rep['noSheetQuestionCount']==count
 assert rep['visibleChoices']==5*(slots+(0 if mandatory else 2))
 assert rep['zoom']==media
 saved();assert len(current()['answers'])==slots
 assert not any(x in current() for x in ('review','snapshot','correct','keys'))
 assert rep['network']['bank']==rep['screenedBanks']
 rep['preSubmitBanks']=rep['screenedBanks']
 stage('paper rendered with native media; zoom restored focus')
 tap('問題一覧');tap('終了確認へ');btn('提出して採点').wait_for()
 assert rep['network']['submit']==0
 tap('提出して採点');page.locator('#result').wait_for()
 checked=current();assert checked['result']['maximum']==100 and checked['result']['unanswered']==0 and len(checked['review'])==slots
 assert rep['network']['submit']==1
 plain()
 tap('問題別に復習');page.locator('.review-details').first.wait_for()
 plain();assert page.locator('#study-nav').is_hidden()
 tap('採点結果へ');tap('成績分析へ');page.locator('.z-summary').wait_for();plain()
 assert int(page.locator('.z-summary .z-score strong').first.inner_text())==checked['result']['score']
 switch_cycle('analysis')
 page.get_by_role('link',name='履歴',exact=True).first.tap();btn('該当問題を復習').wait_for();plain()
 switch_cycle('history')
 assert page.evaluate("()=>localStorage.unrelated==='sentinel'&&sessionStorage.unrelated==='sentinel'&&!Object.keys(localStorage).some(k=>k!=='unrelated'&&!k.startsWith('d3.past-cbt.'))")
 assert rep['network']['bank']==rep['screenedBanks'] and rep['network']['bank']>=2
 assert not rep['network']['blocked'] and not rep['errors']
 rep.pop('atQ',None)
 assert rep['network']['submit']==1
 stage('one graded submission, review, history and analysis, three subject cycles')
 rep['status']='PASS'
 save()
server=subprocess.Popen(['node',str(shared/'local.mjs'),str(worker)],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
try:
 base=server.stdout.readline().strip();assert re.fullmatch(r'http://127.0.0.1:\d+',base)
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/tmp/chromium'),ignore_default_args=['--disable-dev-shm-usage'],args=['--no-sandbox','--disable-gpu','--disable-crash-reporter','--disable-extensions','--disable-background-networking','--renderer-process-limit=2','--disk-cache-size=4096','--disable-software-rasterizer'])
  results['chromium']=browser.version
  for case in cases:
   path,s=case.split(':');width=int(s)
   subject=path.split('/')[1] if '/' in path else 'theory';count,n_a,slots,minutes=classes[subject]
   mandatory=subject!='theory';api='/test/'+('r6-'+subject if mandatory else 'past')+'/'
   rep={'subjectTransitions':{},'screenedBanks':0,'zoom':collections.Counter(),'noSheetQuestionCount':0,'jumpToAnswer':0,'path':path,'width':width,'subject':subject,'network':collections.Counter(),'errors':[],'choiceTaps':0,'electiveVisited':[]}
   results['routes'].append(rep)
   ctx=browser.new_context(viewport={'width':width,'height':{320:568,360:640,390:750,412:855}[width]},is_mobile=True,device_scale_factor=2,has_touch=True,service_workers='block',locale='ja-JP',reduced_motion='reduce' if width in (360,412) else 'no-preference')
   ctx.add_init_script("localStorage.unrelated='sentinel';sessionStorage.unrelated='sentinel'")
   page=ctx.new_page();page.set_default_timeout(7000)
   page.on('pageerror',lambda e:rep['errors'].append(type(e).__name__))
   page.on('requestfailed',lambda e:rep['errors'].append('requestfailed'))
   page.on('console',lambda e:rep['errors'].append('CSP') if e.type=='error' and 'Content Security Policy' in e.text else None)
   ctx.route('**/*',route)
   try:exercise()
   except Exception as ex:
    rep['status']='ERROR';rep['failure']={'class':type(ex).__name__,'lines':[l.lineno for l in traceback.extract_tb(ex.__traceback__) if str(Path(l.filename).resolve())==str(Path(__file__).resolve())]}
    save()
   finally:ctx.close()
   print(case,rep['status'],rep.get('failure'),rep.get('stage'),flush=True)
  browser.close()
 results['status']='PASS' if all(r['status']=='PASS' for r in results['routes']) else 'ERROR'

finally:
 save();server.terminate();server.wait()
sys.exit(results['status']!='PASS')
