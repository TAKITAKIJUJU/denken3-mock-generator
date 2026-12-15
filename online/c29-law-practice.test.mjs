// Entirely synthetic test; all evidence IDs are fixtures, not approvals.
import assert from "node:assert/strict";
import {test} from "node:test";
import {randomUUID} from "node:crypto";
import {fingerprint} from "./contracts.mjs";
import {fixtureSet} from "./c-retake-fixture.mjs";
import {registerStudy} from "./personal-study.mjs";
import {privateRuntime} from "./personal-test-runtime.mjs";

const day="2026-04-01",sitting="law:2023:second",subject="law",topic="law:電気施設管理";
async function sample(){
  const {pkg}=await fixtureSet(3,"c29-synthetic",1);
  const bank=[],evidence=[],sets=[];
  for(const [i,item] of pkg.items.slice(0,4).entries()){
    const draft={...item,subject,sitting,topic,day,revision:1,change:"law",occurrence:await fingerprint(["source",i])};
    const p=draft.row.parts[0],uses=i===3?["E"]:["E","F"];
    p.teaching={...p.teaching,basis:"Synthetic, never applicable as law.",referenceDay:day};
    const common={rights:"official-written-educational",attribution:"合成試験用（電気技術者試験センターの改変教材ではない）",subject,uses,packageSha:await fingerprint(draft)};
    const verifier={...common,schema:"study-verification-v1",reviewer:"independent-verifier",
      verifierSha:await fingerprint("synthetic evaluator"),producerSha:await fingerprint("synthetic author"),
      display:true,explanation:true,approvalScope:"owner-isolated",
      options:p.choices.map((c,k)=>({id:c.id,matchesKey:k===p.correct-1,reason:"Synthetic evidence"})),
      law:{sourceDay:"2023-04-01",targetDay:day,primary:[{sha:await fingerprint("synthetic primary"),article:"TEST",effective:day}],
        applicability:"Synthetic.",transitions:"Synthetic.",exceptions:"Synthetic.",basisSha:await fingerprint(p.teaching.basis)}};
    const approval={...common,version:2,policy:"personal_study_approved",sitting,scope:"owner-isolated",state:"active",
      reviewed:"2026-12-15",difficulty:"uncalibrated",practiceApproved:true,evidenceSha:await fingerprint(verifier)};
    bank.push({draft,approval});evidence.push(verifier);
  }
  return {sets,bank,evidence};
}
async function compile({sets,bank,evidence}){
  return registerStudy({sets,bank,evidence,setsPin:await fingerprint(sets),bankPin:await fingerprint(bank),
    evidencePin:evidence.length?await fingerprint(evidence):undefined});
}
test("Standalone law E/F: separate independent proof, per-use grants, fail closed per item",async()=>{
  const input=await sample(),reg=await compile(input);
  assert.deepEqual(reg.counts,{sets:0,bank:4,E:4,F:3});
  assert.deepEqual(reg.holds,[]);
  for(const mutate of [
    e=>{e.verifierSha=e.producerSha;},e=>{e.law.exceptions="";},e=>{e.law.targetDay="2023-04-01";},
    e=>{e.options[0].matchesKey=!e.options[0].matchesKey;},e=>{e.approvalScope="public";},e=>{e.uses=["D"];}
  ]){
    const bad=structuredClone(input);mutate(bad.evidence[0]);
    bad.bank[0].approval.evidenceSha=await fingerprint(bad.evidence[0]);
    assert.deepEqual((await compile(bad)).counts,{sets:0,bank:3,E:3,F:2});
  }
  const duplicate=structuredClone(input.bank[0]),e=structuredClone(input.evidence[0]);
  duplicate.draft.id+="renamed";duplicate.draft.row.parts[0].choices.reverse();
  duplicate.draft.row.parts[0].correct=6-duplicate.draft.row.parts[0].correct;
  duplicate.approval.packageSha=e.packageSha=await fingerprint(duplicate.draft);
  e.options.reverse();duplicate.approval.evidenceSha=await fingerprint(e);
  input.bank.push(duplicate);input.evidence.push(e);
  assert.deepEqual((await compile(input)).counts,{sets:0,bank:4,E:4,F:3});
});

test("Synthetic law E: authorization, disclosure, six-point grading, save/resume and review",async t=>{
  const reg=await compile(await sample()),app=await privateRuntime(reg);
  t.after(()=>app.close());
  const api=async(path,doc)=>{const r=await app.request("/api/"+path,doc);assert.equal(r.status,200);return r.json();};
  const options=(await api("courses")).instant.find(x=>x.subject===subject);
  assert(options.bankTopics.includes(topic));
  const doc={mode:"E",variant:"bank-practice",subject,topic,request:randomUUID()};
  const denied=await app.request("/api/instant",doc,{cookie:""});
  assert.notEqual(denied.status,200);
  const plan=await api("instant",doc);
  assert.equal(plan.maximum,6);
  const start=await api("start",{planId:plan.planId,request:randomUUID()});
  assert(!/"(correct|rationales|basis|lawReview)":/.test(JSON.stringify(start)));
  const q=start.view.questions[0];
  const edit={id:start.id,answers:{[q.number+"."+q.parts[0].number]:q.parts[0].choices[0].id},flags:[],selected:null,write_version:start.write_version};
  edit.write_version=(await api("save",edit)).write_version;
  assert.equal((await api("session",{id:start.id})).write_version,edit.write_version);
  const result=await api("submit",edit);
  assert.equal(result.result.maximum,6);
  assert(Object.values(result.review).every(r=>r.teaching?.referenceDay===day&&r.teaching.basis));
});

test("C v2 intake adds new annual/term frames and revisions without overwriting the prior packet",async()=>{
  const make=async(i,set,rev,stem)=>{
    const {pkg,receipt}=await fixtureSet(i,set,rev,stem);
    const {sitting,profile:{subject}}=pkg.rules;
    const approval={policy:"personal_study_approved",version:2,scope:"owner-isolated",state:"active",
      rights:"official-written-educational",difficulty:"uncalibrated",subject,sitting,
      reviewed:"2026-12-15",attribution:"合成試験用（電気技術者試験センターの改変教材ではない）",
      evidenceSha:await fingerprint(["C synthetic reviewer",sitting,set,rev]),packageSha:await fingerprint(pkg),
      set_id:set,revision:rev,uses:["C"],paperSha:receipt.evidence.paper,answersSha:receipt.evidence.answers,
      source:{ledgerSha:await fingerprint("synthetic ledger"),packetSha:await fingerprint("synthetic paper"),
        frameSha:pkg.frameSha}};
    return {pkg,approval};
  };
  const first=await make(0,"first-demo",1,"first"),
        correction=await make(0,"first-demo",2,"corrected"),
        parallel=await make(0,"parallel-demo",1,"another problem"),
        annual=await make(2,"another-sitting",1,"independent frame");
  const baseline=await compile({sets:[first],bank:[],evidence:[]});
  const reg=await compile({sets:[first,correction,parallel,annual],bank:[],evidence:[]});
  assert.equal(reg.counts.sets,3);
  assert.equal(reg.registered,4);
  assert.equal(reg.index.editions.find(e=>e.set_id==="first-demo").revision,2);
  assert(reg.objects.has(baseline.index.editions[0].object));
  const stale=await compile({sets:[correction,first,parallel],bank:[],evidence:[]});
  assert.equal(stale.holds.length,1);
  assert.equal(stale.index.editions.find(e=>e.set_id==="first-demo").revision,2);
});
