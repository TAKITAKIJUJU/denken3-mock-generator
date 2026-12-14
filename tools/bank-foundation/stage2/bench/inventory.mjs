import assert from "node:assert/strict";
import {writeFile} from "node:fs/promises";
import {subjects,realFixture,moduleHash} from "./fixture-host.mjs";
import {inventory} from "./diversity.mjs";
const [online,empirical,releaseRoot,privateBank,ledger,powerLedger,out,privateOut]=process.argv.slice(2);
assert(out,"ONLINE EMPIRICAL RELEASE_ROOT BANK LEDGER CORRECTED_POWER_LEDGER OUT_JSON [NEW_PRIVATE_QUEUE]");
const result={schema:"d-bench/inventory-v1",node:process.version,offline:true,
  selectorHash:await moduleHash(online,"empirical-d"),runtimeHash:await moduleHash(online,"empirical-runtime"),
  dimensions:["item","family","originRef","ancestor"],
  overlap:"larger of two directional counts of distinct displayed positions related by any matching dimension",
  cutoff:"all integer counts; no equal weighting of historical papers and no runtime parameter change",
  role:"enumeration of existing approved candidate combinations only, not approval and not a count of novel exams",
  subjects:{}};
const gaps=[];
for(const subject of subjects){
  const f=await realFixture({subject,online,empirical,releaseRoot,privateBank,ledger,powerLedger});
  const {report,privateRows}=inventory(f);result.subjects[subject]=report;gaps.push(...privateRows);
  console.log(JSON.stringify({subject,approved:report.approved,families:report.uniqueFamilies,forms:report.overall.n,
    familySets:report.overall.familySets,gaps:report.positionsByGap,
    frontier:report.overall.frontier?.filter((x,i,xs)=>i===0||x.exact!==xs[i-1].exact).map(x=>[x.cap,x.exact])}));
}
result.total=Object.values(result.subjects).reduce((n,s)=>n+s.approved,0);
result.status=Object.values(result.subjects).every(s=>s.reachable===s.approved&&
  [s.overall,...s.profiles.map(x=>x.frontier),...Object.values(s.scored)].every(r=>r.status==="PASS"))?"PASS":"HOLD";
await writeFile(out,JSON.stringify(result,null,2)+"\n",{mode:0o600});
if(privateOut)await writeFile(privateOut,JSON.stringify(gaps,null,2)+"\n",{mode:0o600,flag:"wx"});
