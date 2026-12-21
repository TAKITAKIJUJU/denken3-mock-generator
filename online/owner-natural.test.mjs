// Synthetic fixtures only. No private ZIP, body text or credentials.
import test from "node:test";
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {fingerprint,permitted} from "./contracts.mjs";
import {originalMockReleases} from "./empirical-runtime.mjs";
import {ownerNaturalMockReleases,ownerNaturalOffers,makeOwnerNaturalPlan,readOwnerNaturalForm} from "./owner-natural.mjs";

const purpose="denken3-route1-personal-release-v1",pin="1".repeat(64),zipSha256="2".repeat(64);
const until=Math.floor(Date.now()/1000)+3600;
const twoWay={schema:"explanation-2way/v1",kind:"calculation",
  fast:{look:"start here",steps:["short route"],shortcut:"unit cue",conditions:"valid case",pitfalls:"possible slip"},
  detailed:{intuition:"longer reasoning",symbols:[{symbol:"x",meaning:"length"}],
    steps:[{text:"assemble factors",math:"x = a × b"},{text:"insert measured inputs",math:"2 × 3 = 6"}]}};
const loadJson=async file=>JSON.parse(await readFile(new URL(file,import.meta.url)));
async function fixture(){
  const ts=await loadJson("theory-shape.json"),ps=(await loadJson("completion-shapes.json")).power;
  const owner={schema:2,personal:{purpose:"denken3-owner-only-v1"},courses:[ts,ps].map(rules=>({mode:"D",rules}))};
  const envelope={schema:purpose,catalog:pin,zipSha256,releases:{}},docs=new Map();
  const put=async x=>{const k=await fingerprint(x);docs.set(k,x);return k;};
  const load=async digest=>{const x=docs.get(digest);assert.equal(await fingerprint(x),digest);return x;};
  for(const rules of [ts,ps]){
    const subject=rules.profile.subject,base={purpose,catalog:pin,subject,rules:await fingerprint(rules),zipSha256};
    const forms=[];
    for(let f=1;f<=3;f++){
      const digests=[];
      for(const s of rules.slots){
        const id=[subject,f,s.number].join("-");
        const meta={id,family:id,topic:"fixture",origin:{kind:"original"},legal:false,day:null,revision:1,secondary:[]};
        const row={stem:"fixture",figure:"",number:s.number,solution_figure:"",parts:s.points.map((points,j)=>({
          points,number:s.section==="A"?"":j?"(b)":"(a)",prompt:"fixture",correct:1,formula:"",columns:[],
          lines:["fixture"],rationales:Array(5).fill("fixture"),explanation2way:structuredClone(twoWay),
          choices:[1,2,3,4,5].map(n=>({id:"c"+n,text:String(n),math:"",cells:[]}))}))};
        digests.push(await put({row,meta}));
      }
      forms.push({id:subject+"-original-form-"+f,digests});
    }
    const manifest=await put({...base,forms}),admission=await put({...base,manifest,until,scope:"owner-personal-only",independentEditorialApproval:false});
    envelope.releases[subject]={manifest,admission,until,forms:3};
  }
  return {owner,envelope,load,docs,put,parse:()=>ownerNaturalMockReleases(owner,pin,JSON.stringify(envelope))};
}
test("personal-use envelope is owner-only, catalog-pinned, distinct from editorial grants and all-or-none",async()=>{
  const f=await fixture(),raw=JSON.stringify(f.envelope);
  assert.deepEqual(Object.keys(f.parse()),["theory","power"]);
  assert.deepEqual(originalMockReleases(f.owner,pin,raw),{});
  assert.deepEqual(ownerNaturalMockReleases({personal:{purpose:"denken3-guest-reference-v1"}},pin,raw),{});
  assert.deepEqual(ownerNaturalMockReleases(f.owner,"3".repeat(64),raw),{});
  const mutations=[e=>delete e.releases.power,e=>e.releases.power={...e.releases.theory},e=>e.releases.law=e.releases.power,
    e=>e.releases.theory.until=1,e=>e.releases.theory.forms=4,e=>e.schema="denken3-original-mock-owner-v1"];
  for(const mutate of mutations){const copy=structuredClone(f.envelope);mutate(copy);
    assert.deepEqual(ownerNaturalMockReleases(f.owner,pin,JSON.stringify(copy)),{});}
});
test("six immutable forms expose only public summary, replay by fixed number; no duplicate D1 material or fake approval",async()=>{
  const f=await fixture(),releases=f.parse();
  const forms=await ownerNaturalOffers({catalog:f.owner,releases,load:f.load});
  assert.equal(forms.length,6);
  for(const entry of forms){
    assert.deepEqual(Object.keys(entry).sort(),"count form graded gradedQuestions kind label listed maximum optional seconds select subject".split(" ").sort());
    const {subject,form}=entry,rules=f.owner.courses.find(c=>c.rules.profile.subject===subject).rules;
    const args={release:releases[subject],subject,rules,form,load:f.load}, plan=await makeOwnerNaturalPlan(args);
    assert.equal(plan.generated,undefined);assert.equal(plan.assembly,undefined);assert.equal(plan.archive,undefined);
    assert(plan.keys.length===entry.count&&plan.listed===entry.listed&&plan.graded===20&&plan.maximum===100&&plan.seconds===5400);
    assert.deepEqual(plan.keys,(await readOwnerNaturalForm(args)).digests);
    const auth={ok:true,mode:"owner-personal",ownerNatural:releases};
    assert(permitted(f.owner,plan,auth));assert(!permitted(f.owner,plan,{...auth,ownerNatural:{}}));
    assert(!permitted(f.owner,plan,{...auth,mode:"signed"}));
    assert(!permitted(f.owner,{...plan,ownerNatural:{...plan.ownerNatural,manifest:"f".repeat(64)}},auth));
  }
});
test("invalid grant scope or invented independent certification never authorizes form; no fallback for missing bytes or unlisted form",async()=>{
  const f=await fixture(),r=f.parse().theory,rules=f.owner.courses[0].rules;
  const args={release:r,subject:"theory",rules,form:1,load:f.load};
  const g=await f.load(r.admission);
  for(const change of [{scope:"public"},{independentEditorialApproval:true},{zipSha256:"3".repeat(64)},{manifest:"5".repeat(64)}]){
    const admission=await f.put({...g,...change});
    await assert.rejects(readOwnerNaturalForm({...args,release:{...r,admission}}));
  }
  for(const form of [0,"1",4,1.5])await assert.rejects(readOwnerNaturalForm({...args,form}));
  const m=await f.load(r.manifest);
  const first=m.forms[0].digests[0];
  const x=structuredClone(await f.load(first));delete x.row.parts[0].explanation2way;
  const bad=await f.put(x),mut=structuredClone(m);mut.forms[0].digests[0]=bad;
  const manifest=await f.put(mut),admission=await f.put({...g,manifest});
  await assert.rejects(readOwnerNaturalForm({...args,release:{...r,manifest,admission}}));
  f.docs.delete(first);
  await assert.rejects(readOwnerNaturalForm(args));
});
