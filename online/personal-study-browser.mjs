// Local, private Miniflare only: no deployment, production keys, network, screenshots or answers in output.
// Run from online/ with project Python, Playwright and Chromium installed. See --help.
import {readFile,writeFile} from "node:fs/promises";
import {execFileSync} from "node:child_process";
import {createHash,randomBytes} from "node:crypto";
import {fileURLToPath} from "node:url";
import {privateRuntime} from "./personal-test-runtime.mjs";
import {canonicalBytes} from "./contracts.mjs";

const cfg = process.env, synthetic = process.argv.includes("--synthetic");
const reinforce=process.argv.includes("--reinforce");
const sha = text=>createHash("sha256").update(text).digest("hex");
const check = (ok,id)=>{ if(!ok)throw Error(id); };
const help = "node personal-study-browser.mjs [--synthetic | --reinforce] | real: SETS_FILE, SETS_PIN, BANK_FILE, BANK_PIN. Optional: PYTHON, PLAYWRIGHT_MODULE, CHROMIUM, REPORT, WIDTHS, SUBJECTS.";
const shell = ()=>JSON.parse(execFileSync(cfg.PYTHON||"python3",["-c",
  "from denken3.personal_web import _page; import json; page,policy=_page(public_online=True); print(json.dumps(dict(page=page.decode(),policy=policy)))"],
  {cwd:fileURLToPath(new URL("../",import.meta.url)),encoding:"utf8",stdio:["ignore","pipe","pipe"]}));
async function registration(){
  if(!synthetic){
    const {registerStudy}=await import("./personal-study.mjs");
    for(const kind of ["SETS","BANK"])check(cfg[kind+"_FILE"]&&/^[a-f0-9]{64}$/.test(cfg[kind+"_PIN"]||""),"missing_pins");
    return registerStudy({sets:JSON.parse(await readFile(cfg.SETS_FILE,"utf8")),setsPin:cfg.SETS_PIN,
      bank:JSON.parse(await readFile(cfg.BANK_FILE,"utf8")),bankPin:cfg.BANK_PIN});
  }
  // Explicitly different fixture-only run, never mixed with personal admissions.
  const {fixtureSet}=await import("./c-retake-fixture.mjs");
  const {basePin,readEvidence}=await import("./c-package-fixture.mjs");
  const {cAddendum}=await import("./c-package.mjs");
  const batch=await cAddendum(basePin,[await fixtureSet(0,"alpha")],readEvidence);
  batch.objects.set(basePin,canonicalBytes({schema:2,personal:{purpose:"denken3-owner-only-v1",revision:1},
    members:{},courses:[],pools:[],enemies:[],retained:[]}));
  return {objects:batch.objects,pin:basePin,cPin:batch.pin};
}

// Measure the actual rendered viewport. Locally scrollable equation/table boxes
// are counted separately; do not conceal overflow of the page or exam pane.
function dimensions(){
  const all=sel=>Array.from(document.querySelectorAll(sel)).filter(x=>x.getBoundingClientRect().width);
  const cards=all("select, dialog[open], .workspace-scroll, article, fieldset, .choice, .review-details");
  const formulas=all("article math"),figures=all("article svg"), parts=all("article fieldset");
  const targets=all("button:not(:disabled),select,label.choice:not(.disabled)");
  const labels=all("article svg text");
  let outside=0,smallestSvgLabel=null;
  for(const t of labels){
    const svg=t.ownerSVGElement;
    const a=t.getBoundingClientRect(),b=(getComputedStyle(svg).overflow==="visible"?svg.parentElement:svg).getBoundingClientRect();
    if(a.left<b.left-1||a.right>b.right+1||a.top<b.top-1||a.bottom>b.bottom+1) outside++;
    smallestSvgLabel=Math.min(smallestSvgLabel??Infinity,a.height);
  }
  return {
    inlineExpressions:all("article p,.choice-body,.reason-list li").filter(x=>/[√÷×＝²³≈]|\d\s*=|\d\s*\//.test(x.textContent)).length,
    width:innerWidth,excess:Math.max(0,document.documentElement.scrollWidth-innerWidth,...cards.map(x=>x.scrollWidth-x.clientWidth)),
    figures:figures.length,math:formulas.length,mathScroll:formulas.filter(x=>x.parentNode.scrollWidth>x.parentNode.clientWidth+1).length,
    missing:all(".review-formula-error").length+figures.concat(formulas).filter(x=>!x.getBoundingClientRect().height).length,
    outside,smallestSvgLabel,targets:targets.length,minTap:targets.length?Math.min(...targets.map(x=>x.getBoundingClientRect().height)):null,
    bodyFont:parts.length?parseFloat(getComputedStyle(parts[0]).fontSize):null,
    choices:all("label.choice").length,parts:parts.length,reviews:all(".review-details[open]").length,
    scroll:all(".workspace-scroll").some(x=>x.scrollHeight>x.clientHeight)
  };
}
async function probe(browser,setup,width,subject,log){
  const app=await privateRuntime(setup);
  const ctx=await browser.newContext({viewport:{width,height:820},hasTouch:true,isMobile:true,serviceWorkers:"block"});
  const {errors,states,requests}=log;
  const last={};let phase="boot";
  const stage=name=>{phase=name;log.phase=name;};
  const api=async (path,body,status=200,options)=>{
    const res=await app.request("/api/"+path,body,options);
    check(res.status===status,"api_"+res.status);
    return res;
  };
  await ctx.route("**/*",async route=>{
    try{
      const req=route.request(),url=new URL(req.url());
      if(url.origin!==app.origin){errors.push("external");await route.abort();return;}
      const headers=new Headers(await req.allHeaders());
      for(const h of ["host","connection","content-length","accept-encoding"])headers.delete(h);
      const res=await app.instance.dispatchFetch(url.href,{method:req.method(),headers,redirect:"manual",body:req.postDataBuffer()??undefined});
      const body=Buffer.from(await res.arrayBuffer());

      const rh=Object.fromEntries(res.headers);
      for(const k of ["content-encoding","content-length","connection","transfer-encoding"])delete rh[k];
      // Playwright only routes the first request in a redirect chain. Verify
      // the genuine 303 here, let Chromium apply Set-Cookie, and explicitly
      // open its same-origin target through the isolated route.
      if(url.pathname==="/private-login"&&req.method()==="POST"){
        check(res.status===303&&new URL(rh.location,app.origin).href===app.origin+"/"&&rh["set-cookie"],"login_redirect");
        delete rh.location;
        await route.fulfill({status:200,headers:{...rh,"content-type":"text/html"},body:"<title>Redirect</title>"});
        return;
      }
      if(url.pathname.startsWith("/api/")){
        const key=url.pathname.slice(5);
        if(!/^[a-z-]+$/.test(key))throw Error("unexpected_api");
        requests[key]=(requests[key]||0)+1;
        if(!res.ok)errors.push("api_"+key+"_"+res.status);
        else {
          const raw=body.toString();
          if(["instant","courses","start","save"].includes(key)&&/"(correct|rationales|lines|sourceSha|units|set_id|variants)"\s*:/.test(raw))errors.push("key_leak");
          if(["courses","instant"].includes(key)&&/"(items|stem|choices)"\s*:/.test(raw))errors.push("content_leak");
          if(["start","instant","courses","submit","analysis","session","mistakes"].includes(key))
            last[key]={body:JSON.parse(raw),input:req.postDataJSON()};
        }
      }
      await route.fulfill({status:res.status,headers:rh,body});
    }catch{errors.push("bridge_"+phase);await route.abort().catch(()=>{});}
  });
  const p=await ctx.newPage();p.setDefaultTimeout(7000);
  p.on("pageerror",()=>errors.push("script_"+phase));
  const go=path=>p.goto(app.origin+path);
  const button=(name,parent=p)=>parent.getByRole("button",{name,exact:true});
  const tap=(name,parent)=>button(name,parent).tap();
  const heading=name=>p.getByRole("heading",{name,exact:true});
  const dlg=p.getByRole("dialog"),head=p.locator("#question-heading");
  const capture=async name=>{
    stage(name);
    const m=await p.evaluate(dimensions);
    states.push({name,...m});
    check(m.width===width&&m.excess<=1&&!m.missing,"viewport");
    return m;
  };
  const panel=p.locator("section").filter({has:heading("C 年度別の改変模試")});
  const select=async()=>{
    await go("/mock");await panel.waitFor();
    await panel.getByLabel("科目",{exact:true}).selectOption(subject);
    const catalog=last.courses.body.instant.find(x=>x.subject===subject);
    check(catalog.C&&catalog.cSittings.length===1,"sitting_inventory");
    await panel.getByLabel("年度・試験回",{exact:true}).selectOption("sitting:"+catalog.cSittings[0].sitting);
    const versions=panel.getByLabel("改変セット",{exact:true});
    check((await versions.inputValue())===""&&(await versions.locator("option").count())===2,"set_inventory");
    return versions;
  };
  try{
    stage("login");await api("courses",undefined,404,{cookie:""});
    await go("/");await p.locator("#private").waitFor();
    await capture("login");await p.locator("#private").fill(app.loginPin);await tap("PINでログイン");
    await p.waitForURL("**/private-login");await go("/");
    await p.getByText("次の学習",{exact:true}).waitFor();
    check((await ctx.cookies()).some(c=>c.name==="__Host-cbt_private"&&c.secure&&c.httpOnly&&c.sameSite==="Strict"),"owner_cookie");
    await capture("authenticated");
    if(reinforce){
      check(!synthetic&&setup.counts?.F>0,"real_material_required");
      const {exerciseWeakness}=await import("./personal-f-browser.mjs");
      await exerciseWeakness({p,log,subject,api,go,tap,button,panel,select,dlg,head,heading,
        capture,last,stage,check,db:app.db});
      check(!states.some(s=>s.outside)&&!errors.length,"browser_errors");
      stage("done");log.status="PASS";return;
    }
    await select();await capture("selection");await tap("改変模試を準備する",panel);
    await dlg.waitFor();await capture("confirmation");
    const plan=last.instant;
    if(subject==="law"){
      check(plan.body.subject==="law"&&plan.body.seconds===65*60&&
        (await dlg.innerText()).includes("法令基準日：原典 2023-04-01 / 改変 2026-04-01"),"law_cutoffs");
      log.law={dualDates:true,seconds:plan.body.seconds,references:0};
    }
    check((await (await api("instant",plan.input)).json()).planId===plan.body.planId,"plan_nonce");
    await tap("開始する",dlg);await head.waitFor();
    const started=last.start.body,{id,view:{questions}}=started;
    if(subject==="law"){
      check(questions.length===13&&questions.every(q=>!q.optional)&&
        JSON.stringify(questions.map(q=>q.parts.map(x=>x.points)))===
        JSON.stringify([...Array(10).fill([6]),[6,7],[6,7],[7,7]]),"law_frame");
      log.law.mandatory=questions.length;
    }
    const second={cookie:"__Host-cbt_private="+app.sessionToken+"; __Host-cbt_session="+randomBytes(32).toString("hex")};
    check((await (await api("start",last.start.input)).json()).id===id,"start_nonce");
    await api("session",{id},404,second);await api("session",{id},404,{cookie:""});
    check(!(await (await api("history",undefined,200,second)).json()).history.length,"other_history");
    if(!synthetic){
      const other=await (await api("courses",undefined,200,second)).json();
      check(!other.instant?.some(e=>e.cEditions?.length||e.bankTopics?.length||e.bankF),"other_catalog");
    }
    await capture("started");
    const timer=await p.locator("#remaining").innerText();
    await p.locator("label.choice").first().tap();await tap("見直し");
    await p.waitForFunction(val=>document.querySelector("#remaining")?.textContent!==val&&document.querySelector("#save-status")?.textContent==="保存済",timer);
    stage("reload");await p.reload();await head.waitFor();
    check(await p.locator("input:checked").count()===1&&await button("見直し").getAttribute("aria-pressed")==="true","reload_saved");
    await capture("reloaded");
    await tap("メニュー");await tap("保存して中断",dlg);await tap("保存して一覧へ",dlg);
    await head.waitFor({state:"detached"});
    await go("/history");await button("再開").waitFor();await capture("interrupted");await tap("再開");
    await head.waitFor();check(await p.locator("input:checked").count()===1,"resume_saved");
    await capture("resumed");
    let zoomed=false;
    if(questions.some(q=>q.optional)){
      await tap("メニュー");await tap("終了確認へ",dlg);await button("選択Bへ移動",dlg).waitFor();
      check(await button("提出して採点",dlg).count()===0,"blocked_optional");
      await p.keyboard.press("Escape");await dlg.waitFor({state:"hidden"});
    }
    const selected=questions.find(q=>q.optional)?.number??null;
    for(const [i,q] of questions.entries()){
      if(i)await tap("次へ");
      const m=await capture("exam_"+i);
      check(m.parts===q.parts.length&&m.choices===m.parts*5&&!m.reviews,"exam_render");
      if(m.figures&&!zoomed){
        const zoom=p.locator("article .media-frame button").first();
        if(await zoom.count()){
          await zoom.tap();await dlg.waitFor();await tap("拡大",dlg);await tap("原寸",dlg);
          await tap("全体",dlg);await tap("閉じる",dlg);await dlg.waitFor({state:"hidden"});
          await p.locator("article svg").first().waitFor();zoomed=true;
        }
      }
      if(q.optional&&q.number===selected)await tap("このB問題を選ぶ");
      if(i>1&&(!q.optional||q.number===selected))
        for(const [j,part] of q.parts.entries())
          await p.locator("fieldset").nth(j).locator("label.choice").nth((i+j)%5).tap();
    }
    log.zoomed=zoomed;
    stage("submit");await tap("メニュー");await tap("終了確認へ",dlg);
    await tap("提出して採点",dlg);await heading("採点結果").waitFor();
    const {review,result}=last.submit.body,{answers}=last.submit.input;
    let possible=0,score=0,blank=0,wrong=0,graded=0;
    for(const q of questions)for(const part of q.parts){
      const note=review[part.slot];
      if(q.optional&&q.number!==selected){check(!note?.chosen,"optional_ungraded");continue;}
      const answer=answers[part.slot];
      check(note&&String(note.chosen||"")===String(answer||"")&&note.lines.length>0,"answer_saved");
      possible+=part.points;graded++;
      if(!answer)blank++;
      else if(String(answer)===String(note.correct))score+=part.points;else wrong++;
    }
    check(graded&&blank===1&&wrong&&possible===100&&result.maximum===possible&&result.score===score,"grade");
    log.grading={graded,optional:!!selected,scoreMatch:true,maximum:possible,blank,wrongRecorded:!!wrong};
    await capture("graded");await tap("問題別に復習");await head.waitFor();
    await tap("復習一覧");await p.locator(".jump-grid button").first().tap();
    await p.locator("#review-position").filter({hasText:"問 1 /"}).waitFor();
    for(const [i,q] of questions.entries()){
      if(i)await tap("次へ");
      const m=await capture("review_"+i);
      if(!q.optional||q.number===selected)check(m.reviews===q.parts.length,"explanation");
      if(subject==="law"){
        const days=await p.locator(".review-details[open] .review-reference-day").allTextContents();
        const bases=await p.locator(".review-details[open] .review-law-basis").allTextContents();
        check(days.length===q.parts.length&&days.every(d=>d==="この教材の基準日：2026-04-01")&&
          bases.length===days.length&&bases.every(b=>b.trim().length>0),"law_reference");
        log.law.references+=days.length;
      }
      if(m.reviews&&m.scroll){
        const target=p.locator(".review-details[open]").last();
        await target.evaluate(e=>e.scrollIntoView({block:"end"}));
        check(await target.evaluate(e=>e.getBoundingClientRect().bottom<=innerHeight+1),"scroll");
      }
    }
    if(subject==="law")check(graded===16&&log.law.references===16,"law_coverage");
    stage("history");await tap("受験一覧・履歴へ");await head.waitFor({state:"detached"});
    await go("/history");await button("結果を表示").waitFor();
    await p.getByLabel("誤答の科目",{exact:true}).selectOption(subject);
    await p.getByLabel("誤答の形式",{exact:true}).selectOption("C");
    await p.getByLabel("対象",{exact:true}).selectOption("wrong");
    await tap("誤答を絞り込む");await button("該当問題を復習").first().waitFor();
    await capture("mistakes");await button("該当問題を復習").first().tap();await p.locator("details[open]").first().waitFor();
    await capture("revisit");
    await go("/analysis?subject="+subject+"&mode=C");await heading("得点推移").waitFor();
    await heading("主分野別").waitFor();await heading("要求技能別").waitFor();
    const a=last.analysis.body;
    check(a.trend.length===1&&a.totals.attempts===1&&a.totals.gradedParts===graded&&a.totals.earnedPoints===score&&a.elapsedSeconds>0&&a.skills.length&&a.topics.length,"analytics");
    log.analysis={topics:a.topics.length,skills:a.skills.length,elapsedPositive:true,trend:true};
    await capture("analysis");
    const versions=await select();
    await tap("改変模試を準備する",panel);
    await panel.getByRole("status").filter({hasText:"未出題の改変セットはありません"}).waitFor();
    check(last.instant.body.reasonCode==="no_new_c_set","stock_exhausted");
    await capture("exhausted");
    await versions.selectOption({index:1});await tap("改変模試を準備する",panel);await dlg.waitFor();
    check(last.instant.body.stage==="ready","explicit_retake");await capture("retake");
    stage("recovery");
    const {code}=await (await api("recovery-code",{})).json();
    const recovered=await api("recover",{code},200,second);
    const cookie="__Host-cbt_private="+app.sessionToken+"; "+recovered.headers.get("set-cookie").split(";")[0];
    const history=await (await api("history",undefined,200,{cookie})).json();
    const saved=await (await api("session",{id},200,{cookie})).json();
    check(history.history.length===1&&saved.id===id&&saved.result.score===score,"recovery");
    if(!synthetic&&setup.counts.E){
      // One genuine approved item per supplied topic, no programmed answer keys.
      log.drills=0;
      const topics=last.courses.body.instant.find(x=>x.subject===subject)?.bankTopics||[];
      for(const [n,topic] of topics.entries()){
        stage("drill_"+n);
        await go("/practice?"+new URLSearchParams({subject,topic}));
        const choice=p.getByLabel("科目と分野",{exact:true});
        await choice.waitFor();
        check(await choice.locator("option").count()===1,"topic_filter");
        await tap("承認済みの大問を選ぶ",choice.locator("xpath=ancestor::section[1]"));
        await dlg.waitFor();
        check(last.instant.input.mode==="E"&&last.instant.input.topic===topic,"practice_target");
        await tap("開始する",dlg);await head.waitFor();
        const m=await capture("drill_"+n);
        check(m.parts===1&&m.choices===5&&last.start.body.view.questions.length===1,"drill_render");
        await p.locator("label.choice").first().tap();
        await tap("メニュー");await tap("終了確認へ",dlg);await tap("提出して採点",dlg);
        await heading("採点結果").waitFor();await tap("問題別に復習");
        await p.locator("details[open]").first().waitFor();
        const review=await capture("drill_review_"+n);
        check(review.reviews===1&&await p.locator(".reason-list li").count()===5,"drill_review");
        log.drills++;
      }
    }
    if(subject==="law"){
      check(!log.drills,"unexpected_law_drill");
      await go("/practice?subject=law");
      await p.getByText("指定の科目で弱点補強に利用できる承認済みバンクの大問はありません。",{exact:true}).waitFor();
      await capture("law_bank_absent");
    }
    check(!states.some(s=>s.outside),"diagram_bounds");
    check(!errors.length,"browser_errors");
    stage("done");log.status="PASS";
  }finally{await ctx.close();await app.close();}
}

async function run(){
  const {chromium}=await import(cfg.PLAYWRIGHT_MODULE||"playwright");
  const setup={...await registration(),...shell()};
  const report={browser:null,registration:setup.counts,setsPin:cfg.SETS_PIN,bankPin:cfg.BANK_PIN,synthetic,reinforce,androidDevice:false,production:false,shellSha256:sha(setup.page),runs:[]};
  const browser=await chromium.launch({executablePath:cfg.CHROMIUM||undefined,args:["--disable-dev-shm-usage","--disable-gpu","--disable-background-networking"]});
  report.browser=browser.version();
  const output=async()=>{if(cfg.REPORT)await writeFile(cfg.REPORT,JSON.stringify(report,null,2)+"\n",{mode:0o600});};
  try{
    for(const width of (cfg.WIDTHS||"320,390,412").split(",").map(Number)){
      for(const subject of (cfg.SUBJECTS||(synthetic?"theory":"theory,power")).split(",")){
        const since=performance.now();
        const log={width,subject,status:"FAIL",states:[],requests:{},errors:[]};
        report.runs.push(log);
        try{await probe(browser,setup,width,subject,log);}
        catch(e){
          // Never dump Playwright diagnostics (may contain actual material, URLs and cookies).
          log.reason=e.name==="TimeoutError"?"timeout":/^[a-z_]+\d*$/.test(e.message)?e.message:"exception";
          log.line=e.stack.match(/personal-(?:study|f)-browser\.mjs:(\d+)/)?.[1];process.exitCode=1;
        }
        log.milliseconds=Math.round(performance.now()-since);
        console.log(JSON.stringify({synthetic,width,subject,status:log.status,stage:log.phase,reason:log.reason,line:log.line,errors:log.errors}));
        await output();
      }
    }
  }finally{await browser.close();}
}
if(process.argv.includes("--help"))console.log(help);
else run().catch(e=>{console.error("Private mobile probe failed before completion:",e.name,e.stack.match(/personal-study-browser\.mjs:(\d+)/)?.[1]||"setup");process.exitCode=1;});
