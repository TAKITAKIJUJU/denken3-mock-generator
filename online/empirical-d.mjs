// Offline/preflight selector for measured written-paper profiles. Not imported
// by the live Worker: independent evidence and bank admission are prerequisites.
const kinds=["R0","R1","R2","N"];
const tokens=["R0","R1","R2a","R2b","R2c","N"];
const category=t=>t.startsWith("R2")?"R2":t;
const token=s=>s.category==="R2"?s.subtype:s.category;
const alternatives=s=>s.category==="U"?s.allowed:[token(s)];
const bounds=(slots,labels,convert=x=>x)=>{
  const zero=()=>({count:0,points:0});
  const result=Object.fromEntries(labels.map(t=>[t,{min:zero(),max:zero()}]));
  for(const s of slots){
    const alternativesHere=new Set(alternatives(s).map(convert));
    const pts=s.points.reduce((a,b)=>a+b,0);
    for(const c of alternativesHere){
      if(!Object.hasOwn(result,c))continue;
      result[c].max.count++;result[c].max.points+=pts;
      if(alternativesHere.size===1){result[c].min.count++;result[c].min.points+=pts;}
    }
  }
  return result;
};
const measureBounds=slots=>({
  categories:bounds(slots,kinds,category),subtypes:bounds(slots,tokens),
  reused:bounds(slots,["reused"],t=>t==="N"?"N":"reused").reused,
});
const sha=/^[a-f0-9]{64}$/;
const add=(counts,key,n)=>{counts[key]=(counts[key]||0)+n;};
const secondary=s=>Array.isArray(s.secondary)&&s.secondary.every(source)&&
  new Set(s.secondary).size===s.secondary.length&&!s.secondary.includes(s.topic);
export const profileKey=s=>JSON.stringify([s.section,s.group?"choice":"required",s.points,
  s.category,s.subtype??null,s.demand,s.topic,Array.isArray(s.secondary)?[...s.secondary].sort():null]);
const policy={R0:"source",R1:"modified",R2:"modified",N:"original"};
const source=k=>typeof k==="string" && k.length>0;
const official=url=>/^https:\/\/(?:www|www01)\.shiken\.or\.jp\//.test(url||"");
const supported=s=>["theory","power","law"].includes(s);
const studied=s=>["calculation","knowledge","mixed"].includes(s);
const reject=(reason)=>({stage:"insufficient",reason});
const day=s=>typeof s==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&
  Number.isFinite(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s;

export function measureProfile(p,rules) {
  const subject=rules?.profile?.subject;
  if(!supported(subject)||p?.subject!==subject||!source(p.id)||!["verified","bounded"].includes(p.state)||
    !sha.test(p.evidence||"")||!official(p.paper)||!official(p.answers)||
    !day(p.sittingDay)||!source(p.comparison)||p.seconds!==rules.profile.minutes*60||
    !Array.isArray(p.slots)||p.slots.length!==rules.slots.length)return null;
  if(subject==="law"&&(!day(p.observedLegalAsOf)||p.observedLegalAsOf>p.sittingDay))return null;
  const counts={},displayedPoints={},requiredPoints={},choicePoints={},joint={},topics=Object.create(null),demands={};
  const groups=new Set();let unknown=0;
  for(const [i,s] of p.slots.entries()){
    const ref=rules.slots[i];
    if(s.number!==ref.number||s.section!==ref.section||(s.group??null)!==(ref.group??null)||
      JSON.stringify(s.points)!==JSON.stringify(ref.points)||
      !([...kinds,"U"].includes(s.category))||!studied(s.demand)||!source(s.topic)||!source(s.skill)||!secondary(s)||
      !sha.test(s.evidence||""))return null;
    if(s.category==="U"){
      if(p.state!=="bounded"||s.confirmed!==false||!source(s.holdReason)||s.subtype!=null||
        !Array.isArray(s.allowed)||!s.allowed.length||new Set(s.allowed).size!==s.allowed.length||
        s.allowed.some(t=>!tokens.includes(t)))return null;
      unknown++;
    }else if(s.confirmed!==true||s.allowed!==undefined||!tokens.includes(token(s))||
      (s.category!=="N"&&(!source(s.originRef)||!day(s.originDay)||s.originDay>=p.sittingDay))||
      (s.category!=="R2"&&s.subtype!=null))return null;
    const points=s.points.reduce((sum,v)=>sum+v,0);
    add(counts,s.category,1);add(displayedPoints,s.category,points);
    add(demands,s.demand,1);
    const topic=topics[s.topic]??={majors:0,points:0};
    topic.majors++;topic.points+=points;
    add(joint,profileKey(s),1);
    if(s.group){
      groups.add(s.group);
      choicePoints[s.number]={[s.category]:points};
    }else add(requiredPoints,s.category,points);
  }
  // Existing CBT contract: at most one optional group, choose exactly one.
  if(groups.size>1||(p.state==="bounded"&&(!unknown||unknown===p.slots.length)))return null;
  const required=Object.values(requiredPoints).reduce((a,b)=>a+b,0);
  if(groups.size===0 ? required!==rules.profile.maximum :
    Object.values(choicePoints).some(c=>required+Object.values(c)[0]!==rules.profile.maximum))return null;
  const requiredSlots=p.slots.filter(s=>!s.group);
  return {counts,displayedPoints,requiredPoints,choicePoints,joint,topics,demands,unknown,
    bounds:{displayed:measureBounds(p.slots),scoring:groups.size?
      Object.fromEntries(p.slots.filter(s=>s.group).map(s=>[s.number,measureBounds([...requiredSlots,s])])):
      {all:measureBounds(requiredSlots)}}};
}

function rng(seed){
  let s=seed>>>0;
  return ()=>{s=(Math.imul(1664525,s)+1013904223)>>>0;return s/2**32;};
}
function shuffle(rows,r){
  rows=rows.slice();
  for(let i=rows.length-1;i>0;i--){
    const j=Math.floor(r()*(i+1));[rows[i],rows[j]]=[rows[j],rows[i]];
  }
  return rows;
}

// `admitted` is supplied by an independent content/rights verifier, not by the
// candidate archive or client. Evidence must bind to an immutable version.
export function composeEmpiricalD({profiles,rules,candidates,admitted,seed,maxNodes=10000}) {
  if(!Array.isArray(profiles)||!Array.isArray(candidates)||!(admitted instanceof Map)||
     !Number.isSafeInteger(seed)||seed<0||seed>0xffffffff||
     !Number.isInteger(maxNodes)||maxNodes<1||maxNodes>100000)return reject("invalid_input");
  const validProfiles=profiles.filter(p=>measureProfile(p,rules));
  if(!validProfiles.length)return reject("profile_unverified");
  if(new Set(validProfiles.map(x=>x.id)).size!==validProfiles.length)return reject("duplicate_profile");
  const r=rng(seed);
  // Uniform over admitted real sittings. A different eligible profile is only
  // a declared alternative, never a silent substitution or manufactured average.
  const ordered=shuffle(validProfiles,r);
  // An exam that itself reused questions from many years is still one exam.
  // Never reassemble its complete original ancestry set under a new label.
  const originalSets=new Set(validProfiles.filter(p=>p.slots.every(s=>s.category==="R0"))
    .map(p=>JSON.stringify(p.slots.map(s=>s.originRef).sort())));
  const banks=new Map();
  for(const c of candidates){
    const proof=admitted.get(c.digest);
    if(!sha.test(c.digest||"")||!proof||proof.subject!==c.subject||proof.category!==c.category||
      proof.signature!==profileKey(c)||proof.targetNumber!==c.targetNumber||proof.skill!==c.skill||proof.origin!==c.origin||
      proof.originSitting!==c.originSitting||proof.originRef!==c.originRef||proof.originDay!==c.originDay||
      proof.legalAsOf!==c.legalAsOf||proof.id!==c.id||proof.family!==c.family||
      proof.origin!==policy[c.category]||proof.primaryVerified!==true||proof.keyVerified!==true||
      proof.ownerRights!==true||proof.displayVerified!==true||
      c.subject!==rules.profile.subject||!source(c.id)||!source(c.family)||
      (c.category!=="N"&&(!source(c.originRef)||!source(c.originSitting)||!day(c.originDay)))||
      (c.subject==="law"&&(!day(rules.profile.legal_reference_day)||c.legalAsOf!==rules.profile.legal_reference_day)))continue;
    if(!tokens.includes(token(c))||!secondary(c)||!studied(c.demand))continue;
    const k=profileKey(c)+"|"+c.skill;
    if(!banks.has(k))banks.set(k,[]);
    banks.get(k).push(c);
  }
  let nodes=0, exhausted=false;
  for(const p of ordered){
    const requirements=p.slots.map((s,i)=>({i,rows:shuffle(alternatives(s).flatMap(t=>{
      const k=profileKey({...s,category:category(t),subtype:category(t)==="R2"?t:null})+"|"+s.skill;
      return banks.get(k)||[];
    }).filter(c=>(c.targetNumber===undefined||c.targetNumber===s.number)&&(c.category==="N"||c.originDay<p.sittingDay)),r)}))
      .sort((a,b)=>a.rows.length-b.rows.length || a.i-b.i);
    if(requirements.some(x=>!x.rows.length))continue;
    const selected=new Array(p.slots.length);
    const ids=new Set(),families=new Set(),ancestors=new Set();
    function visit(i){
      if(++nodes>maxNodes){exhausted=true;return false;}
      if(i===requirements.length){
        return !selected.every(c=>c.originSitting&&c.originSitting===selected[0].originSitting)&&
          !(selected.every(c=>c.category==="R0") &&
            (originalSets.has(JSON.stringify(selected.map(c=>c.originRef).sort()))||
            (p.state==="bounded" && p.slots.every(s=>s.category==="U"||s.category==="R0") &&
              p.slots.filter(s=>s.category==="R0").every(s=>ancestors.has(s.originRef)))));
      }
      const {i:slot,rows}=requirements[i];
      for(const c of rows){
        if(ids.has(c.id)||families.has(c.family)||(c.originRef&&ancestors.has(c.originRef)))continue;
        ids.add(c.id);families.add(c.family);if(c.originRef)ancestors.add(c.originRef);
        selected[slot]=c;
        if(visit(i+1))return true;
        ids.delete(c.id);families.delete(c.family);if(c.originRef)ancestors.delete(c.originRef);
        if(exhausted)return false;
      }
      return false;
    }
    if(visit(0))return {stage:"ready",profileId:p.id,sampledProfileId:ordered[0].id,
      alternative:p!==ordered[0],rows:selected.map((c,i)=>({
        number:p.slots[i].number,id:c.id,family:c.family,digest:c.digest,category:c.category,
        subtype:c.subtype??null,subject:c.subject,legalAsOf:c.legalAsOf??null,
        origin:c.origin,originDay:c.originDay??null,originSitting:c.originSitting??null,originRef:c.originRef??null,
        section:c.section,group:c.group??null,points:[...c.points],demand:c.demand,topic:c.topic,
        secondary:[...c.secondary],skill:c.skill,
      })),measurement:measureProfile(p,rules),
      realized:(()=>{const slots=p.slots.map((s,i)=>({...s,category:selected[i].category,
        subtype:selected[i].subtype}));const required=slots.filter(s=>!s.group);
        return {displayed:measureBounds(slots),scoring:slots.some(s=>s.group)?
          Object.fromEntries(slots.filter(s=>s.group).map(s=>[s.number,measureBounds([...required,s])])):
          {all:measureBounds(required)}};
      })()};
    if(exhausted)return reject("search_budget");
  }
  return reject("verified_supply_insufficient");
}


// Resolve only selected content-addressed references; caller supplies the
// trusted, owner-scoped store. Never hydrate arbitrary inline candidate text.
export async function resolveEmpiricalRows(result,load,validate){
  if(result?.stage!=="ready"||!Array.isArray(result.rows)||!result.rows.length||
    typeof load!=="function"||typeof validate!=="function")throw new RangeError("invalid empirical selection");
  const accepted=[];
  for(const ref of result.rows){
    if(!sha.test(ref.digest||""))throw new RangeError("invalid item digest");
    const bytes=await load(ref.digest);
    if(!(bytes instanceof Uint8Array)||bytes.length<2||bytes.length>4*1024*1024)
      throw new RangeError("unavailable item");
    const checked=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),n=>n.toString(16).padStart(2,"0")).join("");
    if(checked!==ref.digest)throw new RangeError("item bytes differ from admission");
    const row=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
    if(await validate(row,ref)!==true)throw new RangeError("item contract mismatch");
    accepted.push(row);
  }
  return accepted;
}
