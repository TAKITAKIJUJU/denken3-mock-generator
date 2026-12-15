// Synthetic-only negative/transition cases; no private inputs in this file.
import {test} from "node:test";
import assert from "node:assert/strict";
import {randomUUID} from "node:crypto";
import {registerStudy} from "./personal-study.mjs";
import {fixtureSet} from "./c-retake-fixture.mjs";
import {privateRuntime} from "./personal-test-runtime.mjs";
import {cAddendum} from "./c-package.mjs";
import {authorizeCatalog,canonicalBytes,fingerprint} from "./contracts.mjs";

async function fixture(revision=1){
  const {pkg,receipt}=await fixtureSet(0,"synthetic-study",revision,"exercise "+revision);
  const {subject,sitting}=pkg.items[0];
  const common={subject,sitting,scope:"owner-isolated",policy:"personal_study_approved",version:1,
    state:"active",rights:"official-written-educational",reviewed:"2026-12-15",difficulty:"uncalibrated",
    attribution:"合成試験用（電気技術者試験センターの改変教材ではない）"};
  const grant=async (item,uses)=>({...common,uses,packageSha:await fingerprint(item),
    evidenceSha:await fingerprint(["synthetic",uses,revision])});
  const approval={...await grant(pkg,["C"]),answersSha:receipt.evidence.answers,
    paperSha:receipt.evidence.paper,set_id:pkg.set_id,revision:pkg.revision};
  const draft={...pkg.items[0],revision,occurrence:await fingerprint("synthetic")};
  return {sets:[{pkg,approval}],bank:[{draft,approval:{...await grant(draft,["E","F"]),practiceApproved:true}}]};
}
async function trusted({sets,bank}){
  return {sets,bank,setsPin:await fingerprint(sets),bankPin:await fingerprint(bank)};
}
const compile=async rev=>registerStudy(await trusted(await fixture(rev)));
const send=app=>async (path,doc,status=200)=>{
  const r=await app.request("/api/"+path,doc);assert.equal(r.status,status);
  return r.json();
};
const plan=(edition)=>({mode:"C",edition,subject:"theory",request:randomUUID()});
const practice=()=>({mode:"E",variant:"bank-practice",subject:"theory",topic:"theory:静電気",request:randomUUID()});
const start=preview=>({planId:preview.planId,request:randomUUID()});

test("Study: untrusted import, wrong use, incomplete version, changed body and strict routing",async()=>{
  const x=await fixture(),original=await trusted(x),good=await registerStudy(original);
  assert.deepEqual(good.counts,{bank:1,sets:1,E:1,F:1});
  const base=JSON.parse(new TextDecoder().decode(good.objects.get(good.pin)));
  assert.equal((await authorizeCatalog(base,"not a public trust key")).ok,false);
  await assert.rejects(cAddendum(good.pin,[{pkg:x.sets[0].pkg,receipt:x.sets[0].approval,
    pin:await fingerprint(x.sets[0].approval)}],()=>null));
  await assert.rejects(registerStudy({...original,bankPin:"a".repeat(64)}));
  const broken=structuredClone(x.sets[0]);
  broken.pkg.items.pop();broken.approval.packageSha=await fingerprint(broken.pkg);
  const mixed=await registerStudy(await trusted({sets:[broken,...x.sets],bank:x.bank}));
  assert.equal(mixed.holds.length,1);
  assert.equal(mixed.counts.sets,1);
  for(const patch of [{state:"revoked"},{scope:"public"},{uses:["D"]},{rights:"unknown"},
      {practiceApproved:false},{evidenceSha:null},{version:99}]){
    const value=structuredClone(x);
    Object.assign(value.bank[0].approval,patch);
    assert.equal((await registerStudy(await trusted(value))).counts.bank,0);
  }
  x.sets[0].pkg.items[0].row.stem+="changed";
  x.bank[0].draft.row.parts[0].correct=9;
  await assert.rejects(registerStudy(original));
  assert.equal((await registerStudy(await trusted(x))).holds.length,2);
});

test("Study: explicit local opt-in and retired legacy routes",async t=>{
  const reg=await compile(),app=await privateRuntime({...reg,study:false});
  t.after(()=>app.close());
  const api=send(app);
  assert(!(await api("courses")).instant.length);
  await api("instant",plan(reg.index.editions[0].key),409);
  await api("instant",practice(),409);
});

test("Study: C correction and withdrawal preserve started revision, stale index cannot reactivate",async t=>{
  const reg=await compile();
  const next=await fixture(2),first=await fixture();
  const updated=await registerStudy(await trusted({sets:next.sets,bank:first.bank}));
  assert.equal(reg.pin,updated.pin);
  const app=await privateRuntime(reg);t.after(()=>app.close());
  const api=send(app),oldChoice=reg.index.editions[0].key;
  const opened=await api("start",start(await api("instant",plan(oldChoice))));
  const pending=await api("instant",plan(oldChoice));
  for(const [k,v] of updated.objects)await app.bucket.put("cbt/v1/"+k,v);
  assert((await app.activateStudyC(reg.cPin,updated.cPin)).meta.changes===1);
  await app.mountC(updated.cPin);
  const newer=updated.index.editions[0].key;
  assert.equal((await api("courses")).instant[0].cEditions[0].key,newer);
  await api("start",start(pending),409);
  assert.deepEqual((await api("session",{id:opened.id})).view,opened.view);
  await app.withdrawStudy(newer);
  assert(!(await api("courses")).instant[0].C);
  await app.mountC(reg.cPin);
  assert(!(await api("courses")).instant[0].C);
  assert.deepEqual((await api("session",{id:opened.id})).view,opened.view);
});

test("Study: practice packet corruption before start, revocation and snapshot retention",async t=>{
  const reg=await compile(),app=await privateRuntime(reg);t.after(()=>app.close());
  const api=send(app);
  const enrolled=await api("start",start(await api("instant",practice())));
  const pending=await api("instant",practice());
  const base=JSON.parse(new TextDecoder().decode(reg.objects.get(reg.pin)));
  const key=base.personal.study.releases.theory.practice[0].digest;
  await app.bucket.put("cbt/v1/"+key,canonicalBytes({}));
  await api("start",start(pending),409);
  assert.equal((await api("instant",practice())).reasonCode,"practice_hold");
  await app.bucket.put("cbt/v1/"+key,reg.objects.get(key));
  await app.withdrawStudy(key);
  assert(!(await api("courses")).instant[0].bankTopics);
  assert.equal((await api("instant",practice())).reasonCode,"supply_insufficient");
  await api("start",start(pending),409);
  assert.deepEqual((await api("session",{id:enrolled.id})).view,enrolled.view);
});
