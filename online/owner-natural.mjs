// Fixed original forms for one authenticated owner's personal study only.
// This is not an independent editorial/difficulty admission; it grants no
// guest, generic generation, distribution or bank-reuse permission.
import {fingerprint,provenance,requireDisplay,requireTwoWay,summary} from "./contracts.mjs";

const purpose="denken3-route1-personal-release-v1";
const subjects=["theory","power"];
const digest=s=>typeof s==="string"&&/^[0-9a-f]{64}$/.test(s)&&!/^0+$/.test(s);
const valid=x=>{if(!x)throw new RangeError("owner form unavailable");};
const shape=(x,keys)=>x&&typeof x==="object"&&!Array.isArray(x)&&
  Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const alive=t=>Number.isSafeInteger(t)&&t>Math.floor(Date.now()/1000);
const ordinal=n=>Number.isInteger(n)&&n>=1&&n<=3;
const label=(s,f)=>(s==="theory"?"理論":"電力")+"・過去問傾向の自然再現模試 第"+f+"回";

export function ownerNaturalMockReleases(owner,pin,raw){
  if(owner?.personal?.purpose!=="denken3-owner-only-v1"||!digest(pin)||typeof raw!=="string"||raw.length>4096)return {};
  try{
    const envelope=JSON.parse(raw);
    valid(shape(envelope,["schema","catalog","zipSha256","releases"])&&envelope.schema===purpose&&
      envelope.catalog===pin&&digest(envelope.zipSha256)&&shape(envelope.releases,subjects));
    const out={};
    for(const subject of subjects){
      const x=envelope.releases[subject];
      valid(shape(x,["manifest","admission","until","forms"])&&digest(x.manifest)&&digest(x.admission)&&
        x.manifest!==x.admission&&x.forms===3&&alive(x.until));
      out[subject]={...x,catalog:pin,zipSha256:envelope.zipSha256,subject};
    }
    valid(new Set(subjects.flatMap(s=>[out[s].manifest,out[s].admission])).size===4);
    return out;
  }catch{return {};}
}

async function readIndex({load,release,subject,rules}){
  valid(release?.subject===subject&&subjects.includes(subject)&&alive(release.until)&&rules?.profile?.subject===subject);
  const [m,g,rh]=await Promise.all([load(release.manifest),load(release.admission),fingerprint(rules)]);
  // load is the existing raw-byte SHA-checked private CAS reader, not fetch.
  valid([m,g].every(x=>x?.purpose===purpose&&x.subject===subject&&x.catalog===release.catalog&&
    x.zipSha256===release.zipSha256&&x.rules===rh));
  valid(shape(g,["purpose","scope","independentEditorialApproval","catalog","subject","rules","zipSha256","manifest","until"])&&
    g.scope==="owner-personal-only"&&g.independentEditorialApproval===false&&
    g.until===release.until&&g.manifest===release.manifest);
  valid(shape(m,["purpose","catalog","subject","rules","zipSha256","forms"])&&
    Array.isArray(m.forms)&&m.forms.length===3&&m.forms.every((f,i)=>shape(f,["id","digests"])&&
      f.id===subject+"-original-form-"+(i+1)&&Array.isArray(f.digests)&&
      f.digests.length===(subject==="theory"?18:17)&&f.digests.length===rules.slots.length&&f.digests.every(digest)));
  const ds=m.forms.flatMap(f=>f.digests);
  valid(new Set(ds).size===ds.length);
  return m.forms;
}

export async function ownerNaturalOffers({catalog,releases,load}){
  const bySubject=await Promise.all(subjects.map(async subject=>{
    try{
      const rules=catalog.courses.find(c=>c.mode==="D"&&c.rules.profile.subject===subject)?.rules;
      const forms=await readIndex({load,release:releases[subject],subject,rules});
      const choices=rules.slots.flatMap((slot,i)=>slot.group?[i]:[]);
      return forms.map(({digests},i)=>({subject,form:i+1,kind:"original",label:label(subject,i+1),
        ...summary({rules,keys:digests,choices,shuffled:false})}));
    }catch{return [];}
  }));
  return bySubject.flat();
}

export async function readOwnerNaturalForm({load,release,subject,rules,form}){
  valid(ordinal(form));
  const index=await readIndex({load,release,subject,rules}), digests=index[form-1].digests;
  const rows=[];
  for(let i=0;i<digests.length;i+=4)rows.push(...await Promise.all(digests.slice(i,i+4).map(load)));
  for(const [i,packet] of rows.entries()){
    valid(shape(packet,["row","meta"]));
    const {row,meta}=packet,slot=rules.slots[i];
    valid(meta?.origin?.kind==="original"&&meta.legal===false&&row?.number===slot.number&&
      Array.isArray(row.parts)&&row.parts.length===slot.points.length);
    provenance(meta,rules,slot,"D",{ok:true,mode:"owner-personal"});
    for(const [j,p] of row.parts.entries()){
      valid(p.points===slot.points[j]&&Array.isArray(p.choices)&&p.choices.length===5&&
        p.choices.every(c=>typeof c.id==="string"&&c.id.length>0)&&new Set(p.choices.map(c=>c.id)).size===5&&
        Array.isArray(p.lines)&&p.lines.length>0&&p.lines.every(s=>typeof s==="string"&&s.trim())&&
        Array.isArray(p.rationales)&&p.rationales.length===5&&p.rationales.every(s=>typeof s==="string"&&s.trim()));
      requireTwoWay(p.explanation2way,p.correct-1,"calculation");
    }
    requireDisplay(row,"original",{enforceDisplay:true});
  }
  valid(["id","family"].every(key=>new Set(rows.map(x=>x.meta[key])).size===rows.length));
  return {rows,digests};
}

export async function makeOwnerNaturalPlan(args){
  const {rules,subject,form,release}=args;
  const {rows,digests}=await readOwnerNaturalForm(args);
  const choices=rules.slots.flatMap((s,i)=>s.group?[i]:[]),keys=[...digests];
  const edition={mode:"D",rules,keys,choices,shuffled:false};
  const entries=rows.map(({row,meta})=>({binding:{meta,slot:row.number},id:meta.id,family:meta.family,source:null,
    order:row.parts.map(p=>p.choices.map(c=>c.id))}));
  const s=summary(edition);
  valid(s.maximum===100&&s.seconds===5400&&s.graded===20&&s.listed===(subject==="theory"?22:20));
  return {authorization:"owner-personal",ownerNatural:{form,manifest:release.manifest,admission:release.admission},
    catalog:release.catalog,edition,entries,keys,choices,label:label(subject,form),
    note:"本人の個人学習用です。公開筆記の傾向を参考にした独自作問で、本試験と同じ難易度を保証するものではありません。",...s};
}

// A separate, opt-in authorization and byte namespace. Old Route 1 releases
// and their existing plans never fall through to this reader.
export const v26Purpose="denken3-v26-personal-release-v1";
export const v26Variant="natural-mock-v26";
const v26Subjects=[...subjects,"law"];
export const ownerNaturalV26Offset=subject=>subject==="law"?0:3;
const v26Label=(subject,f)=>(subject==="law"?"法規":subject==="theory"?"理論":"電力")+
  "・過去問傾向の自然再現模試 第"+f+"回（v2.6）";
const v26Date="2026-04-01";
const lawRules={
  year:2026,term:"annual",sitting:"law:2026:annual",
  profile:{id:"law-v26-original",revision:1,subject:"law",session:v26Date,minutes:65,
    paper_url:"urn:internal:original-no-official-paper",answers_url:"urn:internal:original-no-official-key",
    rules_state:"recorded-topic-and-scoring",legal_reference_day:v26Date,
    a:Array(10).fill(6),required_b:[[6,7],[6,7],[7,7]],optional_b:[],maximum:100},
  slots:[...Array.from({length:10},(_,i)=>({number:String(i+1),section:"A",group:null,points:[6]})),
    ...[[6,7],[6,7],[7,7]].map((points,i)=>({number:String(11+i),section:"B",group:null,points}))],
};
export function ownerNaturalV26Rules(catalog,subject){
  if(subject==="law")return structuredClone(lawRules);
  return subjects.includes(subject)?catalog?.courses?.find(c=>c.mode==="D"&&c.rules?.profile?.subject===subject)?.rules:undefined;
}
export function ownerNaturalV26Releases(owner,pin,raw){
  if(owner?.personal?.purpose!=="denken3-owner-only-v1"||!digest(pin)||typeof raw!=="string"||raw.length>4096)return {};
  try{
    const e=JSON.parse(raw), names=Object.keys(e?.releases??{});
    valid(shape(e,["schema","catalog","zipSha256","releases"])&&e.schema===v26Purpose&&e.catalog===pin&&
      digest(e.zipSha256)&&names.length>0&&names.every(s=>v26Subjects.includes(s))&&shape(e.releases,names));
    const out={};
    for(const subject of names){
      const x=e.releases[subject];
      const replacement=Object.hasOwn(x??{},"replacesRoute1");
      const resume=Object.hasOwn(x??{},"resume");
      if(resume)valid(shape(x.resume,["manifest","admission","until"])&&digest(x.resume.manifest)&&
        digest(x.resume.admission)&&Number.isSafeInteger(x.resume.until)&&x.resume.until>0);
      valid(shape(x,["manifest","admission","until","forms",...(replacement?["replacesRoute1"]:[]),
        ...(resume?["resume"]:[])])&&
        (!replacement||subject!=="law"&&x.replacesRoute1===true)&&digest(x.manifest)&&digest(x.admission)&&
        Number.isSafeInteger(x.forms)&&x.forms>=1&&x.forms<=12&&alive(x.until));
      out[subject]={...x,subject,catalog:pin,zipSha256:e.zipSha256};
    }
    valid(new Set(names.flatMap(s=>[out[s].manifest,out[s].admission])).size===2*names.length);
    return out;
  }catch{return {};}
}
async function readV26Index({load,release,subject,rules}){
  valid(v26Subjects.includes(subject)&&release?.subject===subject&&alive(release.until)&&rules?.profile?.subject===subject);
  const [m,g,rh]=await Promise.all([load(release.manifest),load(release.admission),fingerprint(rules)]);
  valid([m,g].every(x=>x?.purpose===v26Purpose&&x.subject===subject&&x.catalog===release.catalog&&
    x.zipSha256===release.zipSha256&&x.rules===rh));
  const replacing=release.replacesRoute1===true;
  valid(shape(g,["purpose","scope","independentEditorialApproval","catalog","subject","rules","zipSha256","manifest","until",
    ...(replacing?["replacesRoute1"]:[])])&&(!replacing||g.replacesRoute1===true)&&
    g.scope==="owner-personal-only"&&g.independentEditorialApproval===false&&
    g.until===release.until&&g.manifest===release.manifest);
  valid(shape(m,["purpose","catalog","subject","rules","zipSha256","forms"])&&
    Array.isArray(m.forms)&&m.forms.length===release.forms&&m.forms.every((f,i)=>shape(f,["id","digests"])&&
      f.id===subject+"-v26-form-"+(i+1)&&Array.isArray(f.digests)&&
      f.digests.length===rules.slots.length&&f.digests.every(digest)));
  const ds=m.forms.flatMap(f=>f.digests);
  valid(new Set(ds).size===ds.length);
  return m.forms;
}
export async function ownerNaturalV26Offers({catalog,releases,load}){
  return (await Promise.all(v26Subjects.map(async subject=>{
    try{
      const rules=ownerNaturalV26Rules(catalog,subject);
      const forms=await readV26Index({load,release:releases[subject],subject,rules});
      const choices=rules.slots.flatMap((slot,i)=>slot.group?[i]:[]);
      return forms.map(({digests},i)=>{
        const form=i+1+ownerNaturalV26Offset(subject);
        return {subject,form,kind:"original",variant:v26Variant,label:v26Label(subject,form),
          ...summary({rules,keys:digests,choices,shuffled:false})};
      });
    }catch{return [];}
  }))).flat();
}
const nonempty=s=>typeof s==="string"&&Boolean(s.trim())&&s.length<=1200;
function requireV26Evidence(meta,subject,slot,kind){
  if(subject!=="law")return;
  // Structural validation only. The verified source and its applicability
  // must have been checked by a reviewer before issuing the owner grant.
  const e=meta.evidence,wanted=slot.section==="A"?{statutes:"statute",technical_standards:"interpretation"}[meta.topic]:
    meta.topic==="facility_management"?"principle":null;
  valid(wanted&&(slot.section==="A"?kind==="knowledge":kind==="calculation")&&
    shape(e,["kind","publication","locator","version","as_of","excerpt","scope","reviewer","status"])&&
    Object.values(e).every(nonempty)&&wanted===e.kind&&e.as_of===v26Date&&e.status==="verified");
}

// This release accepts only the raw output vocabulary from the fixed SVG
// projector. The learner renderer deliberately does not parse arbitrary HTML.
// Do not admit URLs, embedded images, event handlers or namespace escapes.
const svgAttrs=new Set("viewBox width height role aria-label x y dx dy x1 y1 x2 y2 cx cy rx ry r d points transform text-anchor dominant-baseline font-family font-size font-weight fill stroke stroke-width stroke-linecap stroke-linejoin stroke-dasharray".split(" "));
const svgTags=new Set("svg g path circle polygon polyline line rect text tspan title desc ellipse".split(" "));
function validV26SVG(svg){
  if(svg==="")return true;
  if(typeof svg!=="string"||svg.length>524288)return false;
  const tokens=svg.match(/<[^<>]+>|[^<>]+/gu);
  if(!tokens||tokens.join("")!==svg)return false;
  const stack=[];
  let root=false;
  for(const token of tokens){
    if(token[0]!=="<"){
      if((!stack.length&&token.trim())||/[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(token))return false;
      continue;
    }
    const close=/^<\/([a-z]+)>$/u.exec(token);
    if(close){
      if(stack.pop()!==close[1])return false;
      continue;
    }
    const open=/^<([a-z]+)((?:\s+[a-zA-Z][a-zA-Z0-9-]*="[^"<>]*")*)\s*(\/?)>$/u.exec(token);
    if(!open||!svgTags.has(open[1]))return false;
    const [,tag,attributes,selfClose]=open;
    if(!stack.length){
      if(root||tag!=="svg"||selfClose)return false;
      root=true;
    }else if(tag==="svg")return false;
    const names=new Set();
    for(const [,k,v] of attributes.matchAll(/\s+([a-zA-Z][a-zA-Z0-9-]*)="([^"<>]*)"/gu)){
      if(names.has(k))return false;
      names.add(k);
      if(k==="xmlns"){
        if(tag!=="svg"||v!=="http://www.w3.org/2000/svg")return false;
      }else if(!svgAttrs.has(k)||v.includes(String.fromCharCode(92))||/url\s*\(|[{}]|:\/\/|[\x00-\x1f]/iu.test(v)||
        /&(?!(?:amp|quot|apos|lt|gt);)/u.test(v)||
        (["fill","stroke"].includes(k)&&!/^(?:#[0-9a-f]{3,8}|black|white|none|currentColor)$/iu.test(v)))return false;
    }
    if(tag==="svg"&&(!names.has("xmlns")||!names.has("viewBox")))return false;
    if(!selfClose)stack.push(tag);
  }
  return root&&!stack.length;
}
export async function readOwnerNaturalV26Form({load,release,subject,rules,form}){
  const n=form-ownerNaturalV26Offset(subject);
  valid(Number.isSafeInteger(form)&&n>=1&&n<=(release?.forms??0));
  const index=await readV26Index({load,release,subject,rules}),digests=index[n-1].digests;
  const rows=[];
  for(let i=0;i<digests.length;i+=4)rows.push(...await Promise.all(digests.slice(i,i+4).map(load)));
  for(const [i,packet] of rows.entries()){
    valid(shape(packet,["row","meta"]));
    const {row,meta}=packet,slot=rules.slots[i];
    valid(meta?.origin?.kind==="original"&&meta.legal===(subject==="law")&&row?.number===slot.number&&
      validV26SVG(row.figure)&&validV26SVG(row.solution_figure)&&
      Array.isArray(row.parts)&&row.parts.length===slot.points.length);
    provenance(meta,rules,slot,"D",{ok:true,mode:"owner-personal"});
    for(const [j,p] of row.parts.entries()){
      const kind=p.explanation2way?.kind;
      valid(["calculation","knowledge"].includes(kind)&&(slot.section!=="B"||kind==="calculation")&&
        p.points===slot.points[j]&&
        p.formula===""&&Array.isArray(p.choices)&&p.choices.length===5&&
        p.choices.every(c=>nonempty(c.id)&&typeof c.text==="string"&&(nonempty(c.text)||p.columns?.length)&&c.math==="")&&
        new Set(p.choices.map(c=>c.id)).size===5&&Number.isSafeInteger(p.correct)&&
        Array.isArray(p.lines)&&p.lines.length>0&&p.lines.every(nonempty)&&
        Array.isArray(p.rationales)&&p.rationales.length===5&&p.rationales.every(nonempty));
      requireV26Evidence(meta,subject,slot,kind);
      requireTwoWay(p.explanation2way,p.correct-1,kind);
    }
    requireDisplay(row,"original",{enforceDisplay:true});
  }
  valid(["id","family"].every(key=>new Set(rows.map(x=>x.meta[key])).size===rows.length));
  if(subject==="theory"){
    // Existing calculation-only sittings remain valid. CP27's reviewed
    // blueprint allows exactly 4–5 A knowledge questions, never knowledge in B.
    const count=rows.slice(0,14).filter(p=>p.row.parts[0].explanation2way.kind==="knowledge").length;
    valid(count===0||count===4||count===5);
  }
  if(subject==="law"){
    const a=rows.slice(0,10), n=a.filter(p=>p.meta.topic==="statutes").length;
    valid(n>=2&&n<=8&&a.filter(p=>p.meta.topic==="technical_standards").length===10-n);
  }
  return {rows,digests};
}
export async function makeOwnerNaturalV26Plan(args){
  const {rules,subject,form,release}=args;
  const {rows,digests}=await readOwnerNaturalV26Form(args);
  const choices=rules.slots.flatMap((s,i)=>s.group?[i]:[]),keys=[...digests];
  const edition={mode:"D",rules,keys,choices,shuffled:false};
  const entries=rows.map(({row,meta})=>({binding:{meta,slot:row.number},id:meta.id,family:meta.family,source:null,
    order:row.parts.map(p=>p.choices.map(c=>c.id))}));
  const s=summary(edition),law=subject==="law";
  valid(s.maximum===100&&s.seconds===(law?3900:5400)&&s.graded===(law?16:20)&&s.listed===(subject==="theory"?22:law?16:20));
  return {authorization:"owner-personal",ownerNatural:{version:"v26",form,manifest:release.manifest,admission:release.admission},
    catalog:release.catalog,edition,entries,keys,choices,label:v26Label(subject,form),
    note:"本人の個人学習用です。公開筆記の傾向を参考にした独自作問で、本試験と同じ難易度を保証するものではありません。",...s};
}

// Fixed calculation sets have their own CAS prefix and grant. Never accept
// a bank member, a natural form or a client-provided digest as a selector.
export const practiceVariant="owner-calculation-v1";
export const practicePrefix="cbt/calculation-owner/v1/";
export const practiceTopics={
  theory:{electronics:"電子回路",ac:"単相交流",electrostatics:"静電気",magnetism:"電磁気",
    dc:"直流回路・過渡現象",three_phase:"三相交流",measurement:"電気計測"},
  power:{hydro:"水力発電",thermal:"火力発電",substation:"変電",transmission:"送電",distribution:"配電",protection:"保護・調相"},
  law:{facility_management:"電気施設管理",demand_control:"需要管理",facility_efficiency:"設備効率・力率改善"}
};
export function practiceRegistry(owner,catalog,config){
  const registry=new Map();
  if(!config)return registry;
  try{
    valid(shape(config,["schema","catalog","scope","sourceSha256","sets","until"])&&
      owner.personal?.purpose==="denken3-owner-only-v1"&&digest(catalog)&&config.catalog===catalog&&
      config.schema===practiceVariant&&config.scope==="owner-personal-only"&&digest(config.sourceSha256)&&
      alive(config.until)&&Array.isArray(config.sets)&&config.sets.length>0&&config.sets.length<=48);
    for(const [i,set] of config.sets.entries()){
      const {subject,domain,key}=set;
      const inherited=Object.hasOwn(set,"sourceSha256");
      valid((inherited?shape(set,["subject","domain","key","sourceSha256"])&&digest(set.sourceSha256):
        shape(set,["subject","domain","key"]))&&digest(key)&&!registry.has(key)&&
        v26Subjects.includes(subject)&&Object.hasOwn(practiceTopics[subject],domain));
      const topic=practiceTopics[subject][domain];
      registry.set(key,{...set,topic,catalog,until:config.until,sourceSha256:set.sourceSha256??config.sourceSha256,form:i+1,
        label:({theory:"理論",power:"電力",law:"法規"})[subject]+"・"+topic+" 第"+
          (1+Array.from(registry.values()).filter(x=>x.subject===subject&&x.domain===domain).length)+"セット"});
    }
    return registry;
  }catch{return new Map();}
}

function practiceEdition(set){
  const {subject,key}=set,points=subject==="law"?6:5;
  const rules=structuredClone(lawRules);
  rules.sitting=subject+":2026:annual";
  Object.assign(rules.profile,{id:"owner-calculation-"+subject,subject,minutes:15,
    legal_reference_day:subject==="law"?v26Date:null,maximum:5*points,a:Array(5).fill(points),required_b:[]});
  rules.slots=rules.slots.slice(0,5).map(slot=>({...slot,points:[points]}));
  return {mode:"E",rules,choices:[],shuffled:false,keys:rules.slots.map(s=>key+"."+s.number)};
}

export function practiceOffers(registry){
  return [...registry.values()].map(set=>({subject:set.subject,topic:set.topic,label:set.label,
    form:set.form,kind:"topic",variant:practiceVariant,...summary(practiceEdition(set))}));
}

export async function readPractice(set,load){
  valid(set&&alive(set.until));
  const packet=await load(set.key);
  valid(shape(packet,["schema","catalog","subject","domain","day","sourceSha256","rows"])&&
    packet.schema===practiceVariant&&packet.catalog===set.catalog&&packet.subject===set.subject&&
    packet.sourceSha256===set.sourceSha256&&packet.domain===set.domain&&
    packet.day===(set.subject==="law"?v26Date:null)&&Array.isArray(packet.rows)&&packet.rows.length===5);
  const edition=practiceEdition(set);
  const nonempty=x=>typeof x==="string"&&x.trim().length>0;
  const entries=packet.rows.map(({meta,row},i)=>{
    const slot=edition.rules.slots[i],p=row.parts[0];
    provenance(meta,edition.rules,slot,"E",{ok:true,mode:"owner-personal"});
    valid(validV26SVG(row.figure)&&validV26SVG(row.solution_figure)&&meta.origin.kind==="original"&&meta.topic===set.domain&&
      meta.day===packet.day&&meta.legal===(set.subject==="law")&&row.number===slot.number&&
      nonempty(row.stem)&&row.parts.length===1&&p.points===slot.points[0]&&
      Number.isSafeInteger(p.correct)&&p.formula===""&&p.choices.length===5&&
      new Set(p.choices.map(c=>c.id)).size===5&&p.choices.every(c=>nonempty(c.id)&&nonempty(c.text)&&c.math==="")&&
      p.rationales.length===5&&p.rationales.every(nonempty)&&p.lines.length&&p.lines.every(nonempty));
    requireTwoWay(p.explanation2way,p.correct-1,"calculation");
    requireDisplay(row,"original",{enforceDisplay:true});
    return {binding:{meta,slot:slot.number},id:meta.id,family:meta.family,source:null,order:[p.choices.map(c=>c.id)]};
  });
  for(const k of ["id","family"])valid(new Set(entries.map(e=>e[k])).size===5);
  return {rows:packet.rows.map(x=>x.row),plan:{ownerPractice:set.key,authorization:"owner-personal",
    catalog:set.catalog,edition,entries,keys:edition.keys,choices:[],label:set.label,note:"本人専用の計算演習です。",...summary(edition)}};
}
