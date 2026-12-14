// Local synthetic-only rehearsal. No copied or authorized exam content.
import {test} from "node:test";
import assert from "node:assert/strict";
import {randomUUID,randomBytes} from "node:crypto";
import {basePin,readEvidence} from "./c-package-fixture.mjs";
import {fixtureSet,repin} from "./c-retake-fixture.mjs";
import {cAddendum} from "./c-package.mjs";
import {canonicalBytes} from "./contracts.mjs";
import {privateRuntime} from "./personal-test-runtime.mjs";

test("B01–08: independent fixed C sets, first start, revision, recovery, and no silent substitute", async t=>{
  const alpha=await fixtureSet(0,"alpha",1,"synth alpha");
  const bravo=await fixtureSet(0,"bravo",1,"synth bravo");
  const charlie=await fixtureSet(1,"charlie",1,"synth charlie");
  // Some alternatives deliberately share variants; this is not a fully
  // unseen exam, even though the fixed sitting is independently selectable.
  for(let n=0;n<3;n++)bravo.pkg.items[n].row.stem=alpha.pkg.items[n].row.stem;
  const second=await repin(bravo);
  const build=admissions=>cAddendum(basePin,admissions,readEvidence);
  const batch=await build([alpha,second,charlie]);
  const base={schema:2,personal:{purpose:"denken3-owner-only-v1",revision:1},members:{},
    courses:[],pools:[],enemies:[],retained:[]};
  batch.objects.set(basePin,canonicalBytes(base));
  const app=await privateRuntime({pin:basePin,objects:batch.objects,cPin:batch.pin});
  t.after(()=>app.close());
  const sitting=alpha.pkg.rules.sitting;
  const api=async(path,doc,status=200,options)=>{
    const r=await app.request("/api/"+path,doc,options),raw=await r.text();
    assert.equal(r.status,status,path+" "+raw.slice(0,120));return raw.startsWith("{")?JSON.parse(raw):raw;
  };
  const choose=(request=randomUUID(),where=sitting)=>({mode:"C",subject:"theory",sitting:where,request});
  const explicit=e=>({mode:"C",subject:"theory",edition:e.key,request:randomUUID()});
  const open=(p,request=randomUUID())=>({planId:p.planId,request});
  const clean=v=>assert(!/"(correct|rationales|lines|sourceSha|units|set_id|variants)"\s*:/.test(JSON.stringify(v)));
  const firstOffer=await api("courses");
  const info=firstOffer.instant[0];clean(info);
  assert.equal(info.cSittings.find(x=>x.sitting===sitting).count,2);
  assert.equal(info.cSittings.length,2);
  assert.equal(info.cEditions.length,3);
  const alphaEdition=batch.index.editions[0], bravoEdition=batch.index.editions[1];
  await api("instant",choose(),404,{cookie:""});
  const intentA=choose(), previewA=await api("instant",intentA), previewB=await api("instant",choose());
  clean(previewA);assert.equal(previewA.label,alphaEdition.label);
  assert.equal(previewB.label,previewA.label); // previews do not consume stock
  assert.equal((await api("instant",intentA)).planId,previewA.planId);
  await api("instant",choose(intentA.request,charlie.pkg.rules.sitting),409);
  const starts=[open(previewA),open(previewB)];
  const races=await Promise.all(starts.map(doc=>app.request("/api/start",doc)));
  assert.deepEqual(races.map(x=>x.status).sort(),[200,409]);
  const idx=races.findIndex(x=>x.status===200),opened=await races[idx].json();
  clean(opened);
  assert.equal((await races[1-idx].json()).reasonCode,"c_set_started");
  assert.equal((await api("start",starts[idx])).id,opened.id);
  assert(!(await api("courses")).ready.some(p=>p.planId===[previewA,previewB][1-idx].planId));
  const secondBrowser={cookie:"__Host-cbt_private="+app.key+"; __Host-cbt_session="+randomBytes(32).toString("hex")};
  const ownPlan=await api("instant",choose(),200,secondBrowser);
  assert.equal(ownPlan.label,alphaEdition.label);
  await api("session",{id:opened.id},404,secondBrowser);
  const pending=await api("instant",choose());
  assert.equal(pending.label,bravoEdition.label);
  assert.match(pending.note,/未出題の改変が15大問/);
  const answerSlot=opened.view.questions[0].parts[0].slot;
  const save={id:opened.id,answers:{[answerSlot]:"1"},selected:opened.view.questions.find(q=>q.optional).number,flags:[],write_version:opened.write_version};
  save.write_version=(await api("save",save)).write_version;
  const next=await fixtureSet(0,"alpha",2,"synth alpha corrected");
  const upd=await build([next,second,charlie]);
  for(const [k,v] of upd.objects)await (await app.instance.getR2Bucket("BANK")).put("cbt/v1/"+k,v);
  await app.mountC(upd.pin);
  const resumed=await api("session",{id:opened.id});
  assert.deepEqual(resumed.view.questions,opened.view.questions);
  assert.deepEqual(resumed.answers,save.answers);
  assert.equal((await api("instant",explicit(alphaEdition))).reasonCode,"sitting_unavailable");
  assert.equal((await api("instant",choose())).label,bravoEdition.label); // correction does not reset set use
  const graded=await api("submit",save);
  assert.equal(graded.review[answerSlot].correct,alpha.pkg.items[0].row.parts[0].correct);
  assert.equal(graded.result.maximum,100);
  assert.equal((await api("analysis?subject=theory&mode=C")).totals.attempts,1);
  const life=await api("material-life",{id:opened.id,action:"finish",revision:graded.retention.revision});
  assert.equal(life.state,"removed");
  const b=await api("start",open(pending));clean(b);
  assert.match(b.view.questions[0].stem,/alpha/);
  assert.equal((await api("instant",choose())).reasonCode,"no_new_c_set");
  const manual=await api("instant",explicit(upd.index.editions[0]));
  assert.equal(manual.stage,"ready");
  await (await app.instance.getR2Bucket("BANK")).put("cbt/v1/"+upd.index.editions[0].object,canonicalBytes({}));
  assert.equal((await api("start",open(manual),409)).reasonCode,"supply_retired");
  assert.equal((await api("session",{id:b.id})).id,b.id);
  const revoked=await build([charlie]);for(const [k,v] of revoked.objects)await (await app.instance.getR2Bucket("BANK")).put("cbt/v1/"+k,v);
  await app.mountC(revoked.pin);
  assert.equal((await api("start",open(pending),409)).reasonCode,"supply_retired");
  assert.equal((await api("instant",choose())).reasonCode,"no_new_c_set");
  assert.equal((await api("history")).history.length,2);
});
