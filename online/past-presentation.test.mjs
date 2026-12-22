import test from "node:test";
import assert from "node:assert/strict";
import {pastMathML,presentPaper,planPaper} from "./owner-past.mjs";
import {publication} from "./publication.mjs";
const ns="http://www.w3.org/1998/Math/MathML";
const record={kind:"past",subject:"law",year:2001,term:"annual",numbers:["6"],partCounts:[1],
  choices:[],catalog:"a".repeat(64),archive:"b".repeat(64),maximum:5,count:1,seconds:3900};
const math='<math xmlns="'+ns+'"><msqrt><mn>3</mn></msqrt></math>';
const stem=String.raw`合成の表示例：\(I_1=\frac{V}{R}\)。`;
const raw={number:"6",stem:"DB原典（公式PDF未照合）　旧形式・演習配点（1欄5点）　現行法令未確認（改正注意）　B問題　"+stem,
 figure:"",solution_figure:"PRIVATE_AFTER_SUBMIT",parts:[{number:"",prompt:stem,columns:["例"],points:5,
 correct:4,lines:["PRIVATE_AFTER_SUBMIT"],choices:Array.from({length:5},(_,i)=>({text:i===0?String.raw`\(\sqrt{3}\)`:"例"+i,cells:[],math:"",id:"PRIVATE_AFTER_SUBMIT"}))}]};
function view(r){return {number:r.number,stem:r.stem,figure:r.figure,optional:false,
 parts:r.parts.map(({number,prompt,columns,points,choices},j)=>({number,prompt,columns:[...columns],points,
 slot:"1."+String(j+1),choices:choices.map(({text,cells,math})=>({text,cells:[...cells],math}))}))};}
test("fixed archived positions, rubric and reference bytes are unchanged; no private fields in learning view",()=>{
 const snapshot=JSON.stringify(raw),r=structuredClone(raw),projection=view(r);presentPaper([projection],[r],record);
 assert.equal(projection.section,"B");assert.equal(projection.pastLawUnverified,true);
 assert(!projection.stem.includes("DB原典"));assert(!projection.stem.includes("旧形式"));
 assert.match(projection.stemRuns[1].mathml,/<mfrac>/);assert.match(projection.stemRuns[1].mathml,/<msub>/);
 assert.equal(projection.parts[0].prompt,"");assert.equal(projection.parts[0].slot,"1.1");
 assert.match(projection.parts[0].choices[0].textRuns[0].mathml,/<msqrt>/);
 assert.equal(projection.parts[0].choices.length,5);assert.equal(projection.parts[0].points,5);
 assert(!/PRIVATE_AFTER_SUBMIT|correct|lines|solution_figure|"id":/u.test(JSON.stringify(projection)));
 assert.equal(JSON.stringify(r),snapshot);
 const old=planPaper(record,{mode:"owner-personal"});assert.equal(old.entries[0].binding.slot,"6");assert.deepEqual(old.entries[0].order,[["1","2","3","4","5"]]);
 assert.equal(typeof publication([record]).presentPaper,"function");
});
test("closed, bounded local TeX subset preserves layout and unsupported input is visibly held",()=>{
 const norm=pastMathML(String.raw`\left(\frac{a_{1}}{\sqrt[3]{b}}\right)^{2}\times\Omega`);
 for(const name of ["mfrac","msub","mroot","msup"])assert(norm.includes("<"+name+">"));
 assert(!norm.includes("\\"));assert.match(pastMathML(String.raw`x^2_1`),/<msubsup>/);
 for(const src of [String.raw`\frac{1}`,String.raw`\sqrt{}`,"x__2","x^","{x","(x]",
     String.raw`\left(x\right]`,String.raw`\notsupported{1}`,"a".repeat(2400),"{".repeat(30)+"x"+"}".repeat(30)])assert.equal(pastMathML(src),null);
 const r=structuredClone(raw);r.stem=String.raw`前段 \[\frac{1}{2}\] 通常 $\bad{t}$ 続き \(x_1。後段`;
 r.parts[0].prompt="別の設問";r.parts[0].columns=[String.raw`\(z^2\)`];
 r.parts[0].choices[0].cells=[String.raw`\(z^2\)`];const v=view(r);presentPaper([v],[r],record);
 assert(v.stem.endsWith("。後段"));assert(!v.stem.includes("\\"));assert.equal(v.stemRuns.filter(x=>x.hold).length,2);
 assert.match(v.stemRuns[1].mathml,/display="block"/);assert.equal(v.parts[0].prompt,"別の設問");
 assert(v.parts[0].columnRuns[0][0].mathml);assert(v.parts[0].choices[0].cellRuns[0][0].mathml);
});
test("exact substitutions only, arbitrary source labels, subpart prompts and author MathML preserved",()=>{
 const r=structuredClone(raw);r.stem="原文　旧形式・演習配点（1欄5点）　B問題　原文";r.parts[0].prompt="原文";r.parts.push(structuredClone(r.parts[0]));
 const v=view(r);presentPaper([v],[r],record);assert.equal(v.stem,r.stem);assert.equal(v.parts[0].prompt,"原文");assert.equal(v.section,undefined);
 const z=structuredClone(raw);z.stem="図中の量";z.stemRuns=[{text:"図中の量"},{mathml:math}];z.parts[0].prompt="参照";
 z.parts[0].promptRuns=[{mathml:'<math xmlns="'+ns+'"><mfrac><mn>1</mn></mfrac></math>'}];
 z.parts[0].choices[0].textRuns=[{text:"1",id:"PRIVATE_AFTER_SUBMIT"}];
 const p=view(z);presentPaper([p],[z],record);assert.equal(p.stemRuns[1].mathml,math);
 assert.deepEqual(p.parts[0].promptRuns,[{hold:true}]);assert.deepEqual(p.parts[0].choices[0].textRuns,[{hold:true}]);
});
test("explicit immutable single-part section metadata works even after text-only overlays",()=>{
 const r=structuredClone(raw);r.stem=stem;r.section="B";const v=view(r);presentPaper([v],[r],record);
 assert.equal(v.section,"B");assert(!v.optional);assert.equal(v.number,raw.number);assert(!Object.hasOwn(v,"pastLawUnverified"));
});
test("a closing prose delimiter is not swallowed by a bare math atom; primes and written degrees survive",()=>{
 const r=structuredClone(raw);r.stem=String.raw`（X_1+X_2）、\(R'_1\)、\([{}^\circ]\)。`;
 const v=view(r);presentPaper([v],[r],record);
 assert.equal(v.stemRuns.filter(x=>x.hold).length,0);
 assert.equal(v.stemRuns.filter(x=>x.mathml).length,4);
 assert(v.stemRuns.some(x=>x.text?.includes("）、")));assert(v.stemRuns.some(x=>x.mathml?.includes("′")));
 assert.match(v.stemRuns.at(-2).mathml,/<msup>/);
});
test("bound display-only metadata survives replacement of the original law stem",async()=>{
 const {pastSourceMetadata}=await import("./owner-past.mjs");
 const meta=pastSourceMetadata(raw.stem,record);
 assert.deepEqual(meta,{section:"B",pastLawUnverified:true});
 const updated={...raw,...meta,stem:"新たな合成表示文"};const v=view(updated);
 presentPaper([v],[updated],record);assert.equal(v.section,"B");assert.equal(v.pastLawUnverified,true);
});
test("bare calculator notation binds a whole signed exponent or numeric subscript",()=>{
 const r=structuredClone(raw);r.stem="10^-12、z_12、q^(1/2)";const v=view(r);presentPaper([v],[r],record);
 const m=v.stemRuns.filter(x=>x.mathml).map(x=>x.mathml);
 assert.equal(m.length,3);assert.match(m[0],/<msup>.*<mo>-<\/mo><mn>12<\/mn>/u);assert.match(m[1],/<msub>.*<mn>12<\/mn>/u);
 assert.match(m[2],/<msup>.*<mo>\(<\/mo>/u);
 // Inside explicit TeX, only the first token is the script unless the author groups it.
 assert.match(pastMathML("x^12"),/<msup><mi>x<\/mi><mn>1<\/mn><\/msup><mn>2<\/mn>/u);
});
test("historical reviews drop all source explanation channels for archive and catalog-backed mode A",async()=>{
 const {completedReview}=await import("./worker.mjs");
 const k={correct:3,lines:["private review"],rationales:["private rationale"],formula:"private formula",figure:"private figure",
    imported:["private HTML"],legal:{basis:"private"},teaching:{mathml:["private"]},explanation2way:{detailed:"private"}};
 for(const plan of [{archive:"x",edition:{mode:"A"}},{edition:{mode:"A"}},{archive:"old"}]){
   const r=completedReview(plan,[{slot:"1.1"}],{"1.1":k},{"1.1":"2"});
   assert.deepEqual(r,{"1.1":{correct:3,chosen:"2",answerOnly:true}});
 }
 assert.deepEqual(completedReview({edition:{mode:"D"}},[{slot:"1.1"}],{"1.1":k},{} )["1.1"].lines,k.lines);
});
test("explicit TeX unbraced parenthesized or signed script is held, never reinterpreted as calculator syntax",()=>{
 for(const s of ["x^(1+2)","x^[1+2]","x^-12","x_+2"])assert.equal(pastMathML(s),null);
 assert.match(pastMathML("x^{(1+2)}"),/<msup>/);assert.match(pastMathML("x^{-12}"),/<mn>12<\/mn>/);
});
