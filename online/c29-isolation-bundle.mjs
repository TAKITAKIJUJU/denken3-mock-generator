// Offline test harness only. Never prepares a live upload.
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";
import assert from "node:assert/strict";
const [previous,output,...extra]=process.argv.slice(2);
assert(previous&&output&&!extra.length,"usage: c29-isolation-bundle.mjs c28-candidate-dir fresh-output-dir");
const read=async f=>JSON.parse(await readFile(join(previous,f),"utf8"));
const digest=x=>createHash("sha256").update(x).digest("hex");
const inventory=m=>Object.fromEntries(Object.keys(m).sort().map(k=>[k,digest(m[k])]));
const [modules,metadata]=await Promise.all([read("modules.json"),read("metadata.json")]);
const before=inventory(modules);
assert.equal(digest(JSON.stringify(before)),process.env.C28_MODULES_SHA256);
assert.equal(Object.keys(before).length,31);
assert.equal(metadata.main_module,"entry.mjs");
assert(metadata.bindings.every(x=>x.type==="inherit"));
modules["owner/contracts.mjs"]=await readFile(new URL("./contracts.mjs",import.meta.url),"utf8");
const hashes=inventory(modules);
assert.deepEqual(Object.keys(hashes).filter(k=>before[k]!==hashes[k]),["owner/contracts.mjs"]);
const report={fixtureOnly:true,changed:["owner/contracts.mjs"],modules:Object.keys(hashes).length,previous:digest(JSON.stringify(before)),current:digest(JSON.stringify(hashes))};
await mkdir(output,{mode:0o700});
for(const [name,body] of Object.entries({"modules.json":modules,"sha256.json":hashes,"metadata.json":metadata,"report.json":report}))
  await writeFile(join(output,name),JSON.stringify(body)+"\n",{mode:0o600,flag:"wx"});
console.log(JSON.stringify(report));
