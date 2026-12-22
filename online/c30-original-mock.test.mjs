import {randomUUID} from "node:crypto";
import {privateRuntime} from "./personal-test-runtime.mjs";
import {readFile} from "node:fs/promises";
import assert from "node:assert/strict";
import test from "node:test";
import {buildEmpirical,originalMockReleases} from "./empirical-runtime.mjs";
import {profileKey} from "./empirical-d.mjs";
import {canonicalBytes,fingerprint,versions,empiricalPlanPin} from "./contracts.mjs";

const rules=JSON.parse(await readFile(new URL("./theory-shape.json",import.meta.url)));
const hash=n=>String(n).padStart(64,"0");
const purpose="denken3-original-mock-owner-v1",subject="theory";
const owner={schema:2,personal:{purpose:"denken3-owner-only-v1"},members:{},pools:[],enemies:[],retained:[],courses:[{mode:"D",rules}]};
const catalog=await fingerprint(owner);
async function setup({proofPatch={},itemPatch={},admissionPatch={},profilePatch={}}={}){
  // Fabricated contract fixtures only; the URL shape is not source evidence.
  const bytes=new Map();
  async function put(x){const k=await fingerprint(x);bytes.set("cbt/v1/"+k,canonicalBytes(x));return k;}
  const paper="https://www.shiken.or.jp/chief/upload/20250831_ch_third_";
  const until=Math.floor(Date.now()/1000)+3600;
  const profiles=[{subject,id:"fixture-only",sittingDay:"2025-08-31",state:"verified",seconds:rules.profile.minutes*60,
    paper:paper+"q01.pdf",answers:paper+"a01.pdf",basis:"published-written",comparison:"synthetic",evidence:hash(301),
    slots:rules.slots.map((s,i)=>({...s,topic:"synthetic-"+i,skill:"skill-"+i,secondary:[],demand:"knowledge",
      evidence:hash(401+i),category:"R0",originRef:"reference-"+i,originDay:"2019-01-01",confirmed:true})),...profilePatch}];
  const candidates=[],proofs=[];
  for(const [i,s] of profiles[0].slots.entries()){
    const id="fixture-only-"+i,meta={id,family:id,topic:s.topic,secondary:[],origin:{kind:"original"},revision:1,legal:false,day:null,demand:{level:"standard",stages:1,skills:[s.skill]}};
    const row={number:s.number,stem:"synthetic fixture "+i,figure:"",solution_figure:"",
      parts:s.points.map((n,j)=>({number:s.section==="A"?"":j?"(b)":"(a)",prompt:"test only",columns:[],points:n,
        correct:1+(i+j)%5,choices:Array.from({length:5},(_,q)=>({id:String(q+1),text:String(q+1),math:"",cells:[]})),lines:["test"],rationales:Array(5).fill("fixture rationale"),formula:""}))};
    const c={id,family:id,subject,topic:s.topic,secondary:[],skill:s.skill,demand:s.demand,targetNumber:s.number,
      number:s.number,points:s.points,section:s.section,group:s.group,category:"N",origin:"original",legalAsOf:null,
      profileIds:[profiles[0].id],digest:await put({row,meta}),...(i===0?itemPatch:{})};
    candidates.push(c);
    proofs.push({...c,signature:profileKey(c),primaryVerified:true,keyVerified:true,ownerRights:true,displayVerified:true,
      explanationVerified:true,similarityVerified:true,reviewer:"fixture-blind-verifier",producer:"fixture-author",
      originalEvidence:hash(911),specialistEvidence:hash(912),rightsEvidence:hash(914),difficultyEvidence:hash(915),
      use:"original-mock",versions:await versions(row,rules),...(i===0?proofPatch:{})});
  }
  const base={purpose,catalog,subject,rules:await fingerprint(rules)};
  const manifest=await put({...base,profiles,candidates});
  const admission=await put({...base,manifest,until,scope:"owner-only",independent:true,profileEvidence:hash(102),
    assemblyEvidence:hash(103),use:"original-mock",difficulty:"independently-calibrated",difficultyEvidence:hash(104),proofs,...admissionPatch});
  const releases=originalMockReleases(owner,catalog,JSON.stringify({schema:purpose,catalog,releases:{theory:{manifest,admission,until}}}));
  const release=releases.theory;
  return {release,bytes,bucket:{get:async k=>{const b=bytes.get(k);return b?{size:b.length,arrayBuffer:async()=>b}:null;}},subject,rules,seed:42,
    label:"synthetic",originalMock:true};
}
test("original-only synthetic release retains Theory optional B and exact scoring paths",async()=>{
  const input=await setup(), p=await buildEmpirical(input);
  assert.equal(p.maximum,100);
  assert.equal(p.choices.length,2);
  assert.equal(p.rows.length,rules.slots.length);
  assert.equal(p.empirical.originalMock,true);
  assert(p.empirical.ancestors.every(x=>x===null));
  assert.deepEqual(p.rows.map(r=>r.meta.origin.kind),rules.slots.map(()=>"original"));
  const plan={edition:{rules,mode:"D"},catalog,authorization:"owner-personal",generated:{catalog,kind:"empirical",empirical:p.empirical}};
  assert(empiricalPlanPin({ok:true,mode:"owner-personal",originalMock:{theory:input.release}},plan));
  assert.equal(empiricalPlanPin({ok:true,mode:"owner-personal",empirical:{theory:input.release}},plan),null);
});
test("separate purpose, calibration and usable independent review are mandatory",async()=>{
  for(const input of [
    {...await setup(),originalMock:false},
    await setup({itemPatch:{originRef:"invented ancestor"}}),
    await setup({admissionPatch:{difficulty:"uncalibrated"}}),
    await setup({proofPatch:{use:"practice"}}),
    await setup({proofPatch:{reviewer:"fixture-author"}}),
    await setup({profilePatch:{paper:"https://example.invalid"}})
  ])await assert.rejects(buildEmpirical(input),/HOLD/);
  assert.deepEqual(originalMockReleases({personal:{purpose:"guest"}},catalog,"{}"),{});
});

test("formal B local API starts and scores an original-only mock without exposing keys",async t=>{
  const {release,bytes}=await setup();
  const objects=new Map([...bytes].map(([k,v])=>[k.slice(7),v]));
  objects.set(catalog,canonicalBytes(owner));
  const app=await privateRuntime({pin:catalog,objects,formalModes:true,
    originalMock:JSON.stringify({schema:purpose,catalog,releases:{theory:release}})});
  t.after(()=>app.close());
  const extra={"X-CBT-Mode-Version":"2"};
  const api=async(path,doc)=>{
    const r=await app.request("/api/"+path,doc,{extra});
    const x=await r.json();assert.equal(r.status,200,JSON.stringify(x));return x;
  };
  const p=await api("instant",{mode:"B",variant:"original-mock-v1",subject:"theory",request:randomUUID()});
  assert(p.planId,JSON.stringify(p));
  const offers=await api("courses");
  assert(offers.ready.some(x=>x.planId===p.planId));
  assert.deepEqual(offers.instant.filter(x=>x.B&&x.originalMock===true).map(x=>x.subject),["theory"]);
  assert(offers.instant.filter(x=>x.subject!=="theory").every(x=>x.B===false&&!x.originalMock));
  const start=await api("start",{planId:p.planId,request:randomUUID()});
  assert(start.id);
  assert(!/"(?:correct|rationales)":/.test(JSON.stringify(start)));
  const scored=await api("submit",{id:start.id,answers:{},flags:[],selected:start.view.questions.find(q=>q.optional).number,write_version:start.write_version});
  assert.equal(scored.result.maximum,100);
  assert(Object.values(scored.review).length>0);
});


// All cases below use fabricated content and local Miniflare buckets. Nothing
// is written to a deployed worker, real owner, live binding, or real candidate.
test("production-shaped new B forwarding requires operator opt-in and stable owner history",async()=>{
  const {release,bytes}=await setup();
  const objects=new Map([...bytes].map(([k,v])=>[k.slice(7),v]));
  objects.set(catalog,canonicalBytes(owner));
  const originalMock=JSON.stringify({schema:purpose,catalog,releases:{theory:release}});
  for(const cfg of [
    {enabled:false}, {enabled:true,localFlag:true}, {enabled:true,wrongHistory:true},
    {enabled:true,unauthenticated:true}, {enabled:true,malformed:true}, {enabled:true}
  ]){
    const app=await privateRuntime({pin:catalog,objects,formalModes:true,ownerProductionFixture:cfg,
      originalMock:cfg.malformed ? "not-an-admission-envelope" : originalMock});
    try{
      const cookie=cfg.unauthenticated?"":cfg.wrongHistory?
        "__Host-cbt_private="+app.sessionToken+"; __Host-cbt_session="+"a".repeat(64):undefined;
      const opts={extra:{"X-CBT-Mode-Version":"2"},cookie};
      const courses=await app.request("/api/courses",undefined,opts);
      if(cfg.unauthenticated){assert.equal(courses.status,404);continue;}
      assert.equal(courses.status,200);
      const data=await courses.json();
      const open=cfg.enabled&&!cfg.localFlag&&!cfg.wrongHistory&&!cfg.malformed;
      assert.equal(data.instant.some(x=>x.subject==="theory"&&x.B===true&&x.originalMock===true),open);
      const r=await app.request("/api/instant",{mode:"B",variant:"original-mock-v1",subject:"theory",request:randomUUID()},opts);
      assert.equal(r.status,200);
      const result=await r.json();
      assert.equal(Boolean(result.planId),open);
      if(!open)assert.equal(result.stage,"insufficient");
    }finally{await app.close();}
  }
});
