// Test runner only. No credential loading, deployment API, persistent DB, or production
// import of this file. Only the local fixture reader replaces the release reader. All
// offers, sessions, mode translation, frozen plans, scoring and review use the real modules.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import {privateRuntime,runtimeModules} from "./personal-test-runtime.mjs";
import {canonicalBytes,fingerprint} from "./contracts.mjs";
import {buildEmpirical,originalMockReleases} from "./empirical-runtime.mjs";
import {originalRows} from "./v25-original-row-input.mjs";
const read=n=>readFile(new URL(n,import.meta.url),"utf8");
const scope="local-rehearsal-never-authorized";
export async function setupLocalB(doc,{allowFixture=true}={}){
  const {subject,packets,digests,rules,choices,facts}=await originalRows(doc);
  const owner={schema:2,personal:{purpose:"denken3-owner-only-v1"},members:{},pools:[],retained:[],enemies:[],courses:[{mode:"D",rules,keys:[]}]};
  const pin=await fingerprint(owner),objects=new Map(packets);
  const put=async x=>{const k=await fingerprint(x);objects.set(k,canonicalBytes(x));return k;};
  const manifest=await put({scope,subject,rules:await fingerprint(rules),digests});
  // Never describe candidates as approved, reviewed for rights or independently
  // calibrated. The real reader must refuse BOTH the binding and its objects.
  const until=Math.floor(Date.now()/1000)+1800,admission=await put({scope,manifest,productionEligible:false});
  const binding=JSON.stringify({scope,catalog:pin,subject,manifest,admission,until});
  const release={catalog:pin,manifest,admission,until};
  assert.deepEqual(originalMockReleases(owner,pin,binding),{});
  const bucket={get:async k=>{const v=objects.get(k.slice(7));return v?{size:v.byteLength,arrayBuffer:async()=>v}:null;}};
  await assert.rejects(buildEmpirical({bucket,release,rules,subject,seed:1,label:"",originalMock:true}),/HOLD/);
  objects.set(pin,canonicalBytes(owner));
  const [page,policy]=JSON.parse(execFileSync(process.env.PYTHON||"python3",["-c",
    "from denken3.personal_web import _page; import json; h,c=_page(public_online=True,unified_entry=True,formal_modes=True); print(json.dumps([h.decode(),c]))"],
    {cwd:fileURLToPath(new URL("../",import.meta.url)),encoding:"utf8",maxBuffer:8*1024*1024}));
  const modules={};
  modules["entry.mjs"]='import {personalHandler,hasPrivateSession} from "./personal-entry.mjs";import {unifiedHandler} from "./unified-entry.mjs";export default unifiedHandler(personalHandler('+JSON.stringify(page)+','+JSON.stringify(policy)+',{formalModes:true}),hasPrivateSession,{formalModes:true});';
  for(const n of [...runtimeModules,"unified-entry"])modules[n+".mjs"]=await read(n+".mjs");
  // Dependency injection in Miniflare's in-memory module graph only. No
  // production file, pin registry or authentication/grading code is edited.
  if(allowFixture){
    modules["native-empirical-runtime.mjs"]=modules["empirical-runtime.mjs"];
    modules["v25-local-fixture-config.mjs"]="export const cfg="+JSON.stringify({
      subject,pin,binding,manifest,admission,until,choices,facts,rulesHash:await fingerprint(rules)})+";";
    modules["empirical-runtime.mjs"]=await read("./v25-formal-b-fixture-reader.mjs");
  }
  const app=await privateRuntime({pin,objects,productionModules:modules,originalMock:binding});
  return {...app,subject,rules,choices,facts,formalAdmission:false};
}
