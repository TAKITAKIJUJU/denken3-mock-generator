import {completionFixture} from "./completion-fixture.mjs";
import {poolFixture} from "./phase2-fixture.mjs";
import {writeCatalog} from "./synthetic.mjs";
import {paper} from "./phase1-fixture.mjs";
import {Miniflare} from "miniflare";
import {readFile,readdir,mkdtemp,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join, resolve} from "node:path";
import {emptyCatalog,fixture} from "./synthetic.mjs";

const url = new URL("./",import.meta.url);
const read = path => readFile(new URL(path,url),"utf8");
const host = "cbt.tshr-admin.com";
export async function runtime(html = "", csp = "", phase1 = false, config = {}) {
  const root = await mkdtemp(join(tmpdir(),"denken3-online-"));
  const path = join(root,"bank");
  const bank = phase1 && await paper(path);
  const digest = phase1 ? await writeCatalog(path,bank) : await fixture(path);
  const nextPath = join(root,"next");
  const next = await fixture(nextPath,"two");
  const revokedPath = join(root,"revoked");
  const revoked = await fixture(revokedPath,"revoked");
  const emptyPath = join(root,"empty");
  const empty = await emptyCatalog(emptyPath);
  let isolated = config.isolated ?? "yes";
  let trust = config.releaseTrust;
  let checkpoint = config.admissionCheckpoint;
  const completion = config.completion === true;
  let formalModes=config.formalModes===true;
  const options = catalog => ({
    cf:false, // Local test metadata only; never populate it over HTTPS.
    ...(config.profileHeap===true ? {inspectorPort:0,inspectorHost:"127.0.0.1"} : {}),
    compatibilityDate:"2026-07-30", modulesRoot:resolve(url.pathname),
    modules:[
      {type:"ESModule",path:resolve(url.pathname,"entry.mjs"),contents:`import {${completion ? "completionHandler as handler" : "handler"}} from "./${completion ? "completion-entry" : "worker"}.mjs";
      ${formalModes&&!completion?'import {unifiedHandler} from "./unified-entry.mjs";':''}
      export default ${formalModes&&!completion?'unifiedHandler(':''}handler(${JSON.stringify(html)},${JSON.stringify(csp)}${formalModes&&!completion?', {formalModes:true}), async()=>false, {formalModes:true}':""});`},
      ...["worker.mjs","browser-owner.mjs","contracts.mjs","plans.mjs","assembly.mjs","analysis.mjs","past-history.mjs","offline-past.mjs",...(formalModes&&!completion?["unified-entry.mjs"]:[]),...(completion ? ["completion-entry.mjs","completion-admission.mjs","completion-authority.mjs","completion-multi.mjs","completion-shards.mjs","completion-jobs.mjs","completion-study.mjs"] : [])].map(path=>({type:"ESModule",path:resolve(url.pathname,path)})),
    ],
    bindings:{
      ISOLATED:isolated,
      HOST:host,
      CATALOG:catalog,
      ...(trust !== undefined ? {RELEASE_TRUST:trust} : {}),
      ...(checkpoint !== undefined ? {ADMISSION_CHECKPOINT:JSON.stringify(checkpoint)} : {}),
    },
    ratelimits:{API_LIMIT:{simple:{limit:120,period:60},namespace_id:"2906130145"},
      START_LIMIT:{simple:{limit:12,period:60},namespace_id:"2906130146"}},
    d1Databases:{DB:"personal"},d1Persist:join(root,"d1"),
    r2Buckets:{BANK:"test-bank"},r2Persist:join(root,"r2"),
  });
  let mf = new Miniflare(options(digest));
  const applyMigration = async (db, file) => {
    // Keep the single-statement trigger bodies in 0002 intact.
    const sql = (await read("migrations/"+file)).split(/;(?!\s*END;)/).map(s=>s.trim()).filter(Boolean);
    await db.batch(sql.map(statement=>db.prepare(statement)));
  };
  const db = await mf.getD1Database("DB");
  const initialMigrations = config.migrations ?? (await readdir(join(url.pathname,"migrations"))).sort();
  for (const file of initialMigrations)
    await applyMigration(db, file);
  const bucket = await mf.getR2Bucket("BANK");
  for (const dir of [path,nextPath,revokedPath,emptyPath]) for (const key of await readdir(join(dir,"objects")))
    await bucket.put("cbt/v1/"+key,await readFile(join(dir,"objects",key)));
  return {
    ...(config.profileHeap===true ? {inspector:()=>mf.getInspectorURL()} : {}),
    bank,
    db:()=>mf.getD1Database("DB"),
    bucket:()=>mf.getR2Bucket("BANK"),
    async migrate(file = "0002_plans.sql") {
      const storage = await mf.getD1Database("DB");
      await applyMigration(storage, file);
      const columns = (await storage.prepare("PRAGMA table_info(attempts)").all()).results.map(c=>c.name);
      await storage.prepare("SELECT a.snapshot FROM attempts a JOIN plans p ON a.plan_id=p.id JOIN generation_jobs j ON j.plan_id=p.id JOIN question_exposures e ON e.attempt=a.id LIMIT 0").run();
      const integrity = (await storage.prepare("PRAGMA quick_check").all()).results;
      const foreignKeys = (await storage.prepare("PRAGMA foreign_key_check").all()).results;
      return {columns, integrity, foreignKeys};
    },
    async replace(data, nextConfig = {}) {
      if (Object.hasOwn(nextConfig,"formalModes")) formalModes=nextConfig.formalModes===true;
      if (Object.hasOwn(nextConfig, "releaseTrust")) trust = nextConfig.releaseTrust;
      if (Object.hasOwn(nextConfig, "admissionCheckpoint")) checkpoint = nextConfig.admissionCheckpoint;
      if (Object.hasOwn(nextConfig, "isolated")) isolated = nextConfig.isolated;
      const storage = await mf.getR2Bucket("BANK");
      if (nextConfig.objectDir) {
        for (const key of await readdir(nextConfig.objectDir))
          await storage.put("cbt/v1/"+key,await readFile(join(nextConfig.objectDir,key)));
      }
      const key = typeof data === "string" ? data : await writeCatalog(path,data);
      for (const file of await readdir(join(path,"objects")))
        await storage.put("cbt/v1/"+file,await readFile(join(path,"objects",file)));
      await mf.dispose();
      mf = new Miniflare(options(key));
    },
    paper:(revision,mode)=>paper(path,revision,mode),
    phase2:(options)=>poolFixture(path,options),
    completion:()=>completionFixture(path),
    async request(path, payload, {cookie, hostname = host, origin = "https://"+host, ip, extra={}} = {}) {
      const headers = {...(cookie ? {Cookie:cookie} : {}),...extra};
      if (ip) headers["CF-Connecting-IP"] = ip;
    if (payload !== undefined) Object.assign(headers,{"Content-Type":"application/json",origin});
      return mf.dispatchFetch("https://"+hostname+path,{method:payload === undefined?"GET":"POST",
        headers,body:payload === undefined?undefined:JSON.stringify(payload)});
    },
    async clearCatalog() { await mf.dispose(); mf = new Miniflare(options(empty)); },
    async promote(revoke = false) { await mf.dispose(); mf = new Miniflare(options(revoke ? revoked : next)); },
    async addHistory(id) {
      const storage = await mf.getD1Database("DB");
      await storage.prepare(`INSERT INTO attempts(id,owner,nonce,intent,plan,label,started,deadline,result)
        SELECT 'historic'||value,owner,'historic'||value,intent,plan,label,started,deadline,result
        FROM attempts,json_each(?) WHERE attempts.id=?`).bind(JSON.stringify(Array.from({length:101},(_,i)=>i)),id).run();
    },
    async expire(id) {
      const storage = await mf.getD1Database("DB");
      await storage.prepare("UPDATE attempts SET deadline=0 WHERE id=?").bind(id).run();
    },
    async dispose() { await mf.dispose(); await rm(root,{recursive:true,force:true}); },
  };
}
