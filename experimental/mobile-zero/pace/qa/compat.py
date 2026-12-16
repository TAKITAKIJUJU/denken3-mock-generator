"""Read a temporary test-only unfinished attempt across existing previews.
Never queries a remote host. Invoke with Worker, proof file and evidence path."""
import collections,hashlib,json,os,re,subprocess,sys,traceback
from pathlib import Path
from playwright.sync_api import expect,sync_playwright
B=Path(__file__).resolve().parent
tmp=B.parent/'tmp';tmp.mkdir(exist_ok=True);os.environ['TMPDIR']=str(tmp)
worker,proof,out=map(Path,sys.argv[1:])
token=proof.read_text().strip()
report={'worker':hashlib.sha256(worker.read_bytes()).hexdigest(),'status':'RUNNING','results':[]}
srv=subprocess.Popen(['node',str(B/'local.mjs'),str(worker)],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
def save():
 dump=json.dumps(report,indent=2)+'\n'
 assert token not in dump and not re.search(r'https?://|<svg|<math',dump)
 out.write_text(dump)
def case(pw,width,bank):
 suffix='/' if bank=='theory' else '/'+bank+'/'
 base=origin+'/test/'
 paths={base+prefix+suffix for prefix in ('1','2','3','pace')}|{base+('past' if bank=='theory' else 'r6-'+bank)+'/bank'}
 rep={'subject':bank,'width':width,'sequence':[],'status':'RUNNING','blocked':0,'errors':[]}
 report['results'].append(rep)
 ctx=pw.new_context(viewport={'width':width,'height':{320:568,360:640,390:750,412:855}[width]},is_mobile=True,device_scale_factor=2,has_touch=True,service_workers='block',locale='ja-JP')
 def allow(r):
  req=r.request
  if req.method!='GET' or req.url.split('#')[0] not in paths or token in req.url.split('#')[0] or 'cookie' in req.all_headers():
   rep['blocked']+=1;r.abort()
  else:r.continue_()
 ctx.route('**/*',allow)
 page=ctx.new_page();page.set_default_timeout(6000)
 page.on('pageerror',lambda e:rep['errors'].append(type(e).__name__))
 def btn(name):return page.get_by_role('button',name=name,exact=True).first
 def tap(name):btn(name).tap()
 def saved():expect(page.locator('#save-status')).to_have_text('保存済')
 def question(i):expect(page.locator('.question-head h2')).to_have_text('問'+str(i))
 def leave():
  tap('メニュー');tap('保存して中断');tap('保存して一覧へ');btn('再開').wait_for()
 def stash():return page.evaluate("()=>Object.entries(localStorage).filter(es=>es[0].startsWith('d3.past-cbt.v'))")
 try:
  page.goto(base+'2'+suffix+'#past='+token)
  page.get_by_role('link',name=re.compile('その他の模試')).tap()
  page.get_by_role('button',name=re.compile('開始')).first.tap()
  tap('開始する');question(1);saved()
  page.locator('label.choice').nth(1).tap();saved()
  tap('見直し');saved();tap('次へ');question(2);leave()
  before=stash()
  assert len(before)==1 and token not in str(before)
  for design in ('pace','1','3','2','pace'):
   page.goto(base+design+suffix+'#/history')
   btn('再開').wait_for();assert stash()==before
   tap('再開');question(2);saved();assert stash()==before
   tap('前へ');question(1)
   expect(page.locator('label.choice').nth(1).locator('input')).to_be_checked()
   expect(page.locator('.review-flag')).to_have_attribute('aria-pressed','true')
   tap('次へ');question(2);leave()
   # Normal save may advance a revision, but the immutable sheet and choices must match.
   one=stash()
   assert len(one)==1 and one[0][0]==before[0][0]
   prior=json.loads(before[0][1]);now=json.loads(one[0][1])
   for v in [prior,now]:
    for entry in v.values():entry.pop('version',None)
   assert prior==now
   before=one
   rep['sequence'].append(design)
   save()
  assert not rep['errors'] and not rep['blocked']
  rep['status']='PASS'
 except Exception as e:
  rep['status']='ERROR';rep['failure']={'type':type(e).__name__,'lines':[q.lineno for q in traceback.extract_tb(e.__traceback__) if q.filename==__file__]}
 finally:
  ctx.close();save();print(bank,rep['status'],rep.get('failure'),flush=True)
try:
 origin=srv.stdout.readline().strip();assert re.fullmatch('http://127.0.0.1:[0-9]+',origin)
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM','/tmp/chromium'),ignore_default_args=['--disable-dev-shm-usage'],args=['--no-sandbox','--disable-gpu','--disable-extensions','--disable-background-networking'])
  report['chromium']=browser.version
  for i,subject in enumerate(('theory','power','law')):case(browser,[320,390,412][i],subject)
  report['status']='PASS' if all(r['status']=='PASS' for r in report['results']) else 'ERROR'
  browser.close()
finally:
 srv.terminate();srv.wait();save()
sys.exit(report['status']!='PASS')
