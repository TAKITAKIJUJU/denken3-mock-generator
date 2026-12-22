// Production entry, signed sessions and private local R2. Optional operator inputs
// TRACK_A_PACK + TRACK_A_PIN use an existing off-repository pack read-only.
// Prints only aggregate results/check codes, never locators, private text or secrets.
import {createHash,randomBytes} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {readFile,readdir,mkdtemp,rm,realpath} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,resolve,relative,isAbsolute} from 'node:path';
import {fileURLToPath} from 'node:url';
import {Miniflare} from 'miniflare';
import {canonicalBytes} from './contracts.mjs';
import {addLegacyCourses,prepare} from './calculation-coexistence.mjs';
import {sessionToken,pinFixture,migrateLocalPinLimit} from './owner-auth-fixture.mjs';
import {makeTrackAFixture} from './track-a-owner-fixture.mjs';
const env=process.env, here=fileURLToPath(new URL('.',import.meta.url)), repo=resolve(here,'..');
const host='cbt.tshr-admin.com', origin='https://'+host, prefix='cbt/track-a-owner/v1/';
const sha=b=>createHash('sha256').update(b).digest('hex');
let stage='setup',external=0, browserErrors=0;
function check(x,stage){if(!x)throw Object.assign(new Error(),{code:stage});}
async function input(){
  if(!env.TRACK_A_PACK && !env.TRACK_A_PIN){
    const f=makeTrackAFixture(s=>{s.entries[2].audit.legacy_status='HOLD';s.entries[2].audit.preview_selection='KEEP_HOLD';s.entries[2].audit.gate='HUMAN_REVIEW_ONLY';s.entries[0].source.stem='合成資料 <small>タグは文字列です</small>';});
    return {pin:f.pin, files:f.files};
  }
  check(env.TRACK_A_PACK&&/^[a-f0-9]{64}$/.test(env.TRACK_A_PIN||''),'private-input');
  const base=await realpath(env.TRACK_A_PACK),rel=relative(repo,base);
  check(rel.startsWith('..'+(process.platform==='win32'?'\\':'/'))||isAbsolute(rel),'private-outside-repo');
  const files=new Map(),envBytes=await readFile(join(base,prefix,env.TRACK_A_PIN));check(sha(envBytes)===env.TRACK_A_PIN,'manifest-hash');
  const hash=JSON.parse(envBytes).sourceSha256;check(/^[a-f0-9]{64}$/.test(hash),'content-key');const bytes=await readFile(join(base,prefix,hash));check(sha(bytes)===hash,'content-hash');
  files.set(prefix+env.TRACK_A_PIN,envBytes);files.set(prefix+hash,bytes);return {pin:env.TRACK_A_PIN,files};
}
async function main(){
  process.umask(0o077);check(env.CLOUDFLARE_CF_FETCH_ENABLED==='false','offline');
  const pack=await input(),theory=JSON.parse(await readFile(join(here,'theory-shape.json'))),{power}=JSON.parse(await readFile(join(here,'completion-shapes.json')));
  const owner={schema:2,personal:{purpose:'denken3-owner-only-v1'},members:{},pools:[],enemies:[],retained:[],courses:[theory,power].map(rules=>({mode:'D',rules,keys:[]}))};
  addLegacyCourses(owner);const ownerBytes=canonicalBytes(owner),cat=sha(ownerBytes);
  const g={schema:2,personal:{purpose:'denken3-guest-reference-v1'},members:{},enemies:[],retained:[],pools:Array.from({length:7},()=>({mode:'E'})),courses:Array.from({length:7},()=>({mode:'A',rules:theory,keys:[]}))};
  for(let i=1;i<=218;i++)g.members[String(i).padStart(64,'0')]={state:'owner-personal',scope:'public-official-reference',versions:Object.fromEntries(['body','figures','explanation','scoring'].map(k=>[k,'1'.repeat(64)])),binding:{meta:{origin:{kind:'source',status:'official-written'}}}};
  const gb=canonicalBytes(g),gc=sha(gb);
  const temp=await mkdtemp(join(await realpath(tmpdir()),'track-a-offline-'));let mf,browser;
  try{
    stage='production-bundle';const manifest=join(temp,'past.json'),output=join(temp,'bundle.json'),practice=await prepare(owner,cat,temp,manifest);
    execFileSync(env.PYTHON||'python',['-m','tools.production_cbt','--manifest',manifest,'--output',output,...practice.args,'--track-a-pin',pack.pin],{cwd:repo,stdio:'pipe'});
    const bundle=JSON.parse(await readFile(output)),key=randomBytes(32).toString('hex');
    mf=new Miniflare({cf:false,compatibilityDate:'2026-07-30',modulesRoot:here,modules:Object.entries(bundle).map(([n,contents])=>({type:'ESModule',path:resolve(here,n),contents})),
      bindings:{HOST:host,CATALOG:cat,PERSONAL_KEY:key,PERSONAL_OWNER:'yes',PERSONAL_HISTORY_KEY:randomBytes(32).toString('hex'),GUEST_READY:'yes',GUEST_CATALOG:gc,...pinFixture().bindings},
      d1Databases:{DB:'shelf-owner',PASSKEY_DB:'shelf-pass',GUEST_DB:'shelf-guest'},r2Buckets:{BANK:'shelf-bank',GUEST_BANK:'shelf-gbank'},
      ratelimits:Object.fromEntries(['API_LIMIT','START_LIMIT','GUEST_TOTAL_LIMIT','GUEST_API_LIMIT','GUEST_START_LIMIT'].map((k,i)=>[k,{simple:{limit:2000,period:60},namespace_id:String(97312800+i)}])),
      outboundService:()=>{external++;throw Error('outbound-disabled');}});
    await migrateLocalPinLimit(mf);
    for(const name of ['DB','GUEST_DB']){
      const db=await mf.getD1Database(name);
      for(const f of (await readdir(join(here,'migrations'))).filter(x=>x.endsWith('.sql')).sort()){const sql=await readFile(join(here,'migrations',f),'utf8');await db.batch(sql.split(/;(?!\s*END;)/).map(s=>s.trim()).filter(Boolean).map(s=>db.prepare(s)));}
      if(name==='GUEST_DB'){await db.prepare('CREATE TABLE guest_scope (name TEXT)').run();await db.prepare("INSERT INTO guest_scope VALUES ('denken3-guest-reference-v1')").run();}
    }
    const bank=await mf.getR2Bucket('BANK');await bank.put('cbt/v1/'+cat,ownerBytes);await (await mf.getR2Bucket('GUEST_BANK')).put('cbt/v1/'+gc,gb);
    for(const [k,v] of [...practice.objects,...pack.files])await bank.put(k,v);
    const cookie='__Host-cbt_private='+await sessionToken(key),expired='__Host-cbt_guest='+randomBytes(32).toString('hex');
    stage='protected-routes';
    const req=(path,owner)=>mf.dispatchFetch(origin+path,{headers:{Cookie:owner?cookie:expired}});
    for(const p of ['/track-a','/track-a.js','/track-a.css','/api/track-a','/api/track-a?id=unlisted']){
      const rr=await req(p,false);check([401,403,404].includes(rr.status),'guest-hidden');
    }
    const catalog=await(req('/api/track-a',true).then(r=>r.json()));
    check(catalog.enabledCount===103&&catalog.count===105,'acceptance-counts');
    const held=catalog.entries.filter(r=>!r.available);
    check(held.length===2&&held.every(r=>!r.title),'no-caveat-content');
    for(const r of held)check((await req('/api/track-a?id='+encodeURIComponent(r.id),true)).status===404,'caveat-detail');
    const {chromium}=await import(env.PLAYWRIGHT_MODULE||'playwright');
    browser=await chromium.launch({executablePath:env.CHROMIUM,args:['--host-resolver-rules=MAP * ~NOTFOUND','--disable-dev-shm-usage']});
    const ctx=await browser.newContext({viewport:{width:360,height:780},deviceScaleFactor:1,isMobile:true,hasTouch:true,colorScheme:'light',serviceWorkers:'block'});
    let logged=false;await ctx.route('**/*',async route=>{
      const request=route.request();if(new URL(request.url()).origin!==origin){external++;return route.abort();}
      const h=new Headers(await request.allHeaders());h.set('cookie',logged?cookie:expired);
      const r=await mf.dispatchFetch(request.url(),{method:request.method(),headers:h,body:request.postDataBuffer()||undefined,redirect:'manual'});
      const out=Object.fromEntries(r.headers);for(const k of ['content-length','content-encoding','transfer-encoding','connection','set-cookie'])delete out[k];
      await route.fulfill({status:r.status,headers:out,body:Buffer.from(await r.arrayBuffer())});
    });
    const page=await ctx.newPage();page.setDefaultTimeout(10000);page.on('pageerror',()=>browserErrors++);const homeLink=page.locator('a[href="/track-a"]');
    stage='homepage';
    await page.goto(origin+'/');check(await homeLink.count()===0,'no-guest-link');
    logged=true;await page.reload();await homeLink.waitFor();await homeLink.click();
    await page.locator('#library').waitFor();check(await page.locator('#shelf button').count()===103,'enabled-shelf');
    // White, legible and usable even when a browser requests dark. All private text is wrapped, not clipped.
    await page.emulateMedia({colorScheme:'dark'});
    const layout=()=>page.evaluate(()=>document.documentElement.scrollWidth===window.innerWidth&&getComputedStyle(document.body).backgroundColor==='rgb(255, 255, 255)'&&Array.from(document.querySelectorAll('button,a,select,input')).filter(e=>e.getClientRects().length).every(e=>e.getBoundingClientRect().height>=44));
    check(await layout(),'library-360');
    const permitted=catalog.entries.filter(r=>r.available), items=[permitted.find(r=>r.subject==='theory'),permitted.find(r=>r.subject==='power'),permitted.find(r=>r.legacy_status==='HOLD'),permitted.find(r=>r.gate==='HUMAN_REVIEW_ONLY')].filter((r,i,a)=>r&&a.indexOf(r)===i);
    let checked=0;for(const r of items){
      stage='item-'+checked;
      const entry=(await(req('/api/track-a?id='+encodeURIComponent(r.id),true).then(resp=>resp.json()))).entry;
      const allowed=permitted.filter(x=>x.subject===r.subject),idx=allowed.indexOf(r);
      await page.selectOption('#subject',r.subject);check(await page.locator('#shelf button').count()===allowed.length,'filtered-list');
      await page.locator('#shelf button').nth(idx).click();await page.locator('#detail').waitFor();
      check(await page.locator('#stem').textContent()===entry.source.stem,'immutable-stem');
      check(await page.locator('#stem *').count()===0,'text-only');
      const tabs=page.getByRole('tab');check(await tabs.count()===2&&await tabs.first().getAttribute('aria-selected')==='true'&&await page.locator('#panel-b').isHidden(),'first-tab');
      check((await page.locator('#panel-a').textContent()).includes(entry.explanation.tab_a_beginner.why_this_rule)&&await layout(),'beginner');
      await tabs.last().click();check(await page.locator('#panel-a').isHidden()&&await page.locator('#panel-b').isVisible()&&await page.locator('.reason').count()===5,'exam-tab');
      const marks=await page.locator('.reason b').allTextContents();
      check(marks.filter(s=>s.includes('（正答）')).length===1&&marks[entry.source.answer_index].includes('（正答）'),'key-alignment');
      for(const re of entry.explanation.tab_b_exam.choice_explanations)check((await page.locator('.reason').nth(re.index).textContent()).includes(re.reason),'reason-matching');
      const flags=await page.locator('#flags').textContent();if(r.legacy_status==='HOLD')check(flags.includes('旧版HOLD'),'hold-visible');if(r.gate==='HUMAN_REVIEW_ONLY')check(flags.includes('人による確認'),'human-flag');
      check(await layout(),'exam-360');await tabs.last().press('Home');check(await tabs.first().getAttribute('aria-selected')==='true','keyboard');
      await page.locator('#back').click();await page.locator('#library').waitFor();checked++;
    }
    stage='session-ended';logged=false;await page.reload();check(await page.locator('#shelf').count()===0,'reload-after-expiry');
    check(!external&&!browserErrors,'no-egress-or-page-error');
    console.log('Track A Chromium PASS: 360x780; owner index 105, available 103, excluded 2; two-tab samples '+checked+'; guest denied; external requests 0.');
  }finally{await browser?.close();await mf?.dispose();await rm(temp,{recursive:true,force:true});}
}
main().catch(error=>{const c=typeof error.code==='string'&&/^[a-z0-9-]+$/.test(error.code)?error.code:'failed';console.error('Track A browser HOLD:',stage,c);process.exitCode=1;});
