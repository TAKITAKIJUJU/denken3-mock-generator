// Build a local isolated candidate on the exact pinned C28 graph.
// Does not access production or emit a deploy command.
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {dirname,join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import assert from "node:assert/strict";
const [input,output,...extra]=process.argv.slice(2);
assert(input&&output&&!extra.length,"usage: c30-isolation-bundle.mjs C28-candidate-dir fresh-output-dir");
const root=dirname(fileURLToPath(import.meta.url));
const digest=x=>createHash("sha256").update(x).digest("hex");
const inventory=m=>Object.fromEntries(Object.keys(m).sort().map(k=>[k,digest(m[k])]));
const modules=JSON.parse(await readFile(join(input,"modules.json"),"utf8"));
const metadata=JSON.parse(await readFile(join(input,"metadata.json"),"utf8"));
const old=inventory(modules);
assert.equal(Object.keys(old).length,31);
assert.equal(digest(JSON.stringify(old)),process.env.C28_MODULES_SHA256);
assert.equal(metadata.main_module,"entry.mjs");
assert(metadata.bindings.every(x=>x.type==="inherit"));
const [page,csp]=JSON.parse(execFileSync(process.env.PYTHON||"python3",["-c",
  "from denken3.personal_web import _page; import json; page,csp=_page(public_online=True, unified_entry=True, formal_modes=True); print(json.dumps([page.decode(),csp]))"],
  {cwd:resolve(root,".."),encoding:"utf8",stdio:["ignore","pipe","pipe"]}));
const inline=page.match(/<script>([\s\S]*?)<\/script>/)?.[1];
assert(inline&&csp.includes("sha256-"+createHash("sha256").update(inline).digest("base64")));
async function replace(names, prefix=""){
  for(const name of names)modules[prefix+name+".mjs"]=await readFile(join(root,name+".mjs"),"utf8");
}
await replace(["guest-entry","worker","past-history","plans","contracts","unified-entry"]);
await replace(["personal-entry","owner-natural","worker","past-history","plans","contracts","personal-generation","empirical-d","empirical-runtime"],"owner/");
modules["personal-entry.mjs"]='import {personalHandler as owner,hasPrivateSession} from "./owner/personal-entry.mjs";\nexport {hasPrivateSession};\nexport function personalHandler(page,csp,{retireSource,formalModes}){return owner(page,csp,{retireSource,retireAuthored:true,formalModes});}\n';
modules["entry.mjs"]='import {guestHandler} from "./guest-entry.mjs";\nimport {hasPrivateSession} from "./personal-entry.mjs";\nimport {unifiedHandler} from "./unified-entry.mjs";\nexport default unifiedHandler(guestHandler('+JSON.stringify(page)+','+JSON.stringify(csp)+',{retireSource:true,formalModes:true}),hasPrivateSession,{formalModes:true});\n';
const hashes=inventory(modules);
const report={isolated:true,c28:digest(JSON.stringify(old)),candidate:digest(JSON.stringify(hashes)),shellSha:digest(page),changed:Object.keys(hashes).filter(k=>hashes[k]!==old[k])};
await mkdir(output,{mode:0o700});
for(const [name,body] of Object.entries({"modules.json":modules,"metadata.json":metadata,"sha256.json":hashes,"report.json":report}))
  await writeFile(join(output,name),JSON.stringify(body)+"\n",{mode:0o600,flag:"wx"});
console.log(JSON.stringify(report));
