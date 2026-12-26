// Content-addressed, read-only post-submission explanations. An independent
// release admission must supply the pin; a draft cannot activate this path.
// CP34 only: an exact owner-authorized grant may refer to the immutable CP33
// draft index without representing it as independent-approved. No generic draft
// bypass: the ordinary pin path and approval check remain unchanged.
// CP40: second exact owner-only fixed grant; no reuse of CP34 grant or approval.
const CP34_OWNER_GRANT_PIN="8c3f691b8aa7f68ff93660fbf2d905461ae21f91453270779f2cdfc54a01dbaf";
const CP34_DRAFT_PIN="09bcd1ec44badcadd965f02adb0507ff9af8d7d13e100ad64c53a19ba6992d51";
const CP34_EXPECTED_GRANT={"schema":"past-explanations-owner-limited-release/v1","admission":"owner-limited-cp34","draft_index_sha256":"09bcd1ec44badcadd965f02adb0507ff9af8d7d13e100ad64c53a19ba6992d51","source_commit":"6b9ea9c225e10c5325dd1acd8905c2307c236584","majors":389,"slots":515,"independent_STEP5B":"HOLD","validity":"CP34-only-20261225"};
const CP40_OWNER_GRANT_PIN="16167b2156ba172f5e83cf74a45899f4b54fb301def9364ffa26928b5bf20da9";
const CP40_DRAFT_PIN="b6690ffd9984c79347719a0d5602dad36f5fcad61e46912b931a955c12fb3426";
const CP40_EXPECTED_GRANT={"schema":"past-explanations-owner-limited-release/v1","admission":"owner-limited-cp40","draft_index_sha256":"b6690ffd9984c79347719a0d5602dad36f5fcad61e46912b931a955c12fb3426","source_audit_sha256":"b4cc0479f4bcc3ef7bd10b88036e7dc08955f981ed3235afcc2460e213a5414e","source_commit":"425e1ce0ed56cadffc619df2c50a92a50e909d6a","old_grant_sha256":"8c3f691b8aa7f68ff93660fbf2d905461ae21f91453270779f2cdfc54a01dbaf","old_draft_index_sha256":"09bcd1ec44badcadd965f02adb0507ff9af8d7d13e100ad64c53a19ba6992d51","preserved_majors":389,"preserved_slots":515,"new_majors":859,"new_slots":997,"majors":1248,"slots":1512,"independent_STEP5B":"HOLD","validity":"CP40-only-20261226"};
const digest=/^[a-f0-9]{64}$/;
const prefix="cbt/private-past-explanations/v1/";
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const exact=(o,k)=>o&&typeof o==="object"&&!Array.isArray(o)&&Object.keys(o).sort().join("|")===k.slice().sort().join("|");
const bounded=(x,n)=>typeof x==="string"&&x.length<=n;
const positive=x=>Number.isSafeInteger(x)&&x>0;
const HTML=new Set("div section article aside p span h3 h4 h5 strong b em i sub sup br pre ol ul li table thead tbody tr th td caption figure figcaption details summary img".split(" "));
const MATH=new Set("math semantics annotation mi mn mo mtext mrow mfrac msqrt mroot msub msup msubsup mover munder munderover mspace mtable mtr mtd mstyle mfenced mpadded menclose".split(" "));
const SVG=new Set("svg g path rect line circle ellipse polyline polygon text tspan defs marker title desc".split(" "));
const MATTR=new Set("display stretchy mathvariant fence separator accent accentunder displaystyle scriptlevel form width height depth lspace rspace open close separators columnalign rowalign columnspacing rowspacing notation encoding linebreak".split(" "));
const SATTR=new Set("border-radius background-color color viewBox width height x y dx dy x1 x2 y1 y2 cx cy r rx ry d points transform fill stroke stroke-width stroke-dasharray stroke-linecap stroke-linejoin fill-rule font-size font-weight font-family text-anchor dominant-baseline opacity fill-opacity stroke-opacity preserveAspectRatio refX refY markerWidth markerHeight orient markerUnits id marker-start marker-mid marker-end".split(" "));
const ns=(n,t)=>n==="html"?(t==="math"?"math":t==="svg"?"svg":"html"):n;
const safeValue=(k,v,n)=>{
 if(!bounded(v,k==="src"?400000:32768)||/[\u0000-\u0008\u000b\u000c\u000e-\u001f<>]/u.test(v))return false;
 if(n==="html"){
  if(k==="src")return /^data:image\/(?:png|jpeg|webp);base64,[A-Za-z0-9+/]+={0,2}$/u.test(v);
  if(k==="alt")return v.length<=1000;
  if(["colspan","rowspan","start","value"].includes(k))return /^\d{1,3}$/.test(v)&&Number(v)>0;
  if(k==="scope")return /^(row|col|rowgroup|colgroup)$/.test(v);
  return false;
 }
 if(n==="math")return MATTR.has(k)&&v.length<=128&&!/url\s*\(|javascript:|https?:|\\/iu.test(v);
 if(n==="svg"){
  if(!SATTR.has(k))return false;
  if(k==="border-radius")return /^\d{1,3}(?:\.\d{1,3})?(?:px|%)$/.test(v);
  if(k==="id")return /^[A-Za-z_][A-Za-z0-9_.-]{0,63}$/.test(v);
  if(k.startsWith("marker-")&&k!=="marker-end"&&k!=="marker-start"&&k!=="marker-mid")return false;
  if(["marker-start","marker-mid","marker-end"].includes(k))return /^url\(#[A-Za-z_][A-Za-z0-9_.-]{0,63}\)$/.test(v);
  if(["fill","stroke","color","background-color"].includes(k))return /^(?:none|currentColor|context-stroke|context-fill|transparent|#[0-9a-fA-F]{3,8}|[A-Za-z]{1,24}|rgba?\([0-9.,% ]+\))$/.test(v);
  if(k==="d")return /^[MmZzLlHhVvCcSsQqTtAa0-9eE.,+\- \t\r\n]*$/.test(v);
  if(k==="points")return /^[0-9eE.,+\- \t\r\n]+$/.test(v);
  if(k==="transform")return /^(?:(?:matrix|translate|scale|rotate|skewX|skewY)\([0-9eE.,+\- \t]+\)\s*)+$/.test(v);
  return v.length<=2048&&!/url\s*\(|javascript:|https?:|\\/iu.test(v);
 }
 return false;
};
export function validExplanationTabs(tabs){
 if(!Array.isArray(tabs)||tabs.length<1||tabs.length>3)return false;
 let budget=50000;
 function tree(node,namespace,depth){
  if(--budget<0||depth>64)return false;
  if(typeof node==="string")return bounded(node,20000);
  if(!exact(node,["t","a","c"])||typeof node.t!=="string"||!node.a||Array.isArray(node.a)||typeof node.a!=="object"||!Array.isArray(node.c))return false;
  const t=node.t,n=ns(namespace,t),set=n==="html"?HTML:n==="math"?MATH:SVG;
  if(!set.has(t)||(namespace==="math"&&t==="math")||Object.entries(node.a).some(([k,v])=>!safeValue(k,v,n)))return false;
  if(n==="html"){
   if(t==="img"&&(!node.a.src||!Object.hasOwn(node.a,"alt")||node.c.length))return false;
   if(t!=="img"&&("src"in node.a||"alt"in node.a))return false;
   if(t==="br"&&node.c.length)return false;
  }
  return node.c.every(c=>tree(c,n,depth+1));
 }
 return new Set(tabs.map(t=>t?.label)).size===tabs.length&&tabs.every(t=>exact(t,["label","nodes"])&&bounded(t.label,40)&&t.label.length>0&&Array.isArray(t.nodes)&&t.nodes.length>0&&t.nodes.every(n=>tree(n,"html",0)));
}
async function read(bank,key,max){
 if(!digest.test(key)||!bank)return null;
 const object=await bank.get(prefix+key);if(!object||!positive(object.size)||object.size>max)return null;
 const bytes=await object.arrayBuffer();if(bytes.byteLength!==object.size)return null;
 const sha=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),v=>v.toString(16).padStart(2,"0")).join("");
 if(sha!==key)return null;
 return JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
}
function recordIdentity(r){
 return r.archive?{catalog:r.catalog,archive:r.archive}:{catalog:r.catalog,members:r.keys};
}
function activeRecord(record,plan,auth){
 return Boolean(record?.kind==="past"&&record.scoringRetired!==true&&auth?.ok&&auth.mode==="owner-personal"&&plan.authorization==="owner-personal"&&plan.edition?.mode==="A"&&!plan.generated&&!plan.assembly&&plan.catalog===record.catalog&&
   (record.archive?plan.archive===record.archive&&auth.papers?.get(record.archive)===record:!plan.archive&&same(plan.keys,record.keys)&&record.status==="approved"&&record.hold===false));
}
const ordinals=k=>Array.isArray(k?.accepted_ordinals)?k.accepted_ordinals:[k?.correct];
const allowedEntry=(e,q,p,k)=>exact(e,["slot","number","part","points","ordinals","sha256"])&&e.slot===p.slot&&e.number===q.number&&e.part===p.number&&e.points===p.points&&same(e.ordinals,ordinals(k))&&typeof e.sha256==="string"&&digest.test(e.sha256);
export function pastExplanationReader(pin){
 if(pin===null||pin===undefined)return null;
 if(!digest.test(pin))throw new RangeError("past-explanation pin");
 const ownerLimitedCP34=pin===CP34_OWNER_GRANT_PIN;
 const ownerLimitedCP40=pin===CP40_OWNER_GRANT_PIN;
 const admission=(ownerLimitedCP34||ownerLimitedCP40)?"candidate-not-admitted":"independent-approved";
 let remembered=null;
 async function index(bank){
  if(remembered?.bank===bank)return remembered.value;
  if(ownerLimitedCP34){
   const grant=await read(bank,pin,4096);
   if(!same(grant,CP34_EXPECTED_GRANT))return null;
  }
  if(ownerLimitedCP40){
   const grant=await read(bank,pin,4096);
   if(!same(grant,CP40_EXPECTED_GRANT))return null;
  }
  const d=await read(bank,ownerLimitedCP34?CP34_DRAFT_PIN:ownerLimitedCP40?CP40_DRAFT_PIN:pin,262144);
  // v2 encodes only the six repeated slot fields as tuples. Fixed v1
  // grants keep their original pins and cannot authorize another index.
  if(d?.schema==="past-explanations-index/v2"){
   if(admission!=="independent-approved"||d.admission!==admission||
      !Array.isArray(d.papers)||d.papers.length>105)return null;
   for(const paper of d.papers){
    if(!Array.isArray(paper?.slots)||paper.slots.length>30)return null;
    for(const row of paper.slots){
     if(!Array.isArray(row)||row.length!==6)return null;
     const [slot,number,part,points,ordinals,sha256]=row;
     if(!bounded(slot,16)||!bounded(number,16)||!bounded(part,16)||!positive(points)||
        !Array.isArray(ordinals)||!ordinals.length||!ordinals.every(positive)||
        typeof sha256!=="string"||!digest.test(sha256))return null;
    }
    paper.slots=paper.slots.map(([slot,number,part,points,ordinals,sha256])=>
     ({slot,number,part,points,ordinals,sha256}));
   }
   d.schema="past-explanations-index/v1";
  }
  if(!exact(d,["schema","admission","papers"])||d.schema!=="past-explanations-index/v1"||d.admission!==admission||!Array.isArray(d.papers)||d.papers.length>105)return null;
  if(d.papers.some(p=>!exact(p,["identity","subject","year","term","slots"])||!["theory","power","law"].includes(p.subject)||!positive(p.year)||!bounded(p.term,12)||!Array.isArray(p.slots)||p.slots.length>30||new Set(p.slots.map(s=>s.slot)).size!==p.slots.length))return null;
  if(new Set(d.papers.map(p=>JSON.stringify([p.subject,p.year,p.term]))).size!==d.papers.length)return null;
  remembered={bank,value:d};return d;
 }
 async function entries(bank,record,plan,auth,view,keys,selected){
  if(!activeRecord(record,plan,auth))return [];
  const idx=await index(bank);if(!idx)return [];
  const identity=recordIdentity(record),paper=idx.papers.find(p=>p.subject===record.subject&&p.year===record.year&&p.term===record.term&&same(p.identity,identity));
  if(!paper)return [];
  const out=[];
  for(const q of view.questions){
   if(q.optional&&q.number!==selected)continue;
   const group=q.parts.map(p=>{const e=paper.slots.find(s=>s.slot===p.slot);return e&&allowedEntry(e,q,p,keys[p.slot])?e:null;});
   // Whole-major payloads are admitted atomically; an incomplete or
   // split-hash index must not expose another part's unadmitted explanation.
   if(group.length&&group.every(e=>e&&e.sha256===group[0]?.sha256))out.push(...group);
  }
  return out;
 }
 return {
  async slots(bank,record,plan,auth,view,keys,selected){
   try{return (await entries(bank,record,plan,auth,view,keys,selected)).map(e=>e.slot);}catch{return [];}
  },
  async get(bank,record,plan,auth,view,keys,selected,slot){
   try{
    const hit=(await entries(bank,record,plan,auth,view,keys,selected)).find(e=>e.slot===slot);if(!hit)return null;
    const d=await read(bank,hit.sha256,1048576);
    if(!exact(d,["schema","admission","identity","subject","year","term","number","sourceId","parts","tabs"])||d.schema!=="past-explanation/v1"||d.admission!==admission||!same(d.identity,recordIdentity(record))||d.subject!==record.subject||d.year!==record.year||d.term!==record.term||d.number!==hit.number||!bounded(d.sourceId,160)||!Array.isArray(d.parts)||!d.parts.some(p=>exact(p,["part","points","ordinals"])&&p.part===hit.part&&p.points===hit.points&&same(p.ordinals,hit.ordinals))||!validExplanationTabs(d.tabs))return null;
    // Whole-major resources must match every included part in this immutable view.
    const q=view.questions.find(q=>q.number===hit.number);
    if(!q||d.parts.length!==q.parts.length||!q.parts.every(p=>d.parts.some(b=>exact(b,["part","points","ordinals"])&&b.part===p.number&&b.points===p.points&&same(b.ordinals,ordinals(keys[p.slot])))))return null;
    return {tabs:d.tabs};
   }catch{return null;}
  }
 };
}
