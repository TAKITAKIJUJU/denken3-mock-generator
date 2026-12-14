import {readFile} from "node:fs/promises";
import assert from "node:assert/strict";
import test from "node:test";
import {composeEmpiricalD,measureProfile,profileKey,resolveEmpiricalRows} from "./empirical-d.mjs";

// Synthetic observations: fixtures validate mechanics, not empirical rates.
const load=f=>readFile(new URL(f,import.meta.url),"utf8").then(JSON.parse);
const shapes={...await load("./completion-shapes.json"),theory:await load("./theory-shape.json")};
const hash=i=>i.toString(16).padStart(64,"0");
const official="https://www.shiken.or.jp/chief/third/qa/index.html";
const origin={R0:"source",R1:"modified",R2:"modified",N:"original"};
function fixture(subject){
  const rules=shapes[subject],day=rules.profile.legal_reference_day;
  const profiles=[0,1].map(v=>({id:"fixture"+v,subject,state:"verified",evidence:hash(100+v),
    comparison:"synthetic only",sittingDay:"2025-08-31",seconds:rules.profile.minutes*60,paper:official,answers:official,
    observedLegalAsOf:day,slots:rules.slots.map((s,i)=>{
      const category=(v===0?["R0","R1","R2","N"]:["R2","R2","N","R1"])[i%4];
      return {...s,category,demand:i%3===0?"knowledge":"calculation",topic:"topic"+(i%5),skill:"skill"+(i%3),
        secondary:i%6===0?["secondary"]:[], confirmed:true,evidence:hash(200+i),
        originRef:category==="N"?undefined:"previous-fixture",originDay:category==="N"?undefined:"2019-04-01",subtype:category==="R2"?"R2a":undefined};
    })}));
  const candidates=profiles.flatMap(p=>p.slots.flatMap((s,i)=>[0,1].map(alt=>{
    const id=p.id+"-"+i+"-"+alt,n=1+i*2+alt+(p.id==="fixture0"?0:1000);
    return {...s,subject,id,family:id,digest:hash(n),origin:origin[s.category],legalAsOf:day,
      originSitting:s.category==="N"?undefined:"past-"+(i%2),originRef:s.category==="N"?undefined:"ref-"+i};
  })));
  const admitted=new Map(candidates.map(c=>[c.digest,{...c,signature:profileKey(c),
    primaryVerified:true,keyVerified:true,ownerRights:true,displayVerified:true}]));
  return {rules,profiles,candidates,admitted};
}
for(const subject of Object.keys(shapes))test(subject+" joint constraints, varying sittings, deterministic seed",()=>{
  const f=fixture(subject),seen=new Set();
  for(let i=0;i<100;i++){
    const run={...f,seed:(0x9e3779b1*i)>>>0},p=composeEmpiricalD(run);
    assert.equal(p.stage,"ready");
    assert.deepEqual(p,composeEmpiricalD(run));
    seen.add(p.profileId);
    const observed=f.profiles.find(x=>x.id===p.profileId);
    assert.deepEqual(p.rows.map(profileKey),observed.slots.map(profileKey));
    assert.deepEqual(p.measurement,measureProfile(observed,f.rules));
    assert.equal(new Set(p.rows.map(c=>c.family)).size,p.rows.length);
  }
  assert.equal(seen.size,2);
});
test("unverified data, profile or explicit permission cannot be converted to a fallback",()=>{
  const f=fixture("law");
  const call=(extra={})=>composeEmpiricalD({...f,seed:123,...extra});
  assert.equal(call({profiles:[{...f.profiles[0],state:"observation"}]}).reason,"profile_unverified");
  assert.equal(call({admitted:new Map()}).reason,"verified_supply_insufficient");
  assert.equal(call({maxNodes:1}).reason,"search_budget");
  for(const c of f.candidates)c.legalAsOf="2000-01-01";
  assert.equal(call().reason,"verified_supply_insufficient");
});
test("no single original sitting or family-reuse can masquerade as new assembly",()=>{
  const f=fixture("power");
  for(const [i,c] of f.candidates.entries()){
    c.originSitting="one-paper";
    f.admitted.get(c.digest).originSitting="one-paper";
    c.family="one-family";
    f.admitted.get(c.digest).family="one-family";
  }
  assert.equal(composeEmpiricalD({...f,seed:5,maxNodes:1000}).reason,"verified_supply_insufficient");
});
test("different secondary topic or a U slot is not a match",()=>{
  const f=fixture("theory");
  f.candidates.forEach(c=>{c.secondary=["unverified-change"];});
  assert.equal(composeEmpiricalD({...f,seed:123}).reason,"verified_supply_insufficient");
  f.profiles.forEach(p=>{p.slots[0].category="U";});
  assert.equal(composeEmpiricalD({...f,seed:123}).reason,"profile_unverified");
});
test("a numerical modification cannot fill a different R2 subtype",()=>{
  const f=fixture("power");
  f.profiles.forEach(p=>p.slots.filter(s=>s.category==="R2").forEach(s=>{s.subtype="R2b";}));
  assert.equal(composeEmpiricalD({...f,seed:456}).reason,"verified_supply_insufficient");
});


test("calendar, immutable references, origin chronology, and proof subject",()=>{
  const f=fixture("law"), sel=()=>composeEmpiricalD({...f,seed:555});
  assert.equal(sel().stage,"ready");
  for(const p of f.profiles)p.observedLegalAsOf="2000-99-99";
  assert.equal(sel().reason,"profile_unverified");
  for(const p of f.profiles)p.observedLegalAsOf="2025-04-01";
  for(const att of f.admitted.values())att.subject="power";
  assert.equal(sel().reason,"verified_supply_insufficient");
  for(const att of f.admitted.values())att.subject="law";
  for(const c of f.candidates)c.body="never returned";
  assert(sel().rows.every(x=>!Object.hasOwn(x,"body")));
  for(const c of f.candidates.filter(c=>c.category!=="N")){
    c.originDay="2026-08-30";f.admitted.get(c.digest).originDay=c.originDay;
  }
  assert.equal(sel().reason,"verified_supply_insufficient");
});

test("selected rows are hydrated only from SHA-256-verified bytes and a strict item check",async()=>{
  const enc=new TextEncoder(),bytes=enc.encode('{"id":"approved"}');
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),n=>n.toString(16).padStart(2,"0")).join("");
  const result={stage:"ready",rows:[{digest:hash,id:"approved"}]},valid=(r,s)=>r.id===s.id;
  assert.deepEqual(await resolveEmpiricalRows(result,async()=>bytes,valid),[{id:"approved"}]);
  await assert.rejects(resolveEmpiricalRows(result,async()=>enc.encode('{"id":"edited"}'),valid),/differ/);
  await assert.rejects(resolveEmpiricalRows(result,async()=>bytes,()=>false),/contract/);
});


test("exact cross-year originals cannot recreate a measured paper in full",()=>{
  const f=fixture("power"), n=f.rules.slots.length;
  f.profiles=f.profiles.slice(0,1);
  f.profiles[0].slots.forEach((s,i)=>Object.assign(s,{category:"R0",subtype:undefined,originRef:"base-"+i,originDay:"2019-04-01"}));
  f.candidates=f.profiles[0].slots.map((s,i)=>({...s,subject:"power",id:"c"+i,family:"f"+i,origin:"source",
    originSitting:"year"+(i%3),digest:hash(800+i)}));
  assert.equal(f.candidates.length,n);
  const admit=()=>new Map(f.candidates.map(c=>[c.digest,{...c,signature:profileKey(c),primaryVerified:true,
    keyVerified:true,ownerRights:true,displayVerified:true}]));
  assert.equal(composeEmpiricalD({...f,admitted:admit(),seed:12}).reason,"verified_supply_insufficient");
  f.candidates[0].originRef="a-different-verified-original";
  assert.equal(composeEmpiricalD({...f,admitted:admit(),seed:12}).stage,"ready");
});

function boundedLaw() {
  const f=fixture("law");
  f.profiles=f.profiles.slice(0,1);
  const observed=f.profiles[0];
  observed.state="bounded";
  for(let i=0;i<observed.slots.length;i++){
    const s=observed.slots[i],category=i<7?"R0":i<10?"R1":i<12?"R2":"U";
    Object.assign(s,{category,subtype:category==="R2"?"R2c":undefined,
      originRef:category==="U"?undefined:"source-"+i,originDay:category==="U"?undefined:"2000-01-01"});
    if(category==="U")Object.assign(s,{confirmed:false,allowed:["R0","R1","R2a","R2b","R2c","N"],holdReason:"fixture gap"});
  }
  const make=(s,i,choice)=>({...s,category:choice??s.category,subtype:choice==="R2"?"R2a":s.subtype,subject:"law",
    id:"test"+i+choice,family:"family"+i+choice,digest:hash(3000+i+((choice&&choice!=="N")?100:0)),
    origin:origin[choice??s.category],originRef:choice==="N"?undefined:"other-"+i,
    originSitting:choice==="N"?undefined:"year"+i,originDay:choice==="N"?undefined:"2020-01-01",legalAsOf:f.rules.profile.legal_reference_day});
  f.candidates=observed.slots.flatMap((s,i)=>s.category==="U"?[make(s,i,"N"),make(s,i,"R0")]:[make(s,i)]);
  const admit=()=>new Map(f.candidates.map(c=>[c.digest,{...c,signature:profileKey(c),primaryVerified:true,
    keyVerified:true,ownerRights:true,displayVerified:true}]));
  return {f,observed,admit};
}

test("bounded Law counts and points, U remains unclassified, only one allocation",()=>{
  const {f,observed,admit}=boundedLaw(), before=JSON.stringify(observed);
  const p=measureProfile(observed,f.rules);
  assert.deepEqual(p.counts,{R0:7,R1:3,R2:2,U:1});
  assert.deepEqual(p.bounds.displayed.reused,{min:{count:12,points:86},max:{count:13,points:100}});
  assert.deepEqual(p.bounds.displayed.categories.R0,{min:{count:7,points:42},max:{count:8,points:56}});
  for(let i=0;i<20;i++){
    const g=composeEmpiricalD({...f,admitted:admit(),seed:(i*0x9e3779b1)>>>0});
    assert.equal(g.stage,"ready");
    const a=g.realized.displayed.categories;
    assert.equal(a.R0.min.count+a.R1.min.count+a.R2.min.count+a.N.min.count,13);
    assert.equal(a.R0.min.points+a.R1.min.points+a.R2.min.points+a.N.min.points,100);
    assert.equal((a.R0.min.count-7)+a.N.min.count,1);
  }
  assert.equal(JSON.stringify(observed),before);
});

test("bounded observed choice enforces the joint slot and does not confuse U with N",()=>{
  const {f,observed,admit}=boundedLaw();
  observed.slots.at(-1).allowed=["R1","R2c"];
  assert.equal(composeEmpiricalD({...f,admitted:admit(),seed:12}).reason,"verified_supply_insufficient");
  observed.slots.forEach(s=>Object.assign(s,{category:"U",subtype:null,confirmed:false,allowed:["R0","R1"],holdReason:"no evidence"}));
  assert.equal(composeEmpiricalD({...f,admitted:admit(),seed:12}).reason,"profile_unverified");
});

test("theory reports 110 printed points and two separate 100-point choice paths",()=>{
  const f=fixture("theory"),p=f.profiles[0];p.state="bounded";
  Object.assign(p.slots[17],{category:"U",subtype:null,confirmed:false,allowed:["R0","N"],holdReason:"round evidence unavailable"});
  const result=measureProfile(p,f.rules);
  const totals=x=>Object.values(x.categories).reduce((p,c)=>p+c.min.points,0);
  assert.equal(totals(result.bounds.displayed),100);
  assert.equal(result.bounds.displayed.categories.N.max.points-result.bounds.displayed.categories.N.min.points,10);
  assert.equal(totals(result.bounds.scoring["17"]),100);
  assert.equal(totals(result.bounds.scoring["18"]),90);
  assert.equal(result.bounds.scoring["17"].categories.N.min.points,result.bounds.scoring["17"].categories.N.max.points);
});
