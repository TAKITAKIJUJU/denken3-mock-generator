// Schema 2 is isolated until a signed, independently reviewed real release is available.
export const components = ["body","figures","explanation","scoring"];
const assert = (ok,reason) => { if (!ok) throw new RangeError(reason); };
const text = value => typeof value === "string" && value.trim().length > 0;
const positive = value => Number.isSafeInteger(value) && value > 0;
const same = (a,b) => JSON.stringify(a) === JSON.stringify(b);
const date = d => typeof d === "string" && /^\d{4}-\d\d-\d\d$/.test(d) &&
  Number.isFinite(Date.parse(d)) && new Date(d).toISOString().startsWith(d);

export async function fingerprint(value) {
  const bytes = new TextEncoder().encode(JSON.stringify(value, (_,v) =>
    v && typeof v === "object" && !Array.isArray(v) ?
      Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])) : v));
  const sum = await crypto.subtle.digest("SHA-256",bytes);
  return Array.from(new Uint8Array(sum),b=>b.toString(16).padStart(2,"0")).join("");
}

export function summary(course) {
  const {rules,keys,choices} = course;
  const {profile:p,slots,year,term,sitting} = rules;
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

export function provenance(meta,rules,slot,mode) {
  const {id,family,revision,topic,secondary,origin,legal,day} = meta;
  assert([id,family,topic].every(text) && positive(revision) && Array.isArray(secondary) &&
    secondary.every(text) && new Set([topic,...secondary]).size === secondary.length+1 &&
    typeof legal === "boolean","identity");
  if (legal || rules.profile.subject === "law")
    assert(date(day) && day === rules.profile.legal_reference_day && day <= rules.profile.session,"legal");
  else assert(day === null,"unexpected legal date");
  const kind = {A:"source",C:"modified",D:"original"}[mode];
  assert(typeof kind === "string" && origin.kind === kind,"origin");
  if (kind === "original") {
    assert(Object.keys(origin).length === 1,"original");
    return null;
  }
  assert(origin.sitting === rules.sitting && origin.position === slot.section+slot.number &&
    origin.status === "synthetic-match" && text(origin.item),"source");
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

function allowed(m,key) {
  return m?.state === "synthetic-ready" && components.every(component =>
    ["rights","specialist"].every(gate=>{
      const r = m[gate]?.[component];
      return r?.decision === "synthetic-pass" && r.gate === gate && r.component === component &&
        r.target === key && r.version === m.versions[component] && text(r.evidence);
    }));
}

export function permitted(catalog,plan) {
  if (!plan.edition) return catalog.schema === 1 && plan.keys.every(k=>Object.hasOwn(catalog.members,k));
  return catalog.schema === 2 && [...catalog.courses,...catalog.retained].some(c=>same(c,plan.edition)) &&
    plan.keys.every((k,i)=>{
      const m = catalog.members[k];
      return allowed(m,k) && same(m.versions,plan.entries[i].versions) && same(m.binding,plan.entries[i].binding);
    });
}

export async function prepare(catalog,course,hash,load) {
  assert(catalog.schema === 2 && course && catalog.courses.includes(course),"course");
  const facts = summary(course);
  assert(Object.entries(facts).every(([k,v])=>course[k]===v),"summary");
  const rules = await fingerprint(course.rules);
  const entries = await Promise.all(course.keys.map(async (key,i)=>{
    const member = catalog.members[key];
    assert(allowed(member,key),"HOLD");
    const {binding,versions:parts} = member;
    const {meta,object} = binding;
    const slot = course.rules.slots[i];
    const source = provenance(meta,course.rules,slot,course.mode);
    assert(binding.rules === rules && binding.slot === slot.number &&
      await fingerprint(binding) === key,"stale");
    const q = await load(object);
    assert(q.number === slot.number && same(q.parts.map(p=>p.points),slot.points) &&
      q.parts.every(p=>p.choices.length===5 && positive(p.correct) && p.correct<=5 &&
        p.choices.every(c=>text(c.id)) && new Set(p.choices.map(c=>c.id)).size===5),"question");
    const computed = await versions(q,course.rules);
    assert(components.every(k=>parts[k]===computed[k]),"component");
    return {binding,versions:parts,source,id:meta.id,family:meta.family,order:q.parts.map(p=>p.choices.map(c=>c.id))};
  }));
  for (const field of ["id","family"])
    assert(new Set(entries.map(e=>e[field])).size===entries.length,"duplicate");
  assert(!catalog.enemies.some(pair=>pair.every(k=>course.keys.includes(k))),"enemy");
  return {edition:course,catalog:hash,entries,objects:entries.map(e=>e.binding.object),
    keys:course.keys,choices:course.choices,label:course.label,note:course.note,...facts};
}
