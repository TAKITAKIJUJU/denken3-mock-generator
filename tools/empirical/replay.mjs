// Real private packets; only Miniflare, local D1/R2. No HTTP egress, no remote
// mutation, no pin, RNG or selection override. The owner cookie is random test
// data and is never persisted. Distinguish this from live participation.
import assert from "node:assert/strict";
import {readFile,readdir,mkdir,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {randomUUID,randomBytes} from "node:crypto";
import {createRequire} from "node:module";
import {pathToFileURL} from "node:url";
import {context,raw,sha,sig,checkAssignment} from "./multi-lib.mjs";
const cli=process.argv.slice(2);
const previousOnly=cli.includes("--previous-only");
const [source,privateBank,guestBank,packet,out,ledgerPath]=cli.filter(x=>x!=="--previous-only");
assert(out,"node replay.mjs ONLINE PRIVATE_BANK GUEST_BANK PACKET PRIVATE_OUTPUT [LEDGER.json]");
const root=resolve(source);
const {Miniflare}=createRequire(join(root,"package.json"))("miniflare");
const load=n=>import(pathToFileURL(join(root,n+".mjs")));
const {runtimeModules}=await load("personal-test-runtime");
const {checkedSnapshot}=await load("analysis");
const {bodyKey}=await load("material-life");
const ctx=await context(source,packet,privateBank,ledgerPath);
const {subject,catalog,cat,pins,runtime,m,admitted,store,d,rules}=ctx;
const expected=runtime.releaseFor(cat,catalog)[subject];
assert(expected?.manifest===pins.manifest&&expected.admission===pins.admission&&expected.until===pins.until,
       "must use real staged pins, no simulated release");
const read=async path=>readFile(join(root,path),"utf8");
const guest=(await readFile(join(guestBank,"catalog.sha256"),"utf8")).trim();
const host="cbt.tshr-admin.com",origin="https://"+host;
const login=randomBytes(32).toString("hex"),history=randomBytes(32).toString("hex"),owner="__Host-cbt_private="+login;
const subjects=[subject];
const fromRate=["API_LIMIT","START_LIMIT","GUEST_API_LIMIT","GUEST_START_LIMIT","GUEST_TOTAL_LIMIT"];
const modules=[...new Set([...runtimeModules,"guest-entry"])];
let egress=0;
const sim=new Miniflare({compatibilityDate:"2026-07-30",modulesRoot:root,
  modules:[{type:"ESModule",path:join(root,"private-http-replay.mjs"),
    contents:'import {guestHandler} from "./guest-entry.mjs"; export default guestHandler(\'<html lang="ja"></html>\',"");'},
    ...modules.map(n=>({type:"ESModule",path:join(root,n+".mjs")}))],
  bindings:{HOST:host,PERSONAL_OWNER:"yes",PERSONAL_KEY:login,PERSONAL_HISTORY_KEY:history,
    CATALOG:catalog,GUEST_READY:"yes",GUEST_CATALOG:guest},
  d1Databases:{DB:"isolated",GUEST_DB:"reference"},r2Buckets:{BANK:"private-bank",GUEST_BANK:"public-bank"},
  ratelimits:Object.fromEntries(fromRate.map((n,i)=>[n,{simple:{limit:800,period:60},namespace_id:String(972181021+i)}])),
  outboundService(){egress++;throw new Error("external HTTP forbidden");}});
const routes={};
async function api(route,doc,status=200,cookie=owner){
  const r=await sim.dispatchFetch(origin+"/api/"+route,{method:doc?"POST":"GET",
    headers:{...(cookie?{Cookie:cookie}:{}),...(doc?{Origin:origin,"Content-Type":"application/json"}:{})},
    body:doc?JSON.stringify(doc):undefined});
  const str=await r.text();assert.equal(r.status,status,route);
  const tag=route.split("?")[0]+":"+r.status;
  routes[tag]=(routes[tag]||0)+1;
  if(status!==200)return null;
  return {...JSON.parse(str),cookie:r.headers.get("set-cookie")?.split(";")[0]};
}
const tidy=o=>assert(!/"(?:correct|origin|counts|bounds|lines|subtype|profileId|realized|digest|admission|empirical)"\s*:/.test(JSON.stringify(o)),
  "answer-bearing metadata before submit");
const ask=()=>({subject,mode:"D",variant:"empirical",request:randomUUID()});
const record={subject,scope:"in-process Miniflare HTTP, real packets and staged module pins; synthetic account and answers only",
  manifest:pins.manifest,admission:pins.admission,moduleHashes:Object.fromEntries(await Promise.all(modules.map(async n=>[n,sha(await read(n+".mjs"))]))),
  cases:[],draws:[],routes};
try{
  const db=await sim.getD1Database("DB"),bucket=await sim.getR2Bucket("BANK");
  const guestDb=await sim.getD1Database("GUEST_DB"),guestBucket=await sim.getR2Bucket("GUEST_BANK");
  for(const f of (await readdir(join(root,"migrations"))).filter(p=>p.endsWith(".sql")).sort()){
    const stmts=(await read("migrations/"+f)).split(/;(?!\s*END;)/).map(s=>s.trim()).filter(Boolean);
    for(const x of [db,guestDb])await x.batch(stmts.map(t=>x.prepare(t)));
  }
  await guestDb.batch((await read("guest-scope.sql")).split(";").map(s=>s.trim()).filter(Boolean).map(t=>guestDb.prepare(t)));
  await guestBucket.put("cbt/v1/"+guest,await raw(guestBank,guest));
  await bucket.put("cbt/v1/"+catalog,await raw(privateBank,catalog));
  for(const k of [pins.manifest,pins.admission])await bucket.put("cbt/v1/"+k,await raw(packet,k));
  for(const [k,b] of store)await bucket.put("cbt/v1/"+k,b);
  assert((await api("courses")).instant.find(s=>s.subject===subject).empirical);
  const visitor=await api("courses",null,200,"");assert(visitor.cookie&&!visitor.instant.some(s=>s.empirical));
  await api("instant",ask(),409,visitor.cookie);
  await api("instant",{...ask(),profileId:m.profiles[0].id},409);
  await api("instant",{...ask(),previousDigests:[]},409);
  assert.equal((await db.prepare("SELECT count(*) n FROM plans").first()).n,0);
  const coverage=new Map(m.profiles.map(p=>[p.id,new Set(subject==="theory"?["17","18"]:["all"])]));
  const more=()=>[...coverage.values()].some(s=>s.size);
  const recent=[];let prev=null,parts=0,total=0;
  for(let i=0;i<12&&more();i++){
    const doc=ask(),plan=await api("instant",doc);
    assert.equal(plan.stage,"ready");assert.equal(plan.generated,0);assert.equal(plan.kind,"empirical");tidy(plan);
    assert.equal((await api("instant",doc)).planId,plan.planId);
    const ready=(await api("courses")).ready;assert(ready.some(p=>p.planId===plan.planId));tidy(ready);
    const frozen=JSON.parse((await db.prepare("SELECT frozen FROM plans WHERE id=?").bind(plan.planId).first()).frozen);
    const ep=frozen.generated.empirical;
    assert(ep.manifest===pins.manifest&&ep.admission===pins.admission);
    const p=m.profiles.find(prof=>prof.id===ep.profile);
    const drawn=d.composeEmpiricalD({profiles:m.profiles,rules,candidates:m.candidates,admitted,
      seed:frozen.generated.seed,previousDigests:prev,recentDigests:previousOnly?[]:recent});
    assert(drawn.stage==="ready"&&drawn.profileId===p.id&&!drawn.alternative);
    assert(sig(drawn.rows)===JSON.stringify(ep.items),"worker selection differed from expected history policy");assert.equal(ep.repeat,drawn.repeat);
    checkAssignment(ctx,p,drawn,ep.items.map(h=>m.candidates.find(c=>c.digest===h)));
    if(prev&&JSON.stringify(prev)===JSON.stringify(ep.items)){
      assert(["fixed-vector","budget"].includes(ep.repeat));assert(/同じ構成/.test(plan.note));
    }
    record.draws.push({profile:p.id,seed:frozen.generated.seed,repeat:ep.repeat,composition:sha(sig(drawn.rows))});
    prev=ep.items;recent.unshift(ep.items);if(recent.length>4)recent.pop();
    const needed=coverage.get(p.id);if(!needed.size)continue;
    const route=[...needed][0],selected=route==="all"?null:route;
    const start={planId:plan.planId,request:randomUUID()},initial=await api("start",start);
    tidy(initial);assert.equal((await api("start",start)).id,initial.id);
    assert.equal(initial.view.questions.length,p.slots.length);
    const selectedQs=initial.view.questions.filter(q=>!q.optional||q.number===selected);
    const answers=Object.fromEntries(selectedQs.flatMap(q=>q.parts).map((part,i)=>[part.slot,String(1+(i%5))]));
    const answer={id:initial.id,answers,selected,flags:[],write_version:initial.write_version};
    const saved=await api("save",answer);assert.equal((await api("save",answer)).write_version,saved.write_version);
    const resumed=await api("session",{id:initial.id});
    tidy(resumed);assert.deepEqual(resumed.answers,answers);
    await api("session",{id:initial.id},404,visitor.cookie);
    await api("session",{id:initial.id},404,owner+"; __Host-cbt_session="+"a".repeat(64));
    const grade=await api("submit",{...answer,write_version:saved.write_version});
    assert.equal(grade.result.maximum,100);
    assert.equal(grade.empirical.unknown,p.slots.filter(s=>s.category==="U").length);
    assert.deepEqual(grade.empirical.scored.counts,drawn.realized.scoring[route].categories);
    assert.deepEqual(grade.empirical.scored.bounds,drawn.measurement.bounds.scoring[route].categories);
    const stud=await db.prepare("SELECT * FROM attempts WHERE id=?").bind(initial.id).first();
    assert.equal(checkedSnapshot(stud,subject).mode,"D");
    assert.equal(Object.keys(grade.review).length,Object.keys(answers).length);
    let expected=0;
    for(const [slot,x] of Object.entries(grade.review)){
      const [idx,unit]=slot.split(".").map(Number);
      const q=JSON.parse(store.get(ep.items[idx-1])).row.parts[unit-1];
      assert.equal(x.correct,q.correct);assert.deepEqual(x.lines,q.lines);assert(x.lines.length>0);
      if(q.correct===Number(answers[slot]))expected+=q.points;
    }
    assert.equal(grade.result.score,expected);
    assert.deepEqual((await api("session",{id:initial.id})).empirical,grade.empirical);
    parts+=Object.keys(answers).length;total+=expected;
    const info=await api("analysis?subject="+subject+"&mode=D");
    assert.equal(info.totals.gradedParts,parts);assert.equal(info.totals.earnedPoints,total);
    const finished=await api("material-life",{id:initial.id,action:"finish",revision:grade.retention.revision});
    assert.equal(finished.state,"removed");assert.equal(await bucket.head(bodyKey(frozen.generated)),null);
    await api("session",{id:initial.id},409);
    const retained=await db.prepare("SELECT snapshot FROM attempts WHERE id=?").bind(initial.id).first();
    assert.equal(retained.snapshot,stud.snapshot);
    assert.deepEqual((await api("analysis?subject="+subject+"&mode=D")).totals,info.totals);
    assert.equal((await api("history")).history.find(x=>x.id===initial.id).available,false);
    assert(await bucket.head("cbt/v1/"+ep.items[0]));
    needed.delete(route);
    record.cases.push({profile:p.id,route,displayed:p.slots.length,scored:selectedQs.length,
      parts:Object.keys(answers).length,maximum:100,keyAndScore:true,explanationsExact:true,replayAndResume:true,
      historyAfterRemoval:true,guestAndForeignDenied:true,reuseSummary:true});
  }
  assert.equal(egress,0);
  record.externalRequests=egress;record.complete=!more();
  await mkdir(out,{recursive:true,mode:0o700});
  await writeFile(join(out,subject+"-http.json"),JSON.stringify(record,null,2)+"\n",{mode:0o600});
  console.log(JSON.stringify({subject,cases:record.cases.length,profiles:new Set(record.cases.map(c=>c.profile)).size,
    attempts:record.draws.length,allRequired:record.complete,egress}));
  assert(record.complete,"one or more required routes not sampled within natural owner quota");
}finally{await sim.dispose();}
