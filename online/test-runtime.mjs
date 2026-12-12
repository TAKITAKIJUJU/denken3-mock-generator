import {Miniflare} from "miniflare";
import {readFile,readdir,mkdtemp,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join, resolve} from "node:path";
import {generateKeyPairSync,sign} from "node:crypto";
import {fixture} from "./synthetic.mjs";

const url = new URL("./",import.meta.url);
const read = path => readFile(new URL(path,url),"utf8");
const host = "cbt.tshr-admin.com";
const email = "owner@example.invalid";
const issuer = "https://test.cloudflareaccess.com";
const audience = "test-personal-app";

export async function runtime(html = "", csp = "") {
  const root = await mkdtemp(join(tmpdir(),"denken3-online-"));
  const path = join(root,"bank");
  const digest = await fixture(path);
  const nextPath = join(root,"next");
  const next = await fixture(nextPath,"two");
  const revokedPath = join(root,"revoked");
  const revoked = await fixture(revokedPath,"revoked");
  const {privateKey,publicKey} = generateKeyPairSync("rsa",{modulusLength:2048});
  const jwk = {...publicKey.export({format:"jwk"}),kid:"test"};
  function token(overrides = {}, key = privateKey) {
    const encode = x => Buffer.from(JSON.stringify(x)).toString("base64url");
    const exp = Math.floor(Date.now()/1000)+120;
    const text = encode({alg:"RS256",kid:"test"})+"."+encode({iss:issuer,aud:[audience],exp,email,type:"app",...overrides});
    return text+"."+sign("sha256",Buffer.from(text),key).toString("base64url");
  }
  const options = catalog => ({
    compatibilityDate:"2026-07-30", modulesRoot:resolve(url.pathname),
    modules:[
      {type:"ESModule",path:resolve(url.pathname,"entry.mjs"),contents:`import {handler} from "./worker.mjs";
      export default handler(${JSON.stringify(html)},${JSON.stringify(csp)}, async () => [${JSON.stringify(jwk)}]);`},
      ...["worker.mjs","auth.mjs"].map(path=>({type:"ESModule",path:resolve(url.pathname,path)})),
    ],
    bindings:{HOST:host,CATALOG:catalog,ACCESS_TEAM:"test.cloudflareaccess.com",ACCESS_AUD:audience,OWNER_EMAIL:email},
    d1Databases:{DB:"personal"},d1Persist:join(root,"d1"),
    r2Buckets:{BANK:"test-bank"},r2Persist:join(root,"r2"),
  });
  let mf = new Miniflare(options(digest));
  const db = await mf.getD1Database("DB");
  for (const sql of (await read("migrations/0001_attempts.sql")).split(";").map(s=>s.trim()).filter(Boolean))
    await db.prepare(sql).run();
  const bucket = await mf.getR2Bucket("BANK");
  for (const dir of [path,nextPath,revokedPath]) for (const key of await readdir(join(dir,"objects")))
    await bucket.put("cbt/v1/"+key,await readFile(join(dir,"objects",key)));
  return {
    token,
    async request(path, payload, {jwt = token(), hostname = host, origin = "https://"+host} = {}) {
      const headers = jwt ? {"Cf-Access-Jwt-Assertion":jwt} : {};
      if (payload !== undefined) Object.assign(headers,{"Content-Type":"application/json",origin});
      return mf.dispatchFetch("https://"+hostname+path,{method:payload === undefined?"GET":"POST",
        headers,body:payload === undefined?undefined:JSON.stringify(payload)});
    },
    async promote(revoke = false) { await mf.dispose(); mf = new Miniflare(options(revoke ? revoked : next)); },
    async addHistory(id) {
      const storage = await mf.getD1Database("DB");
      await storage.prepare(`INSERT INTO attempts(id,nonce,intent,plan,label,started,deadline,result)
        SELECT 'historic'||value,'historic'||value,intent,plan,label,started,deadline,result
        FROM attempts,json_each(?) WHERE attempts.id=?`).bind(JSON.stringify(Array.from({length:101},(_,i)=>i)),id).run();
    },
    async expire(id) {
      const storage = await mf.getD1Database("DB");
      await storage.prepare("UPDATE attempts SET deadline=0 WHERE id=?").bind(id).run();
    },
    async dispose() { await mf.dispose(); await rm(root,{recursive:true,force:true}); },
  };
}
