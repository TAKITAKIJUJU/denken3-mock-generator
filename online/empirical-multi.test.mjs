import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import test from "node:test";
import {composeEmpiricalD,profileKey,matchesObservedSlot,proofMatches,measureProfile} from "./empirical-d.mjs";
import {comparablePapers} from "./empirical-runtime.mjs";
const sha=v=>createHash("sha256").update(JSON.stringify(v)).digest("hex");
const shapes={...JSON.parse(await readFile(new URL("./completion-shapes.json",import.meta.url))),
  theory:JSON.parse(await readFile(new URL("./theory-shape.json",import.meta.url)))};
const subtype=c=>c.subtype??c.category;
const keys=p=>p.rows.map(c=>c.digest);
function fixture(subject="power",width=1){
  // These are fabricated mechanics fixtures. Never package them as evidence.
  const rules=shapes[subject],idCode={power:2,theory:1,law:4}[subject];
  const profiles=["2023-08-20","2025-08-31"].map((date,n)=>{
    const url="https://www.shiken.or.jp/chief/upload/"+date.replaceAll("-","")+"_ch_third_";
    return {subject,id:"fixture-"+n,sittingDay:date,state:"bounded",seconds:rules.profile.minutes*60,
      paper:url+"q0"+idCode+".pdf",answers:url+"a01.pdf",basis:"published-written",
      comparison:"synthetic fixtures",evidence:sha([n,subject]),observedLegalAsOf:date.slice(0,4)+"-04-01",
      slots:rules.slots.map((s,i)=>({...s,topic:"topic "+i,skill:"skill "+i,secondary:["x"],
        demand:["calculation","knowledge","mixed"][i%3],evidence:sha([n,i,subject]),
        ...(i===0?{category:"U",allowed:["N","R2c"],holdReason:"fixture",confirmed:false}:
          {category:"R2",subtype:"R2a",originDay:"2020-06-01",originRef:"ref"+i,confirmed:true})}))};
  });
  const candidates=profiles.flatMap((p,k)=>p.slots.flatMap((s,i)=>
    Array.from({length:i===1&&k===0?width:1},(_,v)=>{
      const id=[p.id,i,v].join("-");
      return {subject,id,family:"fam"+id,number:s.number,targetNumber:s.number,topic:s.topic,
        skill:s.skill,demand:s.demand,secondary:s.secondary,points:s.points,digest:sha(id),group:s.group,
        section:s.section,profileIds:[p.id],legalAsOf:rules.profile.legal_reference_day,
        ...(i===0?{category:"N",origin:"original"}:{category:"R2",subtype:"R2a",
          origin:"modified",originDay:"2020-06-01",originRef:"ref"+i,originSitting:"y"+i,ancestor:"root-"+i})};
    })));
  const admit=c=>({...structuredClone(c),signature:profileKey(c),primaryVerified:true,keyVerified:true,
    ownerRights:true,displayVerified:true});
  const admitted=new Map(candidates.map(c=>[c.digest,admit(c)]));
  return {rules,profiles,candidates,admitted,admit};
}
const select=(f,seed=0,extra={})=>composeEmpiricalD({...f,seed,...extra});
test("scenario selection independent of supply count; all three two-profile shapes and 100-point routes",()=>{
  for(const subject of ["law","power","theory"]){
    const small=fixture(subject),large=fixture(subject,9),reached=new Set();
    assert(comparablePapers(small.profiles,small.rules));
    for(let seed=0;seed<48;seed++){
      const a=select(small,seed),b=select(large,seed);
      assert.equal(a.stage,"ready");assert.equal(b.profileId,a.profileId);assert(!a.alternative);
      reached.add(a.profileId);assert.equal(b.measurement.unknown,1);
      assert.equal(b.realized.displayed.categories.N.min.count,1);
      assert.equal(b.measurement.bounds.displayed.categories.N.min.count,0);
      assert.equal(b.measurement.bounds.displayed.categories.N.max.count,1);
      const scored=b.realized.scoring;
      assert.deepEqual(Object.keys(scored),subject==="theory"?["17","18"]:["all"]);
      for(const route of Object.values(scored)){
        assert.equal(Object.values(route.categories).reduce((sum,c)=>sum+c.min.points,0),100);
      }
    }
    assert.equal(reached.size,2);
  }
});
test("scope-bound slots reject earlier origin violations, wrong R2 or modified secondary/skill/points/group",()=>{
  const f=fixture(),[p,q]=f.profiles,s=p.slots[1],c=f.candidates[1];
  assert(matchesObservedSlot(c,p,s));assert(!matchesObservedSlot(c,q,q.slots[1]));
  for(const change of [{originDay:p.sittingDay},{category:"U"},{subtype:"R2b"},{subtype:"R0"},
    {secondary:[]},{skill:"wrong"},{demand:"mixed"},{targetNumber:"9"},{points:[4]},{group:"not A"}]){
    assert.equal(matchesObservedSlot({...c,...change},p,s),false);
  }
  for(const change of [{profileIds:[q.id]},{ancestor:"other-root"},{array:[],digest:sha("new")}])
    assert(!proofMatches({...c,...change},f.admitted.get(c.digest),f.rules));
  const corrupted=structuredClone(p);corrupted.slots[1].subtype="N";
  assert.equal(measureProfile(corrupted,f.rules),null);
});
test("scenario shortfall is explicit; no alternative after search budget; do not accept incomplete observed policies",()=>{
  const f=fixture("law"),first=select(f).profileId;
  const remaining=f.candidates.filter(c=>!c.profileIds.includes(first));
  const held=select(f,0,{candidates:remaining});
  assert.equal(held.stage,"ready");assert(held.alternative);
  assert.deepEqual(held.skipped,[{profile:first,reason:"slot_supply"}]);
  assert.equal(select(f,0,{maxNodes:1}).reason,"search_budget");
  assert.equal(select(f,0,{admitted:new Map()}).reason,"verified_supply_insufficient");
  for(const change of [{basis:"CBT"},{paper:f.profiles[0].paper},{answers:f.profiles[0].answers},
    {observedLegalAsOf:"2018-04-01"},{sittingDay:f.profiles[0].sittingDay},{id:f.profiles[0].id}]){
    assert.equal(comparablePapers([f.profiles[0],{...f.profiles[1],...change}],f.rules),false);
  }
  const unknown=structuredClone(f.profiles[0]);unknown.slots.forEach(s=>Object.assign(s,{confirmed:false,
    category:"U",subtype:null,allowed:["N","R2a"],holdReason:"unknown"}));
  assert(!comparablePapers([unknown],f.rules));
});
test("a verified common ancestor blocks double inclusion across different source labels and families",()=>{
  const f=fixture("theory");f.profiles=[f.profiles[0]];
  const c=f.candidates[2];c.ancestor=f.candidates[1].ancestor;
  f.admitted.set(c.digest,f.admit(c));
  assert.equal(select(f).reason,"verified_supply_insufficient");
  c.ancestor="different";f.admitted.set(c.digest,f.admit(c));
  assert.equal(select(f).stage,"ready");
});
test("repeat prevention cannot change sampled scenario or any R2 subtype; no novelty sweep",()=>{
  const f=fixture("law",2);
  const seen=new Set();
  for(let seed=0;seed<24;seed++){
    const first=select(f,seed),next=select(f,seed,{previousDigests:keys(first)});
    assert.equal(first.profileId,next.profileId);assert.deepEqual(first.rows.map(subtype),next.rows.map(subtype));
    if(first.profileId===f.profiles[0].id){assert.notDeepEqual(keys(first),keys(next));assert.equal(next.repeat,"avoided");}
    else{assert.deepEqual(keys(first),keys(next));assert.equal(next.repeat,"fixed-vector");}
    seen.add(next.repeat);
    const noRepeat=select(f,seed,{previousDigests:[sha("other"),...keys(first).slice(1)]});
    assert.deepEqual(noRepeat,first);
    const bounded=select(f,seed,{previousDigests:keys(first),maxNodes:first.rows.length+1});
    assert.equal(bounded.repeat,"budget");assert.deepEqual(keys(bounded),keys(first));
  }
  assert.equal(seen.size,2);
});
test("even when U allows another token, a repeated exact realization must not silently switch categories",()=>{
  const f=fixture();f.profiles=f.profiles.slice(0,1);
  const c={...f.candidates[0],id:"u-alt",family:"other",digest:sha("u-alt"),category:"R2",subtype:"R2c",
    origin:"modified",originDay:"2018-01-01",originRef:"fresh",originSitting:"2018",ancestor:"other"};
  f.candidates.push(c);f.admitted.set(c.digest,f.admit(c));
  const reached=new Set();
  for(let seed=0;seed<16;seed++){
    const original=select(f,seed),again=select(f,seed,{previousDigests:keys(original)});
    reached.add(subtype(original.rows[0]));assert.equal(again.repeat,"fixed-vector");
    assert.deepEqual(keys(again),keys(original));
  }
  assert.deepEqual([...reached].sort(),["N","R2c"]);
});
test("recent approved families are avoided without changing joint categories or the sampled profile",()=>{
  const f=fixture("law",3);
  f.profiles=[f.profiles[0]];
  const base=select(f,1);
  const [same1,same2,changed]=f.candidates.filter(c=>c.targetNumber===base.rows[1].number&&c.profileIds.includes(base.profileId));
  for(const c of [same1,same2,changed]){
    c.ancestor="recency-"+c.id;c.originRef="ref-recency-"+c.id;
  }
  same2.family=same1.family;
  for(const c of [same1,same2,changed])f.admitted.set(c.digest,f.admit(c));
  const recent=base.rows.map((c,i)=>i===1?same1.digest:c.digest);
  const a=select(f,1,{recentDigests:[recent]});
  assert.equal(a.stage,"ready");assert.equal(a.rows[1].id,changed.id);
  assert.equal(a.recency.overlap,a.rows.length-1);
  assert.equal(a.recency.fixed,a.rows.length-1);
  assert.deepEqual(a.realized,base.realized);
  assert.equal(a.sampledProfileId,base.sampledProfileId);
});

test("started D and E/F signals affect only the same scenario and token, independently of unstarted plans",()=>{
  const f=fixture("power",2);
  f.profiles=f.profiles.slice(0,1);
  for(const c of f.candidates.filter(c=>c.number==="2")){
    c.ancestor="ancestor:"+c.id;c.originRef="origin:"+c.id;
    f.admitted.set(c.digest,f.admit(c));
  }
  const seed=11,base=select(f,seed),recentDigests=Array.from({length:4},()=>base.rows.map(()=>sha("not-started")));
  const ref=f.candidates.find(c=>c.digest===base.rows[1].digest);
  for(const signal of [{member:ref.id},{family:ref.family},{originRef:ref.originRef},{ancestor:ref.ancestor}]){
    const fresh=select(f,seed,{started:[signal],recentDigests});
    assert.equal(fresh.stage,"ready");
    assert.notEqual(fresh.rows[1].digest,ref.digest);
    assert.equal(fresh.sampledProfileId,base.sampledProfileId);
    assert.deepEqual(fresh.realized,base.realized);
    assert.deepEqual(fresh.rows.map(subtype),base.rows.map(subtype));
  }
  assert.deepEqual(base,select(f,seed,{started:[{ancestor:null,originRef:null}],recentDigests}));
});
