// Reproducible isolated Worker timings. No account, live URL, or credentials.
// Node 24: node --js-base-64 online/paid-cohort-scale.mjs
import assert from "node:assert/strict";
import {performance} from "node:perf_hooks";
import {scaleBank} from "./completion-scale.mjs";
import {multiFixture} from "./completion-multi-fixture.mjs";
import {splitCatalog} from "./completion-shards.mjs";
import {importSignedEdition} from "./completion-import.mjs";
import {runtime} from "./test-runtime.mjs";

const objects=new Map();
const {view}=await scaleBank(objects);
const full=view(["theory","power","law"]);
const groups=new Map();
for (const course of full.courses) {
  const subject=course.rules.profile.subject;
  const list=groups.get(subject)??[];
  list.unshift(course);
  groups.set(subject,list);
}
const profile=values=>{
  const a=values.toSorted((a,b)=>a-b);
  return {n:a.length,p50:a[Math.ceil(a.length*.50)-1],p95:a[Math.ceil(a.length*.95)-1],max:a.at(-1)};
};
const report=[];
const args=process.argv.slice(2);
const diagnostics=args[0]==="--profile" ? await import("./paid-local-profile.mjs") : null;
if (diagnostics) args.shift();
const sizes=args.length?args.map(Number):[1,3,6,77];
assert(sizes.every(n=>[1,3,6,77].includes(n)));
for (const size of sizes) {
  console.error("isolated cohort begin",size);
  const courses=size===77?full.courses:
    Array.from({length:size},(_,i)=>groups.get([...groups.keys()][i%3])[Math.floor(i/3)]);
  const ids=new Set(courses.flatMap(c=>c.keys));
  // 1/3/6 are a starter's fixed courses only; 77 also includes the same
  // B/D/E candidate pools as the baseline large signed benchmark.
  const pools=size===77?full.pools:[];
  for (const p of pools) for (const id of p.keys) ids.add(id);
  const members=Object.fromEntries([...ids].map(k=>[k,full.members[k]]));
  const bank={...full,courses,members,pools};
  const seed=await multiFixture(bank,{loadBytes:k=>objects.get(k),split:splitCatalog});
  const r=await runtime("","",false,{profileHeap:Boolean(diagnostics),completion:true,releaseTrust:seed.trustPem,admissionCheckpoint:seed.checkpoint});
  const samples=[], usage={};
  let profileHeap;
  try {
    const db=await r.db(),bucket=await r.bucket();
    const install=async pack=> {
      const t=performance.now(), result=await importSignedEdition({...pack,db,bucket,checkpoint:seed.checkpoint});
      assert.equal(result.delivery,"HOLD");
      return Math.round(performance.now()-t);
    };
    usage.firstImportWallMs=await install(seed);
    console.error("initial import",size,usage.firstImportWallMs);
    if (diagnostics) profileHeap=await diagnostics.profiler(r);
    let ip=1;
    const measure=async (label, count,expected)=>{
      const stop=await profileHeap?.sample();
      const start=performance.now(),cpu=process.cpuUsage();
      const observations=await Promise.allSettled(Array.from({length:count},async()=>{
        const t=performance.now();
        const result=await r.request("/api/courses",undefined,{ip:"192.0.2."+(ip++)});
        const json=await result.json();
        assert.equal(result.status,200);
        assert.equal(json.courses.length,expected.length);
        assert.deepEqual(json.courses.map(c=>c.label).sort(),expected.map(c=>c.label).sort());
        assert(json.courses.every(c=>c.available));
        return Math.round(performance.now()-t);
      }));
      const elapsed=Math.round(performance.now()-start), processes=process.cpuUsage(cpu);
      const local=await stop?.();
      const vals=observations.filter(x=>x.status==="fulfilled").map(x=>x.value);
      samples.push({label,attempted:count,errors:count-vals.length,...(vals.length?profile(vals):{}),
        batchWallMs:elapsed,local,nodeProcessCpuMs:Math.round((processes.user+processes.system)/1000),
        nodeProcessRssMiB:Math.round(process.memoryUsage().rss/1048576)});
      assert.equal(vals.length,count,JSON.stringify(observations.filter(x=>x.status==="rejected").map(x=>String(x.reason))));
    };
    await measure("first request",1,courses);
    for (let i=0;i<5;i++) await measure("warm serial",1,courses);
    await measure("warm concurrent",6,courses);
    if (diagnostics) usage.profile=await diagnostics.probe(seed,db,bucket);
    // Publish a visually distinguishable but synthetic signed next generation
    // through local D1/R2, never the real worker.
    const nextCourses=size===1?[groups.get("power")[0]]:courses.slice(0,-1);
    const nextIds=new Set([...nextCourses,...bank.pools].flatMap(c=>c.keys));
    const nextBank={...bank,courses:nextCourses,members:Object.fromEntries([...nextIds].map(k=>[k,full.members[k]]))};
    const next=await multiFixture(nextBank,{loadBytes:k=>objects.get(k),issuer:seed.issuer,generation:2,
      previous:seed.checkpoint.digest,split:splitCatalog});
    usage.nextImportWallMs=await install(next);
    await measure("generation switched",3,nextCourses);
    if (diagnostics) await measure("warm after switch",1,nextCourses);
    assert(ip<251);
    const grouped=Object.fromEntries([...new Set(samples.map(x=>x.label))].map(k=>{
      const a=samples.filter(x=>x.label===k), n=a.reduce((s,v)=>s+v.attempted,0);
      return [k,{n,errors:a.reduce((s,v)=>s+v.errors,0),
        ...((k==="warm serial")?profile(a.map(v=>v.p50)):{p50:a[0].p50,p95:a[0].p95,max:a[0].max})}];
    }));
    report.push({fixedSittings:size,pools:pools.length,memberCount:ids.size,grouped,catalogObjectBytes:[...seed.objects.values()].reduce((s,b)=>s+b.length,0),usage,samples});
    console.error("isolated cohort result",JSON.stringify(report.at(-1)));
  } finally {profileHeap?.close(); await r.dispose();}
}
const limitCheck="Node process CPU/RSS include fixture and local transport cost, and do not report workerd per-invocation CPU/128 MiB safety.";
console.log(JSON.stringify({environment:{node:process.version,mode:"local signed Miniflare D1/R2; no metered runtime",limitCheck},report},null,2));
