// Uses synthetic, source-free fixtures. The annotated practice & fixed grades must survive native projection.
import assert from "node:assert/strict";
import test from "node:test";
import {mkdtemp,rm} from "node:fs/promises";
import {join} from "node:path";
import {tmpdir} from "node:os";
import {randomUUID} from "node:crypto";
import {validateFrame,catalogFor} from "./v25-sector-local.mjs";
import {canonicalBytes,fingerprint} from "./contracts.mjs";
import {privateRuntime} from "./personal-test-runtime.mjs";
export function toy(subject,mode){
 const law=subject==="law",full=mode==="original",a=full?(law?10:14):5,n=full?a+3:5;
 const items=Array.from({length:n},(_,idx)=>{
   const number=idx+1,b=idx>=a,id="synthetic-"+number,shared="検証条件"+number+"を共用する。";
   return {number,id,section:b?"B":"A",domain:"area-"+idx,kind:"kind-"+idx,shared_stem:b?shared:null,
     parts:Array.from({length:b?2:1},(_,j)=>{
       const choices=Array.from({length:5},(_,k)=>({id:"c"+k,text:(k+1)+".00 V"}));
       return {id:id+"-"+j,points:law?(b?(idx===12||j===1?7:6):6):5,stem:(b?shared+"\n":"")+"入力"+number+"の量"+(j+1)+"を求めよ。",
         choices,answer_index:(idx+j)%5,answer_id:"c"+(idx+j)%5,svg:"",steps:["検証用に独立した経路で算出する。"],
         distractor_reasons:Object.fromEntries(choices.map(c=>[c.id,"合成誤差"])),status:"candidate",gates_passed:true};
     })};});
 return {schema:"v25-sector-set/1",subject,mode,items,law_date:law?"2026-04-01":null,presentation:"learner",approval:"isolated_only",
    duration_minutes:full?(law?65:90):null,max_points:full?100:(law?30:25)};
}
for(const subject of ["law","power"])for(const mode of ["original","practice"]){
 test(subject+" "+mode+" projects actual weights without changing learner labels, synthetic only",async()=>{
   const d=toy(subject,mode),dir=await mkdtemp(join(tmpdir(),"sector-smoke-"));
   try{const catalog=await catalogFor(d,dir),course=catalog.courses[0];assert.equal(Object.keys(catalog.members).length,d.items.length);
    const expectedDay=subject==="law"?"2026-04-01":null;
    for(const m of Object.values(catalog.members)){assert.equal(m.state,"synthetic-ready");assert.equal(m.binding.meta.day,expectedDay);}
    if(course){assert.equal(course.maximum,100);assert.equal(course.graded,subject==="law"?16:20);assert.equal(course.seconds,subject==="law"?3900:5400);}
    else{assert.equal(catalog.pools[0].topics.length,5);assert.equal(Object.values(catalog.members)[0].binding.slot,subject==="law"?"A:6":"A:5");}
    for(const bad of [x=>x.items.pop(),x=>x.items[0].parts[0].points=1,x=>x.law_date="2027-04-01",x=>x.items[0].parts[0].gates_passed=false,x=>x.items[0].parts[0].answer_index=4]){
       const x=structuredClone(d);bad(x);assert.throws(()=>validateFrame(x));
    }
    if(subject==="law"&&mode==="original"){const x=structuredClone(d);x.items[10].parts[0].points=7;x.items[10].parts[1].points=6;assert.throws(()=>validateFrame(x));}
   }finally{await rm(dir,{recursive:true,force:true});}
 });
}
test("automatic original-mock admissions remain blocked without independent calibration",async t=>{
 const owner={schema:2,personal:{purpose:"denken3-owner-only-v1"},members:{},enemies:[],retained:[],pools:[],courses:[]};
 const pin=await fingerprint(owner),app=await privateRuntime({pin,objects:new Map([[pin,canonicalBytes(owner)]]),formalModes:true});t.after(()=>app.close());
 for(const subject of ["power","law"]){const r=await app.request("/api/instant",{mode:"B",variant:"original-mock-v1",subject,request:randomUUID()},
   {extra:{"X-CBT-Mode-Version":"2"}}),v=await r.json();assert.equal(r.status,200);assert.equal(v.stage,"insufficient");assert.equal(v.reasonCode,"empirical_hold");assert(!v.planId);}
 assert.equal((await app.db.prepare("SELECT COUNT(*) AS n FROM attempts").first()).n,0);
});
