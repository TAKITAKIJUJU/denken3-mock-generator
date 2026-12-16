// Local test consumer only. No credentials, registrations or answer logs persist.
import assert from "node:assert/strict";
import {randomUUID} from "node:crypto";
import {fingerprint} from "../../online/contracts.mjs";
import {registerStudy} from "../../online/personal-study.mjs";
import {privateRuntime} from "../../online/personal-test-runtime.mjs";

export function display({number,stem,figure,parts}, withIds=true) {
  return {number,stem,figure,parts:parts.map(({number,prompt,columns,points,choices}) =>
    ({number,prompt,columns,points,choices:choices.map(({id,text,math,cells}) =>
      ({...(withIds?{id}:{}),text,math,cells}))}))};
}

export async function exercise(inputs, visible, decision) {
  assert.equal(process.env.CLOUDFLARE_CF_FETCH_ENABLED,"false");
  assert.equal(inputs.bank.length,1);
  const {draft:d}=inputs.bank[0], p=d.row.parts[0];
  assert.equal(decision.status,"PASS");
  assert.equal(decision.index,p.correct);
  assert.deepEqual(display(d.row),visible);
  const reg=await registerStudy(inputs);
  assert.deepEqual(reg.holds,[]);
  assert.deepEqual(reg.counts,{sets:0,bank:1,E:1,F:0});
  // Even when the transport pin is recalculated, stale approvals must fail.
  const changed=structuredClone(inputs);
  changed.bank[0].draft.row.parts[0].correct=p.correct%5+1;
  changed.bankPin=await fingerprint(changed.bank);
  const refused=await registerStudy(changed);
  assert.equal(refused.counts.bank,0);
  const app=await privateRuntime({...reg,formalModes:true});
  try {
    const extra={"X-CBT-Mode-Version":"2"};
    const api=async(path,doc)=>{
      const response=await app.request("/api/"+path,doc,{extra});
      assert.equal(response.status,200,path);
      return response.json();
    };
    const plan={subject:d.subject,topic:d.topic,mode:"C",variant:"bank-practice",request:randomUUID()};
    assert.notEqual((await app.request("/api/instant",plan,{cookie:"",extra})).status,200);
    const {planId}=await api("instant",plan);
    assert.ok(planId);
    const start=await api("start",{planId,request:randomUUID()});
    function before(session){
      assert.ok(!/"(correct|rationales|lines|provenanceSha|solution_figure|teaching)":/.test(JSON.stringify(session)));
      assert.equal(session.view.questions.length,1);
      assert.deepEqual(display(session.view.questions[0],false),display(visible,false));
    }
    before(start);
    const slot=start.view.questions[0].parts[0].slot;
    const edit={id:start.id,answers:{[slot]:String(decision.index)},selected:null,flags:[],write_version:start.write_version};
    edit.write_version=(await api("save",edit)).write_version;
    const resumed=await api("session",{id:start.id});
    before(resumed);
    assert.equal(resumed.answers[slot],edit.answers[slot]);
    const grade=await api("submit",edit);
    assert.equal(grade.result.score,p.points);
    assert.deepEqual(grade.review[slot].lines,p.lines);
    assert.equal((await api("analysis?mode=C&subject="+d.subject)).totals.gradedParts,1);
    assert.ok((await api("history")).history.some(x=>x.id===start.id && x.result.score===p.points));
  } finally { await app.close(); }
}

// Isolated cold start: no imported owner history. Blank attempts provide
// controlled weak evidence through the ordinary submit route.
export async function exerciseSet(inputs, expected) {
  assert.equal(process.env.CLOUDFLARE_CF_FETCH_ENABLED,"false");
  const reg=await registerStudy(inputs);
  assert.deepEqual(reg.holds,[]);
  assert.deepEqual(reg.counts,{sets:0,bank:3,E:3,F:3});
  const {subject,topic}=inputs.bank[0].draft;
  assert.equal(new Set(expected.map(q=>q.number)).size,3);
  assert.equal(new Set(inputs.bank.map(x=>x.draft.producer.familySha)).size,3);
  const app=await privateRuntime({...reg,formalModes:true});
  try {
    const api=async(path,doc)=>{
      const r=await app.request("/api/"+path,doc,{extra:{"X-CBT-Mode-Version":"2"}});
      assert.equal(r.status,200,path);
      return r.json();
    };
    const plan=(mode,args)=>api("instant",{subject,mode,variant:"bank-practice",request:randomUUID(),...args});
    const start=async p=>{
      assert.ok(p.planId);
      return api("start",{planId:p.planId,request:randomUUID()});
    };
    const submit=(s,answers)=>api("submit",{id:s.id,write_version:s.write_version,answers,flags:[],selected:null});
    assert.equal((await plan("D",{count:3})).reasonCode,"insufficient_data");
    for(let i=0;i<10;i++){
      const s=await start(await plan("C",{topic}));
      assert.equal((await submit(s,{})).result.score,0);
    }
    assert.equal((await plan("D",{count:4})).reasonCode,"supply_insufficient");
    const s=await start(await plan("D",{count:3}));
    assert.equal(s.view.questions.length,3);
    assert.equal(new Set(s.view.questions.map(q=>q.number)).size,3);
    const answers={};
    for(const q of s.view.questions){
      const known=expected.find(item=>item.number===q.number);
      assert.deepEqual(display(q,false),display(known,false));
      answers[q.parts[0].slot]=String(known.index);
    }
    const {result}=await submit(s,answers);
    assert.equal(result.score,expected.reduce((sum,q)=>sum+q.parts[0].points,0));
    assert.equal((await api("analysis?subject="+subject+"&mode=D")).totals.gradedParts,3);
  } finally { await app.close(); }
}
