// Offline compiler for the local owner test runtime. The caller must obtain
// the two pins from the trusted policy run, NOT from the submitted archive.
// No browser route, external receipt, production binding or publication.
import assert from "node:assert/strict";
import {canonicalBytes,fingerprint,requireDisplay,validCIndex,versions} from "./contracts.mjs";
import {studyWeights} from "./study-selection.mjs";
import {isCanonicalTopic} from "./analysis.mjs";
import {formatFixedPacket,asset} from "./c-package.mjs";

const hash=x=>typeof x==="string"&&/^[0-9a-f]{64}$/.test(x)&&!/^0+$/.test(x);
const text=x=>typeof x==="string"&&x.trim().length>0;
const study="personal_study_approved";
// Existing v2 and grant readers expect an absolute Unix expiry. For owner
// decisions governed by withdrawal rather than a timer, use the top of the
// ISO calendar, not a timer that forces an unchanged paper through review.
const until=253402300799;
async function decision(a,body,subject,sitting){
  assert(a?.policy===study&&a.version===1&&a.scope==="owner-isolated"&&a.state==="active"&&
    a.rights==="official-written-educational"&&text(a.attribution)&&a.attribution.includes("電気技術者試験センター")&&
    a.attribution.includes("改変")&&a.difficulty==="uncalibrated"&&
    a.subject===subject&&a.sitting===sitting&&["theory","power","law"].includes(subject)&&
    new RegExp("^"+subject+":[12]\\d{3}:(first|second|annual)$").test(sitting)&&
    /^\d{4}-\d\d-\d\d$/.test(a.reviewed)&&new Date(a.reviewed).toISOString().startsWith(a.reviewed)&&
    hash(a.evidenceSha)&&a.evidenceSha!==a.packageSha&&a.packageSha===await fingerprint(body),
    "study: untrusted decision, unsupported scope or changed version");
  if(subject==="law"){
    // Only the pinned fixed-set path, never a practice grant or old paper.
    const law=a.law,p=body.rules?.profile;
    assert(sitting==="law:2023:second"&&a.uses?.length===1&&a.uses[0]==="C"&&
      law?.sourceDay==="2023-04-01"&&law.sourceDay===body.sourceDay&&law.targetDay==="2026-04-01"&&
      law.targetDay===p?.legal_reference_day&&a.reviewed>=law.targetDay&&p.session==="2024-03-24"&&
      p.minutes===65&&p.maximum===100&&p.a.length===10&&p.a.every(n=>n===6)&&
      !p.optional_b.length&&JSON.stringify(p.required_b)==="[[6,7],[6,7],[7,7]]"&&
      law.policySha==="657ad7912b745eeb6336e4f04d9309f9e8bfcc22e64efb5f6babb2f858a63d10"&&
      law.guideSha==="5529eec1439f85748f3dda07877884f8e927d5eac6bb231dd7259c7b43d6b39c"&&
      a.paperSha==="b17d7684a88675689b3d8afdf37ee084570884720f79834e47020f3b594458cd"&&
      a.answersSha==="1c0910d14a8b07730fe9d22053f0f463da1a03fa03ac77acdc1d7a9dd65aeb48"&&
      hash(law.assessmentSha)&&hash(law.priorPackageSha)&&law.priorPackageSha!==a.packageSha&&
      body.revision>1,"study: law cutoff");
  }else assert(!Object.hasOwn(a,"law"),"study: unexpected law policy");
  return fingerprint(a);
}

// This is a practice time budget, not eligibility for a full paper. Only
// stand-alone 5-point A items can enter these single-topic practice grants.
function drillRules(subject){
  return {profile:{subject,minutes:90,maximum:100,legal_reference_day:null},
    slots:Array.from({length:14},(_,i)=>({number:String(i+1),points:[5],section:"A",group:null}))};
}

async function practicePacket(d,a,rules){
  const {id,subject,sitting,day,skill,topic,source_paper,occurrence,revision}=d;
  const row={...d.row,number:String(d.row.number)};
  assert(hash(source_paper)&&hash(occurrence)&&text(skill)&&text(id)&&day===null&&
    Number.isSafeInteger(revision)&&revision>0&&isCanonicalTopic(subject,topic)&&
    ["numeric","condition","inverse","structure"].includes(d.change)&&
    a.practiceApproved===true&&Array.isArray(a.uses)&&a.uses.length&&a.uses.every(m=>m==="E"||m==="F")&&
    new Set(a.uses).size===a.uses.length&&rules.slots.some(s=>s.number===row.number)&&
    row.parts.length===1&&asset(row.figure)&&asset(row.solution_figure),"study: unsupported drill");
  const p=row.parts[0];
  assert(p.points===5&&text(p.prompt)&&p.choices.length===5&&
    new Set(p.choices.map(c=>c.id)).size===5&&p.choices.every(c=>text(c.id)&&asset(c.math))&&
    Number.isInteger(p.correct)&&p.correct>=1&&p.correct<=5&&p.lines.length&&p.lines.every(text)&&
    p.rationales.length===5&&p.rationales.every(text)&&asset(p.formula)&&
    (!p.teaching||p.teaching.mathml.every(asset)),"study: drill content");
  requireDisplay(row,"modified",{enforceDisplay:true});
  const meta={id,revision,topic,secondary:[skill],family:"C-"+occurrence,day,legal:false,
    origin:{item:occurrence,sourceVersion:source_paper,recipeVersion:a.packageSha,
      kind:"modified",sitting,status:"official-written",position:"A"+row.number}};
  return {row,meta};
}

export async function registerStudy({sets,bank,setsPin,bankPin}){
  assert(Array.isArray(sets)&&hash(setsPin)&&setsPin===await fingerprint(sets)&&
    Array.isArray(bank)&&hash(bankPin)&&bankPin===await fingerprint(bank),"study: trust pin mismatch");
  const objects=new Map(),holds=[],editions=[],accepted=[],releases={},ids=new Set(),digests=new Set();
  async function store(x,limit=524288){
    const bytes=canonicalBytes(x),key=await fingerprint(x);
    assert(bytes.length<=limit,"study: object limit");objects.set(key,bytes);return key;
  }
  for(const [i,value] of bank.entries()){
    try{
      const {draft:d,approval:a}=value;
      const admission=await decision(a,d,d.subject,d.sitting);
      const {subject}=d,rules=drillRules(subject);
      const packet=await practicePacket(d,a,rules);
      const {meta,row}=packet;
      const digest=await fingerprint(packet);
      assert(!ids.has(d.id)&&!digests.has(digest),"study: duplicate");
      const grants=a.uses.map(mode=>({mode,subject,digest,id:meta.id,topic:meta.topic,number:row.number,
        legalAsOf:null,revision:meta.revision,scope:"owner-only",usageEvidence:admission,attribution:a.attribution,
        family:meta.family,originRef:meta.origin.item,until,independent:true,approved:true,standalone:true,
        setApproved:mode==="F"&&a.practiceApproved===true}));
      const version=await versions(row,rules);
      await store(packet);ids.add(d.id);digests.add(digest);
      const rel=releases[subject]??={rules,until,practice:[],admission:bankPin,tieWeights:{}};
      accepted.push({value,rel,digest});
      for(const g of grants)rel.practice.push({...g,versions:version});
    }catch(e){holds.push({kind:"bank",i,reason:safeReason(e)});}
  }
  const weights=studyWeights(accepted.map(x=>x.value));
  for(const [i,{rel,digest}] of accepted.entries())if(weights[i]!==64)rel.tieWeights[digest]=weights[i];
  for(const rel of Object.values(releases)){
    rel.manifest=await fingerprint(rel.practice);
  }
  // No raw items, answer keys or public-release grants in the list.
  const base={schema:2,personal:{purpose:"denken3-owner-only-v1",revision:1,
    study:{policy:study,version:1,releases}},members:{},courses:[],pools:[],enemies:[],retained:[]};
  const pin=await store(base,4*1024*1024);
  for(const [i,value] of sets.entries()){
    try{
      const {pkg,approval:a}=value;
      const {sitting,profile:{subject}}=pkg.rules;
      const approval=await decision(a,pkg,subject,sitting);
      assert(pkg.schema==="c-sitting-v2"&&a.set_id===pkg.set_id&&a.revision===pkg.revision&&
        a.paperSha===pkg.items[0].source_paper&&a.uses.length===1&&a.uses[0]==="C","study: wrong use");
      const packet=await formatFixedPacket(pkg,approval,pkg.items[0].source_paper,a.answersSha,a.law);
      packet.note+=" 本人専用練習。"+a.attribution+"。";
      const {set_id,revision,label,frameSha,sourceDay,sourceSha,units}=packet;
      const e={sitting,subject,label,revision,set_id,units,frameSha,sourceDay,sourceSha,
        key:packet.packageSha,approval,until,object:await fingerprint(packet)};
      assert(validCIndex({schema:"c-index-v2",base:pin,editions:[...editions,e]},pin),"study: conflicting set");
      await store(packet);editions.push(e);
    }catch(e){holds.push({kind:"set",i,reason:safeReason(e)});}
  }
  const index={schema:editions.length?"c-index-v2":"c-index-v1",base:pin,editions};
  const cPin=await store(index);
  return {study:true,pin,objects,cPin,index,holds,counts:{sets:editions.length,bank:ids.size,
    ...Object.fromEntries(["E","F"].map(m=>[m,Object.values(releases).flatMap(r=>r.practice).filter(g=>g.mode===m).length]))}};
}

function safeReason(e){
  return /^(study: |C: )[\w ,.-]+$/.test(e.message)?e.message:"study: validation failed";
}

// Compile a private overlay, never a replacement catalog. CATALOG and its
// signed/retained contents remain byte-for-byte immutable, including existing
// empirical release pins. An overlay alone confers NO production approval.
export async function prepareOverlay({legacy,catalog,sets,setsPin,bank,bankPin}){
  const {authorizePersonal}=await import("./personal-entry.mjs");
  assert(hash(catalog)&&await fingerprint(legacy)===catalog&&(await authorizePersonal(legacy)).ok&&
    legacy.personal.study===undefined&&legacy.courses.length>0&&Object.keys(legacy.members).length>0,
    "study: non-empty owner base required");
  const reg=await registerStudy({sets,setsPin,bank,bankPin});
  assert(reg.holds.length===0&&reg.counts.bank===bank.length&&reg.counts.sets===sets.length&&
    reg.counts.E===bank.length&&reg.counts.F===bank.length&&sets.length&&bank.length,
    "study: incomplete private migration");
  const identities=new Set(Object.values(legacy.members).map(m=>m.binding.meta.id));
  const courses=legacy.courses.filter(c=>c.mode==="C");
  // Legacy numerical recipes are addressed by sitting, never by C-v2 key.
  // Do not assume compatibility if a pre-existing course occupies this slot.
  assert(new Set(courses.map(c=>c.rules.sitting)).size===courses.length&&
    !reg.index.editions.some(e=>courses.some(c=>
      c.rules.sitting===e.sitting||c.label===e.label||c.set_id===e.set_id)),
    "study: legacy C collision");
  for(const item of [...bank.map(b=>b.draft),...sets.flatMap(s=>s.pkg.items)]){
    assert(text(item.id)&&!identities.has(item.id),"study: identity collision");
    identities.add(item.id);
  }
  const link={schema:"personal-overlay-v1",catalog,practice:reg.pin,editions:reg.cPin};
  const pin=await fingerprint(link);
  reg.objects.set(pin,canonicalBytes(link));
  assert(!reg.objects.has(catalog),"study: cannot overwrite base");
  return {catalog,pin,link,objects:reg.objects,counts:reg.counts,index:reg.index};
}
