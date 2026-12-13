import {test} from "node:test";
import assert from "node:assert/strict";
import {runtime} from "./test-runtime.mjs";

test("Workerd: browser ownership, R2 editions, D1 persistence and guarded scoring", async () => {
  const r = await runtime("portal");
  try {
    const init = await r.request("/api/courses");
    let cookie = init.headers.get("set-cookie").split(";")[0];
    assert.match(init.headers.get("set-cookie"),/Secure; HttpOnly; SameSite=Strict/);
    const outsider = (await r.request("/api/courses")).headers.get("set-cookie").split(";")[0];
    const status = async (path,doc,opts) => (await r.request(path,doc,{cookie,...opts})).status;
    assert.equal(await status("/cbt/v1/file"),404);
    assert.equal(await status("/",undefined,{hostname:"preview.workers.dev"}),404);
    assert.equal(await (await r.request("/")).text(),"portal");
    assert.match((await r.request("/")).headers.get("x-robots-tag"),/noindex/);
    assert.equal(await status("/api/start",{index:0,request:"x".repeat(20)},{origin:"https://other.invalid"}),403);
    const req = {index:0,request:"n".repeat(20)};
    const from = async (p,d) => {
      const res = await r.request(p,d,{cookie});
      assert.equal(res.status,200);
      return res.json();
    };
    const [a,b] = await Promise.all([from("/api/start",req),from("/api/start",req)]);
    assert.equal(a.id,b.id);
    const other = await r.request("/api/start",req,{cookie:outsider});
    assert.notEqual((await other.json()).id,a.id);
    const otherHistory = await r.request("/api/courses",undefined,{cookie:outsider});
    assert.ok(!(await otherHistory.json()).history.some(x=>x.id===a.id));
    for (const operation of ["session","save","submit"])
      assert.equal(await status("/api/"+operation,{id:a.id},{cookie:outsider}),404);
    const recovery = await from("/api/recovery-code",{});
    assert.equal(await status("/api/recover",{code:"f".repeat(64)},{cookie:outsider}),404);
    const restored = await r.request("/api/recover",recovery);
    assert.equal(restored.status,200);
    cookie = restored.headers.get("set-cookie").split(";")[0];
    assert.equal(a.review,undefined);
    assert.ok(!/"correct"|"rationales"|"objects"/.test(JSON.stringify(a)));
    const state={id:a.id,selected:"2",answers:{"1.1":"3","2.1":"3"},flags:["1"],write_version:a.write_version};
    assert.equal(await status("/api/save",{...state,answers:{"3.1":"3"}}),409);
    const saved = await from("/api/save",state);
    assert.equal(saved.review,undefined);
    assert.equal((await from("/api/save",state)).write_version,saved.write_version);
    await r.promote();
    const resumed = await from("/api/session",{id:a.id});
    assert.deepEqual(resumed.answers,state.answers);
    assert.deepEqual(resumed.flags,state.flags);
    const graded = await from("/api/submit",{...state,write_version:resumed.write_version});
    assert.equal(graded.result.score,10);
    assert.equal(graded.review["1.1"].lines[0],"復習確認 one");
    assert.equal(graded.review["3.1"],undefined);
    assert.equal(await status("/api/submit",{...state,write_version:graded.write_version}),409);
    const newEdition = await from("/api/start",{index:0,request:"m".repeat(20)});
    assert.equal((await from("/api/submit",{...state,write_version:resumed.write_version})).result.score,10);
    const revised = await from("/api/submit",{...state,id:newEdition.id,write_version:newEdition.write_version});
    assert.equal(revised.review["1.1"].lines[0],"復習確認 two");
    assert.equal((await from("/api/courses")).history.length,2);
    const timed = await from("/api/start",{index:0,request:"t".repeat(20)});
    await r.expire(timed.id);
    const elapsed = await from("/api/session",{id:timed.id});
    assert.equal(elapsed.result.unselected,2);
    assert.equal(elapsed.result.score,0);
    assert.equal(Object.keys(elapsed.review).length,1);

    const unseen = await from("/api/start",{subject:"theory",mode:"unseen",size:2,request:"u".repeat(20)});
    assert.equal(unseen.view.questions.length,1);
    assert.equal((await from("/api/start",{subject:"theory",mode:"unseen",size:2,request:"v".repeat(20)})).state,"insufficient");
    await r.promote(true);
    assert.equal(await status("/api/session",{id:a.id}),409);
    const prior = (await from("/api/courses")).history.find(x=>x.id===a.id);
    assert.equal(prior.available,false);
    assert.equal(prior.result.score,10);
    await r.addHistory(a.id);
    const page = await from("/api/courses");
    assert.equal(page.history.length,100);
    const older = await from("/api/history?before="+page.before);
    assert.ok(older.history.some(x=>x.id===a.id));
    assert.equal(older.before,null);
  } finally {
    await r.dispose();
  }
});

test("Workerd: burst guard and cross-origin recovery reject without an account", async () => {
  const r = await runtime();
  try {
    const init = await r.request("/api/courses");
    const cookie = init.headers.get("set-cookie").split(";")[0];
    const code = "a".repeat(64);
    assert.equal((await r.request("/api/recover",{code},{origin:"https://outside.invalid"})).status,403);
    for (let i=0; i<12; i++)
      assert.equal((await r.request("/api/recover",{code})).status,404);
    assert.equal((await r.request("/api/recover",{code})).status,429);
    const history = await r.request("/api/courses",undefined,{cookie});
    assert.deepEqual((await history.json()).history,[]);
  } finally {
    await r.dispose();
  }
});

test("Workerd: an empty catalog is usable and old material remains unavailable", async () => {
  const r = await runtime("portal");
  try {
    const first = await r.request("/api/courses");
    const cookie = first.headers.get("set-cookie").split(";")[0];
    const attempt = await r.request("/api/start",{index:0,request:"empty-catalog-test-001"},{cookie});
    const {id} = await attempt.json();
    assert.equal(attempt.status,200);
    await r.clearCatalog();
    const listing = await r.request("/api/courses",undefined,{cookie});
    const view = await listing.json();
    assert.deepEqual(view.courses,[]);
    assert.deepEqual(view.assembly,{});
    assert.equal(view.history[0].available,false);
    assert.equal((await r.request("/api/session",{id},{cookie})).status,409);
    assert.equal((await r.request("/api/start",{index:0,request:"empty-catalog-test-002"},{cookie})).status,409);
  } finally {
    await r.dispose();
  }
});

test("Workerd: missing and damaged legacy questions do not consume an attempt or exposure", async t => {
  const r = await runtime();
  t.after(() => r.dispose());
  const cookie = (await r.request("/api/courses")).headers.get("set-cookie").split(";")[0];
  const bucket = await r.bucket();
  const objects = await Promise.all((await bucket.list({prefix:"cbt/v1/"})).objects.map(async ({key}) =>
    [key,await (await bucket.get(key)).json()]));
  const [, initial] = objects.find(([,v]) => v.schema===1 && v.courses.length &&
    objects.some(([key,q]) => key==="cbt/v1/"+v.members[v.courses[0].keys[0]].object &&
      q.parts[0].lines[0]==="復習確認 one"));
  const key = "cbt/v1/" + initial.members[initial.courses[0].keys[0]].object;
  const original = await (await bucket.get(key)).arrayBuffer();
  const request = {index:0,request:crypto.randomUUID()};
  const db = await r.db();
  const count = async table => (await db.prepare("SELECT count(*) AS n FROM "+table).first()).n;
  await bucket.delete(key);
  assert.equal((await r.request("/api/start",request,{cookie})).status,503);
  assert.deepEqual(await Promise.all([count("attempts"),count("exposures")]),[0,0]);
  await bucket.put(key,"damaged");
  assert.equal((await r.request("/api/start",request,{cookie})).status,503);
  assert.deepEqual(await Promise.all([count("attempts"),count("exposures")]),[0,0]);
  await bucket.put(key,original);
  const response = await r.request("/api/start",request,{cookie});
  assert.equal(response.status,200);
  assert.equal((await response.json()).view.questions.length,3);
  assert.deepEqual(await Promise.all([count("attempts"),count("exposures")]),[1,3]);
});
