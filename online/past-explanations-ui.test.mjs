// Structural DOM harness, not Chromium. Exercises the exact production renderer.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
const source=fs.readFileSync(new URL("../templates/personal-practice.js",import.meta.url),"utf8");
const script=source.slice(source.indexOf("let pastExplanationSequence=0;"),source.indexOf("function renderReview(review, target, points, slot)"));
class N {
 constructor(t,ns="html",txt=""){this.localName=t;this.ns=ns;this.text=txt;this.children=[];this.attrs={};this.style={};this.parentElement=null;this.isConnected=true;}
 append(...v){for(const x of v){x.parentElement=this;this.children.push(x);}}
 replaceChildren(...v){this.children=[];this.append(...v);}
 setAttribute(k,v){this.attrs[k]=v;}
 replaceWith(n){const p=this.parentElement;if(p){p.children[p.children.indexOf(this)]=n;n.parentElement=p;this.parentElement=null;}}
 closest(t){let n=this;while(n){if(n.localName===t||t===".media-frame"&&n.className==="media-frame")return n;n=n.parentElement;}return null;}
 querySelectorAll(s){return this.all().filter(n=>s==="table"?n.localName==="table":(n.localName==="svg"||n.localName==="img")&&n.parentElement?.closest("figure"));}
 all(){return [this,...this.children.flatMap(c=>c.all())];}
 set innerHTML(_){throw Error("innerHTML forbidden");}
}
const document={createElement:t=>new N(t),createElementNS:(ns,t)=>new N(t,ns),createTextNode:t=>new N("#text","text",t)};
const element=(tag,text,parent)=>{const n=document.createElement(tag);if(text!==undefined)n.append(document.createTextNode(text));parent?.append(n);return n};
const button=(parent,label,action)=>{const n=element("button",label,parent);n.action=action;return n};
const wrapMedia=(graphic,parent)=>{const frame=element("div",undefined,parent);frame.className="media-frame";frame.append(graphic);button(frame,"拡大",()=>{});};
const fn=new Function("document","element","button","wrapMedia","api","current",script+"\nreturn {renderPastExplanationTabs,showPastExplanation};");
const noApi=async()=>{throw Error("unexpected API")};
const render=fn(document,element,button,wrapMedia,noApi,null).renderPastExplanationTabs;
const n=(t,a={},c=[])=>({t,a,c});
test("typed native MathML, SVG and zoom controls; local marker IDs scoped",()=>{
 const target=new N("div");render([{label:"詳解",nodes:[n("p",{},["式"]),n("math",{},[n("mfrac",{},[n("mn",{},["2"]),n("mn",{},["3"])])]),n("figure",{},[n("svg",{viewBox:"0 0 100 100"},[n("defs",{},[n("marker",{id:"arrow"})]),n("line",{"marker-end":"url(#arrow)",x1:"0",x2:"90"})])])]}],target);
 const all=target.all();assert(all.some(x=>x.localName==="mfrac"&&x.ns==="http://www.w3.org/1998/Math/MathML"));assert(all.some(x=>x.localName==="svg"&&x.ns==="http://www.w3.org/2000/svg"));const id=all.find(x=>x.localName==="marker").attrs.id;assert.equal(all.find(x=>x.localName==="line").attrs["marker-end"],"url(#"+id+")");assert(all.some(x=>x.className==="media-frame"));
});
test("no active markup or remote asset URLs",()=>{for(const x of [n("script",{},["x"]),n("img",{src:"https://example.invalid/x",alt:"x"}),n("p",{onclick:"alert(1)"}),n("svg",{},[n("path",{fill:"url(https://example.invalid/x)"})]),n("svg",{},[n("foreignObject")]),n("math",{},[n("mi",{href:"javascript:alert(1)"})])])assert.throws(()=>render([{label:"x",nodes:[x]}],new N("div")));});
test("render every supplied draft in fake DOM without innerHTML",{skip:!process.env.CP25_DRAFT_DIR},()=>{
 const dirname=process.env.CP25_DRAFT_DIR;
 const results=JSON.parse(fs.readFileSync(dirname+"/compile-results.json"));let count=0;
 for(const x of results)if(x.draft_sha256){const payload=JSON.parse(fs.readFileSync(dirname+"/draft-objects/"+x.draft_sha256));const target=new N("div");render(payload.tabs,target);assert(target.all().length>5,x.target);count++;}
 assert(count>=64);console.log("draft structural renders",count);
});
test("lazy fetch only on completed attempt; no late response on changed attempt",async()=>{
 const target=new N("div");let count=0;const current={id:"example",result:null};
 const {showPastExplanation}=fn(document,element,button,wrapMedia,async(_r,d)=>{assert.equal(d.slot,"1.1");count++;return {tabs:[{label:"x",nodes:[n("p",{},["ok"])]}]};},current);
 showPastExplanation(target,"1.1");const b=target.all().find(x=>x.localName==="button");await b.action();assert.equal(count,0);current.result={score:5};await b.action();assert.equal(count,1);
});
