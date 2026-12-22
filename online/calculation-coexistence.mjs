// Offline helpers for owner-natural-v26-browser. No private inputs.
import assert from "node:assert/strict";
import {gzipSync} from "node:zlib";
import {createHash,randomUUID} from "node:crypto";
import {execFileSync} from "node:child_process";
import {join} from "node:path";
import {readFile,writeFile} from "node:fs/promises";
import {fixtureInputs} from "./calculation-owner-fixture.mjs";
import {practicePrefix,ownerNaturalMockReleases,makeOwnerNaturalPlan} from "./owner-natural.mjs";
import {components,canonicalBytes} from "./contracts.mjs";
const hash=b=>createHash("sha256").update(b).digest("hex");

// Four key-based legacy catalogue entries coexist with the 101 archives.
// Their bodies are not needed to check the inventory. Start an archive below.
export function addLegacyCourses(owner){
  for(let i=0;i<4;i++){
    const rules=structuredClone(owner.courses[i%2].rules);
    rules.year=1980+i;
    const count=rules.slots.length,keys=rules.slots.map((_,j)=>hash(i+"/"+j));
    for(const key of keys)owner.members[key]={state:"owner-personal",scope:"official-written-educational",
      versions:Object.fromEntries(components.map(c=>[c,hash(c+key)])),binding:{meta:{origin:{kind:"source"}}}};
    owner.courses.push({mode:"A",keys,rules,count,listed:count+count-14,graded:20,maximum:100,
      seconds:5400,optional:i%2?0:2,choices:i%2?[]:[16,17]});
  }
}

export async function prepare(owner,catalog,dir,manifest){
  const {ownerBytes,source,review}=await fixtureInputs(owner,true);
  const paths=["owner","source","review","pack"].map(x=>join(dir,x));
  await Promise.all([ownerBytes,source,canonicalBytes(review)].map((b,i)=>writeFile(paths[i],b)));
  execFileSync(process.execPath,[new URL("./calculation-owner-build.mjs",import.meta.url).pathname,"build",...paths],{stdio:"pipe"});
  const base=paths[3],pin=hash(await readFile(join(base,"practice.json")));
  paths[3]=join(dir,"extended");
  const extra=join(dir,"extra");
  execFileSync(process.env.PYTHON||"python",["-m","tools.calculation_extension",extra],{stdio:"pipe"});
  await writeFile(paths[2],canonicalBytes({...review,sourceSha256:hash(await readFile(extra)),baseSha256:pin}));
  paths[1]=extra;
  execFileSync(process.execPath,[new URL("./calculation-owner-build.mjs",import.meta.url).pathname,
    "append",...paths,base,pin],{stdio:"pipe"});
  const raw=await readFile(join(paths[3],"practice.json"));
  const objects=new Map();
  for(const {key} of JSON.parse(raw).sets){
    objects.set(practicePrefix+key,await readFile(join(paths[3],practicePrefix,key)));
  }
  const correct=new Map(JSON.parse(raw).sets.map(({key},i)=>
    [i+1,JSON.parse(objects.get(practicePrefix+key)).rows.map(r=>r.row.parts[0].correct-1)]));
  const example=JSON.parse(objects.values().next().value).rows[0].row;
  const past=Array.from({length:101},(_,i)=>{
    const subject=["theory","power","law"][i%3],year=2025-Math.floor(i/3);
    const count=i<45?14:13;
    const rows=Array.from({length:count},(_,j)=>({...example,stem:"合成 "+i+"-"+j,number:String(j+1),
      parts:example.parts.map(({explanation2way,...p})=>({...p,choices:p.choices.map((c,k)=>({...c,id:String(k+1)}))}))}));
    const bytes=gzipSync(canonicalBytes(rows)),archive=hash(bytes);
    objects.set("cbt/v1/"+archive,bytes);
    return {catalog,archive,index:10000+i,kind:"past",title:"合成過去問"+i,subject,year,term:"上期",
      count,listed:count,graded:count,numbers:rows.map(q=>q.number),partCounts:rows.map(()=>1),
      seconds:subject==="law"?3900:5400,maximum:5*count,optional:0,choices:[]};
  });
  for(const [index,c] of owner.courses.entries()){
    if(c.mode==="A")past.push({catalog,index,kind:"past",title:"合成旧形式"+index,subject:c.rules.profile.subject,
      year:c.rules.year,keys:c.keys,hold:false,status:"approved",slots:{"1.1":{correct:1,fallback:"official"}}});
  }
  await writeFile(manifest,JSON.stringify(past));
  return {objects,correct,args:["--practice-pack",paths[3],"--practice-sha256",hash(raw)]};
}

export async function legacyResume(mf,owner,catalog,legacy,cookie,post){
  const release=ownerNaturalMockReleases(owner,catalog,JSON.stringify(legacy.envelope)).theory;
  const plan=await makeOwnerNaturalPlan({release,subject:"theory",rules:owner.courses[0].rules,form:1,
    load:async key=>JSON.parse(Buffer.from(legacy.objects.get("cbt/route1-owner/v1/"+key)))});
  const db=await mf.getD1Database("DB"),now=Math.floor(Date.now()/1000),id=randomUUID();
  await db.prepare("INSERT INTO attempts(id,owner,nonce,intent,plan,label,started,deadline) VALUES(?,?,?,?,?,?,?,?)")
    .bind(id,hash(cookie.split("=")[1]),randomUUID(),"{}",JSON.stringify(plan),plan.label,now,now+5400).run();
  // Unsubmitted does not mean discardable: this is a frozen route-1 mock, not a past paper.
  const refused=await post("discard",{id,write_version:0,confirm:true});
  assert.equal(refused.status,409);
  const response=await post("session",{id});
  assert.equal(response.status,200);
  assert.equal((await response.json()).view.questions.length,18);
  const retired=await post("instant",{mode:"D",subject:"theory",variant:"original-mock-v1",form:1,request:randomUUID()});
  assert.equal((await retired.json()).stage,"hold");
  const selector={mode:"E",variant:"owner-calculation-v1",subject:"theory",form:1};
  for(const change of [{subject:"law"},{form:0},{mode:"D"},{key:"0".repeat(64)}]){
    const rejected=await post("instant",{...selector,...change,request:randomUUID()});
    assert(!rejected.ok);
  }
}

export async function exercise({page,picker,tap,seen,stock,errors,design,correct,stage}){
  assert.equal(stock.courses.length,105);
  assert.equal(stock.courses.reduce((n,c)=>n+c.count,0),1428);
  assert.equal(stock.ownerPracticeSets.length,9);
  assert.equal(stock.ownerNaturalForms.length,3);
  const dlg=page.getByRole("dialog");
  for(const [kind,items] of [["past",[stock.courses.find(c=>c.label==="合成過去問0")]],["original",stock.ownerNaturalForms],["topic",stock.ownerPracticeSets]]){
    for(const item of items){
      stage(kind+"_"+item.subject);
      await page.evaluate(()=>history.replaceState(null,"","/"));
      await page.reload();
      await picker.locator('[data-subject="'+item.subject+'"]').tap();
      await picker.locator('[data-kind="'+kind+'"]').tap();
      if(kind==="past")await picker.locator("details.past-partial-section summary").tap();
      assert(await design());
      await tap(item.label+" 開始",picker);
      await tap("開始する",dlg);
      await page.locator("#question-heading").waitFor();
      assert.equal(seen.start.view.questions.length,item.count);
      if(kind!=="past"){
        assert.equal(seen.instant.stage,"ready");
        assert.equal(seen.start.view.maximum,item.maximum);
      }
      if(kind==="past")continue;
      stage("grade_"+item.subject);
      const art=page.locator("article.practice-question");
      const questions=seen.start.view.questions;
      for(const [i,q] of questions.entries()){
        if(i)await tap("次へ");
        assert.equal(await art.locator("[data-explanation-2way]").count(),0);
        if(q.optional&&i===17)continue;
        if(q.optional)await tap("このB問題を選ぶ",art);
        for(let j=0;j<q.parts.length;j++){
          const index=kind==="topic"?correct.get(item.form)[i]:0;
          await art.locator("fieldset").nth(j).locator("label.choice").nth(index).tap();
        }
      }
      await tap("メニュー");
      await tap("終了確認へ",dlg);
      await tap("提出して採点",dlg);
      await page.getByRole("heading",{name:"採点結果",exact:true}).waitFor();
      assert.equal(seen.submit.result.score,item.maximum);
      await tap("問題別に復習");
      await tap("復習一覧");
      await page.locator(".jump-grid button").first().tap();
      for(let i=0;i<(kind==="topic"?5:1);i++){
        if(i)await tap("次へ");
        const panel=art.locator("[data-explanation-2way]"),tabs=panel.getByRole("tab");
        const expected=seen.submit.review[seen.start.view.questions[i].parts[0].slot].explanation2way;
        const text=panel.getByRole("tabpanel");
        assert((await text.innerText()).includes(expected.fast.look));
        await tabs.nth(1).tap();
        assert((await text.innerText()).includes(expected.detailed.intuition));
        assert.equal(await tabs.nth(1).getAttribute("aria-selected"),"true");
        assert(await tabs.evaluateAll(nodes=>nodes.length===2&&nodes.every(b=>b.getBoundingClientRect().height>=44)));
        assert(await design());
      }
    }
  }
  assert.equal(errors.length,0);
}
