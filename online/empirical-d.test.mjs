import {readFile} from "node:fs/promises";
import assert from "node:assert/strict";
import test from "node:test";
import {composeEmpiricalD,measureProfile,profileKey} from "./empirical-d.mjs";

// Synthetic observations: fixtures validate mechanics, not empirical rates.
const load=f=>readFile(new URL(f,import.meta.url),"utf8").then(JSON.parse);
const shapes={...await load("./completion-shapes.json"),theory:await load("./theory-shape.json")};
const hash=i=>i.toString(16).padStart(64,"0");
const official="https://www.shiken.or.jp/chief/third/qa/index.html";
const origin={R0:"source",R1:"modified",R2:"modified",N:"original"};
function fixture(subject){
  const rules=shapes[subject],day=rules.profile.legal_reference_day;
  const profiles=[0,1].map(v=>({id:"fixture"+v,subject,state:"verified",evidence:hash(100+v),
    comparison:"synthetic only",seconds:rules.profile.minutes*60,paper:official,answers:official,
    observedLegalAsOf:day,slots:rules.slots.map((s,i)=>{
      const category=(v===0?["R0","R1","R2","N"]:["R2","R2","N","R1"])[i%4];
      return {...s,category,demand:i%3===0?"knowledge":"calculation",topic:"topic"+(i%5),skill:"skill"+(i%3),
        secondary:i%6===0?["secondary"]:[], confirmed:true,evidence:hash(200+i),
        originRef:category==="N"?undefined:"previous-fixture",subtype:category==="R2"?"R2a":undefined};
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
