// Local validation only. Never retain source text or answer keys in this file.
import assert from 'node:assert/strict';
import {createHash,randomUUID} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';
import test from 'node:test';
import {readExpandedTheory,setupIntegratedC} from './v25-integrated-c-local.mjs';

const env=process.env, root=env.V25_INTEGRATED_C_INPUTS;
const configured=Boolean(env.V25_THEORY_EXPANSION&&env.V25_THEORY_EXPANSION_SHA256&&root);
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
async function loadInputs(){
  const [bytes,mockBytes,practiceBytes]=await Promise.all([
    readFile(env.V25_THEORY_EXPANSION),readFile(env.V25_THEORY_C_EXAM||join(root,'theory-exam.json')),
    readFile(env.V25_THEORY_C_PRACTICE||join(root,'theory.json'))]);
  return {pin:{bytes,sha256:env.V25_THEORY_EXPANSION_SHA256,mockBytes,practiceBytes},
    exam:JSON.parse(mockBytes),practice:JSON.parse(practiceBytes)};
}

test('expanded C requires a receipt; an isolated catalog is not a receipt',()=>{
  for(const invalid of [undefined,{}, {bytes:Buffer.from('{}'),sha256:sha(Buffer.from('{}'))}]){
    assert.throws(()=>readExpandedTheory(invalid,{},{}));
  }
});

test('expanded C binds a verified 25-row receipt to exact in-use mock and practice versions', {skip:!configured},async()=>{
  const {pin,exam,practice}=await loadInputs();
  readExpandedTheory(pin,exam,practice); // positive control so blanket refusal cannot pass this test
  for(const field of ['bytes','mockBytes','practiceBytes']){
    const copy={...pin,[field]:Buffer.concat([pin[field],Buffer.from('\n')])};
    assert.throws(()=>readExpandedTheory(copy,exam,practice),field+' digest mismatch must be refused');
  }
  assert.throws(()=>readExpandedTheory(pin,{...exam,revision:'stale-fixture'},practice));
  assert.throws(()=>readExpandedTheory(pin,exam,{...practice,revision:'stale-fixture'}));
  // Re-pin each isolated mutation: exercise semantic guards independently of the outer byte pin.
  const edits={
    'HOLD in one domain':d=>{d.audit.domains.measurement.status='HOLD';},
    'one row missing':d=>{d.items.pop();},
    'eligible tally wrong':d=>{d.audit.eligible=24;},
    'set reuse':d=>{const set=Object.values(d.compilation.sets)[0];set[1]=set[0];},
    'duplicate item ID':d=>{d.items[1].id=d.items[0].id;},
    'duplicate family within domain':d=>{const b=d.items.find((p,i)=>i&&p.domain===d.items[0].domain);b.kind=d.items[0].kind;},
    'production claim':d=>{d.productionEligible=true;},
  };
  for(const [reason,mutate] of Object.entries(edits)){
    const doc=JSON.parse(pin.bytes);mutate(doc);const bytes=Buffer.from(JSON.stringify(doc));
    assert.throws(()=>readExpandedTheory({...pin,bytes,sha256:sha(bytes)},exam,practice),reason);
  }
});

test('unchanged local Worker does not admit expanded practice even with an audited receipt', {skip:!configured,timeout:120000},async t=>{
  const {pin,exam,practice}=await loadInputs();
  const [modules,ownerBytes]=await Promise.all([readFile(join(root,'modules.json'),'utf8').then(JSON.parse),readFile(join(root,'base.json'))]);
  const app=await setupIntegratedC({docs:[practice],modules,ownerBytes,exam,theoryExpansion:pin,allowFixture:false});
  t.after(app.close);
  const req=(name,body)=>app.request('/api/'+name,body,{extra:{'X-CBT-Mode-Version':'2'}});
  const res=await req('courses');assert.equal(res.status,200);const courses=await res.json();
  assert.equal(courses.courses.length,105);assert(!courses.instant.some(x=>x.bankTopics?.length));
  const start=await req('instant',{subject:'theory',mode:'C',variant:'bank-practice',topic:'theory:静電気',request:randomUUID()});
  assert.equal(start.status,200);const outcome=await start.json();assert.equal(outcome.stage,'hold');assert.equal(outcome.planId,null);
});
