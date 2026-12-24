import test from "node:test";
import assert from "node:assert/strict";
import {presentPaper} from "./owner-past.mjs";
const wording=["第一のスイッチの状態についての説明です。","第二の配線と複数のランプについての説明です。","第三の値は 1,000 と記載されます。","第四の記号は AB CD と表記されています。","第五の条件についての長い説明です。"];
const lead="ここに手順と条件を示します。正しい記述はどれか。";
const numbered=(ss,sep="\n")=>ss.map((v,i)=>"（"+String.fromCharCode(0xff11+i)+"）"+v).join(sep);
function read(stem,ts=wording,extra={}){
 const parts=[{number:"",prompt:stem,columns:[],choices:ts.map(text=>({text,math:"",cells:[]}))}];
 const q=Object.assign({number:"1",stem,parts},extra);
 const raw=structuredClone(q);const frozen=JSON.stringify(raw);presentPaper([q],[raw],{subject:"theory",year:2025});
 assert.equal(JSON.stringify(raw),frozen);return q;
}
test("elides only fully identical five numbered choices at the end of one plain selection stem",()=>{
 const raw=lead+numbered(wording),q=read(raw);
 assert.equal(q.stem,lead);assert.equal(q.parts[0].prompt,"");assert.deepEqual(q.parts[0].choices.map(c=>c.text),wording);
 const wrapped=lead+numbered(wording.map(s=>s.replace("について","に\nついて")));
 assert.equal(read(wrapped).stem,lead);
});
test("preserves reordered, partial, trailing, multi-part, insufficient or semantically different content",()=>{
 const swapped=[wording[0],wording[2],wording[1],...wording.slice(3)], changed=wording.map(s=>s.replace("1,000","1、000").replace("AB CD","ABCD"));
 for(const st of [lead+numbered(swapped),lead+numbered(wording.slice(0,-1)),lead+numbered(wording)+"ただし条件は別に示す。",lead+numbered(changed),
   "次の資料を使う。"+numbered(wording),lead+numbered(wording).replace("（３）","（４）"),lead+numbered(wording).replace("第一","第一以外")])
   assert.equal(read(st).stem,st);
 const st=lead+numbered(wording);const b=read(st,wording,{parts:[{number:"(a)",prompt:"",columns:[],choices:wording.map(text=>({text}))},{number:"(b)",prompt:"条件を追加する。",columns:[],choices:wording.map(text=>({text}))}]});
 assert.equal(b.stem,st);assert.equal(b.parts[1].prompt,"条件を追加する。");
 const bad=wording.map(s=>s.replace("条件","条件 $a^2$"));assert.equal(read(lead+numbered(bad),bad).stem.includes("（５）"),true);
 const matrix=read(st,wording,{parts:[{number:"",prompt:"",columns:["甲","乙"],choices:wording.map(text=>({text,cells:["内容","理由"]}))}]});
 assert.equal(matrix.stem,st);
 const nums=["10","20","30","40","50"];assert.equal(read(lead+numbered(nums),nums).stem,lead+numbered(nums));
 const rich=read(st,wording,{stemRuns:[{text:st}]});assert.equal(rich.stem,st);
});
