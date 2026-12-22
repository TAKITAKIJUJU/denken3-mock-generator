import {sessionToken} from "./owner-auth-fixture.mjs";
// Synthetic authority and disposable Miniflare only. No network or real credentials.
import {test} from "node:test";
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {fileURLToPath} from "node:url";
import {resolve} from "node:path";
import {gzipSync} from "node:zlib";
import {createHash,randomBytes,randomUUID} from "node:crypto";
import {Miniflare} from "miniflare";
import {canonicalBytes,fingerprint,versions} from "./contracts.mjs";
import {profileKey} from "./empirical-d.mjs";
import {registerStudy} from "./personal-study.mjs";
import {runtimeModules} from "./personal-test-runtime.mjs";

const u=new URL("./",import.meta.url),root=fileURLToPath(u),origin="https://cbt.tshr-admin.com";
const sha=x=>createHash("sha256").update(x).digest("hex"),secret=()=>randomBytes(32).toString("hex");
const read=path=>readFile(new URL(path,u),"utf8");
const rn=()=>({request:randomUUID()});
function row(n,points,answer=1){
  return {number:n,stem:"合成試験 "+n,figure:"",solution_figure:"",
    parts:points.map((p,j)=>({number:points.length===1?"":j?"(b)":"(a)",prompt:"合成表示",points:p,
      correct:answer,choices:Array.from({length:5},(_,q)=>({id:String(q+1),text:String(q+1)+" Ω",math:"",cells:[]})),
      columns:[],lines:["合成解説"],rationales:Array(5).fill("合成判定"),formula:""}))};
}
async function data(){
  const rules=JSON.parse(await read("theory-shape.json")),subject="theory",topic="theory:静電気",until=Math.floor(Date.now()/1000)+1800;
  const owner={schema:2,personal:{purpose:"denken3-owner-only-v1"},members:{},pools:[],enemies:[],retained:[],courses:[{mode:"D",rules,keys:[]}]};
  const bytes=new Map(),store=x=>{const k=sha(x);bytes.set(k,x);return k;},put=x=>store(canonicalBytes(x));
  const catalog=put(owner),kind="past",common={kind,catalog,index:10000,subject,year:2025,term:"first",numbers:["1"],choices:[],partCounts:[1],
    maximum:5,count:1,listed:1,graded:1,seconds:5400,optional:0};
  const prior={...common,title:"合成旧版",archive:store(gzipSync(canonicalBytes([row("1",[5])])))}; 
  const fresh={...common,title:"合成新版",archive:store(gzipSync(canonicalBytes([row("1",[5],2)])))};
  // Existing original-mock reader consumes this fabricated, local test
  // certificate only. It is not evidence for any real candidate.
  const purpose="denken3-original-mock-owner-v1",h=await fingerprint("synthetic regression only");
  const prof={subject,id:"synthetic-only",sittingDay:rules.profile.session,state:"verified",seconds:5400,
    paper:rules.profile.paper_url,answers:rules.profile.answers_url,basis:"published-written",comparison:"synthetic",evidence:h,
    slots:rules.slots.map((s,i)=>({...s,topic:topic+i,skill:"fixture",secondary:[],demand:"knowledge",evidence:h,
      category:"R0",originRef:"synthetic"+i,originDay:"2024-01-01",confirmed:true}))};
  const candidates=[],proofs=[];
  for(const s of prof.slots){
    const id="fixture-"+s.number, r=row(s.number,s.points),meta={id,family:id,topic:s.topic,secondary:[],
      origin:{kind:"original"},revision:1,legal:false,day:null,demand:{level:"standard",stages:1,skills:[s.skill]}};
    const c={id,family:id,subject,topic:s.topic,secondary:[],skill:s.skill,demand:s.demand,targetNumber:s.number,
      number:s.number,points:s.points,section:s.section,group:s.group,category:"N",origin:"original",legalAsOf:null,profileIds:[prof.id],
      digest:put({row:r,meta})};
    candidates.push(c);proofs.push({...c,signature:profileKey(c),primaryVerified:true,keyVerified:true,ownerRights:true,displayVerified:true,
      explanationVerified:true,similarityVerified:true,reviewer:"fixture-check",producer:"fixture-construction",originalEvidence:h,
      specialistEvidence:h,rightsEvidence:h,difficultyEvidence:h,use:"original-mock",versions:await versions(r,rules)});
  }
  const base={purpose,catalog,subject,rules:await fingerprint(rules)};
  const manifest=put({...base,profiles:[prof],candidates});
  const admission=put({...base,manifest,until,scope:"owner-only",independent:true,profileEvidence:h,assemblyEvidence:h,
    use:"original-mock",difficulty:"independently-calibrated",difficultyEvidence:h,proofs});
  const original=JSON.stringify({schema:purpose,catalog,releases:{theory:{manifest,admission,until}}});
  // Independent practice grant through the existing registrar, not through B.
  const r=row("1",[5]), producer={route:"blueprint",implementationSha:await fingerprint("fixture producer"),
    assetsSha:await fingerprint([]),familySha:await fingerprint("fixture family")};
  const draft={schema:"original-practice-v1",id:"isolated-c",subject,day:null,skill:"synthetic",topic,revision:1,row:r,producer};
  const cg={rights:"private-original",attribution:"合成試験",subject,uses:["E"],packageSha:await fingerprint(draft)};
  const evidence={...cg,schema:"study-verification-v1",reviewer:"independent-verifier",approvalScope:"owner-isolated",
    verifierSha:await fingerprint("fixture verifier"),producerSha:producer.implementationSha,provenanceSha:await fingerprint(producer),
    visibleSha:await fingerprint({subject,day:null,stem:r.stem,figure:r.figure,
      parts:r.parts.map(({number,prompt,columns,choices,points})=>({number,prompt,columns,choices,points}))}),
    assetRights:"合成動作限定",display:true,explanation:true,
    options:r.parts[0].choices.map(({id},i)=>({id,matchesKey:i===0,reason:"合成判定"}))};
  const approval={...cg,version:3,policy:"personal_study_approved",scope:"owner-isolated",state:"active",reviewed:"2026-12-15",
    difficulty:"uncalibrated",practiceApproved:true,evidenceSha:await fingerprint(evidence)};
  const bank=[{draft,approval}],verified=[evidence];
  const reg=await registerStudy({sets:[],bank,evidence:verified,setsPin:await fingerprint([]),
    bankPin:await fingerprint(bank),evidencePin:await fingerprint(verified)});
  assert.equal(reg.counts.E,1,JSON.stringify({counts:reg.counts,holds:reg.holds}));
  for(const [k,b] of reg.objects){assert.equal(sha(b),k);bytes.set(k,b);}
  // The current overlay schema pins both a practice index and an annual
  // directory. Annual starts are intentionally not part of this cutover.
  const editions=put({schema:"c-index-v1",base:reg.pin,
    editions:[{subject,sitting:rules.sitting,key:h,object:h,approval:h,label:"合成年度索引",until,revision:1}]});
  const overlay=put({schema:"personal-overlay-v1",catalog,practice:reg.pin,editions});
  // Public lane retains its precise existing schema, purpose, DB and identity.
  const gp={schema:2,personal:{purpose:"denken3-guest-reference-v1"},members:{},pools:[],retained:[],enemies:[],
    courses:Array.from({length:7},()=>({mode:"A",keys:[],rules}))};
  gp.pools=Array.from({length:7},()=>({mode:"E"}));
  for(let i=0;i<218;i++)gp.members[String(i+1).padStart(64,"0")]={state:"owner-personal",scope:"public-official-reference",
    versions:Object.fromEntries(["body","figures","explanation","scoring"].map(c=>[c,h])),
    binding:{meta:{origin:{kind:"source",status:"official-written"}}}};
  const guestBytes=canonicalBytes(gp),guest=sha(guestBytes);
  return {bytes,catalog,original,prior,fresh,overlay,guest,guestBytes,subject,topic};
}

test("integrated Worker gates only new B/C, keeps both archive generations and guest boundary", {timeout:90000}, async t=>{
  const f=await data();
  const mod=["entry",...runtimeModules,"guest-entry","unified-entry","integrated-entry","owner-past","publication"];
  const entry=(active,previous)=>`import {integratedHandler} from "./integrated-entry.mjs";import {publication} from "./publication.mjs";
  export default integratedHandler({page:'<html lang="ja">GUEST</html>',ownerPage:'<html lang="ja">OWNER</html>',csp:"",ownerCsp:"",
    release:publication(${JSON.stringify([active])},undefined,${JSON.stringify(previous)})});`;
  const key=secret(),history=secret(), owner="__Host-cbt_private="+await sessionToken(key),foreign=owner+"; __Host-cbt_session="+secret();
  const moduleData=new Map(await Promise.all(mod.slice(1).map(async n=>[n,await read(n+".mjs")])));
  const opts=(active,previous,enable,extra={})=>({compatibilityDate:"2026-07-30",modulesRoot:root,
    modules:mod.map(n=>({type:"ESModule",path:resolve(root,n+".mjs"),contents:n==="entry"?entry(active,previous):moduleData.get(n)})),
    bindings:{HOST:"cbt.tshr-admin.com",CATALOG:f.catalog,PERSONAL_KEY:key,PERSONAL_HISTORY_KEY:history,PERSONAL_OWNER:"yes",
      PERSONAL_ORIGINAL_MOCK_MODE:"owner-v1",ORIGINAL_MOCK_RELEASES:f.original,PERSONAL_STUDY_MODE:"owner-v1",
      PERSONAL_STUDY_PIN:f.overlay,PERSONAL_V25_SUPPLY:enable,GUEST_READY:"yes",GUEST_CATALOG:f.guest,...extra},
    d1Databases:{DB:"owner-test",GUEST_DB:"guest-test"},r2Buckets:{BANK:"owner-test",GUEST_BANK:"guest-test"},
    ratelimits:Object.fromEntries(["API_LIMIT","START_LIMIT","GUEST_API_LIMIT","GUEST_START_LIMIT","GUEST_TOTAL_LIMIT"]
      .map((n,i)=>[n,{simple:{limit:800,period:60},namespace_id:String(99194201+i)}])),
    outboundService:()=>{throw Error("unexpected egress");}});
  const local=new Miniflare(opts(f.prior,[],"off"));
  t.after(()=>local.dispose());
  for (const dbname of ["DB","GUEST_DB"]){
    const db=await local.getD1Database(dbname);
    for(const path of (await readdir(new URL("./migrations/",u))).filter(x=>x.endsWith(".sql")).sort()){
      await db.batch((await read("migrations/"+path)).split(/;(?!\s*END;)/).map(s=>s.trim()).filter(Boolean).map(s=>db.prepare(s)));
    }
    if(dbname==="GUEST_DB")await db.prepare("CREATE TABLE guest_scope (name TEXT)").run(),
      await db.prepare("INSERT INTO guest_scope VALUES('denken3-guest-reference-v1')").run();
  }
  const db=await local.getD1Database("DB");
  await db.prepare("INSERT INTO private_study_head VALUES(1,?,?,1,'[]')").bind(f.catalog,f.overlay).run();
  const bucket=await local.getR2Bucket("BANK");
  for(const [k,b] of f.bytes) await bucket.put("cbt/v1/"+k,b);
  await (await local.getR2Bucket("GUEST_BANK")).put("cbt/v1/"+f.guest,f.guestBytes);
  const send=(p,doc=null,{cookie=owner,from=origin,mode="2",extra={}}={})=>local.dispatchFetch(origin+p,{method:doc?"POST":"GET",
    headers:{...(cookie?{Cookie:cookie}:{}),...(mode?{"X-CBT-Mode-Version":mode}:{}),...(doc?{Origin:from,"Content-Type":"application/json"}:{}),...extra},
    ...(doc?{body:JSON.stringify(doc)}:{})});
  const api=async (path,doc=null,status=200,cfg)=>{
    const r=await send("/api/"+path,doc,cfg);assert.equal(r.status,status,path);return r.json();
  };
  const start=(planId,nonce=rn(),status=200)=>api("start",{planId,...nonce},status);
  const past=async()=>api("plans",{index:f.fresh.index,...rn()});
  const generate=(mode,opts={})=>api("instant",{subject:f.subject,mode,variant:mode==="B"?"original-mock-v1":"bank-practice",
    ...(mode==="C"?{topic:f.topic}:{}),...rn()},200,opts);
  const noKeys=x=>assert(!/"(?:correct|rationales|lines)"\s*:/.test(JSON.stringify(x)));
  const answers=(x,selected=null)=>Object.fromEntries(x.view.questions.filter(q=>!q.optional||q.number===selected).flatMap(q=>q.parts.map(p=>[p.slot,"1"])));
  const submit=(st,selected=null)=>api("submit",{id:st.id,flags:[],answers:answers(st,selected),selected,write_version:st.write_version});
  const oldp=await past(),oldnonce=rn(),old=await start(oldp.planId,oldnonce);
  noKeys(old);assert.equal(old.mode,"legacy-original");
  assert.equal((await generate("B")).stage,"hold");assert.equal((await generate("C")).stage,"hold");
  await local.setOptions(opts(f.fresh,[f.prior],"on"));
  const offers=await api("courses");assert.deepEqual(offers.courses.map(q=>q.label),[f.fresh.title]);
  const theory=offers.instant.find(x=>x.subject==="theory");assert.equal(theory.B,true);assert.equal(theory.C,true);
  const stale=await api("courses",null,200,{mode:null});
  assert.deepEqual(stale.courses.map(q=>q.label),[f.fresh.title]);assert(!stale.study&&!stale.instant);
  assert.deepEqual((await api("session",{id:old.id})).view,old.view);
  assert.equal((await submit(old)).result.score,5);
  // A retained archive supports idempotent replay, never a new attempt.
  assert.equal((await start(oldp.planId,oldnonce)).id,old.id);await start(oldp.planId,rn(),409);
  const np=await past(),fresh=await start(np.planId);assert.equal((await submit(fresh)).result.score,0);
  const freshNoKey=await send("/api/courses",null,{cookie:"",mode:"junk"});
  assert.equal(freshNoKey.status,200);assert.equal(freshNoKey.headers.get("X-CBT-Mode-Version"),null);
  const guestOffers=await freshNoKey.json();assert.equal(guestOffers.guest,true);assert.deepEqual(guestOffers.courses,[]);
  const gpage=await send("/",null,{cookie:""});assert.match(await gpage.text(),/data-cbt-channel="guest">GUEST/);
  assert.equal((await send("/api/instant",{mode:"B",variant:"original-mock-v1",subject:"theory",...rn()},{cookie:""})).status,404);
  assert.equal((await send("/api/session",{id:old.id},{cookie:"",extra:{"X-CBT-View-Scope":"entitled"}})).status,409);
  assert.equal((await send("/api/instant",{mode:"B",variant:"original-mock-v1",subject:"theory",...rn()},{from:"https://different.test"})).status,403);
  assert.equal((await generate("B",{cookie:foreign})).stage,"hold");
  assert.equal((await generate("C",{cookie:foreign})).stage,"hold");
  const b1=await generate("B"), c1=await generate("C");assert.equal(b1.stage,"ready");assert.equal(c1.stage,"ready");
  const bn=rn(),cn=rn(),b=await start(b1.planId,bn),c=await start(c1.planId,cn);
  noKeys(b);noKeys(c);assert.equal(b.mode,"B");assert.equal(c.mode,"C");
  const unstartedB=await generate("B"),unstartedC=await generate("C");
  assert.equal(unstartedB.stage,"ready");assert.equal(unstartedC.stage,"ready");
  await local.setOptions(opts(f.fresh,[f.prior],"off"));
  const stopped=await api("courses");assert(stopped.instant.every(x=>!x.B&&!x.C));assert.deepEqual(stopped.ready,[]);
  assert.equal(stopped.courses.length,1);assert.equal((await generate("B")).stage,"hold");
  assert.equal((await generate("B",{extra:{PERSONAL_V25_SUPPLY:"on",OWNER_V25_SUPPLY:"on"}})).stage,"hold");
  assert.deepEqual((await api("courses",null,200,{cookie:"",mode:null})),guestOffers);
  assert.equal((await send("/api/instant",{mode:"C",variant:"bank-practice",subject:"theory",topic:f.topic,...rn()},{cookie:""})).status,404);
  await start(unstartedB.planId,rn(),409);await start(unstartedC.planId,rn(),409);
  const openB=await api("session",{id:b.id}),openC=await api("session",{id:c.id});noKeys(openB);noKeys(openC);
  assert.equal((await start(b1.planId,bn)).id,b.id);assert.equal((await start(c1.planId,cn)).id,c.id);
  assert.equal((await submit(openB,"17")).result.score,100);assert.equal((await submit(openC)).result.score,5);
  assert.equal((await api("history")).history.filter(x=>x.available).length,4);
  await local.setOptions(opts(f.fresh,[f.prior],"on",{ORIGINAL_MOCK_RELEASES:"{}",PERSONAL_STUDY_PIN:"0".repeat(64)}));
  assert.equal((await generate("B")).planId,null);assert.equal((await generate("C")).planId,null);
});
