import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";
import {presentPaper} from "./owner-past.mjs";
import {presentPast,pastPresentationPrefix} from "./past-presentation.mjs";

const sha=b=>createHash("sha256").update(b).digest("hex");
const bytes=o=>Buffer.from(JSON.stringify(o));
const htmlTmpl=readFileSync(new URL("../templates/personal-practice.html.j2",import.meta.url),"utf8");
const jsSrc=readFileSync(new URL("../templates/personal-practice.js",import.meta.url),"utf8");

test("CP26 CSS: inline .source-math is overflow:visible (no gray vertical scrollbar); wide/review/2WAY scroll boxes hide overflow-y",()=>{
  assert.match(htmlTmpl,/\.source-math\s*\{[^}]*display:\s*inline;[^}]*overflow:\s*visible/);
  assert.match(htmlTmpl,/\.source-math\s+math\s*\{[^}]*math-style:\s*normal/);
  assert.match(htmlTmpl,/\.source-math\.source-math-scroll[^{]*\{[^}]*overflow-x:\s*auto;[^}]*overflow-y:\s*hidden/);
  assert.match(htmlTmpl,/\.review-formula\s*\{[^}]*overflow-x:\s*auto;[^}]*overflow-y:\s*hidden/);
  assert.match(htmlTmpl,/\[data-explanation-2way\]\s+\.math-display\s*\{[^}]*overflow-x:\s*auto;[^}]*overflow-y:\s*hidden/);
  assert.doesNotMatch(htmlTmpl,/mo\s*\{[^}]*display:\s*none/);
  assert.match(jsSrc,/function fitWideMath\(/);
  assert.match(jsSrc,/function addStemTables\(/);
});

test("CP26 mathRuns: converts EE multi-letter subscripts while preserving snake_case identifiers and absolute value bars",()=>{
  const q={
    number:"1",
    stem:"図で V_CC=10V, V_BE=0.6V, h_FE=100, v_gs, v_out, I_ab, R_ab, R_bc, μ_max と |V_AB| および snake_case_name を確認する。",
    parts:[{number:"",prompt:"",columns:[],choices:["1","2","3","4","5"].map(t=>({text:t,cells:[],math:""}))}]
  };
  const raw=structuredClone(q);
  presentPaper([q],[raw],{subject:"theory",year:2022});
  const mathml=q.stemRuns.filter(r=>r.mathml).map(r=>r.mathml);
  assert.equal(mathml.length,10);
  assert(mathml.some(m=>m.includes("<msub><mi>V</mi><mrow><mi>C</mi><mi>C</mi></mrow></msub>")));
  assert(mathml.some(m=>m.includes("<msub><mi>μ</mi><mrow><mi>m</mi><mi>a</mi><mi>x</mi></mrow></msub>")));
  assert(q.stemRuns.some(r=>r.text&&r.text.includes("snake_case_name")));
  assert.equal(q.stemRuns.filter(r=>r.hold).length,0);
});

test("CP26 combination table: restores paren labels, named KV, and Var=Val losslessly with MathML while skipping non-uniform choices",()=>{
  const mathFrac='<math xmlns="http://www.w3.org/1998/Math/MathML" display="inline"><mrow><mfrac><mn>1</mn><mi>R</mi></mfrac></mrow></math>';
  const q1={
    number:"1",stem:"空欄（ア）（イ）の組合せを選べ。",
    parts:[{number:"",prompt:"",columns:[],choices:[
      {text:"（ア）：総落差、（イ）：［数式］",textRuns:[{text:"（ア）：総落差、（イ）："},{mathml:mathFrac}],cells:[],math:""},
      {text:"（ア）：自然落差、（イ）：a",textRuns:[{text:"（ア）：自然落差、（イ）：a"}],cells:[],math:""},
      {text:"（ア）：有効落差、（イ）：b",textRuns:[{text:"（ア）：有効落差、（イ）：b"}],cells:[],math:""},
      {text:"（ア）：基準落差、（イ）：c",textRuns:[{text:"（ア）：基準落差、（イ）：c"}],cells:[],math:""},
      {text:"（ア）：位置落差、（イ）：d",textRuns:[{text:"（ア）：位置落差、（イ）：d"}],cells:[],math:""},
    ]}]
  };
  presentPaper([q1],[structuredClone(q1)],{subject:"power",year:2012});
  assert.deepEqual(q1.parts[0].columns,["（ア）","（イ）"]);
  assert.equal(q1.parts[0].choices[0].cells[0],"総落差");
  assert.equal(q1.parts[0].choices[0].cellRuns[1][0].mathml,mathFrac);
  assert.match(q1.parts[0].choices[0].text,/総落差/);

  const q2={
    number:"2",stem:"値の組合せとして正しいものを選べ。",
    parts:[{number:"",prompt:"",columns:[],choices:[
      "導体 A：+x 方向、導体 B：+x 方向",
      "導体 A：+x 方向、導体 B：−x 方向",
      "導体 A：−x 方向、導体 B：+x 方向",
      "導体 A：−x 方向、導体 B：−x 方向",
      "どちらの導体にも力は働かない。"
    ].map(text=>({text,cells:[],math:""}))}]
  };
  presentPaper([q2],[structuredClone(q2)],{subject:"theory",year:2010});
  assert.deepEqual(q2.parts[0].columns,[]);
});

test("CP26 display cleanup: removes mid-sentence PDF hard wraps and normalizes OCR half-width blanks without dropping text",()=>{
  const q={
    number:"8",
    stem:"配線は,    (ｱ)    に\nよる感電又は火災のおそれがないように施設しなければならない。\n2.次の条文は,    (ｲ)    \n又は    (ｳ)    による。",
    parts:[{number:"",prompt:"",columns:[],choices:["1","2","3","4","5"].map(t=>({text:t,cells:[],math:""}))}]
  };
  presentPaper([q],[structuredClone(q)],{subject:"law",year:2026});
  assert.equal(q.stem,"配線は,（ア）による感電又は火災のおそれがないように施設しなければならない。\n2.次の条文は,（イ）又は（ウ）による。");
});

test("CP26 overlay schema: accepts optional validated part.table and question.tables and rejects defective tables fail-closed",async()=>{
  const catalog=sha(bytes({catalog:"cp26"})),archive=sha(bytes({archive:"cp26"}));
  const record={kind:"past",subject:"law",year:2026,term:"first",catalog,archive,numbers:["8"]};
  const plan={
    catalog,archive,authorization:"owner-personal",edition:{mode:"A"},
    entries:[{binding:{slot:"8",meta:{id:"past:law:2026:first:8"}},id:"past:law:2026:first:8",source:"law:2026:first:8",order:[["1","2","3","4","5"]]}]
  };
  const rows=[{number:"8",stem:"old",figure:"",parts:[{number:"",correct:1,columns:[],prompt:"",choices:["a","b","c","d","e"].map(t=>({text:t,math:"",cells:[]}))}]}];
  const makeBank=(data)=>{
    const s=bytes(data),sh=sha(s);
    const idx=bytes({schema:"past-presentation-index/v1",papers:[{identity:{catalog,archive},sha256:sh}]});
    const pin=sha(idx);
    const map=new Map([[pastPresentationPrefix+sh,s],[pastPresentationPrefix+pin,idx]]);
    return {pin,bank:{async get(k){const b=map.get(k);return b?{size:b.byteLength,async arrayBuffer(){return b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength);}}:null;}}};
  };
  const validPaper={
    schema:"past-presentation-paper/v1",identity:{catalog,archive},
    questions:[{
      position:1,number:"8",member:null,object:null,stem:[{text:"本文"}],figure:null,
      tables:[{caption:"条件表",columns:[[{text:"項目"}],[{text:"値"}]],rows:[[[{text:"A"}],[{text:"10"}]]]}],
      parts:[{
        number:"",correct:1,order:["1","2","3","4","5"],sourceIds:[null,null,null,null,null],prompt:[],
        choices:["1","2","3","4","5"].map(n=>[{text:"選択肢"+n}]),
        table:{columns:[[{text:"（ア）"}],[{text:"（イ）"}]],rows:["1","2","3","4","5"].map(n=>[[{text:"X"+n}],[{text:"Y"+n}]])}
      }]
    }]
  };
  const ok=makeBank(validPaper);
  const out=await presentPast(ok.bank,ok.pin,record,plan,rows);
  assert.notEqual(out,rows);
  assert.equal(out[0].stemTables.length,1);
  assert.equal(out[0].stemTables[0].caption,"条件表");
  assert.deepEqual(out[0].parts[0].columns,["（ア）","（イ）"]);
  assert.deepEqual(out[0].parts[0].choices[0].cells,["X1","Y1"]);

  // Duplicate rows in choice table must fail closed and preserve original rows
  const badPaper=structuredClone(validPaper);
  badPaper.questions[0].parts[0].table.rows[4]=badPaper.questions[0].parts[0].table.rows[0];
  const bad=makeBank(badPaper);
  const fallback=await presentPast(bad.bank,bad.pin,record,plan,rows);
  assert.equal(fallback,rows);
});
