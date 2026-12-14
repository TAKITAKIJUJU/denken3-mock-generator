// Private, offline compiler. Accepts already independently reviewed material
// only. It does NOT grant approval, deploy, alter earlier pins or touch D1.
import assert from "node:assert/strict";
import {mkdir,mkdtemp,writeFile,readFile,rename,stat} from "node:fs/promises";
import {join,resolve,dirname} from "node:path";
import {sha,hex,data,raw,context,verifyObservation,validateMaterial,verifyCandidates,enumerate,bucket,sig} from "./multi-lib.mjs";
const [online,base,bank,dest,specPath,ledgerPath]=process.argv.slice(2);
assert(specPath,"usage: node merge-multiple.mjs ONLINE BASE_PACKET PRIVATE_BANK OUTPUT SPEC.json [LEDGER.json]");
const output=resolve(dest),spec=await data(specPath),jobs=Array.isArray(spec)?spec:[spec];
assert(jobs.length>0&&jobs.length<=7);
assert(!(await stat(output).catch(e=>{if(e.code!=="ENOENT")throw e;})),"output must be new");
const ctx=await context(online,base,bank,ledgerPath);
const {catalog,cat,m,a,d,rules,subject,pins,store,ledger,ledgerHash,runtime,contract}=ctx;
const live=runtime.releaseFor(cat,catalog)[subject];
assert(live&&live.manifest===pins.manifest&&live.admission===pins.admission&&live.until===pins.until,"baseline not the currently pinned pair");
const prior=enumerate(ctx);
assert.equal(prior.compositions.size,a.compositionCount);
const profiles=m.profiles.slice(),candidates=[],proofs=[],evidence=[],counts={},held=[];
let authoring;
const scope=(c,proof,profileIds,item)=>{
  const ancestor=validateMaterial(contract,c,item,rules,ledger);
  const extra={profileIds,...(ancestor?{ancestor}:{})};
  const scoped={...c,...extra},approved={...proof,...extra};
  for(const id of profileIds){
    const p=profiles.find(p=>p.id===id);assert(p);
    const slot=p.slots.find(s=>s.number===scoped.targetNumber);
    assert(d.matchesObservedSlot(scoped,p,slot),"approved candidate does not match proposed slot");
  }
  assert(d.proofMatches(scoped,approved,rules),"invalid proof descriptors");
  candidates.push(scoped);proofs.push(approved);
};
for(const c of m.candidates){
  const ids=c.profileIds||[m.profiles[0].id];
  assert(c.profileIds||m.profiles.length===1);
  scope(c,ctx.admitted.get(c.digest),ids,JSON.parse(store.get(c.digest)));
}
const yes=["primaryVerified","keyVerified","displayVerified","ownerRights","explanationVerified","similarityVerified"];
const carry=[...yes,"reviewer","guestRights","specialistEvidence","rightsEvidence","primaryEvidence","originalEvidence",
  "currentLegalVerified","originalLegalVerified","candidateSha256"];
for(const j of jobs){
  const {supply,review:reviewPath,reviewer,profile:profilePath,profileId}=j;
  const reviewBytes=await readFile(reviewPath),reviewSHA256=sha(reviewBytes),review=JSON.parse(reviewBytes);
  // Require an independently communicated approval digest, not a reviewer
  // name or 'true' flag supplied in the candidate archive.
  assert(hex(j.reviewSHA256)&&j.reviewSHA256===reviewSHA256,"review file not pinned by operator");
  assert(reviewer&&reviewer===review.reviewer&&review.subject===subject&&review.profileId===profileId);
  assert(!/^qa(?:-|$)/.test(reviewer)&&["owner-only","authenticated-owner-personal-only"].includes(review.scope));
  assert(review.byDigest&&!Array.isArray(review.byDigest)&&review.profileVerified===true);
  const profileBytes=await readFile(profilePath);
  assert.equal(sha(profileBytes),review.profileSha256,"observed profile file not independently verified");
  const f=JSON.parse(profileBytes),ps=(Array.isArray(f)?f:[f]).filter(p=>p.id===profileId);
  assert.equal(ps.length,1);
  const [p]=ps;verifyObservation(ctx,p);
  const old=profiles.find(x=>x.id===p.id);
  if(old)assert.deepEqual(old,p,"cannot replace profile with same ID");
  else profiles.push(p);
  assert(runtime.comparablePapers(profiles,rules),"unapproved scenario");
  const listed=await data(join(supply,"candidates.json"));verifyCandidates(listed);
  assert(Object.keys(review.byDigest).every(k=>listed.some(c=>c.digest===k)),"unexpected digest in review");
  let count=0;
  for(const c of listed){
    const q=review.byDigest[c.digest];
    if(!q||q.holds?.length||!yes.every(k=>q[k]===true)){
      held.push({profileId,id:c.id,why:q?"hold_or_missing_verification":"not_reviewed"});continue;
    }
    assert(!c.profileIds&&!c.ancestor,"candidate cannot self-assign scope");
    assert.equal(c.subject,subject);
    assert.equal(q.candidateSha256,await contract.fingerprint(c),"candidate descriptor changed after review");
    assert(q.reviewer===reviewer&&q.producer===c.producer&&q.producer&&reviewer!==c.producer);
    assert(q.subject===subject&&q.digest===c.digest&&q.targetNumber===c.targetNumber&&q.category===c.category&&q.guestRights===false);
    assert(hex(q.specialistEvidence)&&hex(q.rightsEvidence)&&hex(q[c.category==="N"?"originalEvidence":"primaryEvidence"]));
    if(subject==="law")assert(q.currentLegalVerified===true&&(c.category==="N"||q.originalLegalVerified===true));
    const b=await raw(supply,c.digest),item=JSON.parse(b);
    assert(!store.has(c.digest)&&!candidates.some(x=>x.id===c.id),"duplicate approved item");
    const proof={...c,...Object.fromEntries(carry.filter(k=>Object.hasOwn(q,k)).map(k=>[k,q[k]])),
      signature:d.profileKey(c),versions:await contract.versions(item.row,rules)};
    scope(c,proof,[profileId],item);store.set(c.digest,b);
    count++;counts[c.category]=(counts[c.category]||0)+1;
  }
  assert(count>0,"no approved additions");
  if(j.jobCommitment!==undefined||review.jobCommitment!==undefined){
    assert(!authoring&&hex(j.jobCommitment)&&j.jobCommitment===review.jobCommitment,"work order binding mismatch");
    authoring={jobCommitment:j.jobCommitment,reviewSHA256};
  }
  evidence.push({profileId,profileSha256:review.profileSha256,reviewSHA256,count});
}
verifyCandidates(candidates);
const manifestObj={...m,profiles,candidates};
const admitted=new Map(proofs.map(p=>[p.digest,p]));
const final=enumerate(ctx,manifestObj,admitted);
assert(final.candidateIds.size===candidates.length,"unreachable supply; no release");
assert(final.compositions.size>prior.compositions.size&&[...prior.compositions.keys()].every(x=>final.compositions.has(x)),
       "old compositions lost or no net real improvement");
for(const [id,p] of final.profiles)assert(p.sets.size>0,id+": joint shortage");
const save=o=>{
  const b=Buffer.from(JSON.stringify(o)),h=sha(b);assert(b.length<=2*1024*1024);
  store.set(h,b);return h;
};
const manifest=save(manifestObj);
const old={...a};delete old.authoring; // a stale work order can never authorize a new release
const assemblyEvidence=sha(JSON.stringify({base:pins.admission,manifest,ledgerHash,evidence,
    configurations:[...final.compositions.keys()].sort().map(sha)}));
const admission=save({...old,manifest,proofs,compositionCount:final.compositions.size,assemblyEvidence,
  profileEvidence:sha(JSON.stringify([a.profileEvidence,ledgerHash,evidence])),
  ...(authoring?{authoring}:{})});
const tag={manifest,admission,until:pins.until,qaOnly:false};
const hydrated=new Set();
for(let i=0;i<4096&&hydrated.size<profiles.length;i++){
  const seed=parseInt(sha("merge-verify-"+i).slice(0,8),16);
  const trial=d.composeEmpiricalD({profiles,rules,candidates,admitted,seed});
  assert(trial.stage==="ready"&&!trial.alternative&&final.compositions.has(sig(trial.rows)));
  if(!hydrated.has(trial.profileId)){
    const plan=await runtime.buildEmpirical({bucket:bucket(store),release:{...tag,catalog},subject,rules,seed,label:"QA"});
    assert.equal(plan.empirical.profile,trial.profileId);assert.equal(plan.maximum,100);
    hydrated.add(trial.profileId);
  }
}
assert.equal(hydrated.size,profiles.length,"scenario not reached");
await mkdir(dirname(output),{recursive:true,mode:0o700});
const staging=await mkdtemp(output+".pending-");
await mkdir(join(staging,"objects"),{mode:0o700});
for(const [h,b] of store){
  await writeFile(join(staging,"objects",h),b,{mode:0o600,flag:"wx"});await raw(staging,h);
}
await writeFile(join(staging,"pins.json"),JSON.stringify(tag),{mode:0o600,flag:"wx"});
const outcome={subject,profiles:profiles.map(x=>x.id),prior:prior.compositions.size,current:final.compositions.size,
  admittedAdditions:counts,held,total:candidates.length,evidence,ledgerHash,assemblyEvidence,workBound:Boolean(authoring)};
await writeFile(join(staging,"merge-evidence.json"),JSON.stringify(outcome,null,2)+"\n",{mode:0o600,flag:"wx"});
await rename(staging,output);
console.log(JSON.stringify({...outcome,held:held.length,evidence:undefined,ledgerHash:undefined,assemblyEvidence:undefined}));
