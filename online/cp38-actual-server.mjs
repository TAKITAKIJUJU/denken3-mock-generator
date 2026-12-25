// Isolated actual production-module and pinned-material fixture. Never connects to live D1/R2.
import assert from "node:assert/strict";
import {readFile,writeFile} from "node:fs/promises";
import {readFileSync,mkdtempSync,rmSync} from "node:fs";
import {resolve,join,dirname} from "node:path";
import {fileURLToPath} from "node:url";
import {createHash,randomUUID} from "node:crypto";
import {createServer} from "node:https";
import {execFileSync} from "node:child_process";
import {tmpdir} from "node:os";
import {gunzipSync} from "node:zlib";
import {privateRuntime} from "./personal-test-runtime.mjs";
const R=resolve(dirname(fileURLToPath(import.meta.url)),".."),W=resolve(R,"../../.."),P=join(W,"cp28"),B=join(W,"cp38/build"),E=join(W,"cp38/evidence");
const load=async path=>JSON.parse(await readFile(path)),sha=x=>createHash("sha256").update(x).digest("hex");
const modules=await load(join(B,"modules.json")),records=await load(join(P,"receipts/active.json")),catalog=records[0].catalog;
const AG=join(W,"cp38/ag-presentation");
const D=join(P,"CP26_PAST_PRESENTATION_HANDOFF_20261225/04_SOURCE_VERIFIED_REPAIR_LEDGER/cp26_overlay_objects"),S=join(P,"source"),M=join(P,"mirror");
const pin="eaf220a038cb5517ebba4832f27768aed9821bd4e983410ede68669d7b551242",prefix="cbt/private-past-presentation/v1/",relDir=join(W,"cp34/release/objects");
const catBytes=await readFile(join(S,catalog)),cat=JSON.parse(catBytes),idxBytes=await readFile(join(AG,pin)),idx=JSON.parse(idxBytes);
const rel=await load(join(W,"cp34/evidence/release-pin.json")),draftBytes=await readFile(join(relDir,rel.draft_pin)),grantBytes=await readFile(join(relDir,rel.owner_limited_pin)),draft=JSON.parse(draftBytes),draftPrefix="cbt/private-past-explanations/v1/";
const dict="0113d201d16a53861eb97c6980673a5e0cea115e704906e67015074f0dc05855";
const schedule=[
 ["theory:2025:first", [65,70,50,80,45,90]],
 ["theory:1999:annual",[100,60]],["theory:2024:first",[55,75]],["theory:2023:second",[40]],
 ["power:2025:first",[60,70,45]],["power:1996:annual",[100]],
 ["law:2025:first",[75]],["law:2004:annual",[35]]
];
const sample=schedule.map(([sid])=>{const [subject,year,term]=sid.split(":");const r=records.find(r=>r.subject===subject&&r.year===+year&&r.term===term);assert(r,sid);return r;});
const objects=[[catalog,catBytes],[dict,await readFile(join(S,dict))]],raws=new Map();
for(const r of sample){
 const d=r.archive?await readFile(join(S,r.archive)):null;assert(d&&sha(d)===r.archive);
 objects.push([r.archive,d]);raws.set(r.archive,JSON.parse(gunzipSync(d)));
}
const rt=await privateRuntime({pin:catalog,objects,productionModules:modules,ownerProductionFixture:{enabled:false}});
const api=async(path,doc)=>{const a=await rt.request("/api/"+path,doc);const t=await a.text();assert.equal(a.status,200,path+" "+t.slice(0,150));return JSON.parse(t);};
const results=[];
try{
 await rt.bucket.put(prefix+pin,idxBytes);await rt.bucket.put(draftPrefix+rel.draft_pin,draftBytes);await rt.bucket.put(draftPrefix+rel.owner_limited_pin,grantBytes);
 for(const r of sample){
  const p=idx.papers.find(p=>p.identity.archive===r.archive);assert(p);const b=await readFile(join(AG,p.sha256)).catch(()=>readFile(join(D,p.sha256))).catch(()=>readFile(join(M,p.sha256)));assert.equal(sha(b),p.sha256);await rt.bucket.put(prefix+p.sha256,b);
  const a=draft.papers.find(p=>p.identity.archive===r.archive);
  for(const e of a?.slots??[]){const b=await readFile(join(relDir,e.sha256));assert.equal(sha(b),e.sha256);await rt.bucket.put(draftPrefix+e.sha256,b);}
 }
 const shelf=await api("courses");assert.equal(shelf.courses.length,105);for(const s of ["theory","power","law"])assert.equal(shelf.courses.filter(x=>x.subject===s).length,35);
 let now=Math.floor(Date.now()/1000)-180*86400;
 for(const [i,[sid,scores]] of schedule.entries()){
  const rec=sample[i],raw=raws.get(rec.archive);
  for(const [j,target] of scores.entries()){
   const plan=await api("plans",{index:rec.index,request:randomUUID()}),s=await api("start",{planId:plan.planId,request:randomUUID()});
   const selected=s.view.questions.filter(q=>q.optional)[j%2]?.number??s.view.questions.find(q=>q.optional)?.number??null;
   let earned=0;const answers={};let expectedA=0,expectedB=0,maxA=0,maxB=0,exclusions=0;
   for(const [qi,q] of s.view.questions.entries()){
    const source=raw[qi];if(q.optional&&q.number!==selected){exclusions+=q.parts.length;continue;}
    for(const [pi,p] of q.parts.entries()){
     const a=source.parts[pi],keys=a.accepted_ordinals??[a.correct];
     const right=earned+p.points<=target;
     const chosen=right?keys.at(-1):[1,2,3,4,5].find(n=>!keys.includes(n));answers[p.slot]=String(chosen);
     if(right)earned+=p.points;
     if(source.section==="A"){maxA+=p.points;if(right)expectedA+=p.points;}
     else {maxB+=p.points;if(right)expectedB+=p.points;}
    }
   }
   const score=await api("submit",{id:s.id,selected,answers,flags:[],write_version:s.write_version});
   assert.equal(score.result.score,earned);assert.equal(score.result.maximum,maxA+maxB);
   const dupe=await api("submit",{id:s.id,selected,answers,flags:[],write_version:s.write_version});assert.deepEqual(dupe.result,score.result);
   // Synthetic fixture timing only (never production). Dates span >7 days for repeat tests.
   const old=await rt.db.prepare("SELECT snapshot FROM attempts WHERE id=?").bind(s.id).first(),snap=JSON.parse(old.snapshot);
   snap.finished=now+600;await rt.db.prepare("UPDATE attempts SET started=?,snapshot=? WHERE id=?").bind(now,JSON.stringify(snap),s.id).run();now+=8*86400;
   results.push({id:s.id,sid,score:earned,maximum:maxA+maxB,expectedA,expectedB,maxA,maxB,exclusions,parts:s.view.questions.reduce((n,q)=>n+q.parts.length,0)});
  }
 }
 // Unsubmitted record must not count.
 const p=await api("plans",{index:sample[0].index,request:randomUUID()});await api("start",{planId:p.planId,request:randomUUID()});
 const packet=await api("past-history?dashboard=1");assert.equal(packet.entries.length,results.length);
 for(const a of results){const e=packet.entries.find(x=>x.id===a.id);assert(e);assert.equal(e.score,a.score);assert.equal(e.maximum,a.maximum);assert.equal(e.sections.A.earned,a.expectedA);assert.equal(e.sections.B.earned,a.expectedB);assert.equal(e.sections.A.maximum,a.maxA);assert.equal(e.sections.B.maximum,a.maxB);assert.equal(e.parts.length,a.parts);assert.equal(e.parts.filter(p=>!p.selected).length,a.exclusions);assert(e.parts.filter(p=>p.selected).every(p=>p.correct?.length));assert(e.parts.filter(p=>!p.selected).every(p=>p.earned===null));}
 const repeat=packet.entries.filter(e=>e.sitting==="theory:2025:first");assert.equal(repeat.length,6);assert(repeat.slice(0,5).every(e=>e.recordType==="再受験"&&e.previousDays===8));assert.equal(repeat.at(-1).recordType,"初回記録");
 assert(packet.entries.some(e=>e.scope==="partial"&&e.maximum<100));
 assert(packet.entries.some(e=>e.parts.some(p=>p.correct?.length>1)));
 const unauth=await rt.request("/api/past-history?dashboard=1",null,{cookie:""});assert([401,404].includes(unauth.status));
 const cross=await rt.request("/api/past-history?dashboard=1",null,{extra:{"Sec-Fetch-Site":"cross-site"}});assert.equal(cross.status,403);
 const other=await rt.request("/api/past-history?dashboard=1",null,{cookie:"__Host-cbt_private="+rt.sessionToken+"; __Host-cbt_session="+randomUUID().replaceAll("-","").repeat(2)});assert.equal(other.status,200);assert.equal((await other.json()).entries.length,0);
 const scoreDetails={records:105,attempts:results.length,subjects:Object.fromEntries(["theory","power","law"].map(s=>[s,packet.entries.filter(e=>e.subject===s).length])),partials:packet.entries.filter(e=>e.scope==="partial").length,checks:["exact archived A/B points","multi accepted ordinals","selected B excluded","repeat 7+","duplicate idempotence","unsubmitted excluded","guest and cross-origin isolation","separate owner partition"],syntheticOnly:true};
 await writeFile(join(E,"actual-fixture-result.json"),JSON.stringify(scoreDetails,null,2));
 // Browser fixture: actual private worker on HTTPS loopback, no fake score in live D1.
 const td=mkdtempSync(join(tmpdir(),"cp38-tls-")),keyPath=join(td,"key"),certPath=join(td,"cert");
 execFileSync("openssl",["req","-x509","-newkey","rsa:2048","-nodes","-keyout",keyPath,"-out",certPath,"-days","1","-subj","/CN=127.0.0.1","-addext","subjectAltName=IP:127.0.0.1"],{stdio:"pipe"});
 const ssl={key:readFileSync(keyPath),cert:readFileSync(certPath)};rmSync(td,{recursive:true,force:true});
 const server=createServer(ssl,async(req,res)=>{try{
  const chunks=[];for await(const c of req)chunks.push(c);const headers=new Headers();
  for(const [k,v] of Object.entries(req.headers)){if(v===undefined||k==="host")continue;headers.set(k,k==="origin"?rt.origin:Array.isArray(v)?v.join("; "):v);}
  const r=await rt.instance.dispatchFetch(rt.origin+req.url,{method:req.method,headers,body:["GET","HEAD"].includes(req.method)?undefined:Buffer.concat(chunks),redirect:"manual"});
  const h={};for(const [k,v] of r.headers.entries())if(k!=="set-cookie")h[k]=v;
  const cookies=r.headers.getSetCookie?.()||[];if(cookies.length)h["set-cookie"]=cookies;
  res.writeHead(r.status,h);res.end(Buffer.from(await r.arrayBuffer()));
 }catch(e){res.writeHead(500);res.end(String(e));}});
 server.listen(0,"127.0.0.1",()=>console.log(JSON.stringify({port:server.address().port,loginPin:rt.loginPin,sessionToken:rt.sessionToken,history:rt.history,scoreDetails})));
 process.on("SIGTERM",async()=>{server.close();await rt.close();process.exit(0);});
}catch(e){await rt.close();console.error(e);process.exit(1);}
