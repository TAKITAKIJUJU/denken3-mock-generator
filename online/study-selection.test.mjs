import {test} from "node:test";
import assert from "node:assert/strict";
import {studyWeights} from "./study-selection.mjs";
import {pickSingle} from "./personal-generation.mjs";

function sample(correct,family="line",occurrence="one"){
  return {approval:{family,difficulty:"uncalibrated"},
    draft:{subject:"test",topic:"topic",skill:"skill",occurrence,change:"numeric",
      row:{parts:[{points:5,correct}]}}};
}

test("practice bias tie-break preserves equal strata and cannot alter any reviewed item",()=>{
  const bank=[...Array.from({length:14},()=>sample(3)),sample(4),sample(5)];
  const controls=[sample(1,"dc"),sample(2,"ac"),sample(4,"line","two"),
    sample(1),sample(2),sample(1),sample(1),sample(5)];
  controls[3].draft.change="condition";
  controls[4].approval.difficulty="calibrated";
  controls[5].draft.skill="other";
  controls[6].draft.topic="unrelated";
  controls[7].draft.row.parts[0].points=7;
  const combined=[...bank,...controls];
  const prior=structuredClone(combined),weights=studyWeights(combined);
  assert.deepEqual(combined,prior);
  assert.deepEqual(weights.slice(0,bank.length),studyWeights(bank));
  assert.deepEqual(weights.slice(bank.length),controls.map(()=>64));
  assert.equal(weights.reduce((a,b)=>a+b),combined.length*64);
  assert.ok(weights.every(w=>Number.isInteger(w)&&w>=32&&w<=128));
  assert.ok(weights[14]>weights[0]&&weights.slice(0,14).reduce((a,b)=>a+b)<14*64);
  assert.throws(()=>studyWeights([sample(0)]));
  assert.throws(()=>studyWeights([sample(6)]));
  assert.throws(()=>studyWeights([sample(true)]));
});

test("single practice weighted draw covers every ticket and never reinstates excluded grants",()=>{
  const bank=[1,2,3,3,3,3,3,4,5,5].map(k=>sample(k,"ac"));
  const all=bank.map((_,i)=>({digest:"ref"+i}));
  const weights=studyWeights(bank),table=Object.fromEntries(all.map((g,i)=>[g.digest,weights[i]]));
  const supply=all.slice(1);
  const seen=Object.fromEntries(supply.map(g=>[g.digest,0]));
  for(let seed=0;seed<weights.slice(1).reduce((a,b)=>a+b);seed++){
    const g=pickSingle(supply,seed,table);
    assert.ok(supply.includes(g));assert.equal(pickSingle(supply,seed,table),g);
    assert.deepEqual(Object.keys(g),["digest"]);
    seen[g.digest]++;
  }
  assert.deepEqual(Object.values(seen),weights.slice(1));
  for(let seed=0;seed<all.length;seed++){
    assert.equal(pickSingle(all,seed),all[seed]);
    assert.equal(pickSingle(all,seed,{ref0:0,ref1:-1,ref2:1000}),all[seed]);
  }
});
