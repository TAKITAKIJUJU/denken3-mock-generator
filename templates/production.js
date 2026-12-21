const examProfiles = {
  theory:["理論","90分　A問題70点・B問題30点","問17・18はどちらか一方を選択"],
  power:["電力","90分　A問題70点・B問題30点","全問必須"],
  law:["法規","65分　A問題60点・B問題40点","復習で条文根拠と法令基準日を確認"]
};
const courseKinds = {
  past:"過去問そのまま",annual:"年度別過去問改変模試",
  original:"過去問傾向の自然再現模試",topic:"分野別演習（計算分野特化）"
};
function pastTermRank(course) {
  if (course.term === "second" || /下期/.test(course.label)) return 2;
  if (course.term === "first" || /上期/.test(course.label)) return 1;
  return 0;
}
const picker = {subject:"theory",kind:"past",year:"",topic:""};
function productionCourses(){
  const box=element("section",undefined,app);
  box.className="panel home-section picker";
  element("h2","科目と出題形式",box);
  const group=(label,options,key)=>{
    const row=element("div",undefined,box);
    row.setAttribute("role","group");
    row.setAttribute("aria-label",label);
    for(const [value,name] of options){
      const b=button(row,name,()=>{
        picker[key]=value;
        picker.year=picker.topic="";
        refresh();
      });
      b.dataset[key]=value;
    }
  };
  group("科目",Object.entries(examProfiles).map(([id,[name]])=>[id,name]),"subject");
  const info=element("p",undefined,box);
  group("出題形式",Object.entries(courseKinds),"kind");
  const filter=element("div",undefined,box);
  filter.className="course-filter";
  const results=element("div",undefined,box);
  results.setAttribute("aria-live","polite");
  function refresh(){
    box.querySelectorAll("[role=group] button").forEach(b=>{
      const key=Object.keys(b.dataset)[0];
      b.setAttribute("aria-pressed",String(b.dataset[key]===picker[key]));
    });
    const [name,score,rule]=examProfiles[picker.subject];
    info.textContent=score+(picker.kind==="past" && picker.subject==="law" ? "" : "　"+rule);
    filter.replaceChildren();
    let rows=courseList.map((c,i)=>({...c,i})).filter(c=>c.subject===picker.subject && c.kind===picker.kind);
    function select(title,key,options){
      const label=element("label",title,filter);
      const input=element("select",undefined,label);
      options.forEach(([value,text])=>input.add(new Option(text,value)));
      input.value=picker[key];
      input.onchange=()=>{
        picker[key]=input.value;
        refresh();
        filter.querySelector("select").focus({preventScroll:true});
        if(key==="year" && picker.year) results.scrollIntoView({block:"nearest"});
      };
    }
    const subjectAllRows=rows;
    if(picker.kind==="past"){
      const years=[...new Set(rows.map(r=>r.year))].sort((a,b)=>b-a);
      select("年度","year",[["","全年度"],...years.map(year=>[year,year+"年度"])]);
      if(picker.year) button(filter,"全年度に戻す",()=>{
        picker.year="";
        refresh();
        filter.querySelector("select").focus();
      });
      const histBtn=button(filter,"点数履歴",()=>openPastScoreHistory("all"));
      histBtn.className="past-history-open";
      rows=rows.filter(r=>!picker.year || r.year===+picker.year)
        .sort((a,b)=>b.year-a.year || pastTermRank(b)-pastTermRank(a));
    } else if(picker.kind==="topic" && rows.length){
      select("分野","topic",[["","全分野"],...Array.from(new Set(rows.map(r=>r.topic)),v=>[v,v])]);
    }
    results.replaceChildren();
    const visible=rows.filter(r=>!picker.topic || r.topic===picker.topic);
    element("h3",name+" ｜ "+courseKinds[picker.kind],results);
    if(picker.kind==="past"){
      const partialAllCount=subjectAllRows.filter(r=>!isPastFullSitting(r)).length;
      const fullVisibleCount=visible.filter(isPastFullSitting).length;
      const partialVisibleCount=visible.length-fullVisibleCount;
      const countText=!visible.length?"準備中／0件"
        :partialAllCount>0?"フル "+fullVisibleCount+"件（一部収録 "+partialVisibleCount+"件）"
        :visible.length+"件";
      element("p",countText,results).className="supply";
      element("p",pastReviewNotice,results).className="secondary";
      renderPastSittingGroups(results,name,subjectAllRows,visible,Boolean(picker.year),r=>startConfirmation(r.i));
      ensurePastScoreCache(()=>{if(box.isConnected && picker.kind==="past") refresh();});
    } else {
      element("p",visible.length?visible.length+"件":"準備中／0件",results).className="supply";
      for(const r of visible){
        const row=element("div",undefined,results);
        row.className="course-row";
        const description=element("div",undefined,row);
        element("strong",r.label,description);
        element("p",courseFacts(r),description);
        button(row,"開始",()=>startConfirmation(r.i),true).setAttribute("aria-label",r.label+" 開始");
      }
    }
  }
  refresh();
}

// Treat imported study markup as untrusted, even on a private account.
// Rebuild only inert typography, math and geometry. Never activate URLs.
function importedReview(panels,review){
  const allowed=new Set(("p br b strong em small i sup sub span h2 h3 h4 h5 div section article aside figure figcaption ul ol li details summary table thead tbody tr th td caption pre code blockquote dl dt dd hr " +
    "math semantics mrow mi mn mo ms mtext msup msub msubsup mfrac msqrt mroot mspace mtable mtr mtd mover munder munderover mfenced menclose mstyle mpadded " +
    "svg g line path circle ellipse polygon polyline rect text tspan title desc").split(" "));
  const attrs=new Set("viewBox width height x y x1 y1 x2 y2 cx cy r rx ry d points text-anchor transform font-size font-weight fill stroke stroke-width stroke-dasharray display mathvariant stretchy colspan rowspan".split(" "));
  function append(node,parent){
    if(node.nodeType===3){parent.append(node.data);return;}
    if(node.nodeType!==1 || ["script","style","annotation","iframe","object","template"].includes(node.localName))return;
    let dest=parent;
    if(allowed.has(node.localName)){
      dest=document.createElementNS(node.namespaceURI,node.localName);
      for(const attr of node.attributes){
        if(!attrs.has(attr.name))continue;
        if(["fill","stroke"].includes(attr.name)&&!/^#[0-9a-f]{3,8}$|^[a-z]+$|^rgba?\([\d., %]+\)$/i.test(attr.value))continue;
        dest.setAttribute(attr.name,attr.value);
      }
      parent.append(dest);
    }
    for(const child of node.childNodes)append(child,dest);
  }
  for(const [i,source] of review.tabs.imported.entries()){
    const template=document.createElement("template");
    template.innerHTML=source;
    const box=element("div",undefined,panels[i]);
    box.className="imported-review";
    for(const node of template.content.childNodes)append(node,box);
    for(const svg of box.querySelectorAll("svg")){
      const wrapper=document.createElement("figure");
      svg.replaceWith(wrapper);
      wrapper.append(svg);
      const host=document.createElement("div");
      wrapper.replaceWith(host);
      wrapMedia(wrapper,host,"解説図");
    }
  }
  element("p",review.tabs.conclusion,panels[0]).className="pilot-check";
  const original=element("details",undefined,panels[0]);
  element("summary","元の解説と補足",original);
  return original;
}
