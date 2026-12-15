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
const date=x=>typeof x==="string"&&/^\d{4}-\d\d-\d\d$/.test(x)&&!isNaN(Date.parse(x))&&new Date(x).toISOString().startsWith(x);
async function decision(a,body,subject,sitting,external=false){
  assert(a?.policy===study&&(a.version===1||a.version===2&&(external||body.schema==="c-sitting-v2"))&&a.scope==="owner-isolated"&&a.state==="active"&&
    a.rights==="official-written-educational"&&text(a.attribution)&&a.attribution.includes("電気技術者試験センター")&&
    a.attribution.includes("改変")&&a.difficulty==="uncalibrated"&&
    a.subject===subject&&a.sitting===sitting&&["theory","power","law"].includes(subject)&&
    new RegExp("^"+subject+":[12]\\d{3}:(first|second|annual)$").test(sitting)&&
    /^\d{4}-\d\d-\d\d$/.test(a.reviewed)&&new Date(a.reviewed).toISOString().startsWith(a.reviewed)&&
    hash(a.evidenceSha)&&a.evidenceSha!==a.packageSha&&a.packageSha===await fingerprint(body),
    "study: untrusted decision, unsupported scope or changed version");
  if(a.version===2){
    if(external)return fingerprint(a);
    assert([a.source?.ledgerSha,a.source?.packetSha,a.source?.frameSha,a.paperSha,a.answersSha].every(hash)&&
      a.source.frameSha===await fingerprint(subject==="law"?{...body.rules,profile:{...body.rules.profile,legal_reference_day:body.sourceDay}}:body.rules),"study: C source pins");
    if(subject==="law"){
      const l=a.law,p=body.rules?.profile;
      assert(date(l?.sourceDay)&&l.sourceDay===body.sourceDay&&l.sourceDay<=p.session&&
        date(l.targetDay)&&l.targetDay===p.legal_reference_day&&l.targetDay<=a.reviewed&&
        [l.assessmentSha,l.policySha,l.guideSha].every(hash),"study: law cutoff");
    }else assert(!Object.hasOwn(a,"law"),"study: unexpected law policy");
    return fingerprint(a);
  }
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

// A trusted independent validation run supplies a separate input and pin.
// The candidate cannot opt into a verifier, grant itself uses, or replace
// a licensed source by adding fields to its own payload.
const originalSchema="original-practice-v1";
function isOriginal(d){return d?.schema===originalSchema;}
function visibleDraft(d){
  return {subject:d.subject,day:d.day,stem:d.row.stem,figure:d.row.figure??"",
    parts:d.row.parts.map(({number,prompt,columns,choices,points})=>({number,prompt,columns,choices,points}))};
}
async function originalDecision(d,a){
  const keys=["schema","id","subject","day","skill","topic","revision","row","producer"];
  assert(Object.keys(d).length===keys.length&&keys.every(k=>Object.hasOwn(d,k))&&
    ["theory","power","law"].includes(d.subject)&&d.producer&&
    Object.keys(d.producer).length===4&&
    ["recipe","blueprint","direct_ai","knowledge_graph"].includes(d.producer.route)&&
    [d.producer.implementationSha,d.producer.assetsSha,d.producer.familySha].every(hash)&&
    a?.policy===study&&a.version===3&&a.scope==="owner-isolated"&&a.state==="active"&&
    a.rights==="private-original"&&a.subject===d.subject&&a.difficulty==="uncalibrated"&&
    !["sitting","paperSha","answersSha","source","law"].some(k=>Object.hasOwn(a,k))&&
    date(a.reviewed)&&text(a.attribution)&&hash(a.evidenceSha)&&a.packageSha!==a.evidenceSha&&
    a.packageSha===await fingerprint(d),"study: unsupported original or decision");
  return fingerprint(a);
}
async function verifiedPractice(d,a,evidence){
  const list=evidence.filter(e=>e.packageSha===a.packageSha);
  assert(list.length===1,"study: verifier record missing or ambiguous");
  const e=list[0],p=d.row.parts?.[0];
  assert(e.schema==="study-verification-v1"&&e.subject===d.subject&&
    e.rights===a.rights&&e.attribution===a.attribution&&
    hash(e.verifierSha)&&hash(e.producerSha)&&e.verifierSha!==e.producerSha&&
    (e.reviewer==="independent-verifier")&&e.display===true&&e.explanation===true&&
    e.approvalScope==="owner-isolated"&&
    Array.isArray(e.uses)&&e.uses.length===a.uses.length&&a.uses.every(m=>e.uses.includes(m))&&
    e.options?.length===5&&e.options.every((o,i)=>o.id===p?.choices?.[i]?.id&&
      o.matchesKey===(i===p.correct-1)&&text(o.reason))&&
    await fingerprint(e)===a.evidenceSha,"study: independent evidence mismatch");
  if(isOriginal(d))assert(e.producerSha===d.producer.implementationSha&&
    e.provenanceSha===await fingerprint(d.producer)&&e.visibleSha===await fingerprint(visibleDraft(d))&&
    text(e.assetRights),"study: missing independent provenance");
  if(d.subject==="law"){
    const l=e.law;
    assert(date(d.day)&&(isOriginal(d)?!Object.hasOwn(l??{},"sourceDay"):date(l?.sourceDay))&&l?.targetDay===d.day&&d.day<=a.reviewed&&
      Array.isArray(l.primary)&&l.primary.length>0&&
      l.primary.every(x=>hash(x.sha)&&text(x.article)&&date(x.effective)&&x.effective<=d.day)&&
      [l.applicability,l.transitions,l.exceptions].every(text)&&
      text(p.teaching?.basis)&&p.teaching.referenceDay===d.day&&
      await fingerprint(p.teaching.basis)===l.basisSha,"study: unverified law basis");
  }else assert(e.law===undefined,"study: unexpected law basis");
}

// Scope this slice to the confirmed 6-point, stand-alone law A contract.
// B/dependent items and mixed law cutoffs cannot share a release.
function practiceRules(d){
  if(d.subject!=="law")return drillRules(d.subject);
  return {profile:{subject:"law",minutes:65,maximum:100,legal_reference_day:d.day,session:d.day},
    slots:Array.from({length:10},(_,i)=>({number:String(i+1),points:[6],section:"A",group:null}))};
}

async function practicePacket(d,a,rules){
  const {id,subject,sitting,day,skill,topic,source_paper,occurrence,revision}=d;
  const row={...d.row,number:String(d.row.number)};
  const original=isOriginal(d);
  assert((original||(hash(source_paper)&&hash(occurrence)))&&text(skill)&&text(id)&&day===rules.profile.legal_reference_day&&
    Number.isSafeInteger(revision)&&revision>0&&isCanonicalTopic(subject,topic)&&
    (original||["numeric","condition","inverse","structure",...(subject==="law"?["law","knowledge"]:[])].includes(d.change))&&
    a.practiceApproved===true&&Array.isArray(a.uses)&&a.uses.length&&a.uses.every(m=>m==="E"||m==="F")&&
    new Set(a.uses).size===a.uses.length&&rules.slots.some(s=>s.number===row.number)&&
    row.parts.length===1&&asset(row.figure)&&asset(row.solution_figure),"study: unsupported drill");
  const p=row.parts[0];
  assert(p.points===rules.slots.find(s=>s.number===row.number)?.points[0]&&text(p.prompt)&&p.choices.length===5&&
    new Set(p.choices.map(c=>c.id)).size===5&&p.choices.every(c=>text(c.id)&&asset(c.math))&&
    Number.isInteger(p.correct)&&p.correct>=1&&p.correct<=5&&p.lines.length&&p.lines.every(text)&&
    p.rationales.length===5&&p.rationales.every(text)&&asset(p.formula)&&
    (!p.teaching||p.teaching.mathml.every(asset)),"study: drill content");
  requireDisplay(row,original?"original":"modified",{enforceDisplay:true});
  const meta={id,revision,topic,secondary:[skill],family:original?"O-"+d.producer.familySha:"C-"+occurrence,day,legal:subject==="law",
    origin:original?{kind:"original"}:{item:occurrence,sourceVersion:source_paper,recipeVersion:a.packageSha,
      kind:"modified",sitting,status:"official-written",position:"A"+row.number}};
  return {row,meta};
}

export async function registerStudy({sets,bank,setsPin,bankPin,evidence=[],evidencePin}){
  assert(Array.isArray(sets)&&hash(setsPin)&&setsPin===await fingerprint(sets)&&
    Array.isArray(bank)&&hash(bankPin)&&bankPin===await fingerprint(bank),"study: trust pin mismatch");
  assert(Array.isArray(evidence)&&(evidencePin===undefined?evidence.length===0:
    hash(evidencePin)&&evidencePin===await fingerprint(evidence)&&![setsPin,bankPin].includes(evidencePin)),
    "study: verifier trust pin mismatch");
  const objects=new Map(),holds=[],editions=[],accepted=[],releases={},ids=new Set(),digests=new Set(),drills=new Set(),revisions=new Map();
  async function store(x,limit=524288){
    const bytes=canonicalBytes(x),key=await fingerprint(x);
    assert(bytes.length<=limit,"study: object limit");objects.set(key,bytes);return key;
  }
  for(const [i,value] of bank.entries()){
    try{
      const {draft:d,approval:a}=value;
      const original=isOriginal(d),external=original||a?.version===2;
      const admission=original?await originalDecision(d,a):await decision(a,d,d.subject,d.sitting,external);
      if(external)await verifiedPractice(d,a,evidence);
      const {subject}=d,rules=practiceRules(d);
      assert(subject!=="law"||external&&(!releases.law||
        releases.law.rules.profile.legal_reference_day===d.day),"study: unsupported law release");
      const packet=await practicePacket(d,a,rules);
      const {meta,row}=packet;
      const digest=await fingerprint(packet);
      const printed=await fingerprint([subject,meta.day,row.stem,row.figure,row.parts.map(p=>[
        p.prompt,p.columns??null,p.choices.map(({id,...c})=>new TextDecoder().decode(canonicalBytes(c))).sort()
      ])]);
      assert(!ids.has(d.id)&&!digests.has(digest)&&(!external||!drills.has(printed)),"study: duplicate");
      const grants=a.uses.map(mode=>({mode,subject,digest,id:meta.id,topic:meta.topic,number:row.number,
        legalAsOf:meta.day,revision:meta.revision,scope:"owner-only",usageEvidence:admission,attribution:a.attribution,
        family:meta.family,originRef:original?null:meta.origin.item,until,independent:true,approved:true,standalone:true,
        setApproved:mode==="F"&&a.practiceApproved===true}));
      const version=await versions(row,rules);
      await store(packet);ids.add(d.id);digests.add(digest);drills.add(printed);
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
      const lineage=JSON.stringify([subject,sitting,set_id]);
      const prior=editions.findIndex(x=>x.sitting===sitting&&x.set_id===set_id);
      assert(prior<0||e.revision>editions[prior].revision&&e.sourceSha===editions[prior].sourceSha,
        "study: stale revision or changed original");
      const next=editions.filter((_,j)=>j!==prior).concat(e);
      assert(validCIndex({schema:"c-index-v2",base:pin,editions:next},pin),"study: conflicting set");
      await store(packet);
      if(prior>=0)editions[prior]=e;else editions.push(e);
      revisions.set(lineage,(revisions.get(lineage)??0)+1);
    }catch(e){holds.push({kind:"set",i,reason:safeReason(e)});}
  }
  const index={schema:editions.length?"c-index-v2":"c-index-v1",base:pin,editions};
  const cPin=await store(index);
  const registered=[...revisions.values()].reduce((a,b)=>a+b,0);
  return {study:true,pin,objects,cPin,index,holds,registered,counts:{sets:editions.length,bank:ids.size,
    ...Object.fromEntries(["E","F"].map(m=>[m,Object.values(releases).flatMap(r=>r.practice).filter(g=>g.mode===m).length]))}};
}

function safeReason(e){
  return /^(study: |C: )[\w ,.-]+$/.test(e.message)?e.message:"study: validation failed";
}

// Compile a private overlay, never a replacement catalog. CATALOG and its
// signed/retained contents remain byte-for-byte immutable, including existing
// empirical release pins. An overlay alone confers NO production approval.
export async function prepareOverlay({legacy,catalog,sets,setsPin,bank,bankPin,evidence,evidencePin}){
  const {authorizePersonal}=await import("./personal-entry.mjs");
  assert(hash(catalog)&&await fingerprint(legacy)===catalog&&(await authorizePersonal(legacy)).ok&&
    legacy.personal.study===undefined&&legacy.courses.length>0&&Object.keys(legacy.members).length>0,
    "study: non-empty owner base required");
  const reg=await registerStudy({sets,setsPin,bank,bankPin,evidence,evidencePin});
  assert(reg.holds.length===0&&reg.counts.bank===bank.length&&reg.registered===sets.length&&
    reg.counts.E===bank.filter(b=>b.approval.uses.includes("E")).length&&
    reg.counts.F===bank.filter(b=>b.approval.uses.includes("F")).length&&sets.length&&bank.length,
    "study: incomplete private migration");
  const identities=new Set(Object.values(legacy.members).map(m=>m.binding.meta.id));
  const courses=legacy.courses.filter(c=>c.mode==="C");
  // A legacy option is selected as "legacy:<sitting>"; a v2 option is
  // selected by packet hash. Do not accept ambiguous legacy metadata.
  const sameSitting=c=>{
    const {sitting,year,term,profile}=c.rules;
    return sitting===profile.subject+":"+year+":"+term;
  };
  assert(new Set(courses.map(c=>c.rules.sitting)).size===courses.length&&
    !reg.index.editions.some(e=>courses.some(c=>
      (c.rules.sitting===e.sitting&&(!e.set_id||!sameSitting(c)))||
      c.label===e.label||(c.set_id&&c.set_id===e.set_id))),
    "study: legacy C collision");
  for(const {draft:item} of bank){
    assert(text(item.id)&&!identities.has(item.id),"study: identity collision");
    identities.add(item.id);
  }
  const cIdentities=new Map();
  for(const {pkg} of sets)for(const item of pkg.items){
    const lineage=JSON.stringify([pkg.rules.sitting,pkg.set_id,item.occurrence]);
    assert(text(item.id)&&!identities.has(item.id)&&
      (!cIdentities.has(item.id)||cIdentities.get(item.id)===lineage),"study: identity collision");
    cIdentities.set(item.id,lineage);
  }
  const link={schema:"personal-overlay-v1",catalog,practice:reg.pin,editions:reg.cPin};
  const pin=await fingerprint(link);
  reg.objects.set(pin,canonicalBytes(link));
  assert(!reg.objects.has(catalog),"study: cannot overwrite base");
  return {catalog,pin,link,objects:reg.objects,counts:reg.counts,index:reg.index};
}
