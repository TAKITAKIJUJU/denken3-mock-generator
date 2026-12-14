import assert from "node:assert/strict";
import {writeFile} from "node:fs/promises";
import {moduleHash,subjects,realFixture} from "./fixture-host.mjs";
import {prepare,sampleCases,syntheticFixture,algorithms,benchmark,stress} from "./benchmark.mjs";
const [online,out,empirical,releaseRoot,privateBank,ledger,powerLedger]=process.argv.slice(2);
assert(out&&(!empirical||powerLedger),"ONLINE OUT_JSON [EMPIRICAL RELEASE_ROOT BANK LEDGER CORRECTED_POWER_LEDGER]");
const result={schema:"d-bench/comparison-v1",node:process.version,os:process.platform,arch:process.arch,offline:true,
  selectorHash:await moduleHash(online,"empirical-d"),runtimeHash:await moduleHash(online,"empirical-runtime"),
  sampleCases,real:empirical?"verified-local-packets":"NOT_RUN",comparisons:[],stress:[]};
for(const subject of subjects){
  for(const amount of [...sampleCases.scales,...(empirical?["real"]:[])]){
    const f=prepare(amount==="real"?await realFixture({online,subject,empirical,releaseRoot,privateBank,ledger,powerLedger}):
      await syntheticFixture(online,subject,amount));
    const rows=[];
    for(const h of sampleCases.history)for(const method of algorithms){
      const datum=await benchmark(f,online,method,h);rows.push(datum);result.comparisons.push(datum);
    }
    const evaluated=rows.filter(r=>r.method==="online-mrv");
    assert(evaluated.every(row=>row.status==="PASS"));
    assert(evaluated.every(r=>r.profileAndCategoryTrace===evaluated[0].profileAndCategoryTrace),"recency altered profile or category");
    result.stress.push({subject,amount,results:stress(f)});
    console.log(JSON.stringify({subject,amount,status:"PASS",visits:evaluated.map(r=>r.operations.mrvVisitEntries),
      recencyEntries:evaluated.map(r=>r.operations.recencyPreferEntries)}));
  }
}
result.status="PASS";result.scope="measurement only; no authorization or optimizer certification";
await writeFile(out,JSON.stringify(result,null,2)+"\n",{mode:0o600});
