// Synthetic practice documents in the existing learner formats.
import {makeV26Fixture} from "./owner-natural-v26-fixture.mjs";
import {canonicalBytes,fingerprint} from "./contracts.mjs";

export async function fixtureInputs(owner,full=false){
  const catalog=await fingerprint(owner);
  const fixture=await makeV26Fixture({catalog,owner,counts:{law:1}});
  const calc=[...fixture.docs.values()].find(x=>x.row?.number==="11").row.parts[0];
  const docs=["theory","power","law"].map((subject,n)=>{
    const domain=["ac","distribution","facility_management"][n],law=subject==="law";
    const items=Array.from({length:5},(_,i)=>{
      const id=subject+"-fixture-"+i,kind="fixture-"+i;
      const choices=calc.choices.map(({id,text})=>({id,text}));
      const p={id,kind,domain,target:"demo",stem:"合成計算 "+subject+" "+(i+1),choices,status:"candidate",gates_passed:true,
        answer_index:i,answer_id:choices[i].id,steps:calc.lines,explanation2way:calc.explanation2way,points:law?6:5,
        distractor_reasons:Object.fromEntries(choices.map(c=>[c.id,"合成理由"]))};
      return n?{id,kind,domain,number:i+1,section:"A",source_type:"calculation",parts:[p]}:p;
    });
    return n?{subject,mode:"practice",schema:"v25-sector-set/1",field:domain,presentation:"learner",
      approval:"isolated_only",law_date:law?"2026-04-01":null,max_points:law?30:25,items}:
      {subject,schema_version:"denken3-theory-bank-review/1",presentation:"learner",compilation:{status:"PASS",sets:{ac:items.map(x=>x.id)}},items};
  });
  if(full){
    for(const domain of ["electronics","measurement"]){
      const copy=structuredClone(docs[0]);
      copy.items=copy.items.slice(0,5).map(g=>({...g,id:g.id+domain,domain,stem:g.stem+domain}));
      copy.compilation.sets={[domain]:copy.items.map(g=>g.id)};
      docs.push(copy);
    }
  }
  return {ownerBytes:canonicalBytes(owner),source:canonicalBytes(docs),review:{catalog,sourceSha256:await fingerprint(docs),
    scope:"owner-personal-only",until:Math.floor(Date.now()/1000)+3600}};
}
