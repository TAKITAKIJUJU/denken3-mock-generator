// Private fixed papers. Only the authenticated owner receives a registry.
// The hash in the frozen plan binds the exact question, rubric and review bytes.
export function ownerPapers(records,pin,auth){
  const registry=new Map();
  if(auth?.ok && auth.mode==="owner-personal"){
    for(const r of records)if(r.archive && r.catalog===pin && r.kind==="past")
      registry.set(r.archive,r);
  }
  return registry;
}

async function readPinned(env,r){
  const object=await env.BANK.get("cbt/v1/"+r.archive);
  if(!object || object.size>4000000) throw new RangeError("paper");
  const data=await object.arrayBuffer();
  const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",data)),x=>x.toString(16).padStart(2,"0")).join("");
  if(digest!==r.archive) throw new RangeError("paper digest");
  const stream=new Response(data).body.pipeThrough(new DecompressionStream("gzip"));
  return new Response(stream).json();
}

export async function readPaper(env,r){
  const rows=await readPinned(env,r);
  if(rows.length!==r.count || rows.some((q,i)=>q.number!==r.numbers[i])) throw new RangeError("positions");
  if(r.renderedMath) restoreMath(rows,r.renderedMath);
  if(r.subject==="law" && r.year>=2012 && rows.some(q=>q.parts.some(p=>p.imported))){
    const dict=await readPinned(env,{archive:"0113d201d16a53861eb97c6980673a5e0cea115e704906e67015074f0dc05855"});
    for(const row of rows)for(const part of row.parts){
      if(part.imported)part.imported=part.imported.map(text=>restoreInline(text,dict));
    }
  }
  return rows;
}

// Apply only to the freshly decoded private copy, never to a stored attempt.
export function restoreMath(rows,formulas){
  const marker="<small>数式データ未収録（元の解説も参照）</small>";
  let i=0;
  for(const row of rows)for(const part of row.parts){
    if(!part.imported) continue;
    part.imported[0]=part.imported[0].replaceAll(marker,()=>{
      const html=formulas[i++];
      if(!html?.startsWith("<math ") || !html.endsWith("</math>")) throw new RangeError("missing MathML");
      return html;
    });
  }
  if(i!==formulas.length)throw new RangeError("unused MathML");
}

export function planPaper(r,auth){
  const entries=r.numbers.map((number,i)=>{
    const source=[r.subject,r.year,r.term,number].join(":");
    const meta={id:"past:"+source,family:"past:"+source,topic:"過去問",secondary:[],revision:1};
    const order=Array.from({length:r.partCounts?.[i] ?? (+number>(r.subject==="law"?10:14)?2:1)},()=>["1","2","3","4","5"]);
    return {binding:{meta,slot:number},id:meta.id,family:meta.family,source,order};
  });
  const keys=entries.map(e=>e.id);
  const edition={mode:"A",keys,choices:r.choices,rules:{subject:r.subject,revision:1,
    sitting:[r.subject,r.year,r.term].join(":")}};
  return {catalog:r.catalog,archive:r.archive,authorization:auth.mode,entries,edition,keys,
    choices:r.choices,seconds:r.seconds,maximum:r.maximum,label:r.title,note:""};
}

export function restoreInline(text,dict){
  const ref=/&lt;(?:span|div) class=&quot;(?:inline|math-display)&quot; data-m=&quot;(\d+)&quot;&gt;&lt;\/(?:span|div)&gt;/g;
  const result=text.replace(ref,(_,id)=>{
    const html=dict[id]?.html;
    if(!html?.startsWith("<math ") || !html.endsWith("</math>"))throw new RangeError("missing inline math");
    return html;
  });
  if(result.includes("data-m="))throw new RangeError("unresolved math");
  return result;
}

// Display only. This function receives an already allowlisted question view. Never project
// a raw question/part/choice wholesale: archives include the rubric in those same objects.
const MATH_NS="http://www.w3.org/1998/Math/MathML";
const HOLD_MATH="数式表示保留（原典照合が必要です）";
const failMath=()=>{throw new RangeError("unsupported display formula");};
const xmlText=s=>s.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
const tag=(name,children)=>"<"+name+">"+children+"</"+name+">";
const Greek=Object.freeze(Object.fromEntries((
  "alpha α beta β gamma γ delta δ epsilon ϵ varepsilon ε zeta ζ eta η theta θ vartheta ϑ "+
  "iota ι kappa κ lambda λ mu μ nu ν xi ξ pi π varpi ϖ rho ρ sigma σ tau τ upsilon υ "+
  "phi ϕ varphi φ chi χ psi ψ omega ω Gamma Γ Delta Δ Theta Θ Lambda Λ Xi Ξ Pi Π Sigma Σ "+
  "Upsilon Υ Phi Φ Psi Ψ Omega Ω").split(" ").reduce((a,v,i)=>i%2?(a[a.length-1].push(v),a):[...a,[v]],[])));
const ops=Object.freeze(Object.fromEntries([
  ["times","×"],["cdot","·"],["div","÷"],["pm","±"],["mp","∓"],["le","≤"],["leq","≤"],
  ["ge","≥"],["geq","≥"],["approx","≈"],["simeq","≃"],["equiv","≡"],["neq","≠"],["ne","≠"],
  ["propto","∝"],["infty","∞"],["angle","∠"],["parallel","∥"],["perp","⊥"],["circ","∘"],
  ["degree","°"],["to","→"],["rightarrow","→"],["leftarrow","←"],["leftrightarrow","↔"],
  ["Rightarrow","⇒"],["Leftrightarrow","⇔"],["therefore","∴"],["because","∵"],
  ["sim","∼"],["ll","≪"],["odot","⊙"],["sum","∑"],["int","∫"],["partial","∂"],["nabla","∇"],["ldots","…"],["cdots","⋯"],
  ["ell","ℓ"],["%", "%"],["#","#"],["{","{"],["}","}"],["|","‖"]
]));
const rootTag=(s,display)=>'<math xmlns="'+MATH_NS+'" display="'+(display?"block":"inline")+'">'+s+"</math>";
// Conservative, bounded expression grammar. Unsupported commands, mismatched groups,
// incomplete fractions/scripts etc. HOLD the entire expression; never guess missing tokens.
export function pastMathML(source,display=false){
  if(typeof source!=="string"||!source.trim()||source.length>2048)return null;
  let i=0, budget=800, depth=0;
  const space=()=>{while(/\s/u.test(source[i]??"!"))i++;};
  function group(){
    space();if(source[i++]!=="{")failMath();
    const body=list("}");if(!body)failMath();return tag("mrow",body);
  }
  function literal(){
    space();if(source[i++]!=="{")failMath();
    const j=source.indexOf("}",i);if(j<0)failMath();const raw=source.slice(i,j);
    if(!raw||/[{}\\$^_\u0000-\u001f]/u.test(raw))failMath();
    i=j+1;return raw;
  }
  function command(){
    const m=/^[A-Za-z]+|^[^A-Za-z]/u.exec(source.slice(i));
    if(!m)failMath();i+=m[0].length;return m[0];
  }
  function atom(single=false){
    if(--budget<0)failMath();let ch=source[i];
    if(ch==="{")return group();
    if(ch==="\\"){
      i++;const cmd=command();
      if(Object.hasOwn(Greek,cmd))return tag("mi",Greek[cmd]);
      if(Object.hasOwn(ops,cmd))return tag("mo",xmlText(ops[cmd]));
      if(["frac","dfrac","tfrac"].includes(cmd))return tag("mfrac",group()+group());
      if(cmd==="sqrt"){
        space();let index;if(source[i]==="["){i++;index=list("]");if(!index)failMath();}
        const rad=group();return index?tag("mroot",rad+tag("mrow",index)):tag("msqrt",rad);
      }
      if(["text","textrm","operatorname"].includes(cmd))return tag(cmd==="operatorname"?"mi":"mtext",xmlText(literal()));
      if(["mathrm","mathbf","mathit"].includes(cmd))return '<mrow mathvariant="'+({mathrm:"normal",mathbf:"bold",mathit:"italic"})[cmd]+'">'+group()+'</mrow>';
      if(["sin","cos","tan","cot","log","ln","exp","max","min","lim","det"].includes(cmd))return '<mi mathvariant="normal">'+cmd+"</mi>";
      if(["vec","hat","bar","overline","dot","ddot"].includes(cmd)){const b=group();return '<mover accent="true">'+b+tag("mo",({vec:"→",hat:"^",bar:"¯",overline:"¯",dot:"˙",ddot:"¨"})[cmd])+"</mover>";}
      if([",",":",";"," ","quad","qquad"].includes(cmd))return tag("mtext",({"quad":"\u2003","qquad":"\u2003\u2003"})[cmd]??"\u2009");
      if(cmd==="left"||cmd==="right"){
        // Never discard pair information or turn an unbalanced pair into a plausible formula.
        if(cmd!=="left")failMath();
        space();const l=source[i++],r={"(":")","[":"]","|":"|"}[l];if(!r)failMath();
        const body=list("\\right");space();if(source[i++]!==r)failMath();
        return tag("mrow",tag("mo",l)+body+tag("mo",r));
      }
      failMath();
    }
    if(/[0-9]/u.test(ch??"!")){
      const n=single?ch:/^\d+(?:\.\d+)?/.exec(source.slice(i))[0];i+=n.length;return tag("mn",n);
    }
    if(/[A-Za-z\u0370-\u03ffµΩℓ]/u.test(ch??"!")){i++;return tag("mi",xmlText(ch));}
    if(ch==="("||ch==="["){i++;const end=ch==="("?")":"]";const body=list(end);return tag("mrow",tag("mo",ch)+body+tag("mo",end));}
    if(ch&&"+-−=×÷*/:.,|<>±∓≈≠≡≤≥∥∞∠°%→⇒·∙′″!∑∫∂√〜".includes(ch)){i++;return tag("mo",xmlText(ch));}
    failMath();
  }
  function list(end){
    if(++depth>24)failMath();let s="";
    while(i<source.length){space();if(i===source.length)break;
      if(end&&source.startsWith(end,i)){i+=end.length;depth--;return s;}
      // A printed degree without a quantity (e.g. a bracketed unit or {}^\circ)
      // is not an unknown variable. Preserve an explicit empty base on isotope scripts.
      let a;
      if(source.startsWith("{}",i)&&/[_^]/u.test(source[i+2]??"!")){i+=2;a="<mrow></mrow>";}
      else if(source[i]==="^"&&/^(?:\^\\circ(?![A-Za-z])|\^\{\\circ\})/u.test(source.slice(i)))a="<mrow></mrow>";
      else a=atom();
      let sub,sup;space();
      while(source[i]==="_"||source[i]==="^"||source[i]==="'"){
        if(source[i]==="'"){if(sup)failMath();let n=0;while(source[i]==="'"){i++;n++;}if(n>4)failMath();sup=tag("mo","′".repeat(n));space();continue;}
        const op=source[i++];space();
        // In TeX an unbraced signed or parenthesized "script" takes only its
        // first token. Refuse that ambiguous notation rather than imply the
        // whole following expression is superscripted. Bare calculator input
        // is separately recognized and explicitly grouped before this stage.
        if(/^[+−(\[)-]/u.test(source.slice(i)))failMath();
        const arg=source[i]==="{"?group():atom(true);
        if(op==="_"){if(sub)failMath();sub=arg;}else{if(sup)failMath();sup=arg;}space();
      }
      if(sub&&sup)a=tag("msubsup",a+sub+sup);else if(sub)a=tag("msub",a+sub);else if(sup)a=tag("msup",a+sup);s+=a;
    }
    depth--;if(end)failMath();return s;
  }
  try{const body=list("");return body?rootTag(tag("mrow",body),display):null;}catch{return null;}
}

// Pinned display-overlays use a stricter closed vocabulary than the runtime emitter:
// just the math namespace, text leaves and approved layout nodes, no attributes/annotations.
function safePinnedMath(s){
  if(typeof s!=="string"||s.length>16384||!s.endsWith("</math>"))return false;
  const open=s.match(/^<math xmlns="http:\/\/www\.w3\.org\/1998\/Math\/MathML"(?: display="(?:inline|block)")?>/);
  if(!open)return false;
  const inner=s.slice(open[0].length,-7);
  const re=/<(\/?)(msubsup|mover|mrow|mi|mn|mo|mtext|mfrac|msqrt|msup|msub)(?: (mathvariant|accent)="([^"<>]{1,16})")?>|[^<]+/gy;
  const leaf=n=>["mi","mn","mo","mtext"].includes(n);
  const arity={mfrac:2,msup:2,msub:2,msubsup:3,mover:2};
  const st=[];let pos=0,roots=0,count=0;
  while(pos<inner.length){const m=re.exec(inner);if(!m||m.index!==pos||++count>1500)return false;pos=re.lastIndex;
    if(m[2]){
      if(m[3] && (m[1] || !(m[3]==="accent"&&m[2]==="mover"&&["true","false"].includes(m[4]) ||
        m[3]==="mathvariant"&&leaf(m[2])&&["normal","italic","bold","bold-italic","double-struck","sans-serif"].includes(m[4]))))return false;
      if(m[1]){const top=st.pop();if(top?.name!==m[2]||!top.children||(arity[top.name]&&top.children!==arity[top.name]))return false;}
      else{if(st.length>=32||leaf(st.at(-1)?.name))return false;if(st.length)st.at(-1).children++;else roots++;st.push({name:m[2],children:0});}
    }else{if(!leaf(st.at(-1)?.name)||/[\u0000-\u001f\u007f>]|&(?!amp;|lt;|gt;|quot;)/u.test(m[0]))return false;st.at(-1).children++;}
  }return roots>0&&!st.length;
}
const closeOf={"$":"$","$$":"$$","\\(":"\\)","\\[":"\\]"};
// Undelimited DB text is frequently a mix of prose, ordinary parentheses, and a
// single annotated symbol. Convert only the explicitly delimited *atom*, not the
// following operators/parentheses; guessing the boundaries changes correct formulas.
function bareMath(s,pos,token){
  let i=pos+token.length;const groups=[];
  function group(open,close){
    if(s[i]!==open)return false;
    let n=1;i++;
    while(i<s.length&&n){
      const c=s[i];if(c==="\n"||c==="\r"||c==="$"||/[。！？]/u.test(c))break;
      if(c==="\\"){i+=Math.min(2,s.length-i);continue;}
      i++;if(c===open)n++;if(c===close)n--;
    }return true;
  }
  function macro(cmd){
    if(cmd==="\\left"){
      const j=s.indexOf("\\right",i);if(j>=0&&j-i<=2048){i=j+6;if(i<s.length)i++;}return;
    }
    if(cmd==="\\sqrt")group("[","]");
    while(group("{","}")){}
  }
  if(token.startsWith("\\"))macro(token);
  while(s[i]==="_"||s[i]==="^"){
    i++;if(group("{","}"))continue;
    // Outside TeX delimiters, the DB uses ordinary calculator notation:
    // 10^-12, r_12, x^(1/2). Group the entire written numeric token; the TeX
    // rule of a one-token script would silently turn 10^12 into 10¹ × 2.
    const start=i,n=/^[+−-]?\d+(?:\.\d+)?/u.exec(s.slice(i));
    if(n){i+=n[0].length;groups.push([start,i]);continue;}
    if(s[i]==="("){group("(",")");groups.push([start,i]);continue;}
    const m=/^\\[A-Za-z]+/.exec(s.slice(i));if(m){i+=m[0].length;macro(m[0]);continue;}
    if(/[A-Za-z0-9α-ωΑ-Ω]/u.test(s[i]??"!")){i++;continue;}
    break;
  }
  while(s[i]==="'")i++;
  let tex="",last=pos;for(const [a,b] of groups){tex+=s.slice(last,a)+"{"+s.slice(a,b)+"}";last=b;}
  return {end:i,math:pastMathML(tex+s.slice(last,i))};
}
function mathRuns(text){
  if(typeof text!=="string"||!text)return;
  const re=/\$\$?|\\[()[\]]|[A-Za-z0-9α-ωΑ-Ω]+(?=[_^](?:[({]|\\[A-Za-z]|[+−-]?[0-9]|[A-Za-z](?![A-Za-z])))|\\[A-Za-z]+|<math(?=[\s>])/ug;
  let pos=0,m,found=false;const out=[];
  const addPlain=s=>{if(s)out.push({text:s});};
  while((m=re.exec(text))){
    found=true;let i=m.index,at=i+m[0].length,math=null,end=at;
    addPlain(text.slice(pos,i));
    if(m[0]==="<math"){
      const j=text.indexOf("</math>",at);
      if(j>=0){end=j+7;const val=text.slice(i,end);if(safePinnedMath(val))math=val;}
    }else if(Object.hasOwn(closeOf,m[0])){
      const j=text.indexOf(closeOf[m[0]],at);
      if(j>=0){end=j+closeOf[m[0]].length;math=pastMathML(text.slice(at,j),["$$","\\["].includes(m[0]));}
      else{ // Preserve the surrounding sentence, do not hide it with an unmatched opener.
        const stop=/[\n\r。、！？ぁ-んァ-ン一-龯]/u.exec(text.slice(at));
        end=stop?at+stop.index:text.length;
      }
    }else if(m[0]!=="\\)"&&m[0]!=="\\]"){
      ({end,math}=bareMath(text,i,m[0]));
    }
    out.push(math?{mathml:math}:{hold:true});re.lastIndex=pos=end;
  }
  if(!found)return;addPlain(text.slice(pos));return out;
}
function pinnedRuns(runs){
  if(!Array.isArray(runs)||!runs.length||runs.length>512)return null;
  return runs.flatMap(v=>{
    if(v&&Object.keys(v).length===1&&typeof v.text==="string")return mathRuns(v.text)??[{text:v.text}];
    if(v&&Object.keys(v).length===2&&typeof v.text==="string"&&v.underline===true&&!mathRuns(v.text))return [{text:v.text,underline:true}];
    if(v&&Object.keys(v).length===1&&safePinnedMath(v.mathml))return [{mathml:v.mathml}];
    return [{hold:true}];
  });
}
function field(dest,k,runsName,source){
  const runs=pinnedRuns(source?.[runsName])??mathRuns(dest[k]);if(!runs)return;
  dest[runsName]=runs;dest[k]=runs.map(v=>v.text??(v.hold?HOLD_MATH:"［数式］")).join("");
}
function vector(dest,k,name){
  if(!Array.isArray(dest[k]))return;
  const runs=dest[k].map(text=>mathRuns(text)??null);
  if(runs.some(Boolean)){dest[name]=runs;dest[k]=dest[k].map((text,i)=>runs[i]?.map(v=>v.text??(v.hold?HOLD_MATH:"［数式］")).join("")??text);}
}
function trimProducerPrefix(text,r){
  if(typeof text!=="string")return {stem:text};
  // Reproduce only the exact assembler chain; arbitrary occurrences in an original stem survive.
  const start=/^(?:公式筆記|DB原典（公式PDF未照合）)　/u.exec(text);
  if(!start)return {stem:text};
  let s=text.slice(start[0].length),old=false,section,lawUnverified=false;
  if(r.year<2003&&s.startsWith("旧形式・演習配点（1欄5点）　")){s=s.slice("旧形式・演習配点（1欄5点）　".length);old=true;}
  if(r.subject==="law"&&s.startsWith("現行法令未確認（改正注意）　")){s=s.slice("現行法令未確認（改正注意）　".length);lawUnverified=true;}
  if(old&&/^[AB]問題　/u.test(s)){section=s[0];s=s.slice("B問題　".length);}
  return {stem:s,section,lawUnverified};
}
export function pastSourceMetadata(stem,record){
  const c=trimProducerPrefix(stem,record);
  return {...(c.section?{section:c.section}:{}),...(c.lawUnverified?{pastLawUnverified:true}:{})};
}
// A source can contain context plus the same final question repeated in the choice
// block. Compare the final rendered tokens, not display placeholders: e.g. a
// different fraction can project to the very same plain-text "formula" marker.
function sourceTokens(text,runs) {
  const out=[];
  for (const r of runs??[{text:text??""}]) {
    if (r.hold || (!Object.hasOwn(r,"text")&&!Object.hasOwn(r,"mathml"))) return null;
    if (r.mathml) out.push("m:"+r.mathml);
    else for (const c of r.text.normalize("NFC")) if (!/\s/u.test(c)) out.push((r.underline===true?"u:":"t:")+c);
  }
  return out;
}
function repeatedTail(q,p){
  const a=sourceTokens(q.stem,q.stemRuns), b=sourceTokens(p.prompt,p.promptRuns);
  // Long enough to be a prompt, or exactly the entire source stem; do not hide
  // a single unit, punctuation, subpart marker, or bare expression as a suffix.
  if(!a||!b||!b.length||b.length>a.length||(b.length<4&&b.length!==a.length))return false;
  return b.every((token,i)=>token===a[a.length-b.length+i]);
}
// Only the presentation projection changes: no source row, option, score, or version is edited.
function simpleChoiceProse(s){
  return typeof s==="string" && s.length>0 && s.length<=6000 && !/[\\$`<>^_\u0000-\u0008]/u.test(s);
}
function proseKey(s){
  // Permit line wrapping around Japanese prose. Keep separators inside digits/Latin
  // identifiers meaningful; never equate 1 000, 1,000, and 1000.
  return s.normalize("NFC").trim().replace(/(?<=[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}])[,，]|[,，](?=[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}])/gu,"、")
    .replace(/\s+/gu,(ws,i,str)=>/[\p{Script=Latin}\p{Number}]/u.test(str[i-1]??"")&&/[\p{Script=Latin}\p{Number}]/u.test(str[i+ws.length]??"")?" ":"");
}
function trimDuplicatedChoiceBlock(q,raw){
  if(q.parts?.length!==1||q.stemRuns||raw?.stemRuns||!simpleChoiceProse(q.stem))return;
  const p=q.parts[0],source=raw?.parts?.[0];
  if(p.number||p.columns?.length||source?.columns?.length||p.choices?.length!==5||!p.choices.every((c,i)=>{
    const sc=source?.choices?.[i];
    return !c.math&&!c.cells?.length&&!c.textRuns&&!sc?.math&&!sc?.cells?.length&&!sc?.textRuns&&
      simpleChoiceProse(c.text)&&proseKey(c.text).length>=11;
  }))return;
  const keys=p.choices.map(c=>proseKey(c.text));
  if(new Set(keys).size!==5)return;
  // Require five complete, numbered statements in order, at the end of a single
  // selection question. Any trailing qualification, rich formula, auxiliary data,
  // or sub-question makes the original win. No fuzzy or partial text comparison.
  const markers=[...q.stem.matchAll(/[（(]\s*([1-5１-５])\s*[)）]/gu)];
  if(markers.length<5)return;
  const last=markers.slice(-5);
  if(!last.every((m,i)=>m[1].normalize("NFKC")===String(i+1)))return;
  if(!last.every((m,i)=>proseKey(q.stem.slice(m.index+m[0].length,last[i+1]?.index))===keys[i]))return;
  const prefix=q.stem.slice(0,last[0].index).trimEnd(),key=proseKey(prefix);
  if(!key||key.length>400||!/(?:どれか|いずれか|選べ|選びなさい)[。？?．.]?$/u.test(key))return;
  const full=q.stem;q.stem=prefix;
  if(!p.promptRuns&&!source?.promptRuns&&typeof p.prompt==="string"&&proseKey(p.prompt)===proseKey(full))p.prompt="";
}
export function presentPaper(questions,sourceRows,record){
  for(const [i,q] of questions.entries()){
    const raw=sourceRows?.[i];const clean=trimProducerPrefix(q.stem,record);q.stem=clean.stem;
    if(clean.lawUnverified||raw?.pastLawUnverified===true)q.pastLawUnverified=true;
    if(clean.section)q.section=clean.section;
    else if(["A","B"].includes(raw?.section))q.section=raw.section;
    trimDuplicatedChoiceBlock(q,raw);
    field(q,"stem","stemRuns",raw);
    for(const [j,p] of q.parts.entries()){
      const src=raw?.parts?.[j];field(p,"prompt","promptRuns",src);
      if(repeatedTail(q,p)){p.prompt="";delete p.promptRuns;}
      vector(p,"columns","columnRuns");
      p.choices.forEach((c,k)=>{field(c,"text","textRuns",src?.choices?.[k]);vector(c,"cells","cellRuns");});
    }
  }
}
