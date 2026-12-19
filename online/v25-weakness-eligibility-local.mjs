// Offline candidate-purpose filter. Never imported by a runtime or approval reader.
// Two distinct artifacts are required besides the base exam/35 rows: the previously
// audited expansion receipt and the comparison full form with the mixed elective.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import {createHash} from "node:crypto";
const sha=b=>createHash("sha256").update(b).digest("hex");
const norm=s=>s.normalize("NFKC").replace(/\s+/gu,"");
// The preceding two-form audit consolidated these aliases: same physical family
// even when the target or wording differs. Do not use (kind,target) as an ID.
const familyOf=k=>["zener","shunt_regulator_load_transition"].includes(k)?"shunt_regulator":k;
const similar=(rows,refs)=>JSON.parse(execFileSync(process.env.PYTHON||"python3",["-c",[
  "import json,sys",
  "from denken3.engine_foundation.bank_corpus import max_similarity",
  "rows,refs=json.load(sys.stdin); print(json.dumps([max_similarity(s,tuple(refs)) for s in rows]))"
].join("\n")],{cwd:fileURLToPath(new URL("../",import.meta.url)),input:JSON.stringify([rows,refs]),encoding:"utf8"}));
export function remedialEligibility({exam,practice,expansion,mixedBytes,mixedSha256,secondBytes,secondSha256},compare=similar){
  assert(mixedBytes instanceof Uint8Array&&/^[0-9a-f]{64}$/.test(mixedSha256)&&sha(mixedBytes)===mixedSha256,"HOLD: mixed exam pin");
  assert(secondBytes instanceof Uint8Array&&/^[0-9a-f]{64}$/.test(secondSha256)&&sha(secondBytes)===secondSha256,"HOLD: second-form B comparator pin");
  const second=JSON.parse(Buffer.from(secondBytes).toString("utf8"));
  assert(Array.isArray(second)&&second.length===3&&new Set(second.map(q=>q.kind)).size===3&&
    second.every(q=>q.section==="B"&&typeof q.kind==="string"&&q.kind.length&&q.parts?.length===2&&q.parts.every(p=>
      typeof p.kind==="string"&&p.kind.length&&p.id&&p.case_fingerprint&&p.stem)),"HOLD: incomplete second-form B comparator");
  const mix=JSON.parse(Buffer.from(mixedBytes).toString("utf8"));
  assert(mix.schema===exam.schema&&mix.items.length===18&&mix.items[17].kind!==exam.items[17].kind,"HOLD: missing alternate elective");
  assert.deepEqual(mix.items.slice(0,17),exam.items.slice(0,17),"HOLD: active comparator drift");
  const conflicts=new Set(), other=new Set();
  for(const q of [...exam.items,...mix.items,...second]){
    conflicts.add(familyOf(q.kind));
    for(const p of q.parts){conflicts.add(familyOf(p.kind));other.add(p.id);other.add(p.case_fingerprint);other.add(norm(p.stem));}
  }
  const rows=[...practice.items,...expansion.items], counts=new Map();
  assert.equal(rows.length,35);
  for(const i of rows)counts.set(familyOf(i.kind),(counts.get(familyOf(i.kind))||0)+1);
  const refs=[mix.items[17],...second].flatMap(q=>q.parts.map(p=>[q.shared_stem,p.stem].filter(Boolean).join("\u241e")));
  const similarities=compare(rows.map(i=>i.stem),refs);
  assert(Array.isArray(similarities)&&similarities.length===rows.length&&similarities.every(s=>Number.isFinite(s)&&s>=0&&s<=100),"HOLD: similarity coverage");
  const selected=new Map(), stats={assessed:rows.length,conflict:0,repeatedFamily:0,unverified:0,qualified:0};
  for(const [index,i] of rows.entries()){
    if(similarities[index]>=92||conflicts.has(familyOf(i.kind))||[i.id,i.case_fingerprint,norm(i.stem)].some(v=>other.has(v))){stats.conflict++;continue;}
    if(counts.get(familyOf(i.kind))!==1){stats.repeatedFamily++;continue;}
    // Only the 25-row independently audited input carried a full per-domain
    // readiness, cross-mode and canonical-set receipt; no wider grant by default.
    if(!expansion.compilation.sets[i.domain]?.includes(i.id)||i.gates_passed!==true||i.status!=="candidate"||
        i.presentation!=="learner"||!Array.isArray(i.choices)||i.choices.length!==5||!Array.isArray(i.steps)||i.steps.length<1||
        !i.case_fingerprint||!i.stem||!i.svg){stats.unverified++;continue;}
    assert(!selected.has(i.id));selected.set(i.id,i.kind);stats.qualified++;
  }
  return {selected,stats,mixedSha256,secondSha256};
}

// Optional isolated follow-on. Independently pinned owner-side files are required;
// never populate the ordinary field-drill bucket from remedial-only candidates.
export function extendRemedial({base,exam,practice,expansion,mixedBytes,secondBytes,additional,secondA,learnerPacket,independent},compare=similar){
  const read=(v,label)=>{
    assert(v?.bytes instanceof Uint8Array&&/^[0-9a-f]{64}$/.test(v.pin)&&sha(v.bytes)===v.pin,"HOLD: "+label+" byte pin");
    return JSON.parse(Buffer.from(v.bytes).toString("utf8"));
  };
  const ext=read(additional,"remedial"),A=read(secondA,"complete second A");
  assert(Array.isArray(A)&&A.length===14&&new Set(A.map(g=>g.number)).size===14&&
    A.every(g=>Number.isInteger(g.number)&&g.number>=1&&g.number<=14&&g.section==="A"&&g.kind&&g.parts?.length===1&&
      g.parts.every(p=>p.kind&&p.id&&p.case_fingerprint&&p.stem)),"HOLD: second A coverage");
  assert(ext.schema==="isolated-remedial-extension/1"&&ext.scope==="local_only_no_registration"&&ext.subject==="theory"&&
    ext.presentation==="learner"&&ext.compilation?.status==="PASS","HOLD: remedial input");
  const all=ext.items, sets=ext.compilation.sets,ids=new Set(all.map(r=>r.id));
  assert.deepEqual(Object.keys(sets).sort(),["ac","electronics"]);
  const publicRows=read(learnerPacket,"learner packet"),blind=read(independent,"independent review");
  assert.deepEqual(publicRows,all.map(r=>({stem:r.stem,figure:r.svg,options:r.choices.map(c=>c.text)})),"HOLD: reviewed projection drift");
  assert(blind.independent_run_no_answer_access===true&&blind.learner_sha256===learnerPacket.pin,"HOLD: unrelated independent review");
  assert.deepEqual(blind.choice_ordinal_1based,all.map(r=>r.answer_index+1),"HOLD: independent answer mismatch");
  const entries=Object.entries(sets).flatMap(([domain,keys])=>{
    assert(Array.isArray(keys)&&keys.length>=3&&keys.length<=5,"HOLD: per-domain minimum");
    return keys.map(id=>{assert(all.some(r=>r.id===id&&r.domain===domain));return id;});
  });
  assert(ids.size===all.length&&new Set(entries).size===all.length&&entries.length===all.length&&ext.evidence?.length===all.length,"HOLD: item coverage");
  const old=[...practice.items,...expansion.items], allG=[...exam.items,...JSON.parse(Buffer.from(mixedBytes)).items,...JSON.parse(Buffer.from(secondBytes)),...A];
  const refs=gs=>gs.flatMap(q=>q.parts.map(p=>({family:[familyOf(q.kind),familyOf(p.kind)],id:p.id,fp:p.case_fingerprint,stem:p.stem,
    body:[q.shared_stem,p.stem].filter(Boolean).join("\u241e")})));
  const groups=refs(allG),aRefs=refs(A);
  const oldRefs=old.map(i=>({id:i.id,fp:i.case_fingerprint,stem:i.stem,body:i.stem,family:[familyOf(i.kind)]}));
  const paired=(r,ref)=>r.id===ref.id||r.case_fingerprint===ref.fp||norm(r.stem)===norm(ref.stem)||ref.family.includes(familyOf(r.kind));
  const scores=(a,r)=>{
    const s=compare(a.map(i=>i.stem),r.map(x=>x.body));assert(s.length===a.length&&s.every(v=>Number.isFinite(v)&&v>=0&&v<=100));
    return s;
  };
  const selected=new Map(base.selected),stats={...base.stats,secondAConflict:0,remedialAdded:0};
  const relevant=old.filter(r=>selected.has(r.id)),sA=scores(relevant,aRefs);
  relevant.forEach((r,i)=>{if(sA[i]>=92||aRefs.some(x=>paired(r,x))){selected.delete(r.id);stats.secondAConflict++;}});
  const comparator=[...groups,...oldRefs], s=scores(all,comparator),e=new Map(ext.evidence.map(x=>[x.id,x]));
  for(const [i,r] of all.entries()){
    const k=e.get(r.id);assert(k?.blindUnique===true&&k.pairwiseSeparated===true&&Number.isFinite(k.corpus)&&k.corpus>=0&&k.corpus<92&&
      r.gates_passed===true&&r.status==="candidate"&&r.presentation==="learner"&&typeof r.kind==="string"&&r.kind&&
      typeof r.id==="string"&&r.id&&typeof r.case_fingerprint==="string"&&r.case_fingerprint&&r.stem&&r.svg&&r.steps?.length&&r.choices?.length===5,
      "HOLD: independent receipt or display");
    const peers=all.filter(z=>z!==r).map(z=>({id:z.id,fp:z.case_fingerprint,stem:z.stem,body:z.stem,family:[familyOf(z.kind)]}));
    assert(s[i]<92&&scores([r],peers)[0]<92&&![...comparator,...peers].some(p=>paired(r,p)),"HOLD: physical/lexical duplicate");
    selected.set(r.id,r.kind);stats.remedialAdded++;
  }
  stats.qualified=selected.size;
  return {...base,stats,selected,additional:ext,secondAPin:secondA.pin,additionalPin:additional.pin};
}
