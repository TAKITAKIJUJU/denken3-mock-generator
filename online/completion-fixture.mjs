// Test-only: representative published *shapes*, no source content or real approvals.
import {readFile} from "node:fs/promises";
import {paper} from "./phase1-fixture.mjs";
import {poolFixture} from "./phase2-fixture.mjs";

const read = async name => JSON.parse(await readFile(new URL(name,import.meta.url),"utf8"));
export async function completionFixture(path) {
  const profiles = {theory:await read("./theory-shape.json"),...await read("./completion-shapes.json")};
  const bank = {schema:2,members:{},courses:[],retained:[],drills:{},enemies:[],pools:[]};
  for (const rules of Object.values(profiles)) {
    for (const mode of ["A","C","D"]) {
      const fixed = await paper(path,1,mode,rules,{media:mode==="C"});
      Object.assign(bank.members,fixed.members);
      bank.courses.push(...fixed.courses);
    }
    const pool = await poolFixture(path,{rules,courses:false});
    Object.assign(bank.members,pool.members);
    bank.pools.push(...pool.pools);
  }
  return bank;
}
