// Local synthetic rows only. The checked-in runtime must have an empty pool.
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {generateVariant} from './variant-recipes.mjs';

const src=await readFile(new URL('./variant-recipes.mjs',import.meta.url),'utf8');
const marker='const PRIVATE_BATCH = Object.freeze({});';
assert.equal(src.split(marker).length,2);
const load=async batch=>{
  const body=src.replace(marker,()=> 'const PRIVATE_BATCH = Object.freeze('+JSON.stringify(batch)+');');
  return import('data:text/javascript;base64,'+Buffer.from(body).toString('base64'));
};
const subject='theory',sitting='fixture-only',version='C-theory-r6l-r3';
const slots=Array.from({length:18},(_,i)=>({number:String(i+1),section:i<14?'A':'B',
  points:i<14?[5]:[5,5],group:i>=16?'only-one':null}));
const rules={profile:{subject,legal_reference_day:null,minutes:90},sitting,slots};
const sourceRows=slots.map(({number,section,points},i)=>({
  meta:{id:version.replace('-r3',':'+number.padStart(2,'0')+'-r3'),day:null,revision:3,secondary:['mock'],
    family:'family'+i,origin:{status:'official-written',sitting,recipeVersion:version,kind:'modified',
      sourceVersion:'fixture',position:section+number}},
  row:{number,stem:'出典：fixture',parts:points.map((p,j)=>({number:j?'b':'a',points:p,correct:1+(i+j)%5}))}
}));
const slot=8,base=sourceRows[slot-1].meta.id;
const pool=[1,2].map(i=>({id:base+'-b1-'+i,row:{number:String(slot),stem:'出典：fixture',parts:[
  {...sourceRows[slot-1].row.parts[0],choices:Array(5).fill('stub'),rationales:Array(5).fill('stub'),lines:['stub']}]}}));
const input={subject,rules,sourceRows,seed:17};
const mock={theory:{slot,base,day:null,version,sitting,sourceVersion:'fixture',pool}};
test('C: request cannot provide batch, private finite variants preserve family and fall back when exhausted',async()=>{
  const old=generateVariant(input);
  assert.equal(old.generated,2);
  assert.deepEqual(generateVariant({...input,batch:mock}),old);
  const {generateVariant:staged}=await load(mock);
  const avoid=new Set();
  for(const count of [1,2]){
    const v=staged({...input,avoid});
    assert.equal(v.generated,3);assert.equal(v.maximum,old.maximum);
    assert.deepEqual(v.choices,old.choices);
    const {meta}=v.rows[slot-1];
    assert.equal(meta.family,sourceRows[slot-1].meta.family);
    assert.equal(meta.origin.position,sourceRows[slot-1].meta.origin.position);
    avoid.add(meta.id);assert.equal(avoid.size,count);
  }
  assert.deepEqual(staged({...input,avoid}),old);
});
test('C: mismatched or ambiguous private rows do not silently enter the paper',async()=>{
  for(const edit of [m=>m.slot=3,m=>m.sitting='other',m=>m.version='stale',m=>m.day='stale',
     m=>m.sourceVersion='other',m=>m.base='foreign',m=>m.pool[1].id=m.pool[0].id,
     m=>m.pool[1].row.parts[0].points++,m=>m.pool[0].row.parts[0].lines=[],
     m=>m.pool[0].row.parts[0].choices.pop(),m=>m.pool[0].row.parts.push({}),
     m=>m.pool[0].row.number='0']){
    const bad=structuredClone(mock);edit(bad.theory);
    const {generateVariant:staged}=await load(bad);
    assert.throws(()=>staged(input), RangeError);
  }
});
