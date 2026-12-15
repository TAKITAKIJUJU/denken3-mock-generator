// Synthetic study contract tests only. Public-document pins are structural
// fixtures here, not private decisions. Nothing is exported or deployed.
import assert from "node:assert/strict";
import {test} from "node:test";
import {randomUUID} from "node:crypto";
import {fingerprint,provenance} from "./contracts.mjs";
import {fixtureSet} from "./c-retake-fixture.mjs";
import {registerStudy} from "./personal-study.mjs";
import {formatFixedPacket} from "./c-package.mjs";
import {privateRuntime} from "./personal-test-runtime.mjs";

const paper="b17d7684a88675689b3d8afdf37ee084570884720f79834e47020f3b594458cd";
const answers="1c0910d14a8b07730fe9d22053f0f463da1a03fa03ac77acdc1d7a9dd65aeb48";
async function fixture(){
  const {pkg}=await fixtureSet(3,"test-only",2);
  const sitting="law:2023:second",sourceDay="2023-04-01",targetDay="2026-04-01";
  pkg.sourceDay=sourceDay;
  Object.assign(pkg.rules,{sitting,year:2023,term:"second"});
  Object.assign(pkg.rules.profile,{id:"law-r5-lower",session:"2024-03-24",legal_reference_day:targetDay});
  pkg.frameSha=await fingerprint(pkg.rules);
  for(const item of pkg.items){
    Object.assign(item,{day:targetDay,sitting,source_paper:paper});
    for(const part of item.row.parts)part.teaching.referenceDay=targetDay;
  }
  const law={sourceDay,targetDay,priorPackageSha:await fingerprint("test prior"),
    assessmentSha:await fingerprint("test findings"),
    policySha:"657ad7912b745eeb6336e4f04d9309f9e8bfcc22e64efb5f6babb2f858a63d10",
    guideSha:"5529eec1439f85748f3dda07877884f8e927d5eac6bb231dd7259c7b43d6b39c"};
  const approval={subject:"law",sitting,scope:"owner-isolated",policy:"personal_study_approved",
    version:1,state:"active",rights:"official-written-educational",reviewed:"2026-12-15",
    difficulty:"uncalibrated",attribution:"合成試験用（電気技術者試験センターの改変教材ではない）",
    evidenceSha:await fingerprint("test decision"),uses:["C"],law,answersSha:answers,paperSha:paper,
    set_id:pkg.set_id,revision:pkg.revision,packageSha:await fingerprint(pkg)};
  return {pkg,approval};
}
async function make(x){
  const sets=[x],bank=[];
  return registerStudy({sets,bank,setsPin:await fingerprint(sets),bankPin:await fingerprint(bank)});
}
test("R5 lower law: historical date cannot be overwritten by a general C receipt or a guest",async()=>{
  const x=await fixture(),{approval,pkg}=x;
  await assert.rejects(formatFixedPacket(pkg,await fingerprint(approval),paper,answers));
  const reg=await make(x);
  assert.deepEqual(reg.holds,[]);
  const fixed=reg.index.editions[0];
  const packet=JSON.parse(new TextDecoder().decode(reg.objects.get(fixed.object)));
  const auth={mode:"owner-personal",ok:true,cEditions:[fixed]};
  const check=a=>provenance(packet.rows[0].meta,packet.rules,packet.rules.slots[0],"C",a);
  check(auth);
  for(const change of [{ok:false},{mode:"signed"},{cEditions:[]},
                        {cEditions:[{...fixed,key:await fingerprint("stale")}]}])
    assert.throws(()=>check({...auth,...change}));
  for(const patch of [{law:undefined},{scope:"public"},{uses:["F"]},
       {law:{...approval.law,sourceDay:"2026-04-01"}},{law:{...approval.law,assessmentSha:""}},
       {law:{...approval.law,targetDay:"2023-04-01"}},{law:{...approval.law,policySha:await fingerprint("stale")}}]){
    const bad={...approval,...patch};
    if(!bad.law)delete bad.law;
    assert.equal((await make({pkg,approval:bad})).counts.sets,0);
  }
  pkg.items.at(-1).row.parts.at(-1).teaching.referenceDay="2023-04-01";
  approval.packageSha=await fingerprint(pkg);
  assert.equal((await make(x)).counts.sets,0);
});

test("R5 lower law: fixed owner-only 65 minute paper, original/target references and mandatory B",async t=>{
  const reg=await make(await fixture());
  const app=await privateRuntime(reg);t.after(()=>app.close());
  const api=async (path,doc)=>{
    const r=await app.request("/api/"+path,doc);assert.equal(r.status,200);return r.json();
  };
  const option=(await api("courses")).instant.find(x=>x.subject==="law");
  assert(option.C&&!option.bankF&&!option.bankTopics);
  const plan=await api("instant",{mode:"C",subject:"law",edition:option.cEditions[0].key,request:randomUUID()});
  assert.equal(plan.seconds,65*60);assert.equal(plan.maximum,100);assert.equal(plan.graded,16);
  assert.match(plan.note,/原典 2023-04-01 \/ 改変 2026-04-01/);
  const opened=await api("start",{planId:plan.planId,request:randomUUID()});
  assert(!/"(correct|assessment|rationales|basis|lawReview)":/.test(JSON.stringify(opened)));
  const {questions}=opened.view;
  assert.equal(questions.length,13);assert(!questions.some(q=>q.optional));
  assert.deepEqual(questions.slice(10).map(q=>q.parts.map(p=>p.points)),[[6,7],[6,7],[7,7]]);
  const graded=await api("submit",{id:opened.id,answers:{},flags:[],selected:null,write_version:opened.write_version});
  assert.equal(graded.result.maximum,100);assert.equal(graded.result.unanswered,16);
  const reviews=Object.values(graded.review);
  assert.equal(reviews.length,16);
  assert(reviews.every(x=>x.teaching?.referenceDay==="2026-04-01"&&x.teaching.basis));
});
