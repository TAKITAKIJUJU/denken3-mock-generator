// Schema 2 is isolated until a signed, independently reviewed real release is available.
export const components = ["body","figures","explanation","scoring"];
const assert = (ok,reason) => { if (!ok) throw new RangeError(reason); };
const text = value => typeof value === "string" && value.trim().length > 0;
const positive = value => Number.isSafeInteger(value) && value > 0;
const same = (a,b) => JSON.stringify(a) === JSON.stringify(b);
const hex64 = value => typeof value === "string" && /^[0-9a-f]{64}$/.test(value);
const hex128 = value => typeof value === "string" && /^[0-9a-f]{128}$/.test(value);
const date = d => typeof d === "string" && /^\d{4}-\d\d-\d\d$/.test(d) &&
  Number.isFinite(Date.parse(d)) && new Date(d).toISOString().startsWith(d);

// The only admitted alternate answer is the official 1999 theory Q11
// single-choice exception. It is part of the immutable archive (never an
// overlay patch to an older archive or a request-supplied grading rule).
// Keep the canonical correct ordinal for byte-compatible legacy consumers.
export function validPastAcceptedOrdinals(plan,question,part,key=part) {
  if(!Object.hasOwn(key,"accepted_ordinals"))return true;
  const a=key.accepted_ordinals,e=plan.entries?.find(e=>e.binding?.slot===question.number);
  return hex64(plan.archive)&&plan.authorization==="owner-personal"&&
    plan.edition?.mode==="A"&&plan.edition?.rules?.subject==="theory"&&
    plan.edition?.rules?.sitting==="theory:1999:annual"&&!plan.generated&&!plan.assembly&&
    question.number==="11"&&question.optional!==true&&question.parts?.length===1&&
    e?.source==="theory:1999:annual:11"&&e?.id==="past:theory:1999:annual:11"&&same(e.order,[["1","2","3","4","5"]])&&
    part.points===15&&part.number===""&&key.correct===1&&
    Array.isArray(a)&&a.length===2&&a[0]===1&&a[1]===2;
}
export function answerMatches(key,chosen){
  return typeof chosen==="string"&&/^[1-5]$/.test(chosen)&&
    (Object.hasOwn(key,"accepted_ordinals")?
      Array.isArray(key.accepted_ordinals)&&key.accepted_ordinals.includes(Number(chosen)):
      chosen===String(key.correct));
}

// Python sort_keys uses Unicode scalar values. JS default sort compares UTF-16
// units and JSON.stringify reorders integer-like keys even after a sort.
function compareKeys(a,b) {
  const left = Array.from(a), right = Array.from(b);
  for (let i=0;i<Math.min(left.length,right.length);i++) {
    const delta = left[i].codePointAt(0)-right[i].codePointAt(0);
    if (delta) return delta;
  }
  return left.length-right.length;
}

function canonical(v) {
  if (Array.isArray(v)) return "["+v.map(canonical).join(",")+"]";
  if (v && typeof v === "object")
    return "{"+Object.keys(v).sort(compareKeys).map(k=>canonical(k)+":"+canonical(v[k])).join(",")+"}";
  assert(v===null || typeof v==="boolean" || Number.isSafeInteger(v) ||
    (typeof v==="string" && !/[\uD800-\uDFFF]/u.test(v)),"non-portable JSON");
  return JSON.stringify(v);
}

export function canonicalBytes(value) {
  return new TextEncoder().encode(canonical(value));
}

export async function fingerprint(value) {
  const sum = await crypto.subtle.digest("SHA-256",canonicalBytes(value));
  return Array.from(new Uint8Array(sum),b=>b.toString(16).padStart(2,"0")).join("");
}

export function releaseStatement(catalog) {
  return {
    courses:catalog.courses,
    enemies:catalog.enemies,
    members:catalog.members,
    ...(Object.hasOwn(catalog,"pools") ? {pools:catalog.pools} : {}),
    purpose:"denken3-schema2-release-v1",
    retained:catalog.retained,
    schema:2,
  };
}

export function parseEd25519Spki(pem) {
  if (typeof pem !== "string") return null;
  const match = /^-----BEGIN PUBLIC KEY-----\r?\n([A-Za-z0-9+/=\r\n]+)\r?\n-----END PUBLIC KEY-----$/.exec(pem.trim());
  if (!match) return null;
  let bin;
  try {
    bin = atob(match[1].replace(/\s+/g,""));
  } catch {
    return null;
  }
  if (bin.length !== 44) return null;
  const bytes = new Uint8Array(44);
  for (let i = 0; i < 44; i++) bytes[i] = bin.charCodeAt(i);
  const prefix = [0x30,0x2a,0x30,0x05,0x06,0x03,0x2b,0x65,0x70,0x03,0x21,0x00];
  if (!prefix.every((v,i)=>bytes[i]===v)) return null;
  return bytes;
}

export async function verifyReleaseSignature(catalog,trustPem) {
  try {
    if (!catalog || catalog.schema !== 2 || !Array.isArray(catalog.courses) ||
        !Array.isArray(catalog.retained) || !Array.isArray(catalog.enemies) ||
        !catalog.members || typeof catalog.members !== "object" || Array.isArray(catalog.members))
      return false;
    const hasPools = Object.hasOwn(catalog,"pools");
    const expectedKeys = hasPools
      ? ["courses","drills","enemies","members","pools","release","retained","schema"]
      : ["courses","drills","enemies","members","release","retained","schema"];
    if (!same(Object.keys(catalog).sort(),expectedKeys) || !same(catalog.drills,{}) ||
        (hasPools && !Array.isArray(catalog.pools)))
      return false;
    const rel = catalog.release;
    if (!rel || typeof rel !== "object" || Array.isArray(rel) ||
        !same(Object.keys(rel).sort(),["purpose","signature"]) ||
        rel.purpose !== "denken3-schema2-release-v1" || !hex128(rel.signature))
      return false;
    const der = parseEd25519Spki(trustPem);
    if (!der) return false;
    const key = await crypto.subtle.importKey("spki",der,{name:"Ed25519"},false,["verify"]);
    const sig = new Uint8Array(64);
    for (let i = 0; i < 64; i++) sig[i] = Number.parseInt(rel.signature.slice(i*2,i*2+2),16);
    return await crypto.subtle.verify({name:"Ed25519"},key,sig,canonicalBytes(releaseStatement(catalog)));
  } catch {
    return false;
  }
}

export async function authorizeCatalog(catalog,trustPem) {
  // This restricted draft namespace has its own assertion and dedicated
  // verifier. It can never enter a public, signed or fixture release.
  if (catalog?.ownerHold !== undefined) return {mode:"owner-hold",ok:false};
  if (!catalog || catalog.schema !== 2)
    return {mode:"legacy",ok:catalog?.schema === 1};
  if (catalog.pools !== undefined && (!Array.isArray(catalog.pools) ||
      catalog.pools.some(p=>!p || typeof p.id!=="string") ||
      new Set(catalog.pools.map(p=>p.id)).size!==catalog.pools.length))
    return {mode:trustPem!==undefined || catalog.release!==undefined ? "signed" : "synthetic",ok:false};
  if (trustPem !== undefined || catalog.release !== undefined) {
    const ok = Boolean(trustPem && catalog.release && await verifyReleaseSignature(catalog,trustPem));
    return {mode:"signed",ok};
  }
  return {mode:"synthetic",ok:true};
}

// v2: the signed unit remains a *whole fixed sitting*, never individual
// interchangeable questions. These functions do not confer approval. They
// check the pinned addendum and preserve the existing v1 read path.
export const isCSetId = id => typeof id==="string" && /^[a-z0-9][a-z0-9-]{0,47}$/.test(id);
const cHash = s => hex64(s) && s!=="0".repeat(64);
const cChange = new Set(["condition","numeric","inverse","structure","knowledge","law"]);
const cV2 = e => Object.hasOwn(e,"set_id");
export function validCIndex(x,pin) {
  if (!x || !["c-index-v1","c-index-v2"].includes(x.schema) ||
      !cHash(pin) || x.base!==pin || !Array.isArray(x.editions)) return false;
  const sets=new Set(),keys=new Set(),sources=new Map(),prints=new Set(),labels=new Set();
  let multi=false;
  for (const e of x.editions) {
    if (!e || !["theory","power","law"].includes(e.subject) ||
        typeof e.sitting!=="string" || !validSittingForSubject(e.sitting,e.subject) ||
        ![e.key,e.object,e.approval].every(cHash) ||
        !text(e.label) || !positive(e.until) || !positive(e.revision) || keys.has(e.key)) return false;
    keys.add(e.key);
    const versioned=cV2(e);
    const set=e.sitting+"#"+(versioned?e.set_id:"");
    if (sets.has(set)) return false;
    sets.add(set);
    let source="v1";
    if (versioned) {
      multi=true;
      if (!isCSetId(e.set_id) || !cHash(e.frameSha) || !cHash(e.sourceSha) ||
          !(e.subject==="law"?date(e.sourceDay):e.sourceDay===null) ||
          !Array.isArray(e.units) || !e.units.length || e.units.length>20 ||
          !e.units.every(u=>u && [u.family,u.content,u.variant,u.shape].every(cHash) && cChange.has(u.change)) ||
          new Set(e.units.map(u=>u.family)).size!==e.units.length) return false;
      source=canonical([e.frameSha,e.sourceDay,e.sourceSha,e.units.map(u=>u.family)]);
      // Reordering the five options, relabeling IDs or editing only the
      // explanations cannot create another exercise. Count B as one major.
      const print=canonical([e.sitting,e.units.map(u=>u.variant).sort()]);
      if (prints.has(print) || labels.has(e.label)) return false;
      prints.add(print);
      labels.add(e.label);
    } else if (["frameSha","sourceSha","sourceDay","units"].some(k=>Object.hasOwn(e,k))) return false;
    // Different sittings may independently use v1 or v2, never both for
    // one sitting. Do not silently reclassify an old authorization.
    if (sources.has(e.sitting) && sources.get(e.sitting)!==source) return false;
    sources.set(e.sitting,source);
  }
  return multi===(x.schema==="c-index-v2");
}
export async function validCPacket(packet,fixed) {
  try {
    if (!packet || !fixed || packet.packageSha!==fixed.key || packet.pin!==fixed.approval ||
        packet.rules.sitting!==fixed.sitting || packet.rules.profile.subject!==fixed.subject ||
        packet.label!==fixed.label || packet.revision!==fixed.revision ||
        await fingerprint(packet.rules)!==packet.frameSha || await fingerprint(packet)!==fixed.object)
      return false;
    if (!cV2(fixed)) return packet.schema==="c-fixed-v1" && !cV2(packet);
    return packet.schema==="c-fixed-v2" && packet.set_id===fixed.set_id &&
      packet.frameSha===fixed.frameSha && packet.sourceDay===fixed.sourceDay &&
      packet.sourceSha===fixed.sourceSha && packet.rows.length===fixed.units.length &&
      sameContract(packet.units,fixed.units);
  } catch { return false; }
}

// An admission may authorize starts, not rewrite an attempt. Withdrawing
// an edition blocks pending plans; prior personal snapshots remain private.
export function startableC(auth,plan) {
  const g=plan.generated;
  if(g?.kind!=="fixed-c")return true;
  return Boolean(auth?.cEditions?.some(e=>e.key===g.edition&&e.approval===g.approval&&
    e.object===g.packet&&e.sitting===plan.edition.rules.sitting&&e.until*1000>Date.now()&&
    (cV2(e)?g.set_id===e.set_id&&g.revision===e.revision&&sameContract(g.units,e.units):!cV2(g))));
}

export function summary(course) {
  const {rules,keys,choices} = course;
  const {profile:p,slots,year,term,sitting} = rules;
  assert(text(p.id) && Array.isArray(slots) && Array.isArray(keys) && Array.isArray(choices) &&
    [p.a,p.required_b,p.optional_b].every(Array.isArray) && p.minutes<=100 && p.maximum<=100 &&
    year>=1900 && year<=2200 && date(p.session) &&
    Number(p.session.slice(0,4))-Number(p.session.slice(5,7)<4)===year &&
    (!p.id?.endsWith("-upper") || term==="first") && (!p.id?.endsWith("-lower") || term==="second"),"rules");
  assert(["theory","power","law"].includes(p.subject) && positive(year) &&
    ["first","second","annual"].includes(term) && sitting === [p.subject,year,term].join(":") &&
    text(p.id) && positive(p.revision) && date(p.session) && text(p.paper_url) && text(p.answers_url) &&
    p.rules_state === "recorded-topic-and-scoring" && positive(p.minutes) && positive(p.maximum),"rules");
  const required = p.a.length + p.required_b.length;
  const awards = [...p.a.map(n=>[n]),...p.required_b,...p.optional_b];
  assert(p.a.length && p.optional_b.length !== 1 && slots.length === awards.length &&
    keys.length === slots.length && new Set(keys).size === keys.length &&
    same(choices,p.optional_b.map((_,i)=>required+i)) && course.shuffled === false,"slots");
  let mandatory = 0, listed = 0;
  awards.forEach((points,i)=>{
    const s = slots[i], a = i < p.a.length;
    assert(s.number === String(i+1) && s.section === (a?"A":"B") &&
      s.group === (i < required ? null : "B") && points.length === (a?1:2) &&
      points.every(positive) && same(points,s.points),"slot");
    listed += points.length;
    const total = points.reduce((n,v)=>n+v,0);
    if (i < required) mandatory += total;
    else assert(mandatory + total === p.maximum,"route");
  });
  assert(choices.length || mandatory === p.maximum,"maximum");
  const excluded = Math.max(0,choices.length-1);
  return {seconds:p.minutes*60,maximum:p.maximum,count:slots.length,listed,
    graded:listed-2*excluded,gradedQuestions:slots.length-excluded,optional:choices.length,
    select:choices.length ? 1 : 0};
}

function validSittingForSubject(sitting, subject) {
  const m = /^([a-z]+):(\d{4}):(first|second|annual)$/.exec(sitting || "");
  if (!m || m[1] !== subject) return false;
  const y = Number(m[2]);
  return y >= 1900 && y <= 2200;
}

export function provenance(meta,rules,slot,mode,auth) {
  const {id,family,revision,topic,secondary,origin,legal,day,demand} = meta;
  assert([id,family,topic].every(text) && positive(revision) && Array.isArray(secondary) &&
    secondary.every(text) && new Set([topic,...secondary]).size === secondary.length+1 &&
    typeof legal === "boolean","identity");
  if (demand !== undefined) {
    assert(demand && typeof demand === "object" && !Array.isArray(demand) &&
      same(Object.keys(demand).sort(),["level","skills","stages"]) &&
      ["foundation","standard","extended"].includes(demand.level) &&
      positive(demand.stages) && demand.stages <= 20 &&
      Array.isArray(demand.skills) && demand.skills.every(text) &&
      new Set(demand.skills).size === demand.skills.length,"demand");
  }
  const subject = rules.profile.subject;
  if (legal || subject === "law") {
    assert(date(day) && day === rules.profile.legal_reference_day,"legal");
    // R5 historical paper, R8 personal study overlay. Never authorize a
    // later date merely because it appears on the row or in an upload.
    if (day > rules.profile.session || Object.hasOwn(meta,"lawReview")) {
      const r=meta.lawReview;
      assert(legal && subject==="law" && mode==="C" && auth?.ok && auth.mode==="owner-personal" &&
        date(r?.sourceDay) && r.sourceDay<=rules.profile.session && cHash(r.assessment) &&
        cHash(r.approval) && cHash(origin?.recipeVersion) && auth.cEditions?.some(e=>
          e.key===origin.recipeVersion && e.approval===r.approval && e.subject===subject &&
          e.sourceDay===r.sourceDay && e.sitting===rules.sitting),"legal study scope");
    } else assert(day <= rules.profile.session,"legal");
  } else assert(day === null,"unexpected legal date");
  assert(typeof mode==="string" && origin && typeof origin==="object" && !Array.isArray(origin),"origin");
  const joined = auth?.mode === "signed"
    ? auth.ok && auth.multi===true && origin.status === "registry-linked"
    : auth?.mode === "owner-personal"
      ? auth.ok && origin.status==="official-written" : origin.status === "synthetic-match";
  if (mode === "E") {
    if (origin.kind === "original") {
      assert(Object.keys(origin).length === 1,"original");
      return null;
    }
    assert(joined && ["source","modified"].includes(origin.kind) &&
      validSittingForSubject(origin.sitting,subject) &&
      new RegExp(`^${slot.section}[1-9]\\d*$`).test(origin.position || "") &&
      text(origin.item),"source");
    if (origin.kind === "modified")
      assert(text(origin.sourceVersion) && text(origin.recipeVersion),"modified");
    else assert(!Object.hasOwn(origin,"recipeVersion") && !Object.hasOwn(origin,"sourceVersion"),"source");
    return origin.sitting+":"+origin.position;
  }
  const kind = {A:"source",B:"source",C:"modified",D:"original"}[mode];
  assert(typeof kind === "string" && origin.kind === kind,"origin");
  if (kind === "original") {
    assert(Object.keys(origin).length === 1,"original");
    return null;
  }
  // Signed A/B/C require an official catalog join. Status strings alone cannot attest one.
  const validStatus = joined;
  if (mode === "B") {
    assert(validSittingForSubject(origin.sitting,subject) &&
      new RegExp(`^${slot.section}[1-9]\\d*$`).test(origin.position || "") &&
      validStatus && text(origin.item) &&
      !Object.hasOwn(origin,"recipeVersion") && !Object.hasOwn(origin,"sourceVersion"),"source");
    return origin.sitting+":"+origin.position;
  }
  assert(origin.sitting === rules.sitting && origin.position === slot.section+slot.number &&
    validStatus && text(origin.item),"source");
  if (kind === "modified")
    assert(text(origin.sourceVersion) && text(origin.recipeVersion),"modified");
  else assert(!Object.hasOwn(origin,"recipeVersion") && !Object.hasOwn(origin,"sourceVersion"),"source");
  return origin.sitting+":"+origin.position;
}

export async function versions(q,rules) {
  const {parts,stem,figure,solution_figure,number} = q;
  return {
    body:await fingerprint([number,stem,parts.map(({number,prompt,columns,choices})=>[number,prompt,columns,choices])]),
    figures:await fingerprint([figure,solution_figure]),
    // Keep old editions byte-identical. For new rows, math, basis, applicability
    // date and reading order are part of the separately versioned explanation.
    explanation:await fingerprint(parts.map(p=>[p.lines,p.rationales,p.formula,
      ...(Object.hasOwn(p,"teaching") ? [p.teaching] : []),
      ...(Object.hasOwn(p,"explanation2way") ? [{explanation2way:p.explanation2way}] : [])])),
    scoring:await fingerprint([rules,parts.map(({points,correct})=>[points,correct])]),
  };
}

export function effectiveAuth(catalog,auth) {
  if (auth) return auth;
  return catalog?.release !== undefined ? {mode:"signed",ok:false} : {mode:"synthetic",ok:true};
}

function allowedSynthetic(m,key) {
  return m?.state === "synthetic-ready" && components.every(component =>
    ["rights","specialist"].every(gate=>{
      const r = m[gate]?.[component];
      return r?.decision === "synthetic-pass" && r.gate === gate && r.component === component &&
        r.target === key && r.version === m.versions?.[component] && text(r.evidence);
    }));
}

function allowedSigned(m,key) {
  const audit = m?.audit;
  if (m?.state !== "approved" || !audit || typeof audit !== "object" || Array.isArray(audit) ||
      audit.checkerVersion !== "3" || !audit.candidateRef || !text(audit.candidateRef.id) ||
      !positive(audit.candidateRef.revision) || !hex64(audit.candidateSha256) ||
      [audit.candidateSha256,audit.dependencySha256].includes("0".repeat(64)) ||
      !hex64(audit.dependencySha256) || !hex64(audit.auditInputHash) ||
      !audit.localHashes || !components.every(c => hex64(audit.localHashes[c])))
    return false;
  return components.every(component =>
    ["rights","specialist"].every(gate=>{
      const r = m[gate]?.[component];
      if (!r || r.decision !== "approved" || r.gate !== gate || r.component !== component ||
          r.target !== key || r.version !== m.versions?.[component] ||
          r.sourceHash !== audit.localHashes[component] || !text(r.evidence) ||
          r.evidence.trim().toLowerCase()==="publication rights unconfirmed")
        return false;
      return gate !== "specialist" || (hex64(r.reviewSha256) &&
        r.reviewSha256===m.specialist.body.reviewSha256 && r.reviewSha256!=="0".repeat(64));
    }));
}

export function allowedMember(m,key,auth) {
  if (!auth?.ok) return false;
  if (auth.mode === "signed") return allowedSigned(m,key);
  if (auth.mode === "synthetic") return allowedSynthetic(m,key);
  if (auth.mode === "owner-personal") return m?.state==="owner-personal" && auth.ownerMembers?.get(key)===m;
  if (auth.mode === "owner-hold") return m?.state==="owner-hold" &&
    auth.ownerMembers?.get(key)===m && m.binding?.meta?.origin?.kind==="original" &&
    m.rights==="not_granted" && m.specialist==="not_granted";
  return false;
}
const allowed = allowedMember;

// Transport does not determine object-key order. Array order remains meaningful.
function sameContract(a,b) {
  if (same(a,b)) return true;
  try { return canonical(a)===canonical(b); }
  catch { return false; }
}

// Only the server's explicit, still-valid pair for this subject/catalogue may
// reopen a frozen plan. Updating the active pool must not strand saved attempts;
// nor can a former pool be chosen for a new request. Keep each original expiry.
export function empiricalIdentity({catalog,manifest,admission,until}) {
  return {catalog,manifest,admission,until};
}
// Optional private deployment data, reviewed separately for each mode and
// immutable packet. No grants in existing releases. No request, candidate,
// or general D approval can add one. Ambiguous grants close that packet.
export function practiceGrants(pin,subject,mode,rules) {
  if(!pin||!["E","F"].includes(mode)||!Array.isArray(pin.practice)||
     rules?.profile?.subject!==subject||!positive(pin.until)||pin.until*1000<=Date.now())return [];
  const grants=pin.practice.filter(g=>g?.mode===mode);
  const counts=new Map();
  for(const g of grants)counts.set(g.digest,(counts.get(g.digest)??0)+1);
  const hash=x=>hex64(x)&&x!=="0".repeat(64);
  return grants.filter(g=>{
    const slot=rules.slots.find(s=>s.number===g.number);
    return counts.get(g.digest)===1&&slot&&!slot.group&&g.scope==="owner-only"&&
      g.approved===true&&g.independent===true&&g.standalone===true&&
      g.subject===subject&&g.catalog===pin.catalog&&g.manifest===pin.manifest&&
      g.admission===pin.admission&&hash(g.digest)&&hash(g.usageEvidence)&&
      g.usageEvidence!==pin.admission&&g.usageEvidence!==pin.manifest&&
      text(g.id)&&text(g.topic)&&positive(g.revision)&&
      components.every(c=>hash(g.versions?.[c]))&&positive(g.until)&&
      g.until<=pin.until&&g.until*1000>Date.now()&&
      (subject==="law"?date(g.legalAsOf)&&g.legalAsOf===rules.profile.legal_reference_day:
        g.legalAsOf===null);
  });
}

function matchesPractice(pin,plan,saved,subject) {
  const {mode,rules}=plan.edition,set=Array.isArray(saved.usage);
  const grants=set?saved.usage:[saved.usage],n=grants.length;
  if((set&&(mode!=="F"||![3,4,5].includes(n)))||!Array.isArray(plan.entries)||plan.entries.length!==n||
    !Array.isArray(plan.keys)||plan.keys.length!==n||!Array.isArray(plan.choices)||plan.choices.length||
    !Array.isArray(saved.items)||saved.items.length!==n)return false;
  const approved=new Map(practiceGrants(pin,subject,mode,rules).map(g=>[g.digest,g]));
  if(!grants.every((g,i)=>{
    const e=plan.entries[i],m=e?.binding?.meta;
    return g&&m&&(!set||g.setApproved===true)&&g.topic===plan.generated.topic&&g.digest===saved.items[i]&&
      g.id===plan.keys[i]&&m.id===g.id&&e.id===g.id&&e.family===m.family&&m.topic===g.topic&&
      m.revision===g.revision&&m.day===g.legalAsOf&&e.binding.slot===g.number&&
      sameContract(e.versions,g.versions)&&approved.has(g.digest)&&sameContract(g,approved.get(g.digest));
  }))return false;
  if(!set)return true;
  const distinct=values=>new Set(values).size===values.length;
  if(!Array.isArray(saved.ancestors)||saved.ancestors.length!==n||
     !distinct(plan.keys)||!distinct(saved.items)||!distinct(grants.map(g=>g.number))||
     !distinct(plan.entries.map(e=>e.family))||!distinct(saved.ancestors.filter(Boolean))||
     !distinct(plan.entries.map(e=>e.binding.meta.origin?.item).filter(Boolean)))return false;
  const points=grants.flatMap(g=>rules.slots.find(s=>s.number===g.number).points);
  const maximum=points.reduce((a,b)=>a+b,0);
  return plan.count===n&&plan.gradedQuestions===n&&plan.listed===points.length&&plan.graded===points.length&&
    plan.maximum===maximum&&plan.seconds===Math.max(60,Math.ceil(rules.profile.minutes*60*maximum/rules.profile.maximum));
}
export function empiricalPlanPin(auth,plan) {
  const subject=plan.edition?.rules?.profile?.subject;
  const saved=plan.generated?.empirical, live=(saved?.originalMock===true?auth?.originalMock:auth?.empirical)?.[subject];
  const practice=plan.generated?.kind==="bank-practice";
  if(!auth?.ok||auth.mode!=="owner-personal"||plan.authorization!==auth.mode||
    !saved||(practice?!["E","F"].includes(plan.edition?.mode):
      plan.edition?.mode!=="D"||plan.generated.kind!=="empirical"||Object.hasOwn(saved,"usage"))||
    !["theory","power","law"].includes(subject)||!hex64(live?.catalog)||
    live.catalog!==plan.catalog||plan.generated.catalog!==plan.catalog)return null;
  const valid=r=>r&&positive(r.until)&&r.until*1000>Date.now()&&
    hex64(r.manifest)&&hex64(r.admission)&&r.manifest!==r.admission&&
    ![r.manifest,r.admission].includes("0".repeat(64));
  if(!valid(live))return null;
  const pairs=[live,...(Array.isArray(live.resumeOnly)?live.resumeOnly:[])];
  const pin=pairs.find(r=>valid(r)&&(!Object.hasOwn(r,"catalog")||r.catalog===plan.catalog)&&
    r.manifest===saved.manifest&&r.admission===saved.admission);
  if(practice&&(!pin||!matchesPractice({...pin,catalog:live.catalog},plan,saved,subject)))return null;
  return pin?empiricalIdentity({...pin,catalog:live.catalog}):null;
}

export function permitted(catalog,plan,auth) {
  if (!plan.edition) return catalog.schema === 1 && plan.keys.every(k=>Object.hasOwn(catalog.members,k));
  const resolved = effectiveAuth(catalog,auth);
  // Pre-audit plans carried audit records only on the signed path.
  const mode = plan.authorization ?? (plan.entries.every(e=>e.audit) ? "signed" : "synthetic");
  if (!(catalog.schema === 2 && resolved.ok && resolved.mode === mode)) return false;
  if(plan.ownerPractice){
    const r=resolved.ownerPractice?.get(plan.ownerPractice);
    return mode==="owner-personal"&&catalog.personal?.purpose==="denken3-owner-only-v1"&&
      !!r&&r.until*1000>Date.now()&&r.catalog===plan.catalog&&r.subject===plan.edition.rules?.profile?.subject&&
      plan.edition.mode==="E"&&!plan.ownerNatural&&!plan.archive&&!plan.generated&&!plan.assembly&&
      plan.entries?.length===5&&plan.keys?.length===5&&same(plan.choices,[])&&
      plan.keys.every((k,i)=>k===r.key+"."+(i+1));
  }
  if(plan.ownerNatural){
    const n=plan.ownerNatural,subject=plan.edition?.rules?.profile?.subject,v26=n.version==="v26";
    const r=(v26?resolved.ownerNaturalV26:resolved.ownerNatural)?.[subject],offset=v26&&subject!=="law"?3:0;
    return mode==="owner-personal"&&catalog.personal?.purpose==="denken3-owner-only-v1"&&
      (v26||!Object.hasOwn(n,"version"))&&(v26?["theory","power","law"]:["theory","power"]).includes(subject)&&
      r?.subject===subject&&r.until*1000>Date.now()&&
      r.catalog===plan.catalog&&hex64(n.manifest)&&hex64(n.admission)&&
      ((r.manifest===n.manifest&&r.admission===n.admission)||
       (v26&&n.form===offset+1&&r.resume?.until*1000>Date.now()&&
        r.resume.manifest===n.manifest&&r.resume.admission===n.admission))&&
      Number.isInteger(n.form)&&n.form>offset&&n.form<=offset+(v26?r.forms:3)&&plan.edition.mode==="D"&&!plan.generated&&!plan.assembly&&!plan.archive&&
      Array.isArray(plan.keys)&&plan.keys.length===(subject==="theory"?18:subject==="law"?13:17)&&plan.keys.every(hex64)&&
      plan.entries?.length===plan.keys.length&&same(plan.choices,subject==="theory"?[16,17]:[]);
  }
  if(plan.archive){
    const r=resolved.papers?.get(plan.archive);
    return mode==="owner-personal" && !!r && r.catalog===plan.catalog && r.kind==="past" &&
      plan.edition.mode==="A" && !plan.generated && !plan.assembly && same(plan.choices,r.choices) &&
      same(plan.entries.map(e=>e.binding.slot),r.numbers);
  }
  if (mode==="owner-hold" && (plan.assembly || plan.edition.mode!=="D" ||
      !resolved.admission || plan.admission!==resolved.admission ||
      plan.catalog!==resolved.admittedPin)) return false;
  // Instant plans are created only by the private validated server, then
  // frozen by D1. This path never authorizes mutable or public catalog content.
  if (["empirical","bank-practice"].includes(plan.generated?.kind) || plan.generated?.empirical) {
    if(catalog.personal?.purpose!=="denken3-owner-only-v1"||!empiricalPlanPin(resolved,plan))return false;
  }
  if (plan.generated) return mode==="owner-personal" && plan.generated.catalog===plan.catalog &&
      /^[0-9a-f]{64}$/.test(plan.generated.catalog) && /^[0-9a-f]{64}$/.test(plan.generated.digest) &&
      /^[0-9a-f-]{36}$/.test(plan.generated.id) && (plan.generated.kind==="bank-practice"||["C","D","F"].includes(plan.edition.mode));
  if (!Array.isArray(plan.keys) || !plan.keys.length || plan.keys.length !== plan.entries?.length) return false;
  if (catalog.enemies.some(pair=>pair.every(k=>plan.keys.includes(k)))) return false;
  const membersOk = plan.keys.every((k,i)=>{
    const m = catalog.members[k];
    return allowed(m,k,resolved) && sameContract(m.versions,plan.entries[i].versions) &&
      sameContract(m.binding,plan.entries[i].binding) &&
      (resolved.mode !== "signed" || sameContract(m.audit,plan.entries[i].audit));
  });
  if (!membersOk) return false;
  if (plan.assembly) {
    if (mode === "signed" && !(resolved.multi ? ["B","D","E"] : ["D","E"]).includes(plan.edition.mode)) return false;
    if (mode === "signed" && !plan.entries.every(e=>{
      const origin=e.binding?.meta?.origin;
      if (resolved.multi && plan.edition.mode==="B") return origin?.kind==="source" && origin.status==="registry-linked";
      if (resolved.multi && plan.edition.mode==="E" && ["source","modified"].includes(origin?.kind))
        return origin.status==="registry-linked";
      return origin?.kind==="original";
    })) return false;
    const pool = Array.isArray(catalog.pools) && catalog.pools.find(p =>
      p?.id === plan.assembly.poolId && p?.contractVersion === 1 &&
      p?.mode === plan.edition.mode && sameContract(p?.rules,plan.edition.rules));
    if (!pool || !Array.isArray(pool.keys)) return false;
    const allowedSet = new Set(pool.keys);
    const ids = new Set(plan.entries.map(e=>e.id));
    const families = new Set(plan.entries.map(e=>e.family));
    const sources = plan.entries.map(e=>e.source).filter(Boolean);
    return ids.size === plan.entries.length && families.size === plan.entries.length &&
      new Set(sources).size === sources.length && plan.keys.every(k=>allowedSet.has(k));
  }
  return (mode!=="signed" || plan.edition.mode==="D" || (resolved.multi && ["A","C"].includes(plan.edition.mode))) &&
    [...catalog.courses,...catalog.retained].some(c=>sameContract(c,plan.edition));
}

// The author and Worker must agree on the *visible* quantity. Never reorder
// an imported object. See fixtures/display-choices.json for the shared corpus.
const foldLabel = s => s.normalize("NFKC").replaceAll("−","-").replaceAll("⁄","/").trim();
const measure = new Map(["","回","倍","%","°","℃","台","個","m/s","m3/s"]
  .map(u=>[u,[u,0]]));
for (const [p,n] of Object.entries({p:-12,n:-9,μ:-6,m:-3,c:-2,d:-1,"":0,da:1,h:2,k:3,M:6,G:9,T:12})) {
  for (const base of "A V W Ω Hz C F H s m J N T Wb VA var Wh Pa S rad".split(" "))
    measure.set(p+base,[base,n]);
  for (const d of [2,3]) measure.set(p+"m"+d,["m"+d,n*d]);
}
measure.set("turn",["回",0]).set("°C",["℃",0]);
const decimal = "([+-]?(?:(?:[0-9]{1,3}(?:(?:,[0-9]{3})+|(?: [0-9]{3})+)|[0-9]+)(?:[.][0-9]+)?|[.][0-9]+))";
const scalar = new RegExp("^"+decimal+"(?: */ *"+decimal+")?"+
  "(?: *(?:[eE]|[×*] *10 *\\^) *([+-]?[0-9]{1,3}))?"+
  " *(?:\\[([^\\[\\]]+)\\]|([a-zA-ZμΩ%°℃回倍台個0-9/]*))$");
const invisible=/[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\ud800-\udfff]/u;
const formula=/[∠√±π¬=<>≤≥≠≈∝∞∥]|[0-9)] *[+-] *[ij0-9(]|[0-9)] *[×*] *(?!10 *\^)[0-9(]|(?:^|[0-9]) *[ij](?:[0-9 A-Z]|$)|[A-Za-z)] *[+*/-] *[A-Za-z(]|(?:sin|cos|tan) *[θω(]/;
const scalarLike=/^[+-]?[.0-9][0-9., /+\-×*^a-zA-ZμΩ%°℃回倍台個\[\]]*$/;
const explicitCue=/(?:正答|正解|正しい答え|正しい選択肢)\s*(?:は|:|=|[1-5])|(?:^|[^a-z0-9_])(?:correct(?:[_-]?choice)?|answer[_-]?key)(?![a-z0-9_])|data-(?:answer|correct|solution|rationale)(?:[-_:]|\s*=)/i;

function decimalRatio(s) {
  const [head,tail=""]=s.replace(/[ ,]/g,"").split(".");
  return [BigInt(head+tail),10n**BigInt(tail.length)];
}

function scalarRatio(label) {
  if (Array.from(label).length>128 || invisible.test(label) ||
      label.includes("／") || /[0-9０-９][¼½¾⅐-⅞]/.test(label)) return null;
  const raw=label.replace(/([×*] *10 *)([⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)/g,"$1^$2");
  if (/[0-9０-９][⁰¹²³⁴⁵⁶⁷⁸⁹]/.test(raw)) return null;
  const hit=scalar.exec(foldLabel(raw));
  if (!hit) return null;
  const [,num,den="1",exponent="0",bracket,unit]=hit;
  const suffix=(bracket || unit || "").trim().replace(/^u/,"μ").replaceAll("ohm","Ω");
  if ((bracket && !suffix) || !measure.has(suffix)) return null;
  const [base,scale]=measure.get(suffix);
  const [a,b]=decimalRatio(num), [c,d]=decimalRatio(den);
  if (c===0n || Math.abs(Number(exponent))>36) return false;
  const power=Number(exponent)+scale, sign=c<0n ? -1n : 1n;
  return {base,n:sign*a*d*10n**BigInt(Math.max(0,power)),d:sign*b*c*10n**BigInt(Math.max(0,-power))};
}

function fractionString({n,d}) {
  let a=n<0n?-n:n,b=d;
  while (b!==0n) [a,b]=[b,a%b];
  return a===d?String(n/a):String(n/a)+"/"+String(d/a);
}

// Private diagnostics only; no enrichment of candidate, plan or public JSON.
// Numeric comparisons use bounded BigInt rational arithmetic, never floats.
export function inspectDisplayLabels(options,mode="D") {
  assert(["A","B","C","D"].includes(mode) && Array.isArray(options) && options.length===5 &&
    Array.from(options).every(s=>text(s) && s.length<=16000 && Array.from(s).length<=8000),"HOLD");
  const errors=[],texts=options.map(foldLabel);
  if (new Set(texts).size!==5) errors.push("E_DUPLICATE_LABEL");
  if (texts.some(s=>explicitCue.test(s))) errors.push("E_EXPLICIT_CUE");
  if (options.some(s=>invisible.test(s))) errors.push("E_CONTROL_LABEL");
  const nums=options.map(scalarRatio);
  let kind="numeric",order=null,permutation=[0,1,2,3,4],values=[],review=false;
  if (nums.every(Boolean)) {
    values=nums.map(fractionString);
    if (new Set(nums.map(x=>x.base)).size!==1) errors.push("E_INCOMPATIBLE_UNIT");
    else if (new Set(values).size!==5) errors.push("E_EQUIVALENT_DISPLAY");
    else {
      const asc=[...permutation].sort((i,j)=>nums[i].n*nums[j].d < nums[j].n*nums[i].d?-1:1);
      order=asc.every((v,i)=>v===i)?"ascending":asc.every((v,i)=>v===4-i)?"descending":"disordered";
      if (mode==="D") {
        permutation=asc;
        if (order!=="ascending") errors.push("E_NUMERIC_ORDER");
      } else if (mode==="C" && order==="disordered") review=true;
    }
  } else {
    const vector=texts.every(x=>x.includes(",")) && texts.some(x=>/[xyij]/.test(x));
    const compound=vector || texts.every((x,i)=>/[|・、;→←／]|, +/.test(x) || options[i].includes("／"));
    kind=compound?"compound":nums.some(Boolean)?"mixed":"text";
    if (nums.includes(false) || texts.some(x=>/^[+-]?(?:nan|inf(?:inity)?)$/i.test(x)) || texts.some((x,i)=>!nums[i] && !vector && !options[i].includes("／") &&
        !formula.test(x) && scalarLike.test(x))) errors.push("E_INVALID_SCALAR");
    review=kind!=="text" || texts.some(x=>/^[+-]?[.0-9]/.test(x) || formula.test(x));
  }
  return {kind,values,order,permutation,errors,review_required:Boolean(review || errors.length)};
}

// Plain data only; never embed learner-provided HTML into an explanation.
export const twoWaySchema = "explanation-2way/v1";
function validTwoWayView(v, oneBasedKey) {
  const keys = (o, req, opt = []) => o != null && typeof o === "object" && !Array.isArray(o)
    && req.every(k => Object.hasOwn(o, k)) && Object.keys(o).every(k => req.includes(k) || opt.includes(k));
  const key = s => s.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}\p{S}]/gu, "");
  const validText = s => typeof s === "string" && s.length > 0 && [...s].length <= 2048
    && /[\p{L}\p{N}]/u.test(s) && !/[\p{Cf}\p{Cs}\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]/u.test(s)
    && !/<\s*(?:\/?[a-z][\w:-]*(?:\s+[^<>]*?)?\/?|![^<>]*)\s*>/iu.test(s.normalize("NFKC"))
    && !/微積分|微分|積分|積和公式|非負|偶関数/.test(key(s))
    && !["tbd","todo","none","null","未記入","未確認","省略","同上","略","なし","na","未作成","該当なし","dummy"].includes(key(s));
  const sized = (a, min, max) => Array.isArray(a) && a.length >= min && a.length <= max
    && Array.from({length:a.length}, (_,i) => Object.hasOwn(a,i)).every(Boolean);
  const unique = a => new Set(a.map(key)).size === a.length;
  if (!keys(v, ["schema","kind","fast","detailed"], ["select","choices"]) || v.schema !== "explanation-2way/v1"
      || !["calculation","knowledge"].includes(v.kind) || !/^[1-5]$/.test(String(oneBasedKey))) return false;
  const f = v.fast, d = v.detailed, calc = v.kind === "calculation";
  if (!keys(f,["look","steps","shortcut","conditions","pitfalls"]) || !keys(d,["intuition","symbols","steps"])
      || ![f.look,f.shortcut,f.conditions,f.pitfalls,d.intuition].every(validText)
      || !sized(f.steps,1,5) || !f.steps.every(validText) || !unique(f.steps)
      || !sized(d.symbols,calc ? 1 : 0,32) || !d.symbols.every(r => keys(r,["symbol","meaning"])
            && validText(r.symbol) && validText(r.meaning) && key(r.symbol) !== key(r.meaning))
      || !unique(d.symbols.map(r => r.symbol))
      || !sized(d.steps,calc ? 2 : 1,40) || !d.steps.every(r => keys(r,["text"],["math"])
            && validText(r.text) && (!Object.hasOwn(r,"math") || validText(r.math)))
      || !unique(d.steps.map(r => r.text))) return false;
  const details = [d.intuition,...d.steps.map(r=>r.text)].map(key);
  const shortKeys=f.steps.map(key), longKey=details.join("");
  if (longKey.includes(shortKeys.join("")) || [f.look,f.shortcut,f.conditions,f.pitfalls,...f.steps].some(t=>details.includes(key(t)))
    || shortKeys.every(t=>[...t].length>=8&&longKey.includes(t))) return false;
  if (calc) {
    const equations = d.steps.filter(r=>Object.hasOwn(r,"math")).map(r=>r.math.normalize("NFKC"));
    const sides = eq => eq.split(/[=≈≒]/u);
    return !Object.hasOwn(v,"select") && !Object.hasOwn(v,"choices") && equations.length >= 2 &&
      new Set(equations.map(eq=>eq.replace(/\s/gu,""))).size===equations.length
      && equations.every(eq=>sides(eq).length >= 2 && sides(eq).every(s=>/[\p{L}\p{N}]/u.test(s)))
      && equations.some(eq=>sides(eq).some(s=>
            (s.match(/(?<![\p{L}\p{N}_.])(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?/gu)||[]).length >= 2
            && /[+×÷*/^√²³−–-]|(?:sqrt|sin|cos|tan)\s*\(/.test(s)));
  }
  if (!["true","false"].includes(v.select) || !sized(v.choices,5,5)
      || !v.choices.every((r,i)=>keys(r,["index","correct","reason","correction"]) && r.index === i
        && typeof r.correct === "boolean" && validText(r.reason) && (r.correct ? r.correction === null :
           validText(r.correction) && key(r.correction) !== key(r.reason))) || !unique(v.choices.map(r=>r.reason))) return false;
  const matches = v.choices.filter(r=>r.correct === (v.select === "true"));
  return matches.length === 1 && matches[0].index + 1 === Number(oneBasedKey);
}
export function requireTwoWay(x, correctIndex, expectedKind) {
  assert(Number.isSafeInteger(correctIndex) && correctIndex>=0 && correctIndex<5 &&
    (expectedKind===undefined||expectedKind===x?.kind) && validTwoWayView(x,correctIndex+1),
    "HOLD_EXPLANATION_2WAY");
  return x;
}
// Bind to display order, not authored array position. New-format objects may
// not fall back to single-track rendering if any scored subpart is missing.
export function twoWayRequested(doc){
  const parts=(doc?.items??[]).flatMap(q=>q.parts??[q]);
  if(Object.hasOwn(doc,"explanationPolicy"))assert(doc.explanationPolicy===twoWaySchema,"HOLD_EXPLANATION_2WAY");
  return doc.explanationPolicy===twoWaySchema||parts.some(p=>Object.hasOwn(p,"explanation2way"));
}
export function projectTwoWay(part,{required=false,ordered=part.choices,expectedKind}={}){
  if(!required&&!Object.hasOwn(part,"explanation2way"))return {};
  const x=requireTwoWay(part.explanation2way,part.answer_index,expectedKind);
  const indices=ordered.map(c=>part.choices.findIndex(p=>p.id===c.id));
  assert(indices.length===5&&new Set(indices).size===5&&indices.every(i=>i>=0)&&
    typeof part.answer_id==="string"&&part.choices[part.answer_index]?.id===part.answer_id,"HOLD_EXPLANATION_2WAY");
  const y=x.kind==="knowledge"?{...x,choices:indices.map((k,i)=>({...x.choices[k],index:i}))}:x;
  return {explanation2way:requireTwoWay(y,indices.indexOf(part.answer_index),expectedKind)};
}

export function requireDisplay(q,origin,auth) {
  const hasTwoWay=q.parts.some(p=>Object.hasOwn(p,"explanation2way"));
  if(hasTwoWay||Object.hasOwn(q,"explanationPolicy")){
    // A future mixed form may include a past-sourced row; origin is not
    // its presentation mode. The Worker withholds this in past-only mode.
    assert(!Object.hasOwn(q,"explanationPolicy")||q.explanationPolicy===twoWaySchema,"HOLD_EXPLANATION_2WAY");
    for(const part of q.parts)requireTwoWay(part.explanation2way,part.correct-1);
  }
  // New-format post-submit supplements are version-bound. Do not reinterpret
  // legacy parts that never included them; validate even a signed new part.
  for (const part of q.parts) {
    if (!Object.hasOwn(part,"teaching")) continue;
    const t=part.teaching;
    assert(t && typeof t==="object" && !Array.isArray(t) && Object.keys(t).length===4 &&
      typeof t.afterIdea==="boolean" && (t.basis==="" || (text(t.basis) && t.basis.length<=8000)) &&
      (t.referenceDay==="" || (text(t.basis) && date(t.referenceDay))) &&
      Array.isArray(t.mathml) && t.mathml.length<=32 &&
      t.mathml.every(m=>text(m) && m.length<=32768 &&
        m.startsWith('<math xmlns="http://www.w3.org/1998/Math/MathML" display="block">') &&
        m.endsWith("</math>") && !/<[!?]/.test(m)) &&
      t.mathml.reduce((n,m)=>n+m.length,0)<=98304,"HOLD");
  }
  // Never reinterpret legacy directly signed archives. New admission and
  // selection follow provenance (also for topic/weakness drills). Signed
  // members have already passed allowedSigned's version-bound specialist
  // check. A review indication is not evidence or a release permission.
  if (!(auth?.mode==="synthetic" || auth?.multi || auth?.enforceDisplay || auth?.admission)) return;
  const mode={original:"D",modified:"C",source:"A"}[origin];
  const safe=s=>typeof s==="string" && !explicitCue.test(foldLabel(s));
  assert(mode && safe(q.figure ?? "") && safe(q.stem ?? ""),"HOLD");
  const review=[];
  for (const [index,p] of q.parts.entries()) {
    assert(Array.isArray(p.columns) && p.columns.every(x=>text(x) && safe(x)) &&
      safe(p.prompt ?? "") && Array.isArray(p.choices) && p.choices.length===5,"HOLD");
    const table=p.columns.length>0;
    const labels=p.choices.map(c=>{
      assert(safe(c.text) && safe(c.math) && Array.isArray(c.cells) &&
        c.cells.length===p.columns.length && c.cells.every(x=>text(x) && safe(x)) &&
        (table || text(c.text) || text(c.math)),"HOLD");
      const shown=[...(table ? c.cells : [c.text]),c.math].map(foldLabel);
      return JSON.stringify(shown);
    });
    assert(new Set(labels).size===5,"HOLD");
    if (table || p.choices.some(c=>c.math.trim())) {
      review.push(index);
      continue;
    }
    const report=inspectDisplayLabels(p.choices.map(c=>c.text),mode);
    assert(!report.errors.length,"HOLD");
    if (report.review_required) review.push(index);
  }
  return {review};
}

export async function prepare(catalog,course,hash,load,auth) {
  const resolved = effectiveAuth(catalog,auth);
  assert(catalog.schema === 2 && resolved.ok,"HOLD");
  assert(course && catalog.courses.includes(course),"course");
  assert(text(course.label) && typeof course.note==="string","course");
  const facts = summary(course);
  assert(Object.entries(facts).every(([k,v])=>course[k]===v),"summary");
  const rules = await fingerprint(course.rules);
  const entries = await Promise.all(course.keys.map(async (key,i)=>{
    const member = catalog.members[key];
    assert(allowed(member,key,resolved),"HOLD");
    if (resolved.mode === "signed") {
      const expectedAudit = await fingerprint([member.audit.checkerVersion,
        member.audit.localHashes.body,member.audit.localHashes.figures]);
      assert(member.audit.auditInputHash === expectedAudit,"HOLD");
    }
    const {binding,versions:parts} = member;
    const {meta,object} = binding;
    const slot = course.rules.slots[i];
    const source = provenance(meta,course.rules,slot,course.mode,resolved);
    assert(binding.rules === rules && binding.slot === slot.number &&
      await fingerprint(binding) === key,"stale");
    const q = await load(object);
    assert(text(q.stem) && q.number === slot.number && same(q.parts.map(p=>p.points),slot.points) &&
      q.parts.every(p=>p.choices.length===5 && positive(p.correct) && p.correct<=5 &&
        p.choices.every(c=>text(c.id)) && new Set(p.choices.map(c=>c.id)).size===5),"question");
    const computed = await versions(q,course.rules);
    assert(components.every(k=>parts[k]===computed[k]),"component");
    requireDisplay(q,meta.origin.kind,resolved);
    return {binding,versions:parts,source,id:meta.id,family:meta.family,order:q.parts.map(p=>p.choices.map(c=>c.id)),
      ...(resolved.mode === "signed" ? {audit:member.audit} : {})};
  }));
  for (const field of ["id","family"])
    assert(new Set(entries.map(e=>e[field])).size===entries.length,"duplicate");
  assert(!catalog.enemies.some(pair=>pair.every(k=>course.keys.includes(k))),"enemy");
  return {authorization:resolved.mode,edition:course,catalog:hash,entries,objects:entries.map(e=>e.binding.object),
    keys:course.keys,choices:course.choices,label:course.label,note:course.note,...facts};
}
// Storage IDs are immutable. Header version 2 opts in to presentation IDs.
// Headerless traffic never reinterprets old A and B as another assessment.
export const modeVersionHeader="X-CBT-Mode-Version";
export const modeTable=Object.freeze([
  ["A","C","年度別過去問改変模試"],
  ["B","D","完全オリジナル模試"],
  ["C","E","分野別演習"],
  ["D","F","弱点補強演習"],
].map(x=>Object.freeze(x)));
const retired=[["legacy-original","A"],["legacy-random","B"]];
export const isRetiredMode=x=>x==="A"||x==="B";
export function internalMode(value,{historical=false}={}){
  const c=modeTable.find(x=>x[0]===value)??(historical?retired.find(x=>x[0]===value):null);
  return c?.[1];
}
const viewMode=value=>(modeTable.find(x=>x[1]===value)??retired.find(x=>x[1]===value))?.[0]??value;

export function presentModes(data){
  if(Array.isArray(data))return data.map(presentModes);
  if(!data||typeof data!=="object")return data;
  return Object.fromEntries(Object.entries(data).map(([key,value])=>{
    if(key==="mode"&&typeof value==="string") return [key,viewMode(value)];
    if(key==="modes"&&Array.isArray(value)&&value.every(v=>typeof v==="string"))return [key,value.map(viewMode)];
    if(key==="instant"&&Array.isArray(value))return [key,value.map(x=>{
      const {A:_a,B:_b,C,D,E,F,...rest}=x;
      return {...presentModes(rest),A:Boolean(C),B:Boolean(D),C:Boolean(E||rest.bankTopics?.length),D:Boolean(F||rest.bankF)};
    })];
    return [key,presentModes(value)];
  }));
}
