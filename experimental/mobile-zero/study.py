"""Recompose the learning-side views. Do not fork transport, timers or snapshots."""

def transform(body: str) -> str:
    def region(start, end, new):
        nonlocal body
        i=body.index(start)
        j=body.index(end,i+len(start))
        body=body[:i]+new.strip()+'\n\n'+body[j:]
    def once(old,new):
        nonlocal body
        if body.count(old)!=1:
            raise ValueError(f"Unexpected study hook: {old[:54]} ({body.count(old)})")
        body=body.replace(old,new)

    region("function fixedCourses(", "function historyPanel(", r"""
function zStroke(parent, path, kind = "z-icon") {
  const icon = document.createElementNS("http://www.w3.org/2000/svg","svg");
  for (const [name,value] of Object.entries({viewBox:"0 0 24 24","aria-hidden":"true",
    class:kind,width:24,height:24,stroke:"currentColor","stroke-width":"1.7",
    "stroke-linejoin":"round","stroke-linecap":"round",fill:"none"})) icon.setAttribute(name,value);
  const mark = document.createElementNS(icon.namespaceURI,"path");
  mark.setAttribute("d",path);
  icon.append(mark);
  parent.append(icon);
}

// A copper winding, drawn procedurally. Decorative only: never part of a question.
function zWinding(parent) {
  const ns = "http://www.w3.org/2000/svg";
  const drawing = document.createElementNS(ns,"svg");
  drawing.setAttribute("class","z-engraving");
  drawing.setAttribute("viewBox","0 0 160 154");
  drawing.setAttribute("aria-hidden","true");
  parent.append(drawing);
  function draw(tag,attrs) {
    const shape=document.createElementNS(ns,tag);
    for(const [key,value] of Object.entries(attrs)) shape.setAttribute(key,value);
    drawing.append(shape);
  }
  draw("circle",{cx:80,cy:77,r:64,fill:"var(--tint)"});
  draw("circle",{cx:80,cy:77,r:71,fill:"none",stroke:"var(--signal)","stroke-width":.8,"stroke-dasharray":"1 5"});
  for (let i=0;i<44;i++) {
    draw("ellipse",{cx:80,cy:35,rx:14,ry:29,fill:"none",stroke:"var(--signal)","stroke-width":1.22,
      transform:"rotate("+(i*360/44)+" 80 77) rotate(39 80 35)"});
  }
  draw("circle",{cx:80,cy:77,r:3.5,fill:"var(--signal)"});
}

function zSubject(course) {
  return (study && studySubjects.get(course.subject)) || course.label.match(/^(理論|電力|法規)/)?.[1] || "演習";
}

function zFeature(index) {
  const course = courseList[index];
  const subject = zSubject(course);
  const heading = element("section",undefined,app);
  heading.className = "z-issue";
  const lead = element("div",undefined,heading);
  lead.className = "z-lead";
  zWinding(lead);
  const paper = course.label.match(/(?:令和|平成|昭和)[元0-9０-９]+年度(?:上期|下期)?/);
  const detail = course.label.replace(/^(?:理論|電力|法規)[ ·・:]*/u,"");
  element("p",paper ? "筆記過去問" : "模擬試験",lead).className = "z-eyebrow";
  element("h2",subject,lead).className = "z-course-title";
  element("p",paper ? paper[0] : detail,lead).className = "z-edition";
  if (Number.isFinite(course.count) && Number.isFinite(course.seconds) && Number.isFinite(course.maximum)) {
    const strip = element("div",undefined,heading);
    strip.className = "z-facts";
    const minutes = Math.floor(course.seconds/60);
    const timeUnit = course.seconds%60 ? "分"+course.seconds%60+"秒" : "分";
    for (const [value,unit] of [[minutes,timeUnit],[course.count,"大問"],[course.maximum,"点満点"]]) {
      const part = element("span",undefined,strip);
      element("strong",String(value),part);
      part.append(unit);
    }
  }
  const action = button(heading,"模試を始める",()=>startConfirmation(index),true);
  action.classList.add("z-launch");
  action.setAttribute("aria-label","模試を始める　" + course.label + " 開始");
  zStroke(action,"M4 12h16m-7-7 7 7-7 7");

}

function fixedCourses(primaryOnHome = false) {
  if (primaryOnHome) {
    const first = courseList.findIndex(c=>c.available!==false);
    if (first!==-1) zFeature(first);
    return;
  }
  const shelf = element("section",undefined,app);
  shelf.className = "z-shelf";
  element("h2",study ? "模試を選ぶ" : "受験コース",shelf);
  if (!courseList.length) {
    studyNote(shelf,"現在、開始できる固定模試はありません。");
    return;
  }
  const subjectNames = [...new Set(courseList.map(zSubject))];
  if (study && subjectTab===null) {
    try {subjectTab=sessionStorage.getItem("denken3.cbt-fixed-subject");} catch { /* session storage unavailable */ }
  }
  if (!subjectNames.includes(subjectTab)) subjectTab=subjectNames[0];
  const tabs = element("div",undefined,shelf);
  tabs.className="filter-row";
  tabs.setAttribute("role","group");
  tabs.setAttribute("aria-label","科目");
  const options=new Map();
  const list=element("ul",undefined,shelf);
  list.className="course-list";
  function selectSubject() {
    for(const [label,pick] of options) pick.setAttribute("aria-pressed",subjectTab===label);
    list.replaceChildren();
    courseList.forEach((course,index)=>{
      if(zSubject(course)!==subjectTab)return;
      const row=element("li",undefined,list);
      row.className="course-row";
      const detail=element("div",undefined,row);
      element("h3",course.label,detail);
      element("p",courseFacts(course),detail).className="course-facts";
      const mode=study ? studyFormat(course) : courseMode(course.label,course.versioned);
      if (mode || course.note) {
        const info=element("details",undefined,detail);
        element("summary","教材情報",info);
        if (mode) studyNote(info,mode);
        if (course.note) studyNote(info,course.note);
      }
      if(study && course.available===false) element("span","保留・開始不可",row);
      else button(row,"開始",()=>startConfirmation(index),true).setAttribute("aria-label",course.label+" 開始");
    });
  }
  for (const label of subjectNames) {
    options.set(label,button(tabs,label,()=>{
      subjectTab=label;
      if(study) {
        try {sessionStorage.setItem("denken3.cbt-fixed-subject",label);} catch { /* still usable */ }
      }
      selectSubject();
    }));
  }
  tabs.hidden=subjectNames.length<2;
  selectSubject();
}
""")
    region("function historyRows(", "async function home(", r"""
function historyRows(parent, rows, title) {
  const journal=element("section",undefined,parent);
  journal.className="z-journal";
  element("h2",title,journal).tabIndex=-1;
  if(!rows.length) {
    studyNote(journal,"受験履歴はまだありません。");
    if(study)studyLink(journal,"模試を選ぶ","/mock");
    return;
  }
  for(const item of rows) {
    const entry=element("article",undefined,journal);
    entry.className="z-record";
    const info=element("div",undefined,entry);
    const stamp=new Date(item.started*1000);
    const time=element("time",stamp.toLocaleString("ja-JP",{year:"numeric",month:"numeric",day:"numeric",hour:"2-digit",minute:"2-digit"}),info);
    if(Number.isFinite(stamp.valueOf()))time.dateTime=stamp.toISOString();
    element("h3",item.label,info);
    const controls=element("aside",undefined,entry);
    controls.className="z-record-action";
    if(item.result)element("strong",item.result.score+" / "+item.result.maximum+"点",controls);
    else studyNote(info,"中断中・時間は進みます"+(item.maximum ? " · "+item.maximum+"点満点" : ""));
    const state=item.retention?.state;
    if(study && item.result) {
      const status=state==="removed" ? "復習完了・教材削除済み" : state==="retiring" ? "復習完了・削除処理中" :
        item.available===false ? "復習不可（配信停止）" : state==="pinned" ? "教材を保持中" : "復習可";
      studyNote(info,studyFormat(item)+" · "+status);
    }
    if (state==="retiring") button(info,"削除処理を再試行",async () => {
      try {await api("material-life",{id:item.id,action:"finish",revision:item.retention.revision}); await home();}
      catch {showMessage("削除完了を確認できません。履歴は保持されています。");}
    });
    if(item.available===false)element("span",item.result ? state ? "成績保持" : "旧版の得点記録" : "再開不可",controls);
    else button(controls,item.result ? "結果を表示" : "再開",()=>open(item.id,false),!item.result);
  }
}
""")
    region("function studyModeMenu(", "function renderStudy(", r"""
function studyModeMenu(data, guest, mockAvailable) {
  const ways=element("nav",undefined,app);
  ways.className="z-ways";
  ways.setAttribute("aria-label","学習メニュー");
  element("h2","学習メニュー",ways);
  const bank=guest ? [] : (data.instant??[]);
  const drills=data.topicDrills.some(pool=>pool.candidateCount>0);
  const topics=bank.some(p=>p.bankTopics?.length);
  const reinforce=bank.some(p=>p.bankF);
  function way(label,path,symbol) {
    const link=studyLink(ways,undefined,path);
    link.className="z-way";
    zStroke(link,symbol);
    element("span",label,link);
    zStroke(link,"M9 6l6 6-6 6","z-chevron");
  }
  const hasPaper=mockAvailable("C") || courseList.some(c=>c.available!==false);
  const supply=!data.hold;
  if(supply && hasPaper)
    way("模試を選ぶ","/mock"+(data.instant?.some(p=>p.C)?"#annual":""),"M5 3H18V18H5ZM8 7H15M8 11H13M8 21H21V6");
  if(supply && mockAvailable("D"))way(studyModeName("D"),"/mock#original","M4 4H20V20H4ZM8 8H16M8 12H16M8 16H12");
  if(supply && (topics || drills))way(studyModeName("E"),"/practice#topics","M3 3H10V10H3ZM14 3H21V10H14ZM3 14H10V21H3ZM14 14H21V21H14Z");
  if(supply && (reinforce || (data.completionStudy && drills)))
    way(studyModeName("F"),"/practice"+(reinforce?"#bank-reinforce":"#reinforce"),"M3 13H8L11 5L14 19L17 10L19 13H22");
  way("履歴から復習する","/history","M4 10A8 8 0 1 1 6 18M4 4V10H10M12 8V13L15 15");
  way("学習分析","/analysis","M4 20V13M12 20V4M20 20V9");
  if(data.history.some(item=>item.result))studyLink(ways,"弱点候補を確認","/analysis#weakness");
  if(supply && !hasPaper && !mockAvailable("D") && !drills && !topics && !reinforce)
    studyNote(ways,"現在、受験できる教材は登録されていません。");
}
""")
    # Display the complete supplied source at the decision point rather than repeating
    # long statements on the shelf. This view is used only by the isolated adapters.
    region('    element("p", "開始すると計時します。','    button(inner, "開始する",',r"""
    element("p","開始すると計時します。採点結果は提出または締切後に表示します。",inner);
    if(fixed?.note)studyNote(inner,fixed.note);
    """)
    once('for (const anchor of studyNav.querySelectorAll("a"))', 'for (const anchor of document.querySelectorAll("#study-nav a, a.z-insight"))')
    once('''      heading.textContent = anchor.textContent;
      element("span", "電験三種 CBT", heading).className = "study-brand";''',
         '''      heading.setAttribute("aria-label","回路帖 · " + anchor.textContent.trim());''')
    once('if (path === "/history") resumeRows(data.history);','if (path === "/mock" || path === "/history") resumeRows(data.history);')
    once('if (path === "/history" || path === "/") {','if (path === "/history") {')
    once('const guide = studyPanel("模試の選び方");', '''const guide = element("details",undefined,app);
      element("summary","教材の提供状況",guide);''')
    once('if (formalModes) app.append(app.querySelector(".study-availability"));','app.append(app.querySelector(".study-availability"));')


    # Keep read, transport, filters, weakness decisions and underlying values unchanged.
    region('function studyMetric(', 'function studyTrend(', r"""
function studyMetric(parent, title, m) {
  const entry=element("details",undefined,parent);
  entry.className="study-metric";
  const summary=element("summary",undefined,entry);
  const caption=element("span",title,summary);
  const measured=m.gradedParts && Number.isInteger(m.pointRatePermille);
  if(measured){
    element("span"," 得点率 ",caption).className="z-sr";
    element("strong",percent(m.pointRatePermille),summary);
    const bar=element("meter",undefined,summary);
    bar.className="z-bar";
    bar.max=1000;
    bar.value=m.pointRatePermille;
    bar.setAttribute("aria-hidden","true");
    studyNote(entry,"正答率 "+percent(m.accuracyPermille)+" · 得点率 "+percent(m.pointRatePermille));
  }else element("span","採点データなし",summary);
  studyNote(entry,m.attempts+"受験 · 採点"+m.gradedParts+"欄 · "+m.earnedPoints+" / "+m.maxPoints+"点 · 失点"+m.lostPoints+"点");
  studyNote(entry,"解答"+m.answeredParts+"欄（正解"+m.correctParts+"・誤答"+m.wrongParts+"）· 未回答"+m.unansweredParts+"欄 · 除外"+m.excludedParts+"欄 · 選択未確定の候補"+m.unselectedCandidateParts+"欄");
}
""")
    once('''  const holder = element("div", undefined, app);
  const status = element("p","採点記録を取得しています。",holder);''', '''  const holder = element("div", undefined, app);
  holder.className="z-report";
  const status = element("p","採点記録を取得しています。",holder);''')
    once('filters.classList.add("cbt-analysis-filters");','filters.className="z-tuning";')
    once('disclosure.open = !trend.length || !trend.some(r => Number.isFinite(r.score));','disclosure.open = false;')
    region('const summary = studyPanel("得点推移",holder);','const context = element("details",undefined,summary);',r"""
    const summary=element("section",undefined,holder);
    summary.className="z-summary";
    const latest=trend[0];
    element("h2","直近の得点",summary);
    const value=element("p",undefined,summary);
    value.className="z-score";
    element("strong",String(latest.score),value);
    element("span"," / "+latest.maximum+"点",value);
    studyNote(summary,studyFormat(latest)+" · 得点率 "+percent(latest.pointRatePermille));
    summary.append(viewScope);
    shortcuts.push(["集計条件へ",filters]);
    """)
    once('const empty = element("p","この条件に該当する採点済みデータはありません。");','''const empty=element("section");
    element("h2","学習の記録",empty);
    studyNote(empty,"この条件に該当する採点済みデータはありません。");
    if(catalog.history.some(item=>item.result))studyLink(empty,"条件をクリア","/analysis");
    studyLink(empty,"模試を選ぶ","/mock");''')
    once('filters.before(holder.querySelector(".cbt-jumps"));','''filters.before(holder.querySelector(".cbt-jumps"));
    filters.after(weak);''')
    once('studyMetric(metrics,"対象欄の合計（模試と演習を含む）",totals);','''studyNote(metrics,"各行の数値は得点率です。開くと正答率と内訳が分かります。");
    studyMetric(metrics,"対象欄の合計（模試と演習を含む）",totals);''')
    once('studyNote(weak, "選んだ科目の直近90日間を、','''const criteria=element("details",undefined,weak);
  element("summary","判定条件",criteria);
  studyNote(criteria, "選んだ科目の直近90日間を、''')
    once('studyNote(weak, "得点率60%未満、','studyNote(criteria, "得点率60%未満、')
    once('stroke:"#bacbd8"','stroke:"var(--rule)"')
    once('stroke:"#155598"','stroke:"var(--signal)"')
    once('fill:"#155598"','fill:"var(--signal)"')
    once('''const box = studyPanel("横断誤答復習");''','''const box = studyPanel("誤答・未回答を復習");''')
    region('studyNote(box,"採点済みの履歴から誤答・未回答を探せます。','const subject = studySelect(fields,"誤答の科目",',r"""
  const refine=element("details",undefined,box);
  const summary=element("summary","復習の条件",refine);
  studyNote(refine,"教材の利用停止後は成績が残り、当時の問題は開けません。");
  const fields=element("div",undefined,refine);
  fields.className="study-fields";
  """)
    once('button(box,"誤答を絞り込む",refresh);','''button(refine,"誤答を絞り込む",async()=>{
    refine.open=false;
    summary.focus();
    await refresh();
  },true);''')
    once('''    const terms = {subject:subject.value,mode:mode.value,days:days.value,status:kind.value,topic:topic.value};''','''    const terms = {subject:subject.value,mode:mode.value,days:days.value,status:kind.value,topic:topic.value};
    summary.textContent="復習の条件 · "+[subject,mode,days,kind,topic].filter(c=>c.value && c.value!=="all").map(c=>c.selectedOptions[0]?.textContent).join(" · ");''')
    return body
