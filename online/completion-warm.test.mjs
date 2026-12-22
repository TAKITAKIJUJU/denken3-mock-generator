import test from "node:test";
import assert from "node:assert/strict";
import {shardReader,splitCatalog} from "./completion-shards.mjs";
import {multiFixture,signedTestBank} from "./completion-multi-fixture.mjs";
import {runtime} from "./test-runtime.mjs";
import {importSignedEdition} from "./completion-import.mjs";
import {fingerprint} from "./contracts.mjs";

test("single immutable shard snapshot: live SHA-256 on every part; cold reads for new pins, receipts and keys",async t=>{
  const input=await signedTestBank();
  const pack=await multiFixture(input.bank,{...input,split:splitCatalog});
  const s=pack.receipt.statement,receipt=pack.checkpoint.digest;
  const root=JSON.parse(new TextDecoder().decode(pack.objects.get(s.catalog)));
  const parts=[root.index,...root.shards], last=parts.at(-1);
  let reads=[],seen=[],alter,override;
  const load=k=>{
    reads.push(k);
    return override && k===last.sha256 ? override : pack.loadBytes(k);
  };
  const bucket={head(path){
    const key=path.split("/").at(-1), b=pack.objects.get(key);
    seen.push(key);
    const meta={size:b.length,checksums:{sha256:Uint8Array.from(Buffer.from(key,"hex")).buffer}};
    return alter && key===last.sha256 ? alter(meta) : meta;
  }};
  const reader=shardReader();
  const read=(token=receipt,pem=pack.trustPem,statement=s,header=root)=>
    reader(header,load,statement,bucket,token,pem);
  const cold=await read();
  assert.deepEqual(cold,pack.bank);
  assert.deepEqual(reads,parts.map(p=>p.sha256));
  reads=[];
  const member=cold.members[cold.courses[0].keys[0]];
  assert.throws(()=>member.audit.checkerVersion="modified",TypeError);
  assert.throws(()=>cold.pools[0].keys.pop(),TypeError);
  assert.equal(await read(),cold);
  assert.deepEqual(seen,parts.map(p=>p.sha256));
  assert.deepEqual(reads,[]);
  for (alter of [()=>null,m=>({...m,size:m.size+1}),
    m=>({...m,checksums:{sha256:new Uint8Array(32).buffer}}),()=>{throw Error("head failed");}]) {
    await assert.rejects(read());
  }
  // Legacy/restore objects with no SHA-256 are accepted only by hashing
  // the actual bytes. A user metadata field / ETag is not a checksum.
  alter=m=>({size:m.size,customMetadata:{sha256:last.sha256},etag:last.sha256});
  assert.equal(await read(),cold);
  assert.deepEqual(reads,[last.sha256]);
  override=pack.objects.get(last.sha256).slice();
  override[0]^=1;
  await assert.rejects(read());
  override=alter=undefined;
  for (const delta of [{state:"revoked"},{expires:1},{generation:2},{registry:"f".repeat(64)}])
    await assert.rejects(read(receipt,pack.trustPem,{...s,...delta}));
  await assert.rejects(read(receipt,pack.trustPem,s,{...root,shards:root.shards.slice(1)}));
  assert.notEqual(await read(receipt,"rotated"),cold);
  const next=await read("a".repeat(64),"rotated");
  assert.deepEqual(next,cold);
  assert.equal(await read("a".repeat(64),"rotated"),next);
  const changed={...root,generation:2};
  const statement={...s,generation:2,catalog:await fingerprint(changed)};
  // Finish the new generation while the old hit still verifies its root.
  const releaseRoot=Promise.withResolvers();
  const digest=crypto.subtle.digest.bind(crypto.subtle);
  t.mock.method(crypto.subtle,"digest",async (...args)=>{
    await releaseRoot.promise;
    return digest(...args);
  },{times:1});
  const oldRead=read("a".repeat(64),"rotated");
  const freshRead=read("b".repeat(64),"rotated",statement,changed).finally(releaseRoot.resolve);
  const [old,fresh]=await Promise.all([oldRead,freshRead]);
  assert.ok(old===next,"the in-flight hit must return its original snapshot");
  assert.notEqual(fresh,next);
  assert.deepEqual(fresh,cold);
  assert.deepEqual(await reader(root,load,s,{},receipt,pack.trustPem),cold);
});

test("isolated warm release refuses unrelated missing shards and preserves a committed grade",async t=>{
  const input=await signedTestBank();
  const pack=await multiFixture(input.bank,{...input,split:splitCatalog});
  const r=await runtime("","",false,{completion:true,releaseTrust:pack.trustPem,admissionCheckpoint:pack.checkpoint});
  t.after(()=>r.dispose());
  const bucket=await r.bucket(),db=await r.db();
  await importSignedEdition({...pack,bucket,db});
  const s=pack.receipt.statement;
  const root=JSON.parse(new TextDecoder().decode(pack.objects.get(s.catalog)));
  const last=root.shards.at(-1);
  assert.notEqual(last.subject,pack.bank.courses[0].rules.profile.subject);
  const key="cbt/v1/"+last.sha256,raw=pack.objects.get(last.sha256);
  assert.equal((await bucket.head(key)).checksums.toJSON().sha256,last.sha256);
  const home=await r.request("/api/courses");
  const cookie=home.headers.get("set-cookie").split(";")[0];
  const call=(op,body)=>r.request("/api/"+op,body,{cookie});
  const plan=await (await call("plans",{request:crypto.randomUUID(),index:0})).json();
  const pending={request:crypto.randomUUID(),planId:plan.planId};
  await bucket.delete(key);
  assert.equal((await call("start",pending)).status,409);
  for (const table of ["attempts","question_exposures"])
    assert.equal((await db.prepare("SELECT count(*) n FROM "+table).first()).n,0);
  await bucket.put(key,raw,{sha256:last.sha256});
  const ready=await (await call("start",pending)).json();
  const selected=ready.view.questions.find(q=>q.optional)?.number??null;
  const submit=await call("submit",{id:ready.id,selected,answers:{},flags:[],write_version:0});
  assert.equal(submit.status,200);
  const result=(await submit.json()).result;
  const damaged=raw.slice();
  damaged[0]^=1;
  await bucket.put(key,damaged);
  assert.equal((await call("session",{id:ready.id})).status,409);
  const [record]=(await (await call("history")).json()).history;
  assert.equal(record.available,false);
  assert.deepEqual(record.result,result);
  await bucket.put(key,raw);
  assert.equal((await call("session",{id:ready.id})).status,200);
});

test("overlapping misses share immutable JSON, never IO or authority; stale completion cannot evict current",async()=>{
  const input=await signedTestBank(),pack=await multiFixture(input.bank,{...input,split:splitCatalog});
  const s=pack.receipt.statement,receipt=pack.checkpoint.digest;
  const root=JSON.parse(new TextDecoder().decode(pack.objects.get(s.catalog)));
  const parts=[root.index,...root.shards],last=parts.at(-1);
  const bucket={head(path){
    const key=path.split("/").pop();
    return {size:pack.objects.get(key).length,checksums:{sha256:Uint8Array.from(Buffer.from(key,"hex")).buffer}};
  }};
  const reader=shardReader(),read=load=>reader(root,load,s,bucket,receipt,pack.trustPem);
  const waiting=Promise.withResolvers(),release=Promise.withResolvers();
  const loads=[[],[],[],[]];
  const fetchFor=i=>async key=>{
    loads[i].push(key);
    if (key===last.sha256) {
      if (i===0) {waiting.resolve();await release.promise;}
      if (i===1) {
        const bytes=pack.objects.get(key).slice();
        bytes[0]^=1;
        return bytes;
      }
    }
    return pack.loadBytes(key);
  };
  const slow=read(fetchFor(0));
  await waiting.promise;
  const [bad,a,b]=await Promise.allSettled([1,2,3].map(i=>read(fetchFor(i))));
  assert.equal(bad.status,"rejected");
  assert.equal(a.status,"fulfilled");
  assert.equal(b.status,"fulfilled");
  assert.equal(a.value,b.value);
  assert.deepEqual(a.value,pack.bank);
  for (const keys of loads) assert.deepEqual(keys,parts.map(p=>p.sha256));
  assert.throws(()=>a.value.members[a.value.courses[0].keys[0]].binding.meta.revision++,TypeError);
  assert.throws(()=>a.value.courses.pop(),TypeError);
  const fresh={...root,generation:2};
  const statement={...s,generation:2,catalog:await fingerprint(fresh)};
  const next=load=>reader(fresh,load,statement,bucket,"c".repeat(64),pack.trustPem);
  const current=await next(pack.loadBytes);
  assert.notEqual(current,a.value);
  release.resolve();
  assert.equal(await slow,a.value);
  const forbid=()=>assert.fail("late cold completion replaced fresh generation");
  assert.equal(await next(forbid),current);
  await assert.rejects(read(()=>null));
  assert.equal(await next(forbid),current);
  // A failed flight must leave no part-only cache capable of reporting a hit.
  const empty=shardReader();
  await assert.rejects(empty(root,fetchFor(1),s,bucket,receipt,pack.trustPem));
  await assert.rejects(empty(root,()=>null,s,bucket,receipt,pack.trustPem));
});
