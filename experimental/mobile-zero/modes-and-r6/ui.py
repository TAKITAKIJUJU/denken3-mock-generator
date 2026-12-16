"""Isolated CBT previews: mode-first home and subject switch for real papers.
Do not relabel or write stored modes, gain a new access scope, or forward tokens.
"""
CSS = """
.z-modes { padding-top: .25rem }
.z-modes details { border-block-end: 1px solid var(--rule) }
.z-modes summary,.z-other {
  display: grid; grid-template-columns: auto minmax(0,1fr) auto;
  align-items: center; gap: .7rem; min-height: 62px;
  list-style: none; padding-block: .65rem; letter-spacing: -.01em;
}
.z-modes summary::-webkit-details-marker { display: none }
.z-modes summary b { font: 650 1.18rem/1 var(--digits); width: 1.2rem; color: var(--signal) }
.z-modes summary small { color: var(--muted); font: 500 var(--fine)/1.5 inherit }
.z-modes details p { margin: 0 0 .9rem 1.9rem; color: var(--muted); font-size: var(--small) }
.z-other {
  margin-top: 1.25rem; background: var(--ink); color: var(--paper);
  grid-template-columns: minmax(0,1fr) auto; padding: .95rem 1.1rem;
  border-radius: 10px; text-decoration: none;
}
.z-other strong { font-size: 1.12rem; display: block }
.z-other small { display: block; margin-top: .2rem; font-size: var(--fine) }
[data-design=pace] .z-other { background: var(--signal); border-radius: 16px }
[data-design=marks] .z-other { border-radius: 3px }
[data-design=marks] .z-modes details { border-bottom-style: dashed }
.z-subjects { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); margin-block: .9rem .65rem }
.z-subjects > * {
  display: grid; place-items: center; min-height: var(--touch);
  border-bottom: 1px solid var(--rule); text-decoration: none; color: var(--muted);
}
.z-subjects [aria-current] { color: var(--signal); font-weight: 700; border-bottom: 3px solid }
@media (max-width:350px) {
  .z-modes summary { column-gap: .4rem; font-size: var(--small) }
}
""".replace("font: 500 var(--fine)/1.5 inherit","font-size: var(--fine); font-weight: 500")
_MENU = r'''
// Isolated practice: a paper is not annual adaptation A or original mock B.
// Preserve the wire IDs used by old test records, not the old home labels.
function studyModeMenu(data) {
  const modes=element("nav",undefined,app);
  modes.className="z-shelf z-modes";
  modes.setAttribute("aria-label","学習モード");
  element("h2","学習モード",modes);
  for (const [id,title,intent] of [
    ["A","年度別過去問改変模試","過去問の条件などを変えた年度別の模試です。"],
    ["B","完全オリジナル模試","本試験の構成に沿ったオリジナル問題に挑みます。"],
    ["C","分野別演習","科目と分野を絞って練習します。"],
    ["D","弱点補強演習","成績から見つけた弱点を重点的に練習します。"]
  ]) {
    const item=element("details",undefined,modes);
    item.name="preview-mode";
    const line=element("summary",undefined,item);
    element("b",id,line);
    element("span",title,line);
    element("small","準備中",line);
    element("p",intent+"このプレビューには教材が未登録です。",item);
  }
  if (!data.hold && courseList.some(c=>c.available!==false)) {
    const link=studyLink(modes,undefined,"/mock");
    link.className="z-other";
    const text=element("span",undefined,link);
    element("strong","その他の模試",text);
    element("small","@PAPERS@",text);
    zStroke(link,"M4 12h16m-7-7 7 7-7 7","z-chevron");
  } else studyNote(modes,"その他の模試は現在開始できません。");
  if(data.history.some(item=>item.result))studyLink(modes,"弱点候補を確認","/analysis#weakness");
}
'''
_SWITCH = r'''
function previewSubjects(parent,path) {
  const match=/^\/test\/(zero|[123])(?:\/(power|law))?\/?$/.exec(location.pathname);
  if (!match || !["/mock","/history","/analysis"].includes(path)) return;
  const nav=element("nav",undefined,parent);
  nav.className="z-subjects";
  nav.setAttribute("aria-label","科目を選ぶ");
  for(const [subject,name] of studySubjects) {
    const current=subject===(match[2]||"theory");
    const tab=element(current?"span":"a",name,nav);
    if(current)tab.setAttribute("aria-current","page");
    else tab.href="/test/"+match[1]+"/"+(subject==="theory"?"":subject+"/")+"#"+path;
  }
}
'''
def transform(script,all_subjects=False):
    def once(a,b):
        nonlocal script
        assert script.count(a)==1, (a[:80],script.count(a))
        script=script.replace(a,b,1)
    def block(a,b,replacement):
        nonlocal script
        i=script.index(a)
        j=script.index(b,i)
        script=script[:i]+replacement+script[j:]
    synthetic='d3.rich-cbt.link' in script
    triple=all_subjects and not synthetic
    desc=("操作確認用の合成模試" if synthetic else
          "筆記過去問 · 理論・電力・法規" if triple else "筆記過去問 · 理論")
    if not synthetic:
        once('"令和6年度上期・理論（筆記）の原典再組版です。記録はこのブラウザ内のみ。";',
             'target(location.hash.slice(1)).pathname==="/" ? "操作確認版 · 記録はこのブラウザ内のみ" :\n'
             '        "令和6年度上期・理論（筆記）の原典再組版です。記録はこのブラウザ内のみ。";')
    block('function studyModeMenu(', 'function renderStudy(',
          _MENU.replace('@PAPERS@',desc)+(_SWITCH if triple else '')+'\n')
    block('  if (path === "/analysis") return studyAnalysis(data);',
          '  if (!data.hold && (path === "/" || path === "/mock"', 
          '  if (path === "/") return studyModeMenu(data);\n'
          +('  if (path === "/history" || path === "/analysis") previewSubjects(app,path);\n' if triple else '')
          +'  if (path === "/analysis") return studyAnalysis(data);\n'
           '  if (path === "/history") resumeRows(data.history);\n'
           '  if (path === "/mock" && !data.hold && courseList.length) return fixedCourses();\n')
    block('// A copper winding, drawn procedurally.', 'function zSubject(course)', '')
    block('function zFeature(index)', '  const shelf = element("section",undefined,app);',
          'function fixedCourses() {\n')
    once('  element("h2",study ? "模試を選ぶ" : "受験コース",shelf);',
         '  element("h2",study ? "その他の模試" : "受験コース",shelf);'
         + ('\n  previewSubjects(shelf,"/mock");' if triple else ''))
    return script
