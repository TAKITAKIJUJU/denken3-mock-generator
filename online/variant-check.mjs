// node online/variant-check.mjs PRIVATE_INPUT_ROOT
// Private numerical reference check; print aggregates only. Does not deploy.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {canonicalBytes,fingerprint,prepare,permitted,provenance,requireDisplay,summary} from "./contracts.mjs";
import {addVariants} from "./personal-variant.mjs";
import {generateVariant} from "./variant-recipes.mjs";

const [root,...extra]=process.argv.slice(2);
assert(root&&!extra.length,"usage: node online/variant-check.mjs PRIVATE_INPUT_ROOT");
const bank={schema:2,courses:[],members:{},enemies:[],drills:{},pools:[],retained:[]};
const objects=new Map();
const hash=o=>createHash("sha256").update(canonicalBytes(o)).digest("hex");
const fixed=await addVariants(bank,o=>{const id=hash(o);objects.set(id,o);return id;},root);
const auth={ok:true,mode:"owner-personal",enforceDisplay:true,ownerMembers:new Map(Object.entries(bank.members))};
const reports=[];
const numbers=s=>Array.from(s.matchAll(/\d+(?:\.\d+)?/g),m=>Number(m[0]));
// Derive a grade directly from what the student sees, not from hidden
// parameters, provided solution, correct choice index or a shared solver.
function emitted(subject,q){
  const part=q.parts[0],text=part.prompt,labels=part.choices.map(c=>c.text);
  let answer, tol=0.050001;
  switch(subject+q.number) {
    case "theory2":{
      const [radius,eps]=numbers(q.stem.split("出典：")[0]);
      assert(radius!==0.9&&eps===8.85&&text.includes("pF"));
      // Use the stated permittivity, not a more precise physical constant.
      answer=radius*eps*12.566370614359172;break;
    }
    case "theory3":{
      const [turns]=numbers(q.stem.split("出典：")[0]);
      const vals=Array.from(q.figure.matchAll(/<td>(\d+)<\/td>/g),x=>Number(x[1]));
      assert.equal(vals.length,4);
      const [t0,x,t1,y]=vals;
      assert(x>y&&t0===0&&t1>0&&q.figure.includes("mWb")&&q.figure.includes("ms"));
      answer=(turns*x-turns*y)/(t1-t0);break;
    }
    case "power2":{
      const [inlet,ideal,pct,mw]=numbers(text);
      const actual=inlet-(inlet-ideal)*(pct/100);
      answer=mw*1e6*3600/((inlet-actual)*1e3)/1000;break;
    }
    case "power13":{
      const [wires,oldPF,newPF]=numbers(text);
      assert(wires===3&&newPF>oldPF&&newPF<100);
      const i=Math.sqrt(2400/3/0.5),s=Math.sqrt(3)*6600*i;
      answer=(s*(newPF/100))/(s*(oldPF/100));tol=.00050001;break;
    }
    case "law3":{
      const [max,actual]=numbers(text);assert(max>actual);
      assert(part.teaching.basis.includes("第22条"));
      answer="使用電圧・"+(max/2);break;
    }
    case "law9":{
      const [area]=numbers(text);assert(area!==3000);
      assert(part.teaching.basis.includes("第162条第1項第2号"));
      answer=area/5+"・"+area/2;break;
    }
    default:throw Error("Unexpected numerical task");
  }
  if(subject==="law")assert.equal(part.teaching.referenceDay,"2025-04-01");
  else assert(labels.every((v,i)=>!i||Number(v)>Number(labels[i-1])));
  assert.equal(part.rationales.length,5);assert(part.lines.length>=2);
  const pass=labels.map(v=>typeof answer==="string"?v===answer:Math.abs(Number(v)-answer)<tol);
  assert.deepEqual(pass,[1,2,3,4,5].map(v=>v===part.correct));
  assert.equal(pass.filter(Boolean).length,1);
}
for(const c of bank.courses){
  const facts=fixed.find(result=>result.subject===c.rules.profile.subject);
  const plan=await prepare(bank,c,await fingerprint(bank),key=>objects.get(key),auth);
  assert(permitted(bank,plan,auth));
  for(const mode of ["owner-hold","synthetic","signed"])assert(!permitted(bank,plan,{mode,ok:true}));
  const sourceRows=c.keys.map(k=>bank.members[k].binding).map(b=>({meta:b.meta,row:objects.get(b.object)}));
  const before=hash(sourceRows),subject=c.rules.profile.subject,rules=c.rules;
  const opts={sourceRows,subject,rules,seed:0};
  const avoid=new Set(),ids=new Map();
  let checked=0;
  for(let i=0;i<128;i++){
    const inp={...opts,seed:(Math.imul(i,4096471101)>>>0),avoid:i<60?avoid:new Set()};
    const out=generateVariant(inp);
    assert.equal(out.generated,2);assert.equal(out.kind,"hybrid");
    assert.deepEqual(out.choices,c.choices);
    const result=summary({rules,keys:out.rows.map(x=>x.meta.id),choices:out.choices,shuffled:false});
    assert.equal(result.maximum,100);assert.equal(result.seconds,out.seconds);
    assert.equal(result.listed,facts.units);assert.equal(result.graded,facts.marked);
    let changed=0;
    for(const [slot,{meta,row}] of out.rows.entries()){
      if(meta.id===sourceRows[slot].meta.id){assert.deepEqual(row,sourceRows[slot].row);continue;}
      requireDisplay(row,"modified",auth);
      provenance(meta,rules,rules.slots[slot],"C",auth);
      assert.equal(meta.family,sourceRows[slot].meta.family);
      assert.equal(meta.origin.position,sourceRows[slot].meta.origin.position);
      assert(row.stem.includes("電気技術者試験センター公表問題を改変"));
      assert(!inp.avoid.has(meta.id));
      if(i<60)avoid.add(meta.id);
      const h=hash(row);
      if(ids.has(meta.id))assert.equal(ids.get(meta.id),h);
      ids.set(meta.id,h);
      emitted(subject,row);checked+=5;changed++;
    }
    assert.equal(changed,2);
  }
  assert.equal(avoid.size,120);assert.equal(hash(sourceRows),before);
  const stale=structuredClone(sourceRows);
  stale[1].meta.origin.recipeVersion="unrecognized";
  for(const invalid of [{sourceRows:stale},{sourceRows:sourceRows.slice(1)},{seed:-1},{mode:"D"}])
    assert.throws(()=>generateVariant({...opts,...invalid}),RangeError);
  const allBlocked=new Set();allBlocked.has=()=>true;
  assert.throws(()=>generateVariant({...opts,avoid:allBlocked}),RangeError);
  reports.push({subject,fixedPapers:1,fixedMajors:facts.major,fixedUnits:facts.units,
    marked:facts.marked,priorIndependentOptionsMatched:facts.options,svg:facts.svg,tables:facts.tables,
    legalDay:facts.lawDay,hybridRuns:128,twoGeneratedPerRun:true,emittedChoiceDecisions:checked,
    avoidedRepeatsFirst60:avoid.size,negativeInputsBlocked:5});
}
console.log(JSON.stringify({scope:"private C only; no formal or human approval",reports},null,2));
