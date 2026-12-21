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
