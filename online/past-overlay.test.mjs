import test from "node:test";
import assert from "node:assert/strict";
import {createHash,randomUUID} from "node:crypto";
import {gzipSync} from "node:zlib";
import {readFile} from "node:fs/promises";
import {canonicalBytes,fingerprint} from "./contracts.mjs";
import {publication} from "./publication.mjs";
import {pastPresentationPrefix as pre} from "./past-presentation.mjs";
const hash=b=>createHash("sha256").update(b).digest("hex"),bytes=x=>Buffer.from(JSON.stringify(x));
const auth={ok:true,mode:"owner-personal"},nums=["1","2","3","4","5"];
const txt=s=>[{text:s}],tree=(tag,attrs={},children=[])=>({tag,attrs,children});
const frac={alt:"one half",math:{tag:"math",children:[{tag:"mfrac",children:["1","2"].map(s=>({tag:"mn",children:[s]}))}]}};
async function fixture(legacy=false,mutate=()=>{}){
  const store=new Map(),calls=[],put=(prefix,b)=>{const d=hash(b);store.set(prefix+d,b);return d;};
  const bank={get:async k=>{calls.push(k);const b=store.get(k);return b?new Blob([b]):null;}};
  const catalog=put("cbt/v1/",bytes({schema:2,personal:{purpose:"denken3-owner-only-v1"},members:{},pools:[],retained:[],enemies:[],courses:[]}));
  const rows=["3","8"].map((number,i)=>({number,stem:"original "+number,figure:"",solution_figure:"",parts:[
    {number:"",points:5,correct:i+1,columns:[],prompt:"original",choices:nums.map(s=>({text:"old "+s,math:"",cells:[],...(legacy?{id:"printed-"+s}:{})})),lines:["original"],rationales:[],formula:""}]}));
  let r={catalog,kind:"past",index:10000,subject:"power",year:2026,term:"first",maximum:10,seconds:300,choices:[],
    numbers:rows.map(q=>q.number),count:2,partCounts:[1,1],listed:2,graded:2,optional:0,title:"synthetic"};
  let p,identity;
  if(legacy){const keys=[],objects=[],entries=[];
    for(const q of rows){
      const object=put("cbt/v1/",canonicalBytes(q)),binding={object,slot:q.number,meta:{id:"example-"+q.number}};
      keys.push(await fingerprint(binding));objects.push(object);entries.push({binding,order:[q.parts[0].choices.map(c=>c.id)]});
    }
    r={...r,keys};identity={catalog,members:keys};p={catalog,authorization:auth.mode,edition:{mode:"A",keys},keys,objects,entries};
  }else{r.archive=put("cbt/v1/",gzipSync(bytes(rows)));identity={catalog,archive:r.archive};p=publication().planPaper(r,auth);}
  const data={schema:"past-presentation-paper/v1",identity:structuredClone(identity),questions:rows.map((q,i)=>({
    position:i+1,number:q.number,member:legacy?p.keys[i]:null,object:legacy?p.objects[i]:null,stem:[...txt("New "),frac],
    figure:tree("svg",{viewBox:"0 0 100 60"},[tree("line",{x1:"0",y1:"0",x2:"40",y2:"30",stroke:"black"}),tree("text",{x:"40",y:"30"},["X & Y"])]),
    parts:[{number:"",correct:q.parts[0].correct,order:[...p.entries[i].order[0]],sourceIds:q.parts[0].choices.map(c=>c.id??null),
      prompt:[],choices:nums.map(s=>txt("new "+s))}]}))};
  const index={schema:"past-presentation-index/v1",papers:[{identity:structuredClone(identity),sha256:null}]};
  mutate({r,p,rows,data,index});const shard=put(pre,bytes(data));index.papers[0].sha256=shard;const pin=put(pre,bytes(index));
  const gate=publication([r],undefined,[],pin);
  return {store,calls,bank,rows,r,p,gate,shard,pin,catalog};
}
const run=(s,rows=s.rows)=>s.gate.presentPast({BANK:s.bank},s.r,s.p,rows);
for(const legacy of [false,true]){
  const label=legacy?"legacy member+object":"archive";
  test(label+": projection changes only display of exact frozen coordinates",async()=>{
    const s=await fixture(legacy),rows=legacy?s.rows:await s.gate.readPaper({BANK:s.bank},s.r);
    const original=JSON.stringify(rows),frozen=JSON.stringify(s.p),out=await run(s,rows);
    assert.notEqual(out,rows);assert.equal(out[0].stem,"New one half");assert.match(out[1].stemRuns[1].mathml,/<mfrac>/);
    assert.match(out[1].figure,/<svg xmlns=.*X &amp; Y/);
    for(const [i,q] of out.entries()){
      const a=q.parts[0],b=rows[i].parts[0];for(const k of ["number","points","correct","lines","formula","rationales"])assert.deepEqual(a[k],b[k]);
      assert.deepEqual(a.choices.map(c=>c.id),b.choices.map(c=>c.id));assert.deepEqual(a.choices.map(c=>c.text),nums.map(x=>"new "+x));
    }
    assert.equal(original,JSON.stringify(rows));assert.equal(frozen,JSON.stringify(s.p));
  });
  test(label+": disabled, guest, unlisted, missing and digest-tampered shards are never projected",async()=>{
    const s=await fixture(legacy);
    assert.equal(await publication().presentPast({BANK:s.bank},s.r,s.p,s.rows),s.rows);
    assert.equal(await run({...s,p:{...s.p,authorization:"guest"}}),s.rows);assert.equal(s.calls.length,0);
    const other=await fixture(legacy,({index})=>index.papers[0].identity.catalog="c".repeat(64));
    assert.equal(await run(other),other.rows);assert.equal(other.calls.length,1);
    s.store.set(pre+s.shard,bytes({corrupt:true}));assert.equal(await run(s),s.rows);
    s.store.delete(pre+s.pin);assert.equal(await run(s),s.rows);
  });
}
test("reject entire layer on defective identities, answers, diagrams, formulas, duplicates or scoring fields",async()=>{
  for(const change of [
    q=>q.parts[0].correct=5,q=>q.parts[0].order.reverse(),q=>q.parts[0].sourceIds.fill("unknown"),
    q=>q.position=1,q=>q.number="7",q=>q.parts[0].choices.pop(),q=>q.parts[0].points=2,
    q=>q.parts[0].choices[1]=q.parts[0].choices[0],q=>q.stem=txt(String.raw`x=\frac{1}{2}`),
    ...["image","script","foreignObject"].map(tag=>q=>q.figure=tree("svg",{viewBox:"0 0 4 4"},[tree(tag)])),
    q=>q.figure.attrs.href="not-in-grammar",q=>q.figure.attrs.onclick="not-in-grammar",q=>q.figure="data:image/webp;base64,AA==",
    q=>q.stem=[{alt:"unsupported",math:{tag:"math",children:[{tag:"annotation",children:["example"]}]}}],
  ]){const s=await fixture(false,({data})=>change(data.questions[1]));assert.equal(await run(s),s.rows);}
});
test("legacy members, canonical source content, original id order and full member list must agree",async()=>{
  for(const mutate of [s=>s.data.questions[0].member=s.p.keys[1],s=>s.data.questions[0].object=s.p.objects[1],
    s=>s.data.identity.members.reverse(),s=>s.p.entries[0].binding.meta.id="different",
    s=>s.rows[0].stem="not the current frozen object",s=>s.data.questions[0].parts[0].sourceIds.reverse()]){
    const s=await fixture(true,mutate);assert.equal(await run(s),s.rows);
  }
});
test("isolated authenticated Worker: optional display, save/resume/score, no pre-submit key, fallback preserves result",async()=>{
  const s=await fixture(false),{privateRuntime,runtimeModules}=await import("./personal-test-runtime.mjs");
  const modules={"entry.mjs":`import {guestHandler} from "./guest-entry.mjs";
    import {hasPrivateSession} from "./personal-entry.mjs";import {unifiedHandler} from "./unified-entry.mjs";
    import {publication} from "./publication.mjs";export default unifiedHandler(guestHandler('<html lang="ja"></html>',"",{
    retireSource:false,retireAuthored:false,release:publication(${JSON.stringify([s.r])},undefined,[],${JSON.stringify(s.pin)})}),hasPrivateSession);`};
  for(const n of new Set([...runtimeModules,"guest-entry","unified-entry","publication","owner-past"])){
    modules[n+".mjs"]=await readFile(new URL(n+".mjs",import.meta.url),"utf8");
  }
  const {request,instance,bucket,db}=await privateRuntime({pin:s.catalog,objects:[...s.store].filter(([k])=>k.startsWith("cbt/v1/")).map(([k,b])=>[k.slice(7),b]),productionModules:modules});
  try{
    for(const [k,b] of s.store)if(k.startsWith(pre))await bucket.put(k,b);
    async function api(endpoint,doc){const r=await request("/api/"+endpoint,doc);assert.equal(r.status,200,endpoint);return r.json();}
    const planned=await api("plans",{index:s.r.index,request:randomUUID()});
    const start=await api("start",{planId:planned.planId,request:randomUUID()});
    assert.equal(start.view.questions[0].stemRuns[1].mathml.includes("<mfrac>"),true);
    assert.deepEqual(start.view.questions.map(q=>q.number),["3","8"]);assert.equal(start.review,undefined);
    assert.doesNotMatch(JSON.stringify(start.view),/"(correct|sourceIds|order|member|object|answer_index|identity|lines)"\s*:/);
    const original=await db.prepare("SELECT plan FROM attempts WHERE id=?").bind(start.id).first();
    const work={id:start.id,selected:null,answers:{"1.1":"1","2.1":"2"},flags:[]};
    const saved=await api("save",{...work,write_version:start.write_version});
    const resumed=await api("session",{id:start.id});assert.deepEqual(resumed.answers,work.answers);
    const finish=await api("submit",{...work,write_version:saved.write_version});assert.equal(finish.result.score,10);
    await bucket.delete(pre+s.shard);
    const fallback=await api("session",{id:start.id});assert.equal(fallback.view.questions[0].stem,"original 3");
    assert.deepEqual(fallback.result,finish.result);assert.deepEqual(fallback.review,finish.review);
    assert.deepEqual(await db.prepare("SELECT plan FROM attempts WHERE id=?").bind(start.id).first(),original);
    const noOwner=await request("/api/session",{id:start.id},{cookie:""});assert.notEqual(noOwner.status,200);
  }finally{await instance.dispose();}
});
