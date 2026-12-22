import {sessionToken} from "./owner-auth-fixture.mjs";
// Isolation only. Assets remain owner-only files outside Git. Miniflare does
// not invoke the account, deploy a Worker, or read real learner histories.
import test from "node:test";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash,randomBytes,randomUUID} from "node:crypto";
import {mkdtemp,readFile,readdir,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {gunzipSync} from "node:zlib";
import {Miniflare} from "miniflare";

const here=fileURLToPath(new URL(".",import.meta.url));
const digest=body=>createHash("sha256").update(body).digest("hex");
const fixture=process.env.DENKEN_V25_CUTOVER_FIXTURE;
const origin="https://cbt.tshr-admin.com";
const formal={"X-CBT-Mode-Version":"2"};
const dictionary="0113d201d16a53861eb97c6980673a5e0cea115e704906e67015074f0dc05855";
const identify=r=>[r.subject,r.year,r.term].join(":");
const count=rows=>rows.reduce((n,r)=>n+(r.count??r.keys.length),0);
const required=b=>Boolean(b);

test("offline Worker cutover: 105 active, 27 retained, compatible reverse switch",{
  skip:!fixture,timeout:120000,
},async()=>{
  const root=await mkdtemp(join(tmpdir(),"v25-cutover-"));
  let instance;
  try{
    const input=resolve(fixture);
    const file=p=>readFile(resolve(input,p));
    const json=async p=>JSON.parse(await file(p));
    // The 4 approved non-archive slots are carried over unchanged; the
    // compatibility input is the complete historical archive index.
    const current=await json("all31-reviewed.json");
    const original=await json("live-old-archives.json");
    const previous=[...current.filter(r=>!r.archive),...original];
    const retained=await json("compat-resume.json");
    const archived=current.filter(r=>r.archive);
    assert.equal(current.length,105);
    assert.equal(previous.length,104);
    assert.equal(count(current),1428);
    assert.equal(count(current.filter(r=>r.subject==="law")),310);
    assert.equal(retained.length,27);
    const published=new Map(current.filter(r=>r.archive).map(r=>[identify(r),r]));
    const shifted=original.filter(r=>published.get(identify(r))?.index!==r.index);
    assert.equal(shifted.length,8,"raw archive selection index shifts");
    const bank=await file("live-bank.json"), pin=digest(bank);
    const key=randomBytes(32).toString("hex"), history=randomBytes(32).toString("hex");
    const bindings={HOST:"cbt.tshr-admin.com",PERSONAL_OWNER:"yes",PERSONAL_KEY:key,
      PERSONAL_HISTORY_KEY:history,CATALOG:pin};
    async function manifest(label,rows,old,isIntegrated){
      const m=join(root,label+"-active.json"), p=join(root,label+"-past.json"), b=join(root,label+"-bundle.json");
      await writeFile(m,JSON.stringify(rows),{mode:0o600});
      await writeFile(p,JSON.stringify(old),{mode:0o600});
      const out=execFileSync(process.env.PYTHON??"python3",
        ["-m","tools.production_cbt","--manifest",m,"--resume-manifest",p,
          ...(isIntegrated?["--integrated-owner"]:[]),"--output",b],
        {cwd:resolve(here,".."),encoding:"utf8",stdio:["ignore","pipe","pipe"]});
      assert.match(out,/CBT Worker verified:/);
      return JSON.parse(await readFile(b,"utf8"));
    }
    const forward=await manifest("forward",current,original,false);
    const merged=await manifest("merged",current,original,true);
    // The reverse build consumes the *actual deployed* forward index, never
    // the raw candidate coordinates that still contain eight legacy shifts.
    const packed=merged["entry.mjs"].split("\n").find(x=>x.startsWith("const [page,csp,ownerPage,ownerCsp,records,resumeOnly]="));
    assert(packed,"integrated entry has no archive array");
    const used=JSON.parse(packed.slice(packed.indexOf("=")+1,-1))[4].filter(r=>r.archive);
    const rollback=await manifest("rollback",previous,used,true);
    assert(forward["publication.mjs"]&&merged["integrated-entry.mjs"]&&rollback["integrated-entry.mjs"]);
    assert.equal(merged["publication.mjs"],forward["publication.mjs"]);
    const productionOptions=(modules)=>({
      cf:false, compatibilityDate:"2026-07-30",modulesRoot:here,
      modules:Object.entries(modules).map(([name,contents])=>({type:"ESModule",path:join(here,name),contents})),
      bindings,
      ratelimits:{API_LIMIT:{simple:{limit:800,period:60},namespace_id:"972179101"},
        START_LIMIT:{simple:{limit:500,period:60},namespace_id:"972179102"}},
      d1Databases:{DB:"fixture-cutover-owner"},d1Persist:join(root,"d1"),
      r2Buckets:{BANK:"fixture-cutover-content"},r2Persist:join(root,"r2"),
    });
    instance=new Miniflare(productionOptions(forward));
    let db=await instance.getD1Database("DB");
    const bucket=await instance.getR2Bucket("BANK");
    for(const name of (await readdir(join(here,"migrations"))).filter(n=>n.endsWith(".sql")).sort()){
      const sql=await readFile(join(here,"migrations",name),"utf8");
      await db.batch(sql.split(/;(?!\s*END;)/).map(x=>x.trim()).filter(required).map(s=>db.prepare(s)));
    }
    const actualCatalog=JSON.parse(bank);
    const fullCatalog=process.env.DENKEN_V25_CUTOVER_ALL_COURSES==="yes";
    const extraObjects=fullCatalog?await Promise.all([
      ...new Set(current.filter(r=>!r.archive).flatMap(r=>r.keys.map(k=>actualCatalog.members[k].binding.object))),
    ].map(async k=>[k,await file("catalog-objects/"+k+".json")])):[];
    for(const [sha,blob] of [[pin,bank],[dictionary,await file("runtime-law-math.gz")],...extraObjects,
      ...await Promise.all(retained.map(async r=>[r.archive,await file("frozen-live/"+r.archive+".gz")])),
      ...await Promise.all(archived.map(async r=>[r.archive,await file("owner/"+r.archive+".gz")]))]){
      // No keys/content shown in assertion failures.
      assert(digest(blob)===sha,"owner object digest mismatch");
      await bucket.put("cbt/v1/"+sha,blob);
    }
    const defaultToken=await sessionToken(key);
    async function fetchLocal(path,body,{mode=formal,token=defaultToken,code, status=200}={}){
      const method=body===undefined?"GET":"POST";
      const cookies=token? "__Host-cbt_private="+token+(code?"; __Host-cbt_session="+code:""):"";
      const response=await instance.dispatchFetch(origin+path,{method,headers:{...mode,
        ...(cookies?{Cookie:cookies}:{}),...(method==="POST"?{Origin:origin,"Content-Type":"application/json"}:{})},
        body:method==="POST"?JSON.stringify(body):undefined});
      assert.equal(response.status,status,path);
      return response;
    }
    async function courses(records,mode=formal){
      const r=await fetchLocal("/api/courses",undefined,{mode});
      const list=(await r.json()).courses;
      assert.equal(list.length,records.length);
      return new Map(records.filter(x=>x.archive).map(x=>[identify(x),list.find(c=>c.label===x.title)?.courseIndex]));
    }
    const pre=await courses(current,{});
    for(const row of original)assert(pre.get(identify(row))===row.index,"old offer index changed");
    await instance.setOptions(productionOptions(merged));
    db=await instance.getD1Database("DB");
    const formalShell=await fetchLocal("/");
    assert(/<main[^>]*\bdata-cbt-formal-modes\b/.test(await formalShell.text()));
    assert(formalShell.headers.get("Content-Security-Policy").includes("script-src 'sha256-"));
    const post=await courses(current);
    assert([...post.entries()].every(([coord,i])=>pre.get(coord)===i),"v2 offers differ");
    const nonce=randomUUID();
    const special=archived.find(r=>r.subject==="law"&&r.numbers.length-r.choices.length>2&&retained.some(x=>identify(x)===identify(r)));
    const screened=(await (await fetchLocal("/api/plans",{index:post.get(identify(special)),request:randomUUID()})).json()).planId;
    const newer=await (await fetchLocal("/api/start",{planId:screened,request:nonce})).json();
    assert(newer.id&&!newer.review&&newer.view.questions.length===special.numbers.length);
    await fetchLocal("/api/session",{id:newer.id},{token:null,status:404});
    await fetchLocal("/api/session",{id:newer.id},{code:randomBytes(32).toString("hex"),status:404});
    const none=await (await fetchLocal("/api/instant",{mode:"B",variant:"original-mock-v1",subject:"law",request:randomUUID()})).json();
    assert.equal(none.stage,"hold","integrated bundle must default to no new v2.5 supply");
    const newPlan=(await db.prepare("SELECT plan FROM attempts WHERE id=?").bind(newer.id).first()).plan;
    assert(JSON.parse(newPlan).archive===special.archive,"active paper was not pinned");

    // Create synthetic pre-existing attempts pinned to the 27 original
    // releases. Deliberately do not copy learner data into the test.
    const who=digest(history), now=Math.floor(Date.now()/1000);
    const oldAttempts=[];
    for(const row of retained){
      const ids=row.numbers.map(n=>[row.subject,row.year,row.term,n].join(":"));
      const entries=ids.map((source,i)=>{
        const id="past:"+source;
        const p=row.partCounts?.[i]??(Number(row.numbers[i])>(row.subject==="law"?10:14)?2:1);
        return {binding:{meta:{id,family:id,topic:"過去問",secondary:[],revision:1},slot:row.numbers[i]},
          id,family:id,source,order:Array.from({length:p},()=>["1","2","3","4","5"])};
      });
      const keys=entries.map(x=>x.id);
      const plan=JSON.stringify({authorization:"owner-personal",catalog:pin,archive:row.archive,entries,
        choices:row.choices,keys,edition:{mode:"A",keys,choices:row.choices,
          rules:{subject:row.subject,revision:1,sitting:identify(row)}},maximum:row.maximum,
        seconds:row.seconds,label:row.title,note:""});
      const planId=randomUUID(), id=randomUUID();
      await db.prepare("INSERT INTO plans (id,owner,nonce,course_index,created,frozen) VALUES(?,?,?,?,?,?)")
        .bind(planId,who,randomUUID(),row.index,now,plan).run();
      await db.prepare("INSERT INTO attempts (id,owner,nonce,intent,plan,label,started,deadline,plan_id) VALUES(?,?,?,?,?,?,?,?,?)")
        .bind(id,who,randomUUID(),"{}",plan,row.title,now,now+row.seconds,planId).run();
      await db.batch(entries.map((entry,position)=>db.prepare(
        "INSERT INTO question_exposures (owner,attempt,position,member,family,source,prior_member,prior_family,prior_source,exposed) VALUES(?,?,?,?,?,?,0,0,0,?)"
      ).bind(who,id,position,entry.id,entry.family,entry.source,now)));
      oldAttempts.push({id,row});
    }
    const gradeEmpty=async(id,row)=>{
      const saved=await (await fetchLocal("/api/session",{id})).json();
      assert(saved.view.questions.every((q,i)=>q.number===row.numbers[i]),"historic positions changed");
      assert(!saved.review && saved.view.maximum===row.maximum,"historic unsent score changed");
      const selected=row.choices.length?row.numbers[row.choices[0]]:null;
      const done=await (await fetchLocal("/api/submit",{id,selected,answers:{},flags:[],write_version:saved.write_version})).json();
      assert.equal(done.result.score,0);
      assert(Object.values(done.review).every(p=>p.answerOnly),"legacy private review contract changed");
    };
    // Distinguish a wrong choice mapping from a clean reconnect. Create two
    // nonzero, partially answered disposable attempts before compatible rollback:
    // an affected old index and a new revision, never a real learner history.
    const affected=new Set(shifted.map(identify));
    const oldWitness=oldAttempts.find(x=>x.row.numbers.length-x.row.choices.length>2&&affected.has(identify(x.row)));
    assert(oldWitness,"missing affected historic witness");
    const pinPartial=async(id,row,folder)=>{
      const before=await (await fetchLocal("/api/session",{id})).json();
      const raw=await file(folder+"/"+row.archive+".gz");
      assert.equal(digest(raw),row.archive);
      const rows=JSON.parse(gunzipSync(raw));
      const selected=row.choices.length?row.numbers[row.choices[0]]:null;
      const candidates=before.view.questions.map((q,i)=>({q,i})).filter(({q})=>!q.optional);
      assert(candidates.length>2);
      const [good,bad]=candidates.slice(0,2).map(({q,i})=>{
        const part=q.parts[0], source=rows[i].parts[0];
        assert.equal(q.number,row.numbers[i]);
        assert.equal(part.points,source.points);
        assert.deepEqual(part.choices.map(c=>c.text),source.choices.map(c=>c.text));
        return {slot:part.slot,key:Number(source.correct),points:part.points};
      });
      for(const item of [good,bad])assert(Number.isInteger(item.key)&&item.key>=1&&item.key<=5);
      const answers={[good.slot]:String(good.key),[bad.slot]:String(bad.key%5+1)};
      await fetchLocal("/api/save",{id,selected,answers,flags:[],write_version:before.write_version});
      const afterSave=await (await fetchLocal("/api/session",{id})).json();
      assert.deepEqual(afterSave.answers,answers);
      assert.deepEqual(afterSave.view,before.view);
      return {id,selected,answers,view:before.view,good,bad};
    };
    const witnessOld=await pinPartial(oldWitness.id,oldWitness.row,"frozen-live");
    const witnessNew=await pinPartial(newer.id,special,"owner");
    for(const {id,row} of oldAttempts)if(id!==oldWitness.id)await gradeEmpty(id,row);
    if(fullCatalog||process.env.DENKEN_V25_CUTOVER_ALL_ARCHIVES==="yes"){
      let learner;
      const inspected=fullCatalog?current:archived;
      for(const [i,row] of inspected.entries()){
        if(i%16===0)learner=randomBytes(32).toString("hex");
        const scope={code:learner};
        const plan=await (await fetchLocal("/api/plans",{index:row.archive?post.get(identify(row)):row.index,request:randomUUID()},scope)).json();
        const started=await (await fetchLocal("/api/start",{planId:plan.planId,request:randomUUID()},scope)).json();
        const frozen=JSON.parse((await db.prepare("SELECT plan FROM attempts WHERE id=?").bind(started.id).first()).plan);
        const source=row.archive ? JSON.parse(gunzipSync(await file("owner/"+row.archive+".gz"))) :
          await Promise.all(frozen.objects.map(k=>json("catalog-objects/"+k+".json")));
        assert(started.id&&!started.review&&started.view.questions.length===source.length);
        if(row.archive)assert(started.view.questions.every((q,j)=>q.number===row.numbers[j]),"active paper positions changed");
        const pos=source.findIndex((_,j)=>!frozen.choices.includes(j));
        const part=source[pos].parts[0];
        const selected=frozen.choices.length?started.view.questions[frozen.choices[0]].number:null;
        const answers={[`${pos+1}.1`]:String(part.correct)};
        const submitted=await (await fetchLocal("/api/submit",{id:started.id,selected,answers,
          flags:[],write_version:started.write_version},scope)).json();
        assert.equal(submitted.result.score,part.points);
        const completed=await (await fetchLocal("/api/session",{id:started.id},scope)).json();
        assert.equal(completed.result.score,part.points);
        assert(Object.values(completed.review).every(p=>p.answerOnly),"answer-only review unavailable");
      }
      console.info(fullCatalog?
        "Full isolated start → partial answer → submit → review: 105 sittings (101 archives + 4 fixed catalog courses).":
        "Full isolated start → partial answer → submit → review: 101 archive-backed sittings; 4 fixed catalog sittings listed only.");
    }
    await instance.setOptions(productionOptions(rollback));
    const rollbackOffer=await courses(previous);
    for(const r of original)assert(rollbackOffer.get(identify(r))===r.index,"rollback index changed");
    for(const e of [witnessOld,witnessNew]){
      const resumed=await (await fetchLocal("/api/session",{id:e.id})).json();
      assert.deepEqual(resumed.view,e.view);
      assert.deepEqual(resumed.answers,e.answers);
      assert.equal(resumed.selected,e.selected);
      assert(!resumed.result);
      const done=await (await fetchLocal("/api/submit",{id:e.id,selected:e.selected,answers:resumed.answers,
        flags:[],write_version:resumed.write_version})).json();
      assert.equal(done.result.score,e.good.points);
      assert.equal(done.review[e.good.slot].correct,e.good.key);
      assert.equal(done.review[e.bad.slot].correct,e.bad.key);
      assert(done.review[e.good.slot].answerOnly && done.review[e.bad.slot].answerOnly);
      const reopened=await (await fetchLocal("/api/session",{id:e.id})).json();
      assert.equal(reopened.result.score,e.good.points);
      assert.deepEqual(reopened.answers,e.answers);
      assert.deepEqual(reopened.review,done.review);
    }
    for(const {id,row} of oldAttempts){
      const resumed=await (await fetchLocal("/api/session",{id})).json();
      assert(resumed.view.questions.every((q,i)=>q.number===row.numbers[i]),"rollback historic positions changed");
      if(id!==oldWitness.id)assert.equal(resumed.result.score,0);
    }
    console.info("Nonzero historic and new saved choice, score and review survive compatible rollback (2/2).");
  }finally{
    if(instance)await instance.dispose();
    await rm(root,{recursive:true,force:true});
  }
});
