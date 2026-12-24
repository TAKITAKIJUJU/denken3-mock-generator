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
    const req=(path,owner,method='GET')=>mf.dispatchFetch(origin+path,{method,redirect:'manual',headers:{Cookie:owner?cookie:expired}});
    const before=new Map();for(const [k,v] of pack.files){const o=await bank.get(k);const h=sha(Buffer.from(await o.arrayBuffer()));check(h===sha(v),'before-pin');before.set(k,h);}
    for(const owner of [false,true]){
      for(const method of ['GET','HEAD']) for(const url of ['/track-a','/track-a?old=1']) {
        const r=await req(url,owner,method);check(r.status===302&&r.headers.get('location')==='/'&&r.headers.get('cache-control').includes('no-store'),'retired-302');
      }
      for(const url of ['/track-a.js','/track-a.css'])check((await req(url,owner)).status===404,'retired-asset');
      check((await req('/track-a',owner,'POST')).status===404,'retired-post');
    }
    for(const url of ['/api/track-a','/api/track-a?id=unlisted'])check((await req(url,false)).status===401,'guest-api-denied');
    const catalog=await req('/api/track-a',true).then(r=>r.json());
    check(catalog.enabledCount===103&&catalog.count===105,'acceptance-counts');
    const releaseBytes=[...pack.files].find(([k])=>k===prefix+pack.pin)[1], pin=JSON.parse(Buffer.from(releaseBytes)).sourceSha256;
    const original=JSON.parse(Buffer.from(pack.files.get(prefix+pin)));const truth=new Map(original.entries.map(e=>[e.id,e]));
    for(const row of catalog.entries){
      const r=await req('/api/track-a?id='+encodeURIComponent(row.id),true);
      if(!row.available){check(r.status===404,'excluded');continue;}
      check(r.status===200,'detail');const e=(await r.json()).entry,t=truth.get(e.id);
      check(JSON.stringify(e.source)===JSON.stringify(t.source)&&JSON.stringify(e.explanation)===JSON.stringify(t.explanation),'immutable-detail');
    }
    for(const [k,h] of before)check(sha(Buffer.from(await (await bank.get(k)).arrayBuffer()))===h,'after-pin');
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
    for(const owner of [false,true]){
      logged=owner;const r=await req('/track-a?old=1',owner);check(r.status===302,'browser-target');
      await page.goto(origin+r.headers.get('location'));
      check(page.url()===origin+'/'&&await homeLink.count()===0,'no-old-link');
      check(await page.locator('a[href*="track-a"]').count()===0,'no-old-anchor');
      await page.waitForTimeout(300);
      if(owner)check(!(await page.getByText('受験再開',{exact:true}).count()),'no-home-resume');
    }
    check(!external&&!browserErrors,'no-egress-or-page-error');
    console.log('Track A retirement Chromium PASS: 360x780; guest/owner GET+HEAD redirect; 103 API details original, 2 excluded; retired assets 404; home link/resume absent; both R2 pins unchanged; external requests 0.');
  }finally{await browser?.close();await mf?.dispose();await rm(temp,{recursive:true,force:true});}
}
main().catch(error=>{const c=typeof error.code==='string'&&/^[a-z0-9-]+$/.test(error.code)?error.code:'failed';console.error('Track A browser HOLD:',stage,c);process.exitCode=1;});
