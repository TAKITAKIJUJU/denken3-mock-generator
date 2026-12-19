import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import test from "node:test";
import {checkSecondForm} from "./v25-second-form-fixture-gate.mjs";

function fixture(subject){
  const theory=subject==="theory", size=theory?18:17;
  const make=(prefix)=>({subject,mode:"original",presentation:"learner",max_points:100,duration_minutes:90,items:
    Array.from({length:size},(_,n)=>({
      id:prefix+n,kind:prefix+"family"+n,section:n<14?"A":"B",number:n+1,choice_group:theory&&n>=16?"B":null,
      parts:Array.from({length:n<14?1:2},(_,j)=>({id:prefix+"field"+n+"-"+j,case_fingerprint:prefix+"case"+n+"-"+j,
        stem:prefix+"synthetic fixture "+n+"-"+j,points:5,status:"candidate",gates_passed:true})),
    }))});
  return {first:make("old"),second:make("fresh"),p:{schema:"local-original-pair-rehearsal/1",pairState:"FEASIBLE",subject,
    productionEligible:false,sharedFamilies:0,secondNewA:theory?14:13,admittedArchiveA:theory?0:1}};
}
function pin({first,second,p}){
  const encoded=v=>Buffer.from(JSON.stringify(v));
  const hash=b=>createHash("sha256").update(b).digest("hex");
  const firstBytes=encoded(first),secondBytes=encoded(second);
  const firstPin=hash(firstBytes),secondPin=hash(secondBytes);
  const proofBytes=encoded({firstPinned:firstPin,secondPinned:secondPin,fixedFirstKeys:first.items.map(g=>g.id),
    secondKeys:second.items.map(g=>g.id),...p});
  return {firstBytes,secondBytes,proofBytes,firstPin,secondPin,proofPin:hash(proofBytes)};
}
test("offline final pair admits only complete fixed-first candidates for both modes",()=>{
  for(const subject of ["theory","power"]){
    const r=checkSecondForm(pin(fixture(subject)));
    assert.equal(r.borrowedFirst,0);assert.equal(r.newA,subject==="theory"?14:13);assert.equal(r.scope,"LOCAL_ONLY");
  }
});
test("offline final pair denies stale packing, false feasibility and missing slots",()=>{
  const f=fixture("theory"),orig=pin(f);
  f.second.items.pop();
  assert.throws(()=>checkSecondForm(pin(f)),/incomplete/);
  assert.throws(()=>checkSecondForm({...orig,secondBytes:pin(f).secondBytes}),/byte pin/);
  const g=fixture("power");g.p.pairState="UNKNOWN";assert.throws(()=>checkSecondForm(pin(g)),/feasibility/);
  const h=fixture("power");h.p.fixedFirstKeys=Array(17).fill("changed");assert.throws(()=>checkSecondForm(pin(h)),/witness/);
});
test("offline final pair denies first-form borrowing despite relabeling",()=>{
  for(const field of ["kind","case_fingerprint","stem"]){
    const f=fixture("theory");
    if(field==="kind") f.second.items[2].kind=f.first.items[0].kind;
    else f.second.items[2].parts[0][field]=f.first.items[0].parts[0][field];
    assert.throws(()=>checkSecondForm(pin(f)),/borrowed first-form/);
  }
});
