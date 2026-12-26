import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash,randomUUID} from 'node:crypto';
import {cp43Review,cp43Binding} from './worker.mjs';

test('CP43 private pins require the exact scored owner, attempt, edition and slot',async()=>{
  const plan={ownerNatural:{form:1},keys:["synthetic"]};
  const binding=await cp43Binding(plan,"1.1");
  const tabs={detailed:{blocks:[{}]},fast:{blocks:[{}]}};
  const id="mock:theory:synthetic:q01";
  const packet={schema:"cp43-compiled/1",content_id:id,subject:"theory",sub_question:null,revision:1,
    status:"approved",binding,source_kind:"original_mock",tabs};
  let reads=0;
  const env={BANK:{get:async key=>{
    reads++;
    assert(key.startsWith("cbt/private-cp43/v1/"));
    return new Blob([JSON.stringify(packet)]);
  }}};
  const pin=()=>new Map([[binding,{id,subject:"theory",part:null,kind:"original_mock",revision:1,
    status:"approved",sha256:createHash("sha256").update(JSON.stringify(packet)).digest("hex")}]]);
  const attempt=randomUUID(), result={maximum:100,score:50};
  const row={owner:"fixture",version:2,result:JSON.stringify(result),plan:JSON.stringify(plan),id:attempt};
  const context={auth:{ok:true,mode:"owner-personal"},owner:row.owner,row,plan,attempt,result};
  async function load(changes={},pins=pin()){
    const review={"1.1":{legacy:true},"2.1":{}};
    await cp43Review(env,pins,{...context,review,...changes});
    assert(!review["2.1"].cp43&&review["1.1"].legacy);
    return review["1.1"].cp43;
  }
  for(const delta of [{owner:"different"},{auth:null},{attempt:randomUUID()},{result:null},
    {row:{...row,result:null}},{row:{...row,version:-1}},{plan:{...plan,keys:["changed"]}}])
    assert.equal(await load(delta),undefined);
  assert.equal(reads,0);
  assert.deepEqual(await load(),tabs);
  const stale=pin();
  packet.revision++;
  assert.equal(await load({},stale),undefined);
  packet.revision--;
  for(const [key,value] of [["binding","other"],["status","isolated"],["content_id","mock-test:theory:01"],["source_kind","past_exam"]]){
    const prev=packet[key];packet[key]=value;
    assert.equal(await load(),undefined);
    packet[key]=prev;
  }
  env.BANK.get=async()=>{throw new Error("fixture");};
  assert.equal(await load(),undefined);
  assert.equal(await load({},new Map()),undefined);
});
