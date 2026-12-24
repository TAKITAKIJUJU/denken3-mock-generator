import test from "node:test";
import assert from "node:assert/strict";
import {makeTrackAFixture} from "./track-a-owner-fixture.mjs";
import {loadTrackA} from "./track-a-owner.mjs";
import {guestHandler} from "./guest-entry.mjs";
import {ownerSessionCookie,hasPrivateSession} from "./owner-auth.mjs";
import {unifiedHandler} from "./unified-entry.mjs";

function app(f,withPin=true){
  const host="cbt.tshr-admin.com", lim={limit:async()=>({success:true})};
  const env={HOST:host,PERSONAL_OWNER:"yes",PERSONAL_KEY:"1".repeat(64),PERSONAL_HISTORY_KEY:"2".repeat(64),
    CATALOG:"3".repeat(64),DB:{},BANK:f.bank,API_LIMIT:lim,START_LIMIT:lim,
    GUEST_READY:"yes",GUEST_CATALOG:"4".repeat(64),GUEST_DB:{},GUEST_BANK:{},GUEST_API_LIMIT:lim,GUEST_START_LIMIT:lim,GUEST_TOTAL_LIMIT:lim};
  const page='<html lang="ja"><header class="site-head"><h1>CBT</h1></header><main>Fixture</main></html>';
  const release=withPin?{trackA:f.pin}:{};
  const worker=unifiedHandler(guestHandler(page,"default-src 'none'",{release}),hasPrivateSession);
  return {env,fetch:(path,headers={},method="GET")=>worker.fetch(new Request("https://"+host+path,{headers,method}),env)};
}
test("owner shelf: unified guest screen stays unchanged; shelf APIs 401 before bank access",async()=>{
  const f=makeTrackAFixture(),w=app(f);
  const home=await w.fetch("/");assert.equal(home.status,200);assert(!((await home.text()).includes('href="/track-a"')));
  for(const path of ["/api/track-a","/api/track-a?id=unused"]){
    for(const cookie of ["","__Host-cbt_guest="+"5".repeat(64),"__Host-cbt_session="+"6".repeat(64)]){
      const r=await w.fetch(path,{cookie});assert.equal(r.status,401);assert.match(r.headers.get("Cache-Control"),/no-store/);
    }
  }
  assert.equal(f.reads.length,0);
});
test("owner shelf: signed owner and legacy browser id see pinned examples, summary does not include answers",async()=>{
  const f=makeTrackAFixture(),w=app(f), cookie=(await ownerSessionCookie(w.env)).split(";")[0]+"; __Host-cbt_session="+"7".repeat(64);
  const home=await w.fetch("/",{cookie});assert.equal(home.status,200);assert.doesNotMatch(await home.text(),/track-a/);
  assert.equal(f.reads.length,0);
  const idx=await w.fetch("/api/track-a",{cookie});assert.equal(idx.status,200);const index=await idx.json();
  assert.equal(index.count,105);assert.equal(index.enabledCount,103);assert.deepEqual(index.subjects,{theory:79,power:26});
  assert.equal(index.entries.length,105);assert.equal(index.entries.filter(e=>e.available).length,103);
  assert(index.entries.every(e=>!Object.hasOwn(e,"explanation")&&!Object.hasOwn(e,"answer_index")&&!Object.hasOwn(e,"source")));
  const yes=index.entries[0],no=index.entries.find(e=>!e.available);assert(yes.title);assert(!Object.hasOwn(no,"title"));
  const detail=await w.fetch("/api/track-a?id="+encodeURIComponent(yes.id),{cookie});assert.equal(detail.status,200);
  const {entry}=await detail.json();assert.equal(entry.id,yes.id);assert.deepEqual(entry.source,f.source.entries[0].source);
  assert.deepEqual(entry.explanation,f.source.entries[0].explanation);assert.equal(entry.audit.source_approved,false);
  assert(!Object.hasOwn(entry.audit,"review"));
  assert.equal((await w.fetch("/api/track-a?id="+encodeURIComponent(no.id),{cookie})).status,404);
  assert.deepEqual(new Set(f.reads),new Set(f.files.keys()));
});
test("owner shelf: no release, other query, non-GET, cross-site and rate-limited requests read no objects",async()=>{
  const f=makeTrackAFixture(),w=app(f),off=app(f,false),cookie=(await ownerSessionCookie(w.env)).split(";")[0],headers={cookie};
  assert(!((await (await off.fetch("/",headers)).text()).includes('href="/track-a"')));
  assert.equal((await off.fetch("/api/track-a",headers)).status,404);
  for(const [path,m] of [["/api/track-a?key=unrelated","GET"],["/api/track-a?id=unknown","GET"],["/api/track-a","POST"]])
    assert.equal((await w.fetch(path,headers,m)).status,404);
  assert.equal((await w.fetch("/api/track-a",{cookie,"sec-fetch-site":"cross-site"})).status,403);
  w.env.API_LIMIT={limit:async()=>({success:false})};assert.equal((await w.fetch("/api/track-a",headers)).status,429);
  assert.equal(f.reads.length,0);
});
test("owner shelf: missing, changed, or oversized content fails closed with a generic response",async()=>{
  for(const action of ["envelope","source","missing","oversize"]){
    const f=makeTrackAFixture(), key="cbt/track-a-owner/v1/"+(action==="envelope"?f.pin:f.envelope.sourceSha256);
    if(action==="missing")f.files.delete(key);
    else if(action==="oversize")f.bank.get=async()=>({size:2*1024*1024,arrayBuffer:async()=>assert.fail("read oversized object")});
    else f.files.set(key,new TextEncoder().encode("{}"));
    const w=app(f),cookie=(await ownerSessionCookie(w.env)).split(";")[0];
    const r=await w.fetch("/api/track-a",{cookie});assert.equal(r.status,503);assert.deepEqual(Object.keys(await r.json()),["error"]);
  }
});
for(const [name,cs,ce] of [
  ["approval",null,r=>r.approval=false],["scope",null,r=>r.scope="other"],["bad pin",null,r=>r.sourceSha256="invalid"],
  ["bad counts",null,r=>r.subjects.power=25],["unexcluded caveat",null,r=>{r.excludedIds.pop();r.enabledCount++;}],
  ["unknown exclusion",null,r=>{r.excludedIds[0]="A:power_demo:missing";}],["duplicate ID",d=>d.entries[3].id=d.entries[2].id],
  ["reused input",d=>d.entries[3].audit.input_sha256=d.entries[2].audit.input_sha256],
  ["unrecognised subject",d=>d.entries[0].subject="other"],["incorrect choice index",d=>d.entries[1].source.answer_index=2],
  ["blank beginner tab",d=>d.entries[0].explanation.tab_a_beginner.steps=[]],["missing correction",d=>d.entries[0].explanation.tab_b_exam.choice_explanations[1].correction=null],
  ["changed historical approval",d=>d.entries[0].audit.source_approved=true],["missing source field",d=>delete d.entries[0].source.stem]
]){
  test("owner shelf validation rejects "+name,async()=>{const f=makeTrackAFixture(cs||undefined,ce);await assert.rejects(loadTrackA(f.bank,f.pin));});
}

test("retired page redirects without reading BANK, assets gone with or without pin",async()=>{
  for(const pinned of [false,true]){
    const f=makeTrackAFixture(),w=app(f,pinned);
    for(const cookie of ["",(await ownerSessionCookie(w.env)).split(";")[0]]){
      for(const method of ["GET","HEAD"]){
        const r=await w.fetch("/track-a?old=1",{cookie},method);
        assert.equal(r.status,302);
        assert.equal(r.headers.get("Location"),"/");
        assert.match(r.headers.get("Cache-Control"),/no-store/);
      }
      for(const path of ["/track-a.js","/track-a.css"])
        assert.equal((await w.fetch(path,{cookie})).status,404);
      assert.equal((await w.fetch("/track-a",{cookie},"POST")).status,404);
    }
    assert.equal(f.reads.length,0);
  }
});
