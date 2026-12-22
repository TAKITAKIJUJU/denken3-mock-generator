import assert from "node:assert/strict";
import {test} from "node:test";
import {hasPrivateSession,ownerSessionCookie,pinLockSeconds} from "./owner-auth.mjs";
import {privateRuntime} from "./personal-test-runtime.mjs";
import {randomBytes} from "node:crypto";

test("owner PIN reserves five attempts globally, expires, and only issues separate sessions on success", async t=>{
  const app=await privateRuntime({pin:"a".repeat(64),objects:[]});
  t.after(()=>app.close());
  const authDb=await app.instance.getD1Database("PASSKEY_DB");
  const post=(value,ip=1)=>app.instance.dispatchFetch(app.origin+"/private-login",{
    method:"POST",redirect:"manual",headers:{
      Origin:app.origin,"Content-Type":"application/x-www-form-urlencoded","CF-Connecting-IP":`192.0.2.${ip}`,
    },body:new URLSearchParams(value),
  });
  const right={pin:app.loginPin};
  const wrong={pin:String((Number(app.loginPin)+1)%100000000).padStart(8,"0")};
  const failures=await Promise.all(Array.from({length:9},(_,i)=>post(wrong,i+1)));
  assert.deepEqual(failures.map(r=>r.status).sort(),[401,401,401,401,401,429,429,429,429]);
  assert(failures.every(r=>!r.headers.has("set-cookie")));
  const locked=await post(right);
  assert.equal(locked.status,429);
  assert.equal(locked.headers.get("retry-after"),String(pinLockSeconds));
  assert(!locked.headers.has("set-cookie"));
  assert.equal((await app.request("/api/past-history",null,{cookie:""})).status,401);

  await authDb.prepare("UPDATE owner_pin_limit SET retry_at = unixepoch() - 1").run();
  assert.equal((await post({key:app.loginPin})).status,401);
  const first=await post(right), second=await post(right);
  assert.equal(first.status,303);
  assert.equal(second.status,303);
  const header=first.headers.get("set-cookie");
  assert(/^__Host-cbt_private=\d+\.[a-f0-9]{64}\.[a-f0-9]{64}; Path=\/; Max-Age=\d+; Secure; HttpOnly; SameSite=Strict$/.test(header));
  assert(header!==second.headers.get("set-cookie"));
  assert.equal((await authDb.prepare("SELECT attempts FROM owner_pin_limit").first()).attempts,0);
});

test("owner sessions authenticate signed unexpired tokens, excluding raw signing keys and duplicate cookies", async()=>{
  const key=randomBytes(32).toString("hex");
  const env={PERSONAL_KEY:key};
  const cookie=(await ownerSessionCookie(env)).split(";")[0];
  const check=c=>hasPrivateSession(new Request("https://cbt.tshr-admin.com/",{headers:{Cookie:c}}),env);
  assert(await check(cookie));
  assert(!await check("__Host-cbt_private="+key));
  assert(!await check(cookie+"; "+cookie));
  assert(!await check(cookie.slice(0,-1)+(cookie.endsWith("0")?"1":"0")));
  assert(!await check(cookie.replace(/=\d+/,"=1")));
  const rotated={PERSONAL_KEY:randomBytes(32).toString("hex")};
  assert(!await hasPrivateSession(new Request("https://cbt.tshr-admin.com/",{headers:{Cookie:cookie}}),rotated));
});
