import test from "node:test";
import assert from "node:assert/strict";
import {randomUUID} from "node:crypto";
import {readFile} from "node:fs/promises";
import {privateRuntime,runtimeModules} from "./personal-test-runtime.mjs";
import {fixtureInputs} from "./calculation-owner-fixture.mjs";
import {buildPractice} from "./calculation-owner-build.mjs";
import {practicePrefix} from "./owner-natural.mjs";
import {retiredForStart} from "./plans.mjs";
import {execFileSync} from "node:child_process";

export async function fixture(){
 const owner={schema:2,personal:{purpose:"denken3-owner-only-v1"},courses:[],pools:[],members:{},enemies:[],retained:[]};
 const {ownerBytes,source,review}=await fixtureInputs(owner);
 const pack=await buildPractice(ownerBytes,source,review);
 const past={kind:"past",catalog:review.catalog,archive:"f".repeat(64),index:10000,subject:"theory",year:2000,term:"annual",title:"synthetic",numbers:["1"],partCounts:[1],count:1,maximum:5,listed:1,graded:1,choices:[],seconds:300,optional:0};
 const modules={};
 for(const n of new Set([...runtimeModules,"guest-entry","unified-entry","publication","owner-past"]))modules[n+".mjs"]=await readFile(new URL(n+".mjs",import.meta.url),"utf8");
 const mk=retired=>{
   const [page,csp]=JSON.parse(execFileSync(process.env.PYTHON||"python3",["-c",`from denken3.personal_web import _page; import json; p,c=_page(public_online=True,unified_entry=True,production=True,retire_topic=${retired?"True":"False"});print(json.dumps([p.decode(),c]))`],{cwd:new URL("../",import.meta.url),encoding:"utf8",maxBuffer:8*1024*1024}));
   return {"entry.mjs":`import {guestHandler} from "./guest-entry.mjs";
import {hasPrivateSession} from "./personal-entry.mjs";import {unifiedHandler} from "./unified-entry.mjs";import {publication} from "./publication.mjs";
export default unifiedHandler(guestHandler(${JSON.stringify(page)},${JSON.stringify(csp)},{retireSource:false,retireAuthored:false,
release:{...publication(${JSON.stringify([past])}),practice:${JSON.stringify(pack.config)},retireTopic:${retired}}}),hasPrivateSession,{retireTopic:${retired}});`,...modules};
 };
 const rt=await privateRuntime({pin:review.catalog,objects:[[review.catalog,ownerBytes]],productionModules:mk(false),ownerProductionFixture:{enabled:false},enableTestModuleRollback:true});
 for(const [key,b] of pack.objects)await rt.bucket.put(practicePrefix+key,b);
 return {rt,pack,newModules:mk(true)};
}
test("Topic retirement does not modify permission or past/original authorization",()=>{
 const a={retireTopic:true};
 for(const x of [{ownerPractice:"x",edition:{mode:"E"}},{mode:"E"},{mode:"F"},{assembly:{kind:"topic_drill"},edition:{mode:"A"}},
   {generated:{kind:"bank-practice"},edition:{mode:"D"}},{kind:"topic_drill",mode:"A"}])assert(retiredForStart({},x,a));
 for(const x of [{archive:"x",edition:{mode:"A"}},{ownerNatural:{form:1},edition:{mode:"D"}}])assert(!retiredForStart({},x,a));
});
test("CP23 signed owner: old completed practice remains exact; new requests and frozen plans retired; old routes 302",{timeout:120000},async()=>{
 const {rt,pack,newModules}=await fixture();
 try{
  const api=async(path,doc,status=200)=>{const r=await rt.request("/api/"+path,doc);assert.equal(r.status,status,path);return r.json();};
  const planDoc=(subject="theory",form=1)=>({mode:"E",variant:"owner-calculation-v1",subject,form,request:randomUUID()});
  const originalOffer=await api("courses");assert.equal(originalOffer.ownerPracticeSets.length,3);
  const p=await api("instant",planDoc()),startNonce=randomUUID(),s=await api("start",{planId:p.planId,request:startNonce});
  const answer=Object.fromEntries(s.view.questions.map((q,i)=>[q.parts[0].slot,String(i+1)]));
  const result=await api("submit",{id:s.id,answers:answer,selected:null,flags:[],write_version:s.write_version});
  const frozen=await api("instant",planDoc()),old=await api("instant",planDoc()),oldStart=randomUUID();
  const pending=await api("start",{planId:old.planId,request:oldStart});
  const d1=async()=>{const db=await rt.instance.getD1Database("DB");return Object.fromEntries(await Promise.all(["plans","attempts","question_exposures","generation_jobs"].map(async n=>[n,(await db.prepare("SELECT * FROM "+n+" ORDER BY rowid").all()).results])));};
  const before=await d1();
  await rt.replaceTestModules(newModules);
  const courses=await api("courses");assert.equal(courses.ownerPracticeSets,undefined);
  assert(!courses.courses.some(x=>x.kind==="topic"));
  for(const [i,s] of ["theory","power","law"].entries())await api("instant",planDoc(s,i+1),409);
  for(const opts of [{mode:"E",variant:"bank-practice"},{mode:"F",variant:"bank-practice"},{mode:"D",variant:"owner-calculation-v1"}])
   await api("instant",{...planDoc(),...opts},409);
  await api("plans",{index:1200001,request:randomUUID()},409);
  await api("plans",{poolId:"topic_pool",topic:"all",size:5,request:randomUUID()},409);
  await api("start",{planId:frozen.planId,request:randomUUID()},409);
  await api("start",{planId:p.planId,request:randomUUID()},409);
  const reviewed=await api("session",{id:s.id});assert.deepEqual(reviewed.result,result.result);assert.deepEqual(reviewed.review,result.review);
  assert.equal((await api("history")).history.find(x=>x.id===s.id).available,true);
  assert.equal((await api("start",{planId:old.planId,request:oldStart})).id,pending.id);
  assert.deepEqual(await d1(),before);
  for(const [k,b] of pack.objects){
    const bucket=await rt.instance.getR2Bucket("BANK");const v=await bucket.get(practicePrefix+k);
    assert.deepEqual(Buffer.from(await v.arrayBuffer()),Buffer.from(b));
  }
  for(const cookie of ["","__Host-cbt_private="+rt.sessionToken]){
   for(const path of ["/practice","/practice?subject=theory","/topic","/topics","/topic-practice"]){
    for(const method of ["GET","HEAD"]){
     const r=await rt.instance.dispatchFetch(rt.origin+path,{method,redirect:"manual",headers:{Cookie:cookie}});
     assert.equal(r.status,302,path);assert.equal(r.headers.get("Location"),"/");
    }
   }
  }
 }finally{await rt.close();}
});
