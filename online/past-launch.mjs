// Private staging only. Reconstruct immutable official editions and compare
// every binding and answer with a read-only inventory of the live owner bank.
import {readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";
import assert from "node:assert/strict";
import {addOfficial} from "./official-written.mjs";
import {fingerprint,prepare} from "./contracts.mjs";
import {authorizePersonal} from "./personal-entry.mjs";
const root=process.argv[2];
const bank={schema:2,courses:[],members:{},retained:[],enemies:[],drills:{},pools:[],
  personal:{purpose:"denken3-owner-only-v1",revision:1}};
const objects=new Map();
await addOfficial(bank,async row=>{
  const id=await fingerprint(row);
  objects.set(id,row);
  return id;
},root);
const inventory=JSON.parse(await readFile(join(root,"active.json")));
const auth=await authorizePersonal(bank);
const records=[];
for(const c of bank.courses){
  const {subject,session}=c.rules.profile;
  if(subject==="law")continue;
  const {year,term}=c.rules;
  const candidates=inventory.filter(x=>x.p.subject===subject && x.year===year && x.term===term);
  assert.equal(candidates.length,1);
  const [{pin,keys,index,answers,p}]=candidates;
  assert.equal(p.session,session);
  assert.deepEqual(keys,c.keys);
  await prepare(bank,c,pin,async k=>objects.get(k),auth);
  const slots={};
  for(const [i,k] of keys.entries()){
    const q=objects.get(bank.members[k].binding.object);
    assert.deepEqual(q.parts.map(x=>x.correct),answers[i]);
    q.parts.forEach(({correct,lines},j)=>{
      assert(lines.length);
      slots[(i+1)+"."+(j+1)]={correct,fallback:"official"};
    });
  }
  const title=(subject==="power"?"電力":"理論")+" "+year+"年度"+(term==="first"?"上期":"下期");
  records.push({catalog:pin,keys,index,year,term,subject,title,slots,kind:"past",hold:false,status:"approved"});
}
await writeFile(join(root,"verified.json"),JSON.stringify(records),{mode:0o600});
