// No external requests or live bindings, and only synthetic fixtures.
import {randomUUID} from "node:crypto";
import {test} from "node:test";
import assert from "node:assert/strict";
import {internalMode,modeVersionHeader,presentModes} from "./contracts.mjs";
import {runtime} from "./test-runtime.mjs";

test("C30 versioned mode contract keeps archival meanings and leaves old legacy API unambiguous",()=>{
  assert.deepEqual(["A","B","C","D"].map(x=>internalMode(x)),["C","D","E","F"]);
  assert.equal(internalMode("legacy-original"),undefined);
  assert.equal(internalMode("legacy-original",{historical:true}),"A");
  assert.equal(internalMode("constructor"),undefined);
  const input={history:["A","B","C","D","E","F",null].map(mode=>({mode})),
    instant:[{subject:"law",C:true,D:false,F:true,bankTopics:["law:法令系"]}]};
  assert.deepEqual(presentModes(input).history.map(x=>x.mode),["legacy-original","legacy-random","A","B","C","D",null]);
  assert.deepEqual(presentModes(input).instant[0],{subject:"law",A:true,B:false,C:true,D:true,bankTopics:["law:法令系"]});
  const bankOnly=presentModes({instant:[{subject:"law",F:false,bankF:true}]}).instant[0];
  assert.equal(bankOnly.D,true);
  assert.equal(bankOnly.bankF,true);
  assert.equal(Object.hasOwn(bankOnly,"F"),false);
  assert.equal(input.history[0].mode,"A");
});

test("C30 retires direct and cached old A/B starts while preserving replay, resume, scoring and recovery",async t=>{
  const app=await runtime("","",true);
  t.after(()=>app.dispose());
  const catalog=await app.phase2();
  // The synthetic D fixed paper's rows have original provenance. This
  // retirement check needs only an indexed A row, never starts that row.
  const a={...catalog.courses[0],mode:"A"};
  const fixture={...catalog,courses:[...catalog.courses,a]};
  await app.replace(fixture);
  const courses=await app.request("/api/courses");
  const originalCookie=courses.headers.get("set-cookie").split(";")[0];
  const req=(path,data,extra={},cookie=originalCookie)=>app.request("/api/"+path,data,{cookie,extra});
  const intent=()=>({poolId:"pool-B",request:randomUUID(),seed:123});
  const plan=await (await req("plans",intent())).json();
  const unused=await (await req("plans",intent())).json();
  const start={planId:plan.planId,request:randomUUID()};
  const opened=await (await req("start",start)).json();
  assert.equal(opened.id.length,36);
  const before=await app.db();
  const activeCount=(await before.prepare("SELECT count(*) n FROM attempts").first()).n;
  await app.replace(fixture,{formalModes:true});
  const version={[modeVersionHeader]:"2"};
  const wrong=await req("courses",undefined,{[modeVersionHeader]:"1"});
  assert.equal(wrong.status,400);
  const response=await req("courses",undefined,version);
  const offers=await response.json();
  assert.match(response.headers.get("Vary"),/X-CBT-Mode-Version/i);
  assert(!offers.courses.some(c=>c.mode==="legacy-original"));
  assert(!offers.variableMocks.some(p=>p.mode==="legacy-random"));
  for(const headers of [{},version]){
    assert.equal((await req("plans",intent(),headers)).status,409);
    assert.equal((await req("plans",{index:fixture.courses.length-1,request:randomUUID()},headers)).status,409);
    assert.equal((await req("start",{planId:unused.planId,request:randomUUID()},headers)).status,409);
    assert.equal((await req("start",{...start,request:randomUUID()},headers)).status,409);
  }
  const after=await app.db();
  assert.equal((await after.prepare("SELECT count(*) n FROM attempts").first()).n,activeCount);
  assert.equal((await (await req("start",start,version)).json()).id,opened.id);
  const history=await (await req("history",undefined,version)).json();
  assert.equal(history.history[0].mode,"legacy-random");
  assert.equal((await (await req("history")).json()).history[0].mode,"B");
  const resumed=await (await req("session",{id:opened.id},version)).json();
  assert.equal(resumed.id,opened.id);
  assert(!/"(correct|rationales)":/.test(JSON.stringify(resumed)));
  const grade=await (await req("submit",{id:opened.id,selected:resumed.view.questions.find(q=>q.optional)?.number??null,write_version:resumed.write_version,flags:[],answers:{}},version)).json();
  assert.equal(grade.result.maximum,100);
  const historical=await (await req("analysis?subject=theory&mode=legacy-random",undefined,version)).json();
  assert.equal(historical.totals.attempts,1);
  const b=await (await req("analysis?subject=theory&mode=B",undefined,version)).json();
  assert.equal(b.totals.attempts,0);
  const code=(await (await req("recovery-code",{},version)).json()).code;
  const restored=await req("recover",{code},version,"");
  assert.equal(restored.status,200);
  assert.equal((await req("session",{id:opened.id},version,"")).status,409);
  const recoveredCookie=restored.headers.get("set-cookie").split(";")[0];
  assert.equal((await (await req("session",{id:opened.id},version,recoveredCookie)).json()).id,opened.id);
});

test("C30 formal A routes to the same approved legacy C package",async t=>{
  const {basePin,readEvidence}=await import("./c-package-fixture.mjs");
  const {fixtureSet}=await import("./c-retake-fixture.mjs");
  const {cAddendum}=await import("./c-package.mjs");
  const {canonicalBytes}=await import("./contracts.mjs");
  const {privateRuntime}=await import("./personal-test-runtime.mjs");
  const input=await fixtureSet(0,"formal-alpha",1,"synthetic-formal-alpha");
  const out=await cAddendum(basePin,[input],readEvidence);
  out.objects.set(basePin,canonicalBytes({schema:2,personal:{purpose:"denken3-owner-only-v1",revision:1},
    members:{},courses:[],pools:[],enemies:[],retained:[]}));
  const app=await privateRuntime({pin:basePin,objects:out.objects,cPin:out.pin,formalModes:true});
  t.after(()=>app.close());
  const version={[modeVersionHeader]:"2"};
  const req=async(path,doc,extra=version,expected=200)=>{
    const response=await app.request("/api/"+path,doc,{extra});
    assert.equal(response.status,expected,path);
    return response.json();
  };
  const listing=(await req("courses")).instant.find(x=>x.subject==="theory");
  assert.equal(listing.A,true);
  const choose={mode:"A",sitting:input.pkg.rules.sitting,subject:"theory",request:randomUUID()};
  await req("instant",choose,{},409);
  const plan=await req("instant",choose);
  assert.equal(plan.mode,"A");
  const start={planId:plan.planId,request:randomUUID()};
  const results=await Promise.all([req("start",start),req("start",start)]);
  assert.equal(results[0].id,results[1].id);
  assert.equal(results[0].mode,"A");
  assert(!/"(correct|rationales)":/.test(JSON.stringify(results[0])));
  const snapshot=await app.db.prepare("SELECT plan FROM attempts WHERE id=?").bind(results[0].id).first();
  assert.equal(JSON.parse(snapshot.plan).edition.mode,"C");
});
