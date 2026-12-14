// Transport for isolated multi-course releases only. The admission signature binds
// the root's canonical SHA-256. The inner Schema 2 release signature and all
// Registry/rights gates MUST still be checked by the ordinary multi-mode reader.
// No signer, storage bindings or production routes live here.
import {canonicalBytes,fingerprint} from "./contracts.mjs";

const purpose = "denken3-isolated-shards-v1";
const encoder = new TextEncoder();
const maxPart = 512*1024, maxRoot = 64*1024, maxParts = 48;
const check = value => { if (!value) throw new RangeError("sharded edition unavailable"); };
const sha = v => typeof v==="string" && /^[0-9a-f]{64}$/.test(v);
const positive = n => Number.isSafeInteger(n) && n>0;
const encode = x => encoder.encode(JSON.stringify(x));
const digest = async b => Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",b)),
  n=>n.toString(16).padStart(2,"0")).join("");
const exact = (v,fields) => v && typeof v==="object" && !Array.isArray(v) &&
  Object.keys(v).sort().join(" ")===fields;
const header = v => positive(v.generation) && positive(v.expires) &&
  v.expires>Math.floor(Date.now()/1000) && sha(v.edition) && sha(v.registry);

// Use every key from every signed course and pool, including retained entries.
// No subject/year filter, eligibility cache or sorting by availability. The index
// retains the full ordered key lists, rules, constraints, enemies and signature.
// Derive the segment joins from it; a missing or extra member is never skipped.
function layout(index) {
  check(exact(index,"courses drills enemies pools release retained schema") &&
    index.schema===2 && index.release?.purpose==="denken3-schema2-release-v1" &&
    typeof index.release.signature==="string" && /^[0-9a-f]{128}$/.test(index.release.signature) &&
    Array.isArray(index.enemies) && exact(index.drills,""));
  const refs=new Map();
  for (const kind of ["courses","retained","pools"]) {
    check(Array.isArray(index[kind]));
    for (const value of index[kind]) {
      const pool=kind==="pools";
      const subject=pool ? value.subject : value.rules.profile.subject;
      const year=value.rules.year??null;
      check(["theory","power","law"].includes(subject) &&
        (pool ? ["B","D","E"] : ["A","C","D"]).includes(value.mode) &&
        (pool && year===null || positive(year) && year>=1900 && year<=2200) &&
        Array.isArray(value.keys) && new Set(value.keys).size===value.keys.length);
      for (const key of value.keys) {
        check(sha(key));
        if (!refs.has(key)) refs.set(key,{key,subject,uses:new Set(),years:[]});
        const ref=refs.get(key);
        check(ref.subject===subject);
        ref.uses.add(kind+":"+value.mode);
        if (year!==null) ref.years.push(year);
      }
    }
  }
  check(refs.size>0);
  for (const pair of index.enemies) check(Array.isArray(pair) && pair.length===2 &&
    pair[0]!==pair[1] && pair.every(k=>refs.has(k)));
  return [...refs.values()].map(({key,subject,uses,years})=>({
    key,subject,scope:[...uses].sort().join("+"),years,
  }));
}

function range(rows) {
  const {subject,scope}=rows[0];
  check(rows.every(r=>r.subject===subject && r.scope===scope));
  const years=rows.flatMap(r=>r.years);
  return {subject,scope,from:years.length?Math.min(...years):null,to:years.length?Math.max(...years):null};
}

// Operator-side packaging. The caller signs a new multi-course receipt with
// catalog=pin, never the digest of the inner Schema 2 document.
export async function splitCatalog(catalog,{generation,expires,edition,registry}) {
  const {members,...index}=catalog;
  const rows=layout(index),objects=new Map();
  check(members && Object.keys(members).length===rows.length);
  async function part(bytes) {
    check(bytes.length>0 && bytes.length<=maxPart);
    const sha256=await digest(bytes);
    check(!objects.has(sha256));
    objects.set(sha256,bytes);
    return {sha256,byteLength:bytes.length};
  }
  const root={schema:3,purpose,generation,expires,edition,registry,index:await part(encode(index)),shards:[]};
  check(header(root));
  let offset=0;
  while (offset<rows.length) {
    const group=[],first=rows[offset];
    let size=2;
    for (let n=offset;n<rows.length;n++) {
      const {subject,scope,key}=rows[n];
      if (subject!==first.subject || scope!==first.scope) break;
      check(Object.hasOwn(members,key));
      const entry=JSON.stringify([key,members[key]]);
      const bytes=encoder.encode(entry).length+Number(group.length>0);
      if (size+bytes>maxPart) break;
      group.push(entry);
      size+=bytes;
    }
    check(group.length && root.shards.length<maxParts);
    const count=group.length;
    root.shards.push({id:root.shards.length,offset,count,...range(rows.slice(offset,offset+count)),
      ...await part(encoder.encode("["+group.join(",")+"]"))});
    offset+=count;
  }
  const bytes=canonicalBytes(root);
  check(bytes.length<=maxRoot);
  const pin=await digest(bytes);
  objects.set(pin,bytes);
  return {root,pin,objects};
}

// Only call with the verified current admission statement, not a learner-supplied
// header. Read strictly bounded raw bytes (loader must also precheck R2 size).
// A partial read cannot yield a usable catalog. One shard in flight at a time.
async function verifyRoot(root,statement) {
  check(exact(root,"edition expires generation index purpose registry schema shards") &&
    root.schema===3 && root.purpose===purpose && header(root) &&
    statement?.purpose==="denken3-isolated-multi-v1" && statement.state==="prepared" &&
    ["generation","expires","edition","registry"].every(k=>root[k]===statement[k]) &&
    Array.isArray(root.shards) && root.shards.length>0 && root.shards.length<=maxParts &&
    canonicalBytes(root).length<=maxRoot && await fingerprint(root)===statement.catalog);
}

export async function readShards(root,loadBytes,statement) {
  await verifyRoot(root,statement);
  return assemble(root,loadBytes);
}

// A transient map may intern immutable, hash-verified *JSON values* during
// overlapping cold reads of one exact release. No cross-request promises,
// mutable streams or credentials. Every caller still loads AND hashes every
// part and independently checks its layout, membership and expiry.
async function assemble(root,loadBytes,fragments) {
  const seen=new Set();
  async function part({sha256,byteLength}) {
    check(sha(sha256) && !seen.has(sha256) && positive(byteLength) && byteLength<=maxPart);
    seen.add(sha256);
    const bytes=await loadBytes(sha256);
    check(bytes instanceof Uint8Array && bytes.byteLength===byteLength && await digest(bytes)===sha256);
    if (fragments?.has(sha256)) return fragments.get(sha256);
    const text=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(bytes);
    const data=JSON.parse(text);
    check(JSON.stringify(data)===text);
    if (fragments) fragments.set(sha256,freezeTree(data));
    return data;
  }
  check(exact(root.index,"byteLength sha256"));
  const index=await part(root.index),rows=layout(index),members={};
  let offset=0;
  for (const [id,s] of root.shards.entries()) {
    check(exact(s,"byteLength count from id offset scope sha256 subject to") &&
      s.id===id && s.offset===offset && positive(s.count) && s.count<=rows.length-offset);
    const slice=rows.slice(offset,offset+s.count);
    check(Object.entries(range(slice)).every(([k,v])=>s[k]===v));
    const values=await part(s);
    check(Array.isArray(values) && values.length===slice.length);
    for (const [i,entry] of values.entries()) {
      check(Array.isArray(entry) && entry.length===2 && entry[0]===slice[i].key && entry[1]?.binding);
      members[entry[0]]=entry[1];
    }
    offset+=s.count;
  }
  check(offset===rows.length && header(root));
  // Every nested field came from the recursively frozen index / parts.
  return fragments ? Object.freeze({...index,members:Object.freeze(members)}) : {...index,members};
}

// Only the isolated, D1-authorized reader owns this single bounded snapshot.
// It contains no question objects, learner data, promises, or admission result.
// Cold: read and verify every byte exactly as before. Warm: still verify the
// root and ALL referenced parts on every request. R2 verifies sha256 at PUT;
// its stored checksum (not customMetadata or ETag) and size attest the exact
// immutable bytes checked cold. Without sha256, hash the bytes again. The
// caller checks the receipt, key, live authority, expiry and release signature
// independently. Never use a warm copy to mask a missing or damaged part.
function freezeTree(value) {
  if (value && typeof value==="object") {
    for (const child of Object.values(value)) freezeTree(child);
    Object.freeze(value);
  }
  return value;
}

async function verifyPart(part,bucket,loadBytes) {
  const {sha256,byteLength}=part;
  const meta=await bucket.head("cbt/v1/"+sha256);
  check(meta && meta.size===byteLength);
  const sum=meta.checksums?.sha256;
  if (sum===undefined) {
    const bytes=await loadBytes(sha256);
    check(bytes instanceof Uint8Array && bytes.byteLength===byteLength && await digest(bytes)===sha256);
  } else {
    check(sum instanceof ArrayBuffer && sum.byteLength===32 &&
      Array.from(new Uint8Array(sum),n=>n.toString(16).padStart(2,"0")).join("")===sha256);
  }
}

export function shardReader() {
  let slot;
  return async (root,loadBytes,statement,bucket,receipt,pem)=>{
    if (!sha(receipt) || typeof pem!=="string" || typeof bucket?.head!=="function")
      return readShards(root,loadBytes,statement);
    // Bind the pin before asynchronous verification, then hold the exact
    // matching slot across all HEAD/GET calls even if a new generation lands.
    const pin=statement?.catalog;
    await verifyRoot(root,statement);
    check(statement.catalog===pin);
    if (slot?.receipt===receipt && slot.pin===pin && slot.pem===pem && slot.catalog) {
      const hit=slot;
      const parts=[root.index,...root.shards];
      for (let i=0;i<parts.length;i+=4) {
        const checks=await Promise.allSettled(parts.slice(i,i+4).map(p=>verifyPart(p,bucket,loadBytes)));
        check(checks.every(x=>x.status==="fulfilled"));
      }
      check(header(root));
      return hit.catalog;
    }
    // Keep only one edition. A slower completion of an obsolete cold miss
    // may finish for its caller, but cannot replace a newer cache slot.
    if (slot?.pem===pem && slot.generation>root.generation) return assemble(root,loadBytes);
    check(positive(root.index.byteLength) && root.shards.every(p=>positive(p.byteLength) && positive(p.count)));
    const size=root.shards.reduce((n,p)=>n+p.byteLength,root.index.byteLength);
    const count=root.shards.reduce((n,p)=>n+p.count,0);
    if (!(size<=11*1024*1024 && count<=2500)) {
      slot=undefined;
      return assemble(root,loadBytes);
    }
    if (slot?.receipt!==receipt || slot.pin!==pin || slot.pem!==pem)
      slot={receipt,pin,pem,generation:root.generation,active:0,fragments:new Map()};
    const current=slot;
    current.active++;
    try {
      const catalog=await assemble(root,loadBytes,current.fragments);
      current.catalog??=catalog;
      return current.catalog;
    } finally {
      if (--current.active===0) {
        current.fragments.clear();
        if (!current.catalog && current===slot) slot=undefined;
      }
    }
  };
}
