"use strict";
// Included only in the CSP-hashed online shell. The Worker advertises these
// routes only for an isolated, versioned catalog, never the legacy bank.
const studyModes = new Map([
  ["A","年度別過去問"], ["B","過去問ランダム"], ["C","年度別改変"],
  ["D","オリジナル"], ["E","分野別演習"], ["F","弱点補強"],
]);
const studySubjects = new Map([["theory","理論"], ["power","電力"], ["law","法規"]]);

// Keep established storage/selection IDs inside the shell. Transport v2 and
// labels are mapped together; never reinterpret an unversioned history URL.
const formalStudy = new Map([
  ...(typeof formalModeRegistry==="undefined" ? [] : formalModeRegistry.map(([wire,id,title])=>[id,[wire,title]])),
  ["A",["legacy-original","年度別過去問（旧A・履歴のみ）"]],
  ["B",["legacy-random","過去問ランダム（旧B・履歴のみ）"]],
]);
const internalStudy = new Map([...formalStudy].map(([id,[wire]])=>[wire,id]));
const wireMode=id=>formalStudy.get(id)?.[0]??id;
const internalMode=id=>internalStudy.get(id)??id;
function studyModeName(id) {
  if (!formalModes) return studyModes.has(id) ? id+" "+studyModes.get(id) : "旧履歴・形式不明";
  const entry=formalStudy.get(id);
  if(!entry)return "旧履歴・形式不明";
  return (/^[A-D]$/.test(entry[0]) ? entry[0]+" " : "")+entry[1];
}
function formalRequest(route,payload) {
  if(payload && typeof payload.mode==="string") payload={...payload,mode:wireMode(payload.mode)};
  const cut=route.indexOf("?");
  if(cut>=0){
    const query=new URLSearchParams(route.slice(cut+1));
    if(query.has("mode"))query.set("mode",wireMode(query.get("mode")));
    route=route.slice(0,cut+1)+query;
  }
  return {route,payload};
}
function formalResponse(data) {
  if(!data||typeof data!=="object")return data;
  if(Array.isArray(data))return data.map(formalResponse);
  return Object.fromEntries(Object.entries(data).map(([key,value])=>{
    if(key==="mode" && typeof value==="string") return [key,internalMode(value)];
    if(key==="modes" && Array.isArray(value)) return [key,value.map(internalMode)];
    if(key==="instant" && Array.isArray(value)) return [key,value.map(offering=>Object.fromEntries(
      Object.entries(formalResponse(offering)).map(([field,val])=>[/^[A-D]$/.test(field)?internalMode(field):field,val])))];
    return [key,formalResponse(value)];
  }));
}
function studyAnalysisQuery() {
  const query=new URLSearchParams(location.search);
  if(formalModes && query.get("modeVersion")==="2" && query.has("mode"))
    query.set("mode",internalMode(query.get("mode")));
  query.delete("modeVersion");
  return query;
}

function studyFormat(item) {
  if (!studyModes.has(item.mode)) return "旧履歴・形式不明";
  if (formalModes && item.historicalMode==="legacy-mixed") return "旧D オリジナル・編成方式（既存履歴）";
  if (item.mode==="D" && item.label?.endsWith(" D 筆記試験再現型")) return formalModes ? "旧D 筆記試験再現型（既存履歴）" : "D 筆記試験再現型";
  const kind = ["E","F"].includes(item.mode) ? "部分演習" : item.format === "variable_mock" ? "可変模試" : "固定模試";
  return studyModeName(item.mode) + " · " + kind;
}

function studyPanel(title, parent = app) {
  const section = element("section", undefined, parent);
  section.className = "panel study-panel";
  element("h2", title, section);
  return section;
}

function studyLink(parent, label, href) {
  const anchor = element("a", label, parent);
  anchor.className = "study-link";
  anchor.href = href;
  return anchor;
}

function studySelect(parent, label, options, initial) {
  const wrap = element("label", label, parent);
  wrap.className = "cbt-study-select";
  const select = element("select", undefined, wrap);
  select.setAttribute("aria-label", label);
  for (const [value, text] of options) {
    const option = element("option", text, select);
    option.value = value;
    option.selected = value === initial;
  }
  return select;
}

function studyNote(parent, text) {
  element("p", text, parent).className = "secondary";
}

// Keep local jumps out of the session history. A hash change on the same
// page would make popstate reload the catalog and reset unsaved filters.
function studyJumps(parent, label, targets) {
  const nav = element("nav");
  nav.className = "cbt-jumps";
  nav.setAttribute("aria-label", label);
  for (const [name,section] of targets) {
    if (!section) continue;
    button(nav, name, () => {
      focusHeading(section.querySelector("h2"));
      section.scrollIntoView({block:"start"});
    });
  }
  if (nav.children.length) parent.prepend(nav);
}

function studyModeMenu(data, guest, mockAvailable) {
  const catalog = studyPanel("学習モード");
  catalog.classList.add("cbt-modes");
  const bank = guest ? [] : data.instant ?? [];
  const drills = data.topicDrills.some(pool => pool.candidateCount > 0);
  const instantA = data.instant?.some(p => p.C);
  const topics = bank.some(p=>p.bankTopics?.length);
  const reinforce = bank.some(p=>p.bankF);
  // These are links to selection or availability, never direct start buttons.
  for (const [id,path,fragment,offered] of [
    ["C","/mock",instantA ? "#annual" : "",mockAvailable("C")],
    ["D","/mock","#original",mockAvailable("D")],
    ["E","/practice","#topics",topics || drills],
    ["F","/practice",reinforce ? "#bank-reinforce" : "#reinforce",reinforce || (data.completionStudy && drills)],
  ]) {
    const label = studyModeName(id);
    const link = studyLink(catalog, undefined, path + (!data.hold && offered ? fragment : ""));
    link.classList.add("cbt-mode");
    link.setAttribute("aria-label", label);
    element("span",wireMode(id),link).className = "cbt-mode-id";
    element("span",formalStudy.get(id)[1],link).className = "cbt-mode-title";
    if (data.hold || !offered) {
      const status = element("span", data.hold ? "承認確認中" :
        id==="D" && !guest ? "準備中" : "未登録",link);
      status.className = "cbt-state";
      status.id = "supply-" + wireMode(id);
      link.setAttribute("aria-describedby", status.id);
    }
  }
  if (data.history.some(item=>item.result)) studyLink(catalog,"弱点候補を確認","/analysis#weakness");
}

function renderStudy(data) {
  const path = location.pathname;
  main.classList.add("study");
  for (const anchor of studyNav.querySelectorAll("a")) {
    if (anchor.pathname === path) {
      anchor.setAttribute("aria-current", "page");
      const heading = document.querySelector(".site-head h1");
      heading.textContent = anchor.textContent;
      element("span", "電験三種 CBT", heading).className = "study-brand";
      document.title = "電験三種 CBT · " + anchor.textContent;
    } else anchor.removeAttribute("aria-current");
  }
  const guest=document.documentElement.dataset.cbtChannel==="guest";
  document.querySelector(".site-head .notice").textContent = guest ? "登録・キー入力なし。履歴はこのブラウザーにひも付きます。" :
    data.personal ? "履歴は現在のセッションにひも付きます。" : "隔離検証用です。合成データを含み、本番用の教材ではありません。";

  if (data.hold) showMessage("教材の承認を確認できません（HOLD）。新規受験は停止中です。");
  // A mixed mock / empirical flag cannot announce formal B supply.
  const originalMocks = formalModes && !guest && !data.hold
    ? (data.instant??[]).filter(p=>p.D&&p.originalMock===true) : [];
  const mockAvailable = key => formalModes && key==="D" ? originalMocks.length>0 :
    !data.hold && (courseList.some(c=>c.mode===key && c.available!==false) ||
      data.variableMocks.some(p=>p.mode===key && p.candidateCount>0) ||
      data.instant?.some(p=>p[key] || (key==="D" && p.empirical)));
  if (path === "/analysis") return studyAnalysis(data);
  if (path === "/" || path === "/history") resumeRows(data.history);
  // Keep a resumable attempt first, then the available fixed paper, before
  // the broader catalogue. This only changes reading order, not eligibility.
  if (path === "/" && !data.hold && courseList.length) {
    fixedCourses(!data.history.some(s => !s.result && s.available !== false));
  }
  if (formalModes && path === "/") studyModeMenu(data,guest,mockAvailable);
  if (!data.hold && (path === "/" || path === "/mock" || path === "/practice") && data.ready?.length) {
    const box=studyPanel("生成済み・未受験");
    for(const p of data.ready){
      const line=element("div",undefined,box);line.className="course-row";
      const detail=element("div",undefined,line);
      element("p",p.label,detail);
      studyNote(detail,courseFacts(p));
      button(line,"開始する",()=>open({planId:p.planId},true),true);
    }
  }
  if (path === "/mock" || path === "/") {
    if (path === "/" && !formalModes) {
      const next = studyPanel("次の学習");
      if (!data.hold && !courseList.length && !data.variableMocks.length && !data.topicDrills.length && !data.instant?.some(p=>p.C||p.D||p.empirical||p.bankTopics?.length||p.bankF))
        element("p", "現在、受験できる教材は登録されていません。", next);
      else studyNote(next, "まとまった時間があれば模試、短時間なら分野を絞って演習できます。");
      const links = element("div", undefined, next);
      links.className = "actions";
      studyLink(links, "模試を選ぶ", "/mock");
      studyLink(links, "分野を選ぶ", "/practice");
      if (data.history.some(item => item.result)) studyLink(links, "弱点候補を確認", "/analysis#weakness");
    } else if (path === "/mock") {
      const guide = studyPanel("模試の選び方");
      guide.classList.add("study-availability");
      if (!formalModes) studyNote(guide, guest ? "公式過去問形式では、問題を公式PDFで開き、ここで解答・採点・復習できます。" :
        "年度別の改変模試や、公式過去問を組み合わせた模試から選べます。");
      const modes = element("ul",undefined,guide);
      modes.className = "cbt-availability";
      if (formalModes && !guest && !data.hold) {
        element("h3","B の科目別状況",guide);
        const statusBySubject = element("ul",undefined,guide);
        statusBySubject.className = "cbt-subjects";
        statusBySubject.setAttribute("aria-label","完全オリジナル模試の科目別提供状況");
        const offered = new Set(originalMocks.map(p=>p.subject));
        for (const [subject,label] of studySubjects)
          element("li",label+"："+(offered.has(subject)?"利用可":"教材は準備中"),statusBySubject);
      } else if (!formalModes && data.authoredSupply && !guest && !data.instant?.some(p=>p.D||p.empirical)) {
        studyNote(guide,"Dの新方式による教材は準備中です。開始済みの受験は履歴から開けます。");
      }
      if (formalModes && !data.hold && data.instant?.some(p=>p.C)) studyInstant(data,"C");
      if (originalMocks.length) studyInstant({...data,instant:originalMocks},"D");
      if (!formalModes && !data.hold && !guest && data.instant?.some(p=>p.empirical)) studyInstant(data,"D",true);
      if (!formalModes && !data.hold && data.instant?.some(p=>p.D)) studyInstant(data,"D");
      if (!formalModes && !data.hold && data.instant?.some(p=>p.C)) studyInstant(data,"C");
      for (const [code,label] of studyModes) {
        if (["E","F"].includes(code) || (formalModes&&["A","B"].includes(code))) continue;
        const status = mockAvailable(code) ? "利用可" : data.hold ? "承認確認中" : guest && (code==="C"||formalModes&&code==="D") ?
          "キーなしで利用できる教材は未登録" : code==="D" ? "新方式の教材は準備中" : "この入口では提供していません";
        const row = element("li", undefined, modes);
        element("span", studyModeName(code) + "：", row);
        element("span", status, row);
      }
    }
    if (!data.hold && (path !== "/" || !courseList.length) &&
        (courseList.length || (!formalModes && !guest))) fixedCourses();
    if (data.jobs && path === "/mock" && !data.hold) studyJobs(true);
    if (path === "/mock" && !data.hold) {
      for (const pool of data.variableMocks) studyPool(pool);
      // Keep the catalogue intact, but place descriptive status after actions.
      if (formalModes) app.append(app.querySelector(".study-availability"));
      if (!formalModes && !data.variableMocks.length)
        element("p", "可変編成できる模試は未登録です。", app);
    }
  }
  if (path === "/practice" && !data.hold) {
    if(data.authoredSupply)studyNote(app,data.authoredSupply.modes?.includes("E")?
      (formalModes?"C・Dの新しい作問教材は供給準備中です。開始済みの受験は履歴に残ります。":"E・Fの新しい作問教材は供給準備中です。開始済みの受験は履歴に残ります。"):
      "難易度未校正。出典が共通の改変問題を含む分野別練習です。");
    const query = new URLSearchParams(location.search);
    const topic = query.get("topic"), subject = query.get("subject");
    const target = data.topicDrills.find(p => (!subject || p.subject === subject) && p.topics.some(t => t.id === topic));
    const bank = guest ? [] : (data.instant||[]).filter(x=>x.bankTopics?.length || x.bankF);
    const bankTopic = bank.some(x=>(!subject||x.subject===subject)&&x.bankTopics?.includes(topic));
    if (topic && !target && !bankTopic)
      showMessage("指定分野の演習は未登録です。別の分野を選んでください。");
    if (!data.topicDrills.length && !bank.some(x=>x.bankTopics?.length)) {
      const empty = studyPanel(studyModeName("E"));
      studyNote(empty, "分野別演習の教材は未登録です。");
    }
    if (bank.length) {
      studyBank(bank, "E", subject, topic);
      studyBank(bank, "F", subject);
    }
    if (target) studyPool(target, topic);
    for (const pool of data.topicDrills) if (pool !== target) studyPool(pool);
    // Formal D may be available via the approved bank or a topic pool,
    // but neither authorizes the retired instant/F generation button.
    if (!formalModes && data.instant?.some(p=>p.F)) studyInstant(data,"F");
    if (data.completionStudy) {
      // An approved personal bank and the original-source pool are separate.
      // Do not contradict the available bank with an empty legacy panel.
      if (data.topicDrills.length || !bank.some(x=>x.bankF)) studyReinforce(data);
    }
    else if (!bank.some(x=>x.bankF)) studyNote(app, "分野を自分で選ぶ演習です。"+studyModeName("F")+"は利用できません。");
    if (formalModes && !data.topicDrills.length && !bank.length && (mockAvailable("C") || mockAvailable("D")))
      studyLink(app,"模試を選ぶ","/mock");
  }
  if (path === "/history" || path === "/") {
    historyPanel(data.history, data.before);
    if (guest && path === "/history" && !document.getElementById("study-access")) {
      const access = studyPanel("保存済みの学習を引き継ぐ");
      studyNote(access,"通常の学習にキーは不要です。以前に許可された教材や別端末の保存済み履歴を開く場合に限り、確認が必要です。");
      studyLink(access,"保存済み履歴・利用権限を確認する","/private-login");
    }
    if (path === "/history" && data.jobs) studyJobs(false);
    if (path === "/history" && data.completionStudy) {
      const mistakes = studyMistakes(data);
      if (data.history.some(item=>item.result)) studyJumps(app,"履歴内の移動",[["誤答・未回答を探す",mistakes]]);
    }
  }
  // The catalog loads asynchronously, after the browser's fragment lookup.
  if (formalModes && !data.hold && ["#annual","#original","#topics"].includes(location.hash))
    app.querySelector(location.hash)?.scrollIntoView({block:"start"});
}

function studyPool(pool, initialTopic = "all") {
  const drill = pool.mode === "E";
  const title = studyFormat({...pool, format:drill ? "topic_drill" : "variable_mock"});
  const section = studyPanel(title);
  if (formalModes && drill && pool.candidateCount && !document.getElementById("topics")) section.id = "topics";
  element("p", pool.label, section);
  if (!drill) element("p", courseFacts(pool), section).className = "summary-line";
  studyNote(section, "候補 " + pool.candidateCount + "大問 · 保留 " + pool.heldCount + "大問。出題数は履歴や重複で変わります。");
  if (!pool.candidateCount) {
    element("p", pool.heldCount ? "承認保留（HOLD）のため開始できません。" : "候補が不足しています。", section);
    return;
  }
  const fields = element("div", undefined, section);
  fields.className = "study-fields";
  studySelect(fields, "科目", [[pool.subject, studySubjects.get(pool.subject)]], pool.subject);
  let topic, size;
  if (drill) {
    topic = studySelect(fields, "主分野", [["all","全分野"], ...pool.topics.map(t => [t.id,t.label+"（候補"+t.count+"）"])], initialTopic);
    size = studySelect(fields, "希望大問数", Array.from({length:pool.maxQuestions}, (_,i) => [i+1, (i+1)+"大問"]), Math.min(4,pool.maxQuestions));
  }
  const policies = [["unseen","初見優先"],["random","ランダム（既見を含む）"]];
  if (!drill) policies.push(["unseen_strict","初見のみ"]);
  const policy = studySelect(fields, "出題方式", policies, "unseen");
  studyNote(section, drill
    ? "初見優先では既見や不明の問題で補いません。Bの小問はまとめて出題し、全欄を採点します。"
    : "初見優先では不足時に既見や不明の問題も使います。初見のみにすると不足時は開始できません。");
  studyNote(section, "初見の判定には、サイト内の問題・系列・原典の履歴だけを使います。");
  const details = element("details", undefined, section);
  element("summary", "編成番号を指定する場合", details);
  const wrapper = element("div", undefined, details);
  wrapper.className = "study-fields";
  const seed = element("input", undefined, element("label","編成番号（任意）", wrapper));
  seed.inputMode = "numeric";
  seed.placeholder = "0〜4294967295";
  studyNote(details, "履歴や教材が変わると、同じ番号でも異なる編成になります。");
  const status = element("p", undefined, section);
  status.setAttribute("role","status");
  status.className = "message";
  let request;
  button(section, "編成を確認", async () => {
    if (busy || modal) return;
    const intent = {poolId:pool.poolId,policy:policy.value};
    if (drill) Object.assign(intent,{topic:topic.value,size:Number(size.value)});
    if (seed.value.trim()) {
      if (!/^\d{1,10}$/.test(seed.value.trim()) || Number(seed.value) > 0xffffffff) {
        status.textContent = "編成番号は 0〜4294967295 の半角整数で入力してください。";
        details.open = true;
        seed.focus();
        return;
      }
      intent.seed = Number(seed.value);
    }
    // Reuse the request key on a failed transport, not after an explicit
    // rejection or a user-initiated change of settings.
    const key = JSON.stringify(intent);
    if (request?.key !== key) request = {key,nonce:crypto.randomUUID()};
    status.textContent = "編成条件を確認しています。まだ計時していません。";
    busy = true;
    const controls = section.querySelectorAll("select,input,button");
    controls.forEach(control => control.disabled = true);
    try {
      const plan = await api("plans",{...intent,request:request.nonce});
      if (!section.isConnected) return;
      request = null;
      if (plan.stage !== "ready" || !plan.planId) {
        const reasons = new Map([
          ["approval_insufficient","承認保留（HOLD）：利用できる候補が足りません。"],
          ["supply_insufficient","供給不足：条件に合う問題が足りません。分野や出題方式を変更してください。"],
          ["constraint_unsatisfiable","条件不成立：必要な構成を満たす組み合わせがありません。"],
          ["search_exhausted","探索上限に達しました。編成番号を変えて再試行してください。"],
        ]);
        status.textContent = reasons.get(plan.reasonCode) || "編成できません。再試行してください。";
        return;
      }
      status.textContent = "";
      createDialog("編成を確認", "sheet", (inner, dialog) => {
        element("h3",title,inner);
        element("p", courseFacts(plan), inner).className = "summary-line";
        if (plan.shortage) element("p", "希望" + plan.requestedCount + "大問より" + plan.shortage + "大問不足しています。", inner).className = "message";
        if (plan.optional) element("p", "選択Bは1大問を選びます。", inner);
        if (drill) element("p", "部分演習です。模試の基準点との比較には使いません。", inner);
        const {unseen,unknown,seen} = plan.novelty;
        studyNote(inner, "初見 " + unseen + " · 既見 " + seen + " · 不明 " + unknown + " 大問");
        studyNote(inner, "編成番号 " + plan.seed);
        element("p", "「開始する」を押すと計時を始めます。", inner);
        button(inner, "開始する", () => {
          if (!dialog.open) return;
          dialog.close();
          open({planId:plan.planId}, true);
        }, true);
      });
    } catch {
      status.textContent = "編成結果を取得できません。通信と教材の状態を確認し、同じ条件で再試行してください。";
    } finally {
      busy = false;
      controls.forEach(control => control.disabled = false);
    }
  }, true);
}

const percent = value => Number.isInteger(value) ? (value / 10).toFixed(1) + "%" : "未計測";
const score = row => row.score + " / " + row.maximum + "点";
const localStamp = seconds => new Date(seconds * 1000).toLocaleString("ja-JP");
const studySitting = code => {
  if (!code) return "試験回なし";
  const [,year,term] = code.split(":");
  return year + "年度" + ({first:"上期",second:"下期",annual:""})[term];
};

function studyMetric(parent, title, m) {
  const row = element("div", undefined, parent);
  row.className = "study-metric";
  element("h3", title, row);
  if (m.gradedParts) {
    const rates = element("p",undefined,row);
    rates.className = "cbt-metric-rates";
    element("span","正答率 " + percent(m.accuracyPermille),rates);
    element("span","得点率 " + percent(m.pointRatePermille),rates);
  } else element("p","採点データなし",row);
  studyNote(row, m.attempts + "受験 · 採点" + m.gradedParts + "欄 · " +
    m.earnedPoints + " / " + m.maxPoints + "点 · 失点" + m.lostPoints + "点");
  studyNote(row, "解答" + m.answeredParts + "欄（正解" + m.correctParts + "・誤答" + m.wrongParts +
    "）· 未回答" + m.unansweredParts + "欄 · 除外" + m.excludedParts + "欄 · 選択未確定の候補" + m.unselectedCandidateParts + "欄");
}

function studyTrend(parent, title, records) {
  if (!records.length) return;
  const details = element("details", undefined, parent);
  details.open = true;
  details.className = "study-trend-detail";
  element("summary", title + "（" + records.length + "回）", details);

  // Separate scales for full and partial sessions. Accessible values are in
  // the adjacent table; do not connect a single observation to an invented zero.
  const recent = records.slice(0,12).reverse();
  if (recent.length > 1) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
    svg.classList.add("trend");
    svg.setAttribute("viewBox","0 0 240 110");
    svg.setAttribute("aria-hidden","true");
    details.append(svg);
    function draw(tag, attrs) {
      const node = document.createElementNS(svg.namespaceURI,tag);
      for (const [name,value] of Object.entries(attrs)) node.setAttribute(name,value);
      svg.append(node);
    }
    for (const y of [5,55,105]) draw("line",{x1:0,x2:240,y1:y,y2:y,stroke:"#bacbd8"});
    const points = recent.map((r,i) => [5 + i * 230 / (recent.length-1), 105 - r.pointRatePermille / 10]);
    draw("polyline",{points:points.join(" "),fill:"none",stroke:"#155598","stroke-width":2.5});
    for (const [cx,cy] of points) draw("circle",{cx,cy,r:3,fill:"#155598"});
    studyNote(details,"得点率 0〜100% · 左から古い順（直近" + recent.length + "回）。");
  }
  // Keep the plot visible without pushing the next section hundreds of rows down.
  const ledger = element("details", undefined, details);
  ledger.className = "study-trend-ledger";
  element("summary", "全" + records.length + "回の明細", ledger);
  const table = element("table", undefined, ledger);
  element("caption",title + " · 新しい順",table);
  const header = element("tr", undefined, element("thead",undefined,table));
  for (const label of ["採点・形式","得点・満点","得点率・目安"])
    element("th",label,header).scope = "col";
  const body = element("tbody", undefined, table);
  for (const row of records) {
    const line = element("tr", undefined, body);
    element("th", localStamp(row.finished) + " " + studyFormat(row) + " " + studySitting(row.sitting),line).scope = "row";
    element("td", score(row) + " · " + formatDuration(row.elapsedSeconds) +
      (row.unselectedSlots ? " · 選択未確定" + row.unselectedSlots + "欄" : ""), line);
    const reference = row.benchmarkEligible
      ? row.referencePoints + "点" + (row.reachedReference ? "到達" : "未到達") : "比較対象外";
    element("td", percent(row.pointRatePermille) + " · " + reference, line);
  }
}

function studyPrimaryName(info) {
  if (!info.primaryId) return info.displayName+"（分野対応未判定）";
  return info.primaryId==="law:B問題" ? "B問題（旧分類）" : info.displayName;
}

function studyFilters(parent, options, query, topicName) {
  const fields = element("div",undefined,parent);
  fields.className = "study-fields";
  const controls = new Map();
  function add(key, label, choices) {
    controls.set(key, studySelect(fields, label, choices, query.get(key)));
  }
  add("subject","分析科目",[...studySubjects]);
  add("days","期間",[["all","全期間"],["30","直近30日"],["90","直近90日"]]);
  add("mode","形式",[["all","すべて"], ...[...studyModes].map(([id]) => [id,studyModeName(id)+(formalModes&&id==="D"?"（旧Dの成績を含む）":"")])]);
  for (const [key,label,values] of [["sitting","試験回",options.sittings],["topic","主分野",options.topics],["secondary","副分野",options.secondary]]) {
    const available = new Set(values);
    if (query.get(key)) available.add(query.get(key));
    add(key,label,[["","指定なし"], ...[...available].map(value=>[value,key==="sitting" ? studySitting(value) : key==="topic" ? topicName(value) : value])]);
  }
  controls.get("subject").addEventListener("change", () => {
    for (const key of ["sitting","topic","secondary"]) controls.get(key).value = "";
  });
  button(parent,"絞り込む",() => {
    const args = new URLSearchParams();
    for (const [key,control] of controls) if (control.value) args.set(key,control.value);
    if(formalModes){args.set("modeVersion","2");if(args.has("mode"))args.set("mode",wireMode(args.get("mode")));}
    location.assign("/analysis?" + args);
  },true);
  // Capture the applied values, not subsequent edits awaiting submission.
  return [...controls].filter(([key,c])=>c.value && (key!=="mode" || c.value!=="all"))
    .map(([key,c])=>(key==="secondary" ? "副分野：" : key==="topic" ? "主分野：" : "")+
      c.selectedOptions[0].textContent).join(" · ");
}

async function studyAnalysis(catalog) {
  const query = studyAnalysisQuery();
  const holder = element("div", undefined, app);
  const status = element("p","採点記録を取得しています。",holder);
  status.setAttribute("role","status");
  let data;
  try {
    data = await api("analysis?" + query);
  } catch {
    if (!holder.isConnected) return;
    status.textContent = "分析を取得できません。通信状態と絞り込み条件を確認してください。";
    button(holder,"再試行",() => home());
    studyLink(holder,"条件をクリア","/analysis");
    return;
  }
  if (!holder.isConnected) return;
  status.remove();
  const {trend,topics,totals,formats,legacy,exposure,benchmark,weaknesses,options} = data;
  const labels = new Map(catalog.topicDrills.filter(pool => pool.subject === data.subject)
    .flatMap(pool => pool.topics.map(t => [t.id,t.label])));
  const bankTopics = catalog.instant?.find(o=>o.subject===data.subject)?.bankTopics ?? [];
  for(const topic of bankTopics)if(!labels.has(topic))labels.set(topic,topic);
  const primary = new Map((data.primaryTopics || []).map(info=>[info.topic,info]));
  const topicName = key => {
    const info=primary.get(key);
    if (!info) return labels.get(key) || key;
    return studyPrimaryName(info);
  };
  const filters = studyPanel("集計条件",holder);
  filters.classList.add("cbt-analysis-filters");
  const disclosure = element("details",undefined,filters);
  disclosure.open = !trend.length || !trend.some(r => Number.isFinite(r.score));
  const filterTitle = element("summary", "条件を変更", disclosure);
  const shortcuts = [];
  const applied = studyFilters(disclosure,options,query,topicName);
  filterTitle.after(element("p",applied));
  filterTitle.nextElementSibling.className = "secondary filter-applied";
  if (Number.isInteger(data.activityAllSeconds)) {
    element("p","全科目の学習活動時間 " + formatDuration(data.activityAllSeconds) + "（測定区間の推定・重複除外）",filters);
    if (data.activityAllTruncated || data.activityAllMissing)
      studyNote(filters,"科目ごとに直近250受験まで。未計測の履歴や集計範囲外の時間は含みません。");
  }
  if (data.truncated)
    element("p", "件数上限のため、この科目と旧履歴はそれぞれ直近" + data.limit + "件までの部分集計です。", holder).className = "message";
  if (trend.length) {
    const summary = studyPanel("得点推移",holder);
    summary.classList.add("analysis-overview");
    const latest = trend[0];
    const lead = element("div",undefined,summary);
    lead.className = "analysis-lead";
    element("p", "直近の得点", lead).className = "app-kicker";
    const value = element("p",undefined,lead);
    value.className = "analysis-value";
    element("strong",String(latest.score),value);
    element("span"," / " + latest.maximum + "点",value);
    element("p", studyFormat(latest) + " · " + percent(latest.pointRatePermille), lead).className = "secondary";
    shortcuts.push(["集計条件へ",filters]);
    const context = element("details",undefined,summary);
    context.className = "analysis-context";
    element("summary","比較条件と計測範囲",context);
    studyNote(context, "採点済みの受験のみ。分野指定時も、該当する受験全体の得点と経過時間を示します。");
    const reference = benchmark.eligible
      ? "60%の目安に到達 " + benchmark.reached + " / " + benchmark.eligible + "回（" + (100 * benchmark.reached / benchmark.eligible).toFixed(1) + "%）"
      : "目安との比較対象なし";
    element("p", reference, context);
    studyNote(context, "試験回と規則版のあるフル模試だけを比較します。公式の合否判定ではありません。");
    const activity = Number.isInteger(data.activitySeconds) ? formatDuration(data.activitySeconds) + "（測定できた区間の推定）" : "未計測";
    element("p", "試験経過時間 " + formatDuration(data.elapsedSeconds) + " · 学習活動時間 " + activity,context);
    if (data.activityCoverageIncomplete) studyNote(context,"未計測・部分集計の履歴があります。表示値は全学習時間ではありません。");
    studyTrend(summary,"フル模試",trend.filter(r => !["E","F"].includes(r.mode)));
    studyTrend(summary,"分野別・弱点補強演習",trend.filter(r => ["E","F"].includes(r.mode)));
    filters.before(summary);
    const metrics = studyPanel("採点欄の集計",holder);
    studyNote(metrics, "正答率は採点欄数、得点率は対象配点が分母です。未回答は失点、除外・選択未確定の候補は集計外。選択未確定でも模試全体の満点は変わりません。");
    studyMetric(metrics,"対象欄の合計（模試と演習を含む）",totals);
    const names = new Map([["fixed","固定模試"],["variable_mock","可変模試"],["topic_drill","分野別演習"],["weakness_drill","弱点補強"]]);
    for (const item of formats || []) studyMetric(metrics,names.get(item.format),item);
    const fields = studyPanel("主分野別",holder);
    shortcuts.push(["分野別へ",fields]);
    studyNote(fields,"各欄は主分野に一度だけ計上。副分野は絞り込み専用です。");
    for (const row of topics) studyMetric(fields,topicName(row.topic),row);
    if(data.skills?.length) {
      const skills=studyPanel("要求技能別",holder);
      shortcuts.push(["技能別へ",skills]);
      studyNote(skills,"技能が登録された欄のみ。複数の技能を含む欄はそれぞれに集計します。弱点候補は表示中の条件で2受験・10欄以上から判定します。");
      for(const row of data.skills)
        studyMetric(skills,row.topic+(row.state==="weak"?" · 弱点候補":row.state==="insufficient_data"?" · データ不足":""),row);
    }
    const seen = studyPanel("初見と再受験",holder);
    studyNote(seen,"サイト内での観測のみ。初見かどうか不明な欄は初見に含めません。");
    studyMetric(seen,"初見",exposure.firstSeen);
    studyMetric(seen,"既見・再受験",exposure.repeat);
    studyMetric(seen,"不明",exposure.unknown);
  } else {
    const empty = element("p","この条件に該当する採点済みデータはありません。");
    empty.className = "study-empty";
    holder.prepend(empty);
  }
  const weak = studyPanel("弱点候補",holder);
  weak.id = "weakness";
  if (trend.length) {
    studyJumps(holder,"分析内の移動",[["弱点候補へ",weak],...shortcuts]);
    filters.before(holder.querySelector(".cbt-jumps"));
  }
  studyNote(weak, "選んだ科目の直近90日間を、他の絞り込み条件にかかわらず集計。主分野ごとに採点10欄以上かつ2受験以上で判定します。");
  studyNote(weak, "得点率60%未満、または75%未満かつ15点以上の失点が候補です。");
  if (catalog.completionStudy && data.weaknessComplete && weaknesses.some(row => row.state === "weak")) {
    const bankF = catalog.instant?.some(x=>x.subject===data.subject && x.bankF);
    if (bankF || catalog.topicDrills.some(p=>p.subject===data.subject))
      studyLink(weak,formalModes ? "D 弱点補強演習を自動編成" : "F 弱点補強を自動編成","/practice?subject="+encodeURIComponent(data.subject)+(bankF?"#bank-reinforce":"#reinforce"));
    else studyNote(weak,"この科目の弱点補強用の教材は未登録です。");
  }
  if (!data.weaknessComplete) element("p","件数上限を超えたため判定を保留しています。",weak);
  else if (!weaknesses.length) element("p","判定に必要なデータが不足しています。",weak);
  for (const row of weaknesses) {
    const title = row.state === "weak" ? "弱点候補" : row.state === "ok" ? "候補外" : "データ不足";
    studyMetric(weak,topicName(row.topic) + " · " + title,row);
    if (row.state === "weak") {
      const native=(primary.get(row.topic)?.acceptedKeys || [row.topic]).find(k=>labels.has(k));
      if (native) studyLink(weak,topicName(row.topic)+"を演習","/practice?"+new URLSearchParams({topic:native,subject:data.subject}));
      else studyNote(weak,"この主分野の演習は未登録です。");
    }
  }
  if (legacy.length) {
    const old = studyPanel("旧履歴（期間のみ適用）",holder);
    studyNote(old,"開始日と得点のみ。科目・形式・初見区分・時間は未計測で、分析と目安の比較には含めません。");
    for (const row of legacy) element("p",localStamp(row.started) + " · " + score(row),old);
  }
  if (location.hash === "#weakness") weak.scrollIntoView();
}

const jobStages = new Map([
  ["accepted","依頼受付"],["running","処理中"],["verifying","検証中"],
  ["awaiting_approval","承認待ち"],["ready","準備完了"],["hold","保留（HOLD）"],
  ["failed","失敗"],["insufficient","供給不足"],
]);
const stageReasons = new Map([
  ["approval_insufficient","承認済みの教材が不足しています。"],
  ["supply_insufficient","条件に合う教材が不足しています。"],
  ["constraint_unsatisfiable","必要な出題条件を満たせませんでした。"],
  ["search_exhausted","探索上限に達しました。"],
  ["incomplete_window","直近90日全体の採点履歴が集計上限を超えたため判定を保留しています。"],
  ["authoring_unavailable","完全新規作問の実行基盤は未接続です。"],
  ["input_changed","教材または生成処理の版が変わりました。条件を確認して再依頼してください。"],
  ["review_pending","独立専門承認と配信権利を別々に確認するまで利用できません。"],
  ["fixed_profiles","この科目には現在、新変種を作るための適格なレシピがありません。"],
  ["insufficient_data","弱点の判定に必要な採点済みデータが不足しています。"],
  ["no_weakness","編成対象となる弱点がありません。"],
  ["generation_failed","候補の生成を完了できませんでした。"],
  ["inspection_failed","検証結果の読戻しに失敗しました。"],
  ["verification_incomplete","正しさを確認できなかったため、教材を保留しました。"],
  ["lease_exhausted","自動再開の上限に達しました。必要なら依頼を再試行してください。"],
  ["editor_review","候補の品質警告が残り、編集確認のため保留しています。"],
  ["runner_unavailable","オンラインの自動実行基盤は未接続です。"],
]);

function studyJobs(allowRequest) {
  const panel = studyPanel("生成依頼と準備済み教材");
  studyNote(panel,"この画面の生成処理は隔離用の管理ランナーで行います。常時自動実行ではありません。新規作問は承認前に提供されません。");
  const message = element("p","依頼状態を取得しています。",panel);
  message.setAttribute("role","status");
  let lock = false;
  // If the reply is lost, retry the identical logical request.
  const requests = new Map();
  const listed = element("div",undefined,panel);
  const refresh = async (before = null) => {
    if (lock) return;
    lock = true;
    try {
      const packet = await api("jobs" + (before ? "?" + new URLSearchParams({before}) : ""));
      if (!panel.isConnected) return;
      listed.replaceChildren();
      message.textContent = packet.jobs.length ? "" : "表示できる依頼はありません。";
      for (const j of packet.jobs) {
        const row = element("section",undefined,listed);
        const mode = formalModes ? studyModeName(j.mode) : studyModes.get(j.mode);
        element("h3", j.label || [studySubjects.get(j.subject), mode].filter(Boolean).join(" ") || "教材の準備", row);
        studyNote(row, (j.leaseExpired ? "処理中断・管理ランナーの再開待ち" : jobStages.get(j.stage) || "状態不明") + " · " + localStamp(j.updated));
        if (j.stage === "accepted") studyNote(row,"管理ランナーの処理待ち。受験は始まっていません。");
        if (j.reasonCode) studyNote(row,stageReasons.get(j.reasonCode) || "この状態では自動で受験を開始しません。");
        if (j.stage === "failed" || j.reasonCode === "input_changed") {
          const ref = element("p","問合せ用の依頼ID：" + j.jobId,row);
          ref.className = "secondary";
          ref.style.overflowWrap = "anywhere";
        }
        if (j.stage === "ready" && j.startable && j.planId) button(row,"準備済み教材を開始",()=>open({planId:j.planId},true),true);
        if (j.attemptId && j.stage === "ready") button(row,"受験を開く",()=>open(j.attemptId,false));
        if (j.retryable && ["variant","authoring"].includes(j.kind))
          button(row,"この依頼を再試行",()=>send({subject:j.subject,kind:j.kind,retryOf:j.jobId}));
      }
      if (packet.before) button(listed,"前の依頼",()=>refresh(packet.before));
    } catch {
      message.textContent = "依頼状態を取得できません。通信を確認して再試行してください。";
    } finally {lock = false;}
  };
  const send = async intent => {
    if (lock) return;
    lock = true;
    const key = JSON.stringify(intent);
    const storageKey = "denken3.cbt-job-request." + key;
    if (!requests.has(key)) {
      let nonce;
      try {nonce = sessionStorage.getItem(storageKey);} catch { /* same-page replay remains available */ }
      if (!/^[a-f0-9-]{36}$/.test(nonce || "")) nonce = crypto.randomUUID();
      requests.set(key,nonce);
      try {sessionStorage.setItem(storageKey,nonce);} catch { /* blocked by this browser */ }
    }
    try {
      await api("jobs",{...intent,request:requests.get(key)});
      requests.delete(key);
      try {sessionStorage.removeItem(storageKey);} catch { /* blocked by this browser */ }
    } catch {
      message.textContent = "依頼結果を確認できません。同じ条件で再送できます。";
      return;
    } finally {lock = false;}
    await refresh();
  };
  button(panel,"依頼状態を更新",()=>refresh());
  if (allowRequest) {
    const box = element("div",undefined,panel);
    box.className = "study-fields";
    const remembered = (key,label,options,fallback) => {
      const storageKey = "denken3.cbt-job-form." + key;
      let value;
      try {value = sessionStorage.getItem(storageKey);} catch { /* storage may be blocked */ }
      const field = studySelect(box,label,options,options.some(([id])=>id===value) ? value : fallback);
      field.addEventListener("change",()=>{
        try {sessionStorage.setItem(storageKey,field.value);} catch { /* this screen still works */ }
      });
      return field;
    };
    const subject = remembered("subject","生成する科目",[...studySubjects],"theory");
    const kind = remembered("kind","依頼の種類",[["variant","C 原典改変の新変種"],["authoring","D 完全新規作問"]],"variant");
    button(box,"生成を依頼",()=>send({subject:subject.value,kind:kind.value}));
  }
  refresh();
}

// No private item IDs or approval artifacts are embedded in the shell.
// Only an owner's live, separately approved topics enable this control.
function studyBank(bank,mode,subject,topic) {
  const options=bank.filter(x=>!subject||x.subject===subject).flatMap(x=>mode==="E"
    ? (x.bankTopics||[]).filter(t=>!topic||t===topic).map(t=>({subject:x.subject,topic:t,label:x.label+" · "+t}))
    : x.bankF?[{subject:x.subject,label:x.label,sets:x.bankSets||[]}]:[]);
  if(!options.length){
    if(subject||topic)studyNote(app,mode==="E"?"指定の科目・分野で利用できる承認済みバンクの大問はありません。":
      "指定の科目で弱点補強に利用できる承認済みバンクの大問はありません。");
    return;
  }
  const section=studyPanel(formalModes?studyModeName(mode)+" · 承認済みバンク":mode==="E"?"E 分野別 · 承認済みバンク":"F 弱点補強 · 承認済みバンク");
  if (formalModes && mode==="E") section.id = "topics";
  studyNote(section,(mode==="E"?"選んだ分野から大問を1問選びます。":
    "直近90日・2受験・10欄以上で確認できた弱点を1分野選びます。")+
    "新規作問ではありません。既に見た問題や、同じ原典からの改変を含むことがあります。");
  const selector=studySelect(section,mode==="E"?"科目と分野":"弱点を調べる科目",
    options.map((o,i)=>[String(i),o.label]),"0");
  const status=element("p","",section);
  status.setAttribute("role","status");
  selector.addEventListener("change",()=>{status.textContent="";});
  const size=mode==="F"?studySelect(section,"バンクの希望大問数",[],null):null;
  if(size){
    section.id="bank-reinforce";
    const availability=element("p","",section);
    availability.className="secondary";
    availability.setAttribute("aria-live","polite");
    const update=()=>{
      size.replaceChildren();
      const {sets}=options[selector.selectedIndex];
      const missing=[];
      for(const n of [1,3,4,5]){
        const unavailable=n>1&&!sets.includes(n);
        const choice=element("option",n+"大問"+(unavailable?"（在庫不足）":""),size);
        choice.value=String(n);
        choice.disabled=unavailable;
        if(unavailable)missing.push(n);
      }
      availability.textContent=!sets.length ? "この科目のバンクは1大問のみ選べます。3〜5大問のセットは在庫不足です。" :
        (missing.length ? missing.join("・")+"大問のセットは在庫不足です。" : "")+"実際に選べる分野は、弱点と在庫で決まります。";
    };
    size.addEventListener("change",()=>{status.textContent="";});
    update();
    selector.addEventListener("change",update);
    studyNote(section,"同じ弱点で希望数を組めない場合は、別分野や少ない問題数に自動で切り替えません。");
  }
  section.append(status);
  let retry;
  button(section,"承認済みの大問を選ぶ",async()=>{
    if(busy||modal)return;
    const {subject,topic}=options[selector.selectedIndex];
    const count=size&&size.value!=="1"?Number(size.value):undefined;
    if(retry?.subject!==subject||retry?.topic!==topic||retry?.count!==count)
      retry={variant:"bank-practice",mode,subject,topic,count,request:crypto.randomUUID()};
    if(size)size.disabled=true;
    busy=true;selector.disabled=true;status.textContent="利用条件を確認中です。";
    try {
      const plan=await api("instant",retry);
      retry=null;
      if(!section.isConnected)return;
      if(plan.stage!=="ready"){status.textContent=plan.message||"条件に合う大問が不足しています。";return;}
      status.textContent="";
      createDialog("演習を確認","sheet",(inside,dialog)=>{
        element("p",plan.label,inside);
        element("p",courseFacts(plan),inside);
        studyNote(inside,plan.note);
        button(inside,"開始する",()=>{if(dialog.open){dialog.close();open({planId:plan.planId},true);}},true);
      });
    }catch{status.textContent="確認できませんでした。同じ条件で再試行できます。";}
    finally{busy=false;selector.disabled=false;if(size)size.disabled=false;}
  });
  if(size && location.hash==="#bank-reinforce")section.scrollIntoView();
}

function studyInstant(data,mode,empirical=false) {
  const section=studyPanel(formalModes?studyModeName(mode):empirical?"D 筆記試験再現型":mode==="D"?"D 必要なときに模試を生成":mode==="C"?"C 年度別の改変模試":"F 弱点から新しい問題を作る");
  if (formalModes) section.id = mode==="C" ? "annual" : "original";
  if(mode==="F")section.id="fresh-weakness";
  studyNote(section,empirical?"公開された筆記試験を基準に、分野・配点・形式を保って承認済みの設問を組み合わせます。再出題の区分が未確定の箇所は、観測と矛盾しない範囲に限ります。非公開のCBT問題を集計したものではありません。":mode==="D"?(formalModes?"承認済みの完全オリジナル問題だけを編成します。":"生成ルールで新しく作った設問と、監査済みの既存設問を組み合わせます。完全新作一回分ではありません。"):mode==="C"?"年度・配点を保った改変模試です。同じ回に複数セットがあれば、未出題の版を優先できます。数値だけの変更も含みます。":"保存済み採点から弱点を判定し、対応するルールがある場合に新しい問題を出します。");
  const choices=data.instant.filter(x=>x[empirical?"empirical":mode]).map(x=>[x.subject,x.label]);
  const preferred=new URLSearchParams(location.search).get("subject");
  const subject=studySelect(section,"科目",choices,preferred||choices[0][0]);
  const edition=mode==="C"?studySelect(section,"年度・試験回",[],""):null;
  let cVersion=null, cVersionControl=null;
  if(edition){
    cVersion=studySelect(section,"改変セット",[],"");
    cVersionControl=cVersion.closest("label")??cVersion;
    const selected=()=>data.instant.find(x=>x.subject===subject.value);
    const updateVersions=()=>{
      cVersion.replaceChildren();
      const grouped=edition.value.startsWith("sitting:");
      cVersionControl.hidden=!grouped;
      if(!grouped)return;
      element("option","未出題の改変セットを優先",cVersion).value="";
      for(const item of selected().cEditions.filter(e=>"sitting:"+e.sitting===edition.value))
        element("option",item.label.replace(/^.*?改変(?=セット )/,"")+"（指定して受験）",cVersion).value=item.key;
    };
    const update=()=>{
      const {cEditions:entries=[],cSittings:sittings=[]}=selected()??{};
      edition.replaceChildren();
      const plain=entries.filter(e=>!e.sitting);
      if(plain.length+sittings.length!==1)element("option","試験回を選択",edition).value="";
      for(const e of sittings)element("option",e.label+"（"+e.count+"セット）",edition).value="sitting:"+e.sitting;
      for(const e of plain)element("option",e.label,edition).value=e.key;
      updateVersions();
    };
    subject.addEventListener("change",update);
    edition.addEventListener("change",updateVersions);
    update();
  }
  const status=element("p",undefined,section);status.setAttribute("role","status");
  let previous=null;
  button(section,empirical?"再現型を生成する":mode==="D"?"模試を生成する":mode==="C"?"改変模試を準備する":"弱点から新規作問",async()=>{
    if(busy||modal)return;
    if(edition&&!edition.value){status.textContent="年度・試験回を選んでください。";return;}
    const group=edition?.value.startsWith("sitting:");
    const intent={subject:subject.value,...(!edition?{}:group?
      cVersion.value?{edition:cVersion.value}:{sitting:edition.value.slice(8)}:{edition:edition.value})};
    if(!previous||previous.subject!==intent.subject||previous.edition!==intent.edition||previous.sitting!==intent.sitting)
      previous={...intent,request:crypto.randomUUID()};
    busy=true;status.textContent=mode==="C"?"受験可能な版と採点条件を確認しています。":"出題と採点条件を検算しています。";
    try {
      const p=await api("instant",{...previous,mode,...(formalModes&&mode==="D"?{variant:"original-mock-v1"}:empirical?{variant:"empirical"}:{})});
      previous=null;
      if(!section.isConnected)return;
      if(p.stage!=="ready"){status.textContent=p.message||p.error||"条件を満たす問題を生成できませんでした。";return;}
      status.textContent="";
      createDialog(mode==="C"?"受験前の確認":"生成結果","sheet",(inside,dialog)=>{
        element("p",p.label,inside);
        element("p",courseFacts(p),inside).className = "summary-line";
        studyNote(inside,p.note);
        studyNote(inside,"開始するまで計時しません。");
        button(inside,"開始する",()=>{if(dialog.open){dialog.close();open({planId:p.planId},true);}},true);
      });
    }catch{status.textContent="生成結果を受け取れません。同じ条件で再試行できます。";}
    finally{busy=false;}
  },true);
}

function studyReinforce(catalog) {
  const box = studyPanel(formalModes ? studyModeName("F")+(catalog.topicDrills.length ? " · 分野別プール" : "") : catalog.instant?.some(x=>x.bankF) ? "F 弱点補強 · 分野別プール" : "F 弱点補強");
  box.id = "reinforce";
  const pools = catalog.topicDrills;
  if (!pools.length) return studyNote(box,"弱点補強に使える問題は未登録です。");
  studyNote(box,"現在も有効な教材の確定採点履歴から弱点を選び、利用可能な分野別問題で部分演習を編成します。データが足りなければ開始しません。");
  const fields = element("div",undefined,box);
  fields.className = "study-fields";
  const requested = new URLSearchParams(location.search).get("subject");
  if (requested && !pools.some(p=>p.subject===requested))
    return studyNote(box,"指定の科目で原典を使う弱点補強は未登録です。別の科目には振り替えません。");
  const preferred = pools.find(p => p.subject === requested) || pools[0];
  const pool = studySelect(fields,"弱点を調べる科目",pools.map(p=>[p.poolId,p.label]),preferred.poolId);
  const count = studySelect(fields,"弱点補強の希望大問数",[],null);
  const range = () => {
    count.replaceChildren();
    const selected = pools.find(p => p.poolId === pool.value);
    for (let i=1;i<=selected.maxQuestions;i++) element("option",i+"大問",count).value = i;
    count.value = Math.min(4,selected.maxQuestions);
  };
  pool.addEventListener("change",range);
  range();
  const policy = studySelect(fields,"弱点補強の出題方式",[["unseen","初見優先"],["random","ランダム（既見を含む）"]],"unseen");
  const status = element("p",undefined,box);
  status.setAttribute("role","status");
  let prior;
  button(box,"弱点から編成を確認",async()=>{
    if (busy || modal) return;
    const intent = {poolId:pool.value,size:Number(count.value),policy:policy.value};
    const key = JSON.stringify(intent);
    if (prior?.key !== key) prior = {key,request:crypto.randomUUID()};
    busy = true;
    status.textContent = "採点履歴と教材を確認しています。";
    try {
      const plan = await api("reinforce",{...intent,request:prior.request});
      if (!box.isConnected) return;
      prior = null;
      if (plan.stage !== "ready") {
        status.textContent = (jobStages.get(plan.stage) || "編成できません") + "：" +
          (stageReasons.get(plan.reasonCode) || "対象となる弱点や利用可能な問題を確認できませんでした。");
        return;
      }
      status.textContent = "";
      createDialog("弱点補強を確認","sheet",(inner,dialog)=>{
        element("p",plan.label,inner);
        element("p",courseFacts(plan),inner);
        if (plan.shortage) studyNote(inner,"希望数より "+plan.shortage+" 大問不足しています。");
        studyNote(inner,"部分演習です。開始ボタンを押すまで計時しません。");
        button(inner,"開始する",()=>{
          if (!dialog.open) return;
          dialog.close();
          open({planId:plan.planId},true);
        },true);
      });
    } catch {status.textContent = "編成結果を確認できません。同じ条件で再試行してください。";}
    finally {busy = false;}
  },true);
  if (location.hash === "#reinforce") box.scrollIntoView();
}

function studyMistakes(catalog) {
  const box = studyPanel("横断誤答復習");
  box.classList.add("study-mistakes");
  studyNote(box,"採点済みの履歴から誤答・未回答を探せます。教材の利用停止後は成績が残り、当時の問題は開けません。");
  const fields = element("div",undefined,box);
  fields.className = "study-fields";
  const subject = studySelect(fields,"誤答の科目",[...studySubjects],"theory");
  const mode = studySelect(fields,"誤答の形式",[["all","すべて"],...[...studyModes].map(([id,name])=>[id,formalModes?studyModeName(id):name])],"all");
  const days = studySelect(fields,"誤答の期間",[["all","全期間"],["30","30日"],["90","90日"]],"90");
  const kind = studySelect(fields,"対象",[["all","誤答と未回答"],["wrong","誤答"],["unanswered","未回答"]],"all");
  const topic = studySelect(fields,"誤答の主分野",[],"");
  const nativeTopics = () => new Map(catalog.topicDrills.filter(p=>p.subject===subject.value)
    .flatMap(p=>p.topics.map(t=>[t.id,t.label])));
  const populate = (extra = [], selected = "") => {
    const topics = nativeTopics();
    for (const info of extra) {
      for (const key of info.acceptedKeys) topics.delete(key);
      topics.set(info.topic,studyPrimaryName(info));
    }
    topic.replaceChildren();
    for (const [key,name] of [["","すべて"],...topics]) element("option",name,topic).value=key;
    topic.value = topics.has(selected) ? selected : "";
  };
  subject.addEventListener("change",()=>populate());
  populate();
  const result = element("div",undefined,box);
  let sequence = 0;
  const refresh = async () => {
    const at = ++sequence;
    result.replaceChildren();
    const status = element("p","誤答を取得しています。",result);
    status.setAttribute("role","status");
    const terms = {subject:subject.value,mode:mode.value,days:days.value,status:kind.value,topic:topic.value};
    try {
      const data = await api("mistakes?" + new URLSearchParams(terms));
      if (at !== sequence || !box.isConnected || subject.value !== terms.subject) return;
      // Discover owner-scoped topics from the unfiltered mistake rows, so D-only
      // users can filter their history even when no practice pool is registered.
      const primary = new Map((data.primaryTopics || []).map(info=>[info.topic,info]));
      if (!terms.topic) populate(primary.values());
      const supply=nativeTopics();
      status.textContent = data.truncated ? [data.attemptTruncated ? "直近 "+data.limit+"受験を対象にしています。" : "", data.partTruncated ? "最新 "+data.limit+"欄まで表示しています。" : ""].filter(Boolean).join(" ") :
        data.rows.length ? "" : "条件に合う誤答・未回答はありません。";
      for (const r of data.rows) {
        const row = element("section",undefined,result);
        row.className = "study-metric";
        const info=primary.get(r.primaryId??r.topic);
        const label=info ? studyPrimaryName(info) : (supply.get(r.topic)||r.topic);
        const exposure = r.first === true ? "初見" : r.first === false ? "既見" : "初見か不明";
        element("h3",label+" · "+(r.status==="wrong"?"誤答":"未回答"),row);
        studyNote(row,localStamp(r.finished)+" · "+(formalModes?studyModeName(r.mode):r.mode)+" · "+exposure);
        if (r.available) button(row,"該当問題を復習",async()=>{
          await open(r.id,false);
          if (current?.id !== r.id || !current.result) return;
          questionIndex = r.position - 1;
          rememberPosition();
          renderFrame("review");
        });
        else studyNote(row,r.archived?"復習完了・生成教材は削除対象です。":"該当問題は配信停止中です。");
        const native=(info?.acceptedKeys || [r.topic]).find(k=>supply.has(k));
        if (native)
          studyLink(row,"この分野を演習","/practice?"+new URLSearchParams({subject:terms.subject,topic:native}));
      }
    } catch {
      if (at === sequence) status.textContent = "誤答を取得できません。通信を確認して再試行してください。";
    }
  };
  button(box,"誤答を絞り込む",refresh);
  refresh();
  return box;
}

// The browser reports observed foreground intervals, not exclusive time or attendance.
// Monotonic observation mapped to the last server reading; gaps and idle periods are excluded.
let activity = null;
function startActivity(state) {
  if (!Number.isSafeInteger(state.activityClock)) return;
  if (activity?.id === state.id) return;
  const stamp = performance.now();
  activity = {id:state.id,anchor:stamp,epoch:state.activityClock,last:stamp,lastInput:stamp,
    length:0,jobs:[],inFlight:false,wasActive:true};
}
function activitySample(force = false, pause = false) {
  const clock = activity;
  if (!clock || current?.id !== clock.id || current.result) return Promise.resolve();
  const stamp = performance.now(), gap = stamp - clock.last;
  const end = Math.floor(clock.epoch + (stamp-clock.anchor)/1000);
  const active = !pause && !document.hidden && document.hasFocus() && viewMode === "exam"
    && stamp - clock.lastInput <= 60000 && gap >= 0 && gap <= 2500;
  // The interval just before a foreground tick is not eligible if the
  // preceding sample paused or observed the page in the background.
  if (active && clock.wasActive) {
    clock.length += gap / 1000;
    clock.lastEnd = end;
  }
  clock.wasActive = active;
  clock.last = stamp;
  if (!active || force || clock.length >= 15) {
    const seconds = Math.min(30,Math.floor(clock.length));
    if (seconds > 0 && clock.jobs.length < 6)
      clock.jobs.push({id:clock.id,token:crypto.randomUUID(),seconds,end:clock.lastEnd});
    clock.length = 0;
  }
  clock.jobs = clock.jobs.filter(job => end-job.end <= 80);
  if (clock.inFlight || !clock.jobs.length) return Promise.resolve();
  clock.inFlight = true;
  const next = clock.jobs[0];
  return api("activity",next).then(()=>{
    clock.jobs = clock.jobs.filter(job => job.token !== next.token);
  }).catch(()=>{}).finally(()=>{clock.inFlight=false;});
}
for (const event of ["pointerdown","keydown","touchstart","scroll"]) {
  document.addEventListener(event,()=>{
    if (activity && document.hasFocus() && !document.hidden)
      activity.lastInput = performance.now();
  },{passive:true,capture:true});
}
document.addEventListener("visibilitychange",()=>activitySample(true,true));
window.addEventListener("blur",()=>activitySample(true,true));
setInterval(()=>activitySample(),1000);
