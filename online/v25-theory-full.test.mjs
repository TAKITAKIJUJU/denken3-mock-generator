import assert from "node:assert/strict";
import test from "node:test";
import {randomUUID} from "node:crypto";
import {mkdtemp,rm} from "node:fs/promises";
import {join} from "node:path";
import {tmpdir} from "node:os";
import {assertFrame,catalogFor} from "./v25-theory-full-local.mjs";
import {privateRuntime} from "./personal-test-runtime.mjs";
import {canonicalBytes,fingerprint} from "./contracts.mjs";
function part(id,b=false){
  const stem=b?"同じ入力条件を使う。\n検証用の量を求めよ。":"合成入力の量を求めよ。";
  return {id,status:"candidate",gates_passed:true,stem,svg:"",answer_index:1,answer_id:"c2",steps:["合成手順"],distractor_reasons:Object.fromEntries([1,3,4,5].map(i=>["c"+i,"合成誤差"])),choices:Array.from({length:5},(_,i)=>({id:"c"+(i+1),text:(i+1)+".00 V"}))};
}
const item=(i,b=false)=>({id:"unit-"+i,domain:"dc",kind:"unit",number:i,section:b?"B":"A",shared_stem:b?"同じ入力条件を使う。":"",parts:b?[part(i+"a",true),part(i+"b",true)]:[part(i+"a")]});
const original=()=>({schema:"v25-theory-full-exam/1",mode:"original",duration_minutes:90,max_points:100,items:Array.from({length:17},(_,i)=>item(i+1,i>=14))});
const subset=()=>({schema:"v25-theory-full-exam/1",mode:"annual_partial",year:2025,term:"second",source_slots:4,items:[item(1),item(3)],holds:[{number:2,reason:"fixture"},{number:4,reason:"fixture"}]});
test("isolated full frame and sparse annual rehearsal cannot be interchanged",async()=>{
  assertFrame(original());assert.throws(()=>assertFrame(subset()),/HOLD_INCOMPLETE/);
  assertFrame(subset(),{annualSample:true});
  for(const mut of [x=>x.items.pop(),x=>x.items[16].parts.pop(),x=>x.items[0].parts[0].gates_passed=false,x=>x.items[1].id=x.items[0].id,x=>x.max_points=15]){
    const o=original();mut(o);assert.throws(()=>assertFrame(o));
  }
  const s=subset();s.holds[0].number=1;assert.throws(()=>assertFrame(s,{annualSample:true}));
  const dir=await mkdtemp(join(tmpdir(),"test-full-v25-"));
  try{
    const full=await catalogFor(original(),dir),annual=await catalogFor(subset(),dir,{annualSample:true});
    assert.equal(full.courses[0].maximum,100);assert.equal(full.courses[0].graded,20);assert.equal(full.courses[0].seconds,5400);
    assert.equal(annual.courses[0].maximum,10);assert.match(annual.courses[0].label,/完成回ではありません/);
    assert(Object.values(annual.members).some(m=>m.binding.meta.origin.item==="2025:second:A3"));
    const o=original();o.items[0].parts[0].choices.reverse();o.items[0].parts[0].answer_index=3;
    await assert.rejects(catalogFor(o,dir),/E_NUMERIC_ORDER/);
  }finally{await rm(dir,{recursive:true,force:true});}
});
test("real official supply refuses uncalibrated B and incomplete annual A without authority",async t=>{
  const owner={schema:2,personal:{purpose:"denken3-owner-only-v1"},members:{},enemies:[],retained:[],pools:[],courses:[]};
  const pin=await fingerprint(owner),objects=new Map([[pin,canonicalBytes(owner)]]);
  const app=await privateRuntime({pin,objects,formalModes:true});t.after(()=>app.close());
  for(const [mode,extra,expected] of [["B",{variant:"original-mock-v1"},"empirical_hold"],["A",{sitting:"theory:2025:second"},"no_new_c_set"]]){
    const res=await app.request("/api/instant",{subject:"theory",mode,...extra,request:randomUUID()},{extra:{"X-CBT-Mode-Version":"2"}});
    const data=await res.json();assert.equal(res.status,200,JSON.stringify(data));assert.equal(data.stage,"insufficient");assert.equal(data.reasonCode,expected);assert(!data.planId);
  }
  assert.equal((await app.db.prepare("SELECT COUNT(*) AS n FROM attempts").first()).n,0);
});
