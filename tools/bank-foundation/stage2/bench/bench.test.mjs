import test from "node:test";
import assert from "node:assert/strict";
import {fileURLToPath} from "node:url";
import {join} from "node:path";
import {selectorInput,vector,sha,asModule} from "./fixture-host.mjs";
import {maxGroup,pair,frontier} from "./diversity.mjs";
import {algorithms,prepare,syntheticFixture,benchmark,select,violations,stress} from "./benchmark.mjs";
const online=process.env.BENCH_ONLINE||fileURLToPath(new URL("../../../online/",import.meta.url));
test("maximum all-pairs group agrees with independent brute-force over 180 graphs",()=>{
  for(let n=1;n<=9;n++)for(let trial=0;trial<20;trial++){
    const a=Array.from({length:n},()=>new Set());
    for(let i=0;i<n;i++)for(let j=0;j<i;j++){
      const p=parseInt(sha(JSON.stringify([trial,i,j])).slice(0,4),16);
      if(p%20<trial){a[i].add(j);a[j].add(i);}
    }
    let optimum=0;
    for(let mask=1;mask<(1<<n);mask++){
      const ids=a.map((_,i)=>i).filter(i=>mask&(1<<i));
      if(ids.length>optimum&&ids.every(i=>ids.every(j=>i===j||a[i].has(j))))optimum=ids.length;
    }
    assert.equal(maxGroup(a).exact,optimum);
  }
});
test("truncated frontier returns bounds not optimum; directional collision union",()=>{
  const a=[{id:"a",family:"A",ancestor:"I"},{id:"b",family:"B",ancestor:"J"}];
  const b=[{id:"c",family:"A",ancestor:"J"},{id:"d",family:"D",ancestor:"K"}];
  assert.deepEqual(pair(a,b),{id:0,family:1,related:2});assert.deepEqual(pair(a,b),pair(b,a));
  const m=frontier([a,b]);assert.deepEqual(m.frontier.map(x=>x.exact),[1,1,2]);
  const t=frontier([a,b],1);assert.equal(t.status,"HOLD");assert(t.frontier.every(v=>v.exact===null&&v.lower<=v.upper));
  assert.equal(frontier(new Array(129).fill(a)).status,"HOLD");
});
test("synthetic fixture cannot be a real runtime paper; U remains U and all scored paths sum to 100",async()=>{
  const rt=await asModule(join(online,"empirical-runtime.mjs"));
  for(const subject of ["law","power","theory"]){
    const f=prepare(await syntheticFixture(online,subject,50));
    assert.equal(rt.comparablePapers(f.profiles,f.rules),false);
    assert([...f.admitted.values()].every(x=>x.holds.length&&!x.versions&&!x.reviewer));
    const source=JSON.stringify(f.profiles),sel=select("online-mrv",f,selectorInput(f,7));
    assert.equal(sel.status,"PASS");assert(sel.run.measurement.unknown>0);assert.equal(JSON.stringify(f.profiles),source);
    assert.equal(Object.keys(sel.run.realized.scoring).length,subject==="theory"?2:1);
    assert.equal(stress(f).capped.reason,"search_budget");
  }
});
test("negative controls catch category, family, points, subject and date output corruption",async()=>{
  const f=prepare(await syntheticFixture(online,"law",50));
  const {run}=select("online-mrv",f,selectorInput(f,47));
  for(const [patch,why] of [[{family:"zz"},"material"],[{points:[777]},"points"],
    [{subject:"power"},"material"],[{category:"R2",subtype:"R2c"},"class"],
    [{legalAsOf:"1960-01-01"},"material"],[{skill:"xxx"},"skill"],
    [{digest:"a".repeat(64)},"unknown-digest"]]){
    const bad=structuredClone(run);Object.assign(bad.rows[0],patch);
    assert(violations(f,bad).includes(why));
  }
  const dup=structuredClone(run);dup.rows[0]=dup.rows[1];
  assert(violations(f,dup).includes("duplicate-id"));
});
test("front-end history adapter: fifth input and unknown digest cannot replace earlier observations",async()=>{
  const f=prepare(await syntheticFixture(online,"power",150));
  const h=Array.from({length:5},(_,i)=>vector(f.d.composeEmpiricalD(selectorInput(f,i))));
  for(let i=0;i<10;i++){
    const choose=recent=>f.d.composeEmpiricalD(selectorInput(f,i,recent));
    assert.deepEqual(choose(h),choose(h.slice(0,4)));
    const bogus=[Array(17).fill("not-admitted")];
    assert.deepEqual(choose(bogus),choose([]));
  }
});
test("unimplemented methods have no invented counters, infeasibility or objective",async()=>{
  const f=prepare(await syntheticFixture(online,"law",50));
  for(const m of algorithms.slice(1)){
    const r=await benchmark(f,online,m,4);
    assert.equal(r.status,"UNSUPPORTED");
    for(const key of ["operations","constraints","overlap","exposure","difficulty"])assert.equal(r[key],null);
    assert.deepEqual(r.solver,{feasible:null,objective:null,upperBound:null,optimumProven:false,conflictMinimality:"not-claimed"});
  }
  const broken={...f,d:{composeEmpiricalD:()=>{throw new Error("fixture");}}};
  assert.equal(select("online-mrv",broken,{}).status,"ERROR");
});
test("function entry counters and repeated seed schedule are actual measured values",async()=>{
  const f=prepare(await syntheticFixture(online,"power",50));
  const a=await benchmark(f,online,"online-mrv",0),b=await benchmark(f,online,"online-mrv",4);
  assert.equal(a.status,"PASS");assert.equal(b.status,"PASS");assert.equal(a.constraints.violations,0);
  assert.equal(a.operations.mrvVisitEntries,(f.rules.slots.length+1)*a.constraints.attempted);
  assert.equal(a.operations.recencyPreferEntries,0);assert(b.operations.recencyPreferEntries>0);
  assert.equal(a.profileAndCategoryTrace,b.profileAndCategoryTrace);
  assert(a.difficulty.levels.unrated>0&&a.difficulty.calibrated5===null);
  assert.equal(a.overlap.pairs,32*31/2);assert.equal(a.exposure.comparedWithPrevious.papers,31);
  assert.equal(a.exposure.firstSeenInSequence.newItems,new Set(f.candidates.map(c=>c.id)).size);
});
test("hardware read order cannot alter the fixture fingerprint; altered demand must",()=>{
  function sample(order,level="extended"){
    const obj={a:"foundation",b:level},candidates=[{digest:"a"},{digest:"b"}];
    const store=new Map(order.map(k=>[k,JSON.stringify({meta:{demand:{level:obj[k],stages:1}}})]));
    return prepare({kind:"reviewed-local-only",candidates,profiles:[],rules:{},admitted:new Map(),ctx:{store}}).fixtureHash;
  }
  assert.equal(sample(["a","b"]),sample(["b","a"]));
  assert.notEqual(sample(["a","b"]),sample(["b","a"],"standard"));
});
