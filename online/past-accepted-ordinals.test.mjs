// Isolated immutable paper/typed overlay, Worker API and D1. Synthetic
// display text; actual original correctness is separately source-audited.
import test from "node:test";
import assert from "node:assert/strict";
import {createHash,randomUUID} from "node:crypto";
import {gzipSync} from "node:zlib";
import {readFile} from "node:fs/promises";
import {privateRuntime,runtimeModules} from "./personal-test-runtime.mjs";
import {planPaper} from "./owner-past.mjs";
import {validPastAcceptedOrdinals} from "./contracts.mjs";
import {pastPresentationPrefix as prefix,presentPast} from "./past-presentation.mjs";
const hash=b=>createHash("sha256").update(b).digest("hex");
const bytes=x=>Buffer.from(JSON.stringify(x));
const order=["1","2","3","4","5"],txt=t=>[{text:t}];
const owner={mode:"owner-personal",ok:true};
function rows(sets){
  return Array.from({length:13},(_,i)=>{
    const n=String(i+1);
    return {number:n,stem:"合成問題",figure:"",solution_figure:"",
      parts:[{number:"",points:i<10?7:15,correct:1,...(i===10&&sets?{accepted_ordinals:[1,2]}:{}),
        prompt:"設問",choices:order.map(v=>({text:"候補"+v,math:"",cells:[]})),columns:[],
        lines:["synthetic review"],formula:"",rationales:[]}]};
  });
}
function fixture(){
  const bank=new Map(),put=(x,pre="cbt/v1/")=>{const h=hash(x);bank.set(pre+h,x);return h;};
  const catalog=put(bytes({schema:2,personal:{purpose:"denken3-owner-only-v1"},members:{},pools:[],enemies:[],retained:[],courses:[]}));
  const record=(r,extra={})=>({kind:"past",catalog,index:10000,subject:"theory",year:1999,term:"annual",
    title:"理論1999年度",archive:put(gzipSync(bytes(r))),choices:[11,12],maximum:100,
    count:13,listed:13,graded:12,seconds:5400,optional:2,numbers:r.map(q=>q.number),partCounts:r.map(q=>q.parts.length),...extra});
  const currentRows=rows(true),previousRows=rows(false),previous=record(previousRows);
  const current=record(currentRows,{nativePresentationRequired:true,nativePresentationCount:13,sourceComplete:true});
  const identity={catalog,archive:current.archive},typed={schema:"past-presentation-paper/v1",identity,
    questions:currentRows.map((q,i)=>({position:i+1,number:q.number,member:null,object:null,stem:txt("表示 "+q.number),figure:null,
      parts:q.parts.map(p=>({number:p.number,correct:p.correct,order,sourceIds:order.map(()=>null),
        ...(Object.hasOwn(p,"accepted_ordinals")?{accepted_ordinals:p.accepted_ordinals}:{}),
        prompt:[],choices:p.choices.map(c=>txt(c.text))}))}))};
  const pinFor=(t)=>put(bytes({schema:"past-presentation-index/v1",papers:[{identity,sha256:put(bytes(t),prefix)}]}),prefix);
  return {catalog,bank,record,currentRows,previousRows,previous,current,typed,pin:pinFor(typed),pinFor};
}
test("Answer-set extension is limited to the exact archive identity, required 15-point one-part Q11",()=>{
  const f=fixture(),p=planPaper(f.current,owner),q=f.currentRows[10],part=q.parts[0];
  assert(validPastAcceptedOrdinals(p,q,part));
  for(const a of [null,[],[1],[2],[2,1],[1,1],[1,2,3],["1",2],[1,2.5],[1,6],{0:1,1:2}]){
    assert(!validPastAcceptedOrdinals(p,q,{...part,accepted_ordinals:a}));
  }
  for(const p2 of [{...p,archive:null},{...p,authorization:"guest"},{...p,generated:{}},{...p,assembly:{}},
    {...p,edition:{...p.edition,mode:"D"}},{...p,edition:{...p.edition,rules:{...p.edition.rules,sitting:"theory:2000:annual"}}}])
    assert(!validPastAcceptedOrdinals(p2,q,part));
  for(const q2 of [{...q,number:"12"},{...q,optional:true},{...q,parts:[part,part]}])assert(!validPastAcceptedOrdinals(p,q2,part));
  for(const p2 of [{...part,points:14},{...part,correct:2},{...part,number:"(a)"}])assert(!validPastAcceptedOrdinals(p,q,p2));
  assert(validPastAcceptedOrdinals({}, {}, {correct:2})); // no new field, old rubric
});
test("Typed presentation must mirror the exact archive answer set; alternate keys never originate from overlay",async()=>{
  const f=fixture(),bank={get:async k=>f.bank.has(k)?new Blob([f.bank.get(k)]):null},plan=planPaper(f.current,owner);
  const displayed=await presentPast(bank,f.pin,f.current,plan,f.currentRows);
  assert.notEqual(displayed,f.currentRows);assert.deepEqual(displayed[10].parts[0].accepted_ordinals,[1,2]);
  assert.equal(displayed[10].stem,"表示 11");
  for(const mutate of [q=>delete q.accepted_ordinals,q=>q.accepted_ordinals=[1,3],q=>q.accepted_ordinals=[2,1],q=>q.correct=2]){
    const d=structuredClone(f.typed);mutate(d.questions[10].parts[0]);
    assert.equal(await presentPast(bank,f.pinFor(d),f.current,plan,f.currentRows),f.currentRows);
  }
  const d=structuredClone(f.typed);d.questions[9].parts[0].accepted_ordinals=[1,2];
  assert.equal(await presentPast(bank,f.pinFor(d),f.current,plan,f.currentRows),f.currentRows);
});
test("Real Worker and D1: single choice, both official answers score 15, both B routes 100, rejected array, atomic snapshots and rollback",{timeout:120000},async()=>{
  const f=fixture(),mods={};
  for(const n of new Set([...runtimeModules,"guest-entry","unified-entry","publication","owner-past"]))mods[n+".mjs"]=await readFile(new URL(n+".mjs",import.meta.url),"utf8");
  const modules=(active,past,pin)=>({"entry.mjs":`import {guestHandler} from "./guest-entry.mjs";
  import {hasPrivateSession} from "./personal-entry.mjs"; import {unifiedHandler} from "./unified-entry.mjs"; import {publication} from "./publication.mjs";
  export default unifiedHandler(guestHandler('<html lang="ja"></html>',"",{retireSource:false,retireAuthored:false,release:publication(${JSON.stringify(active)},undefined,${JSON.stringify(past)},${JSON.stringify(pin)})}),hasPrivateSession);`,...mods});
  const oldModules=modules([f.previous],[],null),newModules=modules([f.current],[f.previous],f.pin);
  const rt=await privateRuntime({pin:f.catalog,objects:[...f.bank].filter(([k])=>k.startsWith("cbt/v1/")).map(([k,b])=>[k.slice(7),b]),
    productionModules:oldModules,enableTestModuleRollback:true});
  try{
    for(const [k,b] of f.bank)if(k.startsWith(prefix))await rt.bucket.put(k,b);
    const api=async(name,doc,status=200)=>{const response=await rt.request("/api/"+name,doc);assert.equal(response.status,status,name+JSON.stringify(doc));return response.json();};
    const start=async()=>{const p=await api("plans",{index:f.current.index,request:randomUUID()}); const s=await api("start",{planId:p.planId,request:randomUUID()});
      assert(!/accepted_ordinals|"correct"|synthetic review/.test(JSON.stringify(s)));return s;};
    const all=selected=>Object.fromEntries([...Array.from({length:11},(_,i)=>[String(i+1)+".1","1"]),[selected+".1","1"]]);
    const finish=(s,answers,selected="12")=>({id:s.id,selected,answers,flags:[],write_version:s.write_version});
    const snapshot=async id=>(await rt.instance.getD1Database("DB")).prepare("SELECT * FROM attempts WHERE id=?").bind(id).first();
    const old=await start(),oldAnswer=all("12");oldAnswer["11.1"]="2";
    const oldResult=await api("submit",finish(old,oldAnswer));assert.equal(oldResult.result.score,85);
    assert(!Object.hasOwn(oldResult.review["11.1"],"accepted_ordinals"));const oldRow=await snapshot(old.id);
    await rt.replaceTestModules(newModules);
    assert.equal((await api("courses",null)).courses.find(c=>c.courseIndex===f.current.index).sourceComplete,true);
    assert.deepEqual((await api("session",{id:old.id})).review,oldResult.review);
    const ids=[];
    for(const selected of ["12","13"]){
      for(const value of ["1","2","3","4","5",null]){
        const s=await start();assert.equal(s.view.maximum,100);assert.deepEqual(s.view.questions.filter(q=>q.optional).map(q=>q.number),["12","13"]);
        const answers=all(selected);if(value===null)delete answers["11.1"];else answers["11.1"]=value;
        if(value==="2"){
          const before=await snapshot(s.id);await api("submit",finish(s,{...answers,"11.1":["1","2"]},selected),409);
          assert.deepEqual(await snapshot(s.id),before);await api("submit",finish(s,{...answers,"11.1":"12"},selected),409);
          assert.deepEqual(await snapshot(s.id),before);
        }
        const doc=finish(s,answers,selected),result=await api("submit",doc),correct=["1","2"].includes(value),expected=correct?100:85;
        assert.equal(result.result.score,expected);assert.equal(result.result.maximum,100);
        assert.equal(result.review["11.1"].chosen,value??undefined);assert.deepEqual(result.review["11.1"].accepted_ordinals,[1,2]);
        const row=await snapshot(s.id),snap=JSON.parse(row.snapshot),part=snap.parts.find(p=>p.slot==="11.1");
        assert.equal(part.status,correct?"correct":value===null?"unanswered":"wrong");assert.equal(part.earned,correct?15:0);
        assert.equal(snap.parts.find(p=>p.slot===(selected==="12"?"13.1":"12.1")).status,"excluded");
        assert.equal((await api("submit",doc)).result.score,expected);assert.deepEqual(await snapshot(s.id),row);
        assert.deepEqual((await api("session",{id:s.id})).review,result.review);ids.push([s.id,row]);
      }
    }
    assert.deepEqual(await snapshot(old.id),oldRow);
    const history=(await api("past-history",null)).entries;assert(history.length>=11);
    const second=ids[1][0];assert.equal(history.find(x=>x.id===second).correctCount,12);
    assert.equal(history.find(x=>x.id===old.id).correctCount,11);
    await rt.replaceTestModules(oldModules);
    assert.deepEqual((await api("session",{id:old.id})).review,oldResult.review);
    // Predecessor cannot see the new immutable archive or silently grade it with a scalar key.
    await api("session",{id:second},409);
    for(const [id,row] of ids)assert.deepEqual(await snapshot(id),row);
    assert.deepEqual(await snapshot(old.id),oldRow);
    await rt.replaceTestModules(newModules);
    assert.deepEqual((await api("session",{id:second})).review["11.1"].accepted_ordinals,[1,2]);
    assert.deepEqual(await snapshot(second),ids[1][1]);
  }finally{await rt.close();}
});
test("Verified completeness overrides old modern-count heuristics without changing older descriptors",async()=>{
  const src=await readFile(new URL("../templates/personal-practice.js",import.meta.url),"utf8");
  const full=Function(src.slice(src.indexOf("const pastFullThresholds"),src.indexOf("function pastQuestionCountBadgeText"))+"\nreturn isPastFullSitting")();
  assert.equal(full({subject:"theory",count:13,sourceComplete:true}),true);
  assert.equal(full({subject:"law",count:10,sourceComplete:false}),false);
  assert.equal(full({subject:"theory",count:13}),false);
  assert.equal(full({subject:"theory",count:18}),true);
  assert.equal(full({subject:"law",count:10}),true);
});
