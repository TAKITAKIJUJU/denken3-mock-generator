// Synthetic protocol fixtures only, not authored study material.
import {test} from "node:test";
import assert from "node:assert/strict";
import {randomUUID} from "node:crypto";
import {fingerprint} from "./contracts.mjs";
import {privateRuntime} from "./personal-test-runtime.mjs";
import {registerStudy} from "./personal-study.mjs";

const subject="law",topic="law:法令系",day="2026-04-01";
async function sample(i,uses){
  const row={number:String(i),stem:"合成画面テスト "+i,figure:"",solution_figure:"",
    parts:[{number:"",prompt:"合成表示",columns:[],choices:["あ","い","う","え","お"].map((text,k)=>({id:"x"+k,text,math:"",cells:[]})),
      points:6,correct:1,lines:["テスト用"],rationales:Array(5).fill("合成検証"),formula:"",
      teaching:{basis:"テストの参照表示",referenceDay:day,afterIdea:true,mathml:[]}}]};
  const producer={route:"blueprint",implementationSha:await fingerprint("producer"),
    assetsSha:await fingerprint([]),familySha:await fingerprint(["family",i])};
  const draft={schema:"original-practice-v1",id:"synthetic-law-"+i,subject,day,skill:"fixture",topic,revision:1,row,producer};
  const common={rights:"private-original",attribution:"合成検証専用",subject,uses,packageSha:await fingerprint(draft)};
  const evidence={...common,schema:"study-verification-v1",reviewer:"independent-verifier",approvalScope:"owner-isolated",
    verifierSha:await fingerprint("verifier"),producerSha:producer.implementationSha,provenanceSha:await fingerprint(producer),
    visibleSha:await fingerprint({subject,day,stem:row.stem,figure:row.figure,parts:row.parts.map(({number,prompt,columns,choices,points})=>({number,prompt,columns,choices,points}))}),
    assetRights:"合成試験用の自作文字のみ",display:true,explanation:true,
    options:row.parts[0].choices.map(({id},k)=>({id,matchesKey:k===0,reason:"合成判定"})),
    law:{targetDay:day,primary:[{sha:await fingerprint("fixture"),article:"TEST",effective:day}],applicability:"テスト",transitions:"テスト",exceptions:"テスト",basisSha:await fingerprint(row.parts[0].teaching.basis)}};
  return {evidence,draft,approval:{...common,version:3,policy:"personal_study_approved",scope:"owner-isolated",state:"active",
    reviewed:"2026-12-15",difficulty:"uncalibrated",practiceApproved:true,evidenceSha:await fingerprint(evidence)}};
}
async function compile(values,include=true){
  const sets=[],bank=values.map(({draft,approval})=>({draft,approval}));
  const evidence=include?values.map(v=>v.evidence):[];
  return registerStudy({sets,bank,evidence,setsPin:await fingerprint(sets),bankPin:await fingerprint(bank),evidencePin:include?await fingerprint(evidence):undefined});
}
test("C30 original E/F grants require independent projection, item, rights and law proof",async()=>{
  const entries=await Promise.all([sample(1,["E"]),sample(2,["F"]),sample(3,["E","F"])]);
  const reg=await compile(entries);
  assert.deepEqual(reg.counts,{sets:0,bank:3,E:2,F:2});
  const rel=JSON.parse(new TextDecoder().decode(reg.objects.get(reg.pin))).personal.study.releases.law;
  for(const g of rel.practice){
    const packet=JSON.parse(new TextDecoder().decode(reg.objects.get(g.digest)));
    assert.equal(g.originRef,null);
    assert.deepEqual(packet.meta.origin,{kind:"original"});
    assert.equal(g.legalAsOf,day);
  }
  assert.equal((await compile(entries,false)).counts.bank,0);
  for(const f of [v=>{v.draft.occurrence="fake";},v=>{v.evidence.producerSha=v.evidence.verifierSha;},
    v=>{v.evidence.visibleSha=v.evidence.provenanceSha;},v=>{v.evidence.law.primary=[];},
    v=>{v.evidence.assetRights="";},v=>{v.evidence.options[1].matchesKey=true;},
    v=>{v.approval.uses=["D"];},v=>{v.approval.rights="official-written-educational";}]){
    const v=structuredClone(entries[0]);f(v);
    v.evidence.packageSha=v.approval.packageSha=await fingerprint(v.draft);
    v.approval.evidenceSha=await fingerprint(v.evidence);
    assert.equal((await compile([v])).counts.bank,0);
  }
});
test("C30 original synthetic E: isolated load, freeze, save, grade, review and no prerequisite F",async t=>{
  const app=await privateRuntime({...await compile([await sample(1,["E"]),await sample(2,["F"])]),formalModes:true});t.after(()=>app.close());
  const api=async(path,doc)=>{const r=await app.request("/api/"+path,doc,{extra:{"X-CBT-Mode-Version":"2"}});assert.equal(r.status,200,path+" "+(r.status===200?"":await r.text()));return r.json();};
  const params={subject,topic,variant:"bank-practice",request:randomUUID()};
  const plan=await api("instant",{...params,mode:"C"});
  assert.equal(plan.maximum,6);assert.match(plan.note,/完全オリジナル/);
  const hidden=await app.request("/api/instant",{...params,mode:"C"},{cookie:"",extra:{"X-CBT-Mode-Version":"2"}});
  assert.notEqual(hidden.status,200);
  const start=await api("start",{planId:plan.planId,request:randomUUID()});
  assert(!/"(correct|rationales|basis|provenanceSha)":/.test(JSON.stringify(start)));
  const slot=start.view.questions[0].parts[0].slot;
  const edit={id:start.id,answers:{[slot]:"1"},flags:[],selected:null,write_version:start.write_version};
  edit.write_version=(await api("save",edit)).write_version;
  assert.deepEqual((await api("session",{id:start.id})).answers,edit.answers);
  const result=await api("submit",edit);
  assert.equal(result.result.maximum,6);
  assert(Object.values(result.review).some(r=>r.teaching?.referenceDay===day));
  const unavailable=await api("instant",{...params,request:randomUUID(),mode:"D",topic:undefined,count:3});
  assert.equal(unavailable.planId,null);
});
test("C30 original synthetic F: real weak classification, per-use supply and set shortage",async t=>{
  const app=await privateRuntime({...await compile([await sample(1,["E"]),await sample(2,["F"]),await sample(3,["E","F"]),await sample(4,["F"])]),formalModes:true});
  t.after(()=>app.close());
  const api=async(path,doc)=>{const r=await app.request("/api/"+path,doc,{extra:{"X-CBT-Mode-Version":"2"}});assert.equal(r.status,200,path+" "+(r.status===200?"":await r.text()));return r.json();};
  const generate=(mode,more={})=>api("instant",{subject,...(mode==="C"?{topic}:{}),mode,variant:"bank-practice",request:randomUUID(),...more});
  const attempt=async p=>{
    assert(p.planId);
    const start=await api("start",{planId:p.planId,request:randomUUID()});
    return api("submit",{id:start.id,answers:{},flags:[],selected:null,write_version:start.write_version});
  };
  for(let i=0;i<10;i++)assert.equal((await attempt(await generate("C"))).result.maximum,6);
  assert.equal((await generate("D",{count:4})).reasonCode,"supply_insufficient");
  const ready=await generate("D",{count:3});
  assert.equal(ready.stage,"ready");
  assert.equal((await attempt(ready)).result.maximum,18);
  const report=await api("analysis?subject=law&mode=D",null);
  assert.equal(report.totals.gradedParts,3);
});
