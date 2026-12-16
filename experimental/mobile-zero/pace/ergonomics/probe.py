"""Eight-angle regression and negative control. Local synthetic survey ONLY.
The UI is the actual compiled, unmodified app. Supply artificial test rows only to
a loopback GET; submit is disabled here. Cells are a synthetic DOM stress test."""
from pathlib import Path
import os,sys,subprocess,re,json,traceback,hashlib,base64,collections
from playwright.sync_api import sync_playwright,expect
B=Path(__file__).resolve().parent
os.environ['TMPDIR']=str(B/'tmp');(B/'tmp').mkdir(exist_ok=True)
worker,tokenfile,tag,shell=sys.argv[1:5]
assert shell in ('zero-compare','app-compare','pace/compare','pace/compare-before') and re.fullmatch(r'\w+',tag)
token=Path(tokenfile).read_text().strip()
server=subprocess.Popen(['node',str(B/'local.mjs'),worker],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
base=server.stdout.readline().strip()
api=base+'/test/rich/bank'
url=base+'/test/'+shell+'/'
rep={'worker':hashlib.sha256(Path(worker).read_bytes()).hexdigest(),'status':'RUNNING','results':[], 'edition':'rich','errors':[]}
out=B/'trace'/(tag+'-math.json')
def save():out.write_text(json.dumps(rep,ensure_ascii=False,indent=1))
probes=json.loads((B/'math-probes.json').read_text())
geometry=(B/'math-geometry.js').read_text()
def wrap(v):return '<math xmlns="http://www.w3.org/1998/Math/MathML">'+v+'</math>'
def route(r):
 req=r.request
 if req.method!='GET' or req.url.split('#')[0] not in (url,api):
  rep['errors'].append('unauthorized');r.abort();return
 if req.url.split('#')[0]==api:
  original=r.fetch()
  bank=original.json()
  for i,(name,probe) in enumerate(probes.items()):bank['rows'][i]['figure']=wrap(probe)
  rep['tableIndex']=next(i for i,x in enumerate(bank['rows']) if x['parts'][0].get('columns'))
  r.fulfill(response=original,json=bank)
 else:r.continue_()
def button(name):return pg.get_by_role('button',name=name,exact=True).first
def modal_closed():pg.wait_for_function("()=>!document.querySelector('dialog[open]')")
def stage(name):record['stage']=name;save()
def verify(place):
 issues=place.evaluate(geometry)
 if issues:record['errors']=issues;save()
 assert not issues
 assert pg.evaluate("()=>document.documentElement.scrollWidth<=innerWidth")
def question(n):
 pg.wait_for_function(r"n=>document.querySelector('.question-head h2')?.textContent.replace(/\s/g,'')==='問'+n",arg=n)
def jump(n):
 button('問題一覧').click()
 pg.locator('.jump-grid button').nth(n-1).click()
 question(n)
def zoom_and_pan(lane):
 assert lane.evaluate('e=>e.scrollWidth>e.clientWidth')
 lane.evaluate("e=>e.scrollLeft=e.scrollWidth")
 assert lane.evaluate('e=>e.scrollLeft+e.clientWidth>=e.scrollWidth-1')
 b=lane.locator("xpath=ancestor::*[contains(@class,'media-frame')][1]").locator("button[aria-label$=を拡大]").first
 b.click();dlg=pg.locator("dialog[open]")
 expect(dlg.locator("math").first).to_be_visible()
 verify(dlg)
 button("拡大").click()
 assert dlg.locator(".zoom-pan").evaluate("e=>e.scrollWidth>e.clientWidth")
 pg.keyboard.press("Escape");modal_closed();expect(b).to_be_focused()
 assert lane.evaluate("e=>e.scrollLeft+e.clientWidth>=e.scrollWidth-1")
 record['zoomAndPan']+=1
def run():
 pg.goto(url+'#rich='+token)
 pg.locator('.z-other').first.click()
 pg.get_by_role('button',name=re.compile('開始')).first.click()
 button('開始する').click();question(1)
 stage("start")
 root=pg.locator(".practice-question")
 for i,(name,v) in enumerate(probes.items()):
  if i:button("次へ").click();question(i+1)
  stage(name)
  m=root.locator('figure math').first
  expect(m).to_have_text(re.sub('<[^>]+>','',v))
  m.evaluate("(e,k)=>e.dataset.probe=k",name)
  if name not in ('fraction','radical','matrix'):assert m.evaluate('e=>e.childElementCount===1&&e.firstElementChild.localName==="mrow"')
  for scale in ("100%","150%"):
   pg.evaluate("s=>document.documentElement.style.fontSize=s",scale);verify(root)
   if name=='long':zoom_and_pan(m.locator('xpath=..'))
   record['positiveProbeScaleStates']+=1
  if name=="complex":
   m.evaluate("""e=>{e.firstElementChild.replaceWith(...e.firstElementChild.childNodes);e.style.display='block'}""")
   bad=set(root.evaluate(geometry));record['negative']=sorted(bad)
   assert {'display','complex'}<=bad
  pg.evaluate("()=>document.documentElement.style.fontSize='100%'")
 stage("cell")
 jump(rep["tableIndex"]+1)
 table=root.locator('.table').first
 table.evaluate("""(e,p)=>{const row=e.querySelector('tbody tr');while(row.querySelectorAll('td').length<4)row.append(document.createElement('td'));[...row.querySelectorAll('td')].forEach((c,i)=>{
 c.innerHTML=i%2?p[1]:p[0];c.dataset.probe='cell'
 })}""",[wrap(probes['complex']),wrap(probes['units'])])
 assert table.locator('td math').count()>=2
 assert table.locator('td math').first.evaluate("e=>!getComputedStyle(e).display.includes('block')")
 for scale in ("100%","150%"):
  pg.evaluate("s=>document.documentElement.style.fontSize=s",scale)
  verify(root);zoom_and_pan(table);record['positiveProbeScaleStates']+=1
 stage("complete")
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/tmp/chromium'),ignore_default_args=['--disable-dev-shm-usage'],args=['--no-sandbox','--disable-gpu','--disable-crash-reporter','--disable-extensions','--disable-background-networking','--renderer-process-limit=2','--disk-cache-size=4096','--disable-software-rasterizer'])
  rep['chromium']=browser.version
  for w,h in ((320,568),(360,640),(390,750),(412,855)):
   record={"width":w,"zoomAndPan":0,"positiveProbeScaleStates":0}
   rep['results'].append(record)
   ctx=browser.new_context(viewport={'width':w,'height':h},is_mobile=True,device_scale_factor=2,has_touch=True,service_workers='block',locale='ja-JP')
   ctx.route('**/*',route)
   pg=ctx.new_page();pg.set_default_timeout(7000)
   pg.on('pageerror',lambda e:rep['errors'].append(type(e).__name__))
   run();ctx.close()
  browser.close()
 assert not rep['errors']
 rep['status']='PASS'
except Exception as ex:
 rep['status']='ERROR';rep['failure']={'type':type(ex).__name__,'lines':[l.lineno for l in traceback.extract_tb(ex.__traceback__) if l.filename==__file__]}
finally:
 save();print(rep);server.terminate();server.wait()
sys.exit(rep['status']!='PASS')
