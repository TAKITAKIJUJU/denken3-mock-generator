import {test} from "node:test";
import assert from "node:assert/strict";
import {mkdtemp,readFile,rm} from "node:fs/promises";
import {join} from "node:path";
import {tmpdir} from "node:os";
import {paper} from "./phase1-fixture.mjs";
import {components,prepare,provenance,permitted} from "./contracts.mjs";

test("all components require both scoped decisions at creation and on recheck",async t=>{
  const root = await mkdtemp(join(tmpdir(),"contracts-"));
  t.after(()=>rm(root,{recursive:true}));
  const bank = await paper(root);
  const build = (c,edit=q=>q)=>prepare(c,c.courses[0],"test",async k=>
    edit(JSON.parse(await readFile(join(root,"objects",k)))));
  const plan = await build(bank);
  const first = c=>c.members[plan.keys[0]];
  for (const component of components) for (const gate of ["rights","specialist"]) {
    const c = structuredClone(bank);
    first(c)[gate][component].decision = gate==="rights"?"unknown":"pending";
    await assert.rejects(build(c),/HOLD/);
    assert(!permitted(c,plan));
  }
  for (const change of [
    c=>first(c).state="HOLD", c=>first(c).state="revoked",
    c=>first(c).binding.meta.origin.kind="unknown", c=>first(c).binding.meta.legal=true,
    c=>c.courses[0].keys.shift(), c=>c.courses[0].choices.reverse(),
    c=>c.courses[0].rules.slots[0].points[0]++, c=>c.courses[0].rules.profile.optional_b[1][0]++,
    c=>c.courses[0].maximum++, c=>first(c).rights.figures.version="other",
    c=>first(c).specialist.body.target=plan.keys[1], c=>first(c).binding.meta.revision++,
  ]) {
    const c = structuredClone(bank);
    change(c);
    await assert.rejects(build(c),RangeError);
  }
  for (const change of [q=>q.parts[0].points++,q=>q.figure="changed",q=>q.parts[0].choices.reverse()])
    await assert.rejects(build(bank,q=>{change(q);return q;}),RangeError);
});

test("source position, recipe, original identity and legal day cannot substitute for one another",()=>{
  const rules = {sitting:"law:2025:first",profile:{subject:"law",session:"2025-08-31"}};
  const meta = {id:"a",family:"b",revision:1,topic:"t",secondary:[],legal:true,
    origin:{kind:"source",item:"test",status:"synthetic-match",sitting:rules.sitting,position:"A1"}};
  const check = mode=>provenance(meta,rules,{section:"A",number:"1"},mode);
  assert.throws(()=>check("A"),/legal/);
  for (const d of ["2025-02-29","2026-01-01","2025-04-01"]) {
    meta.day = rules.profile.legal_reference_day = d;
    if (d!=="2025-04-01") assert.throws(()=>check("A"),/legal/);
  }
  const source = check("A");
  meta.origin.kind="modified";
  assert.throws(()=>check("C"),/modified/);
  Object.assign(meta.origin,{recipeVersion:"r",sourceVersion:"v"});
  assert.equal(check("C"),source);
  assert.throws(()=>check("D"),/origin/);
  meta.origin.position="A2";
  assert.throws(()=>check("C"),/source/);
});
