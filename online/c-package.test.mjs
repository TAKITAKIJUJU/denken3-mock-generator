// Synthetic, generated from published format shapes, not exam content.
import {test} from "node:test";
import assert from "node:assert/strict";
import {randomUUID,randomBytes} from "node:crypto";
import {basePin,fixture,fixtureRuntime,readEvidence} from "./c-package-fixture.mjs";
import {cAddendum} from "./c-package.mjs";
import {fingerprint,canonicalBytes} from "./contracts.mjs";
import {bodyKey} from "./material-life.mjs";
import {checkedSnapshot} from "./analysis.mjs";

test("C06–09,13 reject missing data, stale review, unsupported markup, bad legal dates and conflicting releases",async()=>{
  const sample=await fixture(3);
  const build=(inputs,evidence=readEvidence)=>cAddendum(basePin,inputs,evidence);
  const good=await build([sample]);
  assert.equal(good.pin,(await build([sample])).pin);
  await assert.rejects(build([sample,sample]));
  await assert.rejects(build([sample],()=>new Uint8Array()));
  const stale=structuredClone(sample);stale.pkg.items[0].row.parts[0].correct=0;
  await assert.rejects(build([stale]));
  const forged=structuredClone(sample);forged.receipt.until++;
  await assert.rejects(build([forged]));
  for(const change of [
    p=>p.items.pop(),p=>p.items[0].row.parts[0].points++,
    p=>p.items[0].row.parts[0].correct=6,
    p=>p.items[0].row.parts[0].choices.pop(),
    p=>p.items[0].row.parts[0].rationales.pop(),
    p=>p.items.at(-1).row.parts.pop(),
    p=>p.items[0].row.figure='<svg><image/></svg>',
    p=>p.items[0].row.parts[0].choices[0].math='<span>invalid</span>',
    p=>p.items[0].day=null,p=>p.sourceDay=null,p=>p.items[0].topic="theory:静電気",
    p=>p.items[0].row.parts[0].teaching.referenceDay="2020-01-01",
    p=>p.items[0].source_paper="x",p=>p.items[0].change="none",
    p=>p.items[0].occurrence=p.items[1].occurrence,
    (_,r)=>r.state="HOLD",(_,r)=>r.until=0,(_,r)=>r.reviewer=r.author,
    (_,r)=>delete r.evidence.rights,(_,r)=>delete r.evidence.law,
  ]){
    const {pkg,receipt}=structuredClone(sample);change(pkg,receipt);
    receipt.packageSha=await fingerprint(pkg);
    await assert.rejects(build([{pkg,receipt,pin:await fingerprint(receipt)}]),String(change));
  }
  const {pkg,receipt}=await fixture(0);
  pkg.rules.slots.at(-1).group=null;
  pkg.frameSha=receipt.frameSha=await fingerprint(pkg.rules);
  receipt.packageSha=await fingerprint(pkg);
  await assert.rejects(build([{pkg,receipt,pin:await fingerprint(receipt)}]),/slot/);
});

test("C10–14 owner isolated annual selection, score, withdrawal, resume, nonce and history retention",async t=>{
  const app=await fixtureRuntime();
  t.after(()=>app.close());
  const api=async(path,body,status=200,options)=>{
    const r=await app.request("/api/"+path,body,options);
    assert.equal(r.status,status,path+" HTTP "+r.status);
    if(status===200)return r.json();
  };
  const clean=p=>assert(!/"(correct|rationales|lines|origin|sourceVersion|solutions|choicesCorrect)"\s*:/.test(JSON.stringify(p)));
  const select=(e,request=randomUUID())=>({mode:"C",subject:e.subject,edition:e.key,request});
  const editions=app.index.editions;
  const offer=await api("courses");clean(offer);
  assert.deepEqual(offer.instant.map(x=>x.cEditions.length),[2,1,1]);
  assert.equal(offer.courses.length,0);
  const absent=await api("instant",{subject:"theory",mode:"C",request:randomUUID()});
  assert.equal(absent.reasonCode,"sitting_unavailable");
  for(const doc of [select({...editions[0],key:"x"}),select({...editions[0],subject:"law"})])
    assert.equal((await api("instant",doc)).reasonCode,"sitting_unavailable");
  await api("instant",select(editions[0]),404,{cookie:""});
  const other={cookie:"__Host-cbt_private="+app.sessionToken+"; __Host-cbt_session="+randomBytes(32).toString("hex")};
  const start=async i=>{
    const e=editions[i],doc=select(e),p=await api("instant",doc);
    assert.equal(p.stage,"ready");assert.equal(p.label,e.label);clean(p);
    assert.equal(p.generated,0);assert.equal(p.kind,"fixed-c");
    assert.equal((await api("instant",doc)).planId,p.planId);
    assert.equal(p.graded,i===3?16:20);assert.equal(p.seconds,i===3?3900:5400);
    const intent={planId:p.planId,request:randomUUID()};
    await api("start",intent,409,other);
    const a=await api("start",intent);clean(a);
    assert.equal((await api("start",intent)).id,a.id);
    assert.equal(a.view.questions.length,[18,18,17,13][i]);
    assert.equal(a.view.questions.filter(q=>q.optional).length,i<2?2:0);
    const selected=a.view.questions.filter(q=>q.optional)[i]?.number??null;
    const answers=Object.fromEntries(a.view.questions.filter(q=>!q.optional||q.number===selected)
      .flatMap(q=>q.parts).map(part=>[part.slot,"1"]));
    const save={id:a.id,answers,selected,flags:[],write_version:a.write_version};
    const saved=await api("save",save);
    await api("session",{id:a.id},404,other);
    return {e,p,a,doc,intent,save:{...save,write_version:saved.write_version}};
  };
  const finish=async({e,p,a,save},i)=>{
    const {id}=a,resumed=await api("session",{id});clean(resumed);
    assert.deepEqual(resumed.answers,save.answers);
    const grade=await api("submit",save);
    assert.equal(grade.result.maximum,100);
    let score=0;
    for(const [j,{row}] of app.list[i].pkg.items.entries()){
      for(const [k,part] of row.parts.entries()){
        const slot=(j+1)+"."+(k+1);
        if(!Object.hasOwn(save.answers,slot))continue;
        if(part.correct===1)score+=part.points;
        assert.equal(grade.review[slot].correct,part.correct);
        assert.deepEqual(grade.review[slot].lines,part.lines);
      }
    }
    assert.equal(grade.result.score,score);
    assert.deepEqual((await api("session",{id})).review,grade.review);
    const db=await app.instance.getD1Database("DB"),bucket=await app.instance.getR2Bucket("BANK");
    const attempt=()=>db.prepare("SELECT * FROM attempts WHERE id=?").bind(id).first();
    const row=await attempt(),snapshot=checkedSnapshot(row,e.subject);
    assert.equal(snapshot.mode,"C");assert.equal(snapshot.sitting,e.sitting);
    assert.equal(row.plan_id,p.planId);
    const path="analysis?mode=C&subject="+e.subject+"&sitting="+encodeURIComponent(e.sitting);
    const stats=await api(path);assert.equal(stats.totals.gradedParts,p.graded);
    const life=await api("material-life",{id,action:"finish",revision:grade.retention.revision});
    assert.equal(life.state,"removed");
    assert.equal(await bucket.head(bodyKey(JSON.parse(row.plan).generated)),null);
    assert(await bucket.head("cbt/v1/"+e.object));
    assert.equal((await attempt()).snapshot,row.snapshot);
    assert.deepEqual((await api(path)).totals,stats.totals);
    assert.equal((await api("history")).history.find(x=>x.id===id).result.score,score);
    await api("session",{id},409);
  };
  const old=await start(0);
  await api("instant",select(editions[1],old.doc.request),409);
  const waiting=await api("instant",select(editions[0]));
  for(const i of [1,2,3])await finish(await start(i),i);
  const next=await cAddendum(basePin,[await fixture(0,2),...app.list.slice(1)],readEvidence);
  for(const [k,b] of next.objects)await app.bucket.put("cbt/v1/"+k,b);
  await app.mountC(next.pin);
  const update=await api("courses");
  assert(!update.ready.some(x=>x.planId===waiting.planId));
  assert.equal(update.instant[0].cEditions[0].key,next.index.editions[0].key);
  assert.equal((await api("instant",select(editions[0]))).reasonCode,"sitting_unavailable");
  assert.equal((await api("start",old.intent)).id,old.a.id);
  await api("start",{planId:waiting.planId,request:randomUUID()},409);
  await finish(old,0);
  const latest=await api("instant",select(next.index.editions[0]));
  assert.equal(latest.stage,"ready");assert.notEqual(latest.label,old.p.label);
  const bucket=await app.instance.getR2Bucket("BANK");
  await bucket.put("cbt/v1/"+next.pin,canonicalBytes({}));
  assert.equal((await api("courses")).instant[0].C,false);
  await api("start",{planId:latest.planId,request:randomUUID()},409);
  assert.equal((await api("history")).history.length,4);
});
