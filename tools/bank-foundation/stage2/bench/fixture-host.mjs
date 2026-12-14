// Offline only: use the private empirical tooling to validate content,
// provenance, author/reviewer split, date, rights and all four versions.
// Only metadata comes out of the measurement commands.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {resolve,join} from "node:path";
import {pathToFileURL} from "node:url";
import {createHash} from "node:crypto";
export const subjects=["theory","power","law"];
export const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
export const seed=(namespace,i)=>parseInt(sha(namespace+"#"+i).slice(0,8),16);
export const asModule=path=>import(pathToFileURL(resolve(path)));
export const moduleHash=(online,file)=>readFile(join(online,file+".mjs")).then(sha);
export const vector=run=>run.rows.map(x=>x.digest);
export const vectorKey=xs=>JSON.stringify(xs);
export const token=x=>x.subtype??x.category;
export async function realFixture({subject,online,empirical,releaseRoot,privateBank,ledger,powerLedger}){
  assert(subjects.includes(subject));
  const tool=await asModule(join(empirical,"multi-lib.mjs"));
  const ctx=await tool.context(online,join(releaseRoot,subject),privateBank,subject==="power"?powerLedger:ledger);
  const release=ctx.runtime.releaseFor(ctx.cat,ctx.catalog)[subject];
  for(const k of ["manifest","admission","until"])assert.equal(release?.[k],ctx.pins[k],"not an active release");
  const store=new Map(ctx.store);
  for(const k of [release.manifest,release.admission])store.set(k,await tool.raw(ctx.packet,k));
  const {candidates,profiles}=ctx.m;
  const byDigest=new Map(candidates.map(c=>[c.digest,c]));
  const f={kind:"reviewed-local-only",subject,profiles,rules:ctx.rules,candidates,admitted:ctx.admitted,
    byDigest,d:ctx.d,ctx,tool,manifest:release.manifest,
    run:async(seed,recentDigests=[])=>ctx.runtime.buildEmpirical({
      bucket:tool.bucket(store),release:{...release,catalog:ctx.catalog},subject,rules:ctx.rules,
      seed,label:"offline",previousDigests:recentDigests[0]??null,recentDigests})};
  assert.equal(ctx.subject,subject);
  return f;
}
export const selectorInput=(f,seed,h=[],extra={})=>({profiles:f.profiles,candidates:f.candidates,
  rules:f.rules,admitted:f.admitted,seed,previousDigests:h[0]??null,recentDigests:h,...extra});
// Count each displayed position once for any same family, ID, prior or ancestor.
// Prefix dimensions: family / ID values are not interchangeable.
export function exposure(f,items,recent){
  const all=recent.flat().map(d=>f.byDigest.get(d)).filter(Boolean);
  const prior=Object.fromEntries(["id","family","originRef","ancestor"].map(k=>[k,new Set(all.map(x=>x[k]).filter(Boolean))]));
  const hits={item:0,family:0,origin:0,ancestor:0,any:0,slots:items.length};
  for(const x of items){
    const c=f.byDigest.get(x);assert(c,"unknown descriptor");
    hits.item+=+prior.id.has(c.id);
    hits.family+=+prior.family.has(c.family);
    hits.origin+=+prior.originRef.has(c.originRef);
    hits.ancestor+=+prior.ancestor.has(c.ancestor);
    hits.any+=+Object.keys(prior).some(k=>prior[k].has(c[k]));
  }
  return hits;
}
