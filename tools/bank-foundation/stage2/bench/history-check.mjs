// Diagnostic for the existing 14 day / four paper adapter. No production
// traffic or attempts. Uses actual reviewed immutable materials, no answers
// in the output. History is simulated locally, not a read from user history.
import assert from "node:assert/strict";
import {writeFile} from "node:fs/promises";
import {realFixture,subjects,selectorInput,exposure,seed,token,vector,vectorKey,moduleHash} from "./fixture-host.mjs";
const [online,empirical,releaseRoot,privateBank,ledger,powerLedger,out,expect="wired"]=process.argv.slice(2);
assert(out&&["wired","dropped","observe"].includes(expect),"ONLINE EMPIRICAL RELEASE_ROOT BANK LEDGER CORRECTED_POWER_LEDGER OUT_JSON [wired|dropped|observe]");
const result={schema:"d-bench/history-v1",node:process.version,offline:true,expect,seedNamespace:"D-history-v1",
  selectorHash:await moduleHash(online,"empirical-d"),runtimeHash:await moduleHash(online,"empirical-runtime"),
  generatorHash:await moduleHash(online,"personal-generation"),subjects:{}};
for(const subject of subjects){
  const f=await realFixture({subject,online,empirical,releaseRoot,privateBank,ledger,powerLedger});
  const seq=[],r=result.subjects[subject]={inputs:0,offlineRuntimeBuilds:0,opportunities:0,directReductions:0,
    matchedSelector:0,matchedPreviousOnly:0,other:0,displayed:0,previousOnlySeen:0,runtimeSeen:0,directSeen:0,
    sameProfileAndCategory:0,distinctTestSeeds:48,materialCount:f.candidates.length,manifest:f.manifest};
  // Use the exact same chronological prefix for both arms. At t+1, append
  // the direct-MRV reference result, irrespective of the adapter under test.
  for(let i=0;i<r.distinctTestSeeds;i++){
    const n=seed(result.seedNamespace+"-"+subject,i);
    const recent=seq.slice(0,4);
    const previous=f.d.composeEmpiricalD(selectorInput(f,n,recent,{recentDigests:[]}));
    const direct=f.d.composeEmpiricalD(selectorInput(f,n,recent));
    assert.equal(previous.stage,"ready");assert.equal(direct.stage,"ready");
    const run=await f.run(n,recent);
    r.inputs++;r.offlineRuntimeBuilds++;
    const actual=run.empirical.items,observed=vectorKey(actual);
    assert.equal(run.empirical.profile,direct.profileId);assert.equal(direct.profileId,previous.profileId);
    assert.deepEqual(direct.rows.map(token),previous.rows.map(token));
    assert.deepEqual(direct.rows.map(token),actual.map(x=>token(f.byDigest.get(x))));
    assert.equal(run.maximum,100);assert.equal(run.rows.length,direct.rows.length);
    assert.deepEqual(run.empirical.realized,direct.realized);
    r.sameProfileAndCategory++;
    const a=vectorKey(vector(previous)),b=vectorKey(vector(direct));
    if(a!==b)r.opportunities++;
    if(observed===b)r.matchedSelector++;
    if(observed===a)r.matchedPreviousOnly++;
    if(observed!==a&&observed!==b)r.other++;
    const p=exposure(f,vector(previous),recent).any,t=exposure(f,vector(direct),recent).any;
    assert(t<=p);assert.equal(t,direct.recency.overlap);
    r.previousOnlySeen+=p;r.directSeen+=t;r.runtimeSeen+=exposure(f,actual,recent).any;
    r.directReductions+=+(t<p);r.displayed+=actual.length;
    seq.unshift(vector(direct));
  }
  console.log(JSON.stringify({subject,...r,manifest:undefined}));
}
result.mode=Object.values(result.subjects).some(x=>x.opportunities>0)?
  Object.values(result.subjects).every(x=>x.matchedSelector===x.inputs)?"wired":
    Object.values(result.subjects).every(x=>x.matchedPreviousOnly===x.inputs)?"dropped":"unexpected":"inconclusive";
result.status=result.mode==="wired"?"PASS":result.mode==="inconclusive"?"HOLD":"FAIL";
await writeFile(out,JSON.stringify(result,null,2)+"\n",{mode:0o600});
console.log(JSON.stringify({mode:result.mode,status:result.status}));
if(expect!=="observe")assert.equal(result.mode,expect);
