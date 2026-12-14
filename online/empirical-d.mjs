// Selector shared by private CBT and offline preflight. Only independently
// reviewed, pinned material is eligible. Written sittings are scenarios, not
// probabilities for the unpublished CBT bank.
const kinds=["R0","R1","R2","N"];
const tokens=["R0","R1","R2a","R2b","R2c","N"];
const category=t=>t.startsWith("R2")?"R2":t;
const token=s=>s.category==="R2"?s.subtype:s.category;
const validClass=s=>s.category==="R2"?["R2a","R2b","R2c"].includes(s.subtype):
  ["R0","R1","N"].includes(s.category)&&s.subtype==null;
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
const source=k=>typeof k==="string" && k.trim().length>0;
const official=url=>/^https:\/\/(?:www|www01)\.shiken\.or\.jp\//.test(url||"");
const supported=s=>["theory","power","law"].includes(s);
const studied=s=>["calculation","knowledge","mixed"].includes(s);
const reject=(reason)=>({stage:"insufficient",reason});
const day=s=>typeof s==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&
  Number.isFinite(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s;

export function measureProfile(p,rules) {
  const subject=rules?.profile?.subject;
  if(!Array.isArray(rules?.slots)||!supported(subject)||p?.subject!==subject||!source(p.id)||!["verified","bounded"].includes(p.state)||
    !sha.test(p.evidence||"")||!official(p.paper)||!official(p.answers)||
    !day(p.sittingDay)||!source(p.comparison)||p.seconds!==rules.profile.minutes*60||
    !Array.isArray(p.slots)||p.slots.length!==rules.slots.length)return null;
  if(subject==="law"&&(!day(p.observedLegalAsOf)||p.observedLegalAsOf>p.sittingDay))return null;
  const counts={},displayedPoints={},requiredPoints={},choicePoints={},joint={},topics=Object.create(null),demands={};
  const groups=new Set();let unknown=0;
  for(const [i,s] of p.slots.entries()){
    const ref=rules.slots[i];
    if(!s||!ref||s.number!==ref.number||s.section!==ref.section||(s.group??null)!==(ref.group??null)||
      JSON.stringify(s.points)!==JSON.stringify(ref.points)||
      !([...kinds,"U"].includes(s.category))||!studied(s.demand)||!source(s.topic)||!source(s.skill)||!secondary(s)||
      !sha.test(s.evidence||""))return null;
    if(s.category==="U"){
      if(p.state!=="bounded"||s.confirmed!==false||!source(s.holdReason)||s.subtype!=null||
        !Array.isArray(s.allowed)||!s.allowed.length||new Set(s.allowed).size!==s.allowed.length||
        s.allowed.some(t=>!tokens.includes(t)))return null;
      unknown++;
    }else if(s.confirmed!==true||s.allowed!==undefined||!validClass(s)||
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
  // Position-independent mixing of consecutive 32-bit test and request seeds.
  let s=seed>>>0;
  return ()=>{
    s=(s+0x9e3779b9)>>>0;
    let z=Math.imul(s^(s>>>16),0x21f0aaad);
    z=Math.imul(z^(z>>>15),0x735a2d97);
    return ((z^(z>>>15))>>>0)/2**32;
  };
}
function shuffle(rows,r){
  rows=rows.slice();
  for(let i=rows.length-1;i>0;i--){
    const j=Math.floor(r()*(i+1));[rows[i],rows[j]]=[rows[j],rows[i]];
  }
  return rows;
}

const scopedTo=(c,p)=>c.profileIds===undefined ||
  (Array.isArray(c.profileIds)&&c.profileIds.includes(p.id));
const applicable=(c,p,s)=>scopedTo(c,p)&&(c.group??null)===(s.group??null)&&
  (c.targetNumber===undefined||c.targetNumber===s.number)&&(c.category==="N"||c.originDay<p.sittingDay);
// For shortage routing on a trusted manifest only. This is NOT approval.
// Constrain each individual slot, including the R2 subtype and all secondary
// topics: matching totals alone does not imply a valid joint assignment.
export function matchesObservedSlot(c,p,s){
  if(!c||!p||!s||c.subject!==p.subject||!applicable(c,p,s)||!secondary(c)||
     !studied(c.demand)||!validClass(c)||!alternatives(s).includes(token(c))||
     c.skill!==s.skill||c.category!=="N"&&!day(c.originDay))return false;
  return profileKey(c)===profileKey({...s,category:c.category,subtype:c.subtype??null});
}
// Exact candidate + compact review binding. Profile scope and the union of
// independently established prior-paper links travel *together* in the pins.
// Old single-paper private releases are still checked under their old schema.
export function proofMatches(c,proof,rules){
  return !!(c&&proof&&sha.test(c.digest||"")&&proof.subject===c.subject&&proof.category===c.category&&
    (proof.digest===undefined||proof.digest===c.digest)&&proof.signature===profileKey(c)&&
    proof.targetNumber===c.targetNumber&&proof.skill===c.skill&&proof.origin===c.origin&&
    proof.originSitting===c.originSitting&&proof.originRef===c.originRef&&proof.originDay===c.originDay&&
    proof.legalAsOf===c.legalAsOf&&proof.id===c.id&&proof.family===c.family&&
    proof.ancestor===c.ancestor&&(c.ancestor===undefined||source(c.ancestor))&&
    (c.producer===undefined||proof.producer===c.producer)&&
    JSON.stringify(c.profileIds)===JSON.stringify(proof.profileIds)&&
    (c.profileIds===undefined||Array.isArray(c.profileIds)&&c.profileIds.length>0&&
      c.profileIds.every(source)&&new Set(c.profileIds).size===c.profileIds.length)&&
    proof.origin===policy[c.category]&&proof.primaryVerified===true&&proof.keyVerified===true&&
    proof.ownerRights===true&&proof.displayVerified===true&&
    c.subject===rules.profile.subject&&source(c.id)&&source(c.family)&&
    (c.category==="N" ? (!c.originRef&&!c.originDay&&!c.originSitting&&!c.ancestor) :
      source(c.originRef)&&source(c.originSitting)&&day(c.originDay))&&
    (c.subject!=="law"||day(rules.profile.legal_reference_day)&&c.legalAsOf===rules.profile.legal_reference_day)&&
    validClass(c)&&
    secondary(c)&&studied(c.demand)&&source(c.skill)&&source(c.topic));
}

// `admitted` is supplied by an independent content/rights verifier, not by the
// candidate archive or client. Evidence must bind to an immutable version.
export function composeEmpiricalD({profiles,rules,candidates,admitted,seed,maxNodes=10000,previousDigests=null,recentDigests=[],started=[]}) {
  if(!Array.isArray(profiles)||!Array.isArray(candidates)||!(admitted instanceof Map)||
     !Number.isSafeInteger(seed)||seed<0||seed>0xffffffff||
     !Number.isInteger(maxNodes)||maxNodes<1||maxNodes>100000)return reject("invalid_input");
  const validProfiles=profiles.filter(p=>measureProfile(p,rules));
  if(!validProfiles.length)return reject("profile_unverified");
  if(new Set(validProfiles.map(x=>x.id)).size!==validProfiles.length)return reject("duplicate_profile");
  const r=rng(seed),skipped=[];
  // No initial-unseen target, no uniform U allocation. Draw a scenario first;
  // within a slot only eligible reviewed items compete. A realized completion
  // of U is NEVER fed back as a new historical observation.
  // Uniform over admitted real sittings. A different eligible profile is only
  // a declared alternative, never a silent substitution or manufactured average.
  const ordered=shuffle(validProfiles,r);
  // An exam that itself reused questions from many years is still one exam.
  // Never reassemble its complete original ancestry set under a new label.
  const originalSets=new Set(validProfiles.filter(p=>p.slots.every(s=>s.category==="R0"))
    .map(p=>JSON.stringify(p.slots.map(s=>s.originRef).sort())));
  const banks=new Map();
  for(const c of candidates){
    if(!proofMatches(c,admitted.get(c?.digest),rules))continue;
    const k=profileKey(c)+"|"+c.skill;
    if(!banks.has(k))banks.set(k,[]);
    banks.get(k).push(c);
  }
  let nodes=0, exhausted=false;
  for(const p of ordered){
    const requirements=p.slots.map((s,i)=>({i,rows:shuffle(alternatives(s).flatMap(t=>{
      const k=profileKey({...s,category:category(t),subtype:category(t)==="R2"?t:null})+"|"+s.skill;
      return banks.get(k)||[];
    }).filter(c=>applicable(c,p,s)),r)}))
      .sort((a,b)=>a.rows.length-b.rows.length || a.i-b.i);
    if(requirements.some(x=>!x.rows.length)){
      skipped.push({profile:p.id,reason:"slot_supply"});
      continue;
    }
    const selected=new Array(p.slots.length);
    const ids=new Set(),families=new Set(),ancestors=new Set(),lineages=new Set();
    function visit(i,mustDiffer=false,prior=null){
      if(++nodes>maxNodes){exhausted=true;return false;}
      if(i===requirements.length){
        return !mustDiffer&&!selected.every(c=>c.originSitting&&c.originSitting===selected[0].originSitting)&&
          !(selected.every(c=>c.category==="R0") &&
            (originalSets.has(JSON.stringify(selected.map(c=>c.originRef).sort()))||
            (p.state==="bounded" && p.slots.every(s=>s.category==="U"||s.category==="R0") &&
              p.slots.filter(s=>s.category==="R0").every(s=>ancestors.has(s.originRef)))));
      }
      const {i:slot,rows}=requirements[i];
      for(const c of rows){
        if(prior&&token(c)!==token(prior[slot]))continue;
        if(ids.has(c.id)||families.has(c.family)||(c.originRef&&ancestors.has(c.originRef))||
          (c.ancestor&&lineages.has(c.ancestor)))continue;
        ids.add(c.id);families.add(c.family);if(c.originRef)ancestors.add(c.originRef);
        if(c.ancestor)lineages.add(c.ancestor);
        selected[slot]=c;
        const accepted=visit(i+1,mustDiffer&&c.digest===prior[slot].digest,prior);
        ids.delete(c.id);families.delete(c.family);if(c.originRef)ancestors.delete(c.originRef);
        if(c.ancestor)lineages.delete(c.ancestor);
        if(accepted)return true;
        if(exhausted)return false;
      }
      return false;
    }
    if(visit(0)){
      // Exact immediately preceding paper only. Do not change scenarios, U
      // realization, skill mix, or favor a higher proportion of unseen items.
      let repeat="none";
      if(Array.isArray(previousDigests)&&previousDigests.length===selected.length&&
         selected.every((x,i)=>x.digest===previousDigests[i])){
        const prior=selected.slice();
        if(visit(0,true,prior))repeat="avoided";
        else{
          prior.forEach((c,i)=>{selected[i]=c;});
          repeat=exhausted?"budget":"fixed-vector";
        }
      }
      // History is preference only, downstream of drawing the profile and
      // realizing the observed joint category vector. Keep the valid first
      // result if the independent, tightly bounded recency search runs out.
      const byDigest=new Map(candidates.filter(c=>proofMatches(c,admitted.get(c?.digest),rules)).map(c=>[c.digest,c]));
      const recent=Array.isArray(recentDigests)?recentDigests.slice(0,4):[];
      const seenId=new Set(),seenFamily=new Set(),seenOrigin=new Set(),seenAncestor=new Set();
      for(const suffix of recent){
        if(!Array.isArray(suffix)||suffix.length!==p.slots.length)continue;
        for(const d of suffix){
          const old=byDigest.get(d);
          if(!old)continue;
          seenId.add(old.id);seenFamily.add(old.family);
          if(old.originRef)seenOrigin.add(old.originRef);
          if(old.ancestor)seenAncestor.add(old.ancestor);
        }
      }
      // Keep actual starts independent of unstarted plan churn. These
      // owner-local observations affect only candidates in the same slot
      // and category. Never treat an absent lineage as an identity.
      for(const old of started){
        if(old.member)seenId.add(old.member);
        if(old.family)seenFamily.add(old.family);
        if(old.originRef)seenOrigin.add(old.originRef);
        if(old.ancestor)seenAncestor.add(old.ancestor);
      }
      const weight=c=>(seenFamily.has(c.family)||(c.originRef&&seenOrigin.has(c.originRef))||
        (c.ancestor&&seenAncestor.has(c.ancestor))?100:0)+(seenId.has(c.id)?1:0);
      const slotOptions=requirements.map(({i,rows})=>({i,rows:rows.filter(c=>token(c)===token(selected[i]))
        .map(c=>({c,w:weight(c)})).sort((a,b)=>a.w-b.w)}));
      const simpleBound=slotOptions.reduce((n,s)=>n+s.rows[0].w,0);
      let best=selected.slice(),bestCost=best.reduce((n,c)=>n+weight(c),0),recentNodes=0,recencyBudget=false;
      function prefer(i,cost){
        if(bestCost===simpleBound||cost>=bestCost)return;
        if(++recentNodes>Math.min(1000,maxNodes)){recencyBudget=true;return;}
        if(i===slotOptions.length){
          if(selected.every((c,j)=>c.digest===previousDigests?.[j])&&repeat==="avoided")return;
          if(selected.every(c=>c.originSitting&&c.originSitting===selected[0].originSitting))return;
          if(selected.every(c=>c.category==="R0")&&(originalSets.has(JSON.stringify(selected.map(c=>c.originRef).sort()))||
             (p.state==="bounded"&&p.slots.every(s=>s.category==="U"||s.category==="R0")&&
              p.slots.filter(s=>s.category==="R0").every(s=>ancestors.has(s.originRef)))))return;
          best=selected.slice();bestCost=cost;return;
        }
        const {i:slot,rows}=slotOptions[i];
        for(const {c,w} of rows){
          if(ids.has(c.id)||families.has(c.family)||(c.originRef&&ancestors.has(c.originRef))||
            (c.ancestor&&lineages.has(c.ancestor)))continue;
          ids.add(c.id);families.add(c.family);if(c.originRef)ancestors.add(c.originRef);
          if(c.ancestor)lineages.add(c.ancestor);
          selected[slot]=c;prefer(i+1,cost+w);
          ids.delete(c.id);families.delete(c.family);if(c.originRef)ancestors.delete(c.originRef);
          if(c.ancestor)lineages.delete(c.ancestor);
          if(recencyBudget||bestCost===simpleBound)break;
        }
      }
      if(bestCost>simpleBound)prefer(0,0);
      best.forEach((c,i)=>{selected[i]=c;});
      const recency={overlap:best.filter(c=>weight(c)>0).length,
        fixed:slotOptions.filter(s=>s.rows.every(x=>x.w>0)).length,budget:recencyBudget};
      return {stage:"ready",profileId:p.id,sampledProfileId:ordered[0].id,recency,
      alternative:p!==ordered[0],skipped,repeat,rows:selected.map((c,i)=>({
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
    }
    if(exhausted)return reject("search_budget");
    skipped.push({profile:p.id,reason:"joint_constraints"});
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
