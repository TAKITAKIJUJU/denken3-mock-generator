// Actual original mock live CAS content, no production access/mutations.
import fs from "node:fs";import {resolve,dirname} from "node:path";import {fileURLToPath} from "node:url";import {randomUUID,randomBytes,createHash,createHmac} from "node:crypto";import assert from "node:assert/strict";import {Miniflare} from "miniflare";import {ownerSessionCookie} from "./owner-auth.mjs";
const W=resolve(dirname(fileURLToPath(import.meta.url)),"../../../.."),P=resolve(W,"cp28"),root=resolve(P,"../cp25-next/runtime"),L=root+"/cp24/live",read=p=>JSON.parse(fs.readFileSync(p)),sha=b=>createHash("sha256").update(b).digest("hex");
const modules=read(resolve(W,"cp38/build/modules.json")),pin="9236afa693664440844b5e18bc75a7ae6513417558f74e2ea1da9a1abec5f89c";
const bind=Object.fromEntries(read(L+"/deployed-bindings.json").bindings.filter(x=>["OWNER_NATURAL_MOCK_RELEASES","OWNER_NATURAL_V26_RELEASES"].includes(x.name)).map(x=>[x.name,x.text]));
const host="cbt.tshr-admin.com",origin="https://"+host,key=randomBytes(32).toString("hex"),history=randomBytes(32).toString("hex"),pepper=randomBytes(32),pinHash=createHmac("sha256",pepper).update("denken3-owner-pin/v1:12345678").digest("hex");
const session=await ownerSessionCookie({PERSONAL_KEY:key}),cookie=session.slice(0,session.indexOf(";"));const mf=new Miniflare({cf:false,outboundService:()=>new Response("isolated blocked",{status:503}),compatibilityDate:"2026-07-30",modulesRoot:root,modules:Object.entries(modules).map(([name,contents])=>({type:"ESModule",path:resolve(root,name),contents})),bindings:{HOST:host,PERSONAL_OWNER:"yes",PERSONAL_KEY:key,PERSONAL_HISTORY_KEY:history,CATALOG:pin,OWNER_PIN_HASH:pinHash,OWNER_PIN_PEPPER:pepper.toString("hex"),...bind},ratelimits:{API_LIMIT:{simple:{limit:800,period:60},namespace_id:"972179011"},START_LIMIT:{simple:{limit:200,period:60},namespace_id:"972179012"}},d1Databases:{DB:"original-mock-isolated-db",PASSKEY_DB:"original-mock-isolated-auth"},r2Buckets:{BANK:"original-mock-isolated-bank"}});
const rs=[];fs.mkdirSync(resolve(W,"cp38/build/views"),{recursive:true});
try{
 const db=await mf.getD1Database("DB"),pass=await mf.getD1Database("PASSKEY_DB"),bank=await mf.getR2Bucket("BANK");
 await db.batch(read(root+"/owner-schema.json").map(x=>db.prepare(x)));await pass.batch(read(root+"/passkey-schema.json").map(x=>pass.prepare(x)));
 const catalog=fs.readFileSync(root+"/r2/"+pin);assert.equal(sha(catalog),pin);await bank.put("cbt/v1/"+pin,catalog);

 let loaded=new Set();
 async function copy(prefix,h){if(loaded.has(prefix+h))return;const b=fs.readFileSync(L+"/objects/"+h);assert.equal(sha(b),h);await bank.put(prefix+h,b);loaded.add(prefix+h);}
 for(const x of read(L+"/packet-targets.json"))await copy(x.prefix,x.digest);
 for(const [name,t] of Object.entries(bind)){const prefix=name.endsWith("V26_RELEASES")?"cbt/v26-owner/v1/":"cbt/route1-owner/v1/";for(const r of Object.values(JSON.parse(t).releases)){await copy(prefix,r.admission);await copy(prefix,r.manifest);}}
 const packets=fs.readFileSync(L+"/active-original-packets.jsonl","utf8").trim().split("\n").map(JSON.parse);
 const api=async(route,doc)=>{const r=await mf.dispatchFetch(origin+"/api/"+route,{method:doc===undefined?"GET":"POST",headers:{Cookie:cookie,...(doc===undefined?{}:{Origin:origin,"Content-Type":"application/json"})},body:doc===undefined?undefined:JSON.stringify(doc)});const t=await r.text();assert.equal(r.status,200,route+" "+t.slice(0,100));return JSON.parse(t);};
 const shelf=await api("courses");assert.equal(shelf.courses.length,105);assert.equal(shelf.ownerNaturalForms.length,3);assert(!shelf.ownerPracticeSets);
 for(const f of shelf.ownerNaturalForms){
  const plan=await api("instant",{mode:"D",subject:f.subject,variant:f.variant,form:f.form,request:randomUUID()});const s=await api("start",{planId:plan.planId,request:randomUUID()});
  assert.equal(s.view.maximum,100);assert.equal(s.view.questions.length,f.count);assert(!s.review);
  const data=packets.filter(x=>x.subject===f.subject&&x.live_form_no===f.form).sort((a,b)=>a.n-b.n);assert.equal(data.length,s.view.questions.length);
  const selected=s.view.questions.find(q=>q.optional)?.number??null,answers={};
  for(const [i,q] of s.view.questions.entries()){assert.equal(data[i].row.parts.length,q.parts.length);if(!q.optional||q.number===selected)q.parts.forEach((p,j)=>{answers[p.slot]=String(data[i].row.parts[j].correct);});}
  const result=await api("submit",{id:s.id,selected,answers,flags:[],write_version:s.write_version});assert.equal(result.result.score,100);assert.equal(result.result.maximum,100);
  assert.equal(Object.keys(result.review).length,Object.keys(answers).length);assert(Object.values(result.review).every(x=>!x.answerOnly&&!x.pastExplanationAvailable&&x.explanation2way));
  const historical=await api("session",{id:s.id});assert.deepEqual(historical.result,result.result);assert.deepEqual(historical.review,result.review);
  fs.writeFileSync(resolve(W,"cp38/build/views/original-"+f.subject+".preview.json"),JSON.stringify({view:s.view,reviews:[{selected,review:result.review,result:result.result,answers}]}));
  const hist=await api("history");const hr=hist.history.find(x=>x.id===s.id);assert.equal(hr.historyKind,"original");assert.equal(hr.historySubject,f.subject);
  assert.equal((await api("past-history?dashboard=1")).entries.length,0);
  rs.push({subject:f.subject,form:f.form,majors:s.view.questions.length,graded:Object.keys(answers).length,score:result.result.score,originalTwoWayRetained:true});
 }
 fs.writeFileSync(resolve(W,"cp38/evidence/original-mock-regression-result.json"),JSON.stringify({scope:"Actual CP24 live mock CAS, synthetic local owner, CP33 past-only isolated modules",loaded:loaded.size,originalForms:rs,fail:0},null,2));console.log("Original mock regression PASS",JSON.stringify(rs));
}catch(e){fs.writeFileSync(resolve(W,"cp38/evidence/original-mock-regression-result.json"),JSON.stringify({scope:"isolated",originalForms:rs,fail:1,error:e.message}));console.error(e.message);process.exitCode=1;}finally{await mf.dispose();}
