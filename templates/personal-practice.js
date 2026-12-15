"use strict";
const app = document.querySelector("#app");
const message = document.querySelector("#message");
const dataBlock = document.querySelector("#offline");
const offline = dataBlock ? JSON.parse(dataBlock.textContent) : null;
dataBlock?.remove();
const main = document.querySelector("main");
const formalModes = main.hasAttribute("data-cbt-formal-modes");
const unifiedEntry = main.hasAttribute("data-cbt-unified");
const heldView = document.querySelector("#view-scope-changed");
const entryAccess = document.querySelector("#study-access");
let entryScope = null;
let entryScopeLost = false;
const storageKey = offline && "denken3.personal." + offline.key;
let sessions = {};
let savedSessions = {};
let storageReadable = true;
let questionIndex = 0;
let viewMode = "exam";
let scrollPane = null;
let examContent = null;
let navigatorBar = null;
let modal = null;
let courseList = [];
let subjectTab = null;
let expiryBlocked = false;
let current = null;
let timer = null;
let busy = false;
let pending = Promise.resolve();
let saveError = false;
let saving = false;
let startRequest = null;
let study = false;
let personalMode = false;
const studyNav = document.querySelector("#study-nav");

function element(tag, text, parent) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (parent) parent.append(node);
  return node;
}

function button(parent, label, action, primary = false) {
  const node = element("button", label, parent);
  node.type = "button";
  if (primary) node.className = "primary";
  node.addEventListener("click", action);
  return node;
}

function showMessage(text = "") {
  message.textContent = text;
}

function readStoredSessions() {
  const raw = localStorage.getItem(storageKey);
  const value = raw ? JSON.parse(raw) : {};
  if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error("invalid history");
  return value;
}

function loadLocal() {
  try {
    sessions = Object.assign(Object.create(null), readStoredSessions());
    savedSessions = {...sessions};
  } catch {
    storageReadable = false;
    showMessage("保存済みの履歴を読み込めません。元の履歴は上書きせず、このタブ内で受験を続けられます。");
  }
}

function storeLocal(id) {
  try {
    if (!storageReadable) throw new Error("history unavailable");
    const latest = readStoredSessions();
    if (JSON.stringify(latest[id]) !== JSON.stringify(savedSessions[id])) throw new Error("conflicting history");
    const record = sessions[id];
    localStorage.setItem(storageKey, JSON.stringify({...latest, [id]: record}));
    savedSessions = {...latest, [id]: record};
    sessions = Object.assign(Object.create(null), latest, {[id]: record});
    saveError = false;
    return true;
  } catch {
    saveError = true;
    showMessage("回答を端末に保存できません。保存を再試行してください。このタブを閉じると変更が失われます。");
    return false;
  }
}

function validSession(session) {
  if (!session || !Number.isInteger(session.index) || !offline.courses[session.index]?.view
      || !Array.isArray(session.order) || !session.order.length
      || !session.answers || typeof session.answers !== "object" || Array.isArray(session.answers)
      || (session.flags !== undefined && !Array.isArray(session.flags))
      || !Number.isFinite(session.started) || !Number.isFinite(session.deadline)) return false;
  return new Set(session.order).size === session.order.length &&
    session.order.every(i => Number.isInteger(i) && offline.courses[session.index].view.questions[i]);
}

function rememberedIndex(id) {
  try { return Number(localStorage.getItem("denken3.cbt-position." + id)) || 0; }
  catch { return 0; }
}

function rememberPosition() {
  if (!current) return;
  try { localStorage.setItem("denken3.cbt-position." + current.id, String(questionIndex)); }
  catch { /* Position is a UI preference. Answers have their own save status. */ }
}

function setRoute(id, replace = false) {
  try {
    const state = id ? {practice: id} : {practiceHome: true};
    if (replace) window.history.replaceState(state, "");
    else window.history.pushState(state, "");
  } catch { /* The visible resume button also works in file viewers. */ }
}

function showScreen(isExam) {
  if (studyNav) studyNav.hidden = isExam || !study;
  main.classList.toggle("is-cbt", isExam);
  app.classList.toggle("home-layout", !isExam);
  if (entryAccess) entryAccess.hidden = entryScopeLost || isExam ||
    entryScope !== "public" || location.pathname !== "/history";
}

function focusHeading(heading) {
  // A review <summary> is already keyboard-reachable. Keep it in the tab order.
  if (heading.tabIndex < 0) heading.tabIndex = -1;
  heading.focus({preventScroll: true});
}

async function api(route, payload) {
  if (entryScopeLost) throw new Error("view scope changed");
  if (formalModes) ({route,payload}=formalRequest(route,payload));
  const settings = payload === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)
  };
  if (unifiedEntry && entryScope) settings.headers = {...settings.headers, "X-CBT-View-Scope":entryScope};
  if (formalModes) settings.headers = {...settings.headers,"X-CBT-Mode-Version":"2"};
  const response = await fetch("/api/" + route, {...settings, cache: "no-store"});
  if (entryScopeLost) throw new Error("view scope changed");
  if (unifiedEntry) {
    const nextScope = response.headers.get("X-CBT-View-Scope");
    // An unmarked proxy/network error is retryable, not proof that the
    // session changed. An unmarked success is unsafe on a bound tab.
    if (entryScope && nextScope !== entryScope && (nextScope !== null || response.ok)) {
      entryScopeLost = true;
      clearInterval(timer);
      timer = null;
      current = null;
      modal?.close();
      app.replaceChildren();
      main.classList.remove("is-cbt");
      if (entryAccess) entryAccess.hidden = true;
      if (studyNav) studyNav.hidden = true;
      if (heldView) {
        heldView.hidden = false;
        focusHeading(heldView);
      }
      throw new Error("view scope changed");
    }
    if (response.ok && (nextScope === "public" || nextScope === "entitled")) entryScope = nextScope;
  }
  if (!response.ok) {
    const rejection=await response.json().catch(()=>null);
    throw Object.assign(new Error("attempt operation rejected"), {status:response.status,reasonCode:rejection?.reasonCode});
  }
  // An older worker (for example after code rollback) must never be
  // interpreted as v2; old A and B refer to different exams.
  if (formalModes && response.headers.get("X-CBT-Mode-Version") !== "2")
    throw new Error("mode protocol mismatch");
  const result = await response.json();
  if (entryScopeLost) throw new Error("view scope changed");
  return formalModes ? formalResponse(result) : result;
}

function localView(session) {
  const base = offline.courses[session.index];
  return {...base.view, label: session.label || base.label, maximum: session.maximum ?? base.view.maximum,
    seconds: session.seconds ?? base.view.seconds, note: session.note || "",
    questions: session.order.map((i, n) => ({...base.view.questions[i],
    number: base.shuffled ? String(n + 1) : base.view.questions[i].number}))};
}

function localOutcome(session) {
  const base = offline.courses[session.index];
  const view = localView(session);
  const optional = view.questions.filter(q => q.optional);
  const route = session.selected ?? null;
  const questions = view.questions.filter(q => !q.optional || q.number === route);
  const review = {};
  let score = 0;
  let unanswered = 0;
  for (const q of questions) {
    for (const part of q.parts) {
      const key = base.keys[part.slot];
      const chosen = session.answers[part.slot];
      if (chosen === String(key.correct)) score += part.points;
      if (!chosen) unanswered++;
      review[part.slot] = {...key, chosen};
    }
  }
  const result = {score, maximum: view.maximum, unanswered};
  if (optional.length && route === null) result.unselected = optional[0].parts.length;
  return {result, review};
}

function localAssembly(request) {
  const catalog = offline.assembly.subjects[request.subject];
  const entries = offline.assembly.courses[catalog.index];
  const ids = new Set();
  const families = new Set();
  for (const previous of Object.values(sessions)) {
    const source = offline.assembly.courses[previous.index] || [];
    for (const i of previous.order) {
      if (!source[i]) continue;
      ids.add(source[i].id);
      families.add(source[i].family);
    }
  }
  let sets = [];
  for (let size = request.size; size > 0 && !sets.length; size--) {
    sets = (catalog.sets[size] || []).filter(order => request.mode === "random" || order.every(
      i => !ids.has(entries[i].id) && !families.has(entries[i].family)));
  }
  if (!sets.length) return null;
  const seed = crypto.getRandomValues(new Uint32Array(1))[0];
  const order = [...sets[seed % sets.length]];
  // Linear congruential shuffle for offline replay. The actual order is also saved.
  let rng = seed;
  for (let i = order.length - 1; i > 0; i--) {
    rng = (Math.imul(rng, 1664525) + 1013904223) >>> 0;
    const j = rng % (i + 1);
    [order[i], order[j]] = [order[j], order[i]];
  }
  const course = offline.courses[catalog.index];
  const maximum = order.reduce((total, i) => total + course.view.questions[i].parts.reduce(
    (sum, part) => sum + part.points, 0), 0);
  const modeLabel = request.mode === "unseen" ? "初見優先" : "ランダム";
  return {index: catalog.index, order, seed, version: offline.assembly.revision, maximum,
    seconds: Math.max(10, 4 * order.length) * 60, label: catalog.label + " " + modeLabel + "部分演習",
    note: "監査済み共同作問から " + order.length + "問。" +
      (order.length < request.size ? "希望より " + (request.size - order.length) + "問不足。" : "") +
      (request.mode === "random" ? "既に見た問題を含む場合があります。" : "")};
}


function localSession(id, finalize = false) {
  const s = sessions[id];
  if (!validSession(s)) throw new Error("unknown or incompatible session");
  const expired = Date.now() >= s.deadline;
  if (!s.final && expired && finalize) {
    sessions[id] = {...s, final: true, finished: s.deadline};
    storeLocal(id);
  }
  const graded = s.final || expired;
  return {id, view: localView(s), selected: s.selected ?? null, answers: {...s.answers},
    deadline: s.deadline, started: s.started, finished: s.finished,
    flags: [...(s.flags || [])], result: null, ...(graded ? localOutcome(s) : {})};
}

function courseMeta(course) {
  if (!course.view) return course;
  const {questions, seconds, maximum} = course.view;
  const listed = questions.reduce((n, q) => n + q.parts.length, 0);
  const optional = questions.filter(q => q.optional);
  const graded = listed - optional.slice(1).reduce((n, q) => n + q.parts.length, 0);
  return {...course, count: questions.length, listed, graded, optional: optional.length, seconds, maximum};
}

function courseMode(label, versioned = false) {
  if (versioned && / [EF] 承認済みバンク · /.test(label)) return "承認済みバンク · 部分演習";
  if (versioned && main.hasAttribute("data-cbt-unified"))
    return /公式|公表過去問/.test(label) ? "公式過去問参照" : "学習教材";
  if (versioned) return "隔離検証用教材";
  if (label.includes("基礎練習")) return "基礎練習";
  if (label.includes("固定模試")) return "固定模試";
  if (label.includes("シャッフル")) return "シャッフル演習";
  return "部分演習";
}

function formatDuration(seconds) {
  const n = Math.max(0, Math.ceil(seconds));
  return Math.floor(n / 60) + "分" + (n % 60 ? n % 60 + "秒" : "");
}

function courseFacts(c) {
  if (!Number.isFinite(c.count)) return "";
  const targets = c.listed === c.graded ? c.graded + "解答欄" :
    "採点 " + c.graded + "欄 / 表示 " + c.listed + "欄";
  return c.count + "大問 · " + targets + " · " + c.maximum + "点 · " + formatDuration(c.seconds);
}

function createDialog(title, style, fill, onClose, invoker = document.activeElement) {
  if (modal) return null;
  const dialog = element("dialog", undefined, document.body);
  if (style) dialog.className = style;
  modal = dialog;
  const bar = element("header", undefined, dialog);
  bar.className = "dialog-bar";
  element("h2", title, bar).id = "dialog-title";
  dialog.setAttribute("aria-labelledby", "dialog-title");
  // Native showModal makes the rest of the document inert. Keep keyboard
  // traversal within the sheet at either end, without altering radio arrows.
  dialog.addEventListener("keydown", event => {
    if (event.key !== "Tab" || event.defaultPrevented) return;
    const controls = [...dialog.querySelectorAll("button, a[href], input, select, textarea, summary, [tabindex]")].
      filter(node => !node.matches(":disabled") && node.tabIndex >= 0 && node.getClientRects().length);
    if (!controls.length) return;
    const first = controls[0], last = controls.at(-1), focused = document.activeElement;
    if ((event.shiftKey && focused === first) || (!event.shiftKey && focused === last)) {
      event.preventDefault();
      (event.shiftKey ? last : first).focus();
    }
  });
  const close = button(bar, "閉じる", () => dialog.close());
  close.autofocus = true;
  const inner = element("div", undefined, dialog);
  inner.className = "dialog-inner";
  dialog.addEventListener("close", () => {
    if (modal === dialog) modal = null;
    dialog.remove();
    // Restore the original control before opening a follow-up sheet, so it
    // inherits the same return target. Never steal focus from a new screen.
    if (invoker?.isConnected && !modal) invoker.focus({preventScroll: true});
    onClose?.();
  }, {once: true});
  fill(inner, dialog);
  dialog.showModal();
  close.focus({preventScroll:true});
  return dialog;
}

function startConfirmation(value, {question = null} = {}) {
  if (busy) return;
  const fixed = typeof value === "number" ? courseList[value] : null;
  createDialog("受験を始める", "sheet", (inner, dialog) => {
    if (fixed) {
      element("h3", fixed.label, inner);
      element("p", courseMode(fixed.label, fixed.versioned) + " · " + courseFacts(fixed), inner);
      if (fixed.optional) element("p", "選択Bは表示された候補から1大問を選びます。", inner);
      if (question) element("p", "新しい受験を開始し、" + questionName({number:question}) + "を表示します。選択Bは受験画面で選べます。", inner);
    } else {
      element("p", ({theory:"理論", power:"電力", law:"法規"})[value.subject] + " · " +
        (value.mode === "unseen" ? "初見優先" : "ランダム") + "の部分演習", inner);
      element("p", "最大" + value.size + "大問。編成結果に応じた制限時間と配点で開始します。", inner);
    }
    element("p", "開始すると計時します。採点結果と解説は提出または締切後に表示します。", inner);
    element("p", fixed?.versioned && main.hasAttribute("data-cbt-unified") ?
      (document.documentElement.dataset.cbtChannel==="guest" ? "問題は公式PDFで確認します。" : "法規は教材に表示された基準日を確認してください。") :
      fixed?.versioned ? (personalMode
      ? "本人専用の学習教材です。法規は表示された基準日を確認してください。"
      : "動作検証専用です。学習用の承認はありません。") : document.querySelector('link[rel="manifest"]')
      ? "AI生成の学習用問題です。" : "本人専用のAI生成練習です。正式承認前の教材です。", inner).className = "secondary";
    button(inner, "開始する", () => {
      if (!dialog.open) return;
      dialog.close();
      open(value, true, {question});
    }, true);
  });
}

function historyRows(parent, rows, title) {
  const section = element("section", undefined, parent);
  const heading = element("h2", title, section);
  heading.tabIndex = -1;
  section.className = "home-section panel";
  if (!rows.length) element("p", "受験履歴はまだありません。", section).className = "secondary";
  for (const item of rows) {
    const line = element("div", undefined, section);
    line.className = "course-row";
    const description = element("div", undefined, line);
    element("h3", item.label, description);
    const date = new Date(item.started * 1000).toLocaleString();
    const status = item.result ? item.result.score + " / " + item.result.maximum + "点" : "中断中・時間は進みます";
    if (study) element("p", studyFormat(item) + (!item.result && item.maximum ? " · " + item.maximum + "点満点" : ""), description).className = "secondary";
    element("p", date + " · " + status, description).className = "course-facts";
    const state=item.retention?.state;
    const statusLabel=state==="removed" ? "復習完了・教材削除済み" : state==="retiring" ? "復習完了・削除処理中" :
      item.available===false ? "復習不可（配信停止）" : state==="pinned" ? "教材を保持中" : "復習可";
    if (study && item.result) element("p",statusLabel,description).className="secondary";
    if (state==="retiring") button(description,"削除処理を再試行",async () => {
      try {await api("material-life",{id:item.id,action:"finish",revision:item.retention.revision}); await home();}
      catch {showMessage("削除完了を確認できません。履歴は保持されています。");}
    });
    if (item.available === false) element("span", item.result ? state ? "成績保持" : "旧版の得点記録" : "再開不可", line);
    else button(line, item.result ? "結果を表示" : "再開", () => open(item.id, false), !item.result);
  }
}

async function home({syncRoute = true, keepMessage = false} = {}) {
  const leavingExam = Boolean(current);
  clearInterval(timer);
  timer = null;
  current = null;
  busy = false;
  if (syncRoute) setRoute(null, true);
  if (!keepMessage) showMessage();
  showScreen(false);
  app.replaceChildren();
  window.scrollTo(0, 0);
  try {
    let loaded;
    let history;
    let subjects;
    let before;
    if (offline) {
      courseList = offline.courses.map(courseMeta);
      const valid = Object.entries(sessions).filter(([, value]) => validSession(value));
      if (valid.length !== Object.keys(sessions).length) showMessage("一部の旧履歴は表示できません。記録は保存領域に残しています。");
      history = valid.reverse().map(([id, item]) => {
        const s = localSession(id);
        return {id, label: s.view.label, started: item.started / 1000, result: s.result};
      });
      subjects = offline.assembly?.subjects;
    } else {
      loaded = await api("courses");
      study = Boolean(studyNav && loaded.study);
      personalMode = loaded.personal === true;
      // Cross-site launches can omit a Strict cookie on the document request.
      // The same-origin catalog determines the mode shown to the user.
      if(loaded.guest===true) document.documentElement.dataset.cbtChannel="guest";
      else delete document.documentElement.dataset.cbtChannel;
      showScreen(false);
      courseList = loaded.courses;
      history = loaded.history;
      subjects = loaded.assembly;
      before = loaded.before;
    }
    if (study) {
      await renderStudy(loaded);
    } else {
      resumeRows(history);
      fixedCourses();
      if (subjects && Object.keys(subjects).length) assemblyPanel(app, subjects);
      historyPanel(history, before);
    }
    if (leavingExam) focusHeading(document.querySelector(".site-head h1"));
  } catch {
    showMessage("一覧を取得できません。通信状態を確認して再試行してください。");
    if (!offline) button(app, "一覧を再取得", () => home());
  }
}

function resumeRows(history) {
  const interrupted = history.filter(s => !s.result && s.available !== false);
  if (interrupted.length) historyRows(app, interrupted, "受験を再開");
}

function fixedCourses(primaryOnHome = false) {
  const listing = element("section", undefined, app);
  listing.className = "home-section panel site-course";
  if (primaryOnHome) listing.classList.add("next-paper");
  element("h2", primaryOnHome ? "次の学習" : study ? "固定模試" : "受験コース", listing);
  if (!courseList.length) {
    element("p", study ? "現在、開始できる固定模試はありません。" : "現在、受験できる教材は登録されていません。", listing);
  }
  const tabs = element("div", undefined, listing);
  tabs.className = "actions filter-row";
  tabs.setAttribute("aria-label", "科目");
  const list = element("ul", undefined, listing);
  list.className = "course-list";
  tabs.hidden = list.hidden = !courseList.length;
  const subjectName = c => (study && studySubjects.get(c.subject)) || c.label.match(/^(理論|電力|法規)/)?.[1] || "操作確認";
  const subjectsInList = [...new Set(courseList.map(subjectName))];
  if (study && subjectTab === null) {
    try {subjectTab = sessionStorage.getItem("denken3.cbt-fixed-subject");} catch { /* storage may be blocked */ }
  }
  subjectTab = subjectsInList.includes(subjectTab) ? subjectTab : subjectsInList[0];
  const subjectButtons = new Map();
  function showCourses() {
    for (const [label, control] of subjectButtons) control.setAttribute("aria-pressed", subjectTab === label);
    list.replaceChildren();
    courseList.forEach((course, index) => {
      const subject = subjectName(course);
      if (subject !== subjectTab) return;
      const li = element("li", undefined, list);
      li.className = "course-row";
      const description = element("div", undefined, li);
      element("h3", course.label, description);
      element("p", (study ? studyFormat(course) : courseMode(course.label, course.versioned)) + " · " + courseFacts(course), description).className = "course-facts";
      if (course.note) element("p", course.note, description).className = "secondary";
      if (study && course.available === false) element("span", "保留・開始不可", li);
      else button(li, "開始", () => startConfirmation(index), true).setAttribute("aria-label", course.label + " 開始");
    });
  }
  for (const label of subjectsInList) {
    const control = button(tabs, label, () => {
      subjectTab = label;
      if (study) {
        try {sessionStorage.setItem("denken3.cbt-fixed-subject",label);} catch { /* this screen still works */ }
      }
      showCourses();
    });
    subjectButtons.set(label, control);
  }
  showCourses();
}

function historyPanel(history, before) {
  historyRows(app, history.filter(s => s.result || s.available === false), "受験履歴");
  if (before) {
    const more = button(app, "以前の履歴を表示", async () => {
      more.disabled = true;
      try {
        const page = await api("history?before=" + encodeURIComponent(before));
        if (!more.isConnected) return;
        historyRows(app, page.history, "以前の受験履歴");
        before = page.before;
        if (before) app.append(more);
        else more.remove();
      } catch {
        showMessage("以前の履歴を読み込めません。");
      } finally {
        more.disabled = false;
      }
    });
  }
  if (!offline && before !== undefined && document.documentElement.dataset.cbtChannel!=="guest") historyRecovery();
}

function historyRecovery() {
  const actions = element("div", undefined, app);
  actions.className = "actions";
  button(actions, "履歴の復旧コード", () => createDialog("履歴の復旧コード", "sheet", (inner) => {
    element("p", "ブラウザーのデータを消す前にコードを安全な場所へ控えてください。コードを知っている人は答案と履歴を開けます。", inner);
    const code = element("input", undefined, inner);
    code.readOnly = true;
    code.setAttribute("aria-label", "復旧コード");
    const copy = button(inner, "コードをコピー", async () => {
      code.select();
      try { await navigator.clipboard.writeText(code.value); copy.textContent = "コピー済み"; }
      catch { code.focus(); }
    });
    copy.disabled = true;
    api("recovery-code", {}).then(data => {code.value = data.code; copy.disabled = false;})
      .catch(() => element("p", "コードを取得できません。", inner));
  }));
  button(actions, "復旧コードから履歴を開く", () => createDialog("履歴を復旧する", "sheet", (inner, dialog) => {
    element("p", "控えたコードの履歴に切り替えます。このブラウザーの現在の履歴に戻るには、先に現在のコードを控えてください。", inner);
    const input = element("input", undefined, inner);
    input.type = "password";
    input.autocomplete = "off";
    input.setAttribute("aria-label", "控えた復旧コード");
    const status = element("p", "", inner);
    status.setAttribute("role", "status");
    const restore = button(inner, "履歴を開く", async () => {
      restore.disabled = true;
      try {
        await api("recover", {code: input.value.trim()});
        dialog.close();
        await home();
      } catch {
        status.textContent = "履歴を開けません。コードと通信状態を確認してください。";
        restore.disabled = false;
      }
    }, true);
  }));
}

function assemblyPanel(parent, subjects) {
  const section = element("section", undefined, parent);
  section.className = "home-section panel";
  element("h2", "部分演習を組む", section);
  element("p", "初見優先は閲覧済みの問題・系列を除きます。不足時は対象数を減らし、既見問題で補いません。", section);
  const settings = element("div", undefined, section);
  settings.className = "actions";
  function select(label, values) {
    const wrap = element("label", label + " ", settings);
    const input = element("select", undefined, wrap);
    for (const [value, text] of values) element("option", text, input).value = value;
    return input;
  }
  const subject = select("編成する科目", Object.entries(subjects).map(([key, opt]) => [key, opt.label]));
  const mode = select("方式", [["unseen","初見優先"],["random","ランダム（既見を含む）"]]);
  const size = select("希望問題数", Array.from({length:8}, (_,i) => [i+1,String(i+1)]));
  size.value = "4";
  const supply = element("p", "", section);
  supply.className = "course-facts";
  function showSupply() {
    const available = subjects[subject.value]?.sets?.[1]?.length ?? subjects[subject.value]?.count;
    if (Number.isInteger(available)) supply.textContent = "この科目の編成供給数 " + available + "大問";
  }
  subject.addEventListener("change", showSupply);
  showSupply();
  button(settings, "編成へ", () => startConfirmation({subject:subject.value, mode:mode.value, size:Number(size.value)}), true);
}

async function open(value, start, {restoreRoute = false, question = null} = {}) {
  if (busy) return;
  busy = true;
  saveError = false;
  expiryBlocked = false;
  showMessage();
  try {
    let state;
    if (offline) {
      if (start) {
        let selection;
        if (typeof value === "object") {
          selection = localAssembly(value);
          if (!selection) {
            showMessage("希望条件に合う問題が不足しています。既見の問題を追加せず、今回は開始しません。");
            return;
          }
        } else {
          const course = offline.courses[value];
          const order = course.view.questions.map((_, i) => i);
          if (course.shuffled) {
            for (let i = order.length - 1; i > 0; i--) {
              const j = Math.floor(Math.random() * (i + 1));
              [order[i], order[j]] = [order[j], order[i]];
            }
          }
          selection = {index: value, order, seconds: course.view.seconds};
        }
        const now = Date.now();
        value = String(now) + "-" + Math.random().toString(36).slice(2);
        sessions[value] = {...selection, started: now, deadline: now + selection.seconds * 1000,
          answers: {}, selected: null, flags: [], final: false};
        storeLocal(value);
      }
      state = localSession(value, true);
    } else if (start) {
      const selection = typeof value === "object" ? value : {index: value};
      const intent = JSON.stringify(selection);
      if (!startRequest || startRequest.intent !== intent) {
        const nonce = [...crypto.getRandomValues(new Uint8Array(16))]
          .map(byte => byte.toString(16).padStart(2, "0")).join("");
        startRequest = {intent, nonce};
      }
      let intentBody = selection;
      if (courseList[selection.index]?.versioned) {
        startRequest.plan ??= await api("plans", {...selection,
          index:courseList[selection.index].courseIndex ?? selection.index, request:startRequest.nonce});
        intentBody = {planId:startRequest.plan.planId};
      }
      const requestStarted = Date.now();
      state = await api("start", {...intentBody, request: startRequest.nonce});
      startRequest = null;
      if (state.state === "insufficient") {
        showMessage("希望条件に合う問題が不足しています。既見の問題を追加せず、今回は開始しません。");
        return;
      }
      state.deadline = requestStarted + state.remaining * 1000;
    } else {
      const receivedAt = Date.now();
      state = await api("session", {id: value});
      state.deadline = receivedAt + state.remaining * 1000;
    }
    current = state;
    if (!state.result && !offline && typeof startActivity === "function") startActivity(state);
    if (!state.result && offline && !storageReadable) saveError = true;
    if (!restoreRoute) setRoute(state.id);
    const remembered = rememberedIndex(state.id);
    questionIndex = Number.isInteger(remembered) ? Math.max(0, Math.min(remembered, state.view.questions.length - 1)) : 0;
    if (start && question && !state.result) {
      const target = state.view.questions.findIndex(q => q.optional && q.number === question);
      if (target >= 0) {
        questionIndex = target;
        rememberPosition();
      }
    }
    renderFrame(state.result ? "result" : "exam");
  } catch (e) {
    if (restoreRoute) await home();
    if(start&&["c_set_started","supply_retired"].includes(e?.reasonCode)){
      startRequest=null;
      showMessage(e.reasonCode==="c_set_started"?
        "この改変セットは既に開始されました。別の改変版を選び直してください。":
        "この教材は新規受験を終了しました。開始済みの受験は履歴から開けます。");
      return;
    }
    showMessage("受験を開始または再開できませんでした。通信状態と教材の利用可否を確認してください。");
    if (study && start && (value?.planId || (typeof value === "number" && courseList[value]?.versioned))) {
      // A lost response must replay the same plan and nonce, never start a second attempt.
      createDialog("受験状態を確認", "sheet", (inner, dialog) => {
        element("p", "開始済みの場合は時間が進んでいます。再送で同じ受験を開きます。", inner);
        button(inner, "開始を再送", () => {dialog.close(); open(value, true, {question});}, true);
      });
    }
  } finally {
    busy = false;
    if (current && !current.result) updateCountdown();
  }
}

function refreshSaveStatus() {
  const state = expiryBlocked ? "結果未取得" : saving ? "保存中" : saveError ? "未保存" : "保存済";
  for (const status of document.querySelectorAll("#save-status, .confirm-save-status")) {
    if (status.textContent !== state) status.textContent = state;
    status.dataset.error = String(expiryBlocked || (saveError && !saving));
  }
  if (offline && !saveError && (message.textContent.startsWith("回答を端末に保存できません") ||
      message.textContent.startsWith("未保存の回答"))) showMessage();
  const retry = document.querySelector("#retry-save");
  if (retry) {
    retry.hidden = !saveError && !expiryBlocked;
    retry.disabled = saving;
    if (retry.closest(".cbt-head")) retry.setAttribute("aria-label", expiryBlocked ? "結果を再取得" : "保存を再試行");
  }
}

function snapshot(s) {
  return {id: s.id, answers: {...s.answers}, selected: s.selected, flags: [...(s.flags || [])],
    write_version: s.write_version};
}

// An answer may have reached the server even if its acknowledgement was lost.
// Identical retries keep the original idempotency contract. For a subsequent
// edit or submit, only advance past a single confirmed, identical lost write.
async function reconcileSave(s, next) {
  const sent = s.unconfirmed;
  if (!sent || !Number.isInteger(s.write_version) ||
      (next && JSON.stringify(sent) === JSON.stringify(next))) return;
  const remote = await api("session", {id:s.id});
  if (remote.id !== s.id || remote.result || (remote.write_version !== sent.write_version &&
      (remote.write_version !== sent.write_version + 1 || remote.selected !== sent.selected ||
       JSON.stringify(remote.answers) !== JSON.stringify(sent.answers) ||
       JSON.stringify(remote.flags) !== JSON.stringify(sent.flags))))
    throw Object.assign(new Error("another revision is active"), {status:409});
  s.write_version = remote.write_version;
  delete s.unconfirmed;
}

function queueSave({finalizing = false} = {}) {
  const s = current;
  if (!s) return;
  if (offline) {
    if (s.result && !finalizing) {
      storeLocal(s.id);
    } else {
      const {answers, selected, flags} = snapshot(s);
      sessions[s.id] = {...sessions[s.id], answers, selected, flags};
      storeLocal(s.id);
    }
    refreshSaveStatus();
    return;
  }
  if (s.result || Date.now() >= s.deadline) return;
  const payload = snapshot(s);
  saving = true;
  refreshSaveStatus();
  const task = pending.then(async () => {
    try {
      payload.write_version = s.write_version;
      await reconcileSave(s, payload);
      payload.write_version = s.write_version;
      s.unconfirmed = payload;
      const saved = await api("save", payload);
      // Full and compact Worker replies acknowledge this attempt; a no-op
      // may retain the current version. A malformed reply is not a receipt.
      if (Number.isInteger(payload.write_version) && (saved?.id !== s.id ||
          ![payload.write_version, payload.write_version + 1].includes(saved.write_version)))
        throw new Error("unconfirmed save");
      delete s.unconfirmed;
      if (saved.write_version !== undefined) s.write_version = saved.write_version;
      if (saveError && (message.textContent.startsWith("回答の保存に失敗") ||
          message.textContent.startsWith("未保存の回答"))) showMessage();
      saveError = false;
    } catch (error) {
      saveError = true;
      showMessage(error.status === 409
        ? "回答の保存に失敗しました。別タブの更新や受験状態を確認し、未保存の回答を控えてから再読み込みしてください。"
        : "回答の保存に失敗しました。通信が戻ったら「再試行」を押してください。");
    }
  });
  pending = task;
  task.then(() => {
    if (pending === task) saving = false;
    refreshSaveStatus();
  });
}

function active(q) {
  return !q.optional || q.number === current.selected;
}

function progress() {
  const questions = current.view.questions;
  const graded = questions.filter(active).flatMap(q => q.parts);
  const answered = graded.filter(p => current.answers[p.slot]).length;
  const optional = questions.find(q => q.optional);
  return {answered, total: graded.length, unanswered: graded.length - answered,
    unselected: optional && !current.selected ? optional.parts.length : 0,
    flags: new Set(current.flags || []).size};
}

// Match the announced score sheet and meter before and after the elective
// choice. Pending slots are not yet answerable; keep their status separate.
function answerCount(s) {
  return "回答 " + s.answered + " / " + (s.total + s.unselected) + "欄";
}

function updateProgress() {
  const text = document.querySelector("#unanswered");
  if (!text) return;
  const s = progress();
  text.textContent = "問 " + (questionIndex + 1) + "/" + current.view.questions.length;
  element("span", " · " + answerCount(s), text).className = "cbt-badge";
  if (s.unselected) element("span", " · B未選択", text).className = "cbt-badge";
  const meter = document.querySelector(".cbt-meter");
  if (meter) {
    // An unanswered elective group still has to be selected to finish.
    meter.max = s.total + s.unselected;
    meter.value = s.answered;
  }
  for (const badge of document.querySelectorAll("[data-part-slot]")) {
    const currentBlock = current.view.questions[questionIndex];
    badge.textContent = active(currentBlock) ? current.answers[badge.dataset.partSlot] ? "回答済み" : "未回答" : "採点対象外";
  }
}

function secondsLeft() {
  return Math.max(0, Math.ceil((current.deadline - Date.now()) / 1000));
}

function updateCountdown() {
  const node = document.querySelector("#remaining");
  if (!node || !current || current.result) return;
  const sec = secondsLeft();
  const clock = Math.floor(sec / 60) + ":" + String(sec % 60).padStart(2, "0");
  if (node.textContent !== "残り " + clock) node.textContent = "残り " + clock;
  node.dataset.warning = sec <= 60 ? "urgent" : sec <= 300 ? "soon" : "";
  if (!sec && !busy && !expiryBlocked) finish(true);
}

function canEdit() {
  if (!current || current.result || busy) return false;
  if (Date.now() < current.deadline) return true;
  updateCountdown();
  return false;
}

async function finish(expired) {
  if (!current || current.result || busy) return;
  if (!expired && progress().unselected) return;
  busy = true;
  if (modal?.open) modal.close();
  showMessage();
  try {
    await pending;
    const s = current;
    if (!expired && !offline && typeof activitySample === "function")
      await Promise.race([activitySample(true),new Promise(resolve=>setTimeout(resolve,750))]);
    expired ||= Date.now() >= s.deadline;
    if (offline) {
      sessions[s.id] = {...sessions[s.id], final: true, finished: expired ? s.deadline : Date.now()};
      queueSave({finalizing:true});
      current = localSession(s.id);
    } else {
      const since = Date.now();
      let state;
      try {
        if (!expired && s.unconfirmed) {
          await reconcileSave(s);
          expired = Date.now() >= s.deadline;
        }
        state = await api(expired ? "session" : "submit", expired ? {id:s.id} : snapshot(s));
      } catch (error) {
        state = await api("session", {id:s.id});
        if (!state.result) throw error;
      }
      if (state.result) {
        if (saveError && expired) showMessage("締切までにサーバーに保存された回答で採点しました。");
        saveError = false;
      }
      current = {...state, deadline: since + state.remaining * 1000};
    }
    if (current.result) renderFrame("result");
    else { refreshSaveStatus(); showMessage("サーバーの締切前です。残り時間を同期しました。"); }
  } catch {
    expiryBlocked = expired;
    refreshSaveStatus();
    showMessage(expired ? "締切後の結果を取得できません。通信確認後に結果を再取得してください。" :
      "提出結果を確認できません。通信確認後に再試行してください。");
  } finally {
    busy = false;
  }
}

async function leave(fromBack = false, destination = null) {
  if (busy) {
    if (fromBack && current) setRoute(current.id);
    return;
  }
  busy = true;
  try {
    await pending;
    if (saveError) {
      if (fromBack && current) setRoute(current.id);
      showMessage("未保存の回答があります。ページを離れる前に保存を再試行してください。");
      return;
    }
    if (study && !fromBack && (destination || location.pathname !== "/")) {
      window.history.replaceState({practiceHome:true}, "", destination || "/history");
    }
    await home({syncRoute:!fromBack});
  } finally {
    busy = false;
  }
}

function askLeave() {
  if (current.result) { leave(); return; }
  createDialog("保存して中断", "sheet", (inner, dialog) => {
    element("p", "一覧に戻っても制限時間は進みます。再開すると最後に開いた問題に戻ります。", inner);
    button(inner, "保存して一覧へ", () => {dialog.close(); leave(false, "/history");}, true);
  });
}

function questionName(q) {
  return q.number.startsWith("Q") ? "問" + q.number.slice(1) : "問" + q.number;
}

function moveTo(index) {
  if (index < 0 || index >= current.view.questions.length) return;
  questionIndex = index;
  rememberPosition();
  renderQuestion();
}

function jumpFilter(q, filter) {
  if (filter === "flag") return current.flags?.includes(q.number);
  if (filter === "unanswered") return active(q) && q.parts.some(p => !current.answers[p.slot]);
  if (filter === "wrong") return active(q) && q.parts.some(p => {
    const review = current.review?.[p.slot];
    return review?.chosen && review.chosen !== String(review.correct);
  });
  return true;
}

function questionState(q) {
  const count = q.parts.filter(p => current.answers[p.slot]).length;
  const done = count === q.parts.length;
  let state = done ? "done" : count ? "partial" : "empty";
  let text = done ? "回答済み" : count ? "一部回答" : "未回答";
  if (!active(q)) state = "inactive";
  else if (current.result && q.parts.every(p => current.review?.[p.slot])) {
    if (jumpFilter(q, "wrong")) {
      state = "wrong";
      text = done ? "誤答あり" : "誤答・未回答";
    } else if (done) {
      state = "right";
      text = "正解";
    }
  }
  const route = q.optional ? !current.selected ? "選択B未選択" : active(q) ? "選択B・採点対象" : "選択B・対象外" : "";
  if (!done && count) text += " " + count + "/" + q.parts.length;
  return {state, label: [active(q) ? text : "", route].filter(Boolean).join(" · ")};
}

function showQuestionList(initial = "all", invoker) {
  let selected = initial;
  let targeted = null;
  let end = false;
  createDialog(viewMode === "review" ? "復習一覧" : "問題一覧", "sheet", (inner, dialog) => {
    const s = progress();
    const summary = element("div", undefined, inner);
    summary.className = "jump-summary";
    const stats = element("p", undefined, summary);
    stats.className = "jump-stats";
    const counts = [answerCount(s), "未回答 " + s.unanswered + "欄", "見直し " + s.flags + "問"];
    if (s.unselected) counts.push("選択B未選択 " + s.unselected + "欄");
    for (const text of counts) {
      element("span", text, stats).className = "cbt-badge";
    }
    if (!current.result) button(summary, "終了確認へ", () => {end = true; dialog.close();});
    const filters = element("div", undefined, inner);
    filters.className = "actions filter-row app-segment";
    filters.setAttribute("role", "group");
    filters.setAttribute("aria-label", "問題フィルタ");
    const choices = [["all","全問"],["unanswered","未回答"],["flag","見直し"]];
    if (viewMode === "review") choices.splice(1,0,["wrong","間違い"]);
    const controls = new Map();
    const count = element("span", "", inner);
    count.className = "jump-count";
    count.setAttribute("role", "status");
    const list = element("div", undefined, inner);
    list.className = "jump-grid";
    list.id = "question-jump-list";
    function update() {
      for (const [k, b] of controls) b.setAttribute("aria-pressed", k === selected);
      list.replaceChildren();
      for (const [index, q] of current.view.questions.entries()) {
        if (!jumpFilter(q, selected)) continue;
        const tile = button(list, "", () => {targeted = index; dialog.close();});
        if (index === questionIndex) tile.setAttribute("aria-current", "true");
        const title = element("strong", questionName(q), tile);
        if (index === questionIndex) element("span", "・現在", title).className = "app-sr-only";
        const marked = current.flags?.includes(q.number) || false;
        const {state, label} = questionState(q);
        tile.dataset.state = state;
        tile.dataset.marked = String(marked);
        if (marked) {
          const mark = element("span", "◆", tile);
          mark.className = "jump-mark";
          mark.setAttribute("aria-hidden","true");
        }
        const status = element("small", undefined, tile);
        const lines = [...label.split(" · "), ...(marked ? ["見直し"] : [])];
        for (const [i, text] of lines.entries()) {
          if (i) status.append(" ");
          element("span", text, status);
        }
      }
      count.textContent = controls.get(selected).textContent + "、" + list.childElementCount + "問";
      if (!list.childElementCount) element("p", "該当する問題はありません。", list);
    }
    for (const [k,text] of choices) {
      const toggle = button(filters, text, () => {selected = k; update();});
      toggle.setAttribute("aria-controls", list.id);
      controls.set(k, toggle);
    }
    update();
  }, () => {
    if (!current || viewMode === "result") return false;
    if (targeted !== null) {moveTo(targeted); return true;}
    if (end) {showFinish(); return true;}
    return false;
  }, invoker);
}

function showFinish() {
  if (!canEdit()) return;
  let reopen = null;
  let choose = false;
  createDialog("受験の終了確認", "sheet", (inner,dialog) => {
    const s = progress();
    element("p", "残り " + formatDuration(secondsLeft()) + " · " + answerCount(s), inner);
    const summary = element("p", "未回答 " + s.unanswered + "欄 · 見直し " + s.flags + "問 · ", inner);
    const receipt = element("span", "", summary);
    receipt.className = "confirm-save-status";
    receipt.setAttribute("role", "status");
    refreshSaveStatus();
    if (s.unselected) {
      element("p", "選択Bが未選択です。提出前に選んでください。締切時はB選択枠が無得点になります。", inner).className = "route-panel";
    } else {
      element("p", "提出すると採点が確定します。提出後は回答を変更できません。", inner);
    }
    const actions = element("div", undefined, inner);
    actions.className = "actions";
    button(actions, "受験を続ける", () => dialog.close());
    if (s.unanswered) button(actions, "未回答へ戻る", () => {reopen = "unanswered"; dialog.close();});
    if (s.flags) button(actions, "見直しへ戻る", () => {reopen = "flag"; dialog.close();});
    if (s.unselected) button(actions, "選択Bへ移動", () => {choose = true; dialog.close();}, true);
    else button(actions, "提出して採点", () => finish(false), true);
  }, () => {
    if (!current || current.result || busy) return false;
    if (reopen) {showQuestionList(reopen); return true;}
    if (choose) {moveTo(current.view.questions.findIndex(q => q.optional)); return true;}
    return false;
  });
}

function zoomMedia(node, name, invoker) {
  // Moving (not cloning) the artwork keeps SVG fragment references unique.
  // Preserve the exact reading position even near the end of a long stem.
  const pane = node.closest(".workspace-scroll");
  const before = pane?.scrollTop;
  const left = node.scrollLeft;
  const anchor = document.createComment("media-position");
  node.before(anchor);
  let moved = false;
  const dialog = createDialog(name + "の拡大表示", "zoom", inner => {
    const size = node.getBoundingClientRect();
    const svg = node.querySelector("svg");
    const nativeImage=node.querySelector("img")?.naturalWidth;
    const intrinsic = Math.max(1, nativeImage || svg?.viewBox?.baseVal?.width || node.scrollWidth || size.width);
    const displayRatio = nativeImage || svg?.viewBox?.baseVal?.width > 0 ? intrinsic / Math.max(1, size.width) : 1;
    const tools = element("div", undefined, inner);
    tools.className = "actions zoom-tools";
    tools.setAttribute("role", "group");
    tools.setAttribute("aria-label", "表示倍率");
    const pan = element("div", undefined, inner);
    pan.className = "zoom-pan";
    pan.tabIndex = 0;
    pan.setAttribute("role", "region");
    pan.setAttribute("aria-label", name + "。拡大後はスクロールで範囲を移動できます");
    inner.append(tools);
    const canvas = element("div", undefined, pan);
    canvas.className = "zoom-space";
    const art = element("div", undefined, canvas);
    art.className = "zoom-art";
    const width = Math.max(1, size.width, node.scrollWidth);
    art.style.width = width + "px";
    art.append(node);
    moved = true;
    let scale = 0;
    let fitSelected = false;
    const sizeLabel = element("small", "", tools);
    sizeLabel.setAttribute("role", "status");
    const maxScale = Math.max(5, displayRatio);
    function fitScale() {
      return Math.min(pan.clientWidth / Math.max(width, art.scrollWidth),
        pan.clientHeight / Math.max(1, art.scrollHeight));
    }
    function setScale(next, fit = false) {
      // Anchor zoom to the centre of the visible drawing, not its top-left.
      const x = (pan.scrollLeft + Math.min(pan.clientWidth, canvas.offsetWidth) / 2) / (scale || 1);
      const y = (pan.scrollTop + Math.min(pan.clientHeight, canvas.offsetHeight) / 2) / (scale || 1);
      const minScale = Math.min(.5, fitScale());
      fitSelected = fit;
      scale = Math.min(maxScale, Math.max(minScale, next));
      art.style.transform = "scale(" + scale + ")";
      canvas.style.width = Math.ceil(Math.max(art.scrollWidth, width) * scale) + "px";
      canvas.style.height = Math.ceil(art.scrollHeight * scale) + "px";
      sizeLabel.textContent = Math.round(scale * 100) + "%";
      smaller.setAttribute("aria-disabled", scale <= minScale);
      larger.setAttribute("aria-disabled", scale >= maxScale);
      if (fit) pan.scrollTo(0,0);
      else pan.scrollTo(x * scale - pan.clientWidth / 2, y * scale - pan.clientHeight / 2);
    }
    function step(control, factor) {
      if (control.getAttribute("aria-disabled") !== "true") setScale((scale || 1) * factor);
    }
    const smaller = button(tools, "縮小", () => step(smaller, .8));
    const larger = button(tools, "拡大", () => step(larger, 1.25));
    button(tools, "全体", () => setScale(fitScale(), true));
    button(tools, "原寸", () => setScale(displayRatio));
    // "拡大" should always open at reading size. Fitting a long equation
    // to the phone width can otherwise make it far smaller than in the exam.
    requestAnimationFrame(() => {
      if (!pan.isConnected || scale) return;
      setScale(node.querySelector("math") ? 1.5 : Math.max(1.25, Math.min(displayRatio, 2)));
      pan.scrollLeft = left * scale;
    });
    const resize = new ResizeObserver(() => {
      if (fitSelected && pan.clientWidth && pan.clientHeight) setScale(fitScale(), true);
    });
    resize.observe(pan);
    modal.addEventListener("close", () => resize.disconnect(), {once:true});
  }, () => {
    if (moved) {
      anchor.replaceWith(node);
      node.scrollLeft = left;
      if (pane?.isConnected) pane.scrollTop = before;
    } else anchor.remove();
    return false;
  }, invoker);
  if (!dialog) anchor.remove();
}

function wrapMedia(content, parent, name, goToChoices) {
  const frame = element("div", undefined, parent);
  frame.className = "media-frame";
  const tools = goToChoices ? element("div", undefined, frame) : frame;
  if (goToChoices) {
    tools.className = "question-figure-tools";
    button(tools, current.result ? "選択肢へ" : "回答欄へ", goToChoices);
  }
  frame.append(content);
  const zoom = button(tools, "拡大", event => zoomMedia(content, name, event.currentTarget));
  zoom.setAttribute("aria-label", name + "を拡大");
  zoom.setAttribute("aria-haspopup", "dialog");
}

// Explicitly group only inferred rows on a MathML root. Never reparent
// the required operands of fractions, scripts or other structured elements.
function groupMathRow(math) {
  if (math?.namespaceURI === "http://www.w3.org/1998/Math/MathML" &&
      math.localName === "math" && math.childElementCount > 1) {
    const row = document.createElementNS(math.namespaceURI, "mrow");
    row.append(...math.childNodes);
    math.append(row);
  }
}

function safeMarkup(text, parent, name = "", goToChoices) {
  if (!text) return;
  if (/^https:\/\/www\.shiken\.or\.jp\/chief\/upload\/\d{8}_ch_third_q0[124]\.pdf#page=[1-9]\d?$/.test(text)) {
    const link=element("a","公式問題PDFの "+text.split("#page=")[1]+" ページを開く（別タブ）",parent);
    link.className="study-link"; link.href=text;link.target="_blank";link.rel="noopener noreferrer";
    return;
  }
  const wrapper = element("figure");
  // Official question crops are opaque raster images, never HTML markup.
  if (text.startsWith("data:")) {
    if (text.length > 500000 || !/^data:image\/webp;base64,[A-Za-z0-9+/]+={0,2}$/.test(text)) return;
    const img = element("img", undefined, wrapper);
    img.alt = name || "公表筆記の問題原図";
    img.src = text;
  } else {
    // Only the existing server-validated markup projection reaches this sink.
    wrapper.innerHTML = text;
    groupMathRow(wrapper.firstElementChild);
  }
  if (name) wrapMedia(wrapper, parent, name, goToChoices);
  else parent.append(wrapper);
}

function addTable(p, parent) {
  if (!p.columns.length) return;
  const wrap = element("div");
  wrap.className = "table";
  wrap.tabIndex = 0;
  wrap.setAttribute("role", "region");
  wrap.setAttribute("aria-label", "組合せ表");
  const table = element("table", undefined, wrap);
  const header = element("tr", undefined, element("thead", undefined, table));
  for (const text of ["番号", ...p.columns]) element("th", text, header).scope = "col";
  const body = element("tbody", undefined, table);
  for (const [index, entry] of p.choices.entries()) {
    const row = element("tr", undefined, body);
    element("th", String(index + 1), row).scope = "row";
    for (const cell of entry.cells) element("td", cell, row);
  }
  wrapMedia(wrap, parent, "組合せ表");
}

function answerControls(p, target, enabled) {
  const choices = element("div", undefined, target);
  choices.className = "choice-list";
  let clear;
  for (const [index, entry] of p.choices.entries()) {
    const label = element("label", undefined, choices);
    label.className = enabled ? "choice" : "choice disabled";
    const radio = element("input", undefined, label);
    radio.type = "radio";
    radio.name = p.slot;
    radio.value = String(index + 1);
    radio.disabled = !enabled;
    radio.checked = current.answers[p.slot] === radio.value;
    if (p.columns.length && !entry.math) {
      const cells = p.columns.map((column, i) => column + " " + entry.cells[i]);
      radio.setAttribute("aria-label", [radio.value, ...cells].join("、"));
    }
    const body = element("span", undefined, label);
    body.className = "choice-body";
    element("span", p.columns.length ? radio.value : "(" + radio.value + ")", body).className = "choice-index";
    if (!p.columns.length || entry.math) {
      const text = element("span", p.columns.length ? "" : entry.text, body);
      text.className = "choice-text";
      safeMarkup(entry.math, text);
      const formula = text.querySelector("figure");
      if (formula) {
        formula.tabIndex = 0;
        const name = "選択肢 " + radio.value + " の式";
        formula.setAttribute("aria-label", name);
        // Never put a second action inside the answer's label.
        const zoom = button(choices, name + "を拡大", event => zoomMedia(formula, name, event.currentTarget));
        zoom.className = "choice-zoom";
        zoom.setAttribute("aria-haspopup", "dialog");
      }
    }
    element("span", "✓", label).setAttribute("aria-hidden", "true");
    label.lastElementChild.className = "choice-tick";
    radio.addEventListener("change", () => {
      if (!enabled || !canEdit()) {
        for (const input of choices.querySelectorAll("input")) input.checked = current.answers[p.slot] === input.value;
        return;
      }
      current.answers[p.slot] = radio.value;
      clear.disabled = false;
      updateProgress();
      queueSave();
    });
  }
  if (enabled) {
    clear = button(target, "回答を消す", event => {
      if (!canEdit()) return;
      delete current.answers[p.slot];
      for (const radio of choices.querySelectorAll("input")) radio.checked = false;
      clear.disabled = true;
      if (!event.detail) choices.querySelector("input")?.focus();
      updateProgress();
      queueSave();
    });
    clear.className = "clear-answer";
    clear.disabled = !current.answers[p.slot];
  }
}

// These are separate, already converted display expressions, not HTML fragments
// from a learner. Import only the static MathML grammar used by the converter.
// Never feed raw TeX, surrounding text, or malformed XML into an HTML sink.
function reviewMath(markup, parent, index) {
  const namespace = "http://www.w3.org/1998/Math/MathML";
  const tags = new Set(["math","mrow","mi","mn","mo","mfrac","msqrt","msup","msub","msubsup",
    "mspace","mtext","mover"]);
  const attrs = new Set(["display","stretchy","mathvariant","fence","separator"]);
  function check(node, root = false, depth = 0) {
    if (depth > 64) return false;
    if (node.nodeType === Node.TEXT_NODE) return true;
    if (node.nodeType !== Node.ELEMENT_NODE || node.namespaceURI !== namespace ||
        !tags.has(node.localName) || (node.localName === "math") !== root) return false;
    for (const {name, value} of node.attributes) {
      if (root && name === "xmlns" && value === namespace) continue;
      if (node.localName === "mspace" && name === "width" && /^[0-9](?:\.[0-9]{1,4})?em$/.test(value)) continue;
      if (node.localName === "mo" && name === "form" && ["prefix","infix","postfix"].includes(value)) continue;
      if (!attrs.has(name) || /url|\\/i.test(value)) return false;
    }
    return [...node.childNodes].every(child => check(child, false, depth + 1));
  }
  let math;
  if (typeof markup === "string" && markup.length <= 32768 && !/<[!?]/.test(markup)) {
    const parsed = new DOMParser().parseFromString(markup, "application/xml");
    const root = parsed.documentElement;
    if (root && check(root, true)) math = document.importNode(root, true);
  }
  if (!math) {
    element("p", "式を表示できません。単体の解説でご確認ください。", parent).className = "review-formula-error";
    return;
  }
  const box = element("figure");
  box.className = "review-formula";
  box.setAttribute("aria-label", "計算式 " + (index + 1));
  box.tabIndex = 0;
  groupMathRow(math);
  box.append(math);
  wrapMedia(box, parent, "計算式 " + (index + 1));
}

function renderReview(review, target, points) {
  const details = element("details", undefined, target);
  details.className = "review-details";
  details.open = true;
  const chosen = review.chosen;
  const correct = chosen === String(review.correct);
  element("summary", "解説", details);
  const verdict = element("p", undefined, details);
  verdict.className = "review-summary";
  verdict.dataset.correct = String(correct);
  for (const text of [correct ? "正解" : chosen ? "不正解" : "未回答", "あなたの回答 " + (chosen || "なし"),
    "正答 " + review.correct, (correct ? points : 0) + " / " + points + "点"]) {
    element("span", text, verdict);
  }
  const notes = review.teaching;
  const split = notes?.afterIdea ? 1 : 0;
  for (const line of review.lines.slice(0, split)) element("p", line, details);
  if (Array.isArray(notes?.mathml)) notes.mathml.forEach((markup, i) => reviewMath(markup, details, i));
  else if (notes) element("p", "式のデータを読み込めません。単体の解説でご確認ください。", details).className = "review-formula-error";
  for (const line of review.lines.slice(split)) element("p", line, details);
  if (!review.lines.length) element("p", "この問題の解説は未整備です。", details);
  safeMarkup(review.formula, details, "解説式");
  safeMarkup(review.figure, details, "解説図");
  if (review.rationales.some(Boolean)) {
    element("h3", "選択肢の理由", details);
    const list = element("ol", undefined, details);
    list.className = "reason-list";
    review.rationales.forEach((reason, i) => {
      if (reason) element("li", reason, list).value = i + 1;
    });
  }
  if (notes?.basis) {
    const context = element("section", undefined, details);
    context.className = "review-context";
    element("h3", "根拠・前提", context);
    element("p", notes.basis, context).className = "review-law-basis";
    if (notes.referenceDay) {
      element("p", "この教材の基準日：" + notes.referenceDay, context).className = "review-reference-day";
    }
  }
}

function changeRoute(next) {
  if (!canEdit() || next === current.selected) return;
  const old = current.view.questions.find(q => q.optional && q.number === current.selected);
  function apply() {
    if (!canEdit()) return;
    if (old) for (const p of old.parts) delete current.answers[p.slot];
    current.selected = next;
    queueSave();
    renderQuestion();
  }
  if (!old?.parts.some(p => current.answers[p.slot])) {apply(); return;}
  createDialog("選択Bを変更する", "sheet", (inner, dialog) => {
    element("p", "採点対象を変更すると、これまでの選択Bの回答が消えます。", inner);
    button(inner, "回答を消して変更", () => {dialog.close(); apply();}, true);
  });
}

function showExamTools(event) {
  let action = "";
  createDialog("受験メニュー", "sheet", (inner, dialog) => {
    inner.classList.add("exam-tools");
    button(inner, "回答を保存", () => {dialog.close(); queueSave();});
    button(inner, "保存して中断", () => {action="leave"; dialog.close();});
    button(inner, "終了確認へ", () => {action="submit"; dialog.close();});
  }, () => {
    if (current?.result || viewMode !== "exam") return false;
    if (action === "leave") {askLeave(); return true;}
    if (action === "submit") {showFinish(); return true;}
    return false;
  }, event.currentTarget);
}

function renderQuestion() {
  if (!current || viewMode === "result") return;
  examContent.replaceChildren();
  const q = current.view.questions[questionIndex];
  if (current.versioned && !current.result) {
    const attempt = current, position = questionIndex + 1;
    requestAnimationFrame(() => {
      if (current === attempt && questionIndex + 1 === position && !document.hidden)
        api("viewed", {id:attempt.id, position}).catch(() => {}); // Missing acknowledgement stays unknown.
    });
  }
  const article = element("article", undefined, examContent);
  article.className = "practice-question";
  const title = element("div", undefined, article);
  title.className = "question-head";
  const caption = element("div", undefined, title);
  const heading = element("h2", questionName(q), caption);
  heading.id = "question-heading";
  article.setAttribute("aria-labelledby", heading.id);
  element("p", (q.optional ? "選択B" : q.parts.length === 2 ? "必須B" : "A問題") + " · " +
    q.parts.reduce((n,p) => n + p.points, 0) + "点", caption).className = "question-meta";
  if (!current.result) {
    const actions = element("div", undefined, title);
    actions.className = "question-actions actions";
    const flag = button(actions, "見直し", () => {
      if (!canEdit()) return;
      const marks = new Set(current.flags || []);
      if (marks.has(q.number)) marks.delete(q.number);
      else marks.add(q.number);
      current.flags = [...marks];
      flag.setAttribute("aria-pressed", marks.has(q.number));
      flag.textContent = marks.has(q.number) ? "見直し中" : "見直し";
      queueSave();
    });
    flag.className = "review-flag";
    flag.setAttribute("aria-label", "見直し");
    flag.setAttribute("aria-pressed", current.flags?.includes(q.number) || false);
    flag.textContent = current.flags?.includes(q.number) ? "見直し中" : "見直し";
    button(actions, "メニュー", showExamTools).setAttribute("aria-haspopup", "dialog");
  } else {
    const tools = element("div", undefined, title);
    tools.className = "review-actions actions";
    if (current.flags?.includes(q.number)) element("small", "見直し", tools).className = "flag";
    if (q.parts.some(p => current.review[p.slot])) {
      button(tools, "解説へ", () => {
        // Keep (a)/(b) together, but jump to the first incorrect subpart.
        const details = article.querySelector('.review-summary[data-correct="false"]')?.closest("details")
          || article.querySelector(".review-details");
        if (details) {
          details.open = true;
          focusAt(details.querySelector("summary"));
        }
      });
    }
  }
  if (q.optional) {
    const box = element("div", undefined, article);
    box.className = "route-panel";
    element("p", active(q) ? "選択B・採点対象" : current.selected ? "選択B・採点対象外" : "選択B・未選択", box);
    if (!active(q) && !current.result) button(box, "このB問題を選ぶ", () => changeRoute(q.number));
    if (!active(q) && current.result) {
      element("small", "この受験では選択されていません。", box);
      const index = courseList.findIndex(c => c.label === current.view.label);
      if (index >= 0) button(box, "このB問題で再受験へ", () => startConfirmation(index, {question:q.number}));
    }
  }
  element("p", q.stem, article);
  const partBlocks = [];
  safeMarkup(q.figure, article, "問題図", () => focusAt(partBlocks[0]));
  if (q.parts.length > 1) {
    const links = element("div", undefined, article);
    links.className = "actions";
    q.parts.forEach((p, i) => button(links, "小問 " + p.number, () => focusAt(partBlocks[i])));
  }
  for (const p of q.parts) {
    const target = element("fieldset", undefined, article);
    const label = element("legend", (p.number || "選択肢") + " · " + p.points + "点", target);
    partBlocks.push(label);
    if (q.parts.length > 1) {
      const partActions = element("div", undefined, target);
      partActions.className = "actions";
      if (!current.result) element("small", "", partActions).dataset.partSlot = p.slot;
      button(partActions, "共通問題文へ", () => focusAt(heading));
    }
    if (p.prompt) element("p", p.prompt, target);
    addTable(p, target);
    answerControls(p, target, !current.result && active(q));
    if (current.result && current.review[p.slot]) renderReview(current.review[p.slot], target, p.points);
  }
  if (current.result) {
    const nextWrong = current.view.questions.findIndex((candidate, i) =>
      i > questionIndex && jumpFilter(candidate, "wrong"));
    const actions = element("div", undefined, article);
    actions.className = "review-actions actions";
    button(actions, "問題文へ戻る", () => focusAt(heading));
    if (nextWrong >= 0) button(actions, "次の誤答", () => moveTo(nextWrong), true);
    else if (questionIndex + 1 < current.view.questions.length && jumpFilter(q, "wrong"))
      button(actions, "結果に戻る", () => renderFrame("result"));
  }
  const last = questionIndex + 1 === current.view.questions.length;
  navigatorBar.prev.disabled = questionIndex === 0;
  navigatorBar.next.textContent = last ? current.result ? "結果へ" : "終了確認" : "次へ";
  if (last && !current.result) navigatorBar.next.setAttribute("aria-haspopup", "dialog");
  else navigatorBar.next.removeAttribute("aria-haspopup");
  scrollPane.scrollTop = 0;
  focusHeading(heading);
  updateProgress();
  if (current.result) document.querySelector("#review-position").textContent =
    "復習 · 問 " + (questionIndex + 1) + " / " + current.view.questions.length;
}

function focusAt(node) {
  if (!node) return;
  focusHeading(node);
  node.scrollIntoView({block:"start"});
}

function retentionControls(card,s) {
  const status=element("p",undefined,card);
  status.className="secondary"; status.setAttribute("role","status");
  const controls=element("div",undefined,card);
  controls.className="actions";
  let lock=false;
  const apply=async(action,dialog)=>{
    if(lock || current!==s || (dialog && !dialog.open))return;
    lock=true;
    const revision=s.retention.revision;
    if(dialog)dialog.close();
    status.textContent="保存内容を確認しています。";
    try{
      s.retention=await api("material-life",{id:s.id,action,revision});
      if(current!==s)return;
      if(s.retention.state==="removed"){
        await leave(false,"/history"); return;
      }
      paint();
    }catch{
      if(current===s){
        controls.replaceChildren();
        status.textContent="処理結果を確認できません。別タブや通信状態を確認し、履歴を開き直してください。";
      }
    }finally{lock=false;}
  };
  function paint(){
    controls.replaceChildren();
    const pinned=s.retention.state==="pinned";
    status.textContent=pinned ? "教材を保持中です。削除には保持の解除が必要です。" :
      "復習が済むまでこの回の問題と解説は残ります。";
    button(controls,pinned?"保持を解除":"教材を保持",()=>apply(pinned?"unpin":"keep"));
    if(!pinned)button(controls,"復習を完了",()=>createDialog("復習を完了しますか？","sheet",(inner,dialog)=>{
      element("p",s.view.label,inner);
      element("p","今回生成した問題・図・解説を削除し、同じ回の復習はできなくなります。得点・正誤・学習時間・分野別の記録は残ります。",inner);
      button(inner,"戻る",()=>dialog.close());
      button(inner,"復習を完了して教材を削除",()=>apply("finish",dialog));
    }));
  }
  paint();
}

function renderResult() {
  const {view, result, review} = current;
  const card = element("section", undefined, examContent);
  card.className = "result-card panel";
  const heading = element("h2", "採点結果", card);
  heading.id = "result";
  focusHeading(heading);
  element("p", formalModes && (current.mode||view.mode) ? studyFormat({...current,...view}) : current.empirical ? view.label : courseMode(view.label, current.versioned), card).className = "course-facts";
  element("p", result.score + " / " + result.maximum + "点", card).className = "result-score";
  if (current.empirical) {
    const {displayed,scored,unknown} = current.empirical;
    const summary = (title,part) => {
      element("h3", title, card);
      for (const [code,label] of [["R0","原典一致"],["R1","軽微変更"],["R2","実質改変"],["N","独自作問"]]) {
        const {count,points} = part.counts[code].min;
        const {min,max} = part.bounds[code];
        element("p", label+"："+count+"問・"+points+"点（許容 "+min.count+"〜"+max.count+"問）",card);
      }
    };
    summary("今回の構成（表示全問）",displayed);
    if(scored && current.selected!=null)summary("今回の構成（選択後の採点対象）",scored);
    element("p","観測回の分類未確定は"+unknown+"問。今回の構成は観測の確定値ではなく、独自作問にも類似例があり得ます。",card);
  }
  const values = Object.values(review);
  const correct = values.filter(r => r.chosen === String(r.correct)).length;
  const answered = values.filter(r => r.chosen).length;
  const stats = element("dl", undefined, card);
  stats.className = "result-stats";
  for (const [label,value] of [["回答済み",answered],["未回答",result.unanswered],["正解",correct],["不正解",answered-correct]]) {
    const box = element("div", undefined, stats);
    element("dt",label,box);
    element("dd",value+"欄",box);
  }
  if (current.finished && current.started) element("p","所要時間 " + formatDuration((current.finished-current.started)/1000),card);
  if (result.unselected) element("p","締切までに選択Bが選ばれなかったため、選択枠 " + result.unselected + "欄は無得点です。",card);
  const resultStatus = element("p", "", card);
  resultStatus.id = "save-status";
  resultStatus.setAttribute("role", "status");
  const reviewActions = element("div", undefined, card);
  reviewActions.className = "actions result-actions";
  const retry = button(reviewActions, "保存を再試行", () => queueSave());
  retry.id = "retry-save";
  refreshSaveStatus();
  const firstWrong = view.questions.findIndex(q => jumpFilter(q, "wrong"));
  if (firstWrong >= 0) button(reviewActions, "誤答から復習", () => {
    questionIndex = firstWrong;
    rememberPosition();
    renderFrame("review");
  }, true);
  button(reviewActions, "問題別に復習", () => renderFrame("review"), firstWrong < 0);
  const actions = element("div", undefined, card);
  actions.className = "actions result-links";
  const index = courseList.findIndex(c => c.label === view.label);
  if (index >= 0) button(actions,"再受験へ",() => startConfirmation(index));
  const alternate = view.questions.find(q => q.optional && q.number !== current.selected);
  if (index >= 0 && alternate) {
    button(actions, current.selected ? "別の選択Bで再受験へ" : "選択Bを選んで再受験へ",
      () => startConfirmation(index, {question:alternate.number}));
  }
  if (study) {
    const target = studySubjects.has(current.analysisSubject)
      ? "/analysis?subject="+encodeURIComponent(current.analysisSubject) : "/analysis";
    button(actions,"成績分析へ",() => leave(false, target));
  }
  button(actions,"受験一覧・履歴へ",() => leave());
  if(study && current.retention)retentionControls(card,current);
}

function renderFrame(mode) {
  clearInterval(timer);
  timer = null;
  showScreen(true);
  viewMode = mode;
  app.replaceChildren();
  const frame = element("div", undefined, app);
  frame.className = "cbt-frame";
  frame.dataset.mode = mode;
  const header = element("header", undefined, frame);
  header.className = "cbt-head";
  const row = element("div", undefined, header);
  row.className = "cbt-head-row";
  const modeTitle=formalModes && (current.view.mode||current.mode) ? studyFormat({...current,...current.view}) : "";
  const subject = (study && studySubjects.get(current.analysisSubject || current.view.subject)) ||
    current.view.label.match(/^(理論|電力|法規)/)?.[1];
  const name = element("h1", modeTitle ? [subject, modeTitle].filter(Boolean).join(" · ") : current.view.label, row);
  name.className = "cbt-title";
  name.title = modeTitle ? modeTitle+" · "+current.view.label : current.view.label;
  if (mode === "exam") {
    const clock = element("span", "", row);
    clock.id = "remaining";
    clock.setAttribute("role", "timer");
    clock.setAttribute("aria-label", "残り時間");
    const stats = element("div", undefined, header);
    stats.className = "cbt-head-row";
    element("span", "", stats).id = "unanswered";
    stats.firstElementChild.className = "cbt-progress";
    const status = element("span", "", stats);
    status.id = "save-status";
    status.setAttribute("role", "status");
    const meter = element("progress", undefined, header);
    meter.className = "cbt-meter";
    meter.setAttribute("aria-hidden", "true");
  } else if (mode === "review") {
    element("div", "", header).id = "review-position";
  }
  scrollPane = element("div", undefined, frame);
  scrollPane.className = "workspace-scroll";
  examContent = element("div", undefined, scrollPane);
  const footer = element("nav", undefined, frame);
  footer.setAttribute("aria-label", "受験操作");
  footer.className = "cbt-footer";
  if (mode === "exam") {
    const retry = button(row, "再試行", () => {
      if (expiryBlocked) {expiryBlocked = false; finish(true);}
      else queueSave();
    });
    retry.id = "retry-save";
    row.insertBefore(retry, row.querySelector("#remaining"));
    refreshSaveStatus();
  }
  if (mode === "result") {
    footer.hidden = true;
    renderResult();
    return;
  }
  const prev = button(footer, "前へ", () => moveTo(questionIndex-1));
  const list = button(footer, mode === "review" ? "復習一覧" : "問題一覧", event => showQuestionList("all", event.currentTarget));
  list.setAttribute("aria-haspopup", "dialog");
  const next = button(footer, "次へ", () => {
    if (questionIndex + 1 < current.view.questions.length) moveTo(questionIndex + 1);
    else if (mode === "exam") showFinish();
    else renderFrame("result");
  }, true);
  navigatorBar = {prev, list, next};
  if (mode === "review") {
    const tools = element("div", undefined, examContent);
    tools.className = "actions exam-tools";
    button(tools, "採点結果へ", () => renderFrame("result"));
    button(tools, "受験一覧・履歴へ", () => leave());
    examContent = element("div", undefined, examContent);
  }
  renderQuestion();
  if (mode === "exam") {
    timer = setInterval(updateCountdown, 250);
    updateCountdown();
  }
}

window.addEventListener("beforeunload", event => {
  if (current && (saveError || saving)) {
    event.preventDefault();
    event.returnValue = "";
  }
});
window.addEventListener("popstate", event => {
  if (modal?.open) {
    modal.close();
    if (current) setRoute(current.id);
    return;
  }
  if (current) {
    if (event.state?.practice === current.id) return;
    if (viewMode === "review") {setRoute(current.id); renderFrame("result");}
    else if (event.state?.practice) {
      if (!saveError && !saving && !busy) open(event.state.practice, false, {restoreRoute:true});
      else setRoute(current.id);
    } else leave(true);
  } else if (event.state?.practice) open(event.state.practice, false, {restoreRoute:true});
  else if (study) home({syncRoute:false});
});
document.addEventListener("visibilitychange", () => {if (!document.hidden) updateCountdown();});
if (unifiedEntry) {
  // Browser Back/Forward may restore the previous DOM without requesting HTML.
  // Keep it hidden until the lightweight, uncached scope check succeeds.
  window.addEventListener("pagehide", event => {
    if (event.persisted && entryScope) {
      app.hidden = true;
      // Enlarged figures are temporarily in a native dialog outside #app.
      if (modal) modal.hidden = true;
    }
  });
  window.addEventListener("pageshow", event => {
    if (!event.persisted || !entryScope || entryScopeLost) return;
    api("view-scope").then(() => {
      if (!entryScopeLost) {
        app.hidden = false;
        if (modal) modal.hidden = false;
      }
    })
      .catch(() => {
        if (!entryScopeLost) {
          modal?.close();
          showMessage("接続を確認できません。保存済みの回答を開くには画面を再読み込みしてください。");
        }
      });
  });
}
if (offline) loadLocal();
const resumeRoute = window.history.state?.practice;
if (resumeRoute) {
  if (offline) {
    courseList = offline.courses.map(courseMeta);
    open(resumeRoute,false,{restoreRoute:true});
  } else api("courses").then(data => {
    courseList = data.courses;
    study = Boolean(studyNav && data.study);
  }).catch(() => {})
    .then(() => open(resumeRoute,false,{restoreRoute:true}));
} else {
  home({keepMessage:true});
}
