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
  } catch {
    showMessage("端末に保存できません。この画面を開いている間は受験できます。");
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
  return {...base.view, questions: session.order.map((i, n) => ({...base.view.questions[i],
    number: base.shuffled ? String(n + 1) : base.view.questions[i].number}))};
}

function localOutcome(session) {
  const base = offline.courses[session.index];
  const view = localView(session);
  const optional = view.questions.filter(q => q.optional);
  const route = session.selected ?? optional[0]?.number;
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
      if (!q.optional || session.selected === q.number) review[part.slot] = {...key, chosen};
    }
  }
  return {result: {score, maximum: view.maximum, unanswered}, review};
}

function localSession(id) {
  const s = sessions[id];
  if (!s.final && Date.now() >= s.deadline) {
    s.final = true;
    storeLocal();
  }
  return {id, view: localView(s), selected: s.selected, answers: {...s.answers},
    deadline: s.deadline, result: null, ...(s.final ? localOutcome(s) : {})};
}

async function home() {
  clearInterval(timer);
  current = null;
  app.replaceChildren();
  let courses;
  let history;
  try {
    if (offline) {
      courses = offline.courses;
      history = Object.entries(sessions).reverse().map(([id, item]) => {
        const s = localSession(id);
        return {id, label: s.view.label, started: item.started / 1000, result: s.result};
      });
    } else {
      ({courses, history} = await api("courses"));
    }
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
      button(line, item.result ? "結果を表示" : "再開", () => open(item.id, false));
    }
  } catch {
    showMessage("受験一覧を取得できません。受験入口を開き直してください。");
  }
}

async function open(value, start) {
  if (busy) return;
  busy = true;
  showMessage();
  try {
    let state;
    if (offline) {
      if (start) {
        const course = offline.courses[value];
        const order = course.view.questions.map((_, i) => i);
        if (course.shuffled) {
          for (let i = order.length - 1; i > 0; i--) {
            const j = Math.floor(Math.random() * (i + 1));
            [order[i], order[j]] = [order[j], order[i]];
          }
        }
        const now = Date.now();
        value = String(now) + "-" + Math.random().toString(36).slice(2);
        sessions[value] = {index: offline.courses.indexOf(course), order, started: now,
          deadline: now + course.view.seconds * 1000, answers: {}, selected: null, final: false};
        storeLocal();
      }
      state = localSession(value);
    } else {
      state = await api(start ? "start" : "session", start ? {index: value} : {id: value});
      state.deadline = Date.now() + state.remaining * 1000;
    }
    saveError = false;
    current = state;
    render();
    window.scrollTo(0, 0);
  } catch {
    showMessage("受験を開始または再開できませんでした。");
  } finally {
    busy = false;
  }
}

function queueSave() {
  const s = current;
  if (!s || s.result || Date.now() >= s.deadline) return;
  const payload = {id: s.id, answers: {...s.answers}, selected: s.selected};
  if (offline) {
    Object.assign(sessions[s.id], {answers: payload.answers, selected: payload.selected});
    storeLocal();
  } else {
    pending = pending.then(async () => {
      try {
        await api("save", payload);
        saveError = false;
      } catch {
        saveError = true;
        showMessage("回答を保存できませんでした。締切前であれば、接続を確認して回答を選び直してください。");
      }
    });
  }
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
      storeLocal();
      current = localSession(s.id);
    } else {
      const state = await api(expired ? "session" : "submit", expired ? {id: s.id} :
        {id: s.id, answers: s.answers, selected: s.selected});
      serverUpdate(state);
      if (expired && saveError) showMessage("締切までにサーバーに保存された回答で採点しました。");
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
      document.querySelector("#unanswered").textContent = "未回答 " + unanswered() + "欄";
      queueSave();
    });
  }
  if (enabled) button(target, "回答を消す", () => {
    delete current.answers[p.slot];
    for (const radio of target.querySelectorAll("input")) radio.checked = false;
    document.querySelector("#unanswered").textContent = "未回答 " + unanswered() + "欄";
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

function render() {
  app.replaceChildren();
  clearInterval(timer);
  const {view, result} = current;
  element("h2", view.label, app);
  const summary = element("div", undefined, app);
  summary.className = "summary";
  if (result) {
    const score = element("h3", result.score + " / " + result.maximum + "点 · 未回答 " + result.unanswered + "欄", summary);
    score.id = "result";
    score.tabIndex = -1;
  } else {
    const progress = element("p", "", summary);
    progress.id = "remaining";
    element("p", "未回答 " + unanswered() + "欄", summary).id = "unanswered";
  }
  const actions = element("div", undefined, summary);
  actions.className = "actions";
  button(actions, result ? "受験一覧・履歴へ" : "保存して一覧へ", async () => {
    await pending;
    if (!saveError) home();
  });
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
  for (const q of view.questions) {
    const article = element("article", undefined, app);
    const number = q.number;
    element("h3", (number.startsWith("Q") ? "問" + number.slice(1) : "問" + number) +
      (q.optional ? "（選択B）" : ""), article);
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

if (offline) loadLocal();
home();
