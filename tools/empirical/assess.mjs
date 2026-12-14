// Run after compilation as well as on the parent. No deployment or network.
// Private reports include constraints and should not be copied to a guest.
import assert from "node:assert/strict";
import {readFile,writeFile,mkdir} from "node:fs/promises";
import {join} from "node:path";
import {context,enumerate,bucket,sha,raw,sig,token,slotKey,checkAssignment,choices,verifyObservation} from "./multi-lib.mjs";
const [online,packet,bank,out,ledgerPath,...drafts]=process.argv.slice(2);
assert(bank,"usage: node assess.mjs ONLINE PACKET PRIVATE_BANK [PRIVATE_OUTPUT] [LEDGER.json] [DRAFT_PROFILE.json ...]");
const ctx=await context(online,packet,bank,ledgerPath);
const {m,a,admitted,d,rules,runtime,store,catalog,pins,ledger,ledgerHash,subject}=ctx;
const exact=enumerate(ctx),scenarios=new Map(m.profiles.map(p=>[p.id,p])),sampled={},selected={},skipped={},reasons={};
assert.equal(exact.compositions.size,a.compositionCount);
const counts=(items,fn=x=>x)=>items.reduce((r,k)=>{const v=fn(k);r[v]=(r[v]||0)+1;return r;},{});
const add=(r,key,n=1)=>{r[key]=(r[key]||0)+n;};
const scoring=(v,choice)=>v.filter(c=>!c.group||c.targetNumber===choice);
const sourceFacts=new Map(m.candidates.filter(c=>c.category!=="N").map(c=>[c.id,
  ledger.ancestry[c.originSitting+":"+JSON.parse(store.get(c.digest)).meta.origin.position.slice(1).padStart(2,"0")]]));
const sourceEra=c=>sourceFacts.get(c.id)?.era||"newly-authored-not-an-observed-N";
const sourceIdentity=c=>sourceFacts.get(c.id)?.ancestor||c.family;
const vectors=rows=>Object.keys(rows).sort().map(k=>[k,rows[k]]);
function overlap(entries,fn){
  const combos=entries.map(set=>new Set(set.map(fn))),n=combos.length;
  if(!n)return null;
  const always=[...combos[0]].filter(id=>combos.every(c=>c.has(id))).length;
  const h={};let sum=0;
  for(let i=0;i<n;i++)for(let j=i+1;j<n;j++){
    let eq=0;
    for(const id of combos[i])if(combos[j].has(id))eq++;
    add(h,eq);sum+=eq;
  }
  const pairs=n*(n-1)/2;
  return {independentSets:new Set(combos.map(xs=>JSON.stringify([...xs].sort()))).size,
    sharedByAll:always,sharedPct:+(100*always/entries[0].length).toFixed(2),
    pairs,histogram:h,meanOverlap:pairs?+(sum/pairs).toFixed(3):null};
}
function metrics(sets){
  const list=[...sets.values()];
  // The number of distinct structural *signatures* is a proxy; never claim
  // that differently-labelled families prove a novel task or a novel method.
  const skeleton=x=>JSON.stringify([x.topic,[...x.secondary].sort(),x.skill,x.demand,x.section,x.group??null,x.points]);
  const response={count:list.length,id:overlap(list,c=>c.id),family:overlap(list,c=>c.family),
    dedupByKnownAncestorOrFamily:overlap(list,sourceIdentity),
    skillPositionProfiles:new Set(list.map(s=>JSON.stringify(s.map(skeleton)))).size,
    reuseTokenProfiles:new Set(list.map(s=>JSON.stringify(s.map(token)))).size};
  if(subject==="theory"){
    response.elective={};
    for(const n of ["17","18"]){
      const paths=list.map(set=>scoring(set,n));
      response.elective[n]={id:overlap(paths,c=>c.id),family:overlap(paths,c=>c.family)};
    }
  }
  return response;
}
const privateResults={};const supplyQueue=[],scenariosBySitting=new Map();
for(const [id,p] of scenarios){
  const stat=exact.profiles.get(id),measured=d.measureProfile(p,rules);
  const feasibility=verifyObservation(ctx,p);
  const eraReference=i=>{
    const from=ledger.ancestry[feasibility.slots[i].key].source;
    return from?ledger.ancestry[from].era:null;
  };
  const slots=p.slots.map((s,i)=>{
    const candidates=stat.buckets[i].filter(c=>stat.used.has(c.id));
    const alternatives=s.category==="U"?s.allowed:[token(s)];
    const result={subject,profileId:id,observedSlotEvidence:s.evidence,number:s.number,section:s.section,group:s.group,
      points:s.points,topic:s.topic,secondary:s.secondary,skill:s.skill,demand:s.demand,
      observed:s.category,allowed:alternatives,realizedEligibleTokens:counts(candidates,token),
      observedPriorEra:eraReference(i),candidateOrigins:counts(candidates,sourceEra),
      supply:candidates.length,families:new Set(candidates.map(c=>c.family)).size,
      sameVectorSubstitutes:candidates.filter(c=>candidates.some(k=>c.id!==k.id&&token(c)===token(k))).length};
    if(result.families<2){
      const permitted=alternatives.filter(t=>t!=="R0");
      supplyQueue.push({...result,action:!candidates.length?"no_supply":candidates.length===1?"single_item":"single_family",
        allowedProduction:permitted,originRoute:alternatives.includes("R0")?"verify-existing-source-only":null,
        dateBefore:p.sittingDay,legalReference:rules.profile.legal_reference_day,observedLegalAsOf:p.observedLegalAsOf??null,
        subjectRules:m.rules,manifest:pins.manifest,catalog,gate:permitted.length?"independent-review-required":"source-verification-only"});
    }
    return result;
  });
  scenariosBySitting.set(p.sittingDay,p);
  const confirmations=p.slots.filter(s=>s.category!=="U");
  const unique=new Map();for(const items of stat.sets.values())for(const c of items)unique.set(c.id,c);
  const dist={};const patterns={};const originEraVectors={};
  const observedPriorEras=counts(slots.filter(s=>s.observedPriorEra),s=>s.observedPriorEra);
  const confirmedDemandBySection=counts(slots,s=>[s.section,s.group||"required",s.demand].join(":"));
  for(const [key,items] of stat.sets){
    const candidatePoints={};
    for(const c of items)add(candidatePoints,token(c),c.points.reduce((x,y)=>x+y,0));
    add(dist,JSON.stringify([vectors(counts(items,token)),vectors(candidatePoints)]));
    add(patterns,JSON.stringify(items.map(token)));
    add(originEraVectors,JSON.stringify(vectors(counts(items,sourceEra))));
  }
  privateResults[id]={sittingDay:p.sittingDay,scope:"published written only; unknowns are not new",
    jointAssignmentsChecked:stat.examined,rejected:stat.rejected,known:confirmations.length,observed:p.slots.length,
    confirmedPct:feasibility.knownPct,widthPct:feasibility.widthPct,
    observedCategories:measured.counts,observedBounds:measured.bounds,demand:measured.demands,
    skillDemandPositions:slots,topics:measured.topics,materialCompositions:metrics(stat.sets),
    interchangeable:slots.filter(s=>s.supply>1).length,changeableFamily:slots.filter(s=>s.families>1).length,
    eligibleItems:unique.size,eligibleByKind:counts([...unique.values()],token),
    observedPriorEras,originEras:counts([...unique.values()],sourceEra),originEraVectors,confirmedDemandBySection,
    realizedVectors:patterns,realizedQuantityAndPoints:dist};
}
const coverage=[];
const draftProfiles=[];
for(const file of drafts){
  const parsed=JSON.parse(await readFile(file));
  for(const p of Array.isArray(parsed)?parsed:[parsed]){
    if(p.subject===subject&&!scenariosBySitting.has(p.sittingDay)){
      verifyObservation(ctx,p);draftProfiles.push(p);
    }
  }
}
for(const [key,point] of Object.entries(ledger.current).filter(([,p])=>p.subject===subject)){
  const live=scenariosBySitting.get(point.sittingDay),draft=draftProfiles.find(p=>p.sittingDay===point.sittingDay);
  const detail={key,sittingDay:point.sittingDay,known:point.known,displayed:point.displayed,knownPct:point.knownPct,
    widthPct:point.widthPct,observed:point.classificationCounts,
    usable:!!live&&!!exact.profiles.get(live.id).sets.size,
    sourceBankLeads:point.slots.filter(s=>s.hasBankLead).length,
    demandReviewedBeforeRelease:point.slots.filter(s=>s.reviewedDemand).length,
    difficultyBookProxy:counts(point.slots,s=>s.bookDifficultyProxy||"unlinked")};
  if(!live){
    detail.hold=point.allUnknown?"no_classified_observation":draft?"not_independently_admitted":"fine_profile_or_slot_supply_unreviewed";
    detail.approvedForThisSitting=0;
    if(draft){
      const oldFits=choices(draft,m.candidates,d);
      detail.provisionalSignatureMatches=oldFits.filter(z=>z.length).length;
      detail.pending=draft.slots.map((s,i)=>({...s,provisionalMatches:oldFits[i].length,gate:"HOLD, no new approval"}));
    }else detail.pending=point.slots.map(s=>({...s,gate:"coarse lead, not approved for generation"}));
  }
  coverage.push(detail);
}
const args={profiles:m.profiles,rules,candidates:m.candidates,admitted};
const r=(seed,extra)=>d.composeEmpiricalD({...args,seed,...extra});
const reached=new Map(),repeats={},hits=new Map(),signatures=[];
const seeds=1024;
for(let i=0;i<seeds;i++){
  const seed=parseInt(sha("empirical-QA-"+i).slice(0,8),16);
  const run=r(seed);
  if(run.stage!=="ready"){add(reasons,run.reason);continue;}
  add(sampled,run.sampledProfileId);add(selected,run.profileId);
  for(const s of run.skipped)add(skipped,s.reason);
  const key=sig(run.rows),known=exact.compositions.get(key);
  assert(known&&exact.profiles.get(run.profileId).sets.has(key));
  if(!hits.has(key))hits.set(key,seed);
  if(!reached.has(run.profileId))reached.set(run.profileId,new Set());
  reached.get(run.profileId).add(key);
  if(i<64)signatures.push({seed,profile:run.profileId,sha:sha(key),alternative:run.alternative});
}
const checklist=Object.fromEntries([...reached].map(([id,keys])=>[id,keys.size]));
const store2=new Map(store);
for(const key of [pins.manifest,pins.admission])store2.set(key,await raw(packet,key));
for(const [key,seed] of hits){
  const b=await runtime.buildEmpirical({bucket:bucket(store2),release:{...pins,catalog},subject,rules,seed,label:"QA"});
  assert.equal(b.maximum,100);assert.equal(b.generated,0);assert.equal(JSON.stringify(b.empirical.items),key);
  const selectedProfile=scenarios.get(b.empirical.profile);
  const repeat=r(seed,{previousDigests:b.empirical.items});
  const changed=sig(repeat.rows)!==key;
  assert.equal(repeat.profileId,b.empirical.profile);
  assert.deepEqual(repeat.rows.map(token),exact.compositions.get(key).map(token));
  assert.equal(changed,repeat.repeat==="avoided");
  checkAssignment(ctx,selectedProfile,repeat,exact.compositions.get(sig(repeat.rows)));
  add(repeats,repeat.repeat);
  const expected=[...exact.profiles.get(b.empirical.profile).sets].some(([k,v])=>
    k!==key&&JSON.stringify(v.map(token))===JSON.stringify(repeat.rows.map(token)));
  assert.equal(changed,expected);
}
// Fixed seeds and the same sample history isolate the selector change.
const sequence=[];let lower=0,unchanged=0,higher=0,selectedOverlap=0,baseOverlap=0,mandatory=0,budgetHits=0;
const sample=160;
const index=new Map(m.candidates.map(q=>[q.digest,q]));
const knownIdentity=c=>[c.id,c.family,c.originRef,c.ancestor].filter(Boolean);
for(let i=0;i<sample;i++){
  const seed=parseInt(sha("recency-QA-"+i).slice(0,8),16);
  const h=sequence.slice(0,4);
  const a=r(seed,{previousDigests:h[0]??null}),b=r(seed,{previousDigests:h[0]??null,recentDigests:h});
  assert.equal(a.stage,"ready");assert.equal(b.stage,"ready");
  assert.equal(a.profileId,b.profileId);assert.deepEqual(a.rows.map(token),b.rows.map(token));
  assert.deepEqual(a.measurement.bounds,b.measurement.bounds);
  const prior=new Set(h.flatMap(row=>row.flatMap(d=>knownIdentity(index.get(d)))));
  const overlaps=run=>run.rows.filter(row=>knownIdentity(index.get(row.digest)).some(v=>prior.has(v))).length;
  const x=overlaps(a),y=overlaps(b);
  assert.equal(y,b.recency.overlap);
  assert(y<=x); assert(b.recency.fixed<=y);
  selectedOverlap+=y;baseOverlap+=x;mandatory+=b.recency.fixed;budgetHits+=Number(b.recency.budget);
  if(y<x)lower++;else if(y>x)higher++;else unchanged++;
  sequence.unshift(b.rows.map(q=>q.digest));
}
const uniqueFamilies=new Set(m.candidates.map(c=>c.family)).size;
const overlapThreshold=Math.floor(m.profiles[0].slots.length*.2);
const familyPairsAtMost20Pct=Object.entries(metrics(exact.compositions).family.histogram)
  .reduce((n,[overlap,count])=>n+(Number(overlap)<=overlapThreshold?count:0),0);
const metricsRecency={sample,lower,unchanged,higher,selectedOverlap,baseOverlap,mandatory,budgetHits,
  uniqueFamilies,familyPairsAtMost20Pct,overlapThreshold,scope:"fixed synthetic draw sequences over actually approved items; no real history"};
const blocked=r(0,{admitted:new Map()});assert.equal(blocked.reason,"verified_supply_insufficient");
assert.equal(r(0,{maxNodes:1}).reason,"search_budget");
const demonstrated=[];
if(m.profiles.length>1){
  for(const p of m.profiles){
    const other=m.candidates.filter(c=>!c.profileIds.includes(p.id));
    let alternative;
    for(let i=0;i<128;i++){
      const x=r(i,{candidates:other});
      if(x.stage==="ready"&&x.sampledProfileId===p.id&&x.alternative){alternative=x;break;}
    }
    assert(alternative&&alternative.skipped[0].reason==="slot_supply");
    demonstrated.push({held:p.id,selected:alternative.profileId,reason:alternative.skipped[0].reason});
  }
}
const summary={subject,eligible:exact.candidateIds.size,profiles:m.profiles.length,reachedProfiles:reached.size,
  exact:exact.compositions.size,reached:hits.size,unreached:exact.compositions.size-hits.size,
  common:metrics(exact.compositions).id.sharedByAll,commonFamilies:metrics(exact.compositions).family.sharedByAll,
  commonAncestorOrFamily:metrics(exact.compositions).dedupByKnownAncestorOrFamily.sharedByAll,
  potentialProduction:supplyQueue.filter(q=>q.allowedProduction.length).length,seeds,
  rejectedSeeds:Object.values(reasons).reduce((a,b)=>a+b,0),fallbacks:Object.values(skipped).reduce((a,b)=>a+b,0),
  repeatSuppression:repeats};
const report={summary,exact:metrics(exact.compositions),ledgerHash,catalog,manifest:pins.manifest,admission:pins.admission,
  evidence:"H7–R8 upper prior ancestry only; 7 recent PBT scenarios for eligibility, not a CBT rate. Each scenario uniform, not weighted by candidate count. No unseen target, no inferred imputation.",
  caveats:["Category intervals are not probabilities; U remains unclassified.",
    "Only confirmed link chains can be deduplicated as known ancestry. Original-item family names and skill signatures are conservative proxies, not proofs of structural novelty.",
    "Source-year comparisons are descriptive and impose no arbitrary era weight. Eligibility always requires a prior source and the exact slot competence.",
    "History can prefer fewer recent IDs, families and confirmed ancestors only within the same draw and per-slot reuse vector. It cannot maximize the share of new questions."],
  privateResults,coverage,recency:metricsRecency,selection:{sampled,selected,reached:checklist,skipped,reasons,seeds,exampleRuns:signatures},
  acceptance:{hydratedConfigurations:hits.size,invalidatedAdmission:blocked.reason,budgetLimit:"search_budget",
    removalFallbackScenarios:demonstrated},productionTargets:supplyQueue};
if(out){
  await mkdir(out,{recursive:true,mode:0o700});
  await writeFile(join(out,subject+".json"),JSON.stringify(report,null,2)+"\n",{mode:0o600});
}
console.log(JSON.stringify(summary));
assert.equal(summary.rejectedSeeds,0);assert.equal(reached.size,m.profiles.length);
