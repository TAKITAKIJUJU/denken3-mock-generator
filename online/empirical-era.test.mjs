import assert from "node:assert/strict";
import test from "node:test";
import {readFile} from "node:fs/promises";
import {empiricalPlanPin,permitted,fingerprint} from "./contracts.mjs";
import {readyPlans,createInstant} from "./personal-generation.mjs";
import {comparablePapers} from "./empirical-runtime.mjs";
import {measureProfile} from "./empirical-d.mjs";

const hash=i=>String(i).repeat(64), seconds=Math.floor(Date.now()/1000);
const catalog={schema:2,personal:{purpose:"denken3-owner-only-v1"}};
const pin=hash(1),subject="power";
const previous={manifest:hash(2),admission:hash(3),until:seconds+200};
const next={manifest:hash(4),admission:hash(5),until:seconds+300};
const shape=JSON.parse(await readFile(new URL("./completion-shapes.json",import.meta.url),"utf8"))[subject];
const auth={ok:true,mode:"owner-personal",empirical:{[subject]:{...next,catalog:pin,resumeOnly:[previous]}}};
const request={mode:"D",subject,variant:"empirical",request:"test-rollover-request-9876"};
const reference=async({manifest,admission,until})=>({
  edition:{mode:"D",rules:shape},authorization:"owner-personal",catalog:pin,choices:[],
  generated:{kind:"empirical",catalog:pin,id:"a".repeat(36),digest:hash(6),empirical:{manifest,admission},
    signature:await fingerprint({mode:"D",subject,variant:"empirical",release:{manifest,admission,until,catalog:pin}})}
});
test("only explicitly retained, unexpired, exact review pairs can resume",async()=>{
  const p=await reference(previous),q=await reference(next);
  assert(permitted(catalog,p,auth));assert(permitted(catalog,q,auth));
  assert.deepEqual(empiricalPlanPin(auth,p),{...previous,catalog:pin});
  for(const mutate of [
    x=>x.empirical.power.resumeOnly=[],
    x=>x.empirical.power.resumeOnly[0].until=seconds-1,
    x=>x.empirical.power.until=seconds-1,
    x=>x.empirical.power.catalog=hash(8),
    x=>x.empirical.power.resumeOnly[0].catalog=hash(9),
    x=>x.empirical={law:x.empirical.power},
    x=>x.ok=false,
    x=>x.mode="signed"
  ]){
    const a=structuredClone(auth);mutate(a);assert.equal(permitted(catalog,p,a),false);
  }
  for(const mutate of [
    x=>x.generated.empirical.manifest=next.manifest,
    x=>x.generated.empirical.admission=next.admission,
    x=>x.generated.catalog=hash(9),
    x=>x.edition.rules.profile.subject="theory",
    x=>x.edition.mode="F",
    x=>x.generated.kind="ordinary",
    x=>x.generated.empirical=null,
  ]){
    const copy=structuredClone(p);mutate(copy);assert.equal(permitted(catalog,copy,auth),false);
  }
  assert(!permitted({...catalog,personal:{purpose:"denken3-guest-reference-v1"}},p,auth));
});
test("prior unstarted plan and nonce stay available without permitting pin substitution",async()=>{
  const record={id:"old",frozen:JSON.stringify(await reference(previous)),started:0,state:"active",unstarted_until:seconds+100};
  const db={prepare:()=>({bind:()=>({all:async()=>({results:[record]}),first:async()=>record})})};
  const submit=(doc=request,gate=auth)=>createInstant(db,catalog,pin,"one",doc,gate);
  assert.equal((await submit()).planId,record.id);
  assert.equal((await readyPlans(db,"one",auth))[0].planId,record.id);
  const now=structuredClone(auth);now.empirical.power.resumeOnly=[];
  assert.deepEqual(await readyPlans(db,"one",now),[]);
  await assert.rejects(submit(request,now));
  await assert.rejects(submit({...request,manifest:previous.manifest}));
  await assert.rejects(submit({...request,mode:"C"}));
  const corrupt=JSON.parse(record.frozen);corrupt.generated.signature=hash(7);
  record.frozen=JSON.stringify(corrupt);
  await assert.rejects(submit());
});
function observation(day){
  const pdf="https://www.shiken.or.jp/chief/upload/"+day.replaceAll("-","")+"_ch_third";
  return {id:"syntax-test-"+day,subject,state:"verified",sittingDay:day,paper:pdf+"_q02.pdf",answers:pdf+"_a01.pdf",
    comparison:"fixture only",basis:"published-written",seconds:shape.profile.minutes*60,evidence:hash(1),
    slots:shape.slots.map(s=>({...s,category:"R0",originRef:"fixture-"+s.number,originDay:"1996-01-01",
        confirmed:true,secondary:[],topic:"test",skill:"skill",demand:"calculation",evidence:hash(9)}))};
}
test("old PBT may support research, never uniformly pooled with current published papers or CBT",()=>{
  const old=observation("2022-08-21"),current=observation("2023-08-20");
  assert(measureProfile(old,shape));assert(comparablePapers([current],shape));
  assert(!comparablePapers([current,old],shape));
  assert(!comparablePapers([current,{...current,id:"extra"}],shape));
  assert(!comparablePapers([{...current,basis:"CBT"}],shape));
  assert(!comparablePapers([observation("2999-09-09")],shape));
  assert(!comparablePapers([],shape));
});
