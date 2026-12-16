"""Install the reading canvas on the pinned JS; keep transport and scoring untouched."""
def transform(body: str) -> str:
    def span(start, end, value):
        nonlocal body
        if body.count(start) != 1:
            raise ValueError(f"Missing or duplicate UI anchor: {start}")
        a = body.index(start)
        b = body.index(end, a + len(start))
        body = body[:a] + value + body[b:]

    def one(anchor, value):
        nonlocal body
        if body.count(anchor) != 1:
            raise ValueError(f"Missing or duplicate UI anchor: {anchor}")
        body = body.replace(anchor, value, 1)

    # A display-only symbol catalogue. Never insert variable markup from an item.
    one("function showQuestionList(", r'''function examIcon(key) {
  const strokes = {
    menu: "M4 6h16M4 12h16M4 18h16",
    flag: "M6 21V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v16l-6-4-6 4Z",
    check: "M4 12.5 9 17l11-11",
    back: "M15 5l-7 7 7 7",
    map: "M3 4h3v3H3zM3 11h3v3H3zM3 18h3v3H3zM10 5.5h11M10 12.5h11M10 19.5h11",
    zoom: "M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0ZM16 16l5 5M7.5 10.5h6M10.5 7.5v6"
  };
  const ns = "http://www.w3.org/2000/svg";
  const icon = document.createElementNS(ns,"svg");
  const path = document.createElementNS(ns,"path");
  icon.setAttribute("class","z-icon");
  icon.setAttribute("viewBox","0 0 24 24");
  icon.setAttribute("aria-hidden","true");
  icon.setAttribute("focusable","false");
  icon.setAttribute("fill","none");
  icon.setAttribute("stroke","currentColor");
  icon.setAttribute("stroke-width","1.8");
  icon.setAttribute("stroke-linejoin","round");
  icon.setAttribute("stroke-linecap","round");
  path.setAttribute("d",strokes[key]);
  icon.append(path);
  return icon;
}

function examPart(q) {
  return q.optional ? "選択B" : q.parts.length > 1 ? "必須B" : "A問題";
}

function showQuestionList(''')
    # Preserve original sequence even for alternating part types in a mixed drill.
    span('    const count = element("span", "", inner);', '    for (const [k,text] of choices) {', '''    const count = element("span", "", inner);
    count.className = "jump-count z-sr";
    count.setAttribute("role", "status");
    const list = element("div", undefined, inner);
    list.className = "jump-grid";
    list.id = "question-jump-list";
    function update() {
      for (const [k, b] of controls) b.setAttribute("aria-pressed", k === selected);
      list.replaceChildren();
      let bucket, previous, shown = 0;
      current.view.questions.forEach((q,index) => {
        if (!jumpFilter(q,selected)) return;
        const part = examPart(q);
        if (previous !== part) {
          const group = element("section",undefined,list);
          group.className = "z-map-group";
          const heading = element("h3",part,group);
          heading.id = "jump-section-"+index;
          group.setAttribute("aria-labelledby",heading.id);
          bucket = element("div",undefined,group);
          bucket.className = "z-map-tiles";
          bucket.dataset.elective = String(!!q.optional);
          previous = part;
        }
        const tile = button(bucket, "", () => {targeted = index; dialog.close();});
        const marked = !!current.flags?.includes(q.number);
        const {state,label} = questionState(q);
        tile.dataset.state = state;
        tile.dataset.marked = String(marked);
        if (index === questionIndex) tile.setAttribute("aria-current","true");
        element("strong",questionName(q),tile);
        if (marked) {
          const mark = element("span",undefined,tile);
          mark.className = "jump-mark";
          mark.append(examIcon("flag"));
        }
        const detail = element("small",undefined,tile);
        for (const token of label.split(" · ")) {
          element("span",token.replace(/^選択B・?/,""),detail);
        }
        const description = [questionName(q), label, marked ? "見直し" : "",
          index === questionIndex ? "現在" : ""];
        tile.setAttribute("aria-label",description.filter(Boolean).join("、"));
        shown++;
      });
      count.textContent = controls.get(selected).textContent + "、" + shown + "問";
      if (!shown) element("p", "該当する問題はありません。", list);
    }
''')

    one('  frame.className = "media-frame";', '''  frame.className = "media-frame";
  if (content.localName === "figure") {
    content.tabIndex = 0;
    content.setAttribute("role","region");
    content.setAttribute("aria-label",name);
  }''')
    # A number marks each response; media controls are siblings, not hit targets
    # inside labels. Keep the native radio grouping and answer events.
    span('  choices.className = "choice-list";', '    radio.addEventListener("change",', '''  choices.className = "choice-list";
  const matrix = p.columns.length && p.choices.every(option => !option.math);
  if (matrix) choices.classList.add("z-matrix");
  let clear;
  for (const [index, entry] of p.choices.entries()) {
    const lane = element("div",undefined,choices);
    lane.className = "z-answer";
    const label = element("label",undefined,lane);
    label.className = enabled ? "choice" : "choice disabled";
    const radio = element("input",undefined,label);
    radio.type = "radio";
    radio.name = p.slot;
    radio.value = String(index + 1);
    radio.disabled = !enabled;
    radio.checked = current.answers[p.slot] === radio.value;
    const body = element("span",undefined,label);
    body.className = "choice-body";
    element("span",radio.value,body).className = "choice-index";
    if (p.columns.length && !entry.math) {
      const cells = p.columns.map((column, i) => column + " " + entry.cells[i]);
      radio.setAttribute("aria-label", [radio.value, ...cells].join("、"));
    } else {
      const text = element("span",p.columns.length ? "" : entry.text,body);
      text.className = "choice-text";
      safeMarkup(entry.math,text);
      const formula = text.querySelector("figure");
      if (formula) {
        formula.tabIndex = 0;
        const name = "選択肢 " + radio.value + " の式";
        formula.setAttribute("aria-label",name);
        const zoom = button(lane,"",event => zoomMedia(formula,name,event.currentTarget));
        zoom.className = "choice-zoom";
        zoom.setAttribute("aria-label",name + "を拡大");
        zoom.setAttribute("aria-haspopup","dialog");
        zoom.append(examIcon("zoom"));
      }
    }
    const tick = element("span",undefined,label);
    tick.className = "choice-tick";
    tick.setAttribute("aria-hidden","true");
    tick.append(examIcon("check"));
''')
    # Show identity in the sheet instead of repeating a large course title on
    # every screen. Saving, submit timing, selection and B replacement stay native.
    one('    inner.classList.add("exam-tools");', '''    inner.classList.add("exam-tools");
    element("p",current.view.label,inner).className = "course-facts";''')
    span('  const title = element("div", undefined, article);','  } else {\n    const tools = element("div", undefined, title);','''  const title = element("header",undefined,article);
  title.className = "question-head";
  const heading = element("h2",questionName(q),title);
  heading.id = "question-heading";
  article.setAttribute("aria-labelledby",heading.id);
  const points = q.parts.reduce((sum,part) => sum + part.points,0);
  element("span",examPart(q)+" · "+points+"点",title).className = "question-meta";
  if (!current.result) {
    const flag = button(title,"",() => {
      if (!canEdit()) return;
      const marks = new Set(current.flags || []);
      if (marks.has(q.number)) marks.delete(q.number);
      else marks.add(q.number);
      current.flags = [...marks];
      displayMark();
      queueSave();
    });
    flag.className = "review-flag";
    flag.setAttribute("aria-label","見直し");
    flag.append(examIcon("flag"));
    const caption = element("span",undefined,flag);
    function displayMark() {
      const marked = !!current.flags?.includes(q.number);
      flag.setAttribute("aria-pressed",String(marked));
      caption.textContent = marked ? "見直し中" : "見直し";
    }
    displayMark();
''')
    one('    links.className = "actions";\n    q.parts.forEach','    links.className = "actions z-part-links";\n    q.parts.forEach')
    one('      partActions.className = "actions";','      partActions.className = "actions z-part-tools";')
    one('  const last = questionIndex + 1 === current.view.questions.length;', '''  if (current.result) {
    const link = button(article,"受験一覧・履歴へ",() => leave());
    link.className = "z-leave-review";
  }
  const last = questionIndex + 1 === current.view.questions.length;''')

    # A grade is available only after the existing receipt has been verified.
    # Do not infer a pass threshold, a correct key, or a law policy here.
    span('  card.className = "result-card panel";', '  if (current.empirical) {', '''  card.className = "result-card";
  const score = element("header",undefined,card);
  score.className = "z-score";
  const heading = element("h2","採点結果",score);
  heading.id = "result";
  focusHeading(heading);
  const facts = formalModes && (current.mode||view.mode) ? studyFormat({...current,...view}) :
    current.empirical ? view.label : courseMode(view.label, current.versioned);
  if (facts && !app.querySelector(".cbt-title").textContent.includes(facts))
    element("p",facts,score).className = "course-facts";
  const tally = element("p",undefined,score);
  tally.className = "result-score";
  element("strong",result.score,tally);
  element("small"," / " + result.maximum + "点",tally);
  const scale = element("progress",undefined,score);
  scale.className = "z-score-meter";
  scale.max = result.maximum;
  scale.value = result.score;
  scale.setAttribute("aria-hidden","true");
''')
    one('  actions.className = "actions result-links";','''  actions.className = "actions result-links";
  const map = element("section");
  map.className = "z-outcome";
  element("h3","問題ごとの振り返り",map);
  const track = element("div",undefined,map);
  track.className = "z-outcome-track";
  for (const [index,q] of view.questions.entries()) {
    const {state,label} = questionState(q);
    const tile = button(track,"",() => {
      questionIndex = index;
      rememberPosition();
      renderFrame("review");
    });
    tile.dataset.state = state;
    const title = questionName(q);
    tile.setAttribute("aria-label",title+"、"+label+"を復習");
    element("strong",title.replace(/^問/,""),tile);
    const status = {right:"○",wrong:"×",partial:"一部",empty:"未",inactive:"−",done:"済"};
    element("small",status[state],tile);
  }
  actions.before(map);''')

    span('  const header = element("header", undefined, frame);','  renderQuestion();\n  if (mode === "exam") {','''  const header = element("header",undefined,frame);
  header.className = "cbt-head";
  const session = element("div",undefined,header);
  session.className = "z-session";
  const modeTitle = formalModes && (current.view.mode||current.mode) ? studyFormat({...current,...current.view}) : "";
  const subject = (study && studySubjects.get(current.analysisSubject || current.view.subject)) ||
    current.view.label.match(/^(理論|電力|法規)/)?.[1];
  const name = element("h1",modeTitle ? [subject,modeTitle].filter(Boolean).join(" · ") : current.view.label,session);
  name.className = mode === "result" ? "cbt-title" : "cbt-title z-sr";
  name.title = modeTitle ? modeTitle+" · "+current.view.label : current.view.label;
  if (mode === "exam") {
    const clock = element("span","",session);
    clock.id = "remaining";
    clock.setAttribute("role","timer");
    clock.setAttribute("aria-label","残り時間");
    const status = element("span","",session);
    status.id = "save-status";
    status.setAttribute("role","status");
    const retry = button(session,"再試行",() => {
      if (expiryBlocked) {expiryBlocked = false; finish(true);}
      else queueSave();
    });
    retry.id = "retry-save";
    const menu = button(session,"",showExamTools);
    menu.className = "z-menu";
    menu.setAttribute("aria-label","メニュー");
    menu.setAttribute("aria-haspopup","dialog");
    menu.append(examIcon("menu"));
    const meter = element("progress",undefined,header);
    meter.className = "cbt-meter";
    meter.setAttribute("aria-hidden","true");
    refreshSaveStatus();
  } else if (mode === "review") {
    element("span","",session).id = "review-position";
    button(session,"採点結果へ",() => renderFrame("result")).className = "z-return";
  }
  scrollPane = element("div",undefined,frame);
  scrollPane.className = "workspace-scroll";
  examContent = element("div",undefined,scrollPane);
  examContent.className = "z-document";
  if (mode === "result") {
    renderResult();
    return;
  }
  const footer = element("nav",undefined,frame);
  footer.className = "cbt-footer";
  footer.setAttribute("aria-label",mode === "review" ? "復習操作" : "受験操作");
  if (mode === "exam") {
    const line = element("div",undefined,footer);
    line.className = "z-progress-line";
    const progressLabel = element("span","",line);
    progressLabel.className = "cbt-progress";
    progressLabel.id = "unanswered";
  }
  const rail = element("div",undefined,footer);
  rail.className = "z-controls";
  const prev = button(rail,"前へ",() => moveTo(questionIndex-1));
  prev.prepend(examIcon("back"));
  const list = button(rail,mode === "review" ? "復習一覧" : "問題一覧",
    event => showQuestionList("all",event.currentTarget));
  list.prepend(examIcon("map"));
  list.setAttribute("aria-haspopup","dialog");
  const next = button(rail,"次へ",() => {
    if (questionIndex + 1 < current.view.questions.length) moveTo(questionIndex + 1);
    else if (mode === "exam") showFinish();
    else renderFrame("result");
  },true);
  navigatorBar = {prev,list,next};
''')
    return body
