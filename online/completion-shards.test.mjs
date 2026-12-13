// Transport tests: only generated test keys and pre-existing inert fixtures.
import assert from "node:assert/strict";
import test from "node:test";
import {fingerprint,authorizeCatalog} from "./contracts.mjs";
import {multiFixture,signedTestBank} from "./completion-multi-fixture.mjs";
import {readShards,splitCatalog} from "./completion-shards.mjs";

test("isolated shards retain signed courses, shared pools and complete member records",async()=>{
  const {bank,loadBytes}=await signedTestBank();
  const pack=await multiFixture(bank,{loadBytes,split:splitCatalog});
  const s=pack.receipt.statement;
  const root=JSON.parse(new TextDecoder().decode(pack.objects.get(s.catalog)));
  const recovered=await readShards(root,pack.loadBytes,s);
  assert.deepEqual(recovered,pack.bank);
  assert.deepEqual(await authorizeCatalog(recovered,pack.trustPem),{mode:"signed",ok:true});
  assert(pack.objects.get(s.catalog).length<=65536);
  assert([...pack.objects.values()].every(b=>b.length<=524288));
  assert(root.shards.length>=3);
  for (const altered of [{purpose:"denken3-isolated-fixed-d-v1"},{generation:2},{registry:"0".repeat(64)},{edition:"1".repeat(64)},
    {expires:s.expires-1},{state:"revoked"},{catalog:"f".repeat(64)}]) {
    await assert.rejects(readShards(root,pack.loadBytes,{...s,...altered}));
  }
  // Fail even with a recomputed root digest: structural validation must not
  // reduce membership or trust an index to redefine subject or slot coverage.
  for (const alter of [
    r=>r.shards.shift(),r=>r.shards.pop(),r=>r.shards.reverse(),r=>r.shards.push(r.shards[0]),
    r=>r.shards[0].scope="pools:X",r=>r.shards[0].subject="power",
    r=>r.shards[0].byteLength++,r=>r.shards[0].from--,r=>r.index.byteLength=524289,
    r=>r.shards[0].byteLength=524289,r=>r.shards[0].sha256=r.shards[1].sha256,
    r=>r.generation=2,r=>r.expires=1,r=>r.index.sha256=r.shards[0].sha256,
  ]) {
    const altered=structuredClone(root);
    alter(altered);
    await assert.rejects(readShards(altered,pack.loadBytes,{...s,catalog:await fingerprint(altered)}));
  }
  for (const part of [root.index,root.shards[0],root.shards.at(-1)]) {
    for (const kind of ["missing","changed","truncated","oversize"]) {
      const bytes=pack.objects.get(part.sha256).slice();
      bytes[0]^=1;
      const data={missing:null,changed:bytes,truncated:bytes.slice(1),oversize:new Uint8Array(524289)}[kind];
      await assert.rejects(readShards(root,k=>k===part.sha256?data:pack.loadBytes(k),s));
    }
  }
});
