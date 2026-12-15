// No real material, external storage, private approvals, or production URLs.
import {test} from "node:test";
import assert from "node:assert/strict";
import {basePin,fixture,readEvidence} from "./c-package-fixture.mjs";
import {fixtureSet,repin} from "./c-retake-fixture.mjs";
import {compareCScoredPaths} from "./c-retake-review.mjs";
import {cAddendum} from "./c-package.mjs";
import {validCIndex,validCPacket,startableC,fingerprint} from "./contracts.mjs";

const build=(...a)=>cAddendum(basePin,a,readEvidence);
const packet=({index,objects},i=0)=>JSON.parse(new TextDecoder().decode(objects.get(index.editions[i].object)));

test("B01/B02: approved fixed alternatives and a correction; v1 stays separate",async()=>{
  const alpha=await fixtureSet(0,"alpha"),bravo=await fixtureSet(0,"bravo"),legacy=await fixture(1);
  const release=await build(alpha,bravo,legacy);
  const {index}=release, [a,b,c]=index.editions;
  assert.equal(index.schema,"c-index-v2");
  assert(validCIndex(index,basePin));
  for(const [i,e] of index.editions.entries())assert(await validCPacket(packet(release,i),e));
  assert.equal(a.sitting,b.sitting);
  assert.equal(a.units.length,18);
  assert.notEqual(a.label,b.label);
  assert(!a.label.includes("alpha"));
  assert.notEqual(a.key,b.key);
  assert(!Object.hasOwn(c,"set_id"));
  assert.equal(packet(release,2).schema,"c-fixed-v1");
  assert.equal(a.sourceSha,b.sourceSha);
  assert(a.units.every((u,i)=>u.variant!==b.units[i].variant && u.family===b.units[i].family));
  const revision=await fixtureSet(0,"alpha",2);
  const patched=await build(revision,bravo);
  const [a2,b2]=patched.index.editions;
  assert.equal(a2.set_id,a.set_id);assert.equal(a2.revision,2);
  assert.notEqual(a2.key,a.key);
  assert.deepEqual(b2,b);
  await assert.rejects(build(alpha,revision));
  await assert.rejects(build(alpha,await fixture(0)));
  const legacyRelease=await build(legacy);
  assert.equal(legacyRelease.index.schema,"c-index-v1");
  assert.deepEqual(legacyRelease.index.editions[0],c);
  const plan={generated:{kind:"fixed-c",edition:a.key,approval:a.approval,packet:a.object,
    set_id:a.set_id,revision:a.revision,units:a.units},edition:{rules:alpha.pkg.rules}};
  assert(startableC({cEditions:index.editions},plan));
  assert(!startableC({cEditions:patched.index.editions},plan));
  for(const bad of [{set_id:b.set_id},{revision:2},{units:b.units}])
    assert(!startableC({cEditions:index.editions},{...plan,generated:{...plan.generated,...bad}}));
});

test("B03: choice ordering, ID, explanation changes are not fresh; numeric shape is heuristic",async()=>{
  const a=await fixtureSet(0,"alpha",1,"検証100"),
    b=await fixtureSet(0,"bravo",1,"検証100");
  await assert.rejects(build(a,b));
  for(const {row} of b.pkg.items)for(const p of row.parts) {
    p.choices.reverse();
    p.correct=6-p.correct;
    p.rationales.reverse();
    p.lines.push("改訂のみ");
    p.choices.forEach((c,i)=>c.id="id"+i);
  }
  await assert.rejects(build(a,await repin(b)));
  b.pkg.items.at(-1).row.stem=b.pkg.items.at(-1).row.stem.replace("100","123");
  b.pkg.items.at(-1).change="numeric";
  const release=await build(a,await repin(b));
  const [x,y]=release.index.editions;
  assert.deepEqual(x.units.map(u=>u.shape),y.units.map(u=>u.shape));
  assert.equal(x.units.filter((u,i)=>u.variant===y.units[i].variant).length,17);
  assert.notEqual(x.units[0].content,y.units[0].content);
  assert.equal(y.units.at(-1).change,"numeric");
  const prior=packet(release,0),candidate=packet(release,1);
  const report=await compareCScoredPaths(release.index,basePin,prior,candidate);
  const zero={majors:0,fields:0,points:0},one={majors:1,fields:2,points:10};
  assert.equal(report.hasUnchangedScoredPath,true);
  assert.deepEqual(report.minChangedSlotExposure,zero);
  assert.deepEqual(report.maxChangedSlotExposure,one);
  assert.deepEqual(report.routes.map(x=>x.totals),
    [{majors:17,fields:20,points:100},{majors:17,fields:20,points:100}]);
  assert.deepEqual(report.routes[1].sameMaskedShapeExposure,one);
  assert.deepEqual(report.routes[1].changedByDeclaredSourceClass.numeric,one);
  await assert.rejects(compareCScoredPaths(release.index,basePin,prior,prior));
  await assert.rejects(compareCScoredPaths(release.index,basePin,prior,{...candidate,choices:[]}));
});

test("A09/B05: receipt, edition, stored bytes and packet metadata must agree",async()=>{
  const original=await fixtureSet(0,"alpha");
  const image=await build(original),e=image.index.editions[0];
  for(const change of [
    f=>delete f.pkg.keyTranscriptSha256,f=>delete f.receipt.evidence.keyTranscript,
    f=>{f.pkg.keyTranscriptSha256=f.receipt.evidence.keyTranscript=f.receipt.evidence.answers;},
    f=>{f.pkg.keyTranscriptSha256=f.receipt.evidence.keyTranscript=f.receipt.evidence.paper;},
    f=>f.pkg.set_id="bravo",f=>f.receipt.set_id="bravo",f=>delete f.receipt.evidence.specialist,
    f=>f.receipt.schema="c-approval-v1",f=>f.receipt.state="withdrawn",f=>f.receipt.until=1,
    f=>f.pkg.set_id=f.receipt.set_id="a/b",f=>f.pkg.set_id=f.receipt.set_id="a".repeat(49),
    f=>f.pkg.set_id=f.receipt.set_id=null,f=>f.pkg.set_id=f.receipt.set_id="alpha\n",
    f=>f.pkg.schema="c-sitting-v1",f=>f.pkg.items[2].source_paper=f.receipt.evidence.answers
  ]){
    const changed=structuredClone(original);change(changed);
    await assert.rejects(build(await repin(changed)),String(change));
  }
  for(const change of [
    x=>x.schema="c-index-v1",x=>x.editions[0].set_id="bad:id",x=>x.editions[0].units[1].variant="",
    x=>x.editions[0].units[1].change="other",x=>x.editions[0].units[1].family=x.editions[0].units[0].family,
    x=>x.editions.push(x.editions[0])
  ]){
    const x=structuredClone(image.index);change(x);
    assert(!validCIndex(x,basePin),String(change));
  }
  for(const change of [
    p=>p.rows[0].row.stem+="tamper",p=>p.set_id="bravo",p=>p.revision++,
    p=>p.units[0].family=p.units[1].family,p=>p.sourceDay="2000-01-01",p=>p.rules.slots.pop()
  ]){
    const p=packet(image);change(p);
    assert(!await validCPacket(p,e),String(change));
  }
  const relabeled={...e,set_id:"bravo"};
  assert(!await validCPacket(packet(image),relabeled));
});

test("B07: refuse changed sources, different frames, legal-day drift and incomplete dependent majors",async()=>{
  const a=await fixtureSet(3,"one");
  for(const change of [
    f=>f.pkg.sourceDay="2015-01-01",f=>f.pkg.items[0].occurrence+="other",
    f=>f.pkg.rules.profile.revision++,f=>f.pkg.items.at(-1).row.parts.pop(),
    f=>f.pkg.items.at(-1).row.parts[0].points++,f=>f.pkg.items[0].sitting="law:1997:annual",
    f=>f.pkg.rules.profile.legal_reference_day="2015-01-01",
    f=>{f.receipt.evidence.paper=f.receipt.evidence.regulation;
      for(const i of f.pkg.items)i.source_paper=f.receipt.evidence.paper;}
  ]){
    const f=await fixtureSet(3,"two");change(f);
    f.pkg.frameSha=f.receipt.frameSha=await fingerprint(f.pkg.rules);
    await assert.rejects(build(a,await repin(f)),String(change));
  }
});
