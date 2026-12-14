// Explores draft supply, never creates any approvals or public packets.
import {context,verifyObservation,validateMaterial,verifyCandidates,data,raw,choices,token} from "./multi-lib.mjs";
import {join} from "node:path";
import assert from "node:assert/strict";
const [online,base,bank,supply,profilePath,profileId,ledgerPath]=process.argv.slice(2);
const ctx=await context(online,base,bank,ledgerPath);
const pp=await data(profilePath),p=(Array.isArray(pp)?pp:[pp]).find(p=>p.id===profileId);
const cs=await data(join(supply,"candidates.json"));
verifyObservation(ctx,p);verifyCandidates(cs);
const lineage=new Map(),family=new Map(),bodies=new Set();
for(const c of cs){
  try{
    const item=JSON.parse(await raw(supply,c.digest));
    const l=validateMaterial(ctx.contract,c,item,ctx.rules,ctx.ledger);
    assert(!c.ancestor&&!c.profileIds);
    assert(ctx.d.matchesObservedSlot(c,p,p.slots.find(s=>s.number===c.targetNumber)),"not compatible");
    assert(!ctx.m.candidates.some(t=>t.id===c.id||t.digest===c.digest));
    if(l){if(!lineage.has(l))lineage.set(l,new Set());lineage.get(l).add(c.targetNumber);}
    if(!family.has(c.family))family.set(c.family,new Set());
    family.get(c.family).add(c.targetNumber);
    const versions=await ctx.contract.versions(item.row,ctx.rules);
    assert(!bodies.has(versions.body)&&!ctx.a.proofs.some(x=>x.versions.body===versions.body),"duplicate body");
    bodies.add(versions.body);
  }catch(e){console.error(c.targetNumber,e.stack.split("\n").slice(0,5).join("\n"));process.exitCode=1;}
}
const buckets=choices(p,cs,ctx.d);
console.log(JSON.stringify({subject:p.subject,scope:"unapproved draft",count:cs.length,classes:cs.map(token).sort(),
  missing:buckets.map((rows,i)=>rows.length?null:i+1).filter(Boolean),
  conflictingLineages:[...lineage.values()].filter(s=>s.size>1).map(s=>[...s]),
  conflictingFamilies:[...family.values()].filter(s=>s.size>1).map(s=>[...s])}));
