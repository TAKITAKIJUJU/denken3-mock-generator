const examProfiles = {
  theory:["理論","90分　A問題70点・B問題30点","問17・18はどちらか一方を選択"],
  power:["電力","90分　A問題70点・B問題30点","全問必須"],
  law:["法規","65分　A問題60点・B問題40点","復習で条文根拠と法令基準日を確認"]
};
const topicRetired = typeof cp23RetireTopic !== "undefined" && cp23RetireTopic === true;
const courseKinds = {
  past:"過去問そのまま",
  original:topicRetired ? "オリジナル模試" : "過去問傾向の自然再現模試",
  ...(!topicRetired ? {topic:"分野別演習（計算分野特化）"} : {})
};
function pastTermRank(course) {
  if (course.term === "second" || /下期/.test(course.label)) return 2;
  if (course.term === "first" || /上期/.test(course.label)) return 1;
  return 0;
}
const picker = {subject:"theory",kind:"past",year:"",topic:""};
// Only consume form descriptors explicitly announced by the authenticated
// Worker. A generator's presence, a history row, or a local seed is not stock.
function productionCatalogCourses(data){
  const base=topicRetired ? data.courses.filter(r=>["past","original"].includes(r.kind)) : data.courses;
  if(data.personal!==true || data.guest || !(Array.isArray(data.ownerNaturalForms)||Array.isArray(data.ownerPracticeSets))) return base;
  const seen=new Set(),forms=[];
  for(const r of topicRetired ? [] : data.ownerPracticeSets??[]){
    if(r?.variant!=="owner-calculation-v1"||r.kind!=="topic"||!Object.hasOwn(examProfiles,r.subject)||
       !Number.isSafeInteger(r.form)||r.form<1||r.form>48||r.count!==5||!r.topic||!r.label||seen.has(r.form))continue;
    seen.add(r.form);
    forms.push({...r,versioned:true,available:true,ownerPracticeForm:r.form});
  }
  for(const r of data.ownerNaturalForms??[]){
    const v26=r?.variant==="natural-mock-v26";
    if(!r || !(v26?["theory","power","law"]:["theory","power"]).includes(r.subject) || r.kind!=="original" ||
       (!v26&&r.variant!==undefined) ||
       !Number.isSafeInteger(r.form) || r.form<1 || typeof r.label!=="string" || !r.label.trim() ||
       r.available===false || !["count","listed","graded","maximum","seconds"].every(k=>Number.isSafeInteger(r[k])&&r[k]>0))
      continue;
    const id=r.subject+":"+r.form;
    if(seen.has(id)) continue;
    seen.add(id);
    forms.push({label:r.label,kind:"original",subject:r.subject,count:r.count,listed:r.listed,graded:r.graded,
      maximum:r.maximum,seconds:r.seconds,optional:r.optional,versioned:true,available:true,ownerNaturalForm:r.form,
      ownerNaturalVariant:v26?"natural-mock-v26":"original-mock-v1"});
  }
  return base.concat(forms);
}
// Count only offers returned for this session, never the fixed-pack inventory,
// retired versions, history, or unpublished manifests. count = large questions;
// listed = displayed answer slots (including both optional B routes).
function courseStock(kind,rows){
  if(kind==="past"){
    const known=rows.filter(r=>Number.isInteger(r.count) && r.count>=0);
    const full=known.filter(isPastFullSitting).length;
    const unknown=rows.length-known.length;
    return "フル "+full+"回 / 一部 "+(known.length-full)+"回"+(unknown?" / 区分未確認 "+unknown+"回":"");
  }
  if(kind==="original") return "配信中 "+rows.length+"回";
  return new Set(rows.map(r=>r.topic).filter(t=>typeof t==="string" && t.trim())).size+"分野 / "+rows.length+"セット";
}
function courseStockDetail(kind,rows){
  const sum=k=>rows.every(r=>Number.isSafeInteger(r[k]) && r[k]>=0)
    ?rows.reduce((n,r)=>n+r[k],0):null;
  const qs=sum("count"),slots=sum("listed");
  return courseStock(kind,rows)+(qs===null?"":" · "+qs+"大問")+
    (kind==="original" && slots!==null?" · "+slots+"小問":"");
}
function productionCourses(){
  if(topicRetired && !Object.hasOwn(courseKinds,picker.kind)){picker.kind="past";picker.year=picker.topic="";}
  const box=element("section",undefined,app);
  box.className="panel home-section picker";
  element("h2","科目と出題形式",box);
  const ownerStock=personalMode && document.documentElement.dataset.cbtChannel!=="guest";
  const badges=new Map();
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
      if(key==="kind" && ownerStock){
        b.textContent="";
        b.setAttribute("aria-label",name);
        element("span",name,b).className="mode-name";
        const badge=element("span",undefined,b);
        badge.className="mode-stock";
        badge.id="stock-"+value;
        b.setAttribute("aria-describedby",badge.id);
        badges.set(value,badge);
      }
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
    info.textContent=picker.kind==="topic"?"計算問題を分野ごとに演習します。":score+(picker.kind==="past" && picker.subject==="law" ? "" : "　"+rule);
    filter.replaceChildren();
    const offers=courseList.map((c,i)=>({...c,i})).filter(c=>!ownerStock || c.available!==false);
    const subjectOffers=offers.filter(c=>c.subject===picker.subject);
    for(const [kind,badge] of badges){
      badge.textContent=courseStock(kind,subjectOffers.filter(c=>c.kind===kind));
    }
    let rows=subjectOffers.filter(c=>c.kind===picker.kind);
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
    if(ownerStock){
      const summary=element("p",courseStockDetail(picker.kind,visible),results);
      summary.className="supply";
      if(picker.year || picker.topic) summary.prepend("絞り込み結果：");
      if(picker.kind==="original"){
        const line=element("span","科目別："+Object.entries(examProfiles).map(([id,[label]])=>
          label+" "+offers.filter(c=>c.subject===id && c.kind==="original").length+"回").join(" / "),summary);
        line.className="supply-breakdown";
      }
    }
    if(picker.kind==="past"){
      const partialAllCount=subjectAllRows.filter(r=>!isPastFullSitting(r)).length;
      const fullVisibleCount=visible.filter(isPastFullSitting).length;
      const partialVisibleCount=visible.length-fullVisibleCount;
      const countText=!visible.length?"準備中／0件"
        :partialAllCount>0?"フル "+fullVisibleCount+"件（一部収録 "+partialVisibleCount+"件）"
        :visible.length+"件";
      if(!ownerStock) element("p",countText,results).className="supply";
      element("p",pastReviewNotice,results).className="secondary";
      renderPastSittingGroups(results,name,subjectAllRows,visible,Boolean(picker.year),r=>startConfirmation(r.i));
      ensurePastScoreCache(()=>{if(box.isConnected && picker.kind==="past") refresh();});
    } else {
      if(!ownerStock) element("p",visible.length?visible.length+"件":"準備中／0件",results).className="supply";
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
