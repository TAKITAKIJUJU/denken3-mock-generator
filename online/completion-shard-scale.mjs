// Manual benchmark (Node 24): node --js-base-64 online/completion-shard-scale.mjs
// All content comes from existing synthetic fixtures. Test issuers are ephemeral.
// Real local Miniflare R2/D1 and Worker dispatch, NEVER production or a billing check.
import assert from "node:assert/strict";
import {performance} from "node:perf_hooks";
import {scaleBank} from "./completion-scale.mjs";
import {multiFixture,signedTestBank} from "./completion-multi-fixture.mjs";
import {splitCatalog} from "./completion-shards.mjs";
import {importSignedEdition} from "./completion-import.mjs";
import {fingerprint} from "./contracts.mjs";
import {runtime} from "./test-runtime.mjs";
import {completionHandler} from "./completion-entry.mjs";

const subjects=["theory","power","law"], bytes=new Map(), measured=[], summary=[];
const modes=["A","C","D-fixed","B","D-variable","E","F"];
const {view,metadata}=await scaleBank(bytes);
const full=view(subjects), fixed=view(subjects), extras=await signedTestBank();
const fixedKeys=new Set(fixed.courses.flatMap(c=>c.keys));
fixed.pools=[];
fixed.members=Object.fromEntries(Object.entries(fixed.members).filter(([key])=>fixedKeys.has(key)));
const size=doc=>Buffer.byteLength(JSON.stringify(doc));
assert.equal(size(fixed),4176957);
assert.equal(size(full),6621292);
const original={fixed:size(fixed),withCandidates:size(full)};
const loadBytes=k=>bytes.get(k)??extras.loadBytes(k);
const seed=await multiFixture(fixed,{loadBytes,split:splitCatalog});
const r=await runtime("","",false,{completion:true,releaseTrust:seed.trustPem,admissionCheckpoint:seed.checkpoint});
const db=await r.db(),bucket=await r.bucket();
const install=pack=>importSignedEdition({...pack,db,bucket,checkpoint:seed.checkpoint});
const now=()=>performance.now();
async function stage(pack,label) {
  const statement=pack.receipt.statement,rootBytes=pack.objects.get(statement.catalog);
  const root=JSON.parse(new TextDecoder().decode(rootBytes));
  const sizes=[...pack.objects.values()].map(x=>x.length);
  const metrics={label,courses:pack.bank.courses.length,members:Object.keys(pack.bank.members).length,
    pools:pack.bank.pools.length,index:root.index.byteLength,root:rootBytes.length,shards:root.shards.length,
    largest:Math.max(...sizes),manifestBytes:sizes.reduce((a,b)=>a+b,0)};
  assert(metrics.largest<=524288 && metrics.root<=65536);
  const t=now();
  const ready=await install(pack);
  assert.equal(ready.catalog,statement.catalog);
  assert.equal(ready.delivery,"HOLD");
  metrics.importMs=Math.round(now()-t);
  summary.push(metrics);
  console.error("isolated import",JSON.stringify(metrics));
  return root;
}
let serial=0, cookie;
const nonce=()=>crypto.randomUUID();
async function request(label,path,input,expected=200,as=cookie) {
  const t=now();
  const res=await r.request("/api/"+path,input,{cookie:as,ip:"192.0.2."+(++serial%250+1)});
  const text=await res.text(),out=JSON.parse(text);
  measured.push({label,status:res.status,ms:Math.round(now()-t),responseBytes:Buffer.byteLength(text)});
  assert([expected].flat().includes(res.status),label+" HTTP "+res.status);
  if (res.headers.has("set-cookie")) cookie=res.headers.get("set-cookie").split(";")[0];
  return out;
}
try {
  await stage(seed,"A-77");
  const home=await request("fixed-only home","courses");
  assert.equal(home.courses.length,77);
  assert(home.courses.every(c=>c.available));
  const first=await request("first A plan","plans",{index:0,request:nonce()});
  assert.equal(first.stage,"ready");
  const state=await request("first A start","start",{planId:first.planId,request:nonce()});
  const firstOwner=cookie;
  // The R2 objects are those of the same 77 synthetic sitting fixtures.
  // The original corpus has no C/fixed-D; add the existing fixtures explicitly.
  for (const course of extras.bank.courses.filter(c=>["C","D"].includes(c.mode))) {
    full.courses.push(course);
    for (const key of course.keys) full.members[key]=extras.bank.members[key];
  }
  const pack=await multiFixture(full,{loadBytes,generation:2,issuer:seed.issuer,split:splitCatalog,
    previous:seed.checkpoint.digest});
  const root=await stage(pack,"A-77 + candidates + 6 extra fixed C/D");
  await exercise({db,bucket,install,pack,root,seed,metadata,summary,measured,original,request,
    firstOwner,firstId:state.id,getCookie:()=>cookie,reset:()=>{cookie=undefined;}});
} finally { await r.dispose(); }

async function exercise({db,bucket,install,pack,root,seed,metadata,summary,measured,original,
                                request,firstOwner,firstId,getCookie,reset}) {
  const s=pack.receipt.statement;
  const counts=async()=>Promise.all(["attempts","question_exposures"].map(async table=>
    (await db.prepare("SELECT count(*) n FROM "+table).first()).n));
  const mark=await counts();
  const resumed=await request("overlap across generations","session",{id:firstId},200,firstOwner);
  assert.equal(resumed.id,firstId);
  await assert.rejects(install(seed));
  const flags=[];
  const checkNoMaterial=doc=>assert(!/correct|solution_figure|rationales|reviewSha256|registry|auditInputHash/.test(JSON.stringify(doc)));
  async function damage(key,kind) {
    const path="cbt/v1/"+key, source=pack.objects.get(key);
    const bytes=source.slice(); bytes[0]^=1;
    if (kind==="missing") await bucket.delete(path);
    else await bucket.put(path,kind==="oversize"?new Uint8Array(524289):bytes);
    return ()=>bucket.put(path,source,{sha256:key});
  }
  const plan=await request("negative plan","plans",{index:0,request:nonce()});
  const pending={planId:plan.planId,request:nonce()};
  for (const [key,kind] of [[s.catalog,"missing"],[root.index.sha256,"changed"],
    [root.shards[0].sha256,"missing"],[root.shards.at(-1).sha256,"oversize"],
    [root.shards[0].sha256,"changed"]]) {
    const restore=await damage(key,kind);
    try {
      const denied=await request("part "+kind,"start",pending,[409,503]);
      checkNoMaterial(denied);
      assert(!denied.view);
      assert.deepEqual(await counts(),mark);
    } finally { await restore(); }
  }
  const retry=await request("restored identical start","start",pending);
  assert.equal((await request("idempotent start","start",pending)).id,retry.id);
  assert.deepEqual(await counts(),[mark[0]+1,mark[1]+18]);
  for (const subject of subjects) {
    reset();
    const home=await request(subject+" home","courses");
    assert(home.courses.length===83 && home.courses.every(c=>c.available));
    const pools=[...home.variableMocks,...home.topicDrills];
    for (const p of pack.bank.pools) {
      assert.equal(pools.find(v=>v.poolId===p.id)?.candidateCount,p.keys.length);
    }
    const e={poolId:subject+"-scale-E",size:2,policy:"random"};
    const empty=await request(subject+" F short","reinforce",{...e,request:nonce()});
    assert.equal(empty.stage,"insufficient");
    await request(subject+" owner isolation","session",{id:firstId},404);
    for (const mode of modes) {
      const label=subject+" "+mode;
      const fixed=["A","C","D-fixed"].includes(mode);
      const index=pack.bank.courses.findLastIndex(c=>c.mode===mode[0] && c.rules.profile.subject===subject);
      const args=fixed ? {index} : mode==="F" ? e : mode==="E" ?
        {...e,size:8,topic:"all",seed:9} : {poolId:subject+"-scale-"+mode[0],policy:"random",seed:8};
      const choice=await request(label+" plan",mode==="F"?"reinforce":"plans",{...args,request:nonce()});
      assert.equal(choice.stage,"ready",label+" "+choice.reasonCode);
      checkNoMaterial(choice);
      const start={planId:choice.planId,request:nonce()};
      const state=await request(label+" start","start",start);
      checkNoMaterial(state);
      const full=mode!=="E" && mode!=="F";
      if (full) assert.equal(state.view.maximum,100);
      const values={id:state.id,selected:full && subject==="theory"?"17":null,
        answers:{"1.1":"1"},flags:[],write_version:0};
      const saved=await request(label+" save","save",values);
      const again=await request(label+" resume","session",{id:state.id});
      assert.equal(again.answers["1.1"],"1");
      checkNoMaterial(again);
      const scored=await request(label+" submit","submit",{...values,write_version:saved.write_version});
      const review=await request(label+" review","session",{id:state.id});
      assert.deepEqual(review.result,scored.result);
      assert.equal(scored.result.unanswered+1,Object.keys(review.review).length);
      flags.push(label);
      console.error("isolated route",label);
    }
    const history=await request(subject+" history","history");
    assert.equal(history.history.length,7);
    assert(history.history.every(h=>h.available && h.result));
    if (subject==="theory") {
      const limited=await request("search bounded","plans",{poolId:"theory-scale-budget",policy:"random",request:nonce(),seed:1});
      assert.equal(limited.reasonCode,"search_exhausted");
    }
  }
  // Same packet, owners with identical starting exposure, and fixed seeds.
  // No head() forces the unmodified full reader (including its warm signature check).
  const opts={db,bucket,pack,checkpoint:seed.checkpoint,root,gradedOwner:getCookie()};
  const old=await instrument({...opts,cache:false});
  const warm=await instrument({...opts,cache:true});
  assert.deepEqual(warm.selections,old.selections);
  const operations=warm.calls,fullReads=old.calls;
  assert.equal(operations[0].bytes,fullReads[0].bytes);
  for (const [i,op] of operations.entries()) {
    const ref=fullReads[i];
    assert.equal(op.label,ref.label);
    if (i) {
      assert.equal(op.heads,root.shards.length+1);
      assert.equal(op.bytesByKind.parts,0);
      assert.equal(ref.bytesByKind.parts,root.shards.reduce((n,p)=>n+p.byteLength,root.index.byteLength));
      assert.equal(ref.r2Calls,op.r2Calls);
      if (op.label!=="F plan") assert.equal(ref.bytes-op.bytes,ref.bytesByKind.parts);
      assert(op.bytes<1000000);
    }
  }
  const keySetsMatched=Object.keys(warm.selections);
  const final=await counts();
  const withdrawn={...s,state:"revoked",generation:s.generation+1,previous:await fingerprint(pack.receipt),
    withdrawn:[...s.withdrawn,s.edition,s.registry]};
  const revoked={...pack,receipt:await pack.issuer.seal(withdrawn)};
  assert.equal((await install(revoked)).state,"revoked");
  assert.equal((await install(revoked)).state,"revoked");
  await request("revoked old session","session",{id:firstId},409,firstOwner);
  const history=await request("revoked history","history",undefined,200,getCookie());
  assert(history.history.length===7 && history.history.every(h=>!h.available && h.result));
  assert.deepEqual(await counts(),final);
  console.log(JSON.stringify({metadata,original,summary,flags,measured,operations,fullReads,keySetsMatched,final},null,2));
}

// Sample the same local bindings through the Node handler. first() has no D1 row metadata.
// Node CPU, RSS and latency are not workerd CPU or a cost claim.
async function instrument({db,bucket,pack,checkpoint,root,cache,gradedOwner}) {
  const host="scale.invalid", {fetch}=completionHandler("","");
  const calls=[],selections={};
  const parts=new Set([root.index,...root.shards].map(p=>"cbt/v1/"+p.sha256));
  let meter, cookie;
  const statement=(sql)=>{
    const base=db.prepare(sql);
    function record(q) {
      return {
        native:q,bind:(...values)=>record(q.bind(...values)),
        first:async(...args)=>{meter.queries++;meter.firstNoMeta++;return q.first(...args);},
        all:async()=>count(await q.all()),
        run:async()=>count(await q.run()),
      };
    }
    return record(base);
  };
  const count=r=>{
    meter.queries++;
    meter.rowsRead+=r.meta?.rows_read??0;
    meter.rowsWritten+=r.meta?.rows_written??0;
    return r;
  };
  const session={prepare:statement,batch:async qs=>(await db.batch(qs.map(q=>q.native))).map(count)};
  const env={HOST:host,ISOLATED:"yes",RELEASE_TRUST:pack.trustPem,
    ADMISSION_CHECKPOINT:JSON.stringify(checkpoint),CATALOG:pack.receipt.statement.catalog,
    DB:{withSession:()=>session},
    BANK:{...(cache?{head:key=>{meter.heads++;return bucket.head(key);}}:{}),
      async get(key) {
      const object=await bucket.get(key);
      meter.gets++;meter.bytes+=object?.size??0;
      const kind=key.startsWith("isolated/")?"receipt":
        parts.has(key)?"parts":key==="cbt/v1/"+env.CATALOG?"root":"question";
      meter.bytesByKind[kind]+=object?.size??0;
      return object;
    }},
    API_LIMIT:{limit:async()=>({success:true})},START_LIMIT:{limit:async()=>({success:true})}};
  async function measure(label,path,input) {
    meter={label,gets:0,heads:0,bytes:0,queries:0,firstNoMeta:0,rowsRead:0,rowsWritten:0,
      bytesByKind:{receipt:0,root:0,parts:0,question:0}};
    const headers=new Headers(cookie?{Cookie:cookie}:{});
    if (input) {headers.set("origin","https://"+host);headers.set("content-type","application/json");}
    const start=performance.now(), cpu=process.cpuUsage();
    const res=await fetch(new Request("https://"+host+"/api/"+path,{headers,method:input?"POST":"GET",
      body:input?JSON.stringify(input):undefined}),env);
    const result=await res.json();
    assert.equal(res.status,200,label);
    if (!cookie) cookie=res.headers.get("set-cookie").split(";")[0];
    const used=process.cpuUsage(cpu);
    calls.push({...meter,r2Calls:meter.gets+meter.heads,ms:Math.round(performance.now()-start),nodeCpuMs:Math.round((used.system+used.user)/1000),
      nodeRssMiB:Math.round(process.memoryUsage().rss/(1024*1024))});
    return result;
  }
  const cold=await measure("home cold","courses");
  assert.deepEqual(await measure("home warm","courses"),cold);
  const remember=async (label,plan)=>{
    assert.equal(plan.stage,"ready");
    const {frozen}=await db.prepare("SELECT frozen FROM plans WHERE id=?").bind(plan.planId).first();
    const {keys,objects,entries,maximum,choices,assembly}=JSON.parse(frozen);
    selections[label]=await fingerprint([keys,objects,entries,maximum,choices,assembly??null]);
  };
  const nonce=()=>crypto.randomUUID();
  for (const mode of ["A","B","D","E"]) {
    const args=mode==="A"?{index:0}:{poolId:"theory-scale-"+mode,policy:"random",seed:8,
      ...(mode==="E"?{topic:"all",size:8}:{})};
    const plan=await measure(mode+" plan","plans",{...args,request:nonce()});
    assert.equal(plan.stage,"ready");
    await remember(mode,plan);
    if (mode==="A") {
      const payload={request:nonce(),planId:plan.planId};
      const state=await measure("start","start",payload);
      assert.equal((await measure("start retry","start",payload)).id,state.id);
      const values={id:state.id,selected:"17",answers:{"1.1":"1"},flags:[],write_version:0};
      const saved=await measure("save","save",values);
      assert.deepEqual((await measure("resume","session",{id:state.id})).answers,values.answers);
      const scored=await measure("submit","submit",{...values,write_version:saved.write_version});
      const review=await measure("review","session",{id:state.id});
      assert.deepEqual(review.result,scored.result);
      selections.grade=await fingerprint([scored.result,review.review]);
    }
  }
  for (const mode of ["C","D"]) {
    const index=pack.bank.courses.findIndex(c=>c.mode===mode && c.rules.profile.subject==="theory");
    const plan=await measure(mode+" fixed plan","plans",{index,request:nonce()});
    await remember(mode+" fixed",plan);
  }
  assert.equal((await measure("history","history")).history.length,1);
  // F chooses a fresh server seed. Measure an actual reinforcement from
  // the already graded law owner but do not assert equality of the draw.
  cookie=gradedOwner;
  const f=await measure("F plan","reinforce",{
    poolId:"law-scale-E",size:2,policy:"random",request:nonce()});
  assert.equal(f.stage,"ready");
  return {calls,selections};
}
