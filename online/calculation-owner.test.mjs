import assert from "node:assert/strict";
import test from "node:test";
import {buildPractice,verifyPractice} from "./calculation-owner-build.mjs";
import {fixtureInputs} from "./calculation-owner-fixture.mjs";
import {practiceRegistry,readPractice} from "./owner-natural.mjs";
import {permitted,canonicalBytes,fingerprint} from "./contracts.mjs";
const owner={schema:2,personal:{purpose:"denken3-owner-only-v1"}};

test("owner-only practice pin, expiry, display and readback",async()=>{
  const {ownerBytes,source,review}=await fixtureInputs(owner);
  const {config,objects}=await buildPractice(ownerBytes,source,review);
  const registry=practiceRegistry(owner,review.catalog,config);
  assert.equal(registry.size,3);
  for(const set of registry.values()){
    const {plan}=await readPractice(set,key=>JSON.parse(Buffer.from(objects.get(key))));
    const auth={ok:true,mode:"owner-personal",ownerPractice:registry};
    assert(permitted(owner,plan,auth));
    assert(!permitted(owner,plan,{...auth,ownerPractice:new Map()}));
    assert(!permitted(owner,{...plan,ownerPractice:"0".repeat(64)},auth));
  }
  for(const bad of [{until:0},{catalog:"f".repeat(64)},{scope:"guest"}])
    assert.equal(practiceRegistry(owner,review.catalog,{...config,...bad}).size,0);
  await assert.rejects(verifyPractice(config,()=>Buffer.from("{}")));
  await assert.rejects(buildPractice(ownerBytes,source,{...review,sourceSha256:""}));
  const docs=JSON.parse(Buffer.from(source));
  docs[1].items[0].parts[0].explanation2way.kind="knowledge";
  await assert.rejects(buildPractice(ownerBytes,canonicalBytes(docs),{...review,sourceSha256:await fingerprint(docs)}));
});
