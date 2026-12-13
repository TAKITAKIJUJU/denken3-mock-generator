import {test} from "node:test";
import assert from "node:assert/strict";
import {runtime} from "./test-runtime.mjs";
import {installSignedFixture} from "./completion-multi-fixture.mjs";

const shapes={
  theory:{count:18,graded:20,optional:2,seconds:5400,select:["17","18"]},
  power:{count:17,graded:20,optional:0,seconds:5400,select:[null]},
  law:{count:13,graded:16,optional:0,seconds:3900,select:[null]},
};
const protectedKeys = new Set(["correct","lines","rationales","formula","solution_figure","owner","dedupe","frozen"]);
function assertKeyless(value) {
  for (const [key,item] of Object.entries(value ?? {})) {
    assert(!protectedKeys.has(key),key);
    if (item && typeof item==="object") assertKeyless(item);
  }
}

for (const signed of [false,true]) test(
    (signed?"signed multi: ":"")+"three subjects × A/B/C/D-fixed/D-variable/E/F: isolated API, graded routes and history",async t=>{
  const r=await runtime("","",true,{completion:true});
  t.after(()=>r.dispose());
  if (signed) await installSignedFixture(r);
  else await r.replace(await r.completion());
  let ip=30, serial=0;
  const nonce = () => "completion-int-"+String(++serial).padStart(8,"0");
  for (const [subject,shape] of Object.entries(shapes)) {
    const index=Object.keys(shapes).indexOf(subject);
    const opened=await r.request("/api/courses");
    const cookie=opened.headers.get("set-cookie").split(";")[0];
    const available=await opened.json();
    assert.equal(available.courses.filter(c=>c.subject===subject).length,3);
    assert(available.jobs && available.completionStudy);
    assert(!available.hold && available.courses.every(c=>c.available));
    assert(available.variableMocks.every(p=>p.synthetic===!signed && p.heldCount===0));
    let ownerCookie=cookie;
    async function request(path,values,status=200,headers={}) {
      const response=await r.request("/api/"+path,values,{cookie:ownerCookie,ip:"192.0.2."+(ip++),...headers});
      const out=await response.json();
      assert.equal(response.status,status,subject+" "+path+" "+(out.error||""));
      return out;
    }
    async function round(plan,{full,select,mode}) {
      assert.equal(plan.stage,"ready",JSON.stringify({mode,stage:plan.stage,reason:plan.reasonCode}));
      assertKeyless(plan);
      const start={planId:plan.planId,request:nonce()};
      const state=await request("start",start);
      assertKeyless(state);
      assert((await request("start",start)).id===state.id);
      assert.equal(state.result,null);
      if (full) {
        const {view}=state;
        assert.equal(view.questions.length,shape.count);
        assert.equal(view.seconds,shape.seconds);
        assert.equal(view.questions.filter(q=>q.optional).length,shape.optional);
        assert.equal(view.maximum,100);
        if (!shape.optional)
          await request("save",{id:state.id,selected:"17",answers:{},flags:[],write_version:0},409);
      } else assert.equal(state.view.questions.length,plan.count);
      const values={id:state.id,selected:select,answers:{"1.1":"5"},flags:["1"],write_version:0};
      const saved=await request("save",values);
      assertKeyless(saved);
      const resumed=await request("session",{id:state.id});
      assertKeyless(resumed);
      assert.equal(resumed.answers["1.1"],"5");
      assert.equal(resumed.selected,select);
      const result=await request("submit",{...values,write_version:saved.write_version});
      assert.equal(Object.keys(result.review).length,full?shape.graded:plan.graded);
      assert.equal(result.result.unanswered+1,Object.keys(result.review).length);
      assert.equal((await request("history")).history[0].mode,mode);
      return state;
    }
    const fn = (path, fields) => request(path,{request:nonce(),...fields});
    const eBody = {poolId:subject+"-pool-E",topic:"all",size:8,policy:"random",seed:9};
    const noWeakness=await fn("reinforce",{poolId:eBody.poolId,size:2,policy:"random"});
    assert.equal(noWeakness.stage,"insufficient");
    await round(await fn("plans",{index:3*index}),{full:true,select:shape.select[0],mode:"A"});
    await round(await fn("plans",{index:3*index+1}),{full:true,select:shape.select.at(-1),mode:"C"});
    await round(await fn("plans",{index:3*index+2}),{full:true,select:shape.select[0],mode:"D"});
    for (const mode of ["B","D"])
      await round(await fn("plans",{poolId:subject+"-pool-"+mode,policy:"random",seed:9}),{full:true,select:shape.select.at(-1),mode});
    await round(await fn("plans",eBody),{full:false,select:null,mode:"E"});
    const f=await fn("reinforce",{poolId:eBody.poolId,size:2,policy:"random"});
    const fAttempt=await round(f,{full:false,select:null,mode:"F"});
    const history=await request("history");
    assert.equal(history.history[0].format,"weakness_drill");
    const metric=await request("analysis?subject="+subject+"&mode=F");
    assert.equal(metric.trend.length,1);
    const mistakes=await request("mistakes?subject="+subject+"&mode=F&status=all");
    assert(mistakes.rows.some(x=>x.id===fAttempt.id && x.available));
    assertKeyless(mistakes);
    const joblist=await request("jobs");
    assert(joblist.jobs.some(x=>x.jobId===f.jobId && x.attemptId===fAttempt.id && !x.startable));
    assertKeyless(joblist);
    ownerCookie=(await r.request("/api/courses",undefined,{ip:"192.0.2."+(ip++)})).headers.get("set-cookie").split(";")[0];
    assert.equal((await request("jobs")).jobs.length,0);
    assert.equal((await request("mistakes?subject="+subject)).rows.length,0);
    await request("session",{id:fAttempt.id},404);
  }
});

test("new completion routes are not installed outside isolated entry",async t=>{
  const r=await runtime("","",true,{completion:true,isolated:"no"});
  t.after(()=>r.dispose());
  for (const [path,body] of [["jobs",undefined],["jobs",{}],["mistakes",undefined],["activity",{}],["reinforce",{}]])
    assert.equal((await r.request("/api/"+path,body)).status,404);
});
