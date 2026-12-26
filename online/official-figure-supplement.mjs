// Additional display assets for an already validated native owner-only past paper.
// No assets, answers, permanent identifiers or private material are baked into this module.
const prefix = "cbt/private-official-figures/v1/";
const previousPrefix = "cbt/private-past-presentation/v1/";
const utf8 = new TextEncoder();
const dataPrefix = "data:image/webp;base64,";
const hex = s => typeof s === "string" && /^[a-f0-9]{64}$/.test(s);
const exact = (o, keys) => !!o && typeof o === "object" && !Array.isArray(o) &&
  Object.keys(o).length === keys.length && keys.every(k => Object.hasOwn(o,k));
const equal = (a,b) => JSON.stringify(a) === JSON.stringify(b);
const within = (v,min,max) => Number.isSafeInteger(v) && min<=v && v<=max;
const list = (a,n) => Array.isArray(a) && a.length>0 && a.length<=n;
const guard = ok => { if(!ok) throw new RangeError("official figures unavailable"); };
const digest = async bytes => Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),x=>x.toString(16).padStart(2,"0")).join("");
function identity(v){
  guard(hex(v?.catalog));
  if(exact(v,["catalog","archive"])&&hex(v.archive)) return v.catalog+":a:"+v.archive;
  guard(exact(v,["catalog","members"])&&list(v.members,40)&&v.members.every(hex)&&new Set(v.members).size===v.members.length);
  return v.catalog+":m:"+v.members.join(".");
}
async function json(bank,base,pin,limit){
  guard(hex(pin));
  const b=await bank.get(base+pin);guard(b&&within(b.size,1,limit));
  const raw=await b.arrayBuffer();guard(raw.byteLength===b.size&&await digest(raw)===pin);
  return JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(raw));
}
function uniqueMap(items,convert){
  const out=new Map();for(const item of items){const [k,v]=convert(item);guard(!out.has(k));out.set(k,v);}
  return out;
}
async function pins(bank,pin,previous){
  const index=await json(bank,prefix,pin,192*1024);
  guard(exact(index,["schema","presentationPin","papers"])&&index.schema==="official-figure-index/v1"&&index.presentationPin===previous&&list(index.papers,256));
  const old=await json(bank,previousPrefix,previous,192*1024);
  guard(exact(old,["schema","papers"])&&old.schema==="past-presentation-index/v1"&&list(old.papers,256));
  const native=uniqueMap(old.papers,p=>{guard(exact(p,["identity","sha256"])&&hex(p.sha256)); return [identity(p.identity),p.sha256];});
  return uniqueMap(index.papers,p=>{
    guard(exact(p,["identity","sourcePaperSha256","sha256"])&&hex(p.sourcePaperSha256)&&hex(p.sha256));
    const id=identity(p.identity);guard(native.get(id)===p.sourcePaperSha256);
    return [id,p];
  });
}
const assetKeys=["status","number","part","choice","previousSha256","webpSha256","width","height","pdfSha256","page","clip","base64"];
const compositeKeys=["status","number","part","choice","previousSha256","webpSha256","width","height","segments","base64"];
const segmentKeys=["pdfSha256","page","clip","x","y","width","height","rgbSha256"];
const validClip=c=>Array.isArray(c)&&c.length===4&&c.every(n=>Number.isFinite(n)&&n>=0&&n<=8192)&&c[0]<c[2]&&c[1]<c[3];
function validSources(a){
  if(exact(a,assetKeys)) return hex(a.pdfSha256)&&within(a.page,1,1000)&&validClip(a.clip);
  if(!exact(a,compositeKeys)||!list(a.segments,16)||a.segments.length<2)return false;
  // A composite is an opaque white canvas containing only independently
  // identified, unscaled source rectangles. Pixel identity and the semantic
  // source-role mapping are approved at build time, never inferred here.
  for(const [i,v] of a.segments.entries()){
    if(!exact(v,segmentKeys)||!hex(v.pdfSha256)||!hex(v.rgbSha256)||!within(v.page,1,1000)||!validClip(v.clip)||
       !within(v.x,0,a.width-1)||!within(v.y,0,a.height-1)||!within(v.width,1,a.width-v.x)||!within(v.height,1,a.height-v.y)) return false;
    for(let j=0;j<i;j++){
      const q=a.segments[j];
      if(v.x<q.x+q.width&&q.x<v.x+v.width&&v.y<q.y+q.height&&q.y<v.y+v.height)return false;
    }
  }
  return true;
}
async function image(a,svg){
  guard(typeof svg==="string"&&svg.startsWith("<svg ")&&svg.endsWith("</svg>")&&a?.status==="approved");
  guard(within(a.width,1,8192)&&within(a.height,1,8192)&&a.width*a.height<=16000000&&validSources(a));
  guard(hex(a.previousSha256)&&hex(a.webpSha256)&&await digest(utf8.encode(svg))===a.previousSha256);
  const s=a.base64;
  guard(typeof s==="string"&&s.length%4===0&&s.length+dataPrefix.length<=500000&&/^[A-Za-z0-9+/]+={0,2}$/.test(s));
  const raw=atob(s);guard(raw.length>=26&&btoa(raw)===s);
  const bytes=Uint8Array.from(raw,c=>c.charCodeAt(0)),dv=new DataView(bytes.buffer);
  // Only a single lossless VP8L image. No extra chunks, metadata, links or animation.
  guard(raw.slice(0,4)==="RIFF"&&dv.getUint32(4,true)===bytes.length-8&&raw.slice(8,16)==="WEBPVP8L");
  const n=dv.getUint32(16,true);
  guard(n>=6&&20+n+(n%2)===bytes.length&&(n%2===0||bytes[bytes.length-1]===0)&&bytes[20]===0x2f);
  const dims=dv.getUint32(21,true);
  guard((dims>>>29)===0&&1+(dims&16383)===a.width&&1+((dims>>>14)&16383)===a.height);
  if(a.segments)guard((dims&0x10000000)===0); // static opaque canvas, no alpha hint
  // Full compressed contents are bound to the pre-deployment decode/pixel comparison.
  guard(await digest(bytes)===a.webpSha256);
  return dataPrefix+s;
}
function planId(record,plan,original,out){
  guard(record?.kind==="past"&&record.nativePresentationRequired===true&&record.hold!==true&&
    (record.archive?(!record.status||record.status==="approved"):record.status==="approved")&&
    plan?.authorization==="owner-personal"&&plan.edition?.mode==="A"&&!plan.generated&&!plan.assembly&&!plan.ownerNatural&&!plan.ownerPractice&&
    plan.catalog===record.catalog&&Array.isArray(original)&&Array.isArray(out)&&out!==original&&
    out.length===original.length&&out.length===plan.entries?.length&&list(out,40));
  if(record.archive){
    guard(plan.archive===record.archive&&equal(record.numbers,plan.entries.map(e=>e.binding.slot)));
    return identity({catalog:record.catalog,archive:record.archive});
  }
  guard(!plan.archive&&equal(record.keys,plan.keys)&&equal(plan.edition.keys,plan.keys)&&plan.objects?.length===out.length);
  return identity({catalog:record.catalog,members:record.keys});
}
async function replaceAssets(pack,nativeRows,original,plan){
  const groups=new Map();
  for(const a of pack.assets){
    // An unaddressable item is an ambiguous pack; do not guess which question it belongs to.
    guard(typeof a?.number==="string"&&/^[1-9][0-9]?$/.test(a.number));
    const group=groups.get(a.number)??[];group.push(a);groups.set(a.number,group);
  }
  const changed=nativeRows.slice();
  for(const [i,q] of nativeRows.entries()){
    const group=groups.get(q.number),entry=plan.entries[i];
    if(!group||q===original[i]||entry?.binding?.slot!==q.number||nativeRows.some((r,j)=>j!==i&&r.number===q.number))continue;
    const stems=group.filter(a=>a.part===0&&a.choice===0);
    if(stems.length===1){
      try {changed[i]={...q,figure:await image(stems[0],q.figure)};} catch {}
    }
    const candidates=group.filter(a=>!(a.part===0&&a.choice===0));
    if(!candidates.length)continue;
    try{
      const bySlot=uniqueMap(candidates,a=>{guard(within(a.part,1,q.parts.length)&&within(a.choice,1,5));return [a.part+"."+a.choice,a];});
      let matched=0;
      const parts=[];
      for(const [j,p] of q.parts.entries()){
        guard(Array.isArray(p.choices)&&p.choices.length===5&&Array.isArray(entry.order?.[j])&&entry.order[j].length===5);
        const choices=[];
        for(const [k,c] of p.choices.entries()){
          const a=bySlot.get((j+1)+"."+(k+1));
          if(!c.math){guard(!a);choices.push(c);continue;}
          // All existing choice diagrams in this question must have unambiguous reviewed replacements.
          guard(a);const math=await image(a,c.math);matched++;choices.push({...c,math});
        }
        parts.push(choices.some((c,k)=>c!==p.choices[k])?{...p,choices}:p);
      }
      guard(matched===candidates.length);
      changed[i]={...changed[i],parts};
    }catch{} // Retain ALL original choice images of this question, including across B subparts.
  }
  return changed.some((q,i)=>q!==nativeRows[i])?changed:nativeRows;
}
// Factory is statically constructed by publication(), never selectable from a request.
export function officialFigureReader(pin,previous){
  if(!hex(pin)||!hex(previous))return null;
  const memo=new WeakMap();
  return async (bank,record,plan,original,out)=>{
    try{
      const id=planId(record,plan,original,out);
      let all=memo.get(bank);
      if(!all){all=await pins(bank,pin,previous);memo.set(bank,all);}
      const ref=all.get(id);if(!ref)return out;
      const p=await json(bank,prefix,ref.sha256,8*1024*1024);
      guard(exact(p,["schema","presentationPin","identity","sourcePaperSha256","assets"])&&
        p.schema==="official-figure-paper/v1"&&p.presentationPin===previous&&identity(p.identity)===id&&
        p.sourcePaperSha256===ref.sourcePaperSha256&&list(p.assets,256));
      return await replaceAssets(p,out,original,plan);
    }catch{return out;}
  };
}
