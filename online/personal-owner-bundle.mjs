// Offline only. Run at online/ or supply ONLINE_DIR. Inputs are operator
// backups; output contains code only plus inherit references, never keys.
// Keep live guest graph intact. Authorize owner-v1 only through the original
// private session check, a stable owner identity and the D1 head.
import {readFile,mkdir,writeFile} from "node:fs/promises";
import {createHash} from "node:crypto";
import {execFileSync} from "node:child_process";
import {join,resolve} from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import assert from "node:assert/strict";
const [before,record,overlayPath,dest,...extra]=process.argv.slice(2);
const root=resolve(process.env.ONLINE_DIR||fileURLToPath(new URL(".",import.meta.url)));
const hash=b=>createHash("sha256").update(b).digest("hex");
const json=async path=>JSON.parse(await readFile(path,"utf8"));
const check=(ok,why)=>{if(!ok) throw Error(why)};
const sorted=obj=>Object.fromEntries(Object.keys(obj).sort().map(k=>[k,obj[k]]));
const digests=f=>sorted(Object.fromEntries(Object.entries(f).map(([n,b])=>[n,hash(b)])));
const stamp=f=>hash(JSON.stringify(digests(f)));
if(!dest||extra.length) throw Error("usage: node personal-owner-bundle.mjs live.json restore-record.json overlay-dir new-output");
const {files}=await json(before);
const {latest,id,activated,bindings,runtime,files:expected}=await json(record);
check(latest===id&&activated.length===1&&activated[0].version_id===id&&activated[0].percentage===100,"active/latest divergence");
check(stamp(files)===process.env.ACTIVE_MODULES_SHA256&&JSON.stringify(digests(files))===JSON.stringify(sorted(expected)),"live bundle changed");
check(Object.keys(files).every(n=>/^[a-z0-9-]+\.mjs$/.test(n))&&files["entry.mjs"].startsWith('import {guestHandler} from "./guest-entry.mjs";export default guestHandler('),"unexpected modules");
const b=Object.fromEntries(bindings.map(x=>[x.name,x]));
check(Object.keys(b).length===bindings.length&&b.HOST.text==="cbt.tshr-admin.com"&&b.PERSONAL_OWNER.text==="yes"&&b.GUEST_READY.text==="yes"&&
 b.CATALOG.text!==b.GUEST_CATALOG.text&&b.DB.id!==b.GUEST_DB.id&&b.BANK.bucket_name!==b.GUEST_BANK.bucket_name&&
 !b.LOCAL_STUDY&&!b.PERSONAL_UNTIL&&!b.PERSONAL_STUDY_MODE&&!b.PERSONAL_STUDY_PIN,"not an owner pre-cutover configuration");
check(bindings.filter(x=>x.type==="secret_text").map(x=>x.name).sort().join(",")==="PERSONAL_HISTORY_KEY,PERSONAL_KEY","unexpected secret set");
check(runtime.limits?.cpu_ms===250&&runtime.compatibility_date==="2026-07-30"&&runtime.usage_model==="standard","unexpected runtime");
const pin=(await readFile(join(overlayPath,"overlay.sha256"),"utf8")).trim().split(/\s+/)[0];
check(/^[0-9a-f]{64}$/.test(pin)&&pin===process.env.OVERLAY_SHA256,"untrusted overlay");
const raw=await readFile(join(overlayPath,"objects",pin));
const link=JSON.parse(raw);
check(hash(raw)===pin&&link.catalog===b.CATALOG.text&&link.schema==="personal-overlay-v1","wrong base or overlay");
const {runtimeModules}=await import(pathToFileURL(join(root,"personal-test-runtime.mjs")));
const modules={"entry.mjs":files["entry.mjs"],...files};
for(const n of runtimeModules) modules["owner/"+n+".mjs"]=await readFile(join(root,n+".mjs"),"utf8");
const sameAuth=s=>s.slice(s.indexOf("const hash="),s.indexOf("export function personalHandler("));
check(sameAuth(modules["owner/personal-entry.mjs"])===sameAuth(files["personal-entry.mjs"])&&sameAuth(files["personal-entry.mjs"]).includes("async function hasPrivateSession"),"identity change");
const [page,csp]=JSON.parse(execFileSync(process.env.PYTHON||"python3",["-c",
 "from denken3.personal_web import _page; import json; page,csp=_page(public_online=True); print(json.dumps([page.decode(),csp]))"],
 {cwd:resolve(root,".."),encoding:"utf8",stdio:["ignore","pipe","pipe"]}));
const script=page.match(/<script>([\s\S]*?)<\/script>/)?.[1];
check(script&&csp.includes("sha256-"+createHash("sha256").update(script).digest("base64"))&&csp.includes("connect-src 'self'")&&!page.includes('id="offline"'),"owner page CSP mismatch");
modules["personal-entry.mjs"]='import {personalHandler as owner,hasPrivateSession} from "./owner/personal-entry.mjs";\nexport {hasPrivateSession};\nexport function personalHandler(_guestPage,_guestCsp,{retireSource}){return owner('+JSON.stringify(page)+','+JSON.stringify(csp)+',{retireSource,retireAuthored:true});}\n';
const kept=Object.keys(files).filter(k=>k!=="personal-entry.mjs");
check(kept.every(k=>files[k]===modules[k]),"guest delta");
const metadata={main_module:"entry.mjs",...runtime,compatibility_flags:runtime.compatibility_flags??[],bindings:[
 ...bindings.map(({name})=>({name,type:"inherit"})),
 {name:"PERSONAL_STUDY_MODE",type:"plain_text",text:"owner-v1"},
 {name:"PERSONAL_STUDY_PIN",type:"plain_text",text:pin}],
 annotations:{"workers/message":"C27 owner-only additive catalog; activation gated by D1"}};
const report={predecessor:stamp(files),candidate:stamp(modules),originalModules:Object.keys(files).length,guestAndMainByteExact:kept.length,
 ownerModules:runtimeModules.length,entry:"entry.mjs",changedOriginalModules:["personal-entry.mjs"],authFunctionUnchanged:true,
 runtime,activeIsLatest:true,inherited:bindings.length,additionalBindings:2,gate:"inactive until guarded D1 head matches",deployed:false};
await mkdir(dest,{mode:0o700});
for(const [f,v] of Object.entries({"modules.json":modules,"metadata.json":metadata,"report.json":report,"sha256.json":digests(modules)}))
 await writeFile(join(dest,f),JSON.stringify(v)+"\n",{mode:0o600,flag:"wx"});
console.log(JSON.stringify(report));
