import {test} from "node:test";
import assert from "node:assert/strict";
import {analysis} from "./analysis.mjs";
import {runtime} from "./test-runtime.mjs";

const now = 1800000000, day = 86400;
const migration = "0003_phase2_analysis.sql";
const v2 = ["0001_attempts.sql","0002_plans.sql"];
const part = (topic,status,points,first=null,secondary=[]) =>
  ({topic,status,points,earned:status==="correct"?points:0,first,secondary});
const report = (db,params="",owner="one") => analysis(db,owner,new URLSearchParams(params),now);
function insert(db,id,finished,score,maximum,parts,extra={},owner="one") {
  const snapshot = parts ? {schema:1,subject:"theory",mode:"D",sitting:"theory:2025:first",ruleRevision:1,
    elapsed:70,finished,score,maximum,parts,...extra} : null;
  return db.prepare(`INSERT INTO attempts(id,owner,nonce,intent,plan,label,started,deadline,result,snapshot)
    VALUES(?,?,?,'{}','{}','private-label',?,?,?,?)`)
    .bind(id,owner,id,finished-(snapshot?.elapsed ?? 0),finished+1,JSON.stringify({score,maximum}),
      snapshot && JSON.stringify(snapshot));
}

async function setup(t,config={}) {
  const r = await runtime("","",true,config);
  t.after(()=>r.dispose());
  const cookie = async ()=>(await r.request("/api/courses")).headers.get("set-cookie").split(";")[0];
  const mine = await cookie(), other = await cookie();
  async function call(path,doc,status=200,who=mine) {
    const response = await r.request("/api/"+path,doc,{cookie:who});
    assert.equal(response.status,status,path);
    assert.match(response.headers.get("cache-control"),/no-store/);
    return response.json();
  }
  async function start() {
    const {planId} = await call("plans",{index:0,request:crypto.randomUUID()});
    return call("start",{planId,request:crypto.randomUUID()});
  }
  return {r,db:await r.db(),call,other,start};
}

test("hand totals: unequal weights, B omission, filters, exposure and inclusive 30/90-day windows",async t=>{
  const {db} = await setup(t);
  await db.batch([
    insert(db,"older",now-90*day,5,15,[
      part("alpha","correct",5,null,["shared"]),part("beta","wrong",5,true,["shared"]),
      part("gamma","unselected",5),part("delta","unselected",5),
    ],{mode:"B",assembly:{kind:"variable_mock"},sitting:"theory:2024:second",elapsed:100,unselected:1}),
    insert(db,"newer",now-30*day,5,18,[
      part("alpha","correct",5,true,["shared","extra"]),part("alpha","wrong",7,false,["shared"]),
      part("beta","unanswered",6),part("gamma","excluded",5,true),part("gamma","excluded",5,true),
    ]),
    insert(db,"latest",now,5,5,[part("beta","correct",5,false)],{mode:"E",sitting:null,elapsed:30}),
    insert(db,"legacy",now-30*day,8,10,null),
    insert(db,"out-of-window",now-90*day-1,7,11,[part("delta","correct",7),part("delta","wrong",4)],{mode:"C"}),
    insert(db,"future",now+1,1,1,[part("later","correct",1)]),
    insert(db,"power",now,1,1,[part("power-topic","correct",1)],{subject:"power",sitting:"power:2024:first"}),
    insert(db,"other",now,1,1,[part("foreign","correct",1)],{},"two"),
  ]);
  const a = await report(db,"days=90");
  assert.deepEqual(a.totals,{attempts:3,gradedParts:6,answeredParts:5,correctParts:3,wrongParts:2,unansweredParts:1,
    excludedParts:2,unselectedCandidateParts:2,maxPoints:33,earnedPoints:15,lostPoints:18,
    accuracyPermille:500,pointRatePermille:455,lossRatePermille:545});
  assert.deepEqual(a.trend.map(x=>[x.mode,x.format,x.score,x.maximum,x.unselectedSlots,x.referencePoints]),[
    ["E","topic_drill",5,5,0,null],["D","fixed",5,18,0,11],["B","variable_mock",5,15,1,9]]);
  assert.equal(a.trend[0].benchmarkEligible,false);
  assert.deepEqual(a.benchmark,{eligible:2,reached:0});
  assert.deepEqual(a.formats.map(x=>[x.format,x.gradedParts,x.maxPoints]),
    [["topic_drill",1,5],["fixed",3,18],["variable_mock",2,10]]);
  assert.equal(a.elapsedSeconds,200);
  assert.equal(a.activitySeconds,null);
  assert.deepEqual(a.legacy,[{started:now-30*day,score:8,maximum:10,first:null,elapsedSeconds:null,benchmarkEligible:false}]);
  assert.deepEqual(a.topics.map(x=>[x.topic,x.attempts,x.gradedParts,x.earnedPoints,x.maxPoints,x.accuracyPermille]),[
    ["alpha",2,3,10,17,667],["beta",3,3,5,16,333],["delta",0,0,0,0,null],["gamma",0,0,0,0,null]]);
  for (const field of ["gradedParts","maxPoints","earnedPoints","lostPoints","excludedParts","unselectedCandidateParts"]) {
    for (const groups of [a.topics,Object.values(a.exposure)])
      assert.equal(groups.reduce((sum,x)=>sum+x[field],0),a.totals[field]);
  }
  assert.deepEqual(["firstSeen","repeat","unknown"].map(k=>[a.exposure[k].gradedParts,a.exposure[k].maxPoints]),
    [[2,10],[2,12],[2,11]]);
  assert.deepEqual(a.options.secondary,["extra","shared"]);
  assert.equal((await report(db,"secondary=shared")).totals.gradedParts,4);
  const filtered = await report(db,"days=30&mode=D&topic=alpha&secondary=shared&sitting=theory:2025:first");
  assert.deepEqual([filtered.totals.attempts,filtered.totals.gradedParts,filtered.totals.maxPoints,filtered.totals.lostPoints],
    [1,2,12,7]);
  assert.equal(filtered.trend[0].maximum,18);
  assert.equal(filtered.legacy.length,1);
  const all = await report(db);
  assert.equal(all.trend.length,4);
  assert.equal(all.trend.at(-1).reachedReference,true);
  assert.deepEqual(all.benchmark,{eligible:3,reached:1});
  assert.equal((await report(db,"subject=power")).totals.attempts,1);
  assert.equal((await report(db,"days=30")).trend.length,2);
  assert.equal((await report(db,"mode=E")).benchmark.eligible,0);
  assert.equal((await report(db,"mode=A")).totals.accuracyPermille,null);
  assert(!JSON.stringify(all).includes("foreign"));
});

test("legacy-only reports and incomplete references never imply a subject, exposure, time or benchmark",async t=>{
  const {db} = await setup(t);
  await insert(db,"old",now,3,5,null).run();
  const legacy = await report(db);
  assert.equal(legacy.elapsedSeconds,null);
  assert.equal(legacy.legacy[0].first,null);
  assert.equal(legacy.trend.length,0);
  assert.equal(legacy.exposure.firstSeen.gradedParts,0);
  assert.equal(legacy.totals.gradedParts,0);
  const unknown = [part("u","correct",5)];
  await db.batch([
    insert(db,"no-sitting",now,5,5,unknown,{sitting:null}),
    insert(db,"no-revision",now,5,5,unknown,{ruleRevision:null}),
    insert(db,"E",now,5,5,unknown,{mode:"E"}), // mode alone disqualifies a drill
    insert(db,"fallback",now-30*day,5,5,unknown,{elapsed:0,finished:null}),
  ]);
  const data = await report(db,"days=30");
  assert.equal(data.trend.length,4);
  assert.equal(data.trend.at(-1).finished,now-30*day);
  assert.deepEqual(data.benchmark,{eligible:1,reached:1});
  assert.equal(data.exposure.unknown.gradedParts,4);
  assert.equal(data.exposure.firstSeen.gradedParts,0);
  await db.prepare("UPDATE attempts SET result='{}' WHERE id='E'").run();
  await assert.rejects(report(db),/invalid graded record/);
});

test("weaknesses: exact 90-day cutoff, distinct graded attempts, 60/75% and 15-point gates, loss tie-breaks",async t=>{
  const {db} = await setup(t);
  const make = (topic,n,correct,points)=>Array.from({length:n},(_,i)=>
    part(topic,i<correct?"correct":"wrong",Array.isArray(points)?points[i]:points));
  const both = [
    ...make("a",10,5,5), ...make("b",10,5,1), ...make("c",10,6,5), ...make("d",10,6,3),
    ...make("e",9,1,5), ...make("g",10,7,[6,6,6,6,7,7,7,5,5,5]), ...make("z",10,6,5),
  ];
  const rows = [both.filter((_,i)=>i%2===0),[...both.filter((_,i)=>i%2),...make("f",10,0,5)]];
  const sample = (id,finished,parts)=>insert(db,id,finished,parts.reduce((s,p)=>s+p.earned,0),
    parts.reduce((s,p)=>s+p.points,0),parts,{mode:"E",sitting:null});
  await db.batch([
    sample("one",now-90*day,rows[0]),sample("two",now,rows[1]),
    sample("stale",now-90*day-1,[part("e","wrong",5),part("f","wrong",5)]),
  ]);
  // Weaknesses always draw from the full subject window, not just the visible trend.
  const a = await report(db,"days=30&mode=A&topic=foo");
  assert.equal(a.trend.length,0);
  assert.deepEqual(a.weaknesses.filter(w=>w.state==="weak").map(w=>[w.topic,w.practiceUrl]),
    ["a","b","c","z"].map(topic=>[topic,"/practice?topic="+topic]));
  const get = name=>a.weaknesses.find(w=>w.topic===name);
  assert.equal(get("e").state,"insufficient_data");
  assert.equal(get("e").gradedParts,9);
  assert.equal(get("f").state,"insufficient_data");
  assert.equal(get("f").attempts,1);
  assert.equal(get("d").state,"ok");
  assert.equal(get("d").pointRatePermille,600);
  assert.equal(get("g").state,"ok");
  assert.equal(get("g").pointRatePermille,750);
  assert.equal(get("g").lostPoints,15);
  assert.equal(get("g").practiceUrl,null);
  assert.equal(a.exposure.firstSeen.gradedParts,0);
  const full = await report(db,"days=90");
  assert.equal(full.exposure.unknown.gradedParts,full.totals.gradedParts);
});

test("isolated GET only, anonymous owner isolation, replay and retained scores after loss of course access",async t=>{
  const {r,call,other,start} = await setup(t);
  const empty = await call("analysis");
  assert.deepEqual(empty.trend,[]);
  assert.deepEqual(empty.weaknesses,[]);
  assert.equal(empty.totals.pointRatePermille,null);
  assert.equal(empty.elapsedSeconds,null);
  for (const query of ["owner=x","mode=F","days=1","days=30&days=90","sitting=law:2025:first","subject=machine","topic=%00"])
    await call("analysis?"+query,undefined,409);
  await call("analysis",{},404);
  const {id} = await start();
  assert.deepEqual(await call("analysis"),empty);
  const payload = {id,selected:"18",answers:{},flags:[],write_version:0};
  await Promise.all([call("submit",payload),call("submit",payload)]);
  await call("submit",payload);
  const a = await call("analysis?subject=theory&mode=all&days=all&sitting=&topic=&secondary=");
  assert.equal(a.totals.attempts,1);
  assert.equal(a.totals.unansweredParts,20);
  assert.equal(a.totals.excludedParts,2);
  assert.equal(a.totals.earnedPoints,0);
  assert.equal(a.totals.lostPoints,100);
  assert.equal(a.exposure.firstSeen.gradedParts,20);
  assert.deepEqual(await call("analysis",undefined,200,other),empty);
  const timeout = await start();
  await r.expire(timeout.id);
  await call("session",{id:timeout.id});
  const b = await call("analysis");
  assert.equal(b.totals.attempts,2);
  assert.equal(b.totals.maxPoints,190);
  assert.equal(b.totals.unselectedCandidateParts,4);
  assert.equal(b.exposure.repeat.gradedParts,18);
  assert.equal(b.trend[1].unselectedSlots,2);
  assert.equal(b.trend[1].unselectedGroups,1);
  assert.equal(b.trend[0].unselectedGroups,0);
  assert.equal(b.trend[1].maximum,100);
  assert(!JSON.stringify(b).includes(id));
  assert(!/"(stem|correct|rationales|choice|source|owner|planId|parts|version|audit|family|label|slot|seed)"|合成教材|合成復習/.test(JSON.stringify(b)));
  await r.clearCatalog();
  await call("session",{id},409);
  assert.deepEqual(await call("analysis"),b);
});

test("0001 → 0002 → 0003, existing 0002 upgrade: legacy and versioned data, owner guards and recovery",async t=>{
  const {r,db,call,start} = await setup(t,{migrations:v2});
  const code = (await call("recovery-code",{})).code;
  const finished = await start(), paused = await start();
  await call("submit",{id:finished.id,selected:"17",answers:{},flags:[],write_version:0});
  await call("save",{id:paused.id,selected:"18",answers:{"1.1":"2"},flags:["1"],write_version:0});
  await db.prepare(`INSERT INTO attempts(id,owner,nonce,intent,plan,label,started,deadline,result)
      SELECT 'old',owner,'old',intent,plan,label,started,deadline,result FROM attempts WHERE id=?`).bind(finished.id).run();
  await db.prepare("INSERT INTO exposures SELECT owner,'schema1','old' FROM attempts WHERE id='old'").run();
  const state = async()=>Promise.all(["attempts","exposures","question_exposures","plans","generation_jobs"]
    .map(async table=>(await db.prepare("SELECT * FROM "+table+" ORDER BY rowid").all()).results));
  const before = await state();
  await call("analysis",undefined,503); // no fallback scan before migration
  const upgraded = await r.migrate(migration);
  assert.deepEqual(upgraded.integrity,[{quick_check:"ok"}]);
  assert.deepEqual(upgraded.foreignKeys,[]);
  assert.deepEqual(await state(),before);
  assert.equal((await db.prepare("SELECT count(*) n FROM sqlite_master WHERE type='trigger' AND name IN ('attempt_plan_owner','immutable_attempt_plan','immutable_plan')").first()).n,3);
  await assert.rejects(db.prepare("UPDATE attempts SET owner='other' WHERE id='old'").run());
  await assert.rejects(db.prepare("UPDATE plans SET frozen='{}'").run());
  const recovery = await r.request("/api/recover",{code});
  assert.equal(recovery.status,200);
  const recovered = recovery.headers.get("set-cookie").split(";")[0];
  const resumed = await call("session",{id:paused.id},200,recovered);
  assert.deepEqual(resumed.answers,{"1.1":"2"});
  assert.equal(resumed.selected,"18");
  assert.deepEqual(resumed.flags,["1"]);
  const data = await call("analysis",undefined,200,recovered);
  assert.equal(data.legacy.length,1);
  assert.equal(data.legacy[0].score,0);
  assert.equal(data.totals.attempts,1);
  assert.equal(data.exposure.unknown.attempts,0);
  await assert.rejects(r.migrate(migration)); // never silently replay a migration
  assert.deepEqual(await state(),before);
});

test("fresh DB with 0003 preserves integrity and analysis remains isolated",async t=>{
  const r = await runtime("","",true,{isolated:"no"});
  t.after(()=>r.dispose());
  const db = await r.db();
  assert.deepEqual((await db.prepare("PRAGMA quick_check").all()).results,[{quick_check:"ok"}]);
  assert.deepEqual((await db.prepare("PRAGMA foreign_key_check").all()).results,[]);
  assert.equal((await r.request("/api/analysis")).status,404);
});

test("bounded graded index per owner and subject, no partial-window weakness claims",async t=>{
  const {db} = await setup(t);
  const base = await report(db);
  await insert(db,"sample",now,1,1,[part("a","correct",1)]).run();
  await db.prepare(`INSERT INTO attempts(id,owner,nonce,intent,plan,label,started,deadline,result,snapshot)
    SELECT 'bulk'||value,owner,'bulk'||value,intent,plan,label,started,deadline,result,snapshot
    FROM attempts,json_each(?) WHERE attempts.id='sample'`).bind(JSON.stringify(Array.from({length:base.limit+30},(_,i)=>i))).run();
  // Capture EXPLAIN and per-query row counts for the actual aggregation SQL.
  const queries = [];
  const observed = {
    prepare:sql=>({bind:(...args)=>{queries.push([sql,args]);return db.prepare(sql).bind(...args);}}),
    async batch(statements) {
      const results = await db.batch(statements);
      assert.deepEqual(results.map(r=>r.results.length),[base.limit+1,0]);
      t.diagnostic("Miniflare D1 graded/legacy rows read: "+results.map(r=>r.meta.rows_read).join("/"));
      return results;
    },
  };
  const a = await report(observed);
  assert.equal(a.trend.length,base.limit);
  assert.equal(a.truncated,true);
  assert.equal(a.weaknessComplete,false);
  assert.deepEqual(a.weaknesses,[]);
  for (const [sql,bindings] of queries) {
    const plan = await db.prepare("EXPLAIN QUERY PLAN "+sql).bind(...bindings).all();
    const steps = plan.results.map(x=>x.detail).join(" ");
    assert.match(steps,/SEARCH attempts USING INDEX attempts_owner_graded/);
    assert.doesNotMatch(steps,/TEMP B-TREE|SCAN attempts/);
  }
});
