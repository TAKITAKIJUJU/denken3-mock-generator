// Local negative tests on content-addressed real packets. All mutations stay
// in memory. This verifier never produces a release or alters a proof on disk.
import assert from "node:assert/strict";
import {mkdir,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {context,raw,sha} from "./multi-lib.mjs";
const [source,packet,bank,out,ledgerPath]=process.argv.slice(2);
const {subject,catalog,m,a,d,runtime,store,pins,rules,admitted}=await context(source,packet,bank,ledgerPath);
const release={...pins,catalog};
for(const key of [pins.manifest,pins.admission])store.set(key,await raw(packet,key));
const results=[];
const run=(options={},corrupt=null)=>runtime.buildEmpirical({
  seed:7,subject,rules,release,label:"QA",...options,
  bucket:{get:async key=>{
    const digest=key.slice(7);assert(key.startsWith("cbt/v1/")&&store.has(digest));
    const bytes=store.get(digest);
    if(digest!==corrupt)return {size:bytes.length,arrayBuffer:async()=>bytes};
    const b=Buffer.from(bytes);b[Math.floor(b.length/2)]^=1;
    assert(sha(b)!==digest);
    return {size:b.length,arrayBuffer:async()=>b};
  }}});
const real=await run();assert.equal(real.maximum,100);
async function denies(name,action){
  await assert.rejects(action);
  results.push(name);
}
for(const [name,key] of [["manifest_digest",release.manifest],["admission_digest",release.admission],["material_digest",real.empirical.items[0]]])
  await denies(name,()=>run({},key));
await denies("expired_release",()=>run({release:{...release,until:1}}));
await denies("contract_changed",()=>run({rules:{...rules,year:rules.year-1}}));
await denies("other_subject",()=>run({subject:subject==="power"?"theory":"power"}));
await denies("wrong_owner_catalog",()=>run({release:{...release,catalog:sha("not the authorized catalog")}}));
const c=m.candidates.find(x=>x.category!=="N"),proof=admitted.get(c.digest);
for(const [name,variant] of Object.entries({
  "new_digest":{digest:sha("new bytes")},"origin_date":{originDay:"2026-11-01"},
  "switched_subject":{subject:subject==="power"?"law":"power"},"points":{points:[99]},
  "different_skill":{skill:"changed"},"different_family":{family:"other-family"},
  "different_origin":{originRef:"not-the-original"},"secondary":{secondary:["other"]},
  "demand":{demand:c.demand==="mixed"?"knowledge":"mixed"},
  "misplaced":{targetNumber:"99"},"selected_scope":{profileIds:["unknown"]},
  "changed_ancestor":{ancestor:"another-ancestry"}, "revoked_class":{category:"U"},
  ...(subject==="law"?{"stale_law":{legalAsOf:"2021-04-01"}}:{})
})){
  assert(!d.proofMatches({...c,...variant},proof,rules),name);results.push(name);
}
for(const k of ["ownerRights","displayVerified","primaryVerified","keyVerified"]){
  assert(!d.proofMatches(c,{...proof,[k]:false},rules));results.push("withdrawn_"+k);
}
const p=m.profiles[0];
const cb={...p,basis:"CBT"};
assert(!runtime.comparablePapers([cb],rules));results.push("cbt_imputation_denied");
const allU=structuredClone(p);
allU.slots.forEach(s=>Object.assign(s,{confirmed:false,category:"U",subtype:null,allowed:["R0","R1","R2a","R2b","R2c","N"],holdReason:"unknown"}));
assert(!runtime.comparablePapers([allU],rules));results.push("allU_denied");
assert(!runtime.comparablePapers([p,{...p,id:"duplicate-paper"}],rules));
results.push("duplicate_paper");
if(m.profiles.length>1){
  const alt=m.profiles[1];
  const invalid={...alt,paper:p.paper,answers:alt.answers};
  assert(!runtime.comparablePapers([invalid,p],rules));results.push("date_origin_mismatch");
}
assert.equal((await run()).empirical.profile,real.empirical.profile);
const report={subject,nonmutating:true,manifest:release.manifest,admission:release.admission,checks:results.length,rejectedAsExpected:results};
await mkdir(out,{recursive:true,mode:0o700});
await writeFile(join(out,subject+"-refusals.json"),JSON.stringify(report,null,2)+"\n",{mode:0o600});
console.log(JSON.stringify({subject,checks:results.length,originalWorking:true}));
