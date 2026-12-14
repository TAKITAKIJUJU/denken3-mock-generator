// Offline, owner-only C addendum. No credentials, network, approval issuance
// or deployment. Receipt pins MUST come from an independent trusted register,
// never from the author's archive. Input and output remain private.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,mkdir,writeFile} from "node:fs/promises";
import {resolve,join} from "node:path";
import {fileURLToPath} from "node:url";
import {isCanonicalTopic} from "./analysis.mjs";
import {canonicalBytes,fingerprint,prepare,summary,versions} from "./contracts.mjs";

const code=s=>typeof s==="string"&&s.length<=128&&s.trim()&&!/[\u0000-\u001f]/.test(s);
const hash=s=>typeof s==="string"&&/^[a-f0-9]{64}$/.test(s)&&!/^0+$/.test(s);
const text=s=>typeof s==="string"&&s.trim();
const day=s=>typeof s==="string"&&/^\d{4}-\d\d-\d\d$/.test(s)&&
  Number.isFinite(Date.parse(s))&&new Date(s).toISOString().startsWith(s);
const subjects={theory:"理論",power:"電力",law:"法規"};
const terms={annual:"通年",first:"上期",second:"下期"};
// The existing figure/formula sink expects pre-validated markup. Admit
// only a small, balanced grammar here (not arbitrary HTML/CSS or URLs).
const tags=new Set(("svg g line path rect circle ellipse polyline polygon text tspan title desc "+
  "table thead tbody th td tr caption math mrow mi mn mo mfrac msqrt msup msub msubsup mspace mtext mover").split(" "));
const attrs=new Set(("xmlns viewBox width height x y x1 x2 y1 y2 r rx ry cx cy stroke stroke-width fill "+
  "stroke-dasharray stroke-linecap stroke-linejoin points d text-anchor font-size font-weight "+
  "transform role aria-label scope rowspan colspan display stretchy mathvariant fence separator form").split(" "));
function asset(s){
  if(s==="")return true;
  if(typeof s!=="string"||s.length>524288||!/^<(svg|table|math)[ >]/.test(s))return false;
  const stack=[];
  for(const part of s.split("<").slice(1)){
    const token=/^(\/?)([a-z]+)((?: [a-zA-Z-]+="[^"<>]*")*) *(\/?)>/.exec(part);
    if(!token||!tags.has(token[2]))return false;
    const [,close,name,properties,self]=token;
    for(const [,k,v] of properties.matchAll(/ ([a-zA-Z-]+)="([^"]*)"/g))
      if(!attrs.has(k)||/url|[&\\]/i.test(v)||(k==="xmlns"&&
         !["http://www.w3.org/2000/svg","http://www.w3.org/1998/Math/MathML"].includes(v)))return false;
    if(close){if(self||properties||stack.pop()!==name)return false;}
    else if(!self)stack.push(name);
  }
  return !stack.length;
}

async function checkedPacket(pkg,receipt,pin,now,readEvidence){
  assert(hash(pin)&&await fingerprint(receipt)===pin,"C: missing independent approval pin");
  const {rules,revision,frameSha,items,sourceDay}=pkg;
  const {profile,slots,sitting}=rules,subject=profile.subject;
  const packageSha=await fingerprint(pkg);
  assert(pkg.schema==="c-sitting-v1"&&receipt.schema==="c-approval-v1"&&
    receipt.scope==="owner-isolated-C"&&receipt.state==="active"&&
    receipt.packageSha===packageSha&&receipt.frameSha===frameSha&&
    hash(frameSha)&&frameSha===await fingerprint(rules)&&receipt.sitting===sitting&&
    receipt.revision===revision&&Number.isSafeInteger(revision)&&revision>0&&
    Number.isSafeInteger(receipt.until)&&receipt.until>now&&
    code(receipt.author)&&code(receipt.reviewer)&&receipt.author!==receipt.reviewer,
    "C: package, review or scope mismatch");
  // Opaque evidence references are not certificates. The independent,
  // out-of-band receipt binds exact evidence versions and this package.
  assert(["rights","blind","specialist","display","teaching","paper","answers","regulation",
    "errata",...(subject==="law"?["law"]:[])].every(k=>hash(receipt.evidence[k])),"C: missing evidence");
  for(const digest of new Set([...Object.values(receipt.evidence),...items.map(x=>x.evidence)])){
    assert(hash(digest)&&createHash("sha256").update(await readEvidence(digest)).digest("hex")===digest,
      "C: evidence missing or changed");
  }
  assert(items.length===slots.length&&items.length<=20&&profile.maximum===100&&
    (subject==="law"?day(sourceDay)&&sourceDay<=profile.session&&day(profile.legal_reference_day):
     sourceDay===null&&profile.legal_reference_day===null),"C: incomplete or unsupported");
  const label=subjects[subject]+" C · "+rules.year+"年度"+terms[rules.term]+" 改変 v"+revision;
  const course={mode:"C",rules,keys:[],shuffled:false,choices:[],label,
    note:"公表筆記の年度別改変版（固定）。当該回の出題構成。難易度は未校正。"+
      (sourceDay?"法令基準日：原典 "+sourceDay+" / 改変 "+profile.legal_reference_day+"。":"")};
  const members={},objects=new Map(),rows=[],seen=new Set();
  for(const [i,x] of items.entries()){
    const slot=slots[i],row={...x.row,number:String(x.row.number)};
    assert(x.subject===subject&&x.sitting===sitting&&x.source_paper===receipt.evidence.paper&&
      x.day===profile.legal_reference_day&&hash(x.evidence)&&code(x.id)&&code(x.occurrence)&&
      !seen.has(x.occurrence)&&code(x.skill)&&isCanonicalTopic(subject,x.topic)&&
      ["numeric","condition","inverse","structure","knowledge","law"].includes(x.change),"C: slot trace");
    seen.add(x.occurrence);
    assert(asset(row.figure)&&asset(row.solution_figure)&&row.parts.every(p=>
      text(p.prompt)&&typeof p.number==="string"&&asset(p.formula)&&p.choices.every(c=>asset(c.math))&&
      p.lines.length&&p.lines.every(text)&&p.rationales.length===5&&p.rationales.every(text)&&
      (!p.teaching||p.teaching.mathml.every(asset))&&
      (subject!=="law"||text(p.teaching?.basis)&&p.teaching.referenceDay===x.day)),"C: rendering or rationale");
    const meta={id:x.id,family:"C-"+x.occurrence,revision,
      origin:{kind:"modified",sitting,position:slot.section+slot.number,status:"official-written",
        item:x.occurrence,sourceVersion:x.source_paper,recipeVersion:packageSha},
      topic:x.topic,secondary:[x.skill],day:x.day,legal:subject==="law"};
    const object=await fingerprint(row);
    objects.set(object,row);
    const binding={object,meta,rules:frameSha,slot:slot.number},key=await fingerprint(binding);
    members[key]={binding,versions:await versions(row,rules),state:"owner-personal",scope:"official-written-educational"};
    course.keys.push(key);
    if(slot.group)course.choices.push(i);
    rows.push({row,meta});
  }
  Object.assign(course,summary(course));
  // Exercise the same display, grading, dependency and provenance checks
  // as a fixed schema-2 course, without adding another index/start path.
  const temp={schema:2,members,courses:[course],enemies:[]};
  await prepare(temp,course,packageSha,k=>objects.get(k),{ok:true,mode:"owner-personal",
    ownerMembers:new Map(Object.entries(members)),enforceDisplay:true});
  return {schema:"c-fixed-v1",packageSha,pin,revision,frameSha,rules,rows,label,note:course.note,
    choices:course.choices,maximum:course.maximum,seconds:course.seconds};
}

export async function cAddendum(base,admissions,readEvidence){
  assert(hash(base)&&Array.isArray(admissions)&&admissions.length>0,"C: private base and inputs required");
  const objects=new Map(),editions=[],seen=new Set(),versionsSeen=new Set();
  async function store(v){
    const bytes=canonicalBytes(v),digest=await fingerprint(v);
    assert(bytes.length<=524288,"C: packet too large");
    objects.set(digest,bytes);return digest;
  }
  const now=Math.floor(Date.now()/1000);
  for(const {pkg,receipt,pin} of admissions){
    const packet=await checkedPacket(pkg,receipt,pin,now,readEvidence);
    const {sitting,profile}=packet.rules;
    assert(!seen.has(sitting)&&!versionsSeen.has(packet.packageSha),"C: duplicate active sitting");
    seen.add(sitting);versionsSeen.add(packet.packageSha);
    editions.push({sitting,subject:profile.subject,label:packet.label,revision:packet.revision,
      key:packet.packageSha,approval:pin,until:receipt.until,object:await store(packet)});
  }
  const index={schema:"c-index-v1",base,editions};
  return {index,pin:await store(index),objects};
}

if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  const [base,dest,evidenceDir,...paths]=process.argv.slice(2);
  assert(paths.length&&paths.length%3===0,"BASE_SHA NEW_PRIVATE_DIR EVIDENCE_DIR PACKAGE RECEIPT TRUSTED_RECEIPT_SHA [...]");
  const json=async f=>JSON.parse(await readFile(f,"utf8")),inputs=[];
  for(let i=0;i<paths.length;i+=3)inputs.push({pkg:await json(paths[i]),receipt:await json(paths[i+1]),pin:paths[i+2]});
  const {pin,objects}=await cAddendum(base,inputs,k=>readFile(join(evidenceDir,k)));
  await mkdir(dest,{mode:0o700});
  for(const [k,b] of objects)await writeFile(join(dest,k),b,{flag:"wx",mode:0o600});
  await writeFile(join(dest,"c-index.sha256"),pin+"\n",{flag:"wx",mode:0o600});
  console.log("C isolated candidates:",inputs.length,"(unpublished)");
}
