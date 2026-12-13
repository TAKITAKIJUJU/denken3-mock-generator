import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {mkdir, mkdtemp, rm, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {resolve, join} from "node:path";
import {test} from "node:test";
import {fileURLToPath} from "node:url";

test("the frozen deploy entrance refuses Schema 2 before any network operation", async t=>{
  const dir=await mkdtemp(join(tmpdir(),"denken3-local-deploy-guard-"));
  t.after(()=>rm(dir,{recursive:true,force:true}));
  const script=fileURLToPath(new URL("./deploy.mjs",import.meta.url));
  const bytes=JSON.stringify({schema:2,courses:[],members:{}});
  const hash=createHash("sha256").update(bytes).digest("hex");
  await mkdir(join(dir,"objects"));
  await Promise.all([
    writeFile(join(dir,"index.html"),"<!doctype html><title>local fixture</title>"),
    writeFile(join(dir,"csp.txt"),"connect-src 'self'"),
    writeFile(join(dir,"catalog.sha256"),hash),
    writeFile(join(dir,"objects",hash),bytes),
  ]);
  // No inherited credentials or connectivity. Local rejection precedes fetch.
  const env={CF_DEPLOY_TOKEN:"test-only-not-a-token",CF_ACCOUNT_ID:"0".repeat(32),
    CBT_FREE_CONFIRMED:"true",CBT_LIVE_SMOKE_VERIFIED:"true",CBT_PUBLIC_CATALOG_SHA256:hash};
  const guard=`globalThis.fetch = () => { process.stderr.write("NETWORK_FORBIDDEN"); process.exit(91); };
    process.argv = [process.execPath, ${JSON.stringify(script)}, "promote", ${JSON.stringify(resolve(dir))}];
    await import(${JSON.stringify(new URL("./deploy.mjs",import.meta.url).href)});`;
  assert.throws(()=>execFileSync(process.execPath,["--input-type=module","--eval",guard],
    {env,encoding:"utf8",stdio:"pipe",timeout:5000}),e=>{
    assert.equal(e.status,1);
    assert.match(e.stderr,/Isolated editions cannot be deployed/);
    assert.doesNotMatch(e.stderr,/NETWORK_FORBIDDEN/);
    return true;
  });
});
