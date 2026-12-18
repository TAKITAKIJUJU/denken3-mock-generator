import assert from "node:assert/strict";
import test from "node:test";
import {rehearseLocalD1Restore} from "./v25-d1-restore-local.mjs";

test("isolated D1 backup restores schema, all records and saved/graded visibility in a distinct emulator",
  {timeout:60000},async()=>{
    const r=await rehearseLocalD1Restore();
    assert.equal(r.scope,"LOCAL_MINIFLARE_SYNTHETIC_ONLY");
    assert.equal(r.integrity,"ok");
    assert.equal(r.foreignKeyViolations,0);
    assert.equal(r.schemaAndRowsMatched,true);
    assert.equal(r.sameCountMutationDetected,true);
    assert.equal(Object.keys(r.restoredTables).length,12);
    assert.equal(r.restoredTables.attempts,2);
    assert.equal(Object.values(r.restoredTables).reduce((a,b)=>a+b),13);
    assert.deepEqual(r.applicationView,{open:1,graded:1,head:3});
    assert.match(r.backupSha256,/^[0-9a-f]{64}$/);
  });
