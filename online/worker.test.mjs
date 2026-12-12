import {test} from "node:test";
import assert from "node:assert/strict";
import {generateKeyPairSync} from "node:crypto";
import {runtime} from "./test-runtime.mjs";

test("Workerd: owner authentication, R2 editions, D1 persistence and guarded scoring", async () => {
  const r = await runtime("portal");
  try {
    const status = async (path,doc,opts) => (await r.request(path,doc,opts)).status;
    for (const path of ["/","/api/courses","/cbt/v1/file","/api/session"])
      assert.equal(await status(path,undefined,{jwt:""}),401);
    assert.equal(await status("/",undefined,{hostname:"preview.workers.dev"}),404);
    assert.equal(await status("/",undefined,{jwt:r.token({email:"other@example.invalid"})}),401);
    assert.equal(await status("/",undefined,{jwt:r.token({aud:["other"]})}),401);
    assert.equal(await status("/",undefined,{jwt:r.token({exp:0})}),401);
    assert.equal(await status("/",undefined,{jwt:r.token({},generateKeyPairSync("rsa",{modulusLength:2048}).privateKey)}),401);
    assert.equal(await (await r.request("/")).text(),"portal");
    assert.equal(await status("/api/start",{index:0,request:"x".repeat(20)},{origin:"https://other.invalid"}),403);
    const req = {index:0,request:"n".repeat(20)};
    const from = async (p,d) => {
      const res = await r.request(p,d);
      assert.equal(res.status,200);
      return res.json();
    };
    const [a,b] = await Promise.all([from("/api/start",req),from("/api/start",req)]);
    assert.equal(a.id,b.id);
    assert.equal(a.review,undefined);
    assert.ok(!/"correct"|"rationales"|"objects"/.test(JSON.stringify(a)));
    const state={id:a.id,selected:"2",answers:{"1.1":"3","2.1":"3"},flags:["1"],write_version:a.write_version};
    assert.equal(await status("/api/save",{...state,answers:{"3.1":"3"}}),409);
    const saved = await from("/api/save",state);
    assert.equal(saved.review,undefined);
    assert.equal(await status("/api/save",state),409);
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
