import {sessionToken} from "./owner-auth-fixture.mjs";
// Offline-only test. Exercise the actual owner endpoints and two separately
// reviewed immutable packet sets in Miniflare; no live storage, code or network.
// node online/empirical-rollover-check.mjs PRIVATE_BANK OLD_PACKET NEW_PACKET
import assert from "node:assert/strict";
import {createHash,randomBytes,randomUUID} from "node:crypto";
import {readFile,readdir} from "node:fs/promises";
import {resolve,join} from "node:path";
import {fileURLToPath} from "node:url";
import {Miniflare} from "miniflare";
import {runtimeModules} from "./personal-test-runtime.mjs";
import {fingerprint} from "./contracts.mjs";
const root=fileURLToPath(new URL("./",import.meta.url));
const read=(d,k)=>readFile(join(d,k),"utf8");
const [privateBank,before,after]=process.argv.slice(2).map(x=>resolve(x));
assert(privateBank&&before&&after);
const host="denken3-final.test",base="https://"+host;
const catalog=(await read(privateBank,"catalog.sha256")).trim(),blobs=new Map();
const take=async(dir,key)=>{
  assert(/^[a-f0-9]{64}$/.test(key));
  const b=await readFile(join(dir,"objects",key));
  assert.equal(createHash("sha256").update(b).digest("hex"),key);
  blobs.set(key,b);
  return JSON.parse(b);
};
assert.equal((await take(privateBank,catalog)).personal.purpose,"denken3-owner-only-v1");
async function reviewed(dir){
  const {manifest,admission,until,qaOnly}=JSON.parse(await read(dir,"pins.json"));
  assert.equal(qaOnly,false);
  const [m,a]=await Promise.all([take(dir,manifest),take(dir,admission)]);
  assert(a.independent===true&&a.scope==="owner-only"&&a.until===until&&until*1000>Date.now());
  assert.equal(a.manifest,manifest);assert.equal(m.subject,a.subject);
  assert.equal(m.catalog,catalog);assert.equal(a.catalog,catalog);
  for(const p of a.proofs){
    assert(!p.reviewer?.startsWith("qa-")&&p.reviewer!==p.producer&&p.ownerRights&&p.keyVerified);
    await take(dir,p.digest);
  }
  return {subject:a.subject,tag:{manifest,admission,until},size:a.proofs.length};
}
const old=await reviewed(before),current=await reviewed(after),subject=old.subject;
assert.equal(subject,current.subject);assert.notEqual(old.tag.manifest,current.tag.manifest);
const key=randomBytes(32).toString("hex"),history=randomBytes(32).toString("hex");
const source=await read(root,"empirical-runtime.mjs");
function settings(active){
  const trust={[catalog]:{[subject]:active}};
  const code=source.replace(/^const TRUSTED=Object[.]freeze[(][{].*[}][)];$/m,
    "const TRUSTED=Object.freeze("+JSON.stringify(trust)+");");
  assert(code.includes(JSON.stringify(trust)));
  return {compatibilityDate:"2026-07-30",modulesRoot:root,
    modules:[{type:"ESModule",path:join(root,"cbt-rollover-fixture.mjs"),
      contents:'import {personalHandler} from "./personal-entry.mjs"; export default personalHandler("","",{retireSource:true,retireAuthored:false});'},
      ...runtimeModules.map(n=>({type:"ESModule",path:join(root,n+".mjs"),...(n==="empirical-runtime"?{contents:code}:{})}))],
    bindings:{HOST:host,CATALOG:catalog,PERSONAL_OWNER:"yes",PERSONAL_KEY:key,PERSONAL_HISTORY_KEY:history},
    ratelimits:{API_LIMIT:{simple:{limit:800,period:60},namespace_id:"972181011"},
      START_LIMIT:{simple:{limit:200,period:60},namespace_id:"972181012"}},
    d1Databases:{DB:"simulated-history"},r2Buckets:{BANK:"simulated-bank"},
    outboundService:()=>{throw Error("no egress");}};
}
const service=new Miniflare(settings(old.tag));
const token=await sessionToken(key);
const api=async(route,doc,status=200,cookie="__Host-cbt_private="+token)=>{
  const res=await service.dispatchFetch(base+"/api/"+route,{method:doc?"POST":"GET",
    headers:{Cookie:cookie,...(doc?{Origin:base,"Content-Type":"application/json"}:{})},
    body:doc?JSON.stringify(doc):undefined});
  const body=await res.text();
  assert.equal(res.status,status,route);
  return status===200?JSON.parse(body):null;
};
const prompt=()=>({subject,mode:"D",variant:"empirical",request:randomUUID()});
const planDoc=async id=>JSON.parse((await (await service.getD1Database("DB")).prepare("SELECT frozen FROM plans WHERE id=?").bind(id).first()).frozen);
const authorized=(p,t)=>{assert.equal(p.generated.empirical.manifest,t.manifest);assert.equal(p.generated.empirical.admission,t.admission);};
const results={onlyLocal:true,subject,previous:old.size,active:current.size};
try{
  const db=await service.getD1Database("DB"),bucket=await service.getR2Bucket("BANK");
  for(const f of (await readdir(join(root,"migrations"))).filter(x=>x.endsWith(".sql")).sort()){
    const sql=await read(join(root,"migrations"),f);
    await db.batch(sql.split(/;(?!\s*END;)/).map(x=>x.trim()).filter(Boolean).map(x=>db.prepare(x)));
  }
  for(const [k,b] of blobs)await bucket.put("cbt/v1/"+k,b);
  const req=prompt(),req2=prompt();
  const active=await api("instant",req),unstarted=await api("instant",req2);
  assert.equal(active.stage,"ready");assert.equal(unstarted.stage,"ready");
  const first=await planDoc(active.planId);authorized(first,old.tag);
  assert.equal(first.generated.signature,await fingerprint({mode:"D",subject,variant:"empirical",release:{...old.tag,catalog}}));
  const start=await api("start",{planId:active.planId,request:randomUUID()});
  const selected=start.view.questions.find(q=>q.optional)?.number??null;
  const answers=Object.fromEntries(start.view.questions.filter(q=>!q.optional||q.number===selected).flatMap(q=>q.parts).map(x=>[x.slot,"1"]));
  const save={id:start.id,selected,answers,flags:[],write_version:start.write_version};
  await api("save",save);
  await service.setOptions(settings({...current.tag,resumeOnly:[old.tag]}));
  assert.equal((await api("instant",req)).planId,active.planId);
  assert.equal((await api("instant",req2)).planId,unstarted.planId);
  assert((await api("courses")).ready.some(x=>x.planId===unstarted.planId));
  const resumed=await api("session",{id:start.id});
  assert.deepEqual(resumed.view,start.view);assert.deepEqual(resumed.answers,answers);
  assert.equal((await api("history")).history.find(x=>x.id===start.id).available,true);
  const grade=await api("submit",{...save,write_version:resumed.write_version});
  assert.equal(grade.result.maximum,100);
  assert.equal(Object.keys(grade.review).length,Object.keys(answers).length);
  assert.deepEqual((await api("session",{id:start.id})).review,grade.review);
  const newPlan=await api("instant",prompt());
  assert.equal(newPlan.stage,"ready");
  const newDoc=await planDoc(newPlan.planId);authorized(newDoc,current.tag);
  assert.equal(newDoc.generated.signature,await fingerprint({mode:"D",subject,variant:"empirical",release:{...current.tag,catalog}}));
  await api("instant",{...prompt(),manifest:old.tag.manifest},409);
  await api("session",{id:start.id},404,"");
  await api("session",{id:start.id},404,"__Host-cbt_private="+token+"; __Host-cbt_session="+"a".repeat(64));
  const second=await api("start",{planId:unstarted.planId,request:randomUUID()});
  assert(second.view.questions.length>0);
  Object.assign(results,{nonceReplay:true,readyAndStarted:true,resumeAnswers:true,review:true,scoreMaximum:100,
    newPlanCurrentOnly:true,guestAndForeignDenied:true});
  // Deliberately omit the old pair: a withdrawn release must no longer open.
  await service.setOptions(settings(current.tag));
  await api("session",{id:start.id},409);await api("session",{id:second.id},409);
  await api("instant",req,409);
  const retained=(await api("history")).history.find(x=>x.id===start.id);
  assert.equal(retained.available,false);assert.deepEqual(retained.result,grade.result);
  assert((await api("courses")).ready.some(x=>x.planId===newPlan.planId));
  Object.assign(results,{withdrawnRejected:true,scorePreserved:true});
  console.log(JSON.stringify(results,null,2));
} finally { await service.dispose(); }
