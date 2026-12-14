// Local round-trip checks; no server, release, synthetic substitution or network.
import assert from "node:assert/strict";
import {addOfficial} from "./official-written.mjs";
import {prepare,permitted,fingerprint,canonicalBytes} from "./contracts.mjs";
import {assemblePoolPlan,describePools} from "./assembly.mjs";
import {authorizePersonal} from "./personal-entry.mjs";
const root=process.argv[2];
assert(root,"node online/official-check.mjs official-crop-dir");
const bank={schema:2,courses:[],members:{},retained:[],enemies:[],drills:{},pools:[],
  personal:{purpose:"denken3-owner-only-v1",revision:1}};
const objects=new Map();
await addOfficial(bank,async obj=>{
  const k=await fingerprint(obj);
  assert(canonicalBytes(obj).length<524288);
  objects.set(k,obj);
  return k;
},root);
let loads=0;
const pin=await fingerprint(bank),auth={...await authorizePersonal(bank),personalPin:pin};
const load=async k=>{loads++;return objects.get(k);};
const empty=()=>({members:new Set(),families:new Set(),sources:new Set()});
const courseBySubject={},checks={fixed:[],random:[],topics:[]};
for (const c of bank.courses) {
  const plan=await prepare(bank,c,pin,load,auth);
  assert(permitted(bank,plan,auth));
  assert(!permitted(bank,plan,{mode:"signed",ok:true,multi:true}));
  assert.equal(c.maximum,100);
  if(c.rules.profile.subject==="theory") assert.deepEqual(c.choices,[16,17]);
  checks.fixed.push({course:c.label,questions:c.count,listed:c.listed,graded:c.graded});
  const s=c.rules.profile.subject;
  (courseBySubject[s]??=[]).push(plan);
}
assert.equal(checks.fixed.length,7);
assert.equal(Object.keys(bank.members).length,218);
const description=describePools(bank,auth);
assert.equal(description.variableMocks.length,3);
assert.equal(description.topicDrills.length,4);
for(const p of bank.pools){
  const pick=async(req,exposure=empty())=>{
    loads=0;
    const r=await assemblePoolPlan(bank,p,pin,req,exposure,load,auth);
    assert.equal(r.ok,true,r.reason);
    assert(permitted(bank,r.plan,auth));
    assert.equal(loads,r.plan.count);
    for(const e of r.plan.entries) {
      assert.equal(e.binding.meta.day,p.memberRules.legal_reference_day);
      const q=objects.get(e.binding.object);
      assert(q.stem.includes("出典：") && q.stem.includes("電気技術者試験センター"));
      assert(q.parts.every(a=>a.choices.length===5 && a.lines.length>=2));
      if(p.subject==="law")assert(q.stem.includes(p.memberRules.legal_reference_day));
    }
    return r.plan;
  };
  if(p.mode==="B"){
    const blocked=empty(),variants=new Set();
    for(const seed of [1,2,17,65537]){
      const b=await pick({policy:"random",seed});
      assert.equal(b.maximum,100);
      for(const [i,e] of b.entries.entries()){
        const slot=p.rules.slots[i];
        assert.equal(e.binding.meta.origin.position,slot.section+slot.number);
      }
      variants.add(b.keys.join(":"));
    }
    assert(variants.size>1);
    // A and B use distinct content hashes, but exposure must be shared by provenance.
    const a=courseBySubject[p.subject].find(c=>c.edition.rules.profile.legal_reference_day===p.memberRules.legal_reference_day);
    for(const e of a.entries)blocked.sources.add(e.source);
    const next=await pick({policy:"unseen_strict",seed:12},blocked);
    assert(next.entries.every(e=>!blocked.sources.has(e.source)));
    for(const e of next.entries)blocked.sources.add(e.source);
    const full=await assemblePoolPlan(bank,p,pin,{policy:"unseen_strict",seed:12},blocked,load,auth);
    assert(!full.ok && full.reasonCode==="supply_insufficient");
    checks.random.push({id:p.id,draws:4,distinct:variants.size,avoidPreviouslySeenA:true,exhaustedStrictFails:true});
  } else if(p.mode==="E"){
    for(const t of p.topics) {
      const d=await pick({seed:12,topic:t.id,policy:"unseen",size:2});
      assert(d.entries.every(e=>e.binding.meta.topic===t.id));
    }
    checks.topics.push({id:p.id,filters:p.topics.map(t=>t.id)});
  }
}
// Tamper only with a throwaway object in memory. No legitimate material is overwritten.
const changed=structuredClone(objects.get(bank.members[bank.courses[0].keys[0]].binding.object));
changed.parts[0].correct=1+changed.parts[0].correct%5;
const tamper=bank.members[bank.courses[0].keys[0]].binding.object;
await assert.rejects(prepare(bank,bank.courses[0],pin,async k=>k===tamper?changed:load(k),auth),/component/);
console.log(JSON.stringify({...checks,syntheticOrPublicRelease:false,staleAnswerDetected:true},null,2));
