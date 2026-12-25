// Synthetic isolated fixture only; no CP27 data, credentials, production grant or CAS.
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import test from 'node:test';
import * as n from './owner-natural.mjs';
import {makeV26Fixture} from './owner-natural-v26-fixture.mjs';
import {buildV26OwnerPack,retainFirst} from './v26-personal-build.mjs';
import {permitted} from './contracts.mjs';
const pin='1'.repeat(64);
async function setup(){
 const ts=JSON.parse(await readFile(new URL('./theory-shape.json',import.meta.url)));
 const ps=JSON.parse(await readFile(new URL('./completion-shapes.json',import.meta.url))).power;
 const owner={schema:2,personal:{purpose:'denken3-owner-only-v1'},courses:[ts,ps].map(rules=>({mode:'D',rules}))};
 const f=await makeV26Fixture({catalog:pin,owner,counts:{theory:1,power:1,law:1}});
 const releases=n.ownerNaturalV26Releases(owner,pin,JSON.stringify(f.envelope));
 const rules=n.ownerNaturalV26Rules(owner,'theory');
 const release=releases.theory;
 const manifest=await f.load(release.manifest),grant=await f.load(release.admission);
 const lm=await f.load(releases.law.manifest),kp=(await f.load(lm.forms[0].digests[0])).row.parts[0];
 // The knowledge example is existing synthetic fixture content, not a real question.
 async function variant(positions,mutate){
  const m=structuredClone(manifest);
  for(const pos of positions){
   const packet=await f.load(m.forms[0].digests[pos]);
   for(const part of packet.row.parts){
    part.choices=structuredClone(kp.choices);part.explanation2way=structuredClone(kp.explanation2way);
    if(mutate)mutate(part);
   }
   m.forms[0].digests[pos]=await f.put(packet);
  }
  const manifestPin=await f.put(m),admission=await f.put({...grant,manifest:manifestPin});
  return {release:{...release,manifest:manifestPin,admission},load:f.load,subject:'theory',form:4,rules};
 }
 return {f,owner,rules,releases,variant,release};
}
test('CP27 theory A accepts four or five knowledge slots (and retains previous all-calculation sittings)',async()=>{
 const {variant}=await setup();
 for(const count of [0,4,5]){
  const args=await variant(Array.from({length:count},(_,i)=>i));
  const out=await n.readOwnerNaturalV26Form(args);
  assert.equal(out.rows.filter(x=>x.row.parts[0].explanation2way.kind==='knowledge').length,count);
  assert.equal(out.rows.length,18);
  const plan=await n.makeOwnerNaturalV26Plan(args);assert.equal(plan.maximum,100);assert.deepEqual(plan.choices,[16,17]);
 }
});
test('theory B remains calculation-only; arbitrary mixed count and bad knowledge explanations rejected',async()=>{
 const {variant}=await setup();
 for(const count of [1,3,6,14])await assert.rejects(n.readOwnerNaturalV26Form(await variant(Array.from({length:count},(_,i)=>i))));
 await assert.rejects(n.readOwnerNaturalV26Form(await variant([0,1,2,3,14])));
 await assert.rejects(n.readOwnerNaturalV26Form(await variant([0,1,2,3],p=>delete p.explanation2way.choices)));
});
test('no exact owner review pin rejects an unreviewed batch even in offline build',async()=>{
 const {owner}=await setup(),ownerBytes=Buffer.from(JSON.stringify(owner)),catalog=createHash('sha256').update(ownerBytes).digest('hex');
 const source=Buffer.from(JSON.stringify({theory:[]}));
 for(const review of [undefined,{scope:'owner-personal-only',sourceSha256:'0'.repeat(64)}]){
  await assert.rejects(buildV26OwnerPack({ownerBytes,catalog,source,review,until:Math.floor(Date.now()/1000)+60}),/HOLD_OWNER_REVIEW_PIN/);
 }
});
test('old plan cannot be silently rebound to a changed first sitting',async()=>{
 const {f,owner,releases,variant,release}=await setup();
 const oldPlan=await n.makeOwnerNaturalV26Plan({release,load:f.load,subject:'theory',form:4,rules:n.ownerNaturalV26Rules(owner,'theory')});
 const newArgs=await variant([0,1,2,3]);
 const nextEnvelope=structuredClone(f.envelope);
 nextEnvelope.releases.theory={manifest:newArgs.release.manifest,admission:newArgs.release.admission,until:newArgs.release.until,forms:1};
 const objects=new Map([...f.objects].map(([k,v])=>[k.split('/').pop(),v]));
 await assert.rejects(retainFirst({config:nextEnvelope,objects},owner,f.envelope,f.load));
 const auth={ok:true,mode:'owner-personal',ownerNaturalV26:n.ownerNaturalV26Releases(owner,pin,JSON.stringify(nextEnvelope))};
 assert.equal(permitted(owner,oldPlan,auth),false);
});
