// Private CBT only. No admissions are minted here. A reviewer must pin two
// immutable artifacts separately in this code, never in a candidate or request.
// catalog hash -> subject -> {manifest, admission, until, resumeOnly?:[{manifest,admission,until}]}
// Dates are UTC Unix seconds. Retained pairs are static pins for existing plans
// only; do not include expired, revoked or testing approvals.
import {composeEmpiricalD,resolveEmpiricalRows,measureProfile} from "./empirical-d.mjs";
import {fingerprint,versions,components} from "./contracts.mjs";
const TRUSTED=Object.freeze({"9236afa693664440844b5e18bc75a7ae6513417558f74e2ea1da9a1abec5f89c":{"law":{"manifest":"c310ed38dedf08b192ba8ceb2284dc719eb5a201e9ff78ed7c9ae1a2909b1318","admission":"ee6b0c11295ba4b36bdf6b4d31edee1a2bccc80655fc1814be6192ef7aa889bf","until":1806505200,"resumeOnly":[{"manifest":"ada1d347c357544f247e64512f1ce2d64ca7976177af38fbdea9749aba475f91","admission":"e8a72ae1add946fd09f1d2d7326b2c7d135024dc1e129c3776e1e356ee84bef0","until":1806505200}]},"power":{"manifest":"375e5e5a4b74a62e16187e8e013697ad2250b0e066d97910fa35cfc6dcfdd546","admission":"4820a60d265b9952e62cbf4709dd02647fcbf8c643e2268c321d178aa3a61999","until":1806505200,"resumeOnly":[{"manifest":"e50327146fd16b9939e7c7d12c1f5eed072a014d8c959f6ce758a221121fb12e","admission":"df0d1982346b2e9e97fad7818fb805b6fcb2996748089b0f138faed3b62765d1","until":1806505200}]},"theory":{"manifest":"ec946401449cc3003a8cb8666d80e15d0799de4abc0911eba9df35a64913e85f","admission":"5e1227e9a74fe29149675fba8316dc1727f3a9aeaf666d38672c6b126f592af7","until":1806505200,"resumeOnly":[{"manifest":"a95f83527ea5bdf39ba06e862377267b90ad4e037b1bb9da070148ccc06779f4","admission":"7f6f0b04939c4d3ad1050624f7c41b15dd6c0d36c540b4c79430a8318fcea5cb","until":1806505200}]}}});
const hash=s=>typeof s==="string"&&/^[a-f0-9]{64}$/.test(s)&&s!=="0".repeat(64);
const insist=ok=>{if(!ok)throw new RangeError("empirical HOLD");};
const text=x=>typeof x==="string"&&x.trim().length>0;
const purpose="denken3-empirical-owner-v1";
export function releaseFor(catalog,pin){
  if(!hash(pin)||catalog.personal?.purpose!=="denken3-owner-only-v1")return {};
  const live={};
  for(const subject of ["theory","power","law"]){
    const item=TRUSTED[pin]?.[subject];
    if(item&&hash(item.manifest)&&hash(item.admission)&&item.manifest!==item.admission&&
      Number.isSafeInteger(item.until)&&item.until*1000>Date.now())live[subject]={...item,catalog:pin};
  }
  return live;
}
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const fetchBytes=async(bucket,key,max)=>{
  insist(hash(key));
  const obj=await bucket.get("cbt/v1/"+key);
  insist(obj&&obj.size>0&&obj.size<=max);
  const bytes=new Uint8Array(await obj.arrayBuffer());
  insist(bytes.length===obj.size);
  return bytes;
};
async function artifact(bucket,key){
  const bytes=await fetchBytes(bucket,key,2*1024*1024);
  const sum=await crypto.subtle.digest("SHA-256",bytes);
  insist(Array.from(new Uint8Array(sum),x=>x.toString(16).padStart(2,"0")).join("")===key);
  return JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
}
function reviewed(proof,subject){
  return proof?.subject===subject && hash(proof.digest) &&
    proof.primaryVerified===true&&proof.keyVerified===true&&proof.displayVerified===true&&
    proof.ownerRights===true&&proof.explanationVerified===true&&proof.similarityVerified===true&&
    hash(proof.specialistEvidence)&&hash(proof.rightsEvidence)&&
    text(proof.reviewer)&&text(proof.producer)&&proof.reviewer!==proof.producer&&
    (subject!=="law"||proof.currentLegalVerified===true&&
      (proof.category==="N"||proof.originalLegalVerified===true))&&
    typeof proof.targetNumber==="string"&&/^[1-9]\d?$/.test(proof.targetNumber)&&
    components.every(c=>hash(proof.versions?.[c]));
}
// Official PBT during the CBT coexistence period is the template cohort.
// Earlier written sittings provide source leads, never equal-probability
// templates. No non-public CBT question statistics are assumed or learned.
export function comparablePapers(profiles,rules) {
  const today=new Date(Date.now()+9*3600000).toISOString().slice(0,10);
  return Array.isArray(profiles)&&profiles.length>0&&
    profiles.every(p=>measureProfile(p,rules)&&p.sittingDay>="2023-04-01"&&p.sittingDay<=today&&
      (p.basis===undefined||p.basis==="published-written"))&&
    new Set(profiles.map(p=>p.sittingDay)).size===profiles.length;
}
// Exact content-addressed packet {row,meta}. A historic classification gap
// never bypasses approval for the actual question selected at this position.
export async function buildEmpirical({bucket,release,subject,rules,seed,label}){
  insist(release&&Number.isSafeInteger(release.until)&&release.until*1000>Date.now());
  const [m,a]=await Promise.all([artifact(bucket,release.manifest),artifact(bucket,release.admission)]);
  const rulesHash=await fingerprint(rules);
  insist([m,a].every(x=>x.purpose===purpose&&x.subject===subject&&x.catalog===release.catalog&&x.rules===rulesHash)&&
    a.manifest===release.manifest&&a.until===release.until&&a.scope==="owner-only"&&
    a.independent===true&&hash(a.profileEvidence)&&hash(a.assemblyEvidence)&&
    (a.compositionCount===undefined||Number.isSafeInteger(a.compositionCount)&&a.compositionCount>=1)&&
    comparablePapers(m.profiles,rules)&&
    Array.isArray(m.candidates)&&m.candidates.length<=2000&&Array.isArray(a.proofs)&&a.proofs.length<=2000);
  const admitted=new Map();
  for(const proof of a.proofs){
    insist(reviewed(proof,subject)&&!admitted.has(proof.digest));
    admitted.set(proof.digest,proof);
  }
  const selected=composeEmpiricalD({profiles:m.profiles,rules,candidates:m.candidates,admitted,seed});
  insist(selected.stage==="ready");
  let remaining=3*1024*1024;
  const rows=await resolveEmpiricalRows(selected,async digest=>{
    const bytes=await fetchBytes(bucket,digest,Math.min(remaining,524288));
    remaining-=bytes.length;
    return bytes;
  },async({row,meta},ref)=>{
    const proof=admitted.get(ref.digest);
    insist(meta.id===ref.id&&meta.family===ref.family&&meta.topic===ref.topic&&
      same([...meta.secondary].sort(),[...ref.secondary].sort())&&meta.origin.kind===ref.origin&&
      meta.day===ref.legalAsOf&&meta.demand?.skills?.includes(ref.skill)&&
      proof.targetNumber===ref.number&&row.number===ref.number&&same(row.parts.map(x=>x.points),ref.points)&&
      row.parts.every(p=>Array.isArray(p.lines)&&p.lines.some(text)));
    if(ref.category!=="N")insist(meta.origin.sitting===ref.originSitting&&
      meta.origin.item===ref.originRef&&hash(proof.primaryEvidence));
    else insist(hash(proof.originalEvidence));
    const v=await versions(row,rules);
    return components.every(c=>v[c]===proof.versions[c]);
  });
  const {measurement,realized}=selected;
  return {kind:"empirical",seed,rows,generated:0,choices:rules.slots.flatMap((s,i)=>s.group?[i]:[]),
    maximum:rules.profile.maximum,seconds:rules.profile.minutes*60,
    label:label+" D 筆記試験再現型",
    note:"公開された筆記試験の構成を参考に、承認済み設問を組み合わせます。CBTの問題別統計ではなく、CBT本番と同じ難度・構成を保証しません。"+
      (a.compositionCount===1?" 現在は1構成のみで、再生成しても同じ構成です。":""),
    empirical:{manifest:release.manifest,admission:release.admission,profile:selected.profileId,
      first:selected.sampledProfileId,alternative:selected.alternative,unknown:measurement.unknown,
      items:selected.rows.map(x=>x.digest),limits:measurement.bounds,realized}};
}
// Only a finalized attempt may expose these aggregate diagnostics. Neither
// individual origins nor answer-bearing object identifiers leave the Worker.
export function empiricalSummary(record,selected){
  const route=selected??"all";
  const aggregate=key=>({counts:record.realized[key].categories,bounds:record.limits[key].categories});
  const scoring=record.realized.scoring[route];
  return {unknown:record.unknown,displayed:aggregate("displayed"),
    ...(scoring?{scored:{counts:scoring.categories,bounds:record.limits.scoring[route].categories}}:{})};
}
