const examProfiles = {
  theory:["理論","90分　A問題70点・B問題30点","問17・18はどちらか一方を選択"],
  power:["電力","90分　A問題70点・B問題30点","全問必須"],
  law:["法規","65分　A問題60点・B問題40点","復習で条文根拠と法令基準日を確認"]
};
const courseKinds = {
  past:"過去問そのまま",annual:"年度別改変模試",
  original:"本試験再現模試（オリジナル）",topic:"分野別演習"
};
const picker = {subject:"theory",kind:"past",span:15,year:"",topic:""};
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
  const results=element("div",undefined,box);
  results.setAttribute("aria-live","polite");
  function refresh(){
    box.querySelectorAll("[role=group] button").forEach(b=>{
      const key=Object.keys(b.dataset)[0];
      b.setAttribute("aria-pressed",String(b.dataset[key]===picker[key]));
    });
    const [name,score,rule]=examProfiles[picker.subject];
    info.textContent=score+"　"+rule;
    filter.replaceChildren();
    let rows=courseList.map((c,i)=>({...c,i})).filter(c=>c.subject===picker.subject && c.kind===picker.kind);
    function select(title,key,options){
      const label=element("label",title,filter);
      const input=element("select",undefined,label);
      options.forEach(([value,text])=>input.add(new Option(text,value)));
      input.value=picker[key];
      input.onchange=()=>{
        picker[key]=input.value;
        if(key==="span") picker.year="";
        refresh();
        filter.querySelectorAll("select")[key==="year"?1:0].focus();
      };
    }
    if(picker.kind==="past"){
      const now=new Date(Date.now()+9*3600000);
      const fiscalYear=now.getUTCFullYear()-Number(now.getUTCMonth()<3);
      const latest=rows.length ? Math.max(...rows.map(r=>r.year)) : fiscalYear;
      select("対象期間","span",[[15,"直近15年分"],[31,"全31年分"]]);
      select("年度","year",[["","全年度"],...Array.from({length:+picker.span},(_,i)=>[latest-i,(latest-i)+"年度"])]);
      rows=rows.filter(r=>r.year<=latest && r.year>latest-picker.span &&
        (!picker.year || r.year===+picker.year));
    } else if(picker.kind==="topic" && rows.length){
      select("分野","topic",[["","全分野"],...Array.from(new Set(rows.map(r=>r.topic)),v=>[v,v])]);
    }
    results.replaceChildren();
    const visible=rows.filter(r=>!picker.topic || r.topic===picker.topic);
    element("h3",name+" ｜ "+courseKinds[picker.kind],results);
    element("p",visible.length?visible.length+"件":"準備中／0件",results).className="supply";
    for(const r of visible){
      element("p",r.label+"　"+courseFacts(r),results);
      button(results,"開始",()=>startConfirmation(r.i),true);
    }
  }
  refresh();
}
