import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,readdir,writeFile,mkdir} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {canonicalBytes,fingerprint,versions,prepare} from "./contracts.mjs";
import {validatePoolStructure} from "./assembly.mjs";
import {authorizeGuest} from "./guest-entry.mjs";
const sha=b=>createHash("sha256").update(b).digest("hex");
const key=/^[a-f0-9]{64}$/;
const codes={theory:"01",power:"02",law:"04"};
const scope="denken3-guest-reference-v1";
const pdf=/^https:\/\/www\.shiken\.or\.jp\/chief\/upload\/\d{8}_ch_third_q0[124]\.pdf#page=[1-9]\d?$/;
export async function publicPack(prior,official) {
  const pin=(await readFile(join(prior,"catalog.sha256"),"utf8")).trim();
  assert(key.test(pin));
  const readPrior=async h=>{
    assert(key.test(h));
    const b=await readFile(join(prior,"objects",h));
    assert.equal(sha(b),h);
    return JSON.parse(b);
  };
  const previous=await readPrior(pin);
  assert.equal(previous.personal.purpose,"denken3-owner-only-v1");
  const digests=JSON.parse(await readFile(new URL("./official-digests.json",import.meta.url),"utf8"));
  const paperPages=new Map();
  for(const [name,known] of Object.entries(digests)){
    const b=await readFile(join(official,name+".json"));
    assert.equal(sha(b),known);
    const o=JSON.parse(b);
    assert.equal(name,o.day+"-"+o.subject);
    assert(codes[o.subject]&&/^\d{8}$/.test(o.day));
    for(const {number,pages,parts} of o.questions){
      assert(Number.isInteger(number)&&pages.every(x=>Number.isInteger(x)&&x>0&&x<=99)&&parts.length);
      paperPages.set(name+"-"+number,{link:"https://www.shiken.or.jp/chief/upload/"+o.day+"_ch_third_q"+codes[o.subject]+".pdf#page="+pages[0],parts});
    }
  }
  assert.equal(paperPages.size,109);
  // Do not copy the old catalog shell, held course arrays, blobs or metadata by
  // default. Explicitly construct only A, B and E using source-member allowlist.
  const courses=previous.courses.filter(c=>c.mode==="A").map(c=>({...c,
    note:"問題本文と選択肢は公式PDFの該当ページで確認します。採点はこの画面から。"+(c.rules.profile.legal_reference_day?" 法規基準日 "+c.rules.profile.legal_reference_day+"（出題時点）。":"")}));
  const pools=previous.pools.filter(p=>["B","E"].includes(p.mode)).map(p=>({...p,
    note:"問題本文は公式PDFへのリンクで表示します。採点・復習はこの画面から。"+(p.memberRules.legal_reference_day?" 法令基準日 "+p.memberRules.legal_reference_day+"。":"")}));
  const bank={schema:2,personal:{purpose:scope,revision:1},members:{},courses,pools,retained:[],enemies:[],drills:{}};
  const objects=new Map(),remap=new Map();
  const store=x=>{const b=canonicalBytes(x),k=sha(b);objects.set(k,b);return k;};
  let numeric=0;
  async function convert(k,rules){
    if(remap.has(k)){
      assert.equal(bank.members[remap.get(k)].binding.rules,await fingerprint(rules));
      return remap.get(k);
    }
    const m=previous.members[k];
    assert(m&&m.scope==="official-written-educational"&&m.binding.meta.origin.kind==="source"&&m.binding.meta.origin.status==="official-written");
    const link=paperPages.get(m.binding.meta.origin.item);
    assert(link&&pdf.test(link.link));
    const q=await readPrior(m.binding.object);
    assert(q.figure.startsWith("data:image/webp;base64,")&&!q.solution_figure&&q.parts.length===link.parts.length);
    assert(q.parts.every((x,i)=>x.correct===link.parts[i].correct&&x.points===link.parts[i].points&&x.choices.length===5
      &&x.choices.every((c,j)=>c.id==="printed-"+(j+1)&&!c.math&&!c.cells.length)&&x.lines.length>=2));
    numeric+=q.parts.length;
    const row={...q,figure:link.link,parts:q.parts.map(p=>({...p,
      prompt:p.prompt.replace("原図","公式PDF"),
      choices:p.choices.map((c,j)=>({...c,text:"公式PDFの（"+(j+1)+"）"})),
    }))};
    assert(!JSON.stringify(row).includes("base64,"));
    const binding={...m.binding,object:store(row)},nk=await fingerprint(binding);
    assert.equal(binding.rules,await fingerprint(rules));
    const entry={state:"owner-personal",scope:"public-official-reference",binding,versions:await versions(row,rules)};
    bank.members[nk]=entry;remap.set(k,nk);
    return nk;
  }
  for(const c of courses)c.keys=await Promise.all(c.keys.map(k=>convert(k,c.rules)));
  // B/E share the same rows and policy. Process the pools in sequence.
  for(const p of pools)p.keys=await Promise.all(p.keys.map(k=>convert(k,p.memberRules)));
  assert.equal(numeric,264);
  const auth=await authorizeGuest(bank);assert(auth.ok);
  const publicPin=store(bank);
  for(const c of courses)await prepare(bank,c,publicPin,async k=>JSON.parse(Buffer.from(objects.get(k)).toString("utf8")),auth);
  for(const p of pools)validatePoolStructure(p,auth);
  assert.equal(objects.size,219);
  return {pin:publicPin,objects,summary:{official:7,major:109,listed:132,B:3,E:4,F:"existing official drill pool and bounded original recipes",C:0,D:0}};
}

if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  const [base,official,out]=process.argv.slice(2);
  assert(base&&official&&out);
  const p=await publicPack(base,official);
  await mkdir(out,{mode:0o700});
  await mkdir(join(out,"objects"),{mode:0o700});
  for(const [k,b] of p.objects)await writeFile(join(out,"objects",k),b,{flag:"wx",mode:0o600});
  await writeFile(join(out,"catalog.sha256"),p.pin+"\n",{flag:"wx",mode:0o600});
  console.log(JSON.stringify({pin:p.pin,objects:p.objects.size,bytes:[...p.objects.values()].reduce((a,b)=>a+b.length,0),...p.summary},null,2));
}
