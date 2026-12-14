import test from "node:test";
import assert from "node:assert/strict";
import {analysis,canonicalTopic,isCanonicalTopic,nativeTopic,weakSupply} from "./analysis.mjs";
import {runtime} from "./test-runtime.mjs";
import {fingerprint} from "./contracts.mjs";

test("T01: subject-qualified catalog identity, exact aliases and unresolved scopes",()=>{
  const topics={
    theory:"静電気 電磁気 単相交流 三相交流 電子理論 電子回路 直流回路 過渡現象 電気計測",
    power:"送電 変電設備 電気材料 配電 汽力発電 水力発電 原子力発電 新エネルギー 地中送電",
    law:"法令系 技術基準・解釈系 B問題 電気施設管理"
  };
  const identities=new Set();
  for(const [subject,labels] of Object.entries(topics)) for(const name of labels.split(" ")){
    const id=subject+":"+name;
    assert(isCanonicalTopic(subject,id));
    assert.equal(canonicalTopic(subject,name),id);
    assert(!isCanonicalTopic(subject,name));
    assert(!isCanonicalTopic(subject,null));
    for(const s of Object.keys(topics).filter(s=>s!==subject)){
      assert.equal(canonicalTopic(s,id),null);
      assert.equal(canonicalTopic(s,name),null);
    }
    identities.add(id);
  }
  assert.equal(identities.size,22);
  assert.equal(canonicalTopic("power","underground_transmission"),"power:地中送電");
  assert.equal(canonicalTopic("power","steam"),"power:汽力発電");
  assert.equal(canonicalTopic("law","施設管理"),"law:電気施設管理");
  assert.equal(canonicalTopic("law","電技・解釈"),"law:技術基準・解釈系");
  for(const key of ["B","b","B問","電気事業法","その他法令","法令 ","constructor","__proto__"])
    assert.equal(canonicalTopic("law",key),null);
  for(const key of ["thermal","火力発電","架空送電","distributed_generation_storage","その他の発電"])
    assert.equal(canonicalTopic("power",key),null);
  assert.equal(nativeTopic("power","law:法令系",["law:法令系"]),null);
  assert.equal(nativeTopic("power","power:汽力発電",["火力発電","thermal"]),null);
  assert.equal(nativeTopic("law","電気事業法",["law:法令系"]),null);
  assert.equal(nativeTopic("law","law:法令系",["その他法令","電気事業法"]),null);
  assert.equal(nativeTopic("law","law:法令系",["statutes"]),"statutes");
  assert.equal(weakSupply("theory",[{topic:"theory:単相交流",state:"insufficient_data"}],["ac"]),null);
});

test("T01: read-only aggregation, no split attempts, no forced assignments",async()=>{
  const now=1800000000;
  const make=(topic,i)=>({topic,points:5,first:false,earned:i?0:5,
    status:i?"wrong":"correct",secondary:["power:配電"],skills:["example"]});
  const sample=(mode,topics,date)=>({finished:date,result:JSON.stringify({score:5,maximum:topics.length*5}),
    snapshot:JSON.stringify({mode,schema:1,elapsed:120,subject:"power",parts:topics.map(make),score:5,maximum:topics.length*5})});
  const rows=[
    sample("C",["power:水力発電","hydro","thermal","火力発電","other","power:汽力発電"],now),
    sample("E",["水力発電","hydro","power:水力発電"],now-1)];
  const before=JSON.stringify(rows);
  const db={prepare(sql){assert.match(sql,/^\s*SELECT/i);return {bind:()=>null};},
    batch:async()=>[{results:rows},{results:[]}]};
  const report=topic=>analysis(db,"local",new URLSearchParams({subject:"power",topic}),now);
  const data=await report("");
  assert.deepEqual([data.totals.gradedParts,data.totals.earnedPoints,data.totals.maxPoints,data.totals.attempts],[9,10,45,2]);
  assert.equal(data.topics.length,5);
  assert(!data.topics.some(t=>t.topic==="power:配電"));
  assert.equal(data.primaryTopics.filter(t=>t.resolution==="ambiguous").length,2);
  assert.equal(data.primaryTopics.filter(t=>t.resolution==="unknown").length,1);
  for (const key of ["hydro","水力発電","power:水力発電"]) {
    const group=await report(key);
    assert.deepEqual([group.totals.gradedParts,group.totals.attempts,group.totals.earnedPoints],[5,2,10]);
  }
  assert.equal(JSON.stringify(rows),before);
});

test("T02: synthetic C -> graded snapshots -> same-subject F via native signed stock",async t=>{
  const r=await runtime("","",true,{completion:true});
  t.after(()=>r.dispose());
  const bank=await r.phase2({variants:1}), paper=await r.paper(1,"C");
  const course=paper.courses[0];
  for (const [i,key] of course.keys.entries()) {
    const m=paper.members[key];
    const meta=m.binding.meta;
    meta.topic="theory:単相交流";
    meta.secondary=["theory:直流回路"];
    meta.demand={level:"standard",skills:["example"],stages:2};
    const id=await fingerprint(m.binding);
    for(const gate of ["rights","specialist"]) for(const receipt of Object.values(m[gate])) receipt.target=id;
    bank.members[id]=m;
    course.keys[i]=id;
  }
  bank.courses.push(course);
  await r.replace(bank);
  const cookie=(await r.request("/api/courses")).headers.get("set-cookie").split(";")[0];
  let step=0;
  async function api(path,doc) {
    const res=await r.request("/api/"+path,doc,{cookie,ip:"192.0.2."+(++step)});
    const body=await res.json();
    assert.equal(res.status,200,path+" "+(body.error||""));
    return body;
  }
  const intent=()=>({poolId:"pool-E",size:3,request:crypto.randomUUID(),policy:"random"});
  for (let i=0;i<2;i++) {
    const {planId}=await api("plans",{index:bank.courses.length-1,request:crypto.randomUUID()});
    const a=await api("start",{planId,request:crypto.randomUUID()});
    await api("submit",{id:a.id,write_version:a.write_version,answers:{},flags:[],selected:"17"});
    if(!i) assert.equal((await api("reinforce",intent())).reasonCode,"insufficient_data");
  }
  const db=await r.db();
  const read=async()=> (await db.prepare("SELECT snapshot,result FROM attempts ORDER BY id").all()).results;
  const before=await read();
  const report=await api("analysis?subject=theory&mode=C&topic=ac");
  assert.equal(report.topics.length,1);
  assert.equal(report.topics[0].topic,"theory:単相交流");
  assert.equal(report.weaknesses[0].state,"weak");
  assert.equal(report.weaknesses[0].gradedParts,40);
  assert.deepEqual(report.options.secondary,["theory:直流回路"]);
  const mistakes=await api("mistakes?subject=theory&mode=C&topic=ac");
  assert.equal(mistakes.rows.length,40);
  assert.equal(mistakes.primaryTopics.length,1);
  assert.equal(mistakes.primaryTopics[0].displayName,"単相交流");
  assert(mistakes.primaryTopics[0].acceptedKeys.includes("ac"));
  assert(mistakes.rows.every(m=>m.available&&m.primaryId==="theory:単相交流"));
  const p=await api("reinforce",intent());
  assert.deepEqual([p.mode,p.topic,p.count,p.basis?.attempts],["F","ac",3,2]);
  assert.deepEqual(await read(),before);
});
