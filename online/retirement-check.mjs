import {sessionToken} from "./owner-auth-fixture.mjs";
// Local only. Supply GUEST_BANK PRIVATE_BANK OLD_PACKETS; no live read/write.
// The OLD entry below is just a pre-cutover fixture. Neither it nor its trigger
// are part of guest-bundle.mjs. No new authored D/E/F content is produced.
import assert from "node:assert/strict";
import {createHash,randomBytes,randomUUID as nonce} from "node:crypto";
import {readFile,readdir} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {Miniflare} from "miniflare";
import {runtimeModules} from "./personal-test-runtime.mjs";
import {withdrawn} from "./plans.mjs";
import {releaseFor} from "./empirical-runtime.mjs";

const [guest,priv,old]=process.argv.slice(2).map(x=>resolve(x));
const root=fileURLToPath(new URL("./",import.meta.url));
const host="cbt.tshr-admin.com",origin="https://"+host;
const login=randomBytes(32).toString("hex"),owner="__Host-cbt_private="+await sessionToken(login);
const history=randomBytes(32).toString("hex");
const sha=b=>createHash("sha256").update(b).digest("hex");
const pin=async path=>(await readFile(join(path,"catalog.sha256"),"utf8")).trim();
const [gp,pp]=await Promise.all([pin(guest),pin(priv)]);
const m=new Miniflare({
  compatibilityDate:"2026-07-30",modulesRoot:root,
  modules:[{type:"ESModule",path:join(root,"cutover-test.mjs"),contents:`
    import {guestHandler} from "./guest-entry.mjs";
    const candidate=guestHandler('<html lang="ja">',''), old=guestHandler('<html lang="ja">','',{retireAuthored:false});
    export default {fetch:(r,e)=> (r.headers.get("x-old")==="yes"?old:candidate).fetch(r,e)};`},
    ...[...runtimeModules,"guest-entry"].map(n=>({type:"ESModule",path:join(root,n+".mjs")}))],
  bindings:{HOST:host,CATALOG:pp,PERSONAL_OWNER:"yes",PERSONAL_KEY:login,PERSONAL_HISTORY_KEY:history,
    GUEST_READY:"yes",GUEST_CATALOG:gp},
  d1Databases:{DB:"owner",GUEST_DB:"visitor"},r2Buckets:{BANK:"local-owner",GUEST_BANK:"local-guest"},
  ratelimits:Object.fromEntries(["API_LIMIT","START_LIMIT","GUEST_API_LIMIT","GUEST_START_LIMIT","GUEST_TOTAL_LIMIT"]
    .map((n,i)=>[n,{simple:{limit:500,period:60},namespace_id:String(972199011+i)}])),
  outboundService:()=>{throw Error("no egress");}
});
const sql=async(db,f)=>db.batch((await readFile(join(root,f),"utf8")).split(/;(?!\s*END;)/)
  .map(x=>x.trim()).filter(Boolean).map(s=>db.prepare(s)));
async function put(bucket,dir,key) {
  assert.match(key,/^[a-f0-9]{64}$/);
  const bytes=await readFile(join(dir,"objects",key));
  assert.equal(sha(bytes),key);
  await bucket.put("cbt/v1/"+key,bytes);
  return JSON.parse(bytes);
}
async function setup(d,b,dir,pin){
  const db=await m.getD1Database(d),bucket=await m.getR2Bucket(b);
  for(const f of (await readdir(join(root,"migrations"))).filter(f=>f.endsWith(".sql")).sort())
    await sql(db,"migrations/"+f);
  if(d==="GUEST_DB")await sql(db,"guest-scope.sql");
  const catalog=await put(bucket,dir,pin);
  const needed=new Set([...catalog.courses,...catalog.pools].flatMap(c=>c.keys)
    .map(k=>catalog.members[k].binding.object));
  for(const k of needed)await put(bucket,dir,k);
  if(!catalog.personal.templates)return {db,bucket,catalog};
  for(const [name,k] of Object.entries(catalog.personal.templates))
    if(name.startsWith("C:"))await put(bucket,dir,k);
  return {db,bucket,catalog};
}
let guestCookie;
const logger={verifications:0,localOnly:true,archive:{},resumed:0,finished:0,held:0};
async function request(name,doc,status=200,cookie=owner,legacy=false){
  const r=await m.dispatchFetch(origin+"/api/"+name,{method:doc?"POST":"GET",
    headers:{...(legacy?{"x-old":"yes"}:{}),...(cookie?{Cookie:cookie}:{}),
      ...(doc?{Origin:origin,"Content-Type":"application/json"}:{})},
    body:doc?JSON.stringify(doc):undefined});
  const body=r.headers.get("content-type")?.includes("application/json")?await r.json():{};
  assert.equal(r.status,status,name);
  if(!cookie)guestCookie=r.headers.get("set-cookie")?.split(";")[0];
  logger.verifications++;
  return body;
}
const before=(name,doc)=>request(name,doc,200,owner,true);
const start=p=>({planId:p.planId,request:nonce()});
const submit=async(a,cookie=owner)=>{
  const selected=a.view.questions.find(q=>q.optional)?.number??null;
  const save={id:a.id,selected,flags:[],answers:{"1.1":"1"},write_version:a.write_version};
  const saved=await request("save",save,200,cookie);
  const read=await request("session",{id:a.id},200,cookie);
  assert.deepEqual(read.answers,save.answers);
  const result=await request("submit",{...save,write_version:saved.write_version},200,cookie);
  assert(result.result&&result.review&&Object.keys(result.review).length>0);
  assert.deepEqual((await request("session",{id:a.id},200,cookie)).result,result.result);
  ++logger.finished;
};
try{
  const {db,bucket,catalog}=await setup("DB","BANK",priv,pp);
  await setup("GUEST_DB","GUEST_BANK",guest,gp);
  const grants=releaseFor(catalog,pp);
  const aggregate={};
  for(const s of ["theory","power","law"]){
    const dir=join(old,s),pin=grants[s];
    assert(pin);
    const a=await put(bucket,dir,pin.admission),manifest=await put(bucket,dir,pin.manifest);
    assert.equal(a.manifest,pin.manifest);
    assert.equal(manifest.candidates.length,a.proofs.length);
    for(const c of manifest.candidates)await put(bucket,dir,c.digest);
    aggregate[s]=manifest.candidates.length;
  }
  logger.archive=aggregate;
  const oldCourses=await before("courses");
  assert(!oldCourses.authoredSupply);
  const fixed=oldCourses.courses.filter(x=>x.mode==="D");
  assert.equal(fixed.length,3);
  const stale=[],active=[],replays=[];
  for(const c of fixed){
    const index=c.courseIndex;
    const p=await before("plans",{index,request:nonce()});
    const retry=start(p),attempt=await before("start",retry);
    active.push({retry,attempt});
    stale.push(await before("plans",{index,request:nonce()}));
    const doc={mode:"D",variant:"empirical",subject:c.subject,request:nonce()};
    const prep=await before("instant",doc);
    assert.equal(prep.stage,"ready");
    const retry2=start(prep);
    active.push({retry:retry2,attempt:await before("start",retry2)});
    const queued={...doc,request:nonce()};replays.push(queued);
    stale.push(await before("instant",queued));
  }
  assert.equal((await before("courses")).ready.length,3);
  const counts=()=>db.prepare("SELECT (SELECT count(*) FROM attempts) a,(SELECT count(*) FROM plans) p,(SELECT count(*) FROM generation_jobs) j,(SELECT count(*) FROM question_exposures) e,(SELECT count(*) FROM material_life) l").first();
  const initial=await counts();
  const observed=await request("courses"),visitor=await request("courses",null,200,"");
  assert(guestCookie&&visitor.guest);
  for(const listing of [observed,visitor]){
    assert.equal(listing.authoredSupply.status,"preparing");
    assert.equal(listing.ready.length,0);
    assert(!listing.courses.some(x=>x.mode==="D"));
    assert(listing.instant.every(x=>!x.D&&!x.F&&!x.empirical&&!x.bankF&&!x.bankTopics&&!x.bankSets));
    assert(listing.variableMocks.length&&listing.variableMocks.every(x=>x.mode==="B"));
    assert(listing.topicDrills.length&&listing.topicDrills.every(x=>x.mode==="E"));
  }
  assert.deepEqual(observed.courses,oldCourses.courses.filter(x=>x.mode==="C"));
  assert.deepEqual(observed.topicDrills,oldCourses.topicDrills);
  assert.deepEqual(observed.variableMocks,oldCourses.variableMocks);
  for(const doc of replays)assert.equal((await request("instant",doc)).reasonCode,"supply_retired");
  for(const p of stale){
    assert.equal(p.stage,"ready");
    assert.equal((await request("start",start(p),409)).reasonCode,"supply_retired");
    ++logger.held;
  }
  for(const c of fixed){
    const subject=c.subject;
    assert.equal((await request("plans",{index:c.courseIndex,request:nonce()},409)).reasonCode,"supply_retired");
    for(const doc of [{mode:"D"},{mode:"D",variant:"empirical"},{mode:"E",variant:"bank-practice",topic:"all"},
       {mode:"F"},{mode:"F",variant:"bank-practice"},...[3,4,5].map(count=>({mode:"F",variant:"bank-practice",count}))]){
      const p=await request("instant?retireAuthored=false",{subject,...doc,request:nonce()});
      assert.equal(p.reasonCode,"supply_retired");assert.equal(p.planId,null);
    }
    assert.equal((await request("instant",{subject,mode:"F",request:nonce()},200,guestCookie)).reasonCode,"supply_retired");
    await request("instant",{subject,mode:"D",request:nonce()},409,guestCookie);
  }
  for(const cookie of [owner,guestCookie]){
    await request("jobs",null,404,cookie);
    await request("jobs",{subject:"theory",kind:"authoring",request:nonce()},404,cookie);
  }
  const pool=catalog.pools.find(p=>p.mode==="E");
  const scope={retireAuthored:true};
  assert(!withdrawn(catalog,pool,scope));
  for(const key of ["absent",catalog.courses[fixed[0].courseIndex].keys[0]])
    assert(withdrawn(catalog,{...pool,keys:[...pool.keys,key]},scope));
  for(const {retry,attempt} of active){
    await request("start",{...retry,request:nonce()},409);
    const replay=await request("start",retry);
    assert.equal(replay.id,attempt.id);assert.equal(replay.started,attempt.started);
    await request("session",{id:attempt.id},404,guestCookie);
    await request("session",{id:attempt.id},404,owner+"; __Host-cbt_session="+"b".repeat(64));
    ++logger.resumed;
  }
  assert.deepEqual(await counts(),initial);
  for(const {attempt} of active)await submit(attempt);
  const h=await request("history");
  assert.equal(h.history.length,6);
  assert(h.history.every(x=>x.result&&x.available&&x.mode==="D"));
  const rec=await request("recovery-code",{});
  assert((await request("recover",rec)).restored);
  assert.deepEqual(await request("history"),h);
  await request("recover",rec,404,guestCookie);
  for(const subject of Object.keys(aggregate))
    assert((await request("analysis?subject="+subject)).totals.gradedParts>0);
  for(const [kind,pick] of [["C",{index:observed.courses[0].courseIndex}],["E",{poolId:pool.id,topic:"all",size:3,policy:"random"}],
    ["B-owner",{poolId:observed.variableMocks[0].poolId,policy:"random"}],["B",{poolId:visitor.variableMocks[0].poolId,policy:"random"}]]){
    const cookie=kind==="B"?guestCookie:owner;
    const p=await request("plans",{request:nonce(),...pick},200,cookie);
    assert.equal(p.stage,"ready",kind);await submit(await request("start",start(p),200,cookie),cookie);
  }
  const additional=await request("instant",{mode:"C",subject:"theory",request:nonce()});
  assert.equal(additional.stage,"ready");
  const visible=(await request("courses")).ready;
  assert.deepEqual(visible.map(p=>p.planId),[additional.planId]);
  await submit(await request("start",start(additional)));
  const f=await request("reinforce",{poolId:pool.id,size:3,policy:"unseen",request:nonce()});
  assert.notEqual(f.reasonCode,"supply_retired");
  const gf=await request("reinforce",{poolId:visitor.topicDrills[0].poolId,size:3,policy:"unseen",request:nonce()},200,guestCookie);
  assert.notEqual(gf.reasonCode,"supply_retired");
  logger.guestF=gf.stage;
  if(f.stage==="ready")await submit(await request("start",start(f)));
  else assert(["insufficient_data","no_weakness","supply_insufficient"].includes(f.reasonCode));
  logger.sourceF=f.stage;
  console.log(JSON.stringify(logger));
}finally{await m.dispose();}
