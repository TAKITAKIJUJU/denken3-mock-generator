"use strict";
const app = document.querySelector("#app");
const message = document.querySelector("#message");
const dataBlock = document.querySelector("#offline");
const offline = dataBlock ? JSON.parse(dataBlock.textContent) : null;
const storageKey = offline && "denken3.personal." + offline.key;
let sessions = {};
let current = null;
let timer = null;
let busy = false;
let pending = Promise.resolve();
let saveError = false;
let saving = false;
let startRequest = null;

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

function safeMarkup(text, parent) {
  if (!text) return;
  const wrapper = element("figure", undefined, parent);
  // Markup in either transport is validated against SVG/MathML allowlists by the builder.
  // This is the only HTML insertion path. User values and all other text use textContent.
  wrapper.innerHTML = text;
}

function loadLocal() {
  try {
    const raw = localStorage.getItem(storageKey);
    if (raw) sessions = JSON.parse(raw);
  } catch {
    showMessage("保存済み履歴を読み込めません。この画面を閉じる前に結果を確認してください。");
  }
}

function storeLocal() {
  try {
    localStorage.setItem(storageKey, JSON.stringify(sessions));
    saveError = false;
    return true;
  } catch {
    saveError = true;
    showMessage("端末に保存できません。回答はこのタブ内にあります。保存を再試行してください。");
    return false;
  }
}

async function api(route, payload) {
  const settings = payload === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)
  };
  const response = await fetch("/api/" + route, {...settings, cache: "no-store"});
  if (!response.ok) throw new Error("attempt operation rejected");
  return response.json();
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
  const route = session.selected;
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

function localSession(id) {
  const s = sessions[id];
  if (!s.final && Date.now() >= s.deadline) {
    s.final = true;
    storeLocal();
  }
  return {id, view: localView(s), selected: s.selected, answers: {...s.answers},
    deadline: s.deadline, flags: [...(s.flags || [])], result: null, ...(s.final ? localOutcome(s) : {})};
}

async function home() {
  clearInterval(timer);
  current = null;
  app.replaceChildren();
  let courses;
  let history;
  let subjects;
  try {
    if (offline) {
      courses = offline.courses;
      history = Object.entries(sessions).reverse().map(([id, item]) => {
        const s = localSession(id);
        return {id, label: s.view.label, started: item.started / 1000, result: s.result};
      });
    } else {
      ({courses, history, assembly: subjects} = await api("courses"));
    }
    if (offline?.assembly) assemblyPanel(app, offline.assembly.subjects);
    if (!offline && subjects && Object.keys(subjects).length) assemblyPanel(app, subjects);
    for (const [index, course] of courses.entries()) {
      const card = element("section", undefined, app);
      element("h2", course.label, card);
      element("p", course.note, card);
      button(card, "開始", () => open(index, true), true).setAttribute("aria-label", course.label + " 開始");
    }
    const past = element("section", undefined, app);
    element("h2", "受験履歴", past);
    if (history.length === 0) element("p", "受験履歴はまだありません。", past);
    for (const item of history) {
      const line = element("p", item.label + " · " + new Date(item.started * 1000).toLocaleString() + " · " +
        (item.result ? item.result.score + " / " + item.result.maximum + "点 " : "途中 "), past);
      if (item.available === false) element("span", "旧版（得点記録のみ）", line);
      else button(line, item.result ? "結果を表示" : "再開", () => open(item.id, false));
    }
  } catch {
    showMessage("受験一覧を取得できません。受験入口を開き直してください。");
  }
}

function assemblyPanel(parent, subjects) {
  const section = element("section", undefined, parent);
  element("h2", "部分演習を組む", section);
  const settings = element("div", undefined, section);
  settings.className = "actions";
  const subjectLabel = element("label", "科目 ", settings);
  const subjectInput = element("select", undefined, subjectLabel);
  for (const [value, subject] of Object.entries(subjects)) element("option", subject.label, subjectInput).value = value;
  const modeLabel = element("label", "方式 ", settings);
  const modeInput = element("select", undefined, modeLabel);
  element("option", "初見優先", modeInput).value = "unseen";
  element("option", "ランダム（既見を含む）", modeInput).value = "random";
  const countLabel = element("label", "希望問題数 ", settings);
  const countInput = element("select", undefined, countLabel);
  for (const i of [1, 2, 3, 4, 5, 6, 7, 8]) element("option", String(i), countInput).value = String(i);
  countInput.value = "4";
  button(settings, "編成して開始", () => open({subject: subjectInput.value, mode: modeInput.value,
    size: Number(countInput.value)}, true), true);
  element("p", "共同作問から別の問題集合を選びます。固定模試の問題は予約し、閲覧した問題と同じ出題系列は初見優先から除外します。", section);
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

async function open(value, start) {
  if (busy) return;
  busy = true;
  saveError = false;
  showMessage();
  try {
    let state;
    if (offline) {
      if (start) {
        let selection;
        if (typeof value === "object") {
          selection = localAssembly(value);
          if (!selection) {
            showMessage("希望条件に合う問題が不足しています。初見優先に既見の問題は追加されません。");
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
        storeLocal();
      }
      state = localSession(value);
    } else {
      if (start) {
        const selection = typeof value === "object" ? value : {index: value};
        const intent = JSON.stringify(selection);
        if (!startRequest || startRequest.intent !== intent) {
          const nonce = [...crypto.getRandomValues(new Uint8Array(16))]
            .map(byte => byte.toString(16).padStart(2, "0")).join("");
          startRequest = {intent, nonce};
        }
        state = await api("start", {...selection, request: startRequest.nonce});
        startRequest = null;
        if (state.state === "insufficient") {
          showMessage("希望条件に合う問題が不足しています。初見優先に既見の問題は追加されません。");
          return;
        }
      } else {
        state = await api("session", {id: value});
      }
      state.deadline = Date.now() + state.remaining * 1000;
    }
    current = state;
    render();
    window.scrollTo(0, 0);
  } catch {
    showMessage("受験を開始または再開できませんでした。");
  } finally {
    busy = false;
  }
}

function refreshSaveStatus() {
  const status = document.querySelector("#save-status");
  if (status) status.textContent = saving ? "保存中…" : saveError ? "未保存の変更があります。" :
    (offline ? "端末に保存済み" : "サーバーに保存済み");
}

function snapshot(s) {
  return {id: s.id, answers: {...s.answers}, selected: s.selected, flags: [...(s.flags || [])],
    write_version: s.write_version};
}

function queueSave() {
  const s = current;
  if (!s) return;
  if (offline) {
    const {answers, selected, flags} = snapshot(s);
    Object.assign(sessions[s.id], {answers, selected, flags});
    storeLocal();
    refreshSaveStatus();
    return;
  }
  if (s.result || Date.now() >= s.deadline) return;
  const payload = snapshot(s);
  saving = true;
  refreshSaveStatus();
  const task = pending.then(async () => {
    try {
      delete payload.write_version;
      if (s.write_version !== undefined) payload.write_version = s.write_version;
      const saved = await api("save", payload);
      if (saved.write_version !== undefined) s.write_version = saved.write_version;
      saveError = false;
    } catch {
      saveError = true;
      showMessage("回答を保存できませんでした。締切前に保存を再試行してください。");
    }
  });
  pending = task;
  task.then(() => {
    if (pending === task) saving = false;
    refreshSaveStatus();
  });
}

async function finish(expired = false) {
  if (!current || current.result || busy) return;
  if (!expired && current.view.questions.some(q => q.optional) && !current.selected) {
    showMessage("採点するB問題を選んでください。");
    document.querySelector("#route-choice")?.focus();
    return;
  }
  busy = true;
  showMessage();
  try {
    await pending;
    const s = current;
    if (offline) {
      sessions[s.id].final = true;
      queueSave();
      current = localSession(s.id);
    } else {
      const state = await api(expired ? "session" : "submit", expired ? {id: s.id} :
        snapshot(s));
      serverUpdate(state);
      if (current.result) {
        if (expired && saveError) showMessage("締切までにサーバーに保存された回答で採点しました。");
        saveError = false;
      }
    }
    if (current.result) {
      render();
      window.scrollTo(0, 0);
      document.querySelector("#result")?.focus();
    }
  } catch {
    showMessage("採点結果を取得できません。接続を確認して履歴から再開してください。");
  } finally {
    busy = false;
  }
}

function serverUpdate(state) {
  current = {...state, deadline: Date.now() + state.remaining * 1000};
}

function active(q) {
  return !q.optional || q.number === current.selected;
}

function progressText() {
  const missing = unanswered();
  return !current.selected && current.view.questions.some(q => q.optional) ?
    "必須の未回答 " + missing + "欄 · 選択B未選択" : "未回答 " + missing + "欄";
}

function unanswered() {
  return current.view.questions.filter(active)
    .flatMap(q => q.parts).filter(p => !current.answers[p.slot]).length;
}

function describeProgress() {
  const node = document.querySelector("#remaining");
  if (!node || !current || current.result) return;
  const sec = Math.max(0, Math.ceil((current.deadline - Date.now()) / 1000));
  node.textContent = "残り " + Math.floor(sec / 60) + "分" + String(sec % 60).padStart(2, "0") + "秒";
  if (sec === 0) {
    clearInterval(timer);
    finish(true);
  }
}

function addTable(p, parent) {
  if (!p.columns.length) return;
  const wrap = element("div", undefined, parent);
  wrap.className = "table";
  wrap.tabIndex = 0;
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
}

function answerControls(p, target, enabled) {
  for (const [index, entry] of p.choices.entries()) {
    const label = element("label", undefined, target);
    label.className = "choice";
    const radio = element("input", undefined, label);
    radio.type = "radio";
    radio.name = p.slot;
    radio.value = String(index + 1);
    radio.disabled = !enabled;
    radio.checked = current.answers[p.slot] === radio.value;
    element("span", p.columns.length ? radio.value : radio.value + "　" + entry.text, label);
    safeMarkup(entry.math, label);
    radio.addEventListener("change", () => {
      current.answers[p.slot] = radio.value;
      document.querySelector("#unanswered").textContent = progressText();
      queueSave();
    });
  }
  if (enabled) button(target, "回答を消す", () => {
    delete current.answers[p.slot];
    for (const radio of target.querySelectorAll("input")) radio.checked = false;
    document.querySelector("#unanswered").textContent = progressText();
    queueSave();
  });
}

function renderReview(review, target) {
  const details = element("details", undefined, target);
  const chosen = review.chosen;
  element("summary", (chosen === String(review.correct) ? "正解" : chosen ? "不正解" : "未回答") +
    " · 正答 " + review.correct + " · 解説", details);
  for (const line of review.lines) element("p", line, details);
  if (!review.lines.length) element("p", "この問題の解説は未整備です。", details);
  safeMarkup(review.formula, details);
  safeMarkup(review.figure, details);
  for (const [index, reason] of review.rationales.entries()) {
    if (reason) element("p", String(index + 1) + "　" + reason, details);
  }
}

function showQuestionList() {
  const overlay = element("dialog", undefined, document.body);
  element("h2", "問題一覧", overlay);
  button(overlay, "閉じる", () => overlay.close());
  const list = element("div", undefined, overlay);
  list.className = "jump-grid";
  for (const [index, q] of current.view.questions.entries()) {
    const filled = q.parts.filter(p => current.answers[p.slot]).length;
    const flag = current.flags?.includes(q.number) ? " · 見直し" : "";
    const text = q.optional && !active(q) ? "B未選択" :
      filled === q.parts.length ? "回答済み" : filled ? "一部回答" : "未回答";
    button(list, questionName(q) + " · " + text + flag, () => {
      overlay.close();
      const heading = document.querySelector("#question-" + index);
      heading.focus({preventScroll:true});
      heading.scrollIntoView({block:"start"});
    });
  }
  overlay.addEventListener("close", () => overlay.remove());
  overlay.showModal();
}

function questionName(q) {
  return q.number.startsWith("Q") ? "問" + q.number.slice(1) : "問" + q.number;
}

function render() {
  app.replaceChildren();
  clearInterval(timer);
  const {view, result} = current;
  element("h2", view.label, app);
  if (view.note) element("p", view.note, app);
  const summary = element("div", undefined, app);
  summary.className = "summary";
  if (result) {
    const score = element("h3", result.score + " / " + result.maximum + "点 · 未回答 " + result.unanswered + "欄", summary);
    score.id = "result";
    score.tabIndex = -1;
    if (result.unselected) element("p", "B問題は未選択で締め切られました。選択Bの" +
      result.unselected + "欄は無得点です。特定のB問題への割当はありません。", summary);
  } else {
    const bar = element("div", undefined, app);
    bar.className = "exam-bar";
    app.insertBefore(bar, summary);
    const progress = element("p", "", bar);
    progress.id = "remaining";
    button(bar, "問題一覧", showQuestionList);
    element("p", progressText(), summary).id = "unanswered";
  }
  const actions = element("div", undefined, summary);
  actions.className = "actions";
  button(actions, result ? "受験一覧・履歴へ" : "保存して一覧へ", async () => {
    await pending;
    if (!saveError) home();
    else showMessage("未保存の回答があります。保存を再試行してください。");
  });
  if (!result || offline) button(actions, "保存を再試行", queueSave);
  if (!result) button(actions, "提出して採点", () => {
    if (window.confirm("受験を終了して採点しますか？　未回答 " + unanswered() + "欄")) finish();
  }, true);
  if (!result && view.questions.some(q => q.optional)) {
    const label = element("label", "採点するB問題 ", actions);
    const choice = element("select", undefined, label);
    choice.id = "route-choice";
    element("option", "選択してください", choice).value = "";
    for (const q of view.questions.filter(q => q.optional)) element("option", q.number, choice).value = q.number;
    choice.value = current.selected || "";
    choice.addEventListener("change", () => {
      const prior = current.selected;
      const next = choice.value || null;
      const old = view.questions.find(q => q.optional && q.number === prior);
      if (old && old.parts.some(p => current.answers[p.slot]) && !window.confirm("選択を変えると、前の選択問題の回答が消えます。変更しますか？")) {
        choice.value = prior;
        return;
      }
      if (old) for (const p of old.parts) delete current.answers[p.slot];
      current.selected = next;
      queueSave();
      render();
      document.querySelector("#route-choice")?.focus();
    });
  }
  const save = element("p", "", summary);
  save.id = "save-status";
  save.setAttribute("role", "status");
  refreshSaveStatus();
  for (const [index, q] of view.questions.entries()) {
    const article = element("article", undefined, app);
    article.className = "practice-question";
    const heading = element("h3", questionName(q) + (q.optional ? "（選択B）" : ""), article);
    heading.id = "question-" + index;
    heading.tabIndex = -1;
    if (!result) {
      const flag = button(article, "見直し", () => {
        const flags = new Set(current.flags || []);
        if (flags.has(q.number)) flags.delete(q.number);
        else flags.add(q.number);
        current.flags = [...flags];
        flag.setAttribute("aria-pressed", flags.has(q.number));
        queueSave();
      });
      flag.className = "review-flag";
      flag.setAttribute("aria-pressed", current.flags?.includes(q.number) || false);
    }
    element("p", q.stem, article);
    safeMarkup(q.figure, article);
    for (const p of q.parts) {
      const target = element("fieldset", undefined, article);
      element("legend", p.number + "　" + p.points + "点", target);
      if (p.prompt) element("p", p.prompt, target);
      addTable(p, target);
      answerControls(p, target, !result && active(q));
      if (result && current.review[p.slot]) renderReview(current.review[p.slot], target);
    }
  }
  if (!result) {
    timer = setInterval(describeProgress, 250);
    describeProgress();
  }
}

window.addEventListener("beforeunload", event => {
  if (current && (saveError || saving)) {
    event.preventDefault();
    event.returnValue = "";
  }
});
if (offline) loadLocal();
home();
