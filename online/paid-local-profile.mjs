// Opt-in, synthetic benchmark helpers. No credentials, cloud API or live Worker.
// node --js-base-64 online/paid-cohort-scale.mjs --profile 1 3 6 77
import assert from "node:assert/strict";
import {readdirSync,readFileSync} from "node:fs";
import {execFileSync} from "node:child_process";
import {completionHandler} from "./completion-entry.mjs";
import {releaseStatement,canonicalBytes,parseEd25519Spki} from "./contracts.mjs";

// OS counters for this benchmark's *child*, including emulated storage, inspector,
// other runtime services, etc. Not isolate RSS, invocation CPU, or billed CPU.
function workerdCounters() {
  try {
    const read=pid=>readFileSync("/proc/"+pid+"/stat","utf8").trim().split(" ");
    const pid=readdirSync("/proc").filter(id=>/^\d+$/.test(id)).find(id=>{
      try {const s=read(id);return s[1]==="(workerd)" && +s[3]===process.pid;} catch {return false;}
    });
    if (!pid) return;
    const conf=k=>Number(execFileSync("getconf",[k],{encoding:"utf8"}));
    const hz=conf("CLK_TCK"), page=conf("PAGESIZE");
    return ()=>{
      const s=read(pid);
      return {cpuMs:(+s[13]+ +s[14])*1000/hz,rss:+s[23]*page,tickMs:1000/hz};
    };
  } catch {return;}
}

// Sample the local user isolate, not Miniflare's D1/R2 simulators. No snapshot,
// object payloads, remote target or CDP code evaluation. Samples are lower
// bounds; sync work and GC between samples may hide short-lived allocations.
export async function profiler(r) {
  const endpoint=await r.inspector();
  assert(endpoint.protocol==="ws:" && endpoint.hostname==="127.0.0.1");
  const ws=new WebSocket(new URL("/core:user:",endpoint));
  await new Promise((resolve,reject)=>{ws.onopen=resolve;ws.onerror=reject;});
  const counters=workerdCounters();
  let serial=0;
  const heap=()=>new Promise((resolve,reject)=>{
    const id=++serial;
    const timer=setTimeout(()=>reject(new Error("local isolate inspector unavailable")),15000);
    ws.onmessage=e=>{
      const msg=JSON.parse(e.data);
      if (msg.id!==id) return;
      clearTimeout(timer);
      if (msg.error) reject(new Error(msg.error.message)); else resolve(msg.result);
    };
    ws.send(JSON.stringify({method:"Runtime.getHeapUsage",id}));
  });
  return {
    close:()=>ws.close(),
    async sample() {
      const before=counters?.(), initial=await heap();
      const peaks={...initial,workerdProcessRss:before?.rss??null,nodeProcessRss:process.memoryUsage.rss()};
      let samples=1,done=false,last=initial;
      const observe=async()=>{
        last=await heap();
        for (const k in last) peaks[k]=Math.max(peaks[k],last[k]);
        if (before) peaks.workerdProcessRss=Math.max(peaks.workerdProcessRss,counters().rss);
        peaks.nodeProcessRss=Math.max(peaks.nodeProcessRss,process.memoryUsage.rss());
        samples++;
      };
      const next=async()=>{
        while (!done) {
          await new Promise(resolve=>setTimeout(resolve,5));
          if (!done) await observe();
        }
      };
      const pending=next();
      return async()=>{
        done=true;
        const after=counters?.();
        await pending;
        await observe();
        return {samples,initial,peaks,last,workerdProcessCpuMs:after?after.cpuMs-before.cpuMs:null,
          tickMs:before?.tickMs??null};
      };
    },
  };
}

export async function probe(seed,db,bucket) {
  return {stages:await stages(seed),calls:await shadow(seed,db,bucket)};
}

// Separate Node measurements, not additional requests to the Worker.
// Same signed bank, canonical encoder and WebCrypto. Do not subtract these
// timings from a Worker duration to claim the rest is some particular stage.
async function stages(seed) {
  const root=JSON.parse(new TextDecoder().decode(seed.objects.get(seed.receipt.statement.catalog)));
  const stats={maxPartBytes:0,digestMs:0,decodeMs:0,parseMs:0,roundTripMs:0,freezeMs:0};
  const freeze=v=>{
    if (!v || typeof v!=="object") return;
    for (const child of Object.values(v)) freeze(child);
    Object.freeze(v);
  };
  for (const p of [root.index,...root.shards]) {
    const raw=seed.objects.get(p.sha256);
    stats.maxPartBytes=Math.max(stats.maxPartBytes,raw.byteLength);
    const a=performance.now(),hash=await crypto.subtle.digest("SHA-256",raw);
    const b=performance.now(),txt=new TextDecoder("utf8",{fatal:true,ignoreBOM:true}).decode(raw);
    const c=performance.now(),doc=JSON.parse(txt);
    const d=performance.now();assert.equal(JSON.stringify(doc),txt);
    const e=performance.now();freeze(doc);
    stats.freezeMs+=performance.now()-e;
    stats.digestMs+=b-a;stats.decodeMs+=c-b;stats.parseMs+=d-c;stats.roundTripMs+=e-d;
    assert.equal(Buffer.from(hash).toString("hex"),p.sha256);
  }
  const t=performance.now(), canonical=canonicalBytes(releaseStatement(seed.bank));
  stats.canonicalMs=performance.now()-t;
  stats.canonicalBytes=canonical.length;
  const key=await crypto.subtle.importKey("spki",parseEd25519Spki(seed.trustPem),"Ed25519",false,["verify"]);
  const sig=Buffer.from(seed.bank.release.signature,"hex");
  const v=performance.now();
  assert(await crypto.subtle.verify("Ed25519",key,sig,canonical));
  stats.innerSignatureMs=performance.now()-v;
  return stats;
}

// Node shadow against the same local stores. Mirror first() as all()[0] to
// expose D1 metadata; count rows returned by D1, NOT result lengths.
async function shadow(seed,db,bucket) {
  const resources=[],{fetch}=completionHandler("",""),host="profile.invalid";
  const objects=new Set(Object.values(seed.bank.members).map(m=>"cbt/v1/"+m.binding.object));
  let meter,cookie;
  const count=r=>{
    const {rows_read,rows_written}=r.meta;
    assert(Number.isSafeInteger(rows_read) && Number.isSafeInteger(rows_written));
    meter.read+=rows_read;
    meter.written+=rows_written;
    meter.statements++;
    return r;
  };
  const wrap=q=>({
    native:q,bind:(...args)=>wrap(q.bind(...args)),
    first:async col=>{
      const row=count(await q.all()).results[0];
      return col===undefined ? row??null : row?.[col]??null;
    },
    run:async()=>count(await q.run()),all:async()=>count(await q.all()),
  });
  const session={prepare:sql=>wrap(db.prepare(sql)),batch:async qs=>(await db.batch(qs.map(q=>q.native))).map(count)};
  const env={HOST:host,ISOLATED:"yes",RELEASE_TRUST:seed.trustPem,DB:{withSession:()=>session},
    ADMISSION_CHECKPOINT:JSON.stringify(seed.checkpoint),CATALOG:seed.receipt.statement.catalog,
    API_LIMIT:{limit:async()=>({success:true})},START_LIMIT:{limit:async()=>({success:true})},
    BANK:{
      head:key=>{meter.head++;return bucket.head(key);},
      async get(key){
        const t=performance.now(),obj=await bucket.get(key);
        meter.get++;meter.bytes+=obj.size;
        if (objects.has(key)) {
          meter.questionGet++;
          meter.questionGetMs+=performance.now()-t;
          meter.questionBytes+=obj.size;
        }
        return obj;
      },
    }};
  async function run(label,path,body) {
    meter={label,get:0,head:0,bytes:0,questionGet:0,questionBytes:0,questionGetMs:0,read:0,written:0,statements:0};
    const headers=new Headers(cookie?{Cookie:cookie}:{});
    if (body) {headers.set("origin","https://"+host);headers.set("content-type","application/json");}
    const t=performance.now();
    const res=await fetch(new Request("https://"+host+"/api/"+path,{headers,method:body?"POST":"GET",
      body:body&&JSON.stringify(body)}),env);
    const result=await res.json();
    assert.equal(res.status,200,label);
    if (!cookie) cookie=res.headers.get("set-cookie").split(";")[0];
    resources.push({...meter,nodeWallMs:performance.now()-t});
    return result;
  }
  const home=await run("cold","courses");
  assert.deepEqual(await run("warm","courses"),home);
  assert.equal(resources[1].head,seed.objects.size-1);
  const plan=await run("plan","plans",{index:0,request:crypto.randomUUID()});
  assert.equal(plan.stage,"ready");
  const start=await run("start","start",{planId:plan.planId,request:crypto.randomUUID()});
  assert.equal(start.view.maximum,100);
  assert.equal(resources.at(-1).questionGet,seed.bank.courses[0].keys.length);
  return resources;
}
