import test from "node:test";
import assert from "node:assert/strict";
import {DatabaseSync} from "node:sqlite";
import {pastHistory} from "./past-history.mjs";
test("A02 2001 tied timestamps, owner and subject",async()=>{
  const sql=new DatabaseSync(":memory:");
  sql.exec("CREATE TABLE attempts(id,label,owner,started,result,plan,snapshot)");
  const add=sql.prepare("INSERT INTO attempts VALUES(?,?,?,1,?,?,NULL)");
  for(let i=1;i<=2002;i++) add.run(String(i),"x",i===2002?"other":"me",
    JSON.stringify({score:i===2001?99:i===2002?100:1,maximum:100}),
    JSON.stringify({edition:{mode:"A",rules:{subject:"law",sitting:"law:2020:annual"}}}));
  const db={prepare:q=>({bind:(...args)=>({all:()=>({results:sql.prepare(q).all(...args)})})})};
  const h=await pastHistory(db,"me",new URLSearchParams("subject=law"));
  assert.equal(h.summary.totalAttempts,2001);
  assert.equal(h.summary.bestScore,99);
  assert.equal(h.entries[0].id,"2001");
  assert.equal(h.entries[0].attemptNumber,2001);
  assert.equal(new Set(h.entries.map(x=>x.id)).size,2001);
  assert.equal(h.truncated,false);
  sql.close();
});
