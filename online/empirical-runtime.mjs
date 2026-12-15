// Private CBT only. No admissions are minted here. A reviewer must pin two
// immutable artifacts separately in this code, never in a candidate or request.
// catalog hash -> subject -> {manifest, admission, until, resumeOnly?:[{manifest,admission,until}]}
// Dates are UTC Unix seconds. Retained pairs are static pins for existing plans
// only; do not include expired, revoked or testing approvals.
import {composeEmpiricalD,resolveEmpiricalRows,measureProfile,proofMatches,matchesObservedSlot} from "./empirical-d.mjs";
import {fingerprint,versions,components,practiceGrants} from "./contracts.mjs";
const TRUSTED=Object.freeze({"9236afa693664440844b5e18bc75a7ae6513417558f74e2ea1da9a1abec5f89c":{"law":{"manifest":"2e0270c77f0e340fea866ef4e424ab5f20e37d2611ac9a4e3253128a9997cd22","admission":"99f3cd496a3f1b889cde11cd477f80e392f005e9b4a7767051af4841ef6bb141","until":1806505200,"resumeOnly":[{"manifest":"638c36042ecd5640c6764200f9f3c8579532ffd99350a71d4a519511c784e3a7","admission":"2e041d27a02204755453d87ee8878768b53988d87059dd783a80e40bcbe32907","until":1806505200},{"manifest":"c310ed38dedf08b192ba8ceb2284dc719eb5a201e9ff78ed7c9ae1a2909b1318","admission":"ee6b0c11295ba4b36bdf6b4d31edee1a2bccc80655fc1814be6192ef7aa889bf","until":1806505200},{"manifest":"ada1d347c357544f247e64512f1ce2d64ca7976177af38fbdea9749aba475f91","admission":"e8a72ae1add946fd09f1d2d7326b2c7d135024dc1e129c3776e1e356ee84bef0","until":1806505200}]},"power":{"manifest":"59dd04002c12fa7865d6eb80c72819e0dd681dfa44733cea253adda6f52064db","admission":"889c13923674add3f5a206617c54f6187aa78e5a4b59a97fd37cb171fb5b3451","until":1806505200,"resumeOnly":[{"manifest":"d2e8ced3784f7a6f94d583f6cadd41c01bf8f1d757ccd278f986b287b913fb8a","admission":"c08085d265cefb94ef2bf8606ec0164de5fe17390b17108997f9298ed3f0932d","until":1806505200},{"manifest":"d6992029e1b348f64562f9ef389bf68d4d0d6de567f7b8127d6b7f4565fddd3b","admission":"d7609b9080022af7ce7bf3f9488586e5a24619c00a9107c26e8d51eb3d650a97","until":1806505200},{"manifest":"375e5e5a4b74a62e16187e8e013697ad2250b0e066d97910fa35cfc6dcfdd546","admission":"4820a60d265b9952e62cbf4709dd02647fcbf8c643e2268c321d178aa3a61999","until":1806505200},{"manifest":"e50327146fd16b9939e7c7d12c1f5eed072a014d8c959f6ce758a221121fb12e","admission":"df0d1982346b2e9e97fad7818fb805b6fcb2996748089b0f138faed3b62765d1","until":1806505200}]},"theory":{"manifest":"5760df2e3faf628e1333f438ec9c14bc9a928f31cd208d72e1cc53b97d85e6a7","admission":"6390b4091b0754fe9b0e95eabefa721c6f9a5d4de0ff9f3d4fd75b9447eb5c3a","until":1806505200,"resumeOnly":[{"manifest":"8d8a9b33cbcb44075a25c729e8e206f7530ba727eee28d3e6a448b2e5cc1049e","admission":"67aa8414ea3882967f295f163437c9037c15b4391f8413c03049b4132642fed4","until":1806505200},{"manifest":"852a78f5b45f67818967f5d4db75eb7cade6beba25bd8816bddda26063214098","admission":"486cf6cc9f3d1a873b916edbe4500b4e6ad2439f3e98e7247184db955e96c57a","until":1806505200},{"manifest":"ec946401449cc3003a8cb8666d80e15d0799de4abc0911eba9df35a64913e85f","admission":"5e1227e9a74fe29149675fba8316dc1727f3a9aeaf666d38672c6b126f592af7","until":1806505200},{"manifest":"a95f83527ea5bdf39ba06e862377267b90ad4e037b1bb9da070148ccc06779f4","admission":"7f6f0b04939c4d3ad1050624f7c41b15dd6c0d36c540b4c79430a8318fcea5cb","until":1806505200}]}}});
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
const originalPurpose="denken3-original-mock-owner-v1";
// Separate operator binding, never read from request/candidate/catalog content.
export function originalMockReleases(catalog,pin,value){
  if(catalog.personal?.purpose!=="denken3-owner-only-v1"||!hash(pin)||typeof value!=="string"||value.length>4096)return {};
  try{
    const doc=JSON.parse(value);
    if(doc?.schema!==originalPurpose||doc.catalog!==pin)return {};
    const releases={};
    for(const subject of ["theory","power","law"]){
      const x=doc.releases?.[subject];
      if(hash(x?.manifest)&&hash(x.admission)&&x.manifest!==x.admission&&
        Number.isSafeInteger(x.until)&&x.until*1000>Date.now())
        releases[subject]={manifest:x.manifest,admission:x.admission,until:x.until,catalog:pin};
    }
    return releases;
  }catch{return {};}
}
// Reuse observed structure, not observed reuse rates: a fully original paper
// is a distinct product, so its composition intentionally requires only N.
const originalProfiles=profiles=>profiles.map(p=>({...p,state:"verified",slots:p.slots.map(s=>{
  const {allowed,holdReason,originRef,originDay,...slot}=s;
  return {...slot,category:"N",subtype:null,confirmed:true};
})}));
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
function publishedPair(p){
  const base="https://www.shiken.or.jp/chief/upload/"+p.sittingDay.replaceAll("-","")+"_ch_third_";
  const code={theory:"01",power:"02",law:"04"}[p.subject];
  const year=Number(p.sittingDay.slice(0,4))-Number(p.sittingDay.slice(5,7)<4);
  return p.paper===base+"q"+code+".pdf"&&p.answers===base+"a01.pdf"&&
    (p.subject!=="law"||p.observedLegalAsOf===year+"-04-01");
}
export function comparablePapers(profiles,rules) {
  const today=new Date(Date.now()+9*3600000).toISOString().slice(0,10);
  return Array.isArray(profiles)&&profiles.length>0&&
    profiles.every(p=>measureProfile(p,rules)&&p.sittingDay>="2023-04-01"&&p.sittingDay<=today&&
      (p.basis===undefined||p.basis==="published-written")&&
      (profiles.length===1||publishedPair(p)))&&
    new Set(profiles.map(p=>p.sittingDay)).size===profiles.length&&
    new Set(profiles.map(p=>p.id)).size===profiles.length&&
    new Set(profiles.map(p=>p.paper)).size===profiles.length;
}
// Exact content-addressed packet {row,meta}. A historic classification gap
// never bypasses approval for the actual question selected at this position.
async function readPool({bucket,release,subject,rules,originalMock=false}){
  insist(release&&Number.isSafeInteger(release.until)&&release.until*1000>Date.now());
  const [m,a]=await Promise.all([artifact(bucket,release.manifest),artifact(bucket,release.admission)]);
  const rulesHash=await fingerprint(rules);
  insist([m,a].every(x=>x.purpose===(originalMock?originalPurpose:purpose)&&x.subject===subject&&x.catalog===release.catalog&&x.rules===rulesHash)&&
    a.manifest===release.manifest&&a.until===release.until&&a.scope==="owner-only"&&
    a.independent===true&&hash(a.profileEvidence)&&hash(a.assemblyEvidence)&&
    (a.compositionCount===undefined||Number.isSafeInteger(a.compositionCount)&&a.compositionCount>=1)&&
    comparablePapers(m.profiles,rules)&&
    Array.isArray(m.candidates)&&m.candidates.length<=2000&&Array.isArray(a.proofs)&&a.proofs.length<=2000);
  if(originalMock)insist(a.use==="original-mock"&&hash(a.difficultyEvidence)&&
    a.difficulty==="independently-calibrated"&&m.candidates.every(c=>c.category==="N"&&
      c.origin==="original"&&c.originRef===undefined&&c.originDay===undefined&&
      c.originSitting===undefined&&c.ancestor===undefined));
  const profiles=originalMock?originalProfiles(m.profiles):m.profiles;
  const admitted=new Map();
  for(const proof of a.proofs){
    insist(reviewed(proof,subject)&&!admitted.has(proof.digest)&&
      (!originalMock||proof.use==="original-mock"&&hash(proof.difficultyEvidence)));
    admitted.set(proof.digest,proof);
  }
  // A second profile cannot silently make previously reviewed candidates
  // portable. Match each approved scope to its exact slot and family evidence.
  const byId=new Map(profiles.map(p=>[p.id,p]));
  insist(admitted.size===m.candidates.length&&
    new Set(m.candidates.map(c=>c.digest)).size===admitted.size&&
    new Set(m.candidates.map(c=>c.id)).size===admitted.size);
  for(const candidate of m.candidates){
    const proof=admitted.get(candidate.digest);
    insist(proofMatches(candidate,proof,rules)&&(!proof.holds||!proof.holds.length)&&
      hash(candidate.category==="N"?proof.originalEvidence:proof.primaryEvidence));
    if(m.profiles.length>1||candidate.profileIds!==undefined){
      insist(candidate.number===candidate.targetNumber&&
        Array.isArray(candidate.profileIds)&&candidate.profileIds.length&&
        (candidate.category==="N"||text(candidate.ancestor))&&
        candidate.profileIds.every(id=>{
          const p=byId.get(id),s=p?.slots.find(x=>x.number===candidate.targetNumber);
          return !!s&&matchesObservedSlot(candidate,p,s);
        }));
    }
  }
  if(m.profiles.length>1){
    insist(new Set(a.proofs.map(x=>x.versions.body)).size===a.proofs.length);
  }
  return {m,a,admitted,profiles};
}
async function resolveRows(bucket,selected,admitted,rules){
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
  return rows;
}

// F sets only: keep original positions and all dependent parts. No renumbering,
// no partial return, no substitution outside this weak topic. A bounded search
// can decline an assembly; that is not proof of an empty bank.
export function practiceSet(candidates,count,seed,seen){
  const rotate=xs=>xs.length?xs.slice(seed%xs.length).concat(xs.slice(0,seed%xs.length)):[];
  const available=[...rotate(candidates.filter(c=>!seen(c))),...rotate(candidates.filter(seen))];
  if(new Set(available.map(c=>c.number)).size<count)return null;
  const picked=[];
  let budget=8192;
  function select(start){
    if(picked.length===count)return true;
    for(let i=start;i<=available.length-(count-picked.length);i++){
      if(--budget<0)return false;
      const c=available[i];
      if(picked.some(p=>p.number===c.number||p.family===c.family||
        (c.originRef&&p.originRef===c.originRef)||(c.ancestor&&p.ancestor===c.ancestor)))continue;
      picked.push(c);
      if(select(i+1))return true;
      picked.pop();
    }
    return false;
  }
  return select(0)?picked.sort((a,b)=>Number(a.number)-Number(b.number)):null;
}

// An independent F set grant is required for *each* packet; a D admission
// or a stand-alone practice grant never implies permission to bundle.
export async function buildPractice({bucket,release,subject,rules,mode,topic,seed,label,started=[],count=1}){
  insist(count===1||mode==="F"&&[3,4,5].includes(count));
  const {m,admitted}=await readPool({bucket,release,subject,rules});
  const grants=new Map(practiceGrants(release,subject,mode,rules).map(g=>[g.digest,g]));
  const candidates=m.candidates.filter(c=>{
    const g=grants.get(c.digest),proof=admitted.get(c.digest);
    const slot=rules.slots.find(s=>s.number===g?.number);
    return g&&(count===1||g.setApproved===true)&&g.topic===topic&&c.topic===topic&&c.id===g.id&&c.legalAsOf===g.legalAsOf&&
      c.targetNumber===g.number&&c.number===g.number&&!c.group&&c.section===slot.section&&
      same(c.points,slot.points)&&g.usageEvidence!==proof.rightsEvidence&&
      components.every(key=>g.versions[key]===proof.versions[key])&&
      m.profiles.some(p=>(!c.profileIds||c.profileIds.includes(p.id))&&
        p.slots.some(s=>s.number===g.number&&matchesObservedSlot(c,p,s)));
  });
  const seen=c=>started.some(o=>o.member===c.id||o.family===c.family||
    (c.originRef&&o.originRef===c.originRef)||(c.ancestor&&o.ancestor===c.ancestor));
  let selected;
  if(count===1){
    insist(candidates.length>0);
    const fresh=candidates.filter(c=>!seen(c));
    const supply=fresh.length?fresh:candidates;
    selected=[supply[seed%supply.length]];
  }else{
    selected=practiceSet(candidates,count,seed,seen);
    if(!selected)return null;
  }
  const usages=selected.map(c=>grants.get(c.digest));
  const rows=await resolveRows(bucket,{stage:"ready",rows:selected},admitted,rules);
  insist(rows.every((r,i)=>r.meta.revision===usages[i].revision&&usages[i].until*1000>Date.now()));
  const maximum=selected.flatMap(c=>c.points).reduce((a,b)=>a+b,0);
  return {kind:"bank-practice",seed,rows,generated:0,choices:[],maximum,
    seconds:Math.max(60,Math.ceil(rules.profile.minutes*60*maximum/rules.profile.maximum)),
    label:label+" "+mode+" 承認済みバンク · "+topic,
    note:"新規作問ではなく、別途演習利用が承認された大問をそのまま出題します。配点比例の練習時間です。"+
      (selected.some(seen)?" 直近の受験と重複する大問があります。":""),
    empirical:{manifest:release.manifest,admission:release.admission,
      usage:count===1?usages[0]:usages,items:selected.map(c=>c.digest),
      ancestors:selected.map(c=>c.ancestor??null)}};
}

export async function buildEmpirical({bucket,release,subject,rules,seed,label,previousDigests=null,recentDigests=[],started=[],originalMock=false}){
  const {m,a,admitted,profiles}=await readPool({bucket,release,subject,rules,originalMock});
  const selected=composeEmpiricalD({profiles,rules,candidates:m.candidates,admitted,seed,previousDigests,recentDigests,started});
  insist(selected.stage==="ready");
  const rows=await resolveRows(bucket,selected,admitted,rules);
  const {measurement,realized}=selected;
  return {kind:"empirical",seed,rows,generated:0,choices:rules.slots.flatMap((s,i)=>s.group?[i]:[]),
    maximum:rules.profile.maximum,seconds:rules.profile.minutes*60,
    label:label+(originalMock?" B 完全オリジナル模試":" D 筆記試験再現型"),
    note:(originalMock?"公開筆記の構成を参照し、承認済みの完全オリジナル問題だけで編成します。":"公開された筆記試験の構成を参考に、承認済み設問を組み合わせます。CBTの問題別統計ではなく、CBT本番と同じ難度・構成を保証しません。")+
      (a.compositionCount===1?" 現在は1構成のみで、再生成しても同じ構成です。":
       ["fixed-vector","budget"].includes(selected.repeat)?" 直前と同じ構成です。出題条件は変更していません。":
       selected.recency.overlap>0?` 出題条件を維持した結果、直近と設問または類題が${selected.recency.overlap}大問重なります。`:
       " 公開筆記の出題条件を維持して編成しました。"),
    empirical:{manifest:release.manifest,admission:release.admission,profile:selected.profileId,...(originalMock?{originalMock:true}:{}),
      first:selected.sampledProfileId,alternative:selected.alternative,skipped:selected.skipped,
      repeat:selected.repeat,unknown:measurement.unknown,
      ancestors:selected.rows.map(x=>admitted.get(x.digest).ancestor??null),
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
