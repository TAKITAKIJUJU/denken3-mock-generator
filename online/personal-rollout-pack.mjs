// Offline only; write a new private directory. No calls to Cloudflare.
// CATALOG, SETS_PIN and BANK_PIN must be independently supplied trust pins.
import {prepareOverlay} from "./personal-study.mjs";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {createHash} from "node:crypto";
import assert from "node:assert/strict";
const [base,setsPath,bankPath,destination,...more]=process.argv.slice(2);
const {CATALOG:catalog,SETS_PIN:setsPin,BANK_PIN:bankPin,
  STUDY_EVIDENCE_FILE:evidencePath,STUDY_EVIDENCE_PIN:evidencePin}=process.env;
const sum=b=>createHash("sha256").update(b).digest("hex");
const read=async f=>JSON.parse(await readFile(f,"utf8"));
try{
  assert(destination&&!more.length&&/^[a-f0-9]{64}$/.test(catalog));
  const bytes=await readFile(base);
  assert(sum(bytes)===catalog);
  assert(Boolean(evidencePath)===Boolean(evidencePin),"evidence path and independent pin must be supplied together");
  const result=await prepareOverlay({legacy:JSON.parse(bytes),catalog,setsPin,bankPin,
    sets:await read(setsPath),bank:await read(bankPath),
    ...(evidencePath?{evidence:await read(evidencePath),evidencePin}:{})});
  await mkdir(destination,{mode:0o700});
  const dir=join(destination,"objects");
  await mkdir(dir,{mode:0o700});
  for(const [key,data] of result.objects){
    assert(sum(data)===key);
    const path=join(dir,key);
    await writeFile(path,data,{mode:0o600,flag:"wx"});
    assert(sum(await readFile(path))===key);
  }
  await writeFile(join(destination,"overlay.sha256"),result.pin+"\n",{mode:0o600,flag:"wx"});
  console.log(JSON.stringify({verified:result.objects.size,counts:result.counts,activated:false}));
}catch{
  console.error("Private overlay preparation stopped. Discard incomplete staging; verify base, evidence, IDs and grants.");
  process.exitCode=1;
}
