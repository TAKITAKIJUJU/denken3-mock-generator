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
  if (legal || subject === "law")
    assert(date(day) && day === rules.profile.legal_reference_day && day <= rules.profile.session,"legal");
  else assert(day === null,"unexpected legal date");
  assert(typeof mode==="string" && origin && typeof origin==="object" && !Array.isArray(origin),"origin");
  const joined = auth?.mode === "signed"
    ? auth.ok && auth.multi===true && origin.status === "registry-linked"
    : origin.status === "synthetic-match";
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
    explanation:await fingerprint(parts.map(({lines,rationales,formula})=>[lines,rationales,formula])),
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
  return false;
}
const allowed = allowedMember;

// Transport does not determine object-key order. Array order remains meaningful.
function sameContract(a,b) {
  if (same(a,b)) return true;
  try { return canonical(a)===canonical(b); }
  catch { return false; }
}

export function permitted(catalog,plan,auth) {
  if (!plan.edition) return catalog.schema === 1 && plan.keys.every(k=>Object.hasOwn(catalog.members,k));
  const resolved = effectiveAuth(catalog,auth);
  // Pre-audit plans carried audit records only on the signed path.
  const mode = plan.authorization ?? (plan.entries.every(e=>e.audit) ? "signed" : "synthetic");
  if (!(catalog.schema === 2 && resolved.ok && resolved.mode === mode)) return false;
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

// Visible D labels are validated, never rewritten here. This guard only
// rejects objective defects; speculative warnings belong in private review.
// Keep unit grammar and arithmetic vectors in sync with display_choices.py.
const foldLabel = s => s.normalize("NFKC").replaceAll("−","-").replaceAll("⁄","/").trim();
const measure = new Map(["","回","倍","%","°","℃","台","個","m2","m3","m/s","m3/s"]
  .map(u=>[u,[u,0]]));
for (const base of "A V W Ω Hz C F H s m J N T Wb VA var Wh Pa S rad".split(" "))
  for (const [p,n] of Object.entries({p:-12,n:-9,μ:-6,m:-3,"":0,k:3,M:6,G:9,T:12}))
    measure.set(p+base,[base,n]);
measure.set("turn",["回",0]).set("°C",["℃",0]);
const decimal = "([+-]?(?:(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:[.][0-9]+)?|[.][0-9]+))";
const scalar = new RegExp("^"+decimal+"(?:\\s*/\\s*"+decimal+")?"+
  "(?:\\s*(?:[eE]|[×*]\\s*10\\s*\\^?)\\s*([+-]?[0-9]{1,3}))?"+
  "\\s*(?:\\[([^\\[\\]]+)\\]|([a-zA-ZμΩ%°℃回倍台個0-9/]*))$");

function decimalRatio(s) {
  const [head,tail=""]=s.replaceAll(",","").split(".");
  return [BigInt(head+tail),10n**BigInt(tail.length)];
}

function scalarRatio(label) {
  if (label.length>128 || /[0-9][¼½¾⅐-⅞]/.test(label)) return null;
  const hit=scalar.exec(foldLabel(label));
  if (!hit) return null;
  const [,num,den="1",exponent="0",bracket,unit]=hit;
  const suffix=(bracket || unit || "").trim().replace(/^u/,"μ").replaceAll("ohm","Ω");
  if (!measure.has(suffix)) return null;
  const [base,scale]=measure.get(suffix);
  const [a,b]=decimalRatio(num), [c,d]=decimalRatio(den);
  assert(c!==0n && Math.abs(Number(exponent))<=36,"HOLD");
  const power=Number(exponent)+scale, sign=c<0n ? -1n : 1n;
  return {base,n:sign*a*d*10n**BigInt(Math.max(0,power)),d:sign*b*c*10n**BigInt(Math.max(0,-power))};
}

const explicitCue = /(?:正答|正解|正しい答え|正しい選択肢)\s*(?:は|:|=|[1-5])|\b(?:correct(?:_choice)?|answer_key)\b/i;
export function requireDisplay(q,origin,auth) {
  // Do not reinterpret old, directly signed archives. Operator admission
  // opts in; A/B and source-expression C use their own evidence instead.
  if (origin!=="original" || !(auth?.mode==="synthetic" || auth?.multi ||
      auth?.enforceDisplay || auth?.admission)) return;
  assert(!explicitCue.test(foldLabel(q.figure || "")),"HOLD");
  for (const p of q.parts) {
    const table=p.columns.length>0;
    const labels=p.choices.map(c=>{
      assert(typeof c.text==="string" && typeof c.math==="string" && Array.isArray(c.cells) &&
        c.cells.length===p.columns.length && c.cells.every(text) && (table || text(c.text) || text(c.math)),"HOLD");
      const shown=[...(table ? c.cells : [c.text]),c.math].map(foldLabel);
      assert(!shown.some(x=>explicitCue.test(x)),"HOLD");
      return JSON.stringify(shown);
    });
    assert(new Set(labels).size===5,"HOLD");
    if (table || p.choices.some(c=>c.math.trim())) continue;
    const values=p.choices.map(c=>scalarRatio(c.text));
    if (values.every(Boolean)) {
      for (let i=1;i<values.length;i++) {
        const a=values[i-1], b=values[i];
        assert(a.base===b.base && a.n*b.d < b.n*a.d,"HOLD");
      }
    }
  }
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
