// Disposable local Worker+DB. These are synthetic contract fixtures, never questions for registration.
import {test} from "node:test";
import assert from "node:assert/strict";
import {randomUUID} from "node:crypto";
import {setupLocalB} from "./v25-formal-b-local.mjs";
import {fingerprint} from "./contracts.mjs";
import {originalRows} from "./v25-original-row-input.mjs";

function sample(subject){
  const theory=subject==="theory",law=subject==="law",n=theory?18:law?13:17,a=law?10:14;
  return {subject,mode:"original",presentation:"learner",approval:"isolated_only",
    schema:theory?"v25-theory-elective-exam/1":"v25-sector-set/1",max_points:100,duration_minutes:law?65:90,
    ...(theory?{selection:{group:"B",offered:[17,18],select:1}}:{}),law_date:law?"2026-04-01":null,
    items:Array.from({length:n},(_,k)=>{
      const b=k>=a,p=b?(law?k===12?[7,7]:[6,7]:[5,5]):[law?6:5],stem="合成表示試験 "+(k+1)+"。";
      return {section:b?"B":"A",number:k+1,domain:"synthetic",id:"fixture-"+k,kind:"fixture-family-"+k,
        ...(theory?{choice_group:k>=16?"B":null}:{}),shared_stem:b?stem:null,
        parts:p.map((points,j)=>({status:"candidate",gates_passed:true,points,
          stem:b?stem+" 小問 "+(j+1)+"。":stem,choices:[1,2,3,4,5].map(t=>({id:"opt"+t,text:String(t)+" Ω"})),
          answer_id:"opt1",answer_index:0,steps:["合成の検査表示。"],distractor_reasons:Object.fromEntries([2,3,4,5].map(t=>["opt"+t,"試験表示。"]))}))};
    })};
}
const headers={"X-CBT-Mode-Version":"2"};
const api=async (a,path,doc)=>{const r=await a.request("/api/"+path,doc,{extra:headers});return [r.status,await r.json()];};
const start=async a=>{const [ps,p]=await api(a,"instant",{subject:a.subject,mode:"B",variant:"original-mock-v1",request:randomUUID()});
  assert.equal(ps,200);assert.equal(p.stage,"ready");const [ss,st]=await api(a,"start",{planId:p.planId,request:randomUUID()});
  assert.equal(ss,200);assert.equal(st.mode,"B");assert(!st.historicalMode);assert(!/"(?:correct|rationales|lines|answer_id)"\s*:/.test(JSON.stringify(st)));
  return st;};
const edit=(st,answers={},selected=null)=>({id:st.id,answers,flags:[],selected,write_version:st.write_version});
test("B row conversion rejects partial official offer, stale law date, wrong choice-group and ungated inputs",async()=>{
  const a=sample("theory");a.items.pop();await assert.rejects(originalRows(a));const b=sample("law");b.law_date="2025-04-01";await assert.rejects(originalRows(b));
  const c=sample("theory");c.items[17].choice_group=null;await assert.rejects(originalRows(c));const d=sample("power");d.items[1].parts[0].gates_passed=false;await assert.rejects(originalRows(d));
});
test("unadmitted N candidates agree with the packet skill, day and native original-mock contract",async()=>{
  const {candidates,packets,rules}=await originalRows(sample("law"));
  const pin=await fingerprint(rules);
  assert.deepEqual((await originalRows(sample("law"),{courseRules:rules,expectedRulesSha:pin})).candidates,candidates);
  const other=structuredClone(rules);other.profile.legal_reference_day="2025-04-01";
  await assert.rejects(originalRows(sample("law"),{courseRules:other,expectedRulesSha:pin}),/HOLD_RULES_PIN/);
  await assert.rejects(originalRows(sample("law"),{courseRules:other,expectedRulesSha:await fingerprint(other)}),/HOLD_RULES_CONTRACT/);
  for(const ref of candidates){
    const {row,meta}=JSON.parse(new TextDecoder().decode(packets.get(ref.digest)));
    assert.equal(meta.day,ref.legalAsOf);assert(meta.demand.skills.includes(ref.skill));assert(meta.demand.stages>=1);
    assert.equal(meta.family,ref.family);assert.deepEqual(row.parts.map(p=>p.points),ref.points);
    assert.equal(ref.category,"N");assert(!("difficultyEvidence" in ref)&&!("ownerRights" in ref));
  }
});
test("native B refuses the rehearsal release, even for owner: no candidate promoted by the test harness",async t=>{
  const a=await setupLocalB(sample("power"),{allowFixture:false});t.after(()=>a.close());
  const [s,o]=await api(a,"courses");assert.equal(s,200);assert(!o.instant.some(x=>x.B||x.originalMock));
  const [p,r]=await api(a,"instant",{subject:"power",mode:"B",variant:"original-mock-v1",request:randomUUID()});assert.equal(p,200);assert.equal(r.planId,null);
});
test("native B wire enforces two distinct Theory choices, changed saves, null rejection, and timeout without an implied branch",async t=>{
  const a=await setupLocalB(sample("theory"));t.after(()=>a.close());
  const st=await start(a);assert.deepEqual(st.view.questions.filter(q=>q.optional).map(q=>q.number),["17","18"]);
  // The isolated input does not change guest/owner authentication or legacy-mode retirement.
  const guest=await a.request("/api/instant",{subject:"theory",mode:"B",variant:"original-mock-v1",request:randomUUID()},{extra:headers,cookie:""});assert.notEqual(guest.status,200);
  assert.equal((await api(a,"submit",edit(st)))[0],409);
  for(const sel of [["17","18"],"19",null,"18"])
    assert.equal((await api(a,"save",edit(st,{"17.1":"1","18.1":"1"},sel)))[0],409);
  const answered=Object.fromEntries(st.view.questions.filter(q=>!q.optional).flatMap(q=>q.parts.map(p=>[p.slot,"1"])));
  const [sc,sv]=await api(a,"save",edit(st,{...answered,"17.1":"1"},"17"));assert.equal(sc,200);
  const [rr,x]=await api(a,"session",{id:st.id});assert.equal(rr,200);assert.equal(x.selected,"17");assert.equal(x.answers["17.1"],"1");
  const switched=edit({...st,write_version:sv.write_version},{...answered,"18.1":"1","18.2":"1"},"18");
  const [ss,sw]=await api(a,"save",switched);assert.equal(ss,200);const [s2,y]=await api(a,"session",{id:st.id});
  assert.equal(s2,200);assert.equal(y.selected,"18");assert.equal(y.answers["17.1"],undefined);
  const [a2,res]=await api(a,"submit",{...switched,write_version:sw.write_version});assert.equal(a2,200);assert.equal(res.result.score,100);assert.equal(res.result.maximum,100);
  assert.equal(Object.keys(res.review).length,20);assert(!res.review["17.1"]&&res.review["18.1"]);
  const noPick=await start(a);assert.equal((await api(a,"save",edit(noPick,answered)))[0],200);
  await a.db.prepare("UPDATE attempts SET deadline=0 WHERE id=?").bind(noPick.id).run();
  const [ex,expired]=await api(a,"session",{id:noPick.id});assert.equal(ex,200);
  assert.deepEqual(expired.result,{score:90,maximum:100,unanswered:0,unselected:2});assert.equal(expired.selected,null);
  assert.equal(Object.keys(expired.review).length,18);
});
for(const [sub,n,seconds] of [["power",17,5400],["law",13,3900]])test("native B fixed score / review: "+sub,async t=>{
  const a=await setupLocalB(sample(sub));t.after(()=>a.close());const st=await start(a);
  assert.equal(st.view.questions.length,n);assert.equal(st.view.seconds,seconds);assert(st.view.questions.every(q=>!q.optional));
  const ans=Object.fromEntries(st.view.questions.flatMap(q=>q.parts.map(p=>[p.slot,"1"])));
  const [rs,r]=await api(a,"submit",edit(st,ans));assert.equal(rs,200);assert.equal(r.result.score,100);assert.equal(r.result.maximum,100);
  assert.equal(Object.keys(r.review).length,sub==="law"?16:20);assert(!r.historicalMode);
});
