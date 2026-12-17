let pilotCounter = 0;
function pilotPanels(container, review) {
  const prefix = "pilot-" + (++pilotCounter);
  const bar = element("div", undefined, container);
  bar.className = "pilot-bar";
  bar.setAttribute("role","tablist");
  bar.setAttribute("aria-label","解説の読み方");
  const tabs = [], panels = [];
  function select(index, focus) {
    tabs.forEach((t,i)=>{
      t.setAttribute("aria-selected",String(i===index));
      t.tabIndex = i===index ? 0 : -1;
      panels[i].hidden = i!==index;
    });
    if(focus) tabs[index].focus({preventScroll:true});
  }
  ["わかりやすい解説","実戦攻略"].forEach((name,i)=>{
    const tab=element("button",name,bar);
    tab.type="button";
    tab.id=prefix+"-tab-"+i;
    tab.setAttribute("role","tab");
    const panel=element("section",undefined,container);
    panel.className="pilot-panel";
    panel.tabIndex=0;
    panel.id=prefix+"-panel-"+i;
    panel.setAttribute("role","tabpanel");
    panel.setAttribute("aria-labelledby",tab.id);
    tab.setAttribute("aria-controls",panel.id);
    tabs.push(tab);
    panels.push(panel);
    tab.onclick=()=>select(i,false);
    tab.onkeydown=e=>{
      const next={ArrowLeft:1-i,ArrowRight:1-i,Home:0,End:1}[e.key];
      if(typeof next==="number"){e.preventDefault();select(next,true);}
    };
  });
  select(0,false);
  if(review.tabs.imported) return importedReview(panels,review);
  if(!Array.isArray(review.tabs.easy))return structuredReview(panels,review);
  for(const line of review.tabs.easy){
    const step=element("p",line,panels[0]);
    if(/^[A-Za-z]\d* = /.test(line)) step.className="pilot-step";
  }
  safeMarkup(review.formula,panels[0]);
  const [level,route,trap]=review.tabs.tactical;
  element("strong",level,panels[1]).className="pilot-level";
  for(const [title,body] of [["最短ルート",route],["失点注意",trap]]){
    element("h3",title,panels[1]);
    element("p",body,panels[1]);
  }
  // Retain the original worked solution and all existing media. Knowledge
  // rows already repeat the five option reasons in lines, so show them once.
  const original=element("details",undefined,panels[0]);
  element("summary","元の解説",original);
  const reasons=review.rationales;
  if(!review.formula && reasons.every(Boolean)){
    element("h3","各選択肢の根拠",panels[0]);
    const ol=element("ol",undefined,panels[0]);
    reasons.forEach(s=>element("li",s.replace(/^誤り。誤り。/,"誤り。"),ol));
  }
  return original;
}
function cleanVerdict(text){
  return text.replace(/^(正しい|誤り)。(?:\s*(?:正しい|誤り)(?:記述)?。)+/u,"$1。");
}
function structuredReview(panels,review){
  const [easy,fast]=panels;
  const {easy:a,tactical:b}=review.tabs;
  const heading=(p,title)=>element("h3",title,p);
  const line=(p,s)=>element("p",s,p);
  const list=(p,items)=>{
    const ol=element("ol",undefined,p);
    for(const entry of items){
      const li=element("li",entry.action || entry.idea,ol);
      if(entry.math) line(li,entry.math).className="pilot-step";
    }
  };
  heading(easy,"解き方の見通し");
  element("strong",a.goal,easy);
  line(easy,a.originalHint);
  heading(easy,"考え方と途中式");
  list(easy,a.steps);
  if(a.choice_reason.length){
    heading(easy,"選択肢の見分け方");
    list(easy,a.choice_reason.map(s=>({action:cleanVerdict(s)})));
  }
  heading(easy,"結論と検算");
  line(easy,a.conclusion);
  safeMarkup(review.formula,easy);
  for(const check of a.checks) line(easy,check).className="pilot-check";
  element("strong",b.priority,fast).className="pilot-level";
  heading(fast,"① 最初に見るところ");
  b.first_glance_cues.forEach(s=>line(fast,s));
  heading(fast,"② 最短手順");
  list(fast,b.combat_steps);
  b.what_you_can_ignore.forEach(s=>line(fast,"省ける計算　"+s).className="pilot-check");
  heading(fast,"③ 成立条件と落とし穴");
  line(fast,b.conditions_and_risks.valid_conditions);
  line(fast,"注意　"+b.conditions_and_risks.error_risks).className="pilot-risk";
  if(b.fallback_if_blocked)line(fast,"迷ったら　"+b.fallback_if_blocked);
  heading(fast,"④ 初見の類題に使う");
  line(fast,b.transfer_to_unseen);
  const original=element("details",undefined,easy);
  element("summary","元の解説と補足",original);
  return original;
}
