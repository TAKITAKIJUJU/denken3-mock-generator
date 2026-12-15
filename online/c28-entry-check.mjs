// Isolated only: exact candidate bundle, real entitled overlays and an
// read-back public theory E (or a self-contained synthetic fallback).
// No network egress, real credentials, personal history or production writes.
import assert from "node:assert/strict";
import {Miniflare} from "miniflare";
import {readFile,readdir} from "node:fs/promises";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {createHash,randomBytes,randomUUID} from "node:crypto";
import {canonicalBytes,fingerprint,summary,versions} from "./contracts.mjs";
import {authorizeGuest} from "./guest-entry.mjs";

const root=fileURLToPath(new URL("./",import.meta.url));
const sha=b=>createHash("sha256").update(b).digest("hex");
const rnd=()=>randomBytes(32).toString("hex");
const read=async f=>JSON.parse(await readFile(f,"utf8"));
const origin="https://cbt.tshr-admin.com";
const [candidate,materials,existingObjects,previousArchive,guestObjects]=process.argv.slice(2);
const check=(ok,id)=>{if(!ok)throw Error(id)};
const nonce=()=>({request:randomUUID()});
const secretNames=/\b(?:cbt_private|cbt_session|cbt_guest)=/;
const protectedFields=/"(?:correct|rationales|lines|sourceSha|units|set_id|variants|tieWeights|usageEvidence|assessmentSha)"\s*:/;
const questionFields=/"(?:items|stem|choices)"\s*:/;
const result={production:false,credentials:"random isolated fixture only",entitledMaterials:"approved real C/E/F",publicMaterials:guestObjects?"read-back public theory E and exact public catalog":"synthetic catalog with the existing public grant shape",checks:[],requests:0};
let phase="setup";
async function publicFixture(){
  if(guestObjects){
    const bytes=await readFile(join(materials,"guest-catalog.json"));
    const pin=sha(bytes),base=JSON.parse(bytes);
    check(pin===(await readFile(join(materials,"guest-catalog.sha256"),"utf8")).trim().split(/\s+/)[0],"guest_catalog_integrity");
    check((await authorizeGuest(base)).ok,"guest_catalog_authorized");
    const poolId="official-theory-E";
    const pool=base.pools.find(p=>p.id===poolId);
    const keys=pool.keys.map(k=>base.members[k].binding.object);
    const blobs=new Map([[pin,bytes],...await Promise.all(keys.map(async k=>[k,await readFile(join(guestObjects,k))]))]);
    return {pin,base,blobs,poolId,topic:pool.topics[0].id};
  }
  const guest=true;
  const profiles={...await read(join(root,"completion-shapes.json")),theory:await read(join(root,"theory-shape.json"))};
  const base={schema:2,members:{},courses:[],pools:[],enemies:[],retained:[],drills:{},
    personal:{purpose:guest?"denken3-guest-reference-v1":"denken3-owner-only-v1",revision:1}};
  const blobs=new Map();
  function store(x){const b=canonicalBytes(x),k=sha(b);blobs.set(k,b);return k;}
  const poolId=(s,m)=>s+"-legacy-"+m;
  for(const [subject,shape] of Object.entries(profiles)){
    const count=subject==="law"?3:2;
    const day=shape.profile.legal_reference_day;
    const mr={schema:"pool-member-v1",subject,legal_reference_day:day};
    const poolKeys=[];
    for(let r=0;r<count+(guest?0:2);r++){
      const mode=r<count?"A":r===count?"C":"D";
      const rules=structuredClone(shape);
      const keys=[],choices=[];
      const courseId=subject+"-"+mode+"-"+r;
      for(const [i,slot] of rules.slots.entries()){
        if(slot.group)choices.push(i);
        const id=courseId+"-"+i;
        const row={stem:"合成動作確認 "+(guest?"g":"o")+id,number:slot.number,figure:"",solution_figure:"",
          parts:slot.points.map((points,n)=>({number:slot.section==="A"?"":"("+(n?"b":"a")+")",
            prompt:"合成確認",columns:[],choices:Array.from({length:5},(_,j)=>({id:"z"+j,text:String(10+j),math:"",cells:[]})),
            points,correct:1+(n+i)%5,lines:["復習表示テスト"],rationales:[],formula:""}))};
        const origin=mode==="D"?{kind:"original"}:{kind:mode==="C"?"modified":"source",
          status:"official-written",sitting:rules.sitting,position:slot.section+slot.number,item:id,
          ...(mode==="C"?{sourceVersion:"synth",recipeVersion:"synth"}:{})};
        const meta={id,family:id,topic:"fixture",revision:1,secondary:[],day,legal:day!==null,origin};
        async function bind(row,meta,rule,slot){
          const binding={meta,object:store(row),rules:await fingerprint(rule),slot};
          const k=await fingerprint(binding);
          base.members[k]={binding,versions:await versions(row,rule),state:"owner-personal",
            scope:guest?"public-official-reference":mode==="D"?"private-original":"official-written-educational"};
          return k;
        }
        keys.push(await bind(row,meta,rules,slot.number));
        if(mode==="A")poolKeys.push(await bind({...row,number:""},{...meta,id:"pool-"+id},mr,slot.section+":"+slot.points.join("+")));
      }
      const c={mode,keys,choices,rules,shuffled:false,label:"旧合成 "+courseId,note:"合成動作確認"};
      base.courses.push({...c,...summary(c)});
    }
    const p={contractVersion:1,active:true,synthetic:true,label:"旧合成",note:"",subject,keys:poolKeys,memberRules:mr};
    base.pools.push({...p,id:poolId(subject,"B"),mode:"B",kind:"variable_mock",rules:shape});
    for(let i=0;i<(subject==="law"?2:1);i++)base.pools.push({...p,id:poolId(subject,"E"+i),mode:"E",
      kind:"topic_drill",topics:[{id:"fixture",label:"合成確認"}],rules:{schema:"topic-drill-v1",subject,
        revision:1,secondsPerQuestion:150,minSeconds:120,maxQuestions:8,legal_reference_day:day}});
  }
  assert((await authorizeGuest(base)).ok);
  const pin=store(base);
  return {pin,base,blobs,poolId:"theory-legacy-E0",topic:"fixture"};
}

async function run(){
  check(candidate&&materials&&existingObjects&&previousArchive,"arguments");
  const [modules,pins,metadata,ownerBytes,predecessor,guest]=await Promise.all([
    read(join(candidate,"modules.json")),read(join(candidate,"sha256.json")),read(join(candidate,"metadata.json")),
    readFile(join(materials,"owner-catalog.json")),read(previousArchive),publicFixture()]);
  const oldFiles=predecessor.files||predecessor;
  check(Object.keys(modules).length===Object.keys(pins).length&&
    Object.entries(modules).every(([name,body])=>sha(body)===pins[name]),"candidate_integrity");
  const owner=JSON.parse(ownerBytes.toString("utf8")),ownerPin=sha(ownerBytes);
  const overlay=(await readFile(join(materials,"overlay","overlay.sha256"),"utf8")).trim(),zero="0".repeat(64);
  check(metadata.bindings.every(x=>x.type==="inherit"),"candidate_inherited_only");
  const additions={PERSONAL_STUDY_MODE:"owner-v1",PERSONAL_STUDY_PIN:overlay};
  check(additions.PERSONAL_STUDY_PIN===overlay&&additions.PERSONAL_STUDY_MODE==="owner-v1","owner_pin");
  const key=rnd(),history=rnd(),other=rnd(),ownerCookie="__Host-cbt_private="+key;
  const build=(files,entry)=>[entry,...Object.keys(files).filter(k=>k!==entry)].map(k=>({
    type:"ESModule",path:join(root,k),contents:files[k]}));
  const beforeOptions={compatibilityDate:metadata.compatibility_date,modulesRoot:root,modules:build(oldFiles,"entry.mjs"),
    bindings:{HOST:new URL(origin).host,CATALOG:ownerPin,GUEST_CATALOG:guest.pin,GUEST_READY:"yes",
      PERSONAL_OWNER:"yes",PERSONAL_KEY:key,PERSONAL_HISTORY_KEY:history},
    d1Databases:{DB:"c28-owner",GUEST_DB:"c28-public"},r2Buckets:{BANK:"c28-owner",GUEST_BANK:"c28-public"},
    ratelimits:Object.fromEntries(["API_LIMIT","START_LIMIT","GUEST_API_LIMIT","GUEST_START_LIMIT","GUEST_TOTAL_LIMIT"]
      .map((n,i)=>[n,{simple:{limit:500,period:60},namespace_id:String(99194001+i)}])),
    outboundService:()=>{throw Error("no egress");}};
  const options={...beforeOptions,modules:build(modules,metadata.main_module),bindings:{...beforeOptions.bindings,...additions}};
  const m=new Miniflare(beforeOptions);
  const mark=id=>result.checks.push(id);
  async function sql(db,f){
    const stmts=(await readFile(join(root,f),"utf8")).split(/;(?!\s*END;)/).map(x=>x.trim()).filter(Boolean);
    await db.batch(stmts.map(x=>db.prepare(x)));
  }
  const put=async(r,objects)=>{
    const rows=[...objects];
    for(let i=0;i<rows.length;i+=8)await Promise.all(rows.slice(i,i+8).map(async([k,b])=>{
      check(sha(b)===k,"object_integrity");
      await r.put("cbt/v1/"+k,b);
    }));
  };
  async function request(path,{cookie="",doc=null,scope=null,status=200,expectedLocation=null,navigationHeaders=false,
      contentType=null,requestOrigin=origin}={}){
    const post=doc!==null;
    const r=await m.dispatchFetch(origin+path,{method:post?"POST":"GET",redirect:"manual",
      headers:{...(cookie?{Cookie:cookie}:{}),...(post?{Origin:requestOrigin,"Content-Type":contentType||"application/json"}:{}),
        ...(scope?{"X-CBT-View-Scope":scope}:{}),...(navigationHeaders?{Accept:"text/html"}:{})},
      body:post?(typeof doc==="string"?doc:JSON.stringify(doc)):undefined});
    const bytes=await r.text();result.requests++;
    check(r.status===status,"unexpected_status_"+path.split("?")[0].replaceAll("/","_")+"_"+r.status);
    check(![key,history,other].some(k=>bytes.includes(k))&&!secretNames.test(bytes),"credential_body");
    if(expectedLocation)check(r.headers.get("Location")===expectedLocation,"redirect_target");
    if(pathsNoSpend.has(path)&&status===200){
      check(!protectedFields.test(bytes),"protected_fields_before_grade");
      if(path!=="/api/start"&&path!=="/api/save")check(!questionFields.test(bytes),"premature_question_body");
    }
    const data=bytes.trimStart().startsWith("{")?JSON.parse(bytes):null;
    if(scope && r.headers.has("X-CBT-View-Scope") && status===409)
      check(data?.reasonCode==="view_scope_changed","scope_mismatch_code");
    return {r,bytes,data};
  }
  const pathsNoSpend=new Set(["/api/courses","/api/plans","/api/instant","/api/start","/api/save"]);
  const api=(name,opts)=>request("/api/"+name,opts).then(x=>x.data);
  const trainingShown=x=>x.instant?.some(i=>i.cSittings?.length||i.bankF||i.bankTopics?.length);
  const edit=a=>({id:a.id,answers:{"1.1":"1"},flags:[],selected:a.view.questions.find(q=>q.optional)?.number??null,
    write_version:a.write_version});
  const start=(planId,cookie,scope=null)=>api("start",{cookie,scope,doc:{planId,...nonce()}});
  const guestPool=guest.poolId;
  const routes=await readdir(join(root,"migrations"));
  let guestCookie;
  const ownerBucket=()=>m.getR2Bucket("BANK"),db=()=>m.getD1Database("DB");
  const active=async(expect,generation,next)=>{
    const d=await db();
    const ans=await d.prepare("UPDATE private_study_head SET cpin=?,generation=generation+1 WHERE id=1 AND catalog=? AND cpin=? AND generation=?")
      .bind(next,ownerPin,expect,generation).run();
    check(ans.meta.changes===1,"activation");
  };
  async function count(binding){
    const d=await m.getD1Database(binding);
    return Promise.all(["attempts","plans","question_exposures"].map(t=>d.prepare("SELECT count(*) AS n FROM "+t).first().then(x=>x.n)));
  }
  try{
    for(const n of ["DB","GUEST_DB"]){
      const d=await m.getD1Database(n);
      for(const f of routes.filter(f=>/^000[1-8]_/.test(f)).sort())await sql(d,"migrations/"+f);
      if(n==="GUEST_DB")await sql(d,"guest-scope.sql");
    }
    await put(await ownerBucket(),[[ownerPin,ownerBytes]]);
    await put(await m.getR2Bucket("GUEST_BANK"),guest.blobs);
    phase="separate_old_attempts";
    const publicBefore=await request("/api/courses");
    guestCookie=publicBefore.r.headers.get("Set-Cookie")?.split(";")[0];
    check(guestCookie?.startsWith("__Host-cbt_guest=")&&publicBefore.data.guest===true,"public_cookie");
    const priorPublicPlan=await api("plans",{cookie:guestCookie,doc:{poolId:guestPool,size:1,policy:"random",topic:guest.topic,...nonce()}});
    const priorPublic=await start(priorPublicPlan.planId,guestCookie);
    const gradedPublic=await api("submit",{cookie:guestCookie,doc:edit(priorPublic)});
    check(gradedPublic.review&&gradedPublic.result,"prior_public_grade");
    const oldC=(await api("courses",{cookie:ownerCookie})).courses.find(x=>x.mode==="C");
    const keys=owner.courses[oldC.courseIndex].keys.map(k=>owner.members[k].binding.object);
    await put(await ownerBucket(),await Promise.all(keys.map(async k=>[k,await readFile(join(existingObjects,k))])));
    const ownerPlan=await api("plans",{cookie:ownerCookie,doc:{index:oldC.courseIndex,...nonce()}});
    const priorOwner=await start(ownerPlan.planId,ownerCookie);
    let exact=edit(priorOwner);
    exact.answers={"1.1":"1"};
    const saved=await api("save",{cookie:ownerCookie,doc:exact});
    const ownerBefore=await count("DB"),publicCounts=await count("GUEST_DB");
    mark("old owner saved + old public graded pre-candidate");

    phase="mount_candidate";
    const d=await db();await sql(d,"migrations/0009_private_study.sql");
    const staged=join(materials,"overlay","objects");
    await put(await ownerBucket(),await Promise.all((await readdir(staged)).map(async k=>[k,await readFile(join(staged,k))])));
    await d.prepare("INSERT INTO private_study_head VALUES(1,?,?,1,'[]')").bind(ownerPin,zero).run();
    await m.setOptions(options);
    await active(zero,1,overlay);
    phase="same_entry_legacy_login";
    const [publicPage,entitledPage,publicCatalog,entitled] = await Promise.all([
      request("/",{cookie:guestCookie,navigationHeaders:true}),
      request("/",{cookie:ownerCookie+"; "+guestCookie,navigationHeaders:true}),
      request("/api/courses",{cookie:guestCookie,scope:"public"}),
      request("/api/courses",{cookie:ownerCookie+"; "+guestCookie,scope:"entitled"})]);
    for(const doc of [publicPage,entitledPage,publicCatalog,entitled]){
      check(/(?:^|,)\s*no-store(?:\s*,|$)/i.test(doc.r.headers.get("Cache-Control")||""),"private_cache");
      check(/(?:^|,)\s*Cookie(?:\s*,|$)/i.test(doc.r.headers.get("Vary")||""),"vary_cookie");
    }
    for(const doc of [publicPage,entitledPage]){
      check(!doc.bytes.includes(overlay)&&!doc.bytes.includes(priorOwner.id)&&!doc.bytes.includes(priorPublic.id),"html_no_private_record");
      check(!protectedFields.test(doc.bytes),"no_secret_payload_html");
    }
    check(publicCatalog.data.guest===true&&!trainingShown(publicCatalog.data),"public_only_content");
    check(entitled.data.instant.length===3&&entitled.data.instant.every(i=>i.cSittings?.length===1&&
      (i.subject==="law"?(!i.bankF&&!i.bankTopics?.length):(i.bankF&&i.bankTopics.length))),"entitled_offer");
    check(!entitled.data.courses.some(x=>x.mode==="D")&&entitled.data.instant.every(x=>!x.D),"old_retire");
    for(const [response,expected] of [[publicCatalog,"public"],[entitled,"entitled"]]){
      check(response.r.headers.get("X-CBT-View-Scope")===expected&&
        /(?:^|,)\s*X-CBT-View-Scope(?:\s*,|$)/i.test(response.r.headers.get("Vary")||""),"scoped_cache_headers");
    }
    const both=guestCookie+"; "+ownerCookie;
    for(const [token,scope] of [[guestCookie,"public"],[both,"entitled"]]){
      const x=await request("/api/view-scope",{cookie:token,scope});
      assert.deepEqual(x.data,{ready:true});
      check(x.r.headers.get("X-CBT-View-Scope")===scope,"scope_echo");
    }
    for(const [token,scope] of [[guestCookie,"entitled"],[both,"public"]]){
      const x=await request("/api/view-scope",{cookie:token,scope,status:409});
      check(Object.keys(x.data).sort().join(",")==="error,reasonCode","minimal_scope_mismatch");
    }
    const loginPage=await request("/private-login",{cookie:guestCookie,navigationHeaders:true});
    check(loginPage.bytes.includes("アクセスキー")&&!loginPage.r.headers.get("Location"),"legacy_login");
    const auth=await request("/private-login",{cookie:guestCookie,doc:new URLSearchParams({key}).toString(),
      contentType:"application/x-www-form-urlencoded",status:303,expectedLocation:"/"});
    const issued=auth.r.headers.get("Set-Cookie")||"";
    check(/^__Host-cbt_private=/.test(issued)&&/Secure/.test(issued)&&/HttpOnly/.test(issued)&&
      /SameSite=Strict/.test(issued)&&/Max-Age=2592000/.test(issued)&&!issued.includes("__Host-cbt_guest"),
      "legacy_cookie_scopes");
    const approved=await api("courses",{cookie:both,scope:"entitled"});
    assert.deepEqual(approved,entitled.data);
    mark("same root, deterministic both-cookie priority, preserved compatible login");
    mark("no-store, Vary Cookie, dynamically limited catalogs, no early keys");

    phase="scope_boundary";
    await request("/api/courses",{cookie:both,scope:"public",status:409});
    await request("/api/courses",{cookie:guestCookie,scope:"entitled",status:409});
    await request("/api/courses",{cookie:guestCookie,scope:"not-a-scope",status:409});
    await request("/api/instant",{cookie:guestCookie,scope:"entitled",status:409,
      doc:{mode:"C",subject:"theory",sitting:"theory:2023:second",...nonce()}});
    await request("/api/plans",{cookie:both,scope:"public",status:409,
      doc:{poolId:guestPool,size:1,policy:"random",topic:guest.topic,...nonce()}});
    assert.deepEqual(await count("DB"),ownerBefore);
    assert.deepEqual(await count("GUEST_DB"),publicCounts);
    mark("stale shell refuses reads + writes without side effects");

    phase="identity_transition";
    for(const token of ["",guestCookie,guestCookie+"; __Host-cbt_private="+other,guestCookie+"; "+ownerCookie+"; "+ownerCookie]){
      const x=await api("courses",{cookie:token});
      check(x.guest===true&&!trainingShown(x),"no_unearned_entitlement");
    }
    const anotherOwner=ownerCookie+"; __Host-cbt_session="+other;
    check(!trainingShown(await api("courses",{cookie:anotherOwner})),"other_owner_no_current_overlay");
    for(const token of [guestCookie,guestCookie+"; __Host-cbt_private="+other,anotherOwner]){
      await request("/api/session",{cookie:token,doc:{id:priorOwner.id},status:404});
    }
    const againPlan=await api("plans",{cookie:guestCookie,scope:"public",doc:{poolId:guestPool,size:1,policy:"random",topic:guest.topic,...nonce()}});
    const againPublic=await start(againPlan.planId,guestCookie,"public");
    const afterPublicGrade=await api("submit",{cookie:guestCookie,scope:"public",doc:edit(againPublic)});
    check(afterPublicGrade.review&&afterPublicGrade.result,"unified_public_grade");
    const newPublicCounts=await count("GUEST_DB");
    mark("public theory E access, start and grade via unified candidate");
    const pubRecovered=await api("session",{cookie:guestCookie,scope:"public",doc:{id:priorPublic.id}});
    check(pubRecovered.result&&pubRecovered.review,"public_cookie_return");
    await request("/api/session",{cookie:both,scope:"entitled",doc:{id:priorPublic.id},status:404});
    const restored=await api("session",{cookie:both,scope:"entitled",doc:{id:priorOwner.id}});
    check(restored.write_version===saved.write_version&&!restored.result&&!restored.review&&
      !protectedFields.test(JSON.stringify(restored)),"saved_private_return");
    await request("/cbt/v1/"+overlay,{cookie:guestCookie,status:404});
    await request("/cbt/v1/"+overlay,{cookie:both,status:404});
    mark("missing/changed/duplicate auth, other identity, direct URL and cross-history denial");
    mark("expiry simulation by cookie omission; entitlement restoration resumes preserved attempt");

    phase="new_owner_attempt_stop_compatibility";
    const choices=entitled.data.instant.find(x=>x.subject==="theory").bankTopics;
    const topic=typeof choices[0]==="string"?choices[0]:choices[0].id;
    const ePlan=await api("instant",{cookie:both,scope:"entitled",doc:{mode:"E",variant:"bank-practice",subject:"theory",topic,...nonce()}});
    const eAttempt=await start(ePlan.planId,both,"entitled");
    check(eAttempt.view.questions.length===1,"private_practice_one_item");
    const eGraded=await api("submit",{cookie:both,scope:"entitled",doc:edit(eAttempt)});
    check(eGraded.review&&eGraded.result,"private_practice_grade");
    mark("real approved owner E attempt starts and grades using unified endpoint");
    const p=await api("instant",{cookie:both,scope:"entitled",doc:{mode:"C",subject:"law",sitting:"law:2023:second",...nonce()}});
    check(p.planId,"new_law_plan");
    const a=await start(p.planId,both,"entitled"), answer=edit(a);
    answer.answers={"1.1":"1"};
    const s=await api("save",{cookie:both,scope:"entitled",doc:answer});
    await active(overlay,2,zero);
    check(!trainingShown(await api("courses",{cookie:both,scope:"entitled"})),"stopped_offer_not_visible");
    const again=await api("session",{cookie:both,scope:"entitled",doc:{id:a.id}});
    check(again.write_version===s.write_version&&!again.result&&!again.review&&!protectedFields.test(JSON.stringify(again)),"new_attempt_preserved");
    const graded=await api("submit",{cookie:both,scope:"entitled",doc:{...answer,write_version:again.write_version}});
    check(graded.result?.maximum===100&&graded.review,"grade_after_stop");
    const report=await api("analysis?subject=law",{cookie:both,scope:"entitled"});
    check(report.trend.length===1,"law_stats");
    const oldGrade=await api("submit",{cookie:both,scope:"entitled",doc:{...exact,write_version:restored.write_version}});
    check(oldGrade.result?.maximum===100&&oldGrade.review,"grade_old_after_stop");
    assert.deepEqual(await count("GUEST_DB"),newPublicCounts);
    mark("new and old owner attempts grade and survive stop; public history unchanged");
    phase="compatible_C27_rollback";
    const headSql="SELECT catalog,cpin,generation,withdrawals FROM private_study_head WHERE id=1";
    const headBefore=await (await db()).prepare(headSql).first();
    const oldAndNewOwnerCounts=await count("DB");
    await m.setOptions({...options,modules:beforeOptions.modules});
    const returned=await api("session",{cookie:both,doc:{id:a.id}});
    check(returned.result?.score===graded.result.score&&returned.result?.maximum===100&&returned.review,"rollback_keeps_c28_attempt");
    const legacy=await api("session",{cookie:both,doc:{id:priorOwner.id}});
    check(legacy.result?.score===oldGrade.result.score&&legacy.review,"rollback_keeps_c27_attempt");
    assert.deepEqual(await (await db()).prepare(headSql).first(),headBefore);
    assert.deepEqual(await count("DB"),oldAndNewOwnerCounts);
    assert.deepEqual(await count("GUEST_DB"),newPublicCounts);
    check(!trainingShown(await api("courses",{cookie:both})),"rollback_does_not_reactivate");
    mark("compatible C27 software rollback preserved both graded editions, both history stores and the inactive head");
  }finally{
    await m.dispose();
  }
}
try{await run();console.log(JSON.stringify(result,null,2))}
catch(e){console.error(phase,e.name,/^[A-Za-z0-9_]+$/.test(e.message)?e.message:"",e.stack?.match(/c28-entry-check\.mjs:(\d+)/)?.[1]);process.exitCode=1}
