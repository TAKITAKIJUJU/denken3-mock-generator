import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {pastExplanationReader,validExplanationTabs} from "./past-explanations.mjs";
const file="cbt/private-past-explanations/v1/",hex=x=>x.repeat(64);
const record={kind:"past",subject:"theory",year:2005,term:"annual",catalog:hex("a"),archive:hex("b")};
const plan={authorization:"owner-personal",edition:{mode:"A"},archive:record.archive,catalog:record.catalog};
const auth={ok:true,mode:"owner-personal",papers:new Map([[record.archive,record]])};
const view={questions:[{number:"1",optional:false,parts:[{slot:"1.1",number:"",points:5}]},{number:"17",optional:true,parts:[{slot:"2.1",number:"a",points:10}]},{number:"18",optional:true,parts:[{slot:"3.1",number:"a",points:10}]}]};
const keys={"1.1":{correct:4},"2.1":{correct:2},"3.1":{correct:3}};
const node=(t,a={},c=[])=>({t,a,c}),tabs=[{label:"詳細",nodes:[node("p",{},["独立合成テスト"]),node("math",{},[node("mfrac",{},[node("mn",{},["4"]),node("mn",{},["2"])])]),node("svg",{viewBox:"0 0 100 100"},[node("path",{d:"M0 0L10 10",stroke:"black"})])]}];
function fixture(admission="independent-approved"){
 const objects=new Map();let reads=0;
 const put=o=>{const b=Buffer.from(JSON.stringify(o)),k=createHash("sha256").update(b).digest("hex");objects.set(file+k,b);return k;};
 const identity={catalog:record.catalog,archive:record.archive};
 const body=(n,part,points,correct)=>({schema:"past-explanation/v1",admission,identity,subject:record.subject,year:record.year,term:record.term,number:n,sourceId:"synthetic-not-user-data",parts:[{part,points,ordinals:[correct]}],tabs});
 const slots=view.questions.map((q,i)=>{const p=q.parts[0],correct=keys[p.slot].correct;return {slot:p.slot,number:q.number,part:p.number,points:p.points,ordinals:[correct],sha256:put(body(q.number,p.number,p.points,correct))};});
 const idx={schema:"past-explanations-index/v1",admission,papers:[{identity,subject:record.subject,year:record.year,term:record.term,slots}]};
 const pin=put(idx);
 const bank={async get(k){reads++;const b=objects.get(k);return b?{size:b.length,arrayBuffer:async()=>b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength)}:null}};
 return {bank,objects,idx,pin,put,slots,reads:()=>reads};
}
test("no opt-in pin = no release function",()=>assert.equal(pastExplanationReader(null),null));
test("draft manifest has no release authority",async()=>{const f=fixture("candidate-not-admitted"),r=pastExplanationReader(f.pin);assert.deepEqual(await r.slots(f.bank,record,plan,auth,view,keys,"17"),[]);assert.equal(await r.get(f.bank,record,plan,auth,view,keys,"17","1.1"),null);});
test("only selected route and correctly bound immutable slots",async()=>{const f=fixture(),r=pastExplanationReader(f.pin);assert.deepEqual(await r.slots(f.bank,record,plan,auth,view,keys,"17"),["1.1","2.1"]);assert.deepEqual(await r.get(f.bank,record,plan,auth,view,keys,"17","1.1"),{tabs});assert.equal(await r.get(f.bank,record,plan,auth,view,keys,"17","3.1"),null);});
test("guest, nonpast, archived scoring and revoked auth never read content",async()=>{const f=fixture(),r=pastExplanationReader(f.pin);for(const [rec,p,a] of [[record,plan,{ok:true,mode:"guest"}],[record,{...plan,edition:{mode:"D"}},auth],[{...record,scoringRetired:true},plan,auth],[record,plan,{...auth,papers:new Map()}],[record,{...plan,authorization:"signed"},auth]])assert.equal(await r.get(f.bank,rec,p,a,view,keys,"17","1.1"),null);assert.equal(f.reads(),0);});
test("correct/points/accepted mismatch fail closed",async()=>{const f=fixture(),r=pastExplanationReader(f.pin);for(const changed of [{...keys,"1.1":{correct:1}},{...keys,"1.1":{correct:4,accepted_ordinals:[4,5]}}])assert.equal(await r.get(f.bank,record,plan,auth,view,changed,"17","1.1"),null);let v=structuredClone(view);v.questions[0].parts[0].points=8;assert.equal(await r.get(f.bank,record,plan,auth,v,keys,"17","1.1"),null);});
test("damaged object, missing object, wrong immutable identity fail closed",async()=>{const f=fixture(),r=pastExplanationReader(f.pin);let key=file+f.slots[0].sha256;f.objects.set(key,Buffer.from('{"bad":true}'));assert.equal(await r.get(f.bank,record,plan,auth,view,keys,"17","1.1"),null);f.objects.delete(key);assert.equal(await r.get(f.bank,record,plan,auth,view,keys,"17","1.1"),null);const old={...record,archive:hex("c")};assert.equal(await r.get(f.bank,old,plan,{...auth,papers:new Map([[old.archive,old]])},view,keys,"17","1.1"),null);});
test("allow native fractions, SVG and raster; deny active markup, remote links, CSS and event handlers",()=>{assert(validExplanationTabs(tabs));assert(validExplanationTabs([{label:"図",nodes:[node("img",{src:"data:image/png;base64,YQ==",alt:"図"})]}]));for(const n of [node("script",{},["x"]),node("img",{src:"https://invalid.test/x",alt:"x"}),node("p",{onclick:"alert(1)"},["x"]),node("svg",{},[node("path",{fill:"url(https://invalid.test/x)",d:"M0 0"})]),node("svg",{},[node("foreignObject")]),node("math",{},[node("mi",{href:"https://invalid.test/x"},["x"])]),node("p",{style:"color:red"},["x"])])assert.equal(validExplanationTabs([{label:"x",nodes:[n]}]),false);});
test("payload part count mismatch cannot receive whole-major text",async()=>{const f=fixture(),r=pastExplanationReader(f.pin);const v=structuredClone(view);v.questions[0].parts.push({slot:"1.2",number:"b",points:5});assert.equal(await r.get(f.bank,record,plan,auth,v,{...keys,"1.2":{correct:1}},"17","1.1"),null);});
test("whole-major index missing or split hash cannot advertise or fetch any part",async()=>{
 const f=fixture();const v=structuredClone(view);v.questions[0].parts.push({slot:"1.2",number:"b",points:5});
 const k={...keys,"1.2":{correct:3}};const second={slot:"1.2",number:"1",part:"b",points:5,ordinals:[3],sha256:f.slots[1].sha256};
 for(const slots of [[f.slots[0]],[f.slots[0],second]]){
  const clone=structuredClone(f.idx);clone.papers[0].slots=slots;const r=pastExplanationReader(f.put(clone));
  assert.deepEqual(await r.slots(f.bank,record,plan,auth,v,k,null),[]);
  assert.equal(await r.get(f.bank,record,plan,auth,v,k,null,"1.1"),null);
 }
});
test("preserve safe SVG tspan position offsets from exact source",()=>{
 const safe=node("svg",{viewBox:"0 0 100 100"},[node("text",{},[node("tspan",{dx:"1",dy:"1.2em"},["日本語"])])]);
 assert(validExplanationTabs([{label:"図",nodes:[safe]}]));
 const unsafe=structuredClone(safe);unsafe.c[0].c[0].a.dy="url(https://invalid.test/)";
 assert.equal(validExplanationTabs([{label:"図",nodes:[unsafe]}]),false);
});

test("v2 tuples preserve v1 selection, cache isolation and rollback",async()=>{
 const f=fixture(),idx=structuredClone(f.idx);
 idx.schema="past-explanations-index/v2";
 idx.papers[0].slots=f.slots.map(s=>[s.slot,s.number,s.part,s.points,s.ordinals,s.sha256]);
 const r=pastExplanationReader(f.put(idx)),old=pastExplanationReader(f.pin);
 const args=[record,plan,auth,view,keys,"17"];
 assert.deepEqual(await r.slots(f.bank,...args),["1.1","2.1"]);
 const reads=f.reads();
 assert.deepEqual(await r.slots(f.bank,...args),["1.1","2.1"]);
 assert.equal(f.reads(),reads);
 assert.deepEqual(await r.slots(fixture().bank,...args),[]);
 assert.deepEqual(await r.get(f.bank,...args,"2.1"),{tabs});
 assert.deepEqual(await old.slots(f.bank,...args),["1.1","2.1"]);
 for(const change of [x=>x.admission="candidate-not-admitted",x=>x.papers[0].slots[0].pop(),
   x=>x.papers[0].slots[0][3]="5",x=>x.papers[0].slots[0][4]=[],
   x=>x.papers[0].slots.push(x.papers[0].slots[0]),x=>x.papers[0].term="a".repeat(262144)]){
  const bad=structuredClone(idx);change(bad);
  assert.deepEqual(await pastExplanationReader(f.put(bad)).slots(f.bank,...args),[]);
 }
});
