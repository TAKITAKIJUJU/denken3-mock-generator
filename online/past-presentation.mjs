// Optional, owner-only, presentation-only: authenticated paper resolution and
// exact original object reads happen BEFORE this layer. A rejected layer must
// never prevent the original attempt from being scored or resumed.
import {fingerprint,validPastAcceptedOrdinals} from "./contracts.mjs";
export const pastPresentationPrefix="cbt/private-past-presentation/v1/";
const hex=v=>typeof v==="string"&&v.length===64&&/^[0-9a-f]+$/.test(v);
const obj=o=>o!==null&&typeof o==="object"&&!Array.isArray(o);
const exact=(o,ks)=>obj(o)&&Object.keys(o).length===ks.length&&ks.every(k=>Object.hasOwn(o,k));
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const check=x=>{if(!x)throw new RangeError("past presentation unavailable");};
const id=v=>typeof v==="string"&&v.length>0&&v.length<=128&&/^[a-zA-Z0-9:_@.+-]+$/.test(v);
const str=(s,n)=>typeof s==="string"&&s.length<=n&&!/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/u.test(s);
const escaped=s=>s.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const arr=(a,n,min=0)=>Array.isArray(a)&&a.length>=min&&a.length<=n;
const mathNS="http://www.w3.org/1998/Math/MathML",svgNS="http://www.w3.org/2000/svg";
const mathLeaves=new Set(["mi","mn","mo","mtext"]);
const arity={math:null,mrow:null,msqrt:null,mfrac:2,msub:2,msup:2,msubsup:3,mover:2};
function mathTree(root) {
  let nodes=0;
  function walk(n,depth) {
    check(++nodes<=256&&depth<=24&&(exact(n,["tag","children"])||exact(n,["tag","attrs","children"]))&&typeof n.tag==="string"&&arr(n.children,64,1));
    const tag=n.tag;
    check((tag==="math")===(depth===0));
    const attrs=Object.hasOwn(n,"attrs")?n.attrs:{};
    check(obj(attrs));
    const allowed=tag==="math"?{display:["inline","block"]}:tag==="mover"?{accent:["true","false"]}:
      mathLeaves.has(tag)?{mathvariant:["normal","italic","bold","bold-italic","double-struck","sans-serif"]}:{};
    let at="";
    for(const [k,v] of Object.entries(attrs)){
      check(Object.hasOwn(allowed,k)&&allowed[k].includes(v));at+=' '+k+'="'+v+'"';
    }
    let body;
    if (mathLeaves.has(tag)) {
      check(n.children.length===1&&str(n.children[0],256)&&(n.children[0].trim()||tag==="mtext"&&/^[ \u00a0\u2009]+$/u.test(n.children[0])));
      body=escaped(n.children[0]);
    } else {
      check(Object.hasOwn(arity,tag)&&(arity[tag]===null||n.children.length===arity[tag]));
      body=n.children.map(ch=>walk(ch,depth+1)).join("");
    }
    return "<"+tag+(depth===0?' xmlns="'+mathNS+'"':"")+at+">"+body+"</"+tag+">";
  }
  const out=walk(root,0);check(out.length<=16384);return out;
}
const numPattern="-?(?:0|[1-9][0-9]{0,3})(?:\\.[0-9]{1,5})?";
const numRE=new RegExp("^"+numPattern+"$");
const num=s=>str(s,16)&&numRE.test(s)&&Math.abs(Number(s))<=4096;
const coords=s=>str(s,1536)&&s.length>0?s.trim().split(/[ ,]+/):[];
const color=s=>["none","black","white","gray","grey","red","blue","green","orange","purple","brown","navy","currentColor"].includes(s)||/^#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?$/.test(s);
const geometry={
  svg:["viewBox"],g:[],title:[],line:["x1","y1","x2","y2"],rect:["x","y","width","height","rx","ry"],
  circle:["cx","cy","r"],ellipse:["cx","cy","rx","ry"],polyline:["points"],polygon:["points"],path:["d"],text:["x","y","font-size","text-anchor"]
};
const paint=["stroke","fill","stroke-width","stroke-linecap","stroke-linejoin","stroke-dasharray"];
function safeAttribute(k,v) {
  if (!str(v,1536)||!v.length)return false;
  if (k==="viewBox") {const a=coords(v);return a.length===4&&a.every(num)&&+a[2]>0&&+a[3]>0;}
  if (k==="points") {const a=coords(v);return a.length>=4&&a.length<=160&&a.length%2===0&&a.every(num);}
  // Fixed drawing-only alphabet: no URLs, references, definitions, images or styles.
  if (k==="d")return v.length<=1024&&/^[Mm][MmLlHhVvCcSsQqTtAaZz0-9., +\-]*$/.test(v);
  if (k==="stroke"||k==="fill")return color(v);
  if (k==="stroke-dasharray") {const a=coords(v);return a.length>=1&&a.length<=8&&a.every(s=>num(s)&&+s>=0);}
  if (k==="stroke-linecap")return ["butt","round","square"].includes(v);
  if (k==="stroke-linejoin")return ["bevel","round","miter"].includes(v);
  if (k==="text-anchor")return ["start","middle","end"].includes(v);
  return num(v)&&(!["width","height","r","rx","ry","stroke-width","font-size"].includes(k)||+v>=0);
}
function svgTree(root) {
  if (root===null)return "";
  let nodes=0;
  function walk(n,depth) {
    check(++nodes<=512&&depth<=12&&exact(n,["tag","attrs","children"])&&obj(n.attrs)&&arr(n.children,360));
    const tag=n.tag;
    check(typeof tag==="string"&&Object.hasOwn(geometry,tag)&&(tag==="svg")===(depth===0));
    if (!depth)check(Object.hasOwn(n.attrs,"viewBox")&&n.children.length);
    let at="";
    for(const [k,v] of Object.entries(n.attrs)) {
      check((geometry[tag].includes(k)||(tag!=="title"&&paint.includes(k)))&&safeAttribute(k,v));
      at+=' '+k+'="'+escaped(v)+'"';
    }
    let body="";
    if(tag==="text"||tag==="title") {
      check(n.children.length===1&&str(n.children[0],256)&&n.children[0].trim());
      body=escaped(n.children[0]);
    } else if(tag==="svg"||tag==="g") body=n.children.map(ch=>walk(ch,depth+1)).join("");
    else check(!n.children.length);
    return "<"+tag+(depth===0?' xmlns="'+svgNS+'"':"")+at+">"+body+"</"+tag+">";
  }
  const markup=walk(root,0);check(markup.length<=49152);return markup;
}
// The rich-text overlay has typed math tokens; raw TeX/HTML never becomes a
// substitute for checked math in newly admitted text (ordinary x < y is OK).
const prose=(s,n)=>str(s,n)&&!/[\\][$()[\]a-zA-Z]|\$|<\/?[a-zA-Z][^<>]*>/u.test(s);
function field(runs,allowEmpty=false,allowDiagram=false) {
  check(arr(runs,80,allowEmpty?0:1));
  let plain="",diagram="";
  const rich=runs.map(r=>{
    if (exact(r,["text"])) {check(prose(r.text,4096)&&r.text.length);plain+=r.text;return {text:r.text};}
    if (exact(r,["text","underline"])) {check(r.underline===true&&prose(r.text,4096)&&r.text.length);plain+=r.text;return {text:r.text,underline:true};}
    if (allowDiagram&&exact(r,["diagram","alt"])) {
      check(!diagram && r.diagram!==null && prose(r.alt,512) && r.alt.trim() &&
        !/原図の[（(]\s*[1-5１-５]\s*[)）]/u.test(r.alt));
      diagram=svgTree(r.diagram);plain+=r.alt;return {text:r.alt};
    }
    check(exact(r,["math","alt"])&&prose(r.alt,512)&&r.alt.trim());
    plain+=r.alt;return {mathml:mathTree(r.math)};
  });
  check(plain.length<=16384&&(allowEmpty||plain.trim()));
  return {plain,rich,diagram};
}
function identity(v){
  check(obj(v)&&hex(v.catalog));
  if(Object.hasOwn(v,"archive"))check(exact(v,["catalog","archive"])&&hex(v.archive));
  else check(exact(v,["catalog","members"])&&arr(v.members,40,1)&&v.members.every(hex)&&new Set(v.members).size===v.members.length);
  return v;
}
const token=v=>v.catalog+":"+(v.archive??v.members.join("."));
async function readPinned(bank,pin,limit) {
  check(hex(pin));const b=await bank.get(pastPresentationPrefix+pin);
  check(b&&Number.isSafeInteger(b.size)&&b.size>0&&b.size<=limit);
  const raw=await b.arrayBuffer();check(raw.byteLength===b.size);
  const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",raw)),x=>x.toString(16).padStart(2,"0")).join("");
  check(digest===pin);return JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(raw));
}
function tableSpec(t,expectedRows=null) {
  const hasCaption=obj(t)&&Object.hasOwn(t,"caption");
  check(exact(t,hasCaption?["caption","columns","rows"]:["columns","rows"])&&
    (!hasCaption||(prose(t.caption,256)&&t.caption.trim()))&&
    arr(t.columns,14,2)&&arr(t.rows,expectedRows??30,expectedRows??1));
  const cols=t.columns.map(rs=>field(rs,false,false));
  const rows=t.rows.map(r=>{
    check(arr(r,cols.length,cols.length));
    return r.map(rs=>field(rs,true,false));
  });
  if(expectedRows===5){
    check(new Set(rows.map(r=>JSON.stringify(r.map(c=>c.plain.normalize("NFKC").trim())))).size===5);
  }
  return {
    ...(hasCaption?{caption:t.caption}:{}),
    columns:cols.map(c=>c.plain),columnRuns:cols.map(c=>c.rich),
    rows:rows.map(r=>r.map(c=>c.plain)),rowRuns:rows.map(r=>r.map(c=>c.rich))
  };
}
async function overlay(bank,pin,record,plan,rows) {
  check(record?.kind==="past"&&plan.authorization==="owner-personal"&&plan.edition.mode==="A"&&
    !plan.generated&&!plan.assembly&&plan.catalog===record.catalog&&rows.length===plan.entries.length);
  const archive=!!record.archive;
  if(archive)check(plan.archive===record.archive&&same(record.numbers,plan.entries.map(e=>e.binding.slot)));
  else check(!plan.archive&&same(record.keys,plan.keys)&&same(plan.edition.keys,plan.keys)&&plan.objects?.length===rows.length);
  const ident=identity(archive?{catalog:plan.catalog,archive:plan.archive}:{catalog:plan.catalog,members:plan.keys});
  const index=await readPinned(bank,pin,192*1024);
  check(exact(index,["schema","papers"])&&index.schema==="past-presentation-index/v1"&&arr(index.papers,256,1));
  const pins=new Map();
  for(const e of index.papers){
    check(exact(e,["identity","sha256"])&&hex(e.sha256));
    const k=token(identity(e.identity));check(!pins.has(k));pins.set(k,e.sha256);
  }
  const shard=pins.get(token(ident));if(!shard)return rows;
  const data=await readPinned(bank,shard,2*1024*1024);
  check(exact(data,["schema","identity","questions"])&&data.schema==="past-presentation-paper/v1"&&
    token(identity(data.identity))===token(ident)&&arr(data.questions,rows.length,1));
  const changed=rows.slice(),seen=new Set();
  for(const q of data.questions){
    const hasTables=obj(q)&&Object.hasOwn(q,"tables");
    check(exact(q,["position","number","member","object","stem","figure","parts",...(hasTables?["tables"]:[])])&&
      Number.isSafeInteger(q.position)&&q.position>0&&q.position<=rows.length&&!seen.has(q.position));
    seen.add(q.position);const i=q.position-1,src=rows[i],entry=plan.entries[i];
    check(typeof q.number==="string"&&/^[1-9][0-9]?$/.test(q.number)&&q.number===src.number&&q.number===entry.binding.slot);
    if(archive)check(q.member===null&&q.object===null&&record.numbers[i]===q.number&&
      entry.source===[record.subject,record.year,record.term,q.number].join(":")&&
      entry.id==="past:"+entry.source&&entry.binding.meta.id===entry.id);
    else check(hex(q.member)&&hex(q.object)&&q.member===plan.keys[i]&&q.object===plan.objects[i]&&
      q.object===entry.binding.object&&await fingerprint(entry.binding)===q.member&&await fingerprint(src)===q.object);
    check(arr(q.parts,4,1)&&q.parts.length===src.parts.length&&q.parts.length===entry.order.length);
    const stem=field(q.stem);
    const stemTables=hasTables?(check(arr(q.tables,4,1)),q.tables.map(t=>tableSpec(t))):null;
    const parts=q.parts.map((p,j)=>{
      const old=src.parts[j];
      const answerSet=Object.hasOwn(old,"accepted_ordinals");
      const hasTable=obj(p)&&Object.hasOwn(p,"table");
      check(exact(p,["number","correct","order","sourceIds","prompt","choices",...(answerSet?["accepted_ordinals"]:[]),...(hasTable?["table"]:[])])&&
        validPastAcceptedOrdinals(plan,{...src,optional:plan.choices?.includes(i)??false},old)&&
        (!answerSet||same(p.accepted_ordinals,old.accepted_ordinals))&&old.number===p.number&&
        Number.isInteger(p.correct)&&p.correct>=1&&p.correct<=5&&p.correct===old.correct&&
        arr(old.choices,5,5)&&arr(p.order,5,5)&&p.order.every(id)&&new Set(p.order).size===5&&same(p.order,entry.order[j])&&
        arr(p.sourceIds,5,5)&&same(p.sourceIds,old.choices.map(c=>Object.hasOwn(c,"id")?c.id:null))&&
        (p.sourceIds.every(id)&&new Set(p.sourceIds).size===5 || archive&&p.sourceIds.every(id=>id===null))&&
        (archive?same(p.order,["1","2","3","4","5"]):same(p.order,p.sourceIds))&&arr(p.choices,5,5));
      const prompt=field(p.prompt,true);
      const table=hasTable?tableSpec(p.table,5):null;
      const choices=p.choices.map((rs,k)=>{
        const f=field(rs,false,true);
        return {...old.choices[k],text:f.plain,textRuns:f.rich,math:f.diagram,
          cells:table?table.rows[k]:[],...(table?{cellRuns:table.rowRuns[k]}:{})};
      });
      check(new Set(choices.map(c=>c.text.normalize("NFKC").trim())).size===5);
      const diagrams=choices.map(c=>c.math).filter(Boolean);check(new Set(diagrams).size===diagrams.length);
      return {...old,prompt:prompt.plain,promptRuns:prompt.rich,
        columns:table?table.columns:[],...(table?{columnRuns:table.columnRuns}:{}),choices};
    });
    changed[i]={...src,stem:stem.plain,stemRuns:stem.rich,figure:svgTree(q.figure),
      ...(stemTables?{stemTables}:{}),parts};
  }
  return changed;
}
// Pin comes only from the owner build. No request parameter/binding/URL can
// select private presentation bytes. Fail closed on the WHOLE layer; preserve
// unpatched, hash-verified originals, including during transient R2 failure.
export async function presentPast(bank,pin,record,plan,rows){
  if(!pin||!record||record.kind!=="past"||plan?.authorization!=="owner-personal")return rows;
  try{return await overlay(bank,pin,record,plan,rows);}catch{return rows;}
}
