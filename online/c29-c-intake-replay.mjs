// Offline cross-language contract check. Inputs are independently pinned local
// Python outputs; both can contain protected material. Never commit them.
import {registerStudy} from "./personal-study.mjs";
import {fingerprint} from "./contracts.mjs";
import {readFile} from "node:fs/promises";
import assert from "node:assert/strict";
const [syntheticInput,syntheticPin,realInput,realPin,...rest]=process.argv.slice(2);
assert(syntheticInput&&syntheticPin&&realInput&&realPin&&!rest.length,
  "usage: node c29-c-intake-replay.mjs synthetic.json sha256 real.json sha256");
const bank=[];
for(const [name,path,pin,unique,all] of [["synthetic",syntheticInput,syntheticPin,4,5],["real",realInput,realPin,2,2]]){
  const sets=JSON.parse(await readFile(path,"utf8"));
  const r=await registerStudy({sets,setsPin:pin,bank,bankPin:await fingerprint(bank)});
  assert.deepEqual(r.holds,[]);
  assert.equal(r.counts.sets,unique);
  assert.equal(r.registered,all);
  const pkgs=[...r.objects.values()].map(b=>JSON.parse(new TextDecoder().decode(b))).filter(p=>p.schema==="c-fixed-v2");
  for(const s of sets)assert(pkgs.some(p=>p.packageSha===s.approval.packageSha));
  if(name==="synthetic"){
    assert.equal(r.index.editions.find(e=>e.sitting==="theory:2024:first"&&e.set_id==="one").revision,2);
    assert.equal(r.index.editions.filter(e=>e.sitting==="theory:2024:first").length,2);
    assert(pkgs.some(p=>p.rules.sitting==="law:2024:second"&&p.sourceDay==="2024-04-01"&&p.rules.profile.legal_reference_day==="2026-04-01"));
  }else{
    assert.equal(pkgs.reduce((n,p)=>n+p.rows.length,0),35);
  }
  console.log(JSON.stringify({name,activeSets:r.counts.sets,registeredVersions:r.registered,retainedPackets:pkgs.length,holdCount:r.holds.length}));
}
