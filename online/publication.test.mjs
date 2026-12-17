import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {execFileSync} from "node:child_process";
import {privateRuntime} from "./personal-test-runtime.mjs";
import {publication} from "./publication.mjs";

import {fingerprint,summary,versions} from "./contracts.mjs";

function compile(records=[]){
  return JSON.parse(execFileSync(process.env.PYTHON||"python3",
    ["-c","import json,sys; from tools.production_cbt import build;print(json.dumps(build(json.load(sys.stdin))))"],
    {cwd:new URL("../",import.meta.url),input:JSON.stringify(records),maxBuffer:4000000}));
}

test("production Worker can list an empty shelf with old catalog present and denies old starts",async()=>{
  const productionModules=compile();
  const body=JSON.stringify({schema:2,personal:{purpose:"denken3-owner-only-v1"},members:{},
    pools:[],retained:[],enemies:[],courses:[{label:"legacy",mode:"D",keys:[]}]});
  const pin=createHash("sha256").update(body).digest("hex");
  const {request,instance}=await privateRuntime({objects:[[pin,body]],pin,productionModules});
  try{
    const screen=await request("/");
    assert.equal(screen.status,200);
    assert.match(await screen.text(),/過去問そのまま/);
    const response=await request("/api/courses");
    assert.equal(response.status,200);
    assert.equal(response.headers.get("X-CBT-View-Scope"),"entitled");
    const data=await response.json();
    assert.deepEqual(data.courses,[]);
    assert.deepEqual(data.assembly,{});
    assert.deepEqual(data.history,[]);
    const requestId="1".repeat(32);
    for(const [path,doc] of [["plans",{index:0}],["start",{planId:crypto.randomUUID()}],
      ["instant",{}],["reinforce",{}],["jobs",{}]]){
      const r=await request("/api/"+path,{...doc,request:requestId});
      assert.equal(r.status,["plans","start"].includes(path)?409:404,path);
    }
  }finally{await instance.dispose();}
});

for(const subject of ["theory","power","law"]){
  test(subject+" publication rules, review and stale legal approval",()=>{
    const theory=subject==="theory",law=subject==="law";
    const profile={subject,legal_reference_day:"2025-01-01",maximum:100,minutes:law?65:90,a:Array(law?10:14).fill(law?6:5),
      required_b:law?[[6,7],[6,7],[7,7]]:Array(theory?2:3).fill([5,5]),
      optional_b:theory?[[5,5],[5,5]]:[]};
    const keys=["id"],slot={correct:1,formula:"",rationales:[],tabs:{},basis:"条文"};
    const course={keys,mode:"A",choices:theory?[16,17]:[],rules:{year:2025,profile}};
    const record={status:"approved",hold:false,subject,keys,kind:"past",year:2025,index:0,
      catalog:"pin",current:true,referenceDay:"2025-01-01",validThrough:"2026-01-01",slots:{x:slot}};
    const gate=publication([record],()=>new Date("2025-01-01"));
    const offers=()=>gate.offers("pin",{courses:[course]});
    assert.equal(offers().length,1);
    const plan={keys,catalog:"pin",edition:course};
    assert.equal(gate.match(plan,offers()),record);
    assert.equal(gate.match({...plan,generated:{}},offers()),undefined);
    const data={keys:{x:{correct:1,formula:"",rationales:[]}}};
    gate.enrich(data,record);
    assert.equal(data.keys.x.tabs,undefined);
    if(law) assert.equal(data.keys.x.legal.day,record.referenceDay);
    data.keys.x.correct=2;
    assert.throws(()=>gate.enrich(data,record));
    profile.minutes--;
    assert.deepEqual(offers(),[]);
    profile.minutes++;
    if(law){
      record.validThrough="2024-12-31";
      assert.deepEqual(offers(),[]);
    }
    record.hold=true;
    assert.deepEqual(offers(),[]);
  });
}

// Exercise the same D1, R2, browser identity, grading and projection boundaries
// as the release using synthetic records kept entirely in the test process.
test("online launch, resume, score and review on all four grading routes",async()=>{
  const objects=new Map(), records=[];
  const put=value=>{
    const body=JSON.stringify(value),pin=createHash("sha256").update(body).digest("hex");
    objects.set(pin,body);
    return pin;
  };
  const catalog={schema:2,personal:{purpose:"denken3-owner-only-v1"},members:{},
    pools:[],retained:[],enemies:[],courses:[]};
  for(const subject of ["theory","power","law"]){
    const law=subject==="law",theory=subject==="theory";
    const profile={id:subject+"-upper",subject,revision:1,session:"2025-08-31",minutes:law?65:90,
      paper_url:"https://example.invalid/q",answers_url:"https://example.invalid/a",
      rules_state:"recorded-topic-and-scoring",legal_reference_day:law?"2025-01-01":null,
      maximum:100,a:Array(law?10:14).fill(law?6:5),
      required_b:law?[[6,7],[6,7],[7,7]]:Array(theory?2:3).fill([5,5]),
      optional_b:theory?[[5,5],[5,5]]:[]};
    const slots=[...profile.a.map(n=>[n]),...profile.required_b,...profile.optional_b]
      .map((points,i)=>({number:String(i+1),section:points.length===1?"A":"B",
        group:theory&&i>=16?"B":null,points}));
    const rules={profile,sitting:subject+":2025:first",year:2025,term:"first",slots};
    const keys=[],notes={};
    for(const {number,points} of slots){
      const parts=points.map((value,j)=>{
        const rationales=["甲","乙","丙","丁","戊"];
        const easy={goal:"目的",originalHint:"導入",steps:[{idea:"理由"}],
          choice_reason:rationales,conclusion:"正答は①です。",checks:["検算"]};
        const tactical={priority:"標準",first_glance_cues:["手がかり"],
          combat_steps:[{step:1,action:"整理"},{step:2,action:"照合"}],what_you_can_ignore:[],
          conditions_and_risks:{valid_conditions:"条件",error_risks:"注意"},
          fallback_if_blocked:"",transfer_to_unseen:"応用"};
        notes[number+"."+(j+1)]={correct:1,formula:"",rationales,tabs:{easy,tactical},basis:"検証条文"};
        return {number:points.length===1?"":j?"(b)":"(a)",prompt:"確認",columns:[],
          choices:rationales.map((text,i)=>({id:"opt"+i,text,cells:[],math:""})),
          points:value,correct:1,lines:["補足"],rationales,formula:""};
      });
      const row={number,stem:subject+number,figure:"",solution_figure:"",parts};
      const id=subject+number;
      const meta={id,family:id,revision:1,topic:"test",secondary:[],legal:law,
        day:profile.legal_reference_day,origin:{kind:"original"}};
      const binding={object:put(row),meta,rules:await fingerprint(rules),slot:number};
      const key=await fingerprint(binding);
      keys.push(key);
      catalog.members[key]={binding,state:"owner-personal",scope:"private-original",versions:await versions(row,rules)};
    }
    const c={label:subject,note:"",rules,mode:"D",keys,choices:theory?[16,17]:[],shuffled:false};
    records.push({index:records.length,subject,keys,slots:notes,title:subject,kind:"original",
      current:true,status:"approved",hold:false,referenceDay:profile.legal_reference_day,validThrough:"2099-12-31"});
    catalog.courses.push({...c,...summary(c)});
  }
  const pin=put(catalog);
  const productionModules=compile(records.map(r=>({...r,catalog:pin})));
  const {request,instance}=await privateRuntime({objects,pin,productionModules});
  async function api(path,doc){
    const response=await request("/api/"+path,doc);
    assert.equal(response.status,200,path);
    return response.json();
  }
  try{
    assert.equal((await api("courses")).courses.length,3);
    for(const [index,selected] of [[0,"17"],[0,"18"],[1,null],[2,null]]){
      const nonce=crypto.randomUUID().replaceAll("-","");
      const {planId}=await api("plans",{index,request:nonce});
      const start=await api("start",{planId,request:nonce});
      assert.equal(start.view.seconds,index===2?3900:5400);
      assert.doesNotMatch(JSON.stringify(start),/"(?:correct|tabs|rationales)"/);
      const {id}=start;
      const answers=Object.fromEntries(start.view.questions.filter(q=>!q.optional||q.number===selected)
        .flatMap(q=>q.parts.map(p=>[p.slot,"1"])));
      const edit={id,answers,selected,flags:[],write_version:start.write_version};
      await api("save",edit);
      const resumed=await api("session",{id});
      assert.deepEqual(resumed.answers,answers);
      const result=await api("submit",{...edit,write_version:resumed.write_version});
      assert.equal(result.result.score,100);
      assert.equal(Object.keys(result.review).length,index===2?16:20);
      assert.ok(result.review["1.1"].tabs.tactical);
      if(index===2) assert.equal(result.review["1.1"].legal.day,"2025-01-01");
    }
  }finally{await instance.dispose();}
});

test("official fallback preserves source explanations and cannot enter practice or bypass law checks",()=>{
  const gate=publication(), key={correct:2,lines:["確認"]};
  const record={subject:"power",kind:"past",slots:{a:{fallback:"official",correct:2}}};
  const apply=r=>gate.enrich({keys:{a:key}},r);
  apply(record);
  assert.deepEqual(key,{correct:2,lines:["確認"]});
  assert.throws(()=>apply({...record,kind:"topic"}));
  assert.throws(()=>apply({...record,subject:"law"}));
  key.correct=1;
  assert.throws(()=>apply(record));
});

test("past archives require an owner session, catalog pin and exact saved membership", async()=>{
  const {permitted}=await import("./contracts.mjs");
  const r={kind:"past",catalog:"test",archive:"b".repeat(64),year:2024,term:"second",
    subject:"theory",numbers:["2","16","17","18"],choices:[2,3],maximum:25,seconds:5400,title:"収録分"};
  const gate=publication([r]);
  const auth={mode:"owner-personal",ok:true};
  assert.equal(gate.registry("test",{ok:true,mode:"guest"}).size,0);
  assert.equal(gate.registry("other",auth).size,0);
  auth.papers=gate.registry("test",auth);
  const plan=gate.planPaper(r,auth);
  assert.equal(permitted({schema:2},plan,auth),true);
  assert.equal(permitted({schema:2},{...plan,choices:[]},auth),false);
  assert.equal(permitted({schema:2},plan,{...auth,papers:new Map()}),false);
  assert.equal(gate.registry("test",{...auth,ok:false}).size,0);
  assert.equal(publication([{...r,kind:"topic"}]).registry("test",auth).size,0);
});

test("law math restores ordered blocks and rejects missing or extra references",async()=>{
  const {restoreMath}=await import("./owner-past.mjs");
  const m="<small>数式データ未収録（元の解説も参照）</small>";
  const f='<math display="block"><mn>1</mn></math>';
  const rows=()=>[{parts:[{imported:[m+m,"攻略"]}]}];
  const data=rows();
  restoreMath(data,[f,f+f]);
  assert.deepEqual(data[0].parts[0].imported,[f+f+f,"攻略"]);
  assert.throws(()=>restoreMath(rows(),[f]));
  assert.throws(()=>restoreMath(rows(),[f,f,f]));
});

test("old papers keep observed one- and two-part slots irrespective of position",async()=>{
  const {planPaper}=await import("./owner-past.mjs");
  const r={subject:"theory",year:2001,term:"annual",numbers:["10","11","12"],partCounts:[1,2,1]};
  assert.deepEqual(planPaper(r,{}).entries.map(e=>e.order.length),[1,2,1]);
});

test("escaped inline law references use zero-based dictionary IDs",async()=>{
  const {restoreInline}=await import("./owner-past.mjs");
  const ref="&lt;span class=&quot;inline&quot; data-m=&quot;0&quot;&gt;&lt;/span&gt;";
  const html='<math display="inline"><mn>2</mn></math>';
  assert.equal(restoreInline(ref+ref,[{html}]),html+html);
  assert.throws(()=>restoreInline(ref,[]));
});
