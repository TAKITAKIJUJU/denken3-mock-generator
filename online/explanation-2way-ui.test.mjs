// No real questions or source assets. Exercise the actual shipped browser functions.
import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import vm from "node:vm";
const source = readFileSync(new URL("../templates/personal-practice.js",import.meta.url),"utf8");
const helpers = source.slice(source.indexOf("function element("),source.indexOf("function showMessage("));
const renderer = source.slice(source.indexOf("function reviewMatches"),source.indexOf("function localOutcome"))+source.slice(source.indexOf("let twoWaySequence ="),source.indexOf("function changeRoute("));
class El {
  constructor(tag) { this.tag=tag; this.attrs={}; this.dataset={}; this.children=[]; this.events={}; this.textContent=""; }
  append(n) { this.children.push(n); }
  setAttribute(k,v) { this.attrs[k]=v; }
  addEventListener(k,v) { this.events[k]=v; }
  focus() { this.focused=true; }
  all() { return [this,...this.children.flatMap(n=>n.all())]; }
}
function surface() {
  const ctx=vm.createContext({document:{createElement:t=>new El(t)}, pastReviewNotice:"notice",safeMarkup:()=>{}});
  vm.runInContext(helpers+"\n"+renderer,ctx);
  return { show(v, answer=3, extras={}) {
    const host=new El("body");
    const review={correct:answer,chosen:String(answer),lines:["old-line"],rationales:[],...extras};
    if (v!==undefined) review.explanation2way=v;
    ctx.renderReview(review,host,5); return host;
  }};
}
const calculation=()=>({schema:"explanation-2way/v1",kind:"calculation",
  fast:{look:"start here",steps:["short route"],shortcut:"unit cue",conditions:"valid case",pitfalls:"possible slip"},
  detailed:{intuition:"longer reasoning",symbols:[{symbol:"x",meaning:"length"}],
    steps:[{text:"assemble factors",math:"x = a × b"},{text:"insert measured inputs",math:"2 × 3 = 6"}]}});
const knowledge=(select, key=2)=>({...calculation(),kind:"knowledge",select,
  choices:Array.from({length:5},(_,i)=>{
    const truth=select==="true" ? i===key : i!==key;
    return {index:i,correct:truth,reason:"distinct reason "+i,correction:truth ? null : "corrected wording "+i};
  })});
const role=(el,r)=>el.all().filter(n=>n.attrs.role===r);
const held=el=>el.all().some(n=>Object.hasOwn(n.dataset,"explanationHold"));
test("post-submit tabs have unique relationships, roving focus, and independent widget state",()=>{
  const ui=surface(), first=ui.show(calculation()), other=ui.show(calculation());
  const a=role(first,"tab"),p=role(first,"tabpanel"), b=role(other,"tab"), q=role(other,"tabpanel");
  assert.equal(a.length,2); assert.equal(p.length,2);
  assert.deepEqual(a.map(n=>n.attrs["aria-controls"]),p.map(n=>n.id));
  assert.deepEqual(p.map(n=>n.attrs["aria-labelledby"]),a.map(n=>n.id)); assert.notEqual(a[0].id,b[0].id);
  assert.deepEqual(p.map(n=>n.hidden),[false,true]); assert.deepEqual(a.map(n=>n.tabIndex),[0,-1]);
  a[0].events.keydown({key:"End",preventDefault() {}});
  assert.deepEqual(p.map(n=>n.hidden),[true,false]); assert.deepEqual(q.map(n=>n.hidden),[false,true]);
  assert.deepEqual(a.map(n=>n.attrs["aria-selected"]),["false","true"]); assert.equal(a[1].focused,true);
  a[1].events.keydown({key:"ArrowLeft",preventDefault() {}}); assert.equal(p[0].hidden,false);
  a[1].events.click(); assert.equal(p[1].hidden,false);
  const equations=p[1].all().filter(n=>n.className==="math-display"); assert.equal(equations.length,2);
  assert(equations.every(n=>n.tabIndex===0 && n.attrs.role==="region"));
});
test("truth vs keyed answer is preserved for either true- or false-statement prompts",()=>{
  for(const select of ["true","false"]) {
    const doc=knowledge(select), ui=surface(), host=ui.show(doc);
    assert(!held(host)); const detail=role(host,"tabpanel")[1];
    assert.equal(detail.all().filter(n=>n.tag==="strong" && n.textContent==="記述は正しい").length,select==="true"?1:4);
    assert.equal(detail.all().filter(n=>n.tag==="p" && n.textContent.startsWith("正しく直すと：")).length,select==="true"?4:1);
    assert(held(ui.show(doc,5)));
  }
});
test("malformed/copy-only payloads are withheld, not replaced with raw legacy body",()=>{
  const cases=[null,{}, {...calculation(),schema:"wrong"}];
  for(const mutate of [x=>delete x.detailed, x=>{x.fast.steps=x.detailed.steps.map(r=>r.text);},
    x=>{delete x.detailed.steps[1].math;},x=>{x.detailed.steps[1].math="x = a + b";},
    x=>{x.detailed.steps[1].math="2 × 3 =";},x=>{x.fast.look="<span>not plain text</span>";},
    x=>{x.fast.look="微積分を使う";},x=>{x.detailed.symbols=[];}]) {
    const x=calculation(); mutate(x); cases.push(x);
  }
  for(const mutate of [x=>x.choices.pop(),x=>{x.choices[0].correction=null;},x=>{x.choices[4].reason=x.choices[0].reason;},
    x=>{x.choices[1].index=4;},x=>{delete x.select;}]) {
    const x=knowledge("true"); mutate(x); cases.push(x);
  }
  for(const v of cases) {
    const host=surface().show(v);
    assert(held(host)); assert.equal(role(host,"tab").length,0);
    assert(!host.all().some(n=>n.textContent==="old-line"));
  }
});
test("absent contract keeps old renderer; answer-only shows no structured explanation",()=>{
  assert(surface().show(undefined).all().some(n=>n.textContent==="old-line"));
  const suppressed=surface().show(calculation(),3,{answerOnly:true});
  assert.equal(role(suppressed,"tab").length,0);
  assert(suppressed.all().some(n=>n.textContent==="notice"));
});

test("calculation 2WAY keeps original indexed reasons visible in either panel",()=>{
  const rationales=["first reason","second reason","","fourth reason","fifth reason"];
  const ui=surface(), host=ui.show(calculation(),3,{rationales});
  const list=host.all().find(n=>n.className==="reason-list");
  assert(list);
  assert.deepEqual(list.children.map(n=>[n.value,n.textContent]),[[1,rationales[0]],[2,rationales[1]],[4,rationales[3]],[5,rationales[4]]]);
  assert(!host.all().some(n=>n.textContent==="old-line"));
  role(host,"tab")[1].events.click();
  assert(!role(host,"tabpanel")[1].hidden);
  assert(!role(host,"tabpanel").some(p=>p.all().includes(list)));
  assert(!ui.show(calculation(),3,{rationales:[]}).all().some(n=>n.className==="reason-list"));
});

test("knowledge uses typed choice explanations, held and answer-only reviews reveal no legacy reasons",()=>{
  const rationales=["do not duplicate", "unused reason", "", "unused reason", "unused reason"];
  const ui=surface();
  for (const select of ["true","false"]) {
    const v=knowledge(select), host=ui.show(v,3,{rationales});
    assert(!host.all().some(n=>n.className==="reason-list" || n.textContent===rationales[0]));
    const detail=role(host,"tabpanel")[1];
    for (const choice of v.choices) assert(detail.all().some(n=>n.textContent===choice.reason));
  }
  for(const v of [ui.show(null,3,{rationales}),ui.show(calculation(),3,{rationales,answerOnly:true})]) {
    assert(!v.all().some(n=>n.className==="reason-list" || n.textContent===rationales[0]));
  }
  const legacy=ui.show(undefined,3,{rationales});
  assert(legacy.all().some(n=>n.className==="reason-list"));
  assert(legacy.all().some(n=>n.textContent===rationales[0]));
});
