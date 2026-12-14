// Exhaustive analysis for SMALL, already verified releases. Never used by
// Workers to change sampling, price an exposure, approve or select content.
import assert from "node:assert/strict";
import {token} from "./fixture-host.mjs";
export const unique=xs=>[...new Set(xs)];
export const count=xs=>Object.fromEntries(unique(xs).sort().map(k=>[k,xs.filter(x=>x===k).length]));
const name=(key,x)=>key+"="+x;
const keys=c=>["id","family","originRef","ancestor"].filter(k=>c[k]).map(k=>name(k,c[k]));
export function pair(a,b) {
  const left=new Set(a.flatMap(keys)),right=new Set(b.flatMap(keys));
  const overlap=k=>a.filter(c=>right.has(name(k,c[k]))).length;
  // One item can collide with two rows through different identities; a
  // conservative undirected edge uses the larger directional union count.
  const touch=(rows,set)=>rows.filter(c=>keys(c).some(k=>set.has(k))).length;
  return {id:overlap("id"),family:overlap("family"),related:Math.max(touch(a,right),touch(b,left))};
}
// Maximum all-pairs compatible group for a diagnostic threshold only.
// A greedy coloring bounds clique size. Finite branch budget; never report
// a greedy witness as an exact optimum on exhaustion. No solver dependency.
export function maxGroup(adj,limit=50000){
  const n=adj.length;
  assert(Number.isSafeInteger(limit)&&limit>0);
  const witness=[];
  let operations=0,truncated=false,best=[];
  function search(available){
    if(operations>=limit){truncated=true;return;}
    operations++;
    if(!available.length){if(witness.length>best.length)best=witness.slice();return;}
    if(available.length+witness.length<=best.length)return;
    const order=[],bounds=[];
    let pending=available.slice(),colors=0;
    while(pending.length){
      colors++;
      const color=[],later=[];
      for(const i of pending){
        if(color.some(j=>adj[i].has(j)))later.push(i);
        else {color.push(i);order.push(i);bounds.push(colors);}
      }
      pending=later;
    }
    for(let p=order.length-1;p>=0;p--){
      if(witness.length+bounds[p]<=best.length)return;
      const i=order[p];
      witness.push(i);
      search(order.slice(0,p).filter(j=>adj[i].has(j)));
      witness.pop();
      if(truncated)return;
    }
  }
  search(Array.from({length:n},(_,i)=>i));
  for(const i of best)for(const j of best)if(i!==j)assert(adj[i].has(j));
  return {status:truncated?"HOLD":"PASS",lower:best.length,upper:truncated?n:best.length,
    exact:truncated?null:best.length,operations,witness:best};
}
export function frontier(forms,limit=50000){
  assert(forms.length>0);
  const n=forms.length,size=forms[0].length;
  if(n>128)return {status:"HOLD",reason:"diagnostic-size-limit",n,size};
  assert(forms.every(x=>x.length===size));
  const pairs=[];
  for(let i=0;i<n;i++)for(let j=0;j<i;j++)pairs.push({i,j,...pair(forms[i],forms[j])});
  const histograms={};
  for(const k of ["id","family","related"])histograms[k]=count(pairs.map(p=>p[k]));
  const frontier=[];
  // No cherry-picked definition of "low". Sweep every possible cutoff;
  // a zero-overlap reading is available without inventing a weight.
  const adj=Array.from({length:n},()=>new Set());
  let prev=null,edges=0,ops=0;
  for(let cap=0;cap<=size;cap++){
    const old=edges;
    for(const p of pairs)if(p.related===cap){adj[p.i].add(p.j);adj[p.j].add(p.i);edges++;}
    if(!prev||edges!==old){
      const {witness,...r}=maxGroup(adj,limit);
      ops+=r.operations;prev=r;
    }
    frontier.push({cap,edges,lower:prev.lower,upper:prev.upper,exact:prev.exact});
  }
  assert(frontier.at(-1).exact===null||frontier.at(-1).exact===n);
  return {status:frontier.every(x=>x.exact!==null)?"PASS":"HOLD",n,size,pairs:pairs.length,histograms,frontier,ops,
    familySets:unique(forms.map(rows=>JSON.stringify(rows.map(c=>c.family).sort()))).length};
}
export function inventory(f){
  const {tool,ctx}=f;
  const exact=tool.enumerate(ctx);
  assert.equal(exact.compositions.size,ctx.a.compositionCount);
  const forms=[...exact.compositions.values()];
  const overall=frontier(forms);
  const everyId=new Set(forms.flatMap(xs=>xs.map(c=>c.id)));
  const privateRows=[],profiles=[];
  // Reachability is post joint assignment, not just local eligibility.
  for(const p of f.profiles){
    const stats=exact.profiles.get(p.id),rows=[...stats.sets.values()];
    const {unknown,bounds}=f.d.measureProfile(p,f.rules);
    const byVector=Map.groupBy(rows,xs=>JSON.stringify(xs.map(token)));
    const state=p.slots.map((s,i)=>{
      const reached=[...new Map(rows.map(arr=>[arr[i].digest,arr[i]])).values()];
      const alternatives=s.category==="U"?s.allowed:[token(s)];
      const families=unique(reached.map(c=>c.family));
      const choicesInVector=[...byVector.values()].map(xs=>unique(xs.map(arr=>arr[i].family)).length);
      const row={subject:f.subject,day:p.sittingDay,number:s.number,section:s.section,group:s.group||null,
        points:s.points,demand:s.demand,topic:s.topic,secondary:s.secondary,skill:s.skill,
        observed:token(s),allowed:alternatives,matched:stats.buckets[i].length,reachable:reached.length,
        realized:count(reached.map(token)),families:families.length,canSwitchFamilyWithoutVectorChange:choicesInVector.some(v=>v>=2),
        sameVectorMinimumFamilies:Math.min(...choicesInVector),sameVectorMaximumFamilies:Math.max(...choicesInVector),
        gap:!reached.length?"shortage":reached.length===1?"single-id":families.length===1?"single-family":
          choicesInVector.every(v=>v===1)?"depends-on-token-vector":"alternative-family",
        production:alternatives.includes("R0")?"R0 source verification only; other allowed types require independent review":
          "independent review required; no approval from this file"};
      privateRows.push(row);return row;
    });
    profiles.push({day:p.sittingDay,displayed:p.slots.length,unknown,reusedBounds:bounds.displayed.reused,
      scoredBounds:Object.values(bounds.scoring).map(x=>x.reused),
      bySection:count(state.map(r=>r.section)),byObserved:count(state.map(r=>r.observed)),byDemand:count(state.map(r=>r.demand)),
      ids:unique(rows.flatMap(xs=>xs.map(c=>c.id))).length,tokenVectors:byVector.size,
      fixedFamilyPositions:state.filter(x=>x.families===1).length,
      familySwitchSameVector:state.filter(x=>x.canSwitchFamilyWithoutVectorChange).length,
      gaps:count(state.map(x=>x.gap)),frontier:frontier(rows)});
  }
  const axes={};
  for(const k of ["topic","section","points","demand","observed","skill","secondary","number"]){
    const groups=Map.groupBy(privateRows,row=>JSON.stringify(row[k]));
    const counts=[...groups.values()].map(g=>({slots:g.length,reachable:g.reduce((acc,r)=>acc+r.reachable,0),
      allSingleFamily:g.every(r=>r.families===1),noSameVectorChange:g.every(r=>!r.canSwitchFamilyWithoutVectorChange)}));
    axes[k]={uniqueKeys:groups.size,allSingleFamily:counts.filter(g=>g.allSingleFamily).length,
      noSameVectorChange:counts.filter(g=>g.noSameVectorChange).length};
  }
  // A displayed elective still exposes a question; also report each scored
  // route after deduplication so neither elective is silently double-counted.
  const scored={};
  if(f.subject==="theory")for(const id of ["17","18"]){
    const paths=forms.map(qs=>qs.filter(q=>!q.group||q.targetNumber===id));
    assert(paths.every(qs=>qs.length===17&&qs.flatMap(c=>c.points).reduce((a,b)=>a+b,0)===100));
    const uniquePaths=[...new Map(paths.map(xs=>[tool.sig(xs),xs])).values()];
    scored[id]=frontier(uniquePaths);
  }
  const history=Object.values(ctx.ledger.current).filter(p=>p.subject===f.subject);
  return {privateRows,report:{approved:f.candidates.length,reachable:everyId.size,
    uniqueFamilies:unique(f.candidates.map(c=>c.family)).length,manifest:f.manifest,ledgerHash:ctx.ledgerHash,
    subject:f.subject,displayedPositions:privateRows.length,positionsByGap:count(privateRows.map(r=>r.gap)),
    recentWritten:{observedPapers:history.length,admittedPapers:f.profiles.length,
      unclassifiedPositions:history.reduce((r,p)=>r+(p.displayed-p.known),0),displayed:history.reduce((r,p)=>r+p.displayed,0),
      allUnknownPapers:history.filter(p=>p.allUnknown).length},
    profiles,axes,overall,scored}};
}
