// Offline C28 build. Input is the exact active C27 module pack, never a
// synthetic guest/owner catalogue or a binding containing a secret.
import {readFile,mkdir,writeFile} from "node:fs/promises";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import {join,resolve} from "node:path";
import {createHash} from "node:crypto";

const [before, oldMetadata, output, ...extra] = process.argv.slice(2);
const root = resolve(process.env.ONLINE_DIR || fileURLToPath(new URL(".",import.meta.url)));
const check=(yes,why)=>{if(!yes)throw Error(why);};
check(before&&oldMetadata&&output&&!extra.length,"usage: unified-entry-bundle C27-modules.json C27-metadata.json fresh-output-dir");
const read=async f=>JSON.parse(await readFile(f,"utf8"));
const sha=b=>createHash("sha256").update(b).digest("hex");
const inventory=modules=>Object.fromEntries(Object.entries(modules).sort(([a],[b])=>a<b?-1:a>b?1:0).map(([k,b])=>[k,sha(b)]));
const prev=await read(before), previousMetadata=await read(oldMetadata), previous=inventory(prev);
const priorSeal=sha(JSON.stringify(previous));
check(Object.keys(prev).length===30 && priorSeal===process.env.ACTIVE_MODULES_SHA256 &&
  Object.keys(prev).every(k=>/^(?:owner\/)?[a-z0-9-]+\.mjs$/.test(k)),"unexpected C27 module graph or missing independent pin");
check(previousMetadata.main_module==="entry.mjs"&&previousMetadata.compatibility_date==="2026-07-30"&&
  previousMetadata.limits?.cpu_ms===250&&previousMetadata.usage_model==="standard","runtime contract changed");
check(prev["entry.mjs"].startsWith('import {guestHandler} from "./guest-entry.mjs";export default guestHandler(') &&
  prev["personal-entry.mjs"].includes('import {personalHandler as owner,hasPrivateSession} from "./owner/personal-entry.mjs";'),
  "C27 delegate contract");
const oldBindings=previousMetadata.bindings;
const names=oldBindings?.map(x=>x.name) || [];
const required=["API_LIMIT","BANK","CATALOG","DB","GUEST_API_LIMIT","GUEST_BANK","GUEST_CATALOG","GUEST_DB","GUEST_READY","GUEST_START_LIMIT","GUEST_TOTAL_LIMIT","HOST","PERSONAL_HISTORY_KEY","PERSONAL_KEY","PERSONAL_OWNER","START_LIMIT","PERSONAL_STUDY_MODE","PERSONAL_STUDY_PIN"];
check(names.length===required.length&&required.every(k=>names.includes(k))&&
  oldBindings.every(b=>b.type==="inherit" || b.type==="plain_text"&&["PERSONAL_STUDY_MODE","PERSONAL_STUDY_PIN"].includes(b.name)),"unsafe binding inventory");
const [page,csp]=JSON.parse(execFileSync(process.env.PYTHON||"python3",["-c",
  "from denken3.personal_web import _page; import json; page,csp=_page(public_online=True, unified_entry=True); print(json.dumps([page.decode(),csp]))"],
  {cwd:resolve(root,".."),encoding:"utf8",stdio:["ignore","pipe","pipe"]}));
const inline=page.match(/<script>([\s\S]*?)<\/script>/)?.[1];
check(inline&&page.includes("data-cbt-unified")&&page.includes('href="/private-login"')&&!page.includes('id="offline"')&&
  csp.includes("sha256-"+createHash("sha256").update(inline).digest("base64")),"unexpected shell/CSP");
const modules={...prev,
  "entry.mjs":'import {guestHandler} from "./guest-entry.mjs";\nimport {hasPrivateSession} from "./personal-entry.mjs";\nimport {unifiedHandler} from "./unified-entry.mjs";\nexport default unifiedHandler(guestHandler('+JSON.stringify(page)+','+JSON.stringify(csp)+',{retireSource:true}),hasPrivateSession);\n',
  "personal-entry.mjs":'import {personalHandler as owner,hasPrivateSession} from "./owner/personal-entry.mjs";\nexport {hasPrivateSession};\nexport function personalHandler(page,csp,{retireSource}){return owner(page,csp,{retireSource,retireAuthored:true});}\n',
  "unified-entry.mjs":await readFile(join(root,"unified-entry.mjs"),"utf8")};
const hashes=inventory(modules);
const changed=Object.keys(previous).filter(k=>previous[k]!==hashes[k]);
check(changed.sort().join(",")==="entry.mjs,personal-entry.mjs","server-side authority or material behavior changed");
const metadata={main_module:"entry.mjs",compatibility_date:previousMetadata.compatibility_date,
  compatibility_flags:previousMetadata.compatibility_flags??[],usage_model:previousMetadata.usage_model,limits:previousMetadata.limits,
  bindings:names.map(name=>({type:"inherit",name})),
  annotations:{"workers/message":"C28 unified CBT entry; unchanged authority, bindings and catalogues"}};
const report={predecessor:priorSeal,candidate:sha(JSON.stringify(hashes)),sameOriginalModules:28,
  changedOriginalModules:changed,addedModules:["unified-entry.mjs"],shellSha:sha(page),bindingsInherited:names.length,deployed:false};
await mkdir(output,{mode:0o700});
for(const [file,data] of Object.entries({"modules.json":modules,"metadata.json":metadata,"sha256.json":hashes,"report.json":report}))
  await writeFile(join(output,file),JSON.stringify(data)+"\n",{flag:"wx",mode:0o600});
console.log(JSON.stringify(report));
