// Disposable Miniflare only: no credentials, remote client, or input DB path.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {chmod, mkdtemp, readFile, readdir, rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {backup, DatabaseSync} from "node:sqlite";
import {fileURLToPath, pathToFileURL} from "node:url";
import {Miniflare} from "miniflare";

const sqlDir=fileURLToPath(new URL("./migrations/", import.meta.url));
const hash=data=>createHash("sha256").update(data).digest("hex");
const majorTables=["plans","attempts","exposures","question_exposures","generation_jobs",
  "generation_work","generation_leases","study_intervals","admission_head","material_life",
  "instant_members","private_study_head"];
const migrationFiles=async()=> (await readdir(sqlDir)).filter(x=>/^\d+_.*\.sql$/.test(x)).sort();
const shaFile=async p=>hash(await readFile(p));
const ident=s=>'"'+s.replaceAll('"','""')+'"';
const bytesReplacer=(_key,value)=>typeof value==="bigint"?{integer:String(value)}
  :value instanceof Uint8Array?{bytes:Buffer.from(value).toString("base64")}:value;
const json=value=>JSON.stringify(value,bytesReplacer);
const encodeRows=(db,sql)=>{
  const stmt=db.prepare(sql);
  stmt.setReadBigInts(true);
  return stmt.all().map(json).sort();
};

export function inspectLocalD1(path){
  const db=new DatabaseSync(path,{readOnly:true});
  try {
    assert.deepEqual(db.prepare("PRAGMA integrity_check").all().map(row=>row.integrity_check),["ok"]);
    assert.equal(db.prepare("PRAGMA foreign_key_check").all().length,0);
    const schema=encodeRows(db,"SELECT type,name,tbl_name,sql FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'");
    const names=db.prepare("SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'")
      .all().map(r=>r.name).sort();
    for (const name of majorTables) assert(names.includes(name),"missing D1 application table");
    assert.equal(db.prepare(`SELECT count(*) n FROM attempts a LEFT JOIN plans p ON p.id=a.plan_id
      WHERE a.plan_id IS NOT NULL AND (p.id IS NULL OR a.owner<>p.owner OR a.plan<>p.frozen)`).get().n,0);
    assert.equal(db.prepare(`SELECT count(*) n FROM attempts WHERE NOT json_valid(answers)
      OR NOT json_valid(flags) OR (result IS NOT NULL AND NOT json_valid(result))`).get().n,0);
    // D1 updates its internal platform metadata when the restored emulator opens.
    // The schema and every application table remain in the strict comparison.
    const tables=Object.fromEntries(names.filter(name=>name!=="_cf_METADATA").map(name=>{
      const rows=encodeRows(db,"SELECT * FROM "+ident(name));
      return [name,{count:rows.length,digest:hash(json(rows))}];
    }));
    return {schemaDigest:hash(json(schema)),tables};
  } finally {db.close();}
}

async function sqliteFile(dir,witness) {
  const files=(await readdir(dir,{recursive:true,withFileTypes:true}))
    .filter(x=>x.isFile() && x.name.endsWith(".sqlite"))
    .map(x=>join(x.parentPath,x.name));
  const matches=files.filter(path=>{
    const db=new DatabaseSync(path,{readOnly:true});
    try {
      return Boolean(db.prepare("SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?").get(witness));
    } finally { db.close(); }
  });
  assert.equal(matches.length,1,"expected one local D1 file matching the known schema witness");
  return matches[0];
}

async function copyDb(source, dest) {
  assert.notEqual(source,dest);
  const db=new DatabaseSync(source,{readOnly:true});
  try { await backup(db,dest); } finally {db.close();}
  await chmod(dest,0o600);
}

function localInstance(d1Persist){
  return new Miniflare({cf:false,modules:true,script:`export default {
    async fetch(request, env) {
      if (new URL(request.url).pathname!=="/rehearsal") return new Response(null,{status:404});
      const open=await env.DB.prepare("SELECT count(*) n FROM attempts WHERE result IS NULL").first();
      const graded=await env.DB.prepare("SELECT count(*) n FROM attempts WHERE result IS NOT NULL").first();
      const head=await env.DB.prepare("SELECT generation FROM private_study_head WHERE id=1").first();
      return Response.json({open:open.n,graded:graded.n,head:head?.generation??null});
    }
  }`, d1Databases:{DB:"v25-local-restore-rehearsal"}, d1Persist});
}

async function seed(instance) {
  const db=await instance.getD1Database("DB");
  for(const name of await migrationFiles()){
    const sql=await readFile(join(sqlDir,name),"utf8");
    await db.batch(sql.split(/;(?!\s*END;)/).map(x=>x.trim()).filter(Boolean).map(s=>db.prepare(s)));
  }
  const run=(sql,...values)=>db.prepare(sql).bind(...values).run();
  const s="a".repeat(64), t="b".repeat(64), owner="local-synthetic";
  const frozen=json({items:["fixture-position"],archive:s});
  await run("INSERT INTO plans VALUES (?,?,?,?,?,?)","p1",owner,"plan-1",1,100,frozen);
  await run(`INSERT INTO attempts (id,owner,nonce,intent,plan,label,started,deadline,answers,plan_id)
    VALUES (?,?,?,?,?,?,?,?,?,?)`,"open",owner,"one","exam",frozen,"synthetic",100,200,'{"fixture":2}',"p1");
  await run(`INSERT INTO attempts (id,owner,nonce,intent,plan,label,started,deadline,answers,result,snapshot)
    VALUES (?,?,?,?,?,?,?,?,?,?,?)`,"graded",owner,"two","exam",frozen,"legacy synthetic",100,200,
    '{"fixture":1}','{"score":5}','{"subject":"theory","finished":120}');
  await run("INSERT INTO exposures VALUES (?,?,?)",owner,"fixture-position","fixture-family");
  await run("INSERT INTO question_exposures VALUES (?,?,?,?,?,?,?,?,?,?,?)",owner,"open",0,
    "fixture-position","fixture-family",null,0,0,null,102,103);
  await run("INSERT INTO study_intervals VALUES (?,?,?,?,?,?)",owner,"fixture-token-001","open",101,106,107);
  await run("INSERT INTO generation_jobs VALUES (?,?,?,?,?,?,?,?,?)","job",owner,"dedup","assembly","ready",null,null,"p1",100);
  await run("INSERT INTO generation_work VALUES (?,?,?,?,?,?)","job",owner,"theory",s,42,100);
  await run("INSERT INTO generation_leases VALUES (?,?,?,?,?,?,?,?,?,?,?)","lease",owner,"job",102,112,s,t,null,null,null,null);
  await run("INSERT INTO material_life (plan_id,owner,digest,unstarted_until,changed) VALUES (?,?,?,?,?)","p1",owner,s,300,103);
  await run("INSERT INTO instant_members VALUES (?,?,?)",owner,"generated-fixture","p1");
  await run("INSERT INTO admission_head VALUES (?,?,?,?,?,?)",1,2,s,t,"prepared",400);
  await run("INSERT INTO private_study_head VALUES (?,?,?,?,?)",1,s,t,3,json([t]));
}

// Fresh working directory, distinct emulators and no user-supplied DB/SQL.
export async function rehearseLocalD1Restore(){
  const root=await mkdtemp(join(tmpdir(),"v25-d1-rehearsal-"));
  const srcDir=join(root,"source"), dstDir=join(root,"restore");
  let source, target;
  try {
    source=localInstance(srcDir);
    await seed(source);
    const readApp=async instance=>{
      const response=await instance.dispatchFetch("http://isolated.invalid/rehearsal");
      assert.equal(response.status,200);
      return response.json();
    };
    const beforeApp=await readApp(source);
    assert.deepEqual(beforeApp,{open:1,graded:1,head:3});
    await source.dispose(); source=undefined;
    const src=await sqliteFile(srcDir,"attempts");
    const before=inspectLocalD1(src);
    const beforeSha=await shaFile(src);
    const save=join(root,"backup.sqlite");
    await copyDb(src,save);
    const archiveSha=await shaFile(save);
    assert.deepEqual(inspectLocalD1(save),before);

    target=localInstance(dstDir);
    assert.equal((await (await target.getD1Database("DB")).prepare(
      "SELECT count(*) n FROM sqlite_schema WHERE name='attempts'").first()).n,0);
    await (await target.getD1Database("DB")).prepare("CREATE TABLE restore_witness (v INTEGER)").run();
    await target.dispose(); target=undefined;
    const dst=await sqliteFile(dstDir,"restore_witness");
    await copyDb(save,dst);
    assert.deepEqual(inspectLocalD1(dst),before);

    target=localInstance(dstDir);
    assert.deepEqual(await readApp(target),beforeApp);
    await target.dispose(); target=undefined;
    assert.deepEqual(inspectLocalD1(dst),before);
    assert.equal(await shaFile(src),beforeSha);
    assert.equal(await shaFile(save),archiveSha);

    // Negative control: table counts stay identical after one answer changes.
    const changed=new DatabaseSync(dst);
    try { changed.prepare("UPDATE attempts SET answers=? WHERE id=?").run('{"fixture":3}',"open"); }
    finally { changed.close(); }
    const after=inspectLocalD1(dst);
    assert.equal(after.tables.attempts.count,before.tables.attempts.count);
    assert.notEqual(after.tables.attempts.digest,before.tables.attempts.digest);
    assert.equal(after.schemaDigest,before.schemaDigest);
    return {
      scope:"LOCAL_MINIFLARE_SYNTHETIC_ONLY",integrity:"ok",foreignKeyViolations:0,
      restoredTables:Object.fromEntries(majorTables.map(n=>[n,before.tables[n].count])),
      schemaAndRowsMatched:true, sameCountMutationDetected:true, backupSha256:archiveSha,
      applicationView:beforeApp,
    };
  } finally {
    if (source) await source.dispose();
    if (target) await target.dispose();
    await rm(root,{recursive:true,force:true});
  }
}

if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  if (process.argv.length!==2) throw new Error("The local rehearsal accepts no arguments");
  console.log(JSON.stringify(await rehearseLocalD1Restore()));
}
