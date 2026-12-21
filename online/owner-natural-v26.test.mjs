import {readFile} from "node:fs/promises";
import assert from "node:assert/strict";
import test from "node:test";
import {permitted} from "./contracts.mjs";
import {makeV26Fixture} from "./owner-natural-v26-fixture.mjs";
import * as n from "./owner-natural.mjs";

const pin="1".repeat(64);
async function setup(){
  const ts=JSON.parse(await readFile(new URL("theory-shape.json",import.meta.url)));
  const ps=JSON.parse(await readFile(new URL("completion-shapes.json",import.meta.url))).power;
  const owner={schema:2,personal:{purpose:"denken3-owner-only-v1"},courses:[ts,ps].map(rules=>({mode:"D",rules}))};
  const f=await makeV26Fixture({catalog:pin,owner,counts:{theory:1,power:2,law:1}});
  const parse=(body=f.envelope,namespace=pin)=>n.ownerNaturalV26Releases(owner,namespace,JSON.stringify(body));
  return {...f,owner,parse};
}
test("v2.6 frames are independently pinned, additive and owner-only",async()=>{
  const f=await setup(), releases=f.parse(), args={catalog:f.owner,releases,load:f.load};
  const offers=await n.ownerNaturalV26Offers(args);
  assert.deepEqual(offers.map(r=>[r.subject,r.form,r.count,r.listed,r.graded,r.seconds,r.maximum,r.variant]),[
    ["theory",4,18,22,20,5400,100,n.v26Variant],["power",4,17,20,20,5400,100,n.v26Variant],
    ["power",5,17,20,20,5400,100,n.v26Variant],["law",1,13,16,16,3900,100,n.v26Variant],
  ]);
  assert.deepEqual(n.ownerNaturalMockReleases(f.owner,pin,JSON.stringify(f.envelope)),{});
  assert.deepEqual(n.ownerNaturalV26Releases({personal:{purpose:"guest"}},pin,JSON.stringify(f.envelope)),{});
  assert.deepEqual(f.parse(f.envelope,"f".repeat(64)),{});
  for(const offer of offers){
    const {subject,form}=offer,rules=n.ownerNaturalV26Rules(f.owner,subject);
    const plan=await n.makeOwnerNaturalV26Plan({release:releases[subject],load:f.load,subject,form,rules});
    const auth={ok:true,mode:"owner-personal",ownerNaturalV26:releases};
    assert(permitted(f.owner,plan,auth));
    assert(!permitted(f.owner,plan,{...auth,mode:"synthetic"}));
    assert(!permitted(f.owner,plan,{...auth,ownerNaturalV26:{},ownerNatural:releases}));
    assert(!permitted(f.owner,{...plan,ownerNatural:{...plan.ownerNatural,form:99}},auth));
  }
});
test("v2.6 rejects unknown form, missing explanation and non-reviewed legal evidence",async()=>{
  const f=await setup(),subject="law", release=f.parse()[subject],rules=n.ownerNaturalV26Rules(f.owner,subject);
  const args={release,load:f.load,subject,form:1,rules};
  const m=await f.load(release.manifest),a=await f.load(release.admission);
  await assert.rejects(n.readOwnerNaturalV26Form({...args,form:2}));
  for(const tamper of [x=>delete x.row.parts[0].explanation2way,
    x=>delete x.meta.evidence,x=>x.meta.evidence.status="pending",x=>x.meta.evidence.as_of="2025-01-01",
    x=>x.row.parts[0].points=5,x=>x.meta.legal=false,x=>x.meta.topic="facility_management",
    x=>x.row.parts[0].formula="<b>markup</b>",
    x=>x.row.figure='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><foreignObject/></svg>',
    x=>x.row.figure='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" onclick="x()"></svg>',
    x=>x.row.figure='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path fill="url(x)" d="M1 2"/></svg>']){
    const copy=structuredClone(m), altered=await f.load(m.forms[0].digests[0]);
    tamper(altered);copy.forms[0].digests[0]=await f.put(altered);
    const manifest=await f.put(copy),admission=await f.put({...a,manifest});
    await assert.rejects(n.readOwnerNaturalV26Form({...args,release:{...release,manifest,admission}}));
  }
  const admission=await f.put({...a,scope:"public"});
  assert.deepEqual(await n.ownerNaturalV26Offers({catalog:f.owner,load:f.load,releases:{law:{...release,admission}}}),[]);
});


test("replacement requires matching subject-specific grant and cannot revoke another variant",async()=>{
  const f=await setup(),subject="theory";
  const r=await makeV26Fixture({catalog:pin,owner:f.owner,counts:{theory:1},replace:[subject]});
  const parsed=f.parse(r.envelope);
  assert.equal(parsed.theory.replacesRoute1,true);
  assert.equal((await n.ownerNaturalV26Offers({catalog:f.owner,releases:parsed,load:r.load})).length,1);
  const forged=structuredClone(r.envelope);
  delete forged.releases.theory.replacesRoute1;
  assert.deepEqual(await n.ownerNaturalV26Offers({catalog:f.owner,releases:f.parse(forged),load:r.load}), []);
  const original=f.parse().theory;
  const raw=structuredClone(f.envelope);
  raw.releases.theory={...original,replacesRoute1:true};
  for(const k of ["subject","catalog","zipSha256"])delete raw.releases.theory[k];
  assert.equal((await n.ownerNaturalV26Offers({catalog:f.owner,releases:f.parse(raw),load:f.load}))
    .filter(x=>x.subject==="theory").length,0);
});

test("first sitting history pins require unchanged prior rows and live grants",async()=>{
  const {retainFirst}=await import("./v26-personal-build.mjs");
  const {owner,parse}=await setup();
  const prior=await makeV26Fixture({catalog:pin,owner,counts:{theory:1,power:1,law:1}});
  const next=await makeV26Fixture({catalog:pin,owner,counts:{theory:3,power:1,law:1}});
  const pack={config:next.envelope,objects:new Map([...next.objects].map(([k,v])=>[k.split("/").pop(),v]))};
  const first=parse(prior.envelope).theory;
  const plan=await n.makeOwnerNaturalV26Plan({release:first,load:prior.load,subject:"theory",form:4,
    rules:n.ownerNaturalV26Rules(owner,"theory")});
  const auth=()=>({ok:true,mode:"owner-personal",ownerNaturalV26:parse(next.envelope)});
  assert(!permitted(owner,plan,auth()));
  await retainFirst(pack,owner,prior.envelope,prior.load);
  assert(permitted(owner,plan,auth()));
  next.envelope.releases.theory.resume.until=1;
  assert(!permitted(owner,plan,auth()));
  pack.objects.set(next.envelope.releases.theory.manifest,Buffer.from('{"forms":[{"digests":[]}]}'));
  await assert.rejects(retainFirst(pack,owner,prior.envelope,prior.load));
});
