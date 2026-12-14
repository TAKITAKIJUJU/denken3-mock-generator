// No production source changes or generated code. The local in-process V8
// profiler counts calls in the actual selector module; no remote inspector.
import assert from "node:assert/strict";
import {Session} from "node:inspector/promises";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {readFile,realpath} from "node:fs/promises";
import {sha,seed,asModule,selectorInput,token,vector,vectorKey,exposure,subjects} from "./fixture-host.mjs";
import {unique,count,pair} from "./diversity.mjs";
export const algorithms=["online-mrv","branch-bound","beam","prepared-pool","cp-sat"];
export const sampleCases=Object.freeze({namespace:"D-assembly-v1",draws:32,history:[0,1,4],scales:[50,150,500]});
const copy=x=>JSON.parse(JSON.stringify(x));
const emptyVerification={feasible:null,objective:null,upperBound:null,optimumProven:false,conflictMinimality:"not-claimed"};
function envelope(f,method,historyLength){
  return {method,subject:f.subject,kind:f.kind,candidateCount:f.candidates.length,profileCount:f.profiles.length,
    fixtureHash:f.fixtureHash,historyLength,status:"UNSUPPORTED",reason:"algorithm-not-linked",
    operations:null,constraints:null,overlap:null,exposure:null,difficulty:null,solver:{...emptyVerification}};
}
// Shape-only mechanics fixture, never a material. There is no body, catalog,
// admission, manifest, review signature, origin evidence or writable store.
// Synthetic proofs are deliberately incompatible with the runtime guard.
export async function syntheticFixture(online,subject,amount){
  assert(subjects.includes(subject)&&sampleCases.scales.includes(amount));
  const d=await asModule(join(online,"empirical-d.mjs"));
  const input=JSON.parse(await readFile(join(online,subject==="theory"?"theory-shape.json":"completion-shapes.json")));
  const rules=subject==="theory"?input:input[subject];
  const profiles=["2023-08-20","2025-08-31"].map((sittingDay,k)=>{
    const id="__bench_no_body__"+subject+k;
    const slots=rules.slots.map((s,i)=>({...s,topic:"fixture-T"+(i%5),skill:"fixture-S"+i,
      secondary:i%4?[]:["fixture-secondary"],demand:["knowledge","calculation","mixed"][i%3],
      evidence:sha("fixture-only "+id+i),
      ...(i%5===0?{category:"U",allowed:["N","R2a"],confirmed:false,holdReason:"mechanics"}:
       {category:"R2",subtype:"R2a",confirmed:true,originDay:"2015-01-01",originRef:"dummy"+i})}));
    const fake="https://www.shiken.or.jp/__NOT_REAL_OFFLINE_FIXTURE__/"+id;
    return {subject,id,slots,seconds:rules.profile.minutes*60,comparison:"no material, mechanics only",
      sittingDay,basis:"synthetic",observedLegalAsOf:sittingDay.slice(0,4)+"-04-01",
      state:"bounded",paper:fake,answers:fake+"-dummy",evidence:sha(id)};
  });
  const candidates=[],admitted=new Map(),demand=new Map();
  for(let j=0;j<amount;j++){
    const p=profiles[j%2],i=Math.floor(j/2)%p.slots.length,slot=p.slots[i];
    const v=Math.floor(j/(2*p.slots.length)),id="dummy-"+subject+"-"+j;
    // Some IDs share a family; U gives feasible alternatives, not odds.
    const family=p.id+"-family-"+i+"-"+(i%4===0?Math.floor(v/2):v);
    const c={subject,profileIds:[p.id],number:slot.number,targetNumber:slot.number,
      group:slot.group,points:slot.points,section:slot.section,skill:slot.skill,topic:slot.topic,
      secondary:slot.secondary,demand:slot.demand,id,family,digest:sha("non-material:"+id),
      legalAsOf:rules.profile.legal_reference_day,
      ...(slot.category==="U"&&v%2===0?{category:"N",origin:"original"}:
        {category:"R2",subtype:"R2a",origin:"modified",originDay:"2015-01-01",
         originRef:"mock-only-"+j,originSitting:"dummy-date-"+i,ancestor:"mock-prior-"+family})};
    candidates.push(c);
    admitted.set(c.digest,{...copy(c),signature:d.profileKey(c),primaryVerified:true,keyVerified:true,
      ownerRights:true,displayVerified:true,holds:["SYNTHETIC_NO_BODY_NO_ADMISSION"]});
    // Optional metadata is intentionally incomplete to test honest handling.
    if(j%6)demand.set(c.digest,{level:["foundation","standard","extended"][j%3],stages:1+(i%5)});
  }
  return {kind:"synthetic-NEVER-release",subject,profiles,rules,candidates,admitted,d,demand,
    byDigest:new Map(candidates.map(c=>[c.digest,c]))};
}
export function prepare(f){
  if(f.kind==="reviewed-local-only"){
    // Parallel object loads finish in variable order; preserve pinned descriptor order.
    f.demand=new Map(f.candidates.map(({digest})=>[digest,JSON.parse(f.ctx.store.get(digest)).meta.demand]));
  }
  f.fixtureHash=sha(JSON.stringify([f.kind,f.manifest??null,f.profiles,f.rules,f.candidates,
    [...f.admitted],[...f.demand],sampleCases]));
  return f;
}
export async function countOperations(online,run){
  const url=pathToFileURL(await realpath(resolve(online,"empirical-d.mjs"))).href;
  const session=new Session();session.connect();
  try{
    await session.post("Profiler.enable");
    await session.post("Profiler.startPreciseCoverage",{callCount:true,detailed:false});
    const value=run();
    const {result}=await session.post("Profiler.takePreciseCoverage");
    await session.post("Profiler.stopPreciseCoverage");await session.post("Profiler.disable");
    const targets=result.filter(x=>x.url===url);
    assert.equal(targets.length,1,"selector method accounting not available");
    const calls=name=>targets[0].functions.filter(f=>f.functionName===name).reduce((v,f)=>v+f.ranges[0].count,0);
    assert(calls("composeEmpiricalD")>0,"no calls recorded");
    return {value,operations:{selectorCalls:calls("composeEmpiricalD"),
      mrvVisitEntries:calls("visit"),recencyPreferEntries:calls("prefer"),proofMatchCalls:calls("proofMatches")}};
  }finally{session.disconnect();}
}
// Independent position-by-position checker; avoids relying on just a hash or
// the selector's own measure function. Count failed invariants, not questions.
export function violations(f,r){
  const out=[];
  const require=(ok,why)=>{if(!ok)out.push(why);};
  const p=f.profiles.find(x=>x.id===r?.profileId);
  if(!p||r.stage!=="ready"||!Array.isArray(r.rows)||r.rows.length!==p.slots.length)return ["shape"];
  const items=r.rows.map(x=>f.byDigest.get(x.digest));
  if(items.includes(undefined))return ["unknown-digest"];
  for(const k of ["id","digest","family","originRef","ancestor"]){
    const vals=items.map(c=>c[k]).filter(Boolean);
    require(unique(vals).length===vals.length,"duplicate-"+k);
  }
  require(!items.every(x=>x.originSitting&&x.originSitting===items[0].originSitting),"single-paper");
  for(const [i,c] of items.entries()){
    const s=p.slots[i],row=r.rows[i],t=f.rules.slots[i];
    require(row.number===s.number&&c.targetNumber===s.number&&t.number===s.number,"position");
    require(c.subject===p.subject&&f.subject===p.subject&&(!c.profileIds||c.profileIds.includes(p.id)),"scope");
    require(f.admitted.has(c.digest),"missing-proof");
    require(row.id===c.id&&row.family===c.family&&row.subject===c.subject&&row.origin===c.origin&&
      row.originDay===(c.originDay??null)&&row.originSitting===(c.originSitting??null)&&
      row.originRef===(c.originRef??null)&&row.legalAsOf===(c.legalAsOf??null),"material");
    for(const k of ["topic","section","demand","skill","group"]){
      require((row[k]??null)===(c[k]??null)&&(c[k]??null)===(s[k]??null),k);
    }
    require(t.section===s.section&&(t.group??null)===(s.group??null),"rules");
    require([c.points,row.points,t.points].every(x=>vectorKey(x)===vectorKey(s.points)),"points");
    require([row.secondary,c.secondary].every(xs=>Array.isArray(xs)&&
      vectorKey([...xs].sort())===vectorKey([...s.secondary].sort())),"subfields");
    require((s.category==="U"?s.allowed:[token(s)]).includes(token(c))&&token(row)===token(c),"class");
    require(c.category==="N"||c.originDay<p.sittingDay,"origin-time");
    require(p.subject!=="law"||c.legalAsOf===f.rules.profile.legal_reference_day,"law-reference");
  }
  const routes=f.subject==="theory"?["17","18"]:["all"];
  for(const chosen of routes){
    const scored=items.filter(c=>!c.group||c.targetNumber===chosen);
    require(scored.flatMap(c=>c.points).reduce((a,b)=>a+b,0)===100,"scoring-total");
    require(scored.length===(f.subject==="theory"?17:p.slots.length),"scored-count");
  }
  if(f.ctx&&!out.length){
    try{f.tool.checkAssignment(f.ctx,p,r,items);}
    catch{out.push("independent-assignment");}
  }
  return out;
}
export function select(method,f,input){
  if(method!=="online-mrv")return {status:"UNSUPPORTED",reason:"algorithm-not-linked"};
  try{
    const run=f.d.composeEmpiricalD(input);
    if(run?.stage==="ready"){
      const failed=violations(f,run);
      return {status:failed.length?"FAIL":"PASS",run,failed};
    }
    return {status:run?.reason==="invalid_input"?"ERROR":"HOLD",reason:run?.reason??"no-result"};
  }catch{return {status:"ERROR",reason:"selector-threw"};}
}
function simulate(f,method,historyLength){
  const stages=[],levels=[],failed=[],seen=[],ordered=[],allPapers=[],contexts=[],reasons=[],marks=[];
  const difficulty={source:f.kind==="reviewed-local-only"?"declared-demand-not-calibrated":"mechanics-markers-only",
    calibrated5:null,observedCorrectRate:null,personalRating:null};
  for(let i=0;i<sampleCases.draws;i++){
    const n=seed(sampleCases.namespace+"/"+f.subject,i);
    const recent=ordered.slice(0,historyLength);
    const r=select(method,f,selectorInput(f,n,recent));
    marks.push(r.status);
    if(r.status!=="PASS"){failed.push(...(r.failed||[]));reasons.push(r.reason||"invalid-result");continue;}
    const digests=vector(r.run),candidates=digests.map(h=>f.byDigest.get(h));
    const now=exposure(f,digests,recent),ever=exposure(f,digests,ordered);
    if(now.any!==r.run.recency.overlap)failed.push("recency-measure");
    const previous=ordered.length?exposure(f,digests,ordered.slice(0,1)):null;
    seen.push({now,ever,previous});
    allPapers.push(candidates);
    for(const digest of digests){
      const info=f.demand.get(digest);
      levels.push(info?.level??"unrated");stages.push(info?.stages??"unrated");
    }
    contexts.push(JSON.stringify([r.run.profileId,r.run.rows.map(token)]));
    ordered.unshift(digests);
  }
  const hist={id:[],family:[],related:[]};
  for(let i=0;i<allPapers.length;i++)for(let j=0;j<i;j++){
    const hit=pair(allPapers[i],allPapers[j]);
    for(const k of Object.keys(hist))hist[k].push(hit[k]);
  }
  const totals=k=>{
    const arr=seen.map(row=>row[k]).filter(Boolean);
    const sum=field=>arr.reduce((n,s)=>n+s[field],0);
    return {papers:arr.length,slots:sum("slots"),newItems:sum("slots")-sum("item"),newFamilies:sum("slots")-sum("family"),
      noKnownOverlap:sum("slots")-sum("any")};
  };
  const constraintStats={attempted:marks.length,outcomes:count(marks),violations:failed.length,
    failedInvariants:count(failed),reasons:count(reasons)};
  return {status:failed.length||marks.includes("FAIL")?"FAIL":marks.includes("ERROR")?"ERROR":marks.includes("HOLD")?"HOLD":"PASS",
    reason:reasons[0]||null,constraints:constraintStats,profileAndCategoryTrace:sha(JSON.stringify(contexts)),
    overlap:{pairs:hist.id.length,id:count(hist.id),family:count(hist.family),related:count(hist.related)},
    exposure:{firstSeenInSequence:totals("ever"),notSeenInInput:totals("now"),comparedWithPrevious:totals("previous"),
      uniquePapers:unique(ordered.map(vectorKey)).length,
      uniqueFamiliesOfPapers:unique(allPapers.map(xs=>vectorKey(xs.map(x=>x.family).sort()))).length},
    difficulty:{...difficulty,levels:count(levels),stages:count(stages)}};
}
export async function benchmark(f,online,method,historyLength){
  assert(f.fixtureHash&&algorithms.includes(method)&&sampleCases.history.includes(historyLength));
  const base=envelope(f,method,historyLength);
  if(method!=="online-mrv")return base;
  const {value,operations}=await countOperations(online,()=>simulate(f,method,historyLength));
  assert.equal(operations.selectorCalls,sampleCases.draws);
  assert(operations.mrvVisitEntries>=sampleCases.draws&&operations.proofMatchCalls>=sampleCases.draws*f.candidates.length);
  return {...base,...value,operations,solver:{...emptyVerification,feasible:value.status==="PASS"?true:null}};
}
// A hard failure and a finite-budget interruption are not both infeasibility.
export function stress(f){
  const first=select("online-mrv",f,selectorInput(f,0));assert.equal(first.status,"PASS");
  const profile=f.profiles.find(x=>x.id===first.run.profileId);
  assert(f.profiles.length>=2);
  const masks=[profile,...f.profiles.filter(x=>x!==profile)].map(p=>{
    const anchor=p.slots.find(s=>s.category!=="U");
    return row=>f.d.matchesObservedSlot(row,p,anchor);
  });
  const strip=n=>f.candidates.filter(c=>!masks.slice(0,n).some(m=>m(c)));
  const fallback=select("online-mrv",f,selectorInput(f,0,[],{candidates:strip(1)}));
  assert(fallback.status==="PASS"&&fallback.run.alternative&&fallback.run.skipped[0].reason==="slot_supply");
  const cases={allMissing:{candidates:strip(masks.length)},missingProof:{admitted:new Map()},
    capped:{maxNodes:1},invalid:{maxNodes:0}};
  const results=Object.fromEntries(Object.entries(cases).map(([k,extra])=>[k,select("online-mrv",f,selectorInput(f,0,[],extra))]));
  for(const k of ["allMissing","missingProof"])assert(results[k].status==="HOLD"&&results[k].reason==="verified_supply_insufficient");
  assert(results.capped.status==="HOLD"&&results.capped.reason==="search_budget");
  assert(results.invalid.status==="ERROR"&&results.invalid.reason==="invalid_input");
  return {fallback:"explicit-alternate-observed-paper",...results};
}
