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
    position:i+1,number:q.number,member:legacy?p.keys[i]:null,object:legacy?p.objects[i]:null,stem:[...txt("New "),structuredClone(frac)],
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

test("closed typed MathML variants survive the actual past-paper renderer",async()=>{
  const s=await fixture(false,({data})=>{
    data.questions[0].stem=[{alt:"vector",math:{tag:"math",attrs:{display:"inline"},children:[
      {tag:"mover",attrs:{accent:"true"},children:[
        {tag:"mi",attrs:{mathvariant:"bold"},children:["A"]},{tag:"mo",children:["→"]}]},
      {tag:"mtext",children:[" "]},{tag:"mtext",children:['"B"']}]}}];
  });
  const out=await run(s),view=structuredClone(out);
  s.gate.presentPaper(view,out,s.r);
  assert.match(view[0].stemRuns[0].mathml,/accent="true"/);
  assert.match(view[0].stemRuns[0].mathml,/mathvariant="bold"/);
  for(const attrs of [{onclick:"x"},{display:"elsewhere"},{style:"x"}]){
    const bad=await fixture(false,({data})=>data.questions[0].stem[1].math.attrs=attrs);
    assert.equal(await run(bad),bad.rows);
  }
});
test("graphical choices stay bound to five distinct options; unsafe, duplicate or empty diagrams rejected",async()=>{
  const make=n=>tree("svg",{viewBox:"0 0 50 50"},[tree("circle",{cx:String(n+1),cy:"15",r:"1"})]);
  const install=({data})=>{data.questions[0].parts[0].choices=nums.map((v,i)=>[{diagram:make(i),alt:"shape "+v}]);};
  const good=await fixture(false,install);
  const out=await run(good);
  assert.equal(new Set(out[0].parts[0].choices.map(c=>c.math)).size,5);
  assert(out[0].parts[0].choices.every(c=>c.math.startsWith("<svg ")&&c.text.startsWith("shape ")));
  for(const mutate of [ch=>ch[0][0].diagram=null,ch=>ch[0][0].diagram=ch[1][0].diagram,
    ch=>ch[0][0].alt="原図の（１）",ch=>ch[0][0].diagram.attrs.href="elsewhere",
    ch=>ch[0].push({diagram:make(10),alt:"extra"})]){
    const bad=await fixture(false,s=>{install(s);mutate(s.data.questions[0].parts[0].choices);});
    assert.equal(await run(bad),bad.rows);
  }
});
test("published native-required form never falls back to old page scans or partially verified output",async()=>{
  const s=await fixture(false,({r})=>{r.nativePresentationRequired=true;r.nativePresentationCount=2;});
  assert.notEqual(await run(s),s.rows);
  const badCount={...s,r:{...s.r,nativePresentationCount:1}};
  await assert.rejects(run(badCount),/native presentation/);
  s.store.delete(pre+s.shard);
  await assert.rejects(run(s),/native presentation/);
  for(const f of ["data:image/webp;base64,AAAA","https://example.invalid/old.pdf#page=1"]){
    const s2=await fixture(false,({r,rows})=>{r.nativePresentationRequired=true;r.nativePresentationCount=0;rows[0].figure=f;});
    await assert.rejects(publication().presentPast({BANK:s2.bank},s2.r,s2.p,s2.rows),/native presentation/);
  }
});

test("retiring an incorrect grading edition preserves already completed D1 rows and cannot finalize old open attempts",async()=>{
  const s=await fixture(false),{privateRuntime,runtimeModules}=await import("./personal-test-runtime.mjs");
  const mods={};
  for(const n of new Set([...runtimeModules,"guest-entry","unified-entry","publication","owner-past"]))
    mods[n+".mjs"]=await readFile(new URL(n+".mjs",import.meta.url),"utf8");
  const bundle=(active,old)=>({"entry.mjs":`import {guestHandler} from "./guest-entry.mjs";
    import {hasPrivateSession} from "./personal-entry.mjs";import {unifiedHandler} from "./unified-entry.mjs";
    import {publication} from "./publication.mjs";export default unifiedHandler(guestHandler('<html lang="ja"></html>',"",{
    retireSource:false,retireAuthored:false,release:publication(${JSON.stringify(active)},undefined,${JSON.stringify(old)})}),hasPrivateSession);`,...mods});
  const rt=await privateRuntime({pin:s.catalog,objects:[...s.store].filter(([k])=>k.startsWith("cbt/v1/")).map(([k,b])=>[k.slice(7),b]),
    productionModules:bundle([s.r],[]),enableTestModuleRollback:true});
  try{
    const call=async(ep,doc)=>{const r=await rt.request("/api/"+ep,doc);assert.equal(r.status,200,ep);return r.json();};
    const start=async()=>{const p=await call("plans",{index:s.r.index,request:randomUUID()});
      return call("start",{planId:p.planId,request:randomUUID()});};
    const packet=x=>({id:x.id,selected:null,answers:{"1.1":"1","2.1":"2"},flags:[],write_version:x.write_version});
    const previous=await start(),completed=await call("submit",packet(previous)),opened=await start();
    const snapshot=async()=>(await rt.instance.getD1Database("DB")).prepare("SELECT id,result,answers,version,snapshot,plan FROM attempts ORDER BY id").all().then(x=>x.results);
    const oldDB=await snapshot();
    const freshRows=structuredClone(s.rows);freshRows[0].parts[0].correct=3;
    const body=gzipSync(bytes(freshRows)),fresh={...s.r,archive:hash(body)};
    await rt.bucket.put("cbt/v1/"+fresh.archive,body);
    await rt.replaceTestModules(bundle([fresh],[{...s.r,scoringRetired:true}]));
    for(const [ep,doc] of [["session",{id:opened.id}],["save",packet(opened)],["submit",packet(opened)]]){
      assert.equal((await rt.request("/api/"+ep,doc)).status,409);
    }
    const kept=await call("session",{id:previous.id});assert.deepEqual(kept.result,completed.result);
    assert.deepEqual(kept.review,completed.review);assert.equal(kept.view.scoringRetired,true);
    assert.deepEqual(await snapshot(),oldDB);
    const list=await call("courses"),oldRow=list.history.find(x=>x.id===previous.id);
    assert.match(oldRow.label,/採点訂正前/);assert.equal(list.courses.length,1);
    const current=await start(),newScore=await call("submit",packet(current));
    assert.equal(newScore.result.score,5);assert.equal(newScore.view.scoringRetired,undefined);
  }finally{await rt.close();}
});

test("display-only duplicate prompt suffix cannot erase a different formula or second B prompt",async()=>{
  const {presentPaper}=await import("./owner-past.mjs");
  const cases=[
    ["前提です。数値を答えよ。","数値を答えよ。",""],
    [String.raw`前提。値 $\sqrt{9}$ を求めよ。`,String.raw`値 $\sqrt{9}$ を求めよ。`,""],
    [String.raw`前提。値 $\sqrt{9}$ を求めよ。`,String.raw`値 $\sqrt{4}$ を求めよ。`,"keep"],
    ["前提。第一の条件。","第二の条件。","keep"],
  ];
  for(const [stem,prompt,expected] of cases){
    const q={number:"1",stem,parts:[{number:"(a)",prompt,columns:[],choices:[]},{number:"(b)",prompt:"ほかの対象を求めよ。",columns:[],choices:[]}]};
    const original=structuredClone(q);presentPaper([q],[original],{subject:"theory",year:2025});
    assert.equal(Boolean(q.parts[0].prompt),expected==="keep");
    assert.equal(q.parts[1].prompt,"ほかの対象を求めよ。");assert.equal(original.parts[0].prompt,prompt);
  }
});

test("original-paper underline is retained as typed text, never arbitrary markup",async()=>{
  const good=await fixture(false,({data})=>{data.questions[0].stem=[{text:"synthetic "},{text:"condition",underline:true}];});
  const out=await run(good),view=structuredClone(out);
  good.gate.presentPaper(view,out,good.r);
  assert.deepEqual(view[0].stemRuns,[{text:"synthetic "},{text:"condition",underline:true}]);
  for(const input of [{text:"condition",underline:false},{text:"condition",underline:"true"},{text:"<u>x</u>",underline:true},{text:"condition",underline:true,onclick:"x"}]){
    const bad=await fixture(false,({data})=>{data.questions[0].stem=[input];});
    assert.equal(await run(bad),bad.rows);
  }
});
