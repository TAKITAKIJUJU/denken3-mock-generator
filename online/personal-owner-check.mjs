// Offline cutover of the actual guest graph, real pinned base/overlay, disposable
// identities only. Playwright intercepts all requests; no real user history.
import {readFile,readdir} from "node:fs/promises";
import {createHash,randomBytes,randomUUID} from "node:crypto";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {createRequire} from "node:module";
const root=resolve(process.env.ONLINE_DIR||fileURLToPath(new URL(".",import.meta.url)));
const {Miniflare}=createRequire(join(root,"package.json"))("miniflare");
const [archive,candidate,materials,bank]=process.argv.slice(2);
const hash=b=>createHash("sha256").update(b).digest("hex");
const json=async p=>JSON.parse(await readFile(p,"utf8"));
const check=(ok,reason)=>{if(!ok)throw Error(reason)};
const equal=(a,b)=>hash(JSON.stringify(a))===hash(JSON.stringify(b));
const rnd=()=>randomBytes(32).toString("hex");
const origin="https://cbt.tshr-admin.com";
const prev=(await json(archive)).files, next=await json(join(candidate,"modules.json"));
const metadata=await json(join(candidate,"metadata.json")), expected=await json(join(candidate,"sha256.json"));
check(Object.keys(next).length===Object.keys(expected).length&&Object.keys(next).every(k=>hash(next[k])===expected[k]),"module_digest");
const build=files=>["entry.mjs",...Object.keys(files).filter(k=>k!=="entry.mjs")].map(k=>({type:"ESModule",path:join(root,k),contents:files[k]}));
const owner=await readFile(join(materials,"owner-catalog.json")),guest=await readFile(join(materials,"guest-catalog.json"));
const auth=rnd(), history=rnd(), cookie="__Host-cbt_private="+auth;
const additions=Object.fromEntries(metadata.bindings.filter(x=>x.type==="plain_text").map(x=>[x.name,x.text]));
const pin=additions.PERSONAL_STUDY_PIN,zero="0".repeat(64);
const options={compatibilityDate:metadata.compatibility_date,modulesRoot:root,modules:build(prev),
  bindings:{HOST:new URL(origin).host,CATALOG:hash(owner),GUEST_CATALOG:hash(guest),GUEST_READY:"yes",PERSONAL_OWNER:"yes",PERSONAL_KEY:auth,PERSONAL_HISTORY_KEY:history},
  d1Databases:{DB:"owner",GUEST_DB:"guest"},r2Buckets:{BANK:"owner",GUEST_BANK:"guest"},
  ratelimits:Object.fromEntries(["API_LIMIT","START_LIMIT","GUEST_API_LIMIT","GUEST_START_LIMIT","GUEST_TOTAL_LIMIT"].map((n,i)=>[n,{simple:{limit:400,period:60},namespace_id:String(8907101+i)}])),
  outboundService:()=>{throw Error("no egress")}};
const m=new Miniflare(options),info={production:false,androidDevice:false,materials:"live catalog copies, approved overlay",history:"disposable",requests:0};
let phase="setup",guestCookie;
const api=async(name,doc,c=cookie,status=200)=>{
  const r=await m.dispatchFetch(origin+"/api/"+name,{method:doc?"POST":"GET",
   headers:{...(c?{Cookie:c}:{}),...(doc?{Origin:origin,"Content-Type":"application/json"}:{})},body:doc?JSON.stringify(doc):undefined});
  if(!guestCookie&&!c&&name==='courses')guestCookie=r.headers.get('set-cookie')?.split(';')[0];
  const text=await r.text();info.requests++;
  check(!text.includes(auth)&&!text.includes(history),"session_leak");
  check(r.status===status,"api_"+name+"_"+r.status);
  const data=text.startsWith("{")?JSON.parse(text):{};
  if(["courses","instant","start"].includes(name))check(!/"(correct|rationales|lines|sourceSha|units|set_id|variants|tieWeights|usageEvidence)"\s*:/.test(text),"leak");
  if(["instant","courses"].includes(name))check(!/"(items|stem|choices)"\s*:/.test(text),"early_body");
  return data;
};
const page=async c=>{
 const res=await m.dispatchFetch(origin+"/mock",{headers:{...(c?{Cookie:c}:{})}});
 check(res.ok,"page");
 return {html:await res.text(),csp:res.headers.get("content-security-policy")};
};
const hasOffer=x=>x.instant.some(i=>i.cSittings?.length||i.bankTopics?.length||i.bankF);
const nonce=()=>({request:randomUUID()});
const sql=async(db,f)=>{const text=await readFile(join(root,f),"utf8");await db.batch(text.split(/;(?!\s*END;)/).map(x=>x.trim()).filter(Boolean).map(s=>db.prepare(s)))};
const fill=async(r2,dir,names)=>{
 for(let i=0;i<names.length;i+=8)await Promise.all(names.slice(i,i+8).map(async n=>{
  const b=await readFile(join(dir,n));check(hash(b)===n,"object_hash");await r2.put("cbt/v1/"+n,b);
 }));
};
const flags=async(prev,gen,next)=>{
 const d=await m.getD1Database("DB");
 check((await d.prepare("UPDATE private_study_head SET cpin=?,generation=generation+1 WHERE id=1 AND catalog=? AND cpin=? AND generation=?").bind(next,hash(owner),prev,gen).run()).meta.changes===1,"cas");
};
async function browserCheck(courses){
 const {chromium}=await import(process.env.PLAYWRIGHT_MODULE||"playwright");
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM, args:["--no-sandbox","--disable-gpu","--host-resolver-rules=MAP * ~NOTFOUND"]});
 const errors=[];
 try{
  const ctx=await browser.newContext({viewport:{width:390,height:820},hasTouch:true,isMobile:true,serviceWorkers:"block"});
  let starts=0;
  await ctx.route("**/*",async route=>{
   try{
    const req=route.request(),u=new URL(req.url());
    check(u.origin===origin,"external");
    const headers=new Headers(await req.allHeaders());
    for(const h of ["host","connection","content-length","accept-encoding"])headers.delete(h);
    const res=await m.dispatchFetch(u.href,{method:req.method(),headers,redirect:"manual",body:req.postDataBuffer()??undefined});
    const body=Buffer.from(await res.arrayBuffer()),rh=Object.fromEntries(res.headers);
    for(const h of ["content-encoding","content-length","connection","transfer-encoding"])delete rh[h];
    check(!body.includes(auth)&&!body.includes(history),"browser_leak");
    if(u.pathname==="/private-login"&&req.method()==="POST"){
     check(res.status===303&&rh.location==="/"&&rh["set-cookie"],"login");
     delete rh.location;return route.fulfill({status:200,headers:{...rh,"content-type":"text/html"},body:"<title>Redirect</title>"});
    }
    if(u.pathname.startsWith("/api/")){
     if(!res.ok)errors.push("api_"+res.status);
     if(["/api/instant","/api/courses","/api/start"].includes(u.pathname)&&/"(correct|rationales|lines|sourceSha|units|set_id|variants|tieWeights|usageEvidence)"\s*:/.test(body.toString()))errors.push("leak");
     if(u.pathname==="/api/start")starts++;
    }
    await route.fulfill({status:res.status,headers:rh,body});
   }catch{errors.push("bridge");await route.abort().catch(()=>{});}
  });
  const p=await ctx.newPage();p.setDefaultTimeout(6500);
  p.on("pageerror",()=>errors.push("pageerror"));
  const go=path=>p.goto(origin+path);
  phase="browser_login";
  await go("/private-login");await p.locator("#private").fill(auth);
  await p.getByRole("button",{name:"学習を始める",exact:true}).tap();
  await p.waitForFunction(()=>document.title==="Redirect");await go("/");
  check((await ctx.cookies()).some(c=>c.name==="__Host-cbt_private"&&c.secure&&c.httpOnly&&c.sameSite==="Strict"),"cookie");
  const visible=async()=>check(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"viewport");
  for(const sub of ["theory","power","law"]){
   phase="browser_"+sub;
   const current=courses.instant.find(i=>i.subject===sub);
   const panel=p.locator("section").filter({has:p.getByRole("heading",{name:"C 年度別の改変模試",exact:true})});
   await go("/mock");await panel.waitFor();
   await panel.getByLabel("科目",{exact:true}).selectOption(sub);
   await panel.getByLabel("年度・試験回",{exact:true}).selectOption("sitting:"+current.cSittings[0].sitting);
   check(await panel.getByLabel("改変セット",{exact:true}).locator("option").count()===2,"version_count");
   await visible();
   if(sub==="law"){
    await panel.getByRole("button",{name:"改変模試を準備する",exact:true}).tap();
    const dlg=p.getByRole("dialog");await dlg.waitFor();
    check((await dlg.innerText()).includes("法令基準日：原典 2023-04-01 / 改変 2026-04-01"),"law_dates");
    await dlg.getByRole("button",{name:"開始する",exact:true}).tap();await p.locator("#question-heading").waitFor();
    check(starts===1,"law_start");await visible();
   }
   phase="practice_"+sub;
   await go("/practice?subject="+sub);
   if(sub==="law")await p.getByText("指定の科目で弱点補強に利用できる承認済みバンクの大問はありません。",{exact:true}).waitFor();
   else{
    await p.locator("#bank-reinforce").getByLabel("バンクの希望大問数",{exact:true}).waitFor();
    await p.getByLabel("科目と分野",{exact:true}).waitFor();
   }
   await visible();
  }
  check(!errors.length,"bridge_errors");
  info.chromium={width:390,login:true,threeSelectors:true,lawTimingAndOpen:true,practiceEF:true,lawNotOffered:true};
 }finally{await browser.close()}
}
async function run(){
 const db=await m.getD1Database("DB"),rb=await m.getR2Bucket("BANK");
 for(const [database,bucket,blob] of [["DB","BANK",owner],["GUEST_DB","GUEST_BANK",guest]]){
  const d=await m.getD1Database(database);
  for(const f of (await readdir(join(root,"migrations"))).filter(n=>/^000[1-8]_/.test(n)).sort())await sql(d,"migrations/"+f);
  if(database==="GUEST_DB")await sql(d,"guest-scope.sql");
  await (await m.getR2Bucket(bucket)).put("cbt/v1/"+hash(blob),blob);
 }
 phase="before";
 const publicOld=await api("courses",null,""), old=await api("courses"), guestPage=await page(""),oldOwner=await page(cookie);
 check(publicOld.guest&&!hasOffer(publicOld)&&!hasOffer(old),"before");
 info.before={A:old.courses.filter(c=>c.mode==="A").length,D:old.courses.filter(c=>c.mode==="D").length,C:old.courses.filter(c=>c.mode==="C").length,B:old.variableMocks.length,E:old.topicDrills.length,F:old.instant.filter(i=>i.F).length};
 const oldC=old.courses.find(c=>c.mode==="C");
 const keys=JSON.parse(owner).courses[oldC.courseIndex].keys;
 await fill(rb,bank,keys.map(k=>JSON.parse(owner).members[k].binding.object));
 phase="legacy_attempt";
 const plan=await api("plans",{index:oldC.courseIndex,...nonce()});
 const a=await api("start",{planId:plan.planId,...nonce()});
 const edit={id:a.id,answers:{"1.1":"1"},flags:[],selected:a.view.questions.find(q=>q.optional)?.number??null,write_version:a.write_version};
 const saved=await api("save",edit);
 phase="stage";
 await sql(db,"migrations/0009_private_study.sql");
 const overlay=join(materials,"overlay","objects");
 await fill(rb,overlay,await readdir(overlay));
 await db.prepare("INSERT INTO private_study_head VALUES(1,?,?,1,'[]')").bind(hash(owner),zero).run();
 await m.setOptions({...options,modules:build(next),bindings:{...options.bindings,...additions}});
 const stage=await api("courses");
 check(!hasOffer(stage)&&equal(await page(""),guestPage)&&equal(publicOld,await api("courses",null,"")),"staged_guest");
 check(!stage.courses.some(c=>c.mode==="A"||c.mode==="D")&&stage.courses.filter(c=>c.mode==="C").length===3,"old_supply");
 for(const k of ["variableMocks","topicDrills"])check(equal(stage[k],old[k]),"changed_"+k);
 check((await api("session",{id:a.id})).write_version===saved.write_version,"saved");
 const newOwner=await page(cookie);
 check(newOwner.html!==oldOwner.html&&newOwner.html.includes("bank-reinforce")&&!guestPage.html.includes("bank-reinforce"),"owner_html");
 phase="switch";
 await flags(zero,1,pin);
 const now=await api("courses");
 check(now.instant.length===3&&now.instant.every(i=>i.cSittings.length===1&&(i.subject==="law"?!i.bankF&&!i.bankTopics:i.bankF&&i.bankTopics.length)),"offers");
 check(equal(publicOld,await api("courses",null,""))&&equal(guestPage,await page("")),"guest_equal");
 const visitor=cookie+"; __Host-cbt_session="+rnd();
 check(!hasOffer(await api("courses",null,visitor)),"other");
 check(guestCookie,"guest_cookie");await api("session",{id:a.id},"",409);
 for(const v of [guestCookie,visitor,guestCookie+"; __Host-cbt_private="+rnd()]){
  await api("session",{id:a.id},v,404);
  check(!hasOffer(await api("courses",null,v)),"visitor");
 }
 const raw=await m.dispatchFetch(origin+"/cbt/v1/"+pin,{headers:{Cookie:cookie}});check(raw.status===404,"direct");
 info.release={legacySaved:true,guestHtmlCspExact:true,guestCoursesExact:true,sourcePoolsExact:true,otherIdentityDenied:true,guestDenied:true,invalidKeyDenied:true,directDenied:true,oldAuth:true,DHidden:true,ownerShell:hash(newOwner.html),EF:now.instant.filter(i=>i.bankF).length,C:now.instant.length};
 await browserCheck(now);
 phase="resume";
 const row=await api("session",{id:a.id});check(equal(row.view,a.view),"legacy_view");
 const past=await api("submit",{...edit,write_version:row.write_version});
 check(past.review&&past.result.maximum===100,"legacy_submit");
 await flags(pin,2,zero);
 check(!hasOffer(await api("courses"))&&equal((await api("session",{id:a.id})).review,past.review),"stop_resume");
 info.stopped={legacyReview:true,newSupplyOff:true};
}
try{await run();console.log(JSON.stringify(info,null,2))}
catch(e){console.error(phase,e.name,/^[a-zA-Z0-9_]+$/.test(e.message)?e.message:"",e.stack?.match(/personal-owner-check\.mjs:(\d+)/)?.[1]);process.exitCode=1}
finally{await m.dispose()}
