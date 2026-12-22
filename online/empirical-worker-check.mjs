import {sessionToken} from "./owner-auth-fixture.mjs";
// Local integration only. Test pins exist only inside Miniflare memory.
// GUEST_BANK PRIVATE_BANK SHELL [LAW_DIRECTORY] [--serve]
// Without LAW_DIRECTORY every row, label, admission and pin is synthetic.
// qaOnly input: real candidate packet + MOCK admission, never a release.
import assert from "node:assert/strict";
import {createHash,randomBytes,randomUUID} from "node:crypto";
import {readFile,readdir} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {createServer} from "node:http";
import {Miniflare} from "miniflare";
import {runtimeModules} from "./personal-test-runtime.mjs";
import {bodyKey} from "./material-life.mjs";
import {checkedSnapshot} from "./analysis.mjs";
import {versions,fingerprint,permitted,practiceGrants} from "./contracts.mjs";
import {recentStarts} from "./personal-generation.mjs";
import {profileKey} from "./empirical-d.mjs";
import {buildEmpirical} from "./empirical-runtime.mjs";
const [guestRoot,privateRoot,shell]=process.argv.slice(2,5).map(x=>resolve(x));
const pin=async p=>(await readFile(join(p,"catalog.sha256"),"utf8")).trim();
const [gp,pp,page,csp]=await Promise.all([pin(guestRoot),pin(privateRoot),readFile(join(shell,"index.html"),"utf8"),readFile(join(shell,"csp.txt"),"utf8")]);
const root=fileURLToPath(new URL("./",import.meta.url)),origin="https://cbt.tshr-admin.com";
const login=randomBytes(32).toString("hex"),identity=randomBytes(32).toString("hex");
const token=await sessionToken(login),owner="__Host-cbt_private="+token;
const mode=process.argv.at(-1);
const packet=process.argv[5]&&process.argv[5]!=="--serve"?resolve(process.argv[5]):null;
const subjects=packet?["law"]:["law","theory","power"];
const testPins=packet?JSON.parse(await readFile(join(packet,"pins.json"))):null;
const qaOnly=!packet||testPins.qaOnly!==false;
const modeLabel=packet?(qaOnly?"law candidate packet; synthetic QA-only admission; no rights approval":
  "law candidate packet; supplied admission; no production access or approval by this test"):
  "synthetic rows and synthetic approval pins; NOT real bank supply";
const catalog=JSON.parse(await readFile(join(privateRoot,"objects",pp)));
const fixtures=new Map(),fake={},sha=b=>createHash("sha256").update(b).digest("hex");
const save=x=>{const b=Buffer.from(JSON.stringify(x));fixtures.set(sha(b),b);return sha(b);};
const course=s=>catalog.courses.find(c=>c.mode==="D"&&c.rules.profile.subject===s);
const until=Math.floor(Date.now()/1000)+3600;
const marker="ONLY-A-LOCAL-FIXTURE";
if(packet){
 const fetchBlob=async key=>{
  assert(typeof key==="string"&&/^[a-f0-9]{64}$/.test(key));
  const b=await readFile(join(packet,"objects",key));
  assert.equal(sha(b),key);fixtures.set(key,b);return JSON.parse(b);
 };
 const {manifest,admission,until}=testPins;
 const a=await fetchBlob(admission);await fetchBlob(manifest);
 assert.equal(a.manifest,manifest);assert.equal(a.subject,"law");
 for(const proof of a.proofs){
  if(!qaOnly)assert(!proof.reviewer?.startsWith("qa-")&&proof.rightsEvidence!==sha("QA-ONLY-NOT-RIGHTS"));
  await fetchBlob(proof.digest);
 }
 fake.law={manifest,admission,until};
}else for(const subject of subjects){
 const {rules}=course(subject);
 const profiles=[],candidates=[],proofs=[],slots=[];
 for(const [i,s] of rules.slots.entries()){
  const category=["R0","R1","R2","N"][i%4],origin={R0:"source",R1:"modified",R2:"modified",N:"original"}[category];
  const item=marker+"-"+subject+i;
  const features={...s,category,topic:"表示試験",secondary:[],skill:"試験",demand:"knowledge",...(category==="R2"?{subtype:"R2c"}:{})};
  const source=category==="N"?{}:{originRef:item,originDay:"2001-07-01",originSitting:subject+":2001:annual"};
  const row={number:s.number,stem:"隔離試験",figure:null,solution_figure:null,parts:s.points.map((points,j)=>({
   points,number:String(j+1),prompt:"動作確認",columns:[],correct:(i+j)%5+1,lines:["試験用解説"],formula:"",rationales:[],
   choices:Array.from({length:5},(_,k)=>({text:"選択肢"+(k+1),cells:[],math:"",id:item+"-"+j+"-"+k}))}))};
  const meta={id:item,family:item,topic:features.topic,secondary:[],revision:1,legal:subject==="law",day:subject==="law"?"2026-04-01":null,
    origin:category==="N"?{kind:origin}:{kind:origin,status:"official-written",sitting:source.originSitting,position:s.section+s.number,item,
      ...(origin==="modified"?{sourceVersion:sha("test"),recipeVersion:"TEST"}:{})},demand:{skills:[features.skill],level:"standard",stages:1}};
  const c={...features,...(category==="N"?{}:{ancestor:"synthetic-"+item}),targetNumber:s.number,subject,id:item,family:item,digest:save({row,meta}),origin,...source,legalAsOf:meta.day};
  candidates.push(c);
  const observed=i===0?{...features,category:"U",confirmed:false,allowed:["R0","R1","R2a","R2b","R2c","N"],holdReason:"test"}:
    {...features,...source,confirmed:true};
  slots.push({...observed,evidence:sha(item)});
  proofs.push({...c,signature:profileKey(c),primaryVerified:true,keyVerified:true,displayVerified:true,ownerRights:true,
     explanationVerified:true,similarityVerified:true,currentLegalVerified:true,originalLegalVerified:true,specialistEvidence:sha("fixture-s"),
     primaryEvidence:sha("fixture-p"),originalEvidence:sha("fixture-o"),rightsEvidence:sha("fixture-r"),producer:"mock",reviewer:"test",
     versions:await versions(row,rules)});
 }
 profiles.push({id:marker,subject,state:"bounded",slots,evidence:sha("fixture-profile"),seconds:rules.profile.minutes*60,
    comparison:marker,sittingDay:"2023-09-01",observedLegalAsOf:"2023-04-01",
    paper:"https://www.shiken.or.jp/test-fixture-not-a-source",answers:"https://www.shiken.or.jp/test-fixture-not-a-key"});
 const fields={purpose:"denken3-empirical-owner-v1",subject,rules:await fingerprint(rules),catalog:pp};
 const manifest=save({...fields,profiles,candidates});
 fake[subject]={manifest,until,admission:save({...fields,proofs,manifest,scope:"owner-only",independent:true,until,
    profileEvidence:sha("fixture"),assemblyEvidence:sha("assembly")})};
}
// These permissions are fabricated for synthetic rows only. A D
// admission (including a real packet passed to the CLI) is never promoted.
if(!packet)for(const subject of subjects){
 const item=fake[subject],proofs=JSON.parse(fixtures.get(item.admission)).proofs;
 const eligible=proofs.filter(p=>!p.group&&p.section==="B"&&p.points.length===2);
 const width={law:3,theory:4,power:5}[subject];
 const additions=proofs.filter(p=>!p.group&&p.section==="A").slice(0,width-1);
 item.practice=[eligible[0],eligible[1],...additions].map((p,i)=>{
   const mode=i?"F":"E";
   const {digest,id,versions,topic,legalAsOf,number}=p;
   return {subject,mode,digest,id,versions,topic,legalAsOf,number,revision:1,catalog:pp,
     manifest:item.manifest,admission:item.admission,scope:"owner-only",approved:true,
     independent:true,standalone:true,...(i?{setApproved:true}:{}),until,usageEvidence:sha("isolated-"+mode+digest)};
 });
}
const checkStore={get:async path=>{
 const bytes=fixtures.get(path.slice("cbt/v1/".length));
 return {size:bytes.length,arrayBuffer:async()=>bytes};
}};
for(const s of subjects)await buildEmpirical({bucket:checkStore,release:{...fake[s],catalog:pp},subject:s,rules:course(s).rules,seed:45,label:"TEST"});
const source=await readFile(join(root,"empirical-runtime.mjs"),"utf8");
// Replace pins in Miniflare memory only. Never let a checked-in release
// activate unrelated subjects in this test or affect the disabled case.
const replaceTrust=trust=>source.replace(/^const TRUSTED=Object[.]freeze[(][{].*[}][)];$/m,
  "const TRUSTED=Object.freeze("+JSON.stringify(trust)+");");
const disabled=replaceTrust({}),injected=replaceTrust({[pp]:fake});
assert.notEqual(injected,disabled);
const mg=await Promise.all((await readdir(join(root,"migrations"))).filter(x=>x.endsWith(".sql")).sort()
  .map(name=>readFile(join(root,"migrations",name),"utf8")));
async function setup(db,bank,p,guest){
 for(const text of mg)await db.batch(text.split(/;(?!\s*END;)/).map(x=>x.trim()).filter(Boolean).map(s=>db.prepare(s)));
 if(guest)await db.batch((await readFile(join(root,"guest-scope.sql"),"utf8")).split(";").map(x=>x.trim()).filter(Boolean).map(x=>db.prepare(x)));
 const key=guest?gp:pp,bytes=await readFile(join(p,"objects",key));
 assert.equal(sha(bytes),key);await bank.put("cbt/v1/"+key,bytes);
}
async function local(active){
 const m=new Miniflare({
  compatibilityDate:"2026-07-30",modulesRoot:root,
  modules:[{type:"ESModule",path:join(root,"guest-local.mjs"),contents:`import {guestHandler} from "./guest-entry.mjs";export default guestHandler(${JSON.stringify(page)},${JSON.stringify(csp)},{retireAuthored:false});`},
    ...[...runtimeModules,"guest-entry"].map(n=>({type:"ESModule",path:join(root,n+".mjs"),
     ...(n==="empirical-runtime"?{contents:active?injected:disabled}:{})}))],
  bindings:{HOST:"cbt.tshr-admin.com",CATALOG:pp,PERSONAL_OWNER:"yes",PERSONAL_KEY:login,PERSONAL_HISTORY_KEY:identity,
    GUEST_READY:"yes",GUEST_CATALOG:gp},
  d1Databases:{DB:"private",GUEST_DB:"guest"},r2Buckets:{BANK:"private-bank",GUEST_BANK:"guest-bank"},
  ratelimits:Object.fromEntries(["API_LIMIT","START_LIMIT","GUEST_API_LIMIT","GUEST_START_LIMIT","GUEST_TOTAL_LIMIT"]
    .map((n,i)=>[n,{simple:{limit:800,period:60},namespace_id:String(972180011+i)}])),
 });
 const db=await m.getD1Database("DB"),bucket=await m.getR2Bucket("BANK");
 await setup(await m.getD1Database("GUEST_DB"),await m.getR2Bucket("GUEST_BANK"),guestRoot,true);
 await setup(db,bucket,privateRoot,false);
 if(active)for(const [k,b] of fixtures)await bucket.put("cbt/v1/"+k,b);
 const api=async(path,doc,status=200,cookie=owner)=>{
  const h={...(cookie?{Cookie:cookie}:{}),...(doc?{Origin:origin,"Content-Type":"application/json"}:{})};
  const r=await m.dispatchFetch(origin+"/api/"+path,{method:doc?"POST":"GET",headers:h,body:doc?JSON.stringify(doc):undefined});
  assert.equal(r.status,status,path);
  return {...await r.json(),cookie:r.headers.get("set-cookie")?.split(";")[0]};
 };
 return {m,db,bucket,api};
}
const ask=subject=>({mode:"D",subject,variant:"empirical",request:randomUUID()});
const assertClean=o=>assert(!/ONLY-A-LOCAL-FIXTURE|"(?:correct|counts|bounds|origin|lines|subtype|profileId|realized|digest|admission|empirical)"\s*:/.test(JSON.stringify(o)));
const data={test:"isolated Miniflare only: "+modeLabel,qaOnly,closed:[],guest:[],positive:[],negative:[]};
async function verifyPractice(s,api,db,bucket,visitor,prior){
 const release={catalog:pp,...fake[s]},auth={mode:"owner-personal",ok:true,empirical:{[s]:release}};
 const subject=s,rules=course(s).rules;
 const [e]=release.practice;
 const askBank=mode=>({subject,mode,request:randomUUID(),variant:"bank-practice",...(mode==="E"?{topic:e.topic}:{})});
 const denyGuest=async doc=>api("instant",doc,409,visitor.cookie);
 assert(!visitor.instant.some(o=>o.bankTopics||o.bankF));
 const offer=(await api("courses")).instant.find(o=>o.subject===subject);
 assert.deepEqual(offer.bankTopics,[e.topic]);assert.equal(offer.bankF,true);
 await denyGuest(askBank("E"));await denyGuest(askBank("F"));
 await api("instant",{...askBank("F"),topic:e.topic},409);
 assert.equal((await api("instant",{...askBank("E"),topic:"not in bank"})).reasonCode,"supply_insufficient");
 assert.equal((await api("instant",askBank("F"))).reasonCode,"insufficient_data");
 assert.equal((await api("instant",{...askBank("F"),count:3})).reasonCode,"insufficient_data");
 for(const count of [1,2,6,3.5,"3",null])await api("instant",{...askBank("F"),count},409);
 await api("instant",{...askBank("E"),count:3},409);
 await denyGuest({...askBank("F"),count:3});
 assert.equal(practiceGrants({...release,practice:[e]} ,subject,"F",rules).length,0);
 for(const mode of ["E","F"]){
   const doc=askBank(mode);
   const pre=await recentStarts(db,prior.owner,s,Math.floor(Date.now()/1000));
   const p=await api("instant",doc);
   assert.equal(p.stage,"ready",JSON.stringify(p));assertClean(p);
   assert.equal(p.mode,mode);assert.equal(p.kind,"bank-practice");assert.equal(p.generated,0);
   assert.equal(p.count,1);assert.equal(p.optional,0);
   assert.deepEqual(await recentStarts(db,prior.owner,s,Math.floor(Date.now()/1000)),pre);
   const plan=JSON.parse((await db.prepare("SELECT frozen FROM plans WHERE id=?").bind(p.planId).first()).frozen);
   const entry=plan.entries[0],usage=release.practice.find(g=>g.id===entry.id&&g.mode===mode);
   const parts=JSON.parse(fixtures.get(usage.digest)).row.parts.length;
   assert.equal(p.graded,parts);
   assert.equal(entry.id,usage.id);assert.deepEqual(entry.versions,usage.versions);
   assert.equal(permitted(catalog,plan,auth),true);
   for(const change of [{practice:[]},{practice:[usage,usage]},...[{approved:false},{scope:"public"},
      {standalone:false},{independent:false},{mode:"D"},{usageEvidence:null},{until:1},
      {catalog:sha("different")},{manifest:sha("different")},{admission:sha("different")},
      {subject:"not this subject"},{legalAsOf:"1999-04-01"},{revision:0},
      {versions:{...usage.versions,body:sha("modified")}}].map(x=>({practice:[{...usage,...x}]}))]){
      const revoked={...auth,empirical:{[s]:{...release,...change}}};
      assert(!permitted(catalog,plan,revoked));
   }
   assert(!permitted(catalog,plan,{...auth,ok:false}));
   const altered=structuredClone(plan);altered.entries[0].versions.scoring=sha("tampered");
   assert(!permitted(catalog,altered,auth));
   const pointer=await (await bucket.get(bodyKey(plan.generated))).json();
   assert.deepEqual(pointer,{rows:[{bankPacket:usage.digest}]});
   assert.equal((await api("instant",doc)).planId,p.planId);
   const start={planId:p.planId,request:randomUUID()};
   await api("start",start,409,visitor.cookie);
   await api("start",start,409,owner+"; __Host-cbt_session="+"b".repeat(64));
   const key="cbt/v1/"+usage.digest;
   await bucket.put(key,"{}");await api("start",start,409);
   await bucket.put(key,fixtures.get(usage.digest));
   const a=await api("start",start);assertClean(a);
   assert.equal((await api("start",start)).id,a.id);
   const q=a.view.questions[0];assert.equal(q.number,usage.number);
   assert.equal(q.parts.length,parts);assert(!q.optional);
   const recent=await recentStarts(db,prior.owner,s,Math.floor(Date.now()/1000));
   assert.equal(recent.length,pre.length+1);
   assert(recent.some(x=>x.member===usage.id&&x.family===entry.family&&
     (entry.source===null||(x.originRef===entry.binding.meta.origin.item&&x.ancestor==="synthetic-"+usage.id))));
   assert.deepEqual(await recentStarts(db,"other-owner",s,Math.floor(Date.now()/1000)),[]);
   await api("session",{id:a.id},404,visitor.cookie);
   await api("session",{id:a.id},404,owner+"; __Host-cbt_session="+"a".repeat(64));
   await api("viewed",{id:a.id,position:1});
   const answers=Object.fromEntries(q.parts.map(v=>[v.slot,"1"]));
   const response={id:a.id,answers,selected:null,flags:[q.number],write_version:a.write_version};
   const saved=await api("save",response);
   const resumed=await api("session",{id:a.id});assertClean(resumed);
   assert.deepEqual(resumed.answers,answers);assert.deepEqual(resumed.flags,response.flags);
   const graded=await api("submit",{...response,write_version:saved.write_version});
   assert(!graded.empirical);
   const expected=JSON.parse(fixtures.get(usage.digest)).row.parts;
   assert.equal(graded.result.maximum,expected.reduce((v,x)=>v+x.points,0));
   assert.equal(graded.result.score,expected.reduce((v,x)=>v+(x.correct===1?x.points:0),0));
   assert.deepEqual((await api("session",{id:a.id})).review,graded.review);
   for(const [i,v] of expected.entries()){
     assert.deepEqual(graded.review["1."+(i+1)].lines,v.lines);
   }
   const row=await db.prepare("SELECT * FROM attempts WHERE id=?").bind(a.id).first();
   const snapshot=checkedSnapshot(row,s);
   assert.equal(snapshot.mode,mode);
   assert(snapshot.parts.every(x=>x.id===usage.id&&x.first===false&&x.topic===usage.topic));
   const stats=await api("analysis?subject="+s+"&mode="+mode);
   assert.equal(stats.totals.gradedParts,parts);
   assert.equal((await api("history")).history.find(x=>x.id===a.id).mode,mode);
   const removed=await api("material-life",{id:a.id,action:"finish",revision:graded.retention.revision});
   assert.equal(removed.state,"removed");assert(await bucket.head(key));
   assert.equal(await bucket.head(bodyKey(plan.generated)),null);await api("session",{id:a.id},409);
   assert.equal((await db.prepare("SELECT snapshot FROM attempts WHERE id=?").bind(a.id).first()).snapshot,row.snapshot);
   assert.deepEqual((await api("analysis?subject="+s+"&mode="+mode)).totals,stats.totals);
   (data.practice??=[]).push({subject:s,mode,parts,repeat:true,retained:true});
 }
 const count={law:3,theory:4,power:5}[s];
 assert.deepEqual(offer.bankSets,[3,4,5].filter(n=>n<=count));
 if(count<5)assert.equal((await api("instant",{...askBank("F"),count:count+1})).reasonCode,"supply_insufficient");
 const request={...askBank("F"),count};
 const previous=(await api("analysis?subject="+s+"&mode=F")).totals;
 const p=await api("instant",request);
 assert.equal(p.stage,"ready",JSON.stringify(p));assertClean(p);
 assert.equal(p.count,count);assert.equal(p.graded,count+1);assert.equal(p.listed,p.graded);
 assert.equal((await api("instant",request)).planId,p.planId);
 await api("instant",{...request,count:count===3?4:3},409);
 const plan=JSON.parse((await db.prepare("SELECT frozen FROM plans WHERE id=?").bind(p.planId).first()).frozen);
 assert(permitted(catalog,plan,auth));
 const grants=plan.generated.empirical.usage;
 assert.deepEqual((await (await bucket.get(bodyKey(plan.generated))).json()).rows,grants.map(g=>({bankPacket:g.digest})));
 for(const i of grants.keys()){
   const removed=release.practice.filter(g=>g!==e&&g.digest!==grants[i].digest);
   const x=grants[i];
   for(const change of [null,{...x,setApproved:false},{...x,until:1},{...x,legalAsOf:"1999-04-01"}]){
    const selected=change?[...removed,change]:removed;
    assert(!permitted(catalog,plan,{...auth,empirical:{[s]:{...release,practice:selected}}}));
   }
 }
 for(const mutate of [
  c=>c.generated.empirical.usage.reverse(),c=>c.generated.empirical.items.reverse(),
  c=>c.entries[1].binding.slot=c.entries[0].binding.slot,c=>c.entries[1].family=c.entries[0].family,
  c=>c.maximum++,c=>c.count--,c=>c.seconds++,c=>c.edition.mode="E"
 ]){
  const x=structuredClone(plan);mutate(x);assert(!permitted(catalog,x,auth));
 }
 const start={planId:p.planId,request:randomUUID()};
 await api("start",start,409,visitor.cookie);
 const last="cbt/v1/"+grants.at(-1).digest;
 await bucket.put(last,"{}");await api("start",start,409);
 await bucket.put(last,fixtures.get(grants.at(-1).digest));
 const a=await api("start",start);assertClean(a);
 const qs=a.view.questions;
 assert.deepEqual(qs.map(q=>q.number),grants.map(g=>g.number));
 assert.equal(new Set(qs.map(q=>q.number)).size,count);
 assert(!qs.some(q=>q.optional));
 const recent=await recentStarts(db,prior.owner,s,Math.floor(Date.now()/1000));
 assert(plan.entries.every(e=>recent.some(x=>x.member===e.id&&x.family===e.family)));
 const answers=Object.fromEntries(qs.flatMap(q=>q.parts).map(v=>[v.slot,"1"]));
 const response={id:a.id,answers,selected:null,flags:[qs[0].number,qs.at(-1).number],write_version:a.write_version};
 const saved=await api("save",response);
 const resumed=await api("session",{id:a.id});assertClean(resumed);
 assert.deepEqual(resumed.answers,answers);assert.deepEqual(resumed.flags,response.flags);
 const graded=await api("submit",{...response,write_version:saved.write_version});
 const expected=grants.flatMap(g=>JSON.parse(fixtures.get(g.digest)).row.parts);
 assert.equal(graded.result.maximum,expected.reduce((v,x)=>v+x.points,0));
 assert.equal(graded.result.maximum,p.maximum);
 assert.equal(graded.result.score,expected.reduce((v,x)=>v+(x.correct===1?x.points:0),0));
 assert.deepEqual((await api("session",{id:a.id})).review,graded.review);
 grants.forEach((g,i)=>JSON.parse(fixtures.get(g.digest)).row.parts.forEach((v,j)=>{
   const actual=graded.review[(i+1)+"."+(j+1)];
   assert.equal(actual.correct,v.correct);assert.deepEqual(actual.lines,v.lines);
 }));
 const row=await db.prepare("SELECT * FROM attempts WHERE id=?").bind(a.id).first();
 const snapshot=checkedSnapshot(row,s);
 assert.equal(snapshot.mode,"F");
 assert.equal(snapshot.parts.length,count+1);
 assert(grants.every(g=>snapshot.parts.some(x=>x.id===g.id&&x.topic===g.topic)));
 const stats=await api("analysis?subject="+s+"&mode=F");
 assert.equal(stats.totals.gradedParts,previous.gradedParts+expected.length);
 assert.equal((await api("history")).history.find(x=>x.id===a.id).mode,"F");
 const removed=await api("material-life",{id:a.id,action:"finish",revision:graded.retention.revision});
 assert.equal(removed.state,"removed");for(const g of grants)assert(await bucket.head("cbt/v1/"+g.digest));
 assert.equal(await bucket.head(bodyKey(plan.generated)),null);await api("session",{id:a.id},409);
 assert.equal((await db.prepare("SELECT snapshot FROM attempts WHERE id=?").bind(a.id).first()).snapshot,row.snapshot);
 assert.deepEqual((await api("analysis?subject="+s+"&mode=F")).totals,stats.totals);
 (data.practiceSets??=[]).push({subject:s,count,parts:expected.length,retained:true});
}
async function verify(active){
 const {m,db,bucket,api}=await local(active);
 try{
  const offers=await api("courses"),visitor=await api("courses",null,200,"");
  assert(visitor.cookie&&!visitor.instant.some(x=>x.empirical));
  for(const s of subjects)await api("instant",ask(s),409,visitor.cookie);
  data.guest.push({active,denied:subjects.length});
  assert.equal(offers.instant.filter(x=>x.empirical).length,active?subjects.length:0);
  if(!active){
   for(const s of subjects){
    const r=await api("instant",ask(s));assert.equal(r.reasonCode,"empirical_hold");assert.equal(r.planId,null);data.closed.push(s);
   }
   assert.equal((await db.prepare("SELECT count(*) n FROM plans").first()).n,0);
   return;
  }
  const law=fake.law;
  const approved=JSON.parse(fixtures.get(law.admission));
  if(!packet){
  const mutations={target:p=>p.targetNumber="6",rights:p=>p.ownerRights=false,specialist:p=>p.reviewer=p.producer,legal:p=>p.currentLegalVerified=false,
    evidence:p=>p.specialistEvidence=null,scoring:p=>p.versions.scoring=sha("corrupt"),unknown:p=>p.category="U",
    original:p=>p.originalLegalVerified=false,supply:p=>p.keyVerified=false};
  for(const [name,mutate] of Object.entries(mutations)){
    const copy=structuredClone(approved);mutate(copy.proofs[0]);
    const bad=save(copy);
    await bucket.put("cbt/v1/"+bad,fixtures.get(bad));
    await assert.rejects(()=>buildEmpirical({bucket,release:{...law,catalog:pp,admission:bad},subject:"law",rules:course("law").rules,seed:45,label:"法規"}));
    data.negative.push(name);
  }
  }
  const key=approved.proofs[0].digest;
  for(const k of [key,law.manifest,law.admission]){
   await bucket.put("cbt/v1/"+k,"{}");
   assert.equal((await api("instant",ask("law"))).reasonCode,"empirical_hold");
   await bucket.put("cbt/v1/"+k,fixtures.get(k));data.negative.push("mismatched blob");
  }
  assert.equal((await db.prepare("SELECT count(*) n FROM plans").first()).n,0);
  if(packet)for(const s of ["theory","power"])assert.equal((await api("instant",ask(s))).reasonCode,"empirical_hold");
  for(const [index,s] of (packet?["law","law","law"]:subjects).entries()){
   const doc=ask(s);
   const p=await api("instant",doc);
   assert.equal(p.stage,"ready",JSON.stringify(p));assert.equal(p.generated,0);assert.equal(p.kind,"empirical");assertClean(p);
   assert.equal((await api("instant",doc)).planId,p.planId);
   const {variant,...old}=doc;
   await api("instant",old,409);
   await api("instant",{...ask(s),admitted:[]},409);
   await api("instant",{...ask(s),mode:"C"},409);
   const ready=(await api("courses")).ready;
   assert(ready.some(x=>x.planId===p.planId));assertClean(ready);
   const start={planId:p.planId,request:randomUUID()};
   const a=await api("start",start);assertClean(a);
   assert.equal((await api("start",start)).id,a.id);
   const selected=a.view.questions.find(q=>q.optional)?.number??null;
   const answers=Object.fromEntries(a.view.questions.filter(q=>!q.optional||q.number===selected).flatMap(q=>q.parts).map(v=>[v.slot,String((index%5)+1)]));
   const answer={id:a.id,answers,selected,flags:[],write_version:a.write_version};
   const saved=await api("save",answer);assert.equal(saved.write_version,(await api("save",answer)).write_version);
   const resumed=await api("session",{id:a.id});assertClean(resumed);assert.deepEqual(resumed.answers,answers);
   await api("session",{id:a.id},404,owner+"; __Host-cbt_session="+"a".repeat(64));
   const grade=await api("submit",{...answer,write_version:saved.write_version});
   assert.equal(grade.result.maximum,100);
   assert.equal(grade.empirical.unknown,1);
   assert.equal(Object.values(grade.empirical.scored.counts).reduce((n,x)=>n+x.min.points,0),100);
   const row=await db.prepare("SELECT * FROM attempts WHERE id=?").bind(a.id).first();
   const plan=JSON.parse(row.plan);
   assert.equal(checkedSnapshot(row,s).mode,"D");
   let expected=0;
   for(const [slot,review] of Object.entries(grade.review)){
    const [i,j]=slot.split(".").map(Number);
    const response=JSON.parse(fixtures.get(plan.generated.empirical.items[i-1])).row.parts[j-1];
    assert.equal(review.correct,response.correct);if(response.correct===Number(answers[slot]))expected+=response.points;
    assert(review.lines.length);
   }
   assert.equal(grade.result.score,expected);
   assert.deepEqual((await api("session",{id:a.id})).empirical,grade.empirical);
   const info=await api("analysis?subject="+s);
   assert.equal(info.totals.gradedParts,Object.keys(answers).length*(packet?index+1:1));
   const post=await api("material-life",{id:a.id,action:"finish",revision:grade.retention.revision});
   assert.equal(post.state,"removed");assert.equal(await bucket.head(bodyKey(plan.generated)),null);
   await api("session",{id:a.id},409);
   const retained=await db.prepare("SELECT snapshot FROM attempts WHERE id=?").bind(a.id).first();
   assert.equal(retained.snapshot,row.snapshot);assert.deepEqual((await api("analysis?subject="+s)).totals,info.totals);
   assert.equal((await api("history")).history.find(x=>x.id===a.id).available,false);
   assert(await bucket.head("cbt/v1/"+plan.generated.empirical.items[0]));
   if(!packet)await verifyPractice(s,api,db,bucket,visitor,row);
   const infoD=plan.generated.empirical;
   data.positive.push({s,seed:plan.generated.seed,composition:sha(JSON.stringify(infoD.items)),
     ...(packet?{realized:grade.empirical.scored.counts,unknown:grade.empirical.unknown}:{}),displayed:p.count,scoredParts:Object.keys(answers).length,maximum:100,historyAfterRemoval:true});
  }
 }finally{await m.dispose();}
}
if(mode!=="--serve"){
 await verify(false);
 await verify(true);
 data.distinctCompositions=new Set(data.positive.map(x=>x.composition)).size;
 console.log(JSON.stringify(data,null,2));
}else{
 const {m}=await local(true);
 const http=createServer(async (req,res)=>{
  try{
   const chunks=[];for await(const part of req)chunks.push(part);
   const h=new Headers();
   for(const k of ["cookie","content-type","origin"])if(req.headers[k])h.set(k,req.headers[k]);
   const r=await m.dispatchFetch(origin+req.url,{method:req.method,headers:h,body:req.method==="POST"?Buffer.concat(chunks):undefined});
   res.writeHead(r.status,Object.fromEntries(r.headers));res.end(Buffer.from(await r.arrayBuffer()));
  }catch{res.writeHead(500);res.end();}
 }).listen(0,"127.0.0.1",()=>console.log(JSON.stringify({port:http.address().port,login:token,modeLabel})));
 process.stdin.resume();
 process.stdin.on("end",async()=>{http.close();await m.dispose();});
}
