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
function productionCourses(history=[],before=null){
  if(cp38Enabled())return cp38Home(history,before);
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

// CP38 owner-only online dashboard. This branch does not affect guest, standalone
// local exports, exam/review rendering, grading, or previous history endpoints.
function cp38Enabled(){return topicRetired&&personalMode&&!offline&&document.documentElement.dataset.cbtChannel!=="guest";}
const cp38Fmt=n=>Number.isFinite(n)?n.toLocaleString("ja-JP",{maximumFractionDigits:1}):"—";
const cp38Percent=(n,d)=>d?Math.round(n*1000/d)/10:null;
const cp38Scope=e=>e.scope==="full"?"フル":e.scope==="partial"?"抜粋":"区分未確認";
const cp38Full=e=>e.scope==="full"&&e.maximum===100;
const cp38Term=t=>({first:"上期",second:"下期",annual:"年間"})[t]||"";
const cp38Status=p=>({correct:"正解",wrong:"不正解",unanswered:"未回答",excluded:"非選択",unselected:"選択なし"})[p.status]||"未取得";
const cp38Active=p=>p.selected===true&&["correct","wrong","unanswered"].includes(p.status);
const cp38Mean=a=>a.length?a.reduce((s,e)=>s+e.score,0)/a.length:null;
function cp38Metrics(entries,limit=5){
  const series=entries.filter(cp38Full), recent=series.slice(0,limit), prev=series.slice(limit,limit*2);
  const mean=cp38Mean(recent);
  return {series,recent,mean,minimum:recent.length?Math.min(...recent.map(e=>e.score)):null,
    goal:recent.filter(e=>e.score>=60).length,
    delta:recent.length===limit&&prev.length===limit?mean-cp38Mean(prev):null};
}
function cp38Weak(entries){
  const topics=new Map(),questions=new Map();let classified=0,total=0;
  for(const [entryIndex,e] of entries.entries())for(const p of e.parts||[]){
    if(!cp38Active(p))continue;total++;
    if(p.topic){
      classified++;
      let t=topics.get(p.topic);
      if(!t){t={name:p.topic,count:0,correct:0,recentN:0,recentCorrect:0};topics.set(p.topic,t);}
      t.count++;t.correct+=Number(p.status==="correct");
      if(entryIndex<5){t.recentN++;t.recentCorrect+=Number(p.status==="correct");}
    }
    if(p.questionId){
      const key=p.questionId+":"+(p.sub??p.slot),q=questions.get(key)||{key,number:p.number,sub:p.sub,entry:e,topic:p.topic,count:0,wrong:0,unanswered:0,lastWrong:null};
      q.count++;if(p.status==="wrong")q.wrong++;if(p.status==="unanswered")q.unanswered++;
      if(!q.lastWrong&&p.status!=="correct")q.lastWrong={entry:e,part:p};
      questions.set(key,q);
    }
  }
  const sorted=[...topics.values()].sort((a,b)=>Number(b.count>=5)-Number(a.count>=5)||a.correct/a.count-b.correct/b.count||b.count-a.count||a.name.localeCompare(b.name));
  const qs=[...questions.values()].filter(q=>q.lastWrong).sort((a,b)=>b.wrong-a.wrong||b.unanswered-a.unanswered||b.lastWrong.entry.finished-a.lastWrong.entry.finished);
  const ranked=sorted.filter(t=>t.count>=5&&t.count-t.correct>=2).map(t=>({type:"topic",title:t.name,reason:"正答 "+t.correct+"/"+t.count+"欄（"+(t.count-t.correct)+"欄が誤答・未回答）",topic:t}));
  for(const q of qs){
    const e=q.lastWrong.entry,p=q.lastWrong.part;
    ranked.push({type:"question",title:(e.year??"年度不明")+"年度 "+cp38Term(e.term)+" 問"+(p.number??p.slot)+(p.sub??""),
      reason:q.wrong>=2?"同一問題IDで"+q.wrong+"回誤答":q.wrong?"誤答記録あり（少数の参考）":"未回答記録あり",entry:e,q});
  }
  return {topics:sorted,questions:qs,priority:ranked.slice(0,3),classified,total};
}
function cp38AB(entries){
  const out={A:{earned:0,maximum:0,count:0},B:{earned:0,maximum:0,count:0},attempts:0,pairs:[0,0,0,0]};
  for(const e of entries){
    if(e.sections){out.attempts++;for(const k of ["A","B"])for(const f of ["earned","maximum","count"])out[k][f]+=e.sections[k][f];}
    const groups=new Map();
    for(const p of e.parts||[])if(cp38Active(p)&&p.section==="B"&&p.number&&["(a)","(b)"].includes(p.sub)){
      if(!groups.has(p.number))groups.set(p.number,{});groups.get(p.number)[p.sub]=p.status;
    }
    for(const g of groups.values())if(g["(a)"]&&g["(b)"])out.pairs[(g["(a)"]==="correct"?0:2)+(g["(b)"]==="correct"?0:1)]++;
  }
  return out;
}
function cp38SVG(parent,entries,compact=false){
  const ns="http://www.w3.org/2000/svg",w=compact?124:300,h=compact?62:132,left=compact?5:26,right=compact?5:8,top=8,bottom=compact?5:23;
  const svg=document.createElementNS(ns,"svg");svg.setAttribute("viewBox","0 0 "+w+" "+h);svg.setAttribute("role","img");
  svg.setAttribute("aria-label",entries.length?"得点推移 "+[...entries].reverse().map(e=>e.score+"点").join("、"):"得点データなし");svg.classList.add("cp38-chart");parent.append(svg);
  const draw=(tag,attrs,text)=>{const n=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);if(text!==undefined)n.textContent=text;svg.append(n);return n;};
  const graphH=h-top-bottom, y=n=>top+(100-n)/100*graphH;
  draw("line",{x1:left,x2:w-right,y1:y(60),y2:y(60),stroke:"#999", "stroke-dasharray":"4 3","stroke-width":1});
  if(!compact){draw("text",{x:1,y:y(60)+3,fill:"#555","font-size":10},"60");draw("text",{x:1,y:y(100)+4,fill:"#555","font-size":10},"100");draw("text",{x:8,y:y(0)+3,fill:"#555","font-size":10},"0");}
  if(!entries.length){draw("text",{x:w/2,y:h/2+15,"text-anchor":"middle","font-size":10,fill:"#555"},"記録なし");return;}
  const series=[...entries].reverse(),point=(e,i)=>[series.length===1?w/2:left+(w-left-right)*i/(series.length-1),y(e.score)];
  if(series.length>1)draw("polyline",{points:series.map((e,i)=>point(e,i).join(",")).join(" "),stroke:"#007AFF","stroke-width":compact?2.5:2.2,"stroke-linejoin":"round","stroke-linecap":"round",fill:"none"});
  for(let i=0;i<series.length;i++){const e=series[i],[x,yy]=point(e,i);draw("circle",{cx:x,cy:yy,r:compact?2.5:3.5,fill:e.recordType==="再受験"?"#fff":"#007AFF",stroke:"#007AFF","stroke-width":1.5});if(!compact)draw("text",{x,y:h-5,fill:"#333","text-anchor":"middle","font-size":10},String(i+1));}
}
function cp38CSVField(value){
  let s=value===null||value===undefined?"":String(value);
  // Quoted CSV is not sufficient against spreadsheet formula evaluation.
  if(typeof value==="string"&&/^[\s\uFEFF]*[=+\-@\t\r\n]/u.test(s))s="'"+s;
  return '"'+s.replaceAll('"','""')+'"';
}
function cp38CSV(entries,kind,subject){
  const rows=entries.filter(e=>subject==="all"||subject===e.subject);
  const headers=kind==="attempt"?["科目","年度","試験期","受験ID","受験日時","得点","満点","得点率(%)","フル/抜粋区分","初回記録/再受験","同年度期受験回数","前回同年度期から経過日数","7日以上の再受験","A取得点","A満点","B取得点","B満点"]:
    ["科目","年度","試験期","受験ID","受験日時","問題ID","問番号","小問番号","分野","A/B区分","選択対象","本人の解答","正答","正誤","配点","取得点"];
  const lines=[headers];
  for(const e of rows){
    const prefix=[e.subjectLabel,e.year,cp38Term(e.term),e.id,e.startedIsoJst||e.finishedIsoJst||""];
    if(kind==="attempt")lines.push([...prefix,e.score,e.maximum,cp38Percent(e.score,e.maximum),cp38Scope(e),e.recordType,e.sameSittingCount,e.previousDays,e.previousDays===null?"":e.previousDays>=7?"はい":"いいえ",e.sections?.A.earned,e.sections?.A.maximum,e.sections?.B.earned,e.sections?.B.maximum]);
    else for(const p of e.parts||[])lines.push([...prefix,p.questionId,p.number,p.sub,p.topic??"未分類",p.section,p.selected?"対象":"対象外",p.chosen,p.correct?.join(" / "),cp38Status(p),p.points,p.earned]);
  }
  return "\uFEFF"+lines.map(a=>a.map(cp38CSVField).join(",")).join("\r\n")+"\r\n";
}
function cp38SaveCSV(entries,kind,subject){
  const blob=new Blob([cp38CSV(entries,kind,subject)],{type:"text/csv;charset=utf-8"});
  const a=document.createElement("a"),url=URL.createObjectURL(blob);
  a.href=url;a.download="denken3-past-"+kind+"-"+subject+"-"+new Date().toISOString().slice(0,10)+".csv";
  document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),5000);
}
function cp38Box(parent,title){const b=element("section",undefined,parent);b.className="cp38-card";if(title)element("h3",title,b);return b;}
function cp38Text(parent,text,cls="cp38-muted"){const p=element("p",text,parent);p.className=cls;return p;}
function cp38KeyValue(parent,label,value){const v=element("div",undefined,parent);element("span",label,v);element("strong",value,v);return v;}
function cp38RenderDetail(parent,entries,allEntries,subject,weak){
  parent.replaceChildren();
  const score=cp38Box(parent,"得点推移");
  const group=element("div",undefined,score);group.className="cp38-range";group.setAttribute("role","group");group.setAttribute("aria-label","得点集計期間");
  const graph=element("div",undefined,score);
  const controls=[];
  function draw(n){
    for(const [c,num] of controls)c.setAttribute("aria-pressed",String(num===n));
    graph.replaceChildren();const m=cp38Metrics(entries,n);
    cp38Text(graph,"フル・100点満点のみ · "+m.recent.length+"件");
    const row=element("div",undefined,graph);row.className="cp38-stats";
    cp38KeyValue(row,"平均",cp38Fmt(m.mean)+(m.mean===null?"":"点"));
    cp38KeyValue(row,"最低",cp38Fmt(m.minimum)+(m.minimum===null?"":"点"));
    cp38SVG(graph,m.recent);
    cp38Text(graph,"点線：60点（学習目標） · ● 初回記録　○ 再受験");
    for(const e of m.recent){const line=element("div",undefined,graph);line.className="cp38-line";
      const left=element("div",undefined,line);element("strong",e.year+"年度 "+cp38Term(e.term),left);
      cp38Text(left,(e.startedIsoJst||"日時未取得").replace("T"," ").slice(0,16)+" · "+(e.recordType||"区分未確認")+
        (e.previousDays!==null?"・"+e.previousDays+"日後"+(e.previousDays>=7?"（7日以上）":""):"")+
        (e.sameSittingDelta!==null?"・前回比 "+(e.sameSittingDelta>0?"+":"")+e.sameSittingDelta+"点":""));
      element("strong",e.score+"点",line);
    }
    if(!m.recent.length)cp38Text(graph,"対象の採点済み記録はまだありません。");
    cp38Text(graph,"初回記録はシステム上の記録です。再受験間隔は参考情報であり、初見・実力・合格を保証しません。");
  }
  for(const n of [5,10]){const c=button(group,"直近"+n+"回",()=>draw(n));controls.push([c,n]);}draw(5);
  const other=entries.filter(e=>!cp38Full(e));
  const partial=cp38Box(parent,"抜粋・異なる満点・区分未確認");
  cp38Text(partial,other.length?other.length+"件（100点満点の推移には含めません）":"該当する採点済み記録なし");
  for(const e of other){const row=element("div",undefined,partial);row.className="cp38-line";element("span",(e.year??"年度不明")+" "+cp38Term(e.term)+"・"+cp38Scope(e),row);element("strong",e.score+" / "+e.maximum+"点",row);}
  const ab=cp38Box(parent,"A問題・B問題");
  function abBlock(rows,label){const a=cp38AB(rows);cp38Text(ab,label+" · 採点区分照合済 "+a.attempts+"/"+rows.length+"件");
    for(const k of ["A","B"]){const bar=element("div",undefined,ab);bar.className="cp38-bar-row";const line=element("div",undefined,bar);line.className="cp38-line";element("strong",k+"問題",line);element("span",a[k].maximum?cp38Fmt(cp38Percent(a[k].earned,a[k].maximum))+"% · "+a[k].earned+"/"+a[k].maximum+"点 · "+a[k].count+"採点欄":"データなし",line);
      const track=element("div",undefined,bar);track.className="cp38-track";const fill=element("div",undefined,track);fill.style.width=(cp38Percent(a[k].earned,a[k].maximum)??0)+"%";}
    const sum=a.pairs.reduce((n,x)=>n+x,0);if(sum){cp38Text(ab,"B問題 (a)(b) の実績 · "+sum+"組（未回答は非正解）");
      const pairGrid=element("div",undefined,ab);pairGrid.className="cp38-pair-grid";for(const [i,name] of ["両方正解","(a)のみ正解","(b)のみ正解","両方非正解"].entries())cp38KeyValue(pairGrid,name,a.pairs[i]+"組");}
  }
  abBlock(entries.filter(cp38Full),"フル・100点");if(other.length)abBlock(other,"別枠の記録");
  cp38Text(ab,"非選択Bは誤答に含めません。両方の非正解だけで連鎖失点の原因は確定できません。");
  const topic=cp38Box(parent,"分野別正答率");
  cp38Text(topic,"フル／抜粋の設問実績をまとめた正答数（得点推移とは別集計）。");
  cp38Text(topic,weak.total?weak.classified+"/"+weak.total+"採点欄に根拠のある分類（未分類 "+(weak.total-weak.classified)+"欄）":"採点済みの設問データがありません。");
  for(const t of weak.topics){const row=element("div",undefined,topic);row.className="cp38-bar-row";const line=element("div",undefined,row);line.className="cp38-line";element("strong",t.name,line);element("span",cp38Fmt(cp38Percent(t.correct,t.count))+"% · "+t.correct+"/"+t.count,line);const track=element("div",undefined,row);track.className="cp38-track";const fill=element("div",undefined,track);fill.style.width=cp38Percent(t.correct,t.count)+"%";cp38Text(row,(t.count<5?"データ不足 · ":"")+(t.recentN?"直近5件 "+t.recentCorrect+"/"+t.recentN+"欄":"直近データなし"));}
  const priorities=cp38Box(parent,"優先復習 Top"+Math.min(3,weak.priority.length));
  if(!weak.priority.length)cp38Text(priorities,"復習候補を選ぶためのデータがありません。");
  for(const [i,p] of weak.priority.entries()){const row=element("div",undefined,priorities);row.className="cp38-line";const left=element("div",undefined,row);element("strong",(i+1)+". "+p.title,left);cp38Text(left,p.reason);if(p.entry)button(row,"結果",()=>open(p.entry.id,false));}
  const repeated=weak.questions.filter(q=>q.wrong>=2);
  if(repeated.length){const repeats=element("details",undefined,priorities);repeats.className="cp38-repeat";element("summary","繰り返し誤答した問題（"+repeated.length+"件）",repeats);for(const q of repeated.slice(0,20)){const e=q.lastWrong.entry,p=q.lastWrong.part;const line=element("div",undefined,repeats);line.className="cp38-line";element("span",e.year+"年度 "+cp38Term(e.term)+" 問"+(p.number??p.slot)+(p.sub??"")+" · "+q.wrong+"回",line);button(line,"結果",()=>open(e.id,false));}if(repeated.length>20)cp38Text(repeats,"上位20件を表示。全記録は設問単位CSVで確認できます。");}
  else cp38Text(priorities,"同じ問題IDで2回以上の誤答記録はありません。");
  const exportBox=cp38Box(parent,"AI共有用CSV");
  cp38Text(exportBox,"採点済みの過去問だけを保存します。未取得項目は空欄。問題本文・選択肢全文・認証情報は含みません。");
  const label=element("label","出力範囲",exportBox);const select=element("select",undefined,label);
  select.add(new Option(examProfiles[subject][0]+"のみ",subject));select.add(new Option("全3科目","all"));
  const actions=element("div",undefined,exportBox);actions.className="cp38-export";
  button(actions,"受験単位CSV",()=>cp38SaveCSV(allEntries,"attempt",select.value),true);
  button(actions,"設問単位CSV",()=>cp38SaveCSV(allEntries,"question",select.value),true);
  const hist=cp38Box(parent,"採点済み履歴");
  cp38Text(hist,"現在の科目の過去問記録（旧版含む）");button(hist,"すべての過去問履歴を見る",()=>openPastScoreHistory({subject,view:"timeline"}));
}
function cp38Compact(parent,entries,all,subject){
  const m=cp38Metrics(entries),weak=cp38Weak(entries);
  const card=cp38Box(parent);card.classList.add("cp38-overview");card.setAttribute("aria-label","成績ダッシュボード");
  const hero=element("div",undefined,card);hero.className="cp38-hero";const left=element("div",undefined,hero);
  cp38Text(left,"直近"+(m.recent.length||5)+"回の平均");
  const big=element("div",undefined,left);big.className="cp38-big";element("strong",cp38Fmt(m.mean),big);if(m.mean!==null)element("span","点",big);
  const note=cp38Text(left,m.delta===null?(m.recent.length?"フル100点 · "+m.recent.length+"件":"採点済み記録なし"):"前5回比 "+(m.delta>0?"+":"")+cp38Fmt(m.delta)+"点");
  if(m.delta!==null)note.classList.add(m.delta>=0?"cp38-good":"cp38-warn");
  cp38SVG(hero,m.recent,true);
  const stats=element("div",undefined,card);stats.className="cp38-stats";
  cp38KeyValue(stats,"最低点",m.minimum===null?"—":m.minimum+"点");
  cp38KeyValue(stats,"60点到達",m.recent.length?m.goal+" / "+m.recent.length+"回":"—");
  const foot=element("div",undefined,card);foot.className="cp38-compact-footer";
  const priority=element("div",undefined,foot);cp38Text(priority,"最優先復習");element("strong",weak.priority[0]?.title??"データ待ち",priority);
  const detailButton=button(foot,"詳細",()=>{const open=detail.hidden;detail.hidden=!open;detailButton.setAttribute("aria-expanded",String(open));detailButton.textContent=open?"閉じる":"詳細";if(open&&!detail.dataset.drawn){cp38RenderDetail(detail,entries,all,subject,weak);detail.dataset.drawn="true";}});
  detailButton.className="cp38-disclosure";detailButton.setAttribute("aria-expanded","false");
  const detail=element("div",undefined,parent);detail.className="cp38-detail";detail.hidden=true;
}
function cp38Sitting(parent,r,entries,onStart,opened,history,loaded){
  const key=courseSittingKey(r),matches=entries.filter(e=>e.sitting===key),latest=matches[0];
  // CP39 keeps CP38's history order and exact recorded scores. Only a
  // comparable full 100-point result gets the 60-point goal colors.
  const scoreState=e=>cp38Full(e)?(e.score>=60?"good":"warn"):"partial";
  const state=latest?scoreState(latest):(loaded?"pending":"unknown");
  const d=element("details",undefined,parent);d.className="cp38-sitting";d.open=opened.has(key);d.dataset.sitting=key;d.dataset.scoreState=state;
  const s=element("summary",undefined,d);
  const icon=element("span",state==="good"?"✓":state==="warn"?"!":state==="partial"?"−":"",s);icon.className="cp39-year-status";icon.setAttribute("aria-hidden","true");
  const label=element("div",undefined,s);label.className="cp39-year-label";element("strong",r.year+"年度 "+cp38Term(r.term),label);
  cp38Text(label,(isPastFullSitting(r)?"フル":"抜粋")+" · "+(latest?"受験済み "+matches.length+"回":loaded?"未受験":"履歴未取得"));
  const right=element("span",undefined,s);right.className="cp38-sitting-score";
  if(latest){
    if(state==="good"||state==="warn")right.classList.add(state==="good"?"cp38-good":"cp38-warn");
    element("strong",String(latest.score),right);
    element("span",latest.maximum===100?"点":"/ "+latest.maximum+"点",right);
  }else right.setAttribute("aria-hidden","true");
  const arrow=element("span",undefined,s);arrow.className="cp38-chevron";arrow.setAttribute("aria-hidden","true");
  const inner=element("div",undefined,d);inner.className="cp38-sitting-content course-row";
  const scoreText=e=>e.score+" / "+e.maximum+"点";
  const dateText=e=>(e.startedIsoJst||e.finishedIsoJst||"日時未取得").replace("T"," ").slice(0,16)+" · "+(e.recordType||"区分未確認");
  const canReview=e=>history.find(h=>h.id===e.id)?.available!==false;
  let rendered=false;
  function fill(){if(rendered)return;rendered=true;
    cp38Text(inner,courseFacts(r));if(r.subject==="theory"&&r.optional)cp38Text(inner,"選択Bあり（実際の年度の選択仕様で採点）");
    if(latest){
      // Highest means the highest earned points, not a percentage. Preserve
      // the attempt's own maximum in both the score and progress bar.
      const best=matches.reduce((a,e)=>e.score>a.score?e:a,latest);
      const same=latest.score===best.score&&latest.maximum===best.maximum;
      const bestBox=element("div",undefined,inner);bestBox.className="cp39-year-best";
      if(!same){const current=cp38KeyValue(bestBox,"最新得点",scoreText(latest));current.className="cp39-year-metric";}
      const high=cp38KeyValue(bestBox,same?"最新・最高得点":"最高得点",scoreText(best));high.className="cp39-year-metric";
      if(best.maximum>0&&best.score>=0&&best.score<=best.maximum){
        const progress=element("div",undefined,bestBox);progress.className="cp39-year-progress";progress.dataset.scoreState=scoreState(best);
        progress.setAttribute("role","progressbar");progress.setAttribute("aria-label","最高得点");
        progress.setAttribute("aria-valuemin","0");progress.setAttribute("aria-valuemax",String(best.maximum));progress.setAttribute("aria-valuenow",String(best.score));
        progress.setAttribute("aria-valuetext",scoreText(best));
        const bar=element("div",undefined,progress);bar.style.width=100*best.score/best.maximum+"%";
      }
      if(matches.some(e=>e.maximum!==best.maximum))cp38Text(bestBox,"満点が異なる受験記録があります。");
      cp38Text(inner,"最新の受験 · "+dateText(latest));
      if(!canReview(latest))cp38Text(inner,"旧版の得点記録（解答・復習は利用できません）");
      const actions=element("div",undefined,inner);actions.className="cp39-year-actions";
      const review=button(actions,"解答・復習",()=>open(latest.id,false,{pastListReview:true}));review.className="cp39-year-review";review.disabled=!canReview(latest);
      button(actions,"再受験",onStart,true).setAttribute("aria-label",r.label+" 開始（再受験）");
      if(matches.length>1){
        const previous=element("div",undefined,inner);previous.className="cp39-year-history";
        element("h3","以前の受験履歴（"+(matches.length-1)+"回）",previous);
        for(const e of matches.slice(1)){
          const row=element("div",undefined,previous);row.className="cp38-line";const text=element("div",undefined,row);element("strong",scoreText(e),text);cp38Text(text,dateText(e));
          if(!canReview(e))element("span","旧版の得点記録",row);
          else button(row,"結果・解説",()=>open(e.id,false));
        }
      }
    }else{
      cp38Text(inner,loaded?"採点済み履歴はありません。":"履歴はまだ取得できていません。");
      const actions=element("div",undefined,inner);actions.className="cp39-year-actions cp39-year-unattempted";
      button(actions,"受験開始",onStart,true).setAttribute("aria-label",r.label+" 開始");
    }
  }
  d.addEventListener("toggle",()=>{if(d.open){opened.add(key);fill();}else opened.delete(key);});if(d.open)fill();
}
function cp38Home(history,initialBefore){
  const box=element("section",undefined,app);box.className="cp38";
  const nav=element("div",undefined,box);nav.className="cp38-nav";
  const mode=element("div",undefined,nav);mode.className="cp38-segment";mode.setAttribute("role","group");mode.setAttribute("aria-label","出題形式");
  const sub=element("div",undefined,nav);sub.className="cp38-subjects";sub.setAttribute("role","group");sub.setAttribute("aria-label","科目");
  const content=element("div",undefined,box);
  let data=null,fetching=false,failed=false,before=initialBefore,historyRowsCache=[...history];const opened=new Set();
  const modes=[["past","過去問そのまま"],["original","オリジナル模試"]];
  for(const [k,name] of modes){const b=button(mode,name,()=>{if(picker.kind===k)return;picker.kind=k;picker.year="";paint();});b.dataset.kind=k;}
  for(const [k,[name]] of Object.entries(examProfiles)){const b=button(sub,name,()=>{if(picker.subject===k)return;picker.subject=k;picker.year="";paint();});b.dataset.subject=k;}
  if(!modes.some(([k])=>k===picker.kind))picker.kind="past";
  async function load(){
    if(data||fetching||!box.isConnected)return;fetching=true;
    try{const packet=await api("past-history?dashboard=1");if(packet.dashboard!==true)throw Error("dashboard");data=packet;pastScoreCache=packet;pastScoreLoaded=true;failed=false;}
    catch{failed=true;}finally{fetching=false;if(box.isConnected&&picker.kind==="past")paint(false);}
  }
  async function loadOlder(btn){
    btn.disabled=true;try{const p=await api("history?before="+encodeURIComponent(before));historyRowsCache.push(...p.history.filter(x=>!historyRowsCache.some(h=>h.id===x.id)));before=p.before;if(box.isConnected)paint(false);}
    catch{btn.disabled=false;showMessage("以前の履歴を読み込めません。");}
  }
  function paint(allowLoad=true){
    for(const b of mode.querySelectorAll("button"))b.setAttribute("aria-pressed",String(b.dataset.kind===picker.kind));
    for(const b of sub.querySelectorAll("button"))b.setAttribute("aria-pressed",String(b.dataset.subject===picker.subject));
    content.replaceChildren();
    const rows=courseList.map((c,i)=>({...c,i})).filter(c=>c.subject===picker.subject&&c.kind===picker.kind&&c.available!==false);
    if(picker.kind==="past"){
      const all=data?.entries??[],entries=all.filter(e=>e.subject===picker.subject);
      if(data)cp38Compact(content,entries,all,picker.subject);
      else {const card=cp38Box(content);cp38Text(card,failed?"成績を取得できませんでした。":"成績データを取得中…");if(failed)button(card,"再試行",()=>{failed=false;load();});if(allowLoad&&!failed)load();}
      const head=element("div",undefined,content);head.className="cp38-list-head";
      const name=examProfiles[picker.subject][0];element("h2",name+"の過去問",head);
      const label=element("label",undefined,head);label.setAttribute("aria-label","年度絞り込み");
      const select=element("select",undefined,label);select.setAttribute("aria-label","年度");
      select.add(new Option("全年度",""));for(const y of [...new Set(rows.map(r=>r.year))].sort((a,b)=>b-a))select.add(new Option(y+"年度",String(y)));
      select.value=picker.year;select.addEventListener("change",()=>{picker.year=select.value;paint(false);});
      cp38Text(content,courseStock("past",rows)+" · "+examProfiles[picker.subject][1]);
      const list=element("div",undefined,content);list.className="cp38-list cp39-year-list";
      for(const r of rows.filter(r=>!picker.year||r.year===+picker.year).sort((a,b)=>b.year-a.year||pastTermRank(b)-pastTermRank(a)))cp38Sitting(list,r,entries,()=>startConfirmation(r.i),opened,historyRowsCache,!!data);
      // Legacy history outside any displayed card remains reachable in analysis.
      if(!data&&failed)button(content,"過去問履歴を見る",()=>openPastScoreHistory({subject:picker.subject,view:"timeline"}));
    }else{
      const header=element("div",undefined,content);header.className="cp38-list-head";element("h2",examProfiles[picker.subject][0]+"のオリジナル模試",header);
      cp38Text(content,courseStock("original",rows));
      const list=element("div",undefined,content);list.className="cp38-list";
      for(const r of rows){const row=element("div",undefined,list);row.className="cp38-original course-row";const left=element("div",undefined,row);element("strong",r.label,left);cp38Text(left,courseFacts(r));button(row,"開始",()=>startConfirmation(r.i),true).setAttribute("aria-label",r.label+" 開始");}
      const hs=historyRowsCache.filter(h=>h.result&&h.historyKind==="original"&&h.historySubject===picker.subject);
      const historyBox=element("details",undefined,content);historyBox.className="cp38-history";element("summary","オリジナル模試の受験履歴（"+hs.length+"件）",historyBox);
      historyRows(historyBox,hs,"採点済み履歴");
      if(before)button(historyBox,"以前の履歴を取得",e=>loadOlder(e.currentTarget));
    }
    // Legacy material remains reachable without mixing it into current exam mode/analysis.
    const legacy=historyRowsCache.filter(h=>h.result&&(h.historyKind==="legacy"||!h.historyKind||h.historyKind==="original"&&!h.historySubject));
    if(legacy.length||before){const legacyBox=element("details",undefined,content);legacyBox.className="cp38-history";element("summary","旧形式・未分類の履歴",legacyBox);historyRows(legacyBox,legacy,"保存済み記録");if(before)button(legacyBox,"以前の履歴を取得",e=>loadOlder(e.currentTarget));}
  }
  paint();
}
