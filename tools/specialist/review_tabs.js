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
