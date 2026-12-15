// Companion to personal-study-browser.mjs --reinforce. These are C25 stock
// expectations, not production code. No real user, remote session, grader
// override, answer key read before grading, enrollment or D1 fixture writes.
import {randomUUID} from "node:crypto";

export async function exerciseWeakness({p,log,subject,api,go,tap,button,panel,select,dlg,head,heading,
  capture,last,stage,check,db}){
  check(["theory","power"].includes(subject),"unsupported_fixture_subject");
  const theory=subject==="theory";
  const f=p.locator("#bank-reinforce");
  const size=f.getByLabel("バンクの希望大問数",{exact:true});
  const prepare=()=>tap("承認済みの大問を選ぶ",f);
  const end=async()=>{await tap("メニュー");await tap("終了確認へ",dlg);};
  const grade=async()=>{await tap("提出して採点",dlg);await heading("採点結果").waitFor();};
  const navigate=async()=>{
    await p.getByRole("link",{name:"F 弱点補強を自動編成",exact:true}).tap();
    await size.waitFor();
    const u=new URL(p.url());
    check(u.hash==="#bank-reinforce"&&u.searchParams.get("subject")===subject,"weakness_link");
    check(await f.getByLabel("弱点を調べる科目",{exact:true}).locator("option").count()===1,"subject_filter");
    check(!await p.getByText("弱点補強に使える問題は未登録です。",{exact:true}).count(),"conflicting_supply");
  };
  stage("no_law_bank");
  await go("/practice?subject=law");
  await p.getByText("指定の科目で弱点補強に利用できる承認済みバンクの大問はありません。",{exact:true}).waitFor();
  check(!await size.count()&&!last.courses.body.instant.some(x=>x.subject==="law"&&x.bankF),"law_bank");
  await capture("law_bank_absent");
  await go("/practice?subject="+subject);
  await size.waitFor();
  await prepare();
  await f.getByRole("status").filter({hasText:"採点が必要"}).waitFor();
  check(last.instant.body.reasonCode==="insufficient_data"&&!last.instant.body.planId,"threshold");
  await capture("before_weakness");
  const cTrials=3;
  log.completedC=0;
  for(let i=0;i<cTrials;i++){
    stage("C_"+i);
    const versions=await select();
    if(i)await versions.selectOption({index:1});
    await tap("改変模試を準備する",panel);
    await dlg.waitFor();
    check(last.instant.body.mode==="C"&&last.instant.body.subject===subject,"C_target");
    await tap("開始する",dlg);await head.waitFor();
    await capture("C_start_"+i);
    // Intentional nonresponses on a disposable account, preserving the real B
    // selection rule and the server's native scoring / weakness thresholds.
    await end();
    if(theory){
      await tap("選択Bへ移動",dlg);
      await tap("このB問題を選ぶ");
      await end();
    }
    await grade();
    const state=last.submit.body;
    check(state.result.score===0&&state.result.unanswered===20&&state.result.maximum===100,"C_score");
    log.completedC++;
    await capture("C_grade_"+i);
    await tap("成績分析へ");await heading("得点推移").waitFor();
    check(last.analysis.body.subject===subject&&last.analysis.body.trend.length===i+1,"C_analysis");
    if(!i)check(!last.analysis.body.weaknesses.some(w=>w.state==="weak"),"premature_weakness");
  }
  const evidence=last.analysis.body;
  const targets=evidence.weaknesses.filter(w=>w.state==="weak");
  check(evidence.weaknessComplete&&targets.length&&targets.every(w=>w.attempts>=2&&w.gradedParts>=10),"weak_threshold");
  log.weakness={derivedFromC:true,complete:true,minimumsMet:true,eligible:targets.length};
  await capture("C_analysis");
  await navigate();
  const sizes=await size.locator("option").evaluateAll(opts=>opts.map(o=>({size:+o.value,disabled:o.disabled,short:o.textContent.includes("在庫不足")})));
  check(sizes.map(x=>x.size).join(",")==="1,3,4,5"&&sizes.every(x=>x.disabled===x.short&&x.disabled===(x.size>(theory?3:1))),"size_controls");
  check((await f.innerText()).includes(theory?"4・5大問のセットは在庫不足":"1大問のみ"),"stock_notice");
  await capture("supply");
  // Disabled options are not clickable. Verify their refusal independently
  // against the same authenticated local API, with no silent count change.
  const disabled=sizes.filter(x=>x.disabled).map(x=>x.size);
  for(const count of disabled){
    const denied=await (await api("instant",{subject,mode:"F",variant:"bank-practice",request:randomUUID(),count})).json();
    check(denied.reasonCode==="supply_insufficient"&&!denied.planId,"size_refusal");
  }
  log.supply={sizes,apiShortage:disabled,lawBank:false};
  log.practice=[];
  const ids=new Set(),elapsed=[],fieldTotal=()=>log.practice.reduce((n,r)=>n+r.count,0);
  let wrong=0;
  for(const count of theory?[3,1]:[1]){
    if(log.practice.length)await navigate();
    await size.selectOption(String(count));await prepare();await dlg.waitFor();
    const {input,body:plan}=last.instant;
    check(input.subject===subject&&input.mode==="F"&&(input.count??1)===count&&plan.stage==="ready"&&
      plan.count===count&&plan.generated===0&&targets.some(w=>w.topic===plan.topic),"F_topic");
    await capture("F_confirm_"+count);
    const since=performance.now();
    await tap("開始する",dlg);await head.waitFor();
    const tapToQuestionMs=Math.round(performance.now()-since);
    const start=last.start.body,{id,view:{questions}}=start;
    ids.add(id);
    check(!start.review&&!start.result&&questions.length===count,"F_start");
    const positions=new Set(questions.map(q=>q.number));
    check(positions.size===count,"F_repeated_position");
    const m=await capture("F_start_"+count);check(m.choices===5&&m.parts===1,"F_render");
    if(m.figures){
      await p.locator("article .media-frame button").first().tap();
      await dlg.waitFor();await tap("拡大",dlg);await tap("原寸",dlg);await tap("全体",dlg);await tap("閉じる",dlg);
      await dlg.waitFor({state:"hidden"});log.zoomed=true;
    }
    stage("F_save_"+count);
    const timer=await p.locator("#remaining").textContent();
    await p.locator("label.choice").first().tap();await tap("見直し");
    await p.waitForFunction(t=>document.querySelector("#save-status")?.textContent==="保存済"&&
      document.querySelector("#remaining")?.textContent!==t,timer,{polling:100,timeout:12000});
    await p.reload();await head.waitFor();
    check(last.session.body.id===id&&!last.session.body.review&&await p.locator("input:checked").count()===1&&
      await button("見直し").getAttribute("aria-pressed")==="true","F_reload");
    await capture("F_reload_"+count);
    await tap("メニュー");await tap("保存して中断",dlg);await tap("保存して一覧へ",dlg);
    await head.waitFor({state:"detached"});
    await go("/history");await button("再開").waitFor();await tap("再開");await head.waitFor();
    check(last.session.body.id===id&&await p.locator("input:checked").count()===1,"F_resume");
    await capture("F_resume_"+count);
    for(let i=1;i<count;i++){
      await tap("次へ");await p.locator("label.choice").nth(i%5).tap();
      check((await capture("F_next_"+i)).choices===5,"F_next");
    }
    // Give the real foreground sampler two clock ticks after resume, so a
    // one-question run is long enough to exercise activity persistence.
    stage("F_active_"+count);
    const timerText=p.locator("#remaining");
    for(let tick=0;tick<2;tick++){
      const value=await timerText.textContent();
      await p.waitForFunction(t=>document.querySelector("#remaining")?.textContent!==t,value,
        {polling:100,timeout:12000});
    }
    await end();await grade();
    const {body:{result,review},input:{answers}}=last.submit;
    let score=0,maximum=0;
    for(const q of questions){
      const part=q.parts[0],r=review[part.slot];
      check(q.parts.length===1&&r.lines.length&&r.rationales.length===5&&answers[part.slot]===r.chosen,"F_key");
      maximum+=part.points;
      if(r.chosen===String(r.correct))score+=part.points;else wrong++;
    }
    check(!result.unanswered&&result.score===score&&result.maximum===maximum,"F_grade");
    await capture("F_grade_"+count);await tap("問題別に復習");await head.waitFor();
    if(count>1){
      await tap("復習一覧");await p.locator(".jump-grid button").first().tap();
      await p.locator("#review-position").filter({hasText:"問 1 /"}).waitFor();
    }
    for(let i=0;i<count;i++){
      if(i)await tap("次へ");
      const m=await capture("F_review_"+count+"_"+i);
      check(m.reviews===1&&await p.locator(".reason-list li").count()===5,"F_explanation");
      const details=p.locator(".review-details[open]").first();
      await details.evaluate(e=>e.scrollIntoView({block:"end"}));
      check(await details.evaluate(e=>e.getBoundingClientRect().bottom<=innerHeight+1),"F_review_scroll");
    }
    // Count distinct ancestry only in this local Run. Re-use across sets is
    // allowed and disclosed, not the same as repeating a question in a set.
    const seen=await db.prepare(`SELECT count(*) AS total,count(DISTINCT e.member) AS members,
        count(DISTINCT e.family) AS families,
        count(DISTINCT json_extract(a.plan,'$.entries['||(e.position-1)||'].binding.meta.origin.item')) AS origins,
        sum(e.prior_member) AS repeats FROM attempts a JOIN question_exposures e ON a.id=e.attempt
        WHERE a.id=? AND a.result IS NOT NULL`).bind(id).first();
    check(seen.total===count&&seen.members===count&&seen.origins===count&&seen.families===count&&seen.repeats===0,
      "F_origin_counts");
    log.practice.push({count,gradeMatched:true,saveReloadResume:true,explanations:count,positionDistinct:true,
      distinctOrigins:seen.origins,startedPreviously:seen.repeats,tapToQuestionMs});
    await tap("受験一覧・履歴へ");await head.waitFor({state:"detached"});
    await go("/analysis?subject="+subject+"&mode=F");await heading("要求技能別").waitFor();await heading("主分野別").waitFor();
    const a=last.analysis.body;
    check(a.weaknesses.some(w=>w.state==="weak"&&w.topic===plan.topic),"F_weakness");
    check(a.trend.length===ids.size&&a.totals.gradedParts===fieldTotal()&&a.skills.length>0&&a.topics.length>0&&
      a.elapsedSeconds>0&&a.trend.every(t=>t.mode==="F"&&!t.benchmarkEligible),"F_analysis");
    elapsed.push(a.elapsedSeconds);
    log.activitySeconds=a.activitySeconds;
    check(a.activitySeconds>0&&a.activityAttempts===ids.size,"F_activity");
    await capture("F_analysis_"+count);
  }
  log.analysis={weaknessRetained:true,elapsedSeconds:elapsed.at(-1),gradedFields:fieldTotal(),skills:true,topics:true};
  if(wrong){
    await go("/history");
    await p.getByLabel("誤答の科目",{exact:true}).selectOption(subject);
    await p.getByLabel("誤答の形式",{exact:true}).selectOption("F");
    await p.getByLabel("対象",{exact:true}).selectOption("wrong");
    const response=p.waitForResponse(r=>r.url().includes("/api/mistakes?")&&r.url().includes("mode=F"));
    await tap("誤答を絞り込む");await response;
    await button("該当問題を復習").first().waitFor();
    check(last.mistakes.body.rows.length===wrong&&last.mistakes.body.rows.every(r=>ids.has(r.id)&&r.status==="wrong"),"F_mistake_rows");
    await capture("F_mistakes");
    await button("該当問題を復習").first().tap();
    await p.locator(".review-details[open] .review-summary[data-correct=false]").first().waitFor();
    check(ids.has(last.session.body.id),"wrong_target");
    await capture("F_revisit");
    log.revisitedWrong=true;
  }else log.revisitedWrong=false;
  // Mounted only after the real flow, in a disposable DOM using the shell's
  // own review renderer. Synthetic content is never registered or submitted.
  if(wrong)await tap("受験一覧・履歴へ");
  else await go("/history");
  await heading("横断誤答復習").waitFor();
  stage("synthetic_formula");
  const test=await p.evaluate(()=>{
    const frame=document.createElement("article");frame.className="practice-question";
    const shell=document.querySelector("#app");shell.replaceChildren(frame);
    const z="<mfrac><mrow><mn>3</mn><mo>+</mo><mi>j</mi><mn>4</mn></mrow><msqrt><mn>25</mn></msqrt></mfrac>";
    const markup=x=>'<math xmlns="http://www.w3.org/1998/Math/MathML"><mrow>'+x+"</mrow></math>";
    reviewMath(markup(z),frame,0);
    reviewMath(markup(Array(10).fill(z).join("<mo>+</mo>")),frame,1);
    const boxes=[...frame.querySelectorAll("figure.review-formula")];
    const all=[...frame.querySelectorAll("mfrac")];
    const tiny=boxes[0],wide=boxes[1];
    const fractions=all.every(m=>m.firstElementChild.getBoundingClientRect().bottom<=m.lastElementChild.getBoundingClientRect().top+1);
    wide.scrollLeft=wide.scrollWidth;
    return {fractions,rendered:all.length,outerExcess:Math.max(0,document.documentElement.scrollWidth-innerWidth),
      smallFits:tiny.scrollWidth<=tiny.clientWidth+1,localScroll:wide.scrollWidth>wide.clientWidth&&wide.scrollLeft>0,
      labels:boxes.every(b=>b.tabIndex===0&&b.hasAttribute("aria-label"))};
  });
  log.syntheticMath=test;
  check(test.fractions&&test.rendered===11&&test.outerExcess<=1&&test.smallFits&&test.localScroll&&test.labels,"synthetic_math");
}
