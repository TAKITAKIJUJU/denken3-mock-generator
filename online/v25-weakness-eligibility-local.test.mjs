// Synthetic labels only. Exercises rejection without loading any private item.
import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {remedialEligibility} from "./v25-weakness-eligibility-local.mjs";
const build=()=>{
  const row=n=>({id:"i"+n,kind:"fixture"+n,case_fingerprint:"f"+n,stem:"fixture stem "+n,domain:"t",
    gates_passed:true,status:"candidate",presentation:"learner",choices:Array(5).fill("x"),steps:["x"],svg:"svg"});
  const exam={schema:"shape-fixture",items:Array.from({length:18},(_,j)=>({kind:"mock"+j,parts:[row(101+j)]}))};
  const mix=structuredClone(exam);mix.items[17]={kind:"alternate",parts:[row(234)]};
  const practice={items:Array.from({length:10},(_,j)=>row(j))},items=Array.from({length:25},(_,j)=>row(j+10));
  const expansion={items,compilation:{sets:{t:items.map(x=>x.id)}}};
  const mixedBytes=Buffer.from(JSON.stringify(mix)),mixedSha256=createHash("sha256").update(mixedBytes).digest("hex");
  const secondBytes=Buffer.from(JSON.stringify(Array.from({length:3},(_,j)=>({kind:"pair"+j,section:"B",parts:[row(300+j*2),row(301+j*2)]}))));
  const secondSha256=createHash("sha256").update(secondBytes).digest("hex");
  return {exam,practice,expansion,mixedBytes,mixedSha256,secondBytes,secondSha256};
};
const evaluate=(x,compare=rows=>rows.map(()=>0))=>remedialEligibility(x,compare);
test("remedial sandbox grants are never copied from a single-item catalog; overlap checked at family, case and visible-stem levels",()=>{
  const x=build();
  assert.deepEqual(evaluate(x).stats,{assessed:35,conflict:0,repeatedFamily:0,unverified:10,qualified:25});
  const r=x.expansion.items;
  r[0].kind=x.exam.items[0].kind;r[1].kind="alternate";r[2].case_fingerprint="f234";r[3].stem="fixture　stem 　234";
  r[4].kind=r[5].kind;r[6].gates_passed=false;
  const out=evaluate(x);
  assert.deepEqual(out.stats,{assessed:35,conflict:4,repeatedFamily:2,unverified:11,qualified:18});
  assert(r.slice(0,7).every(i=>!out.selected.has(i.id)));
});
test("incomplete, stale or unpinned exam/weakness input is held",()=>{
  const a=build();assert.throws(()=>evaluate({...a,mixedSha256:"f".repeat(64)}));
  a.exam.items[0].parts[0].stem="different";assert.throws(()=>evaluate(a));
  const b=build();b.expansion.items.pop();assert.throws(()=>evaluate(b));
});

test("physical aliases do not open weakness grants merely because a renamed family has another target",()=>{
  const x=build(), alt=JSON.parse(x.mixedBytes);alt.items[17].kind="shunt_regulator_load_transition";
  x.mixedBytes=Buffer.from(JSON.stringify(alt));x.mixedSha256=createHash("sha256").update(x.mixedBytes).digest("hex");
  x.expansion.items[0].kind="zener";
  assert(!evaluate(x).selected.has(x.expansion.items[0].id));
});

test("second-form comparisons reject stale bytes, a matching family, or boundary similarity; missing evidence never qualifies",()=>{
  const x=build(),r=x.expansion.items;
  assert.throws(()=>evaluate({...x,secondSha256:"f".repeat(64)}));
  r[0].kind="pair1";delete r[2].steps;
  const y=evaluate(x,rows=>rows.map((_,i)=>i===11?92:0));
  assert.equal(y.stats.qualified,22);assert.equal(y.stats.conflict,2);assert.equal(y.stats.unverified,11);
});

import {extendRemedial} from "./v25-weakness-eligibility-local.mjs";
const pin=x=>{const bytes=Buffer.from(JSON.stringify(x));return {bytes,pin:createHash("sha256").update(bytes).digest("hex")};};
const eBundle=()=>{
 const x=build(),base=evaluate(x);
 const mk=j=>({id:"rem"+j,kind:"new-local"+j,domain:j<3?"ac":"electronics",case_fingerprint:"rx"+j,stem:"local-test"+j,
   presentation:"learner",status:"candidate",gates_passed:true,steps:["one"],choices:Array.from({length:5},(_,n)=>({text:"test"+n})),answer_index:0,svg:"figure"+j});
 const items=Array.from({length:6},(_,j)=>mk(j));
 const pack={presentation:"learner",scope:"local_only_no_registration",schema:"isolated-remedial-extension/1",subject:"theory",items,
   evidence:items.map(r=>({id:r.id,corpus:30,blindUnique:true,pairwiseSeparated:true})),
   compilation:{status:"PASS",sets:{ac:items.slice(0,3).map(r=>r.id),electronics:items.slice(3).map(r=>r.id)}}};
 const secondA=pin(Array.from({length:14},(_,i)=>({number:i+1,kind:"se"+i,section:"A",parts:[{kind:"se"+i,id:"a"+i,case_fingerprint:"af"+i,stem:"A sample "+i}]})));
 const learnerPacket=pin(items.map(r=>({stem:r.stem,figure:r.svg,options:r.choices.map(c=>c.text)})));
 const independent=pin({independent_run_no_answer_access:true,learner_sha256:learnerPacket.pin,choice_ordinal_1based:items.map(()=>1)});
 return {...x,base,secondA,learnerPacket,independent,additional:pin(pack)};
};
const ext=x=>extendRemedial(x,rows=>rows.map(()=>0));
test("a separate remedial-only local input is independently bound to its visible projection and to a complete fourteen-position comparator",()=>{
 const x=eBundle(),v=ext(x);assert.equal(v.stats.qualified,31);assert.equal(v.stats.remedialAdded,6);
 const A=JSON.parse(x.secondA.bytes);A.pop();assert.throws(()=>ext({...x,secondA:pin(A)}));
 assert.throws(()=>ext({...x,independent:pin({...JSON.parse(x.independent.bytes),choice_ordinal_1based:[5,1,1,1,1,1]})}));
 assert.throws(()=>ext({...x,learnerPacket:pin([])}));
 const d=JSON.parse(x.additional.bytes);d.evidence[0].corpus=92;assert.throws(()=>ext({...x,additional:pin(d)}));
});
test("second A conflicts remove legacy remedial selection; any new cross-purpose family conflict holds the extension",()=>{
 const x=eBundle(),A=JSON.parse(x.secondA.bytes);A[0].kind=x.expansion.items[0].kind;
 const a=ext({...x,secondA:pin(A)});assert.equal(a.stats.secondAConflict,1);assert.equal(a.stats.qualified,30);
 const d=JSON.parse(x.additional.bytes);d.items[2].kind=A[2].kind;assert.throws(()=>ext({...x,additional:pin(d)}));
 d.items[2].kind=d.items[3].kind;assert.throws(()=>ext({...x,additional:pin(d)}));
});
