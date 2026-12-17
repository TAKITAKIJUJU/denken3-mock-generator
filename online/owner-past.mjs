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

export async function readPaper(env,r){
  const object=await env.BANK.get("cbt/v1/"+r.archive);
  if(!object || object.size>4000000) throw new RangeError("paper");
  const data=await object.arrayBuffer();
  const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",data)),x=>x.toString(16).padStart(2,"0")).join("");
  if(digest!==r.archive) throw new RangeError("paper digest");
  const stream=new Response(data).body.pipeThrough(new DecompressionStream("gzip"));
  const rows=await new Response(stream).json();
  if(rows.length!==r.count || rows.some((q,i)=>q.number!==r.numbers[i])) throw new RangeError("positions");
  return rows;
}

export function planPaper(r,auth){
  const entries=r.numbers.map(number=>{
    const source=[r.subject,r.year,r.term,number].join(":");
    const meta={id:"past:"+source,family:"past:"+source,topic:"過去問",secondary:[],revision:1};
    const order=Array.from({length:+number>(r.subject==="law"?10:14)?2:1},()=>["1","2","3","4","5"]);
    return {binding:{meta,slot:number},id:meta.id,family:meta.family,source,order};
  });
  const keys=entries.map(e=>e.id);
  const edition={mode:"A",keys,choices:r.choices,rules:{subject:r.subject,revision:1,
    sitting:[r.subject,r.year,r.term].join(":")}};
  return {catalog:r.catalog,archive:r.archive,authorization:auth.mode,entries,edition,keys,
    choices:r.choices,seconds:r.seconds,maximum:r.maximum,label:r.title,note:""};
}
