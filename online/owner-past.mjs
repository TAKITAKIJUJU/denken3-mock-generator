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
