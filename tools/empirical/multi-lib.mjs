// Offline-only shared checks. No script in this folder creates an expert,
// legal or rights approval, nor does it write to a live bucket.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";
export const sha=b=>createHash("sha256").update(b).digest("hex");
export const hex=h=>typeof h==="string"&&/^[a-f0-9]{64}$/.test(h)&&h!=="0".repeat(64);
export const data=async p=>JSON.parse(await readFile(p));
export const raw=async(dir,h)=>{
  assert(hex(h),"invalid object address");const bytes=await readFile(join(dir,"objects",h));
  assert.equal(sha(bytes),h,"object digest mismatch");return bytes;
};
export const token=s=>s.category==="R2"?s.subtype:s.category;
export const sig=xs=>JSON.stringify(xs.map(x=>x.digest));
export const slotKey=(subject,day,number)=>[subject,
  +day.slice(0,4)-Number(+day.slice(5,7)<=3),+day.slice(5,7)<=3?"second":"first",
  ...(number?[String(number).padStart(2,"0")]:[])].join(":");
export async function context(online,packet,bank,ledgerPath){
  const load=n=>import(pathToFileURL(resolve(online,n+".mjs")));
  const [runtime,d,contract,pins,catalog,ledgerBytes]=await Promise.all([
    load("empirical-runtime"),load("empirical-d"),load("contracts"),
    data(join(packet,"pins.json")),readFile(join(bank,"catalog.sha256"),"utf8").then(s=>s.trim()),
    readFile(ledgerPath||new URL("./ledger.json",import.meta.url))
  ]);
  // Frozen once after replaying the checked earlier survey. A new data
  // release must be reviewed explicitly, never substituted by filename.
  const ledger=JSON.parse(ledgerBytes);
  const [m,a,cat]=await Promise.all([raw(packet,pins.manifest),raw(packet,pins.admission),raw(bank,catalog)].map(async b=>JSON.parse(await b)));
  const subject=m.subject;
  assert(["theory","power","law"].includes(subject));
  const frozen="01fdb96fd074650125a102a6775796434a9e2ce4af0b984835496b21b2ede3e2";
  const powerCorrection="8e6cdd90d5f6543571eb66851c27896566133b35b90e2c3f86634e8c2f864e3a";
  const hashes=subject==="power"?[frozen,powerCorrection]:[frozen];
  assert(hashes.includes(sha(ledgerBytes)),"unapproved historical census");
  const {rules}=cat.courses.find(r=>r.mode==="D"&&r.rules.profile.subject===subject);
  assert.equal(cat.personal.purpose,"denken3-owner-only-v1");
  assert.equal(pins.qaOnly,false);
  assert(a.scope==="owner-only"&&a.independent===true&&a.until===pins.until&&a.until*1000>Date.now());
  assert.equal(a.manifest,pins.manifest);
  const rulesHash=await contract.fingerprint(rules);
  assert([m,a].every(x=>x.purpose==="denken3-empirical-owner-v1"&&x.subject===subject&&x.catalog===catalog&&x.rules===rulesHash));
  assert(runtime.comparablePapers(m.profiles,rules),"invalid original profile");
  const store=new Map(),admitted=new Map(a.proofs.map(p=>[p.digest,p]));
  assert.equal(admitted.size,a.proofs.length);
  assert.equal(admitted.size,m.candidates.length);
  verifyCandidates(m.candidates);
  await Promise.all(m.candidates.map(async c=>{
    const b=await raw(packet,c.digest);store.set(c.digest,b);
    const p=admitted.get(c.digest);assert(d.proofMatches(c,p,rules));
    assert(p.reviewer!==p.producer&&!/^qa(?:-|$)/.test(p.reviewer)&&!p.holds?.length&&p.guestRights!==true);
    const item=JSON.parse(b);assert.deepEqual(await contract.versions(item.row,rules),p.versions);
    const ancestor=validateMaterial(contract,c,item,rules,ledger);
    if(c.ancestor!==undefined)assert.equal(c.ancestor,ancestor);
  }));
  const ctx={runtime,d,contract,packet,pins,subject,catalog,cat,m,a,rules,admitted,store,ledger,ledgerHash:sha(ledgerBytes)};
  for(const profile of m.profiles)verifyObservation(ctx,profile);
  return ctx;
}
export function verifyObservation({d,rules,ledger,subject},p){
  assert(d.measureProfile(p,rules),"invalid profile contract");
  const point=ledger.current[slotKey(subject,p.sittingDay)];
  assert(point&&!point.allUnknown&&!point.training,"no measured basis");
  assert.equal(point.sittingDay,p.sittingDay);assert.equal(point.paper,p.paper);
  assert.equal(p.answers,p.paper.replace(/_q\d{2}\.pdf$/,"_a01.pdf"));
  if(subject==="law")assert.equal(p.observedLegalAsOf,slotKey(subject,p.sittingDay).split(":")[1]+"-04-01");
  assert.equal(point.slots.length,p.slots.length);
  for(const [i,s] of p.slots.entries()){
    const actual=point.slots[i],record=ledger.ancestry[actual.key];
    assert.equal(actual.number,s.number);assert.equal(actual.section,s.section);
    assert.equal(actual.choice==="elective",!!s.group);
    assert.equal(actual.points,s.points.reduce((a,b)=>a+b,0));
    assert.equal(actual.category,token(s),actual.key+": class changed");
    if(actual.reviewedDemand)assert.equal(actual.reviewedDemand,s.demand,actual.key+": demand differs");
    if(s.category==="U"){
      assert.deepEqual([...s.allowed].sort(),[...actual.allowed].sort(),actual.key+": uncertainty changed");
    }else{
      assert(record.source);assert.equal(ledger.ancestry[record.source].sittingDay,s.originDay);
      // Three producer formats: Japanese reference, official URL, canonical ID.
      const q=/(?:問\s*|#Q|:[AB])(\d{1,2})(?!\d)/.exec(s.originRef);
      assert(q&&+q[1]===+record.source.split(":").at(-1),actual.key+": question mismatch");
    }
  }
  return point;
}
export function verifyCandidates(cs){
  assert(cs.length>0&&cs.length<=2000);
  for(const k of ["id","digest"])assert.equal(new Set(cs.map(c=>c[k])).size,cs.length,"duplicate "+k);
}
export function validateMaterial(contract,c,{row,meta},rules,ledger){
  const slot=rules.slots.find(s=>s.number===c.targetNumber);assert(slot&&slot.number===row.number);
  const auth={mode:"owner-personal",ok:true,enforceDisplay:true};
  contract.provenance(meta,rules,slot,"E",auth);
  contract.requireDisplay(row,meta.origin.kind,auth);
  assert.equal(meta.origin.kind,c.origin);
  assert.equal(meta.id,c.id);assert.equal(meta.family,c.family);assert.equal(meta.day,c.legalAsOf);
  assert.equal(meta.topic,c.topic);assert.deepEqual([...meta.secondary].sort(),[...c.secondary].sort());
  assert(meta.demand.skills.includes(c.skill));
  assert.deepEqual(row.parts.map(p=>p.points),slot.points);
  for(const p of row.parts){
    assert(p.lines.some(s=>typeof s==="string"&&s.trim()));
    assert.equal(p.choices.length,5);assert.equal(new Set(p.choices.map(x=>x.id)).size,5);
    assert(Number.isSafeInteger(p.correct)&&p.correct>=1&&p.correct<=5);
  }
  if(c.category==="N"){assert.equal(meta.origin.kind,"original");return;}
  const o=meta.origin;
  assert.equal(o.item,c.originRef);assert.equal(o.sitting,c.originSitting);
  const fact=ledger.ancestry[o.sitting+":"+o.position.slice(1).padStart(2,"0")];
  assert(fact&&fact.section===o.position[0]&&fact.sittingDay===c.originDay,"incorrect source date/position");
  return fact.ancestor;
}
export const choices=(profile,candidates,d)=>profile.slots.map(s=>candidates.filter(c=>d.matchesObservedSlot(c,profile,s)));
export function enumerate(ctx,m=ctx.m,admitted=ctx.admitted){
  const {d,rules}=ctx, compositions=new Map(),profiles=new Map(),candidateIds=new Set();
  assert(ctx.runtime.comparablePapers(m.profiles,rules));
  for(const p of m.profiles){
    const buckets=choices(p,m.candidates,d),n=buckets.reduce((v,b)=>v*b.length,1);
    assert(n<=50000,"enumeration budget exceeded: do not estimate as exact");
    const stats={buckets,examined:0,rejected:0,sets:new Map(),used:new Set()};
    const search=(i,items)=>{
      if(i<buckets.length){for(const c of buckets[i])search(i+1,[...items,c]);return;}
      stats.examined++;
      const run=d.composeEmpiricalD({profiles:[p],rules,candidates:items,admitted,seed:0});
      if(run.stage!=="ready"){
        assert.equal(run.reason,"verified_supply_insufficient");
        stats.rejected++;return;
      }
      assert.equal(run.profileId,p.id);
      assert.equal(sig(run.rows),sig(items));
      const k=sig(items);compositions.set(k,items);stats.sets.set(k,items);
      items.forEach(c=>{candidateIds.add(c.id);stats.used.add(c.id);});
      checkAssignment(ctx,p,run,items);
    };
    search(0,[]);assert.equal(stats.examined,n);
    profiles.set(p.id,stats);
  }
  return {compositions,profiles,candidateIds};
}
export function checkAssignment({rules,ledger},p,result,items){
  // Deliberately independent of the selector key and search implementation.
  const sum=ns=>ns.reduce((v,n)=>v+n,0);
  for(const k of ["digest","id","family","originRef","ancestor"]){
    const values=items.map(c=>c[k]).filter(Boolean);
    assert.equal(new Set(values).size,values.length,"overlap: "+k);
  }
  assert(!items.every(x=>x.originSitting&&x.originSitting===items[0].originSitting));
  const byKind=ss=>Object.fromEntries(["R0","R1","R2","N"].map(kind=>{
    const bucket=ss.filter(c=>c.category===kind);
    return [kind,{count:bucket.length,points:sum(bucket.flatMap(c=>c.points))}];
  }));
  for(const [i,c] of items.entries()){
    const s=p.slots[i];
    assert.equal(c.targetNumber,s.number);
    assert.equal(c.section,s.section);assert.equal(c.group??null,s.group??null);
    assert.deepEqual(c.points,s.points);assert.equal(c.subject,p.subject);
    assert.equal(c.topic,s.topic);assert.equal(c.skill,s.skill);assert.equal(c.demand,s.demand);
    assert.deepEqual([...c.secondary].sort(),[...s.secondary].sort());
    assert((s.category==="U"?s.allowed:[token(s)]).includes(token(c)));
    if(c.category!=="N")assert(c.originDay<p.sittingDay);
    if(c.profileIds)assert(c.profileIds.includes(p.id));
  }
  const compare=(path,observed,real)=>{
    for(const [kind,v] of Object.entries(byKind(path))){
      assert.deepEqual(real.categories[kind],{min:v,max:v});
      for(const unit of ["count","points"]){
        assert(observed.categories[kind].min[unit]<=v[unit]&&v[unit]<=observed.categories[kind].max[unit]);
      }
    }
  };
  compare(items,result.measurement.bounds.displayed,result.realized.displayed);
  const routes=items.some(c=>c.group)?["17","18"]:["all"];
  assert.deepEqual(Object.keys(result.realized.scoring),routes);
  for(const route of routes){
    const path=items.filter(c=>!c.group||c.targetNumber===route);
    assert.equal(path.length,p.subject==="theory"?17:rules.slots.length);
    assert.equal(sum(path.flatMap(c=>c.points)),100);
    compare(path,result.measurement.bounds.scoring[route],result.realized.scoring[route]);
  }
}
export function bucket(store){
  return {get:async k=>{
    assert.match(k,/^cbt\/v1\/[a-f0-9]{64}$/);
    const bytes=store.get(k.slice(7));assert(bytes&&sha(bytes)===k.slice(7));
    return {size:bytes.length,arrayBuffer:async()=>bytes};
  }};
}
