"""Additional local-only Pace UI checks. No real paper screens or response text exported."""
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
import re,sys,os,subprocess,hashlib,json,traceback
from collections import Counter
here=Path(__file__).resolve().parent
worker,token_file,tag=sys.argv[1:4]
assert re.fullmatch(r'[a-z_0-9]+',tag)
token=Path(token_file).read_text().strip()
for d in ['tmp','screens','trace']:(here/d).mkdir(exist_ok=True)
os.environ['TMPDIR']=str(here/'tmp')
server=subprocess.Popen(['node',str(here/'local.mjs'),worker],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
base=server.stdout.readline().strip()
assert re.fullmatch(r'http://127\.0\.0\.1:\d+',base)
out=here/'trace'/(tag+'-usability.json')
results=dict(status='RUNNING',worker=hashlib.sha256(Path(worker).read_bytes()).hexdigest(),mode='synthetic only; matched screenshot states from local neutral display fixture; no submit for fixture',cases=[])
def save():
 txt=json.dumps(results,indent=1,ensure_ascii=False)
 assert token not in txt and '#rich=' not in txt
 out.write_text(txt+'\n')
def btn(name):return pg.get_by_role('button',name=name,exact=True).first
def tap(name):btn(name).tap()
def frame():pg.evaluate("()=>new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok())))")
def idle():
 frame()
 pg.evaluate("()=>Promise.allSettled(document.getAnimations().filter(a=>a.effect?.getComputedTiming().iterations<100).map(a=>a.finished))")
def stage(name):case['stage']=name;save()
def close():pg.keyboard.press('Escape');pg.wait_for_function("()=>!document.querySelector('dialog[open]')")
def q(n):
 pg.wait_for_function(r"n=>document.querySelector('.question-head h2')?.innerText.replace(/\s/g,'')==='問'+n",arg=n)
def saved():pg.wait_for_function("()=>document.getElementById('save-status')?.textContent==='保存済'")
def issue(name):
 if name not in case['issues']:case['issues'].append(name)
def detect(stage):
 idle()
 o=pg.evaluate('''()=>{
 const q=s=>document.querySelector(s),r=s=>q(s)?.getBoundingClientRect(),modal=q('dialog[open]'),b=r('.cbt-footer'),v=r('.workspace-scroll'),nav=r('#study-nav'),h=r('.cbt-head'),d=r('dialog[open]'),shown=e=>e.checkVisibility()&&e.getBoundingClientRect().width;
 const controls=[...(modal||document).querySelectorAll('label.choice,button,summary,a[href],select')].filter(shown);
 const rects=controls.map(e=>e.getBoundingClientRect());
 const minSide=(e)=>{const a=e.getBoundingClientRect();return Math.min(a.height,a.width)};
 const sizes=controls.map(minSide);
 const px=x=>Math.round(x*10)/10;
 const bleed=controls.filter((e,i)=>rects[i].left<-.5||rects[i].right>innerWidth+.5).map(e=>e.tagName+':'+e.className);
 const small=controls.filter((e,i)=>sizes[i]<43.9).map(e=>e.tagName+':'+e.className);
 const stuck=controls.filter((e,i)=>e.clientWidth>0&&e.scrollWidth>e.clientWidth+1&&['hidden','clip'].includes(getComputedStyle(e).overflowX)).map(e=>e.tagName+':'+e.className);
 return {width:innerWidth,height:innerHeight,font:getComputedStyle(document.documentElement).fontSize,head:h?px(h.height):null,foot:b?px(b.height):null,reading:v?px(v.height):null,
 x:Math.max(0,document.documentElement.scrollWidth-innerWidth,v?q('.workspace-scroll').scrollWidth-q('.workspace-scroll').clientWidth:0),
 footerInterference:!!(v&&b&&(b.top<v.bottom-.5||b.bottom>innerHeight+.5)),appNavInExam:!!(h&&nav?.width),dialogOffscreen:!!(d&&(d.top<-.5||d.bottom>innerHeight+.5)),
 minTarget:Math.min(...sizes.map(px),9999),small,bleed,stuck};
 }''')
 case['screens'][stage]=o
 for k in ('x','footerInterference','appNavInExam','dialogOffscreen','small','bleed','stuck'):
  if o[k]:issue(stage+':'+k)
 if case['scale']=='150%' and o['font']!='24px':issue(stage+':fontScale')
 if shot and stage in ('home','mock','exam','options','index','zoom','analysis','history'):
  assert case['scale']=='100%' and '/test/pace/compare' in pg.url and case['neutralFixture']
  assert pg.evaluate('()=>!document.querySelector(".review-details")')
  pg.screenshot(path=here/'screens'/(tag+'-'+case['variant']+'-'+str(case['width'])+'-'+stage+'.png'),scale='css',animations='disabled')
 save()
def neutral(bank,idx=0):
 # Thoroughly replace first item with a purely graphical, non-academic layout target; preserve stable IDs.
 x=bank['rows'][idx];x.update(stem='画面の読みやすさを確認するためのサンプルです。図と各行の間隔を見比べてください。',stemBlocks=[],
 figure='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 114" role="img" aria-label="表示確認用の折れ線"><path d="M20 12V95H303 M20 63H303 M20 35H303" stroke="#becade" fill="none"/><path d="M20 78 L83 46 L146 60 L209 17 L272 38" fill="none" stroke="#294cc0" stroke-width="2.4"/><g fill="#294cc0"><circle r="3.6" cx="20" cy="78"/><circle r="3.6" cx="83" cy="46"/><circle r="3.6" cx="146" cy="60"/><circle r="3.6" cx="209" cy="17"/><circle r="3.6" cx="272" cy="38"/></g></svg>')
 p=x['parts'][0];p.update(prompt='',promptBlocks=[],columns=[])
 for i,z in enumerate(p['choices']):z.update(text=['短い表示','複数行の表示を確認するための長めのサンプルです。','文字の大きさ','図表の余白','行間の確認'][i],math='',cells=[])
def intercept(r):
 req=r.request;url=req.url.split('#')[0]
 if url not in [base+path,base+'/test/rich/bank'] or req.method!='GET' or token in url or 'cookie' in req.all_headers():
  case['errors'].append('Unexpected network request');r.abort();return
 case['network']['shell' if url==base+path else 'synthetic']+=1
 if url==base+'/test/rich/bank':
  res=r.fetch();bank=res.json()
  if shot:
   neutral(bank)
   case['neutralFixture']=True
  else:
   neutral(bank,2)
   row=bank['rows'][2]
   opts=row['parts'][0]['choices']
   opts[0].update(text='',math=row['figure'])
   opts[1].update(text='文字サイズの変更に合わせて長い行が欠けずに表示されることを確認します。'*3)
   case['choiceFixture']=True
  r.fulfill(response=res,json=bank);return
 r.continue_()
def controls(name):
 b=btn(name);b.focus();b.press('Enter');dlg=pg.locator('dialog[open]');dlg.wait_for()
 assert dlg.get_attribute('aria-labelledby') and pg.evaluate("()=>!!document.activeElement.closest('dialog')")
 for key in ['Tab','Shift+Tab']:
  for _ in range(4):
   pg.keyboard.press(key)
   assert pg.evaluate("()=>!!document.activeElement.closest('dialog')||document.activeElement===document.body")
 close();expect(b).to_be_focused()
 case['keyboard']+=1
def run():
 rsp=pg.goto(base+path+'#rich='+token)
 assert rsp.status==200 and 'no-store' in rsp.headers['cache-control']
 pg.locator('.z-other').first.wait_for()
 assert token not in pg.url
 pg.evaluate("s=>document.documentElement.style.fontSize=s",case['scale'])
 assert pg.evaluate("()=>matchMedia('(prefers-reduced-motion: reduce)').matches")==case['reducedMotion']
 stage('home');detect('home')
 pg.locator('.z-other').first.tap()
 start=pg.get_by_role('button',name=re.compile('開始')).first
 start.wait_for();stage('mock');detect('mock')
 start.tap();btn('開始する').wait_for();detect('confirm')
 tap('開始する');q(1);saved()
 assert not pg.locator('dialog[open]').count() and pg.locator('label.choice').count()==5
 stage('exam');detect('exam')
 # Continuous input, with final rendered and persisted state checked after action.
 p=pg.locator('.workspace-scroll')
 if shot:
  assert pg.locator('.practice-question').inner_text().find('サンプル')>=0
  pg.locator('label.choice').nth(2).tap();saved()
  p.evaluate("e=>e.scrollTop=e.scrollHeight");detect('options')
  tap('見直し');tap('問題一覧');pg.locator('.jump-grid button').first.wait_for();detect('index');close()
  b=pg.locator('.media-frame button[aria-label$="を拡大"]').first;b.tap()
  pg.locator('dialog[open] .zoom-art').wait_for();detect('zoom');close()
  return
 controls('問題一覧');controls('メニュー')
 duration=pg.locator('.z-controls button').last.evaluate("""b=>{
 const style=getComputedStyle(b);
 return {durationMs:Math.round(parseFloat(style.transitionDuration)*1000),property:style.transitionProperty};
 }""")
 case['bottomActionRelease']=duration
 assert duration['durationMs'] <= (0 if case['reducedMotion'] else 150)
 if duration['durationMs']:assert duration['property']=='opacity'
 stage('short viewport')
 pg.set_viewport_size(dict(width=case['width'],height=case['height']-108));detect('short')
 for i in [0,4,1]:
  label=pg.locator('label.choice').nth(i)
  label.tap();expect(label.locator('input')).to_be_checked()
 assert pg.locator('input[type=radio]:checked').count()==1
 case['nativeTouchSelections']=3
 saved()
 tap('問題一覧');pg.locator('.jump-grid button').first.wait_for();detect('shortIndex');close()
 b=pg.locator('.media-frame button[aria-label$="を拡大"]').first
 b.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})");frame()
 before=p.evaluate('e=>e.scrollTop')
 b.press('Enter');pg.locator('dialog[open] .zoom-art').wait_for()
 detect('shortZoom');tap('拡大')
 pan=pg.locator('.zoom-pan').evaluate("e=>{e.scrollTop=e.scrollHeight; e.scrollLeft=e.scrollWidth;return [e.scrollHeight-e.scrollTop-e.clientHeight,e.scrollWidth-e.scrollLeft-e.clientWidth]}")
 assert max(pan)<=2
 frame()
 case['panThumb']=pg.locator('.zoom-tools').evaluate("""e=>{
 const cs=getComputedStyle(e);
 const dx=parseFloat(cs.getPropertyValue('--pan-x'))/100;
 const dw=parseFloat(cs.getPropertyValue('--pan-width'));
 return {start:dx,fraction:dw,end:dx+dw}
 }""")
 thumb=case['panThumb']
 assert 0<thumb['fraction']<1 and 0<thumb['start']<1 and abs(thumb['end']-1)<.01
 close();expect(b).to_be_focused()
 frame()
 if abs(before-p.evaluate('e=>e.scrollTop'))>2:issue('shortZoom:scroll')
 case['zoomKeyboard']=True
 pg.set_viewport_size(dict(width=case['width'],height=case['height']));detect('portrait')
 stage('rapid input')
 # Programmatic DOM clicks in a single task; three physical touch simulations are separate above.
 z=pg.evaluate("""()=>{
 const e=s=>document.querySelector(s),a=[...document.querySelectorAll('label.choice')];
 const m=e('.review-flag');
 for(let i=0;i<13;i++){a[i%5].click();m.click()}
 return {single:a.filter(e=>e.querySelector('input').checked).length===1&&a[2].querySelector('input').checked,flag:m.ariaPressed==='true',
 anims:document.getAnimations().map(a=>a.effect?.getTiming().duration).filter(Number.isFinite)};
 }""")
 assert z['single'] and z['flag']
 if case['reducedMotion'] and max(z['anims']+[0])>1:issue('motion:still moving')
 case['transitionsDuringRepeatedInputMs']=z['anims']
 saved()
 pg.reload();q(1);saved()
 assert pg.locator('label.choice').nth(2).locator('input').is_checked() and pg.locator('.review-flag').get_attribute('aria-pressed')=='true'
 case['rapidSequentialClicks']={'choices':13,'flags':13,'reloadedFinalState':True}
 pg.evaluate("s=>document.documentElement.style.fontSize=s",case['scale'])
 assert pg.evaluate(r"""()=>{const c=i=>document.querySelectorAll('.z-controls button')[i],q=()=>document.querySelector('.question-head h2')?.innerText.replace(/\s/g,'');for(let i=0;i<6;i++){c(2).click();if(q()!=='問2')return false;c(0).click();if(q()!=='問1')return false;}return true}""")
 q(1);saved();assert pg.locator('label.choice').nth(2).locator('input').is_checked()
 case['immediateDirectionReversals']=6
 tap('次へ');q(2);detect('secondQuestion')
 tap('前へ');q(1);detect('firstAgain')
 pg.locator('button.review-flag').first.tap();saved()
 assert pg.locator('button.review-flag').get_attribute('aria-pressed')=='false'
 stage('long and diagram choice')
 tap('次へ');q(2);tap('次へ');q(3)
 option=pg.locator('.z-answer').first
 image=option.locator('.choice-text svg')
 image.tap()
 expect(option.locator('input')).to_be_checked()
 assert not pg.locator('dialog[open]').count()
 zoom=option.locator('button.choice-zoom')
 case['choiceAccessibleName']='diagram' if '図' in zoom.get_attribute('aria-label') else 'other'
 if case['choiceAccessibleName']!='diagram':issue('diagram:accessibleName')
 zoom.tap();pg.locator('dialog[open] .zoom-art svg').wait_for()
 detect('diagramZoom');close();expect(zoom).to_be_focused()
 expect(option.locator('input')).to_be_checked()
 item=pg.locator('label.choice').nth(1)
 assert len(item.inner_text())>80
 item.tap();expect(item.locator('input')).to_be_checked()
 assert not option.locator('input').is_checked()
 detect('diagramAndText')
 assert item.evaluate("e=>e.scrollWidth<=e.clientWidth+1&&e.scrollHeight<=e.clientHeight+1")
 assert image.evaluate("e=>e.getBoundingClientRect().width>50&&e.getBoundingClientRect().height>5")
 case['diagramTapAndZoomSeparate']=True
if __name__=='__main__':
 try:
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/tmp/chromium'),ignore_default_args=['--disable-dev-shm-usage'],args=['--no-sandbox','--disable-gpu','--disable-crash-reporter','--disable-extensions','--disable-background-networking','--renderer-process-limit=2','--disk-cache-size=4096','--disable-software-rasterizer'])
   results['chromium']=browser.version
   for variant,scale,widths in [('after','150%',[320,360,390,412]),('before','100%',[320,390]),('after','100%',[320,390])]:
    for width in widths:
     h={320:568,360:640,390:780,412:855}[width]
     shot=scale=='100%';reduced=width in (320,390) and not shot
     path='/test/pace/compare'+('-before' if variant=='before' else '')+'/'
     case=dict(variant=variant,width=width,height=h,scale=scale,reducedMotion=reduced,status='RUNNING',issues=[],errors=[],network=Counter(),keyboard=0,screens={})
     results['cases'].append(case)
     ctx=browser.new_context(viewport=dict(width=width,height=h),is_mobile=True,has_touch=True,device_scale_factor=2,locale='ja-JP',reduced_motion='reduce' if reduced else 'no-preference',service_workers='block')
     ctx.route('**/*',intercept)
     pg=ctx.new_page();pg.set_default_timeout(5000)
     pg.on('pageerror',lambda err:case['errors'].append(type(err).__name__))
     try:
      run()
      case['status']='PASS' if not case['issues'] and not case['errors'] else 'CHECK'
     except Exception as e:
      case['status']='ERROR';case['failure']={'type':type(e).__name__,'lines':[x.lineno for x in traceback.extract_tb(e.__traceback__) if x.filename==__file__]}
     finally:ctx.close();save()
     print(width,variant,scale,case['status'],case['issues'],case.get('failure'),flush=True)
   browser.close()
  results['status']='PASS' if all(x['status']=='PASS' for x in results['cases']) else 'CHECK'
 finally:
  server.terminate();server.wait();save()
sys.exit(results['status']!='PASS')
