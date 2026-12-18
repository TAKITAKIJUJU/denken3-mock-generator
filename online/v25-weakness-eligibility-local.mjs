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
