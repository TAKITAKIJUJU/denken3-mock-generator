import assert from "node:assert/strict";
import {createHash,randomBytes,randomUUID} from "node:crypto";
import {readFile,readdir} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {Miniflare} from "miniflare";
import {runtimeModules} from "./personal-test-runtime.mjs";
import {instantTopics} from "./instant.mjs";
import {authorizeGuest,guestHandler} from "./guest-entry.mjs";
import {createInstant} from "./personal-generation.mjs";
const [guestRoot,privateRoot,shell]=process.argv.slice(2).map(x=>resolve(x));
const pin=async p=>(await readFile(join(p,"catalog.sha256"),"utf8")).trim();
const [gp,pp,page,csp]=await Promise.all([pin(guestRoot),pin(privateRoot),readFile(join(shell,"index.html"),"utf8"),readFile(join(shell,"csp.txt"),"utf8")]);
const root=fileURLToPath(new URL("./",import.meta.url)),origin="https://cbt.tshr-admin.com";
const login=randomBytes(32).toString("hex"),identity=randomBytes(32).toString("hex");
const modules=[...runtimeModules,"guest-entry"];
const m=new Miniflare({
  compatibilityDate:"2026-07-30",modulesRoot:root,
  modules:[{type:"ESModule",path:join(root,"guest-local.mjs"),contents:`import {guestHandler} from "./guest-entry.mjs";export default guestHandler(${JSON.stringify(page)},${JSON.stringify(csp)});`},
    ...modules.map(n=>({type:"ESModule",path:join(root,n+".mjs")}))],
  bindings:{HOST:"cbt.tshr-admin.com",CATALOG:pp,PERSONAL_OWNER:"yes",PERSONAL_KEY:login,PERSONAL_HISTORY_KEY:identity,
    GUEST_READY:"yes",GUEST_CATALOG:gp},
  d1Databases:{DB:"private",GUEST_DB:"guest"},r2Buckets:{BANK:"private-bank",GUEST_BANK:"guest-bank"},
  ratelimits:Object.fromEntries(["API_LIMIT","START_LIMIT","GUEST_API_LIMIT","GUEST_START_LIMIT","GUEST_TOTAL_LIMIT"]
    .map((n,i)=>[n,{simple:{limit:800,period:60},namespace_id:String(972180011+i)}])),
});
const out={cases:[]};
const mig=(await readdir(join(root,"migrations"))).filter(x=>x.endsWith(".sql")).sort();
const setup=async (db,bank,p,visitor)=>{
 for(const f of mig){
  const text=await readFile(join(root,"migrations",f),"utf8");
  await db.batch(text.split(/;(?!\s*END;)/).map(x=>x.trim()).filter(Boolean).map(s=>db.prepare(s)));
 }
 if(visitor)await db.batch((await readFile(join(root,"guest-scope.sql"),"utf8")).split(";").map(x=>x.trim()).filter(Boolean).map(x=>db.prepare(x)));
 for(const k of await readdir(join(p,"objects")))await bank.put("cbt/v1/"+k,await readFile(join(p,"objects",k)));
};
const req=async(path,cookie,doc,status=200)=>{
 const h={...(cookie?{Cookie:cookie}:{}),...(doc?{Origin:origin,"Content-Type":"application/json"}:{})};
 const r=await m.dispatchFetch(origin+path,{method:doc?"POST":"GET",headers:h,body:doc?JSON.stringify(doc):undefined});
 const raw=await r.text();
 assert.equal(r.status,status,path+" "+raw.slice(0,120));
 return {data:r.headers.get("content-type")?.includes("application/json")?JSON.parse(raw):raw,cookie:r.headers.get("set-cookie")?.split(";")[0]};
};
try{
 const g=await m.getD1Database("GUEST_DB"), p=await m.getD1Database("DB");
 await setup(g,await m.getR2Bucket("GUEST_BANK"),guestRoot,true);
 await setup(p,await m.getR2Bucket("BANK"),privateRoot,false);
 const bindingCheck=guestHandler(page,csp);
 const limited={limit:async()=>({success:true})};
 const bindings={HOST:"cbt.tshr-admin.com",GUEST_READY:"yes",CATALOG:pp,GUEST_CATALOG:gp,
   GUEST_DB:p,GUEST_BANK:await m.getR2Bucket("GUEST_BANK"),
   GUEST_API_LIMIT:limited,GUEST_START_LIMIT:limited,GUEST_TOTAL_LIMIT:limited};
 for(const env of [bindings,{...bindings,GUEST_DB:g,GUEST_CATALOG:pp},
   {...bindings,GUEST_DB:g,GUEST_API_LIMIT:undefined}]){
   assert.equal((await bindingCheck.fetch(new Request(origin+"/api/courses"),env)).status,404);
 }
 assert.equal((await authorizeGuest(JSON.parse(await readFile(join(privateRoot,"objects",pp),"utf8")))).ok,false);
 assert.match((await req("/")).data,/data-cbt-channel="guest"/);
 assert.match((await req("/private-login")).data,/アクセスキー/);
 const x=await req("/api/courses");assert.match(x.cookie,/^__Host-cbt_guest=[a-f0-9]{64}$/);const owner=x.cookie;
 const y=await req("/api/courses");assert.notEqual(y.cookie,owner);
 const original="__Host-cbt_private="+login+"; "+owner;
 const privateData=(await req("/api/courses",original)).data;
 assert(privateData.courses.length===3&&privateData.courses.every(c=>c.mode==="D"));
 assert.equal((await req("/api/history",original)).data.history.length,0);
 assert.equal(x.data.courses.length,7);assert(x.data.courses.every(c=>c.mode==="A"));
 assert.equal(x.data.variableMocks.length,3);assert.equal(x.data.topicDrills.length,4);
 assert(x.data.instant.every(v=>v.F&&!v.C&&!v.D));
 const privateCookie="__Host-cbt_private="+login;
 for(const other of [owner+"; "+privateCookie+"; "+privateCookie,owner+"; __Host-cbt_private="+"0".repeat(64),
   owner+"; __Host-cbt_session="+identity]){
   assert.equal((await req("/api/courses",other)).data.guest,true);
 }
 const doubled=await req("/api/courses",owner+"; "+y.cookie);
 assert.notEqual(doubled.cookie,owner);assert.notEqual(doubled.cookie,y.cookie);
 await req("/api/recovery-code",owner,{},404);
 await req("/api/recover",owner,{},404);
 await req("/api/instant",owner,{mode:"C",subject:"theory",request:randomUUID()},409);
 await req("/api/instant",owner,{mode:"D",subject:"theory",request:randomUUID()},409);
 const post=(name,d,cookie=owner,status=200)=>req("/api/"+name,cookie,d,status).then(r=>r.data);
 const privatePlan=await post("plans",{index:0,request:randomUUID()},original);
 const privateAttempt=await post("start",{planId:privatePlan.planId,request:randomUUID()},original);
 await post("start",{planId:privatePlan.planId,request:randomUUID()},owner,409);
 await post("session",{id:privateAttempt.id},owner,404);
 await post("material-life",{id:privateAttempt.id,action:"finish",revision:0},owner,409);
 async function start(i){const plan=await post("plans",{...i,request:randomUUID()});
  assert.equal(plan.stage,"ready",JSON.stringify(plan));
  return post("start",{planId:plan.planId,request:randomUUID()});}
 async function grade(a){
   assert(!a.review);
   assert(!/"correct"\s*:/.test(JSON.stringify(a)));
   const selected=a.view.questions.find(q=>q.optional)?.number??null;
   const doc={id:a.id,answers:{},selected,flags:[],write_version:a.write_version};
   const z=await post("submit",doc);
   assert(z.review&&z.result&&z.result.score===0);
   return z;
 }
 for(const s of ["theory","power","law"]){
   const i=x.data.courses.findIndex(c=>c.subject===s);
   const a=await start({index:i});
   assert.equal(a.view.maximum,100);
   assert(a.view.questions.every(q=>/^https:\/\/www\.shiken\.or\.jp\/chief\/upload\/\d{8}_ch_third_q0[124]\.pdf#page=\d+$/.test(q.figure)));
   const r=await grade(a);out.cases.push({mode:"A",subject:s,count:Object.keys(r.review).length});
   await post("session",{id:a.id},y.cookie,404);
   const b=await start({poolId:x.data.variableMocks.find(x=>x.subject===s).poolId,policy:"random"});
   assert.equal(b.view.maximum,100);
   await grade(b);out.cases.push({mode:"B",subject:s,count:b.view.questions.length});
   const buckets=x.data.topicDrills.filter(p=>p.subject===s);
   let choices=[];
   for(const b of buckets){for(const t of b.topics.filter(t=>instantTopics(s).includes(t.id)&&t.count>0))choices.push({b,t});}
   choices.sort((a,b)=>b.t.count-a.t.count);
   assert(choices.length);
   for(let k=0;k<4;k++){
     const {b,t}=choices[0];
     const e=await start({poolId:b.poolId,policy:"random",topic:t.id,size:Math.min(8,b.maxQuestions,t.count)});
     await grade(e);
     if(k===0)out.cases.push({mode:"E",subject:s,count:e.view.questions.length});
     const p=await post("instant",{subject:s,mode:"F",request:randomUUID()});
     if(p.stage!=="ready")continue;
     const f=await post("start",{planId:p.planId,request:randomUUID()});
     assert(f.view.questions.length===1 && !f.view.questions[0].figure.startsWith("https"));
     const z=await grade(f);
     const fin=await post("material-life",{id:f.id,action:"finish",revision:z.retention.revision});
     assert.equal(fin.state,"removed");
     out.cases.push({mode:"F",subject:s,count:1,bodyRemoved:true});break;
   }
   assert(out.cases.some(k=>k.mode==="F"&&k.subject===s),s+" no valid weakness recipe");
 }
 const before=(await g.prepare("SELECT used FROM guest_recipe_budget").first()).used;
 const guestCatalog=JSON.parse(await readFile(join(guestRoot,"objects",gp),"utf8"));
 const guestAuth=await authorizeGuest(guestCatalog);
 const guestOwner=createHash("sha256").update(owner.split("=")[1]).digest("hex");
 const failedPut={put:()=>{throw new Error("simulated R2 failure");}};
 await assert.rejects(createInstant(g,guestCatalog,gp,guestOwner,{mode:"F",subject:"theory",request:randomUUID()},
   guestAuth,failedPut,null,{guest:true}),/simulated R2 failure/);
 assert.equal((await g.prepare("SELECT used FROM guest_recipe_budget").first()).used,before);
 const intent={mode:"F",subject:"theory",request:randomUUID()};
 const retried=await Promise.all(Array.from({length:6},()=>post("instant",intent)));
 assert(retried.every(x=>x.stage==="ready"&&x.planId===retried[0].planId));
 assert.equal((await g.prepare("SELECT used FROM guest_recipe_budget").first()).used,before+1);
 await g.prepare("UPDATE guest_recipe_budget SET used=39").run();
 const last=await Promise.all(["theory","power","law"].map(subject=>post("instant",{
   mode:"F",subject,request:randomUUID(),
 })));
 assert.equal(last.filter(x=>x.stage==="ready").length,1);
 assert.equal(last.filter(x=>x.reasonCode==="quota").length,2);
 assert.equal((await g.prepare("SELECT used FROM guest_recipe_budget").first()).used,40);
 assert.deepEqual(await post("instant",intent),retried[0]);
 out.budgetRetryVerified=true;
 const privateHistory=(await req("/api/history",original)).data.history;
 assert.deepEqual(privateHistory.map(x=>x.id),[privateAttempt.id]);
 assert.equal((await req("/api/history",y.cookie)).data.history.length,0);
 assert((await req("/api/history",owner)).data.history.length>=12);
 out.guestOwnerIsolation=true;
 out.privateCatalogRejected=true;
 out.privateModesUnchanged=true;
 out.budget=(await g.prepare("SELECT used FROM guest_recipe_budget").first()).used;
 assert.equal((await p.prepare("SELECT count(*) n FROM attempts").first()).n,1);
 console.log(JSON.stringify(out,null,2));
}finally{await m.dispose();}
