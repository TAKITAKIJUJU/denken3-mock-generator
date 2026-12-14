// Owner-only C: keep the private adaption's source, marks and position. Derive
// two new numerical tasks on request; never describe a whole paper as new.
// The caller authenticates the catalog, source bytes and owner before use.
const assert = ok => { if (!ok) throw new RangeError("C: unavailable"); };
const series={
  theory:["C-theory-r6l-r3","理論 · 令和6年度下期",[2,3],18],
  power:["C-power-r7u-r2","電力 · 令和7年度上期",[2,13],17],
  law:["C-law-r7u-r2","法規 · 令和7年度上期",[3,9],13]
};
function random(seed) {
  let s=seed;
  const int=(lo,hi)=>{
    s=(Math.imul(s,1664525)+1013904223)>>>0;
    return lo+Math.floor((hi-lo+1)*s/4294967296);
  };
  const shuffled=array=>{
    const arr=array.slice();
    for(let i=arr.length-1;i>0;i--){
      const j=int(0,i);
      [arr[i],arr[j]]=[arr[j],arr[i]];
    }
    return arr;
  };
  return {int,shuffled};
}
// A given numerical identity must always yield the same five choices, even
// for repeated requests issued before an exposure has been recorded.
function ordering(...params) {
  let state=2166136261;
  for(const c of params.join(":"))state=Math.imul(state^c.charCodeAt(0),16777619);
  return random(state);
}
// Independently decide every displayed option, including rounding.
function select(options,check){
  assert(options.length===5 && new Set(options.map(x=>x[0])).size===5);
  const flags=options.map(([text])=>check(text));
  assert(flags.filter(Boolean).length===1 && flags.every((v,i)=>v===options[i][2]));
  return {
    correct:flags.indexOf(true)+1,
    choices:options.map(([text],i)=>({text,id:"c"+(i+1),math:"",cells:[]})),
    rationales:options.map(x=>x[1])
  };
}
function numeric(rng,value,independent,precision,wrong) {
  const step=10**(-precision);
  assert(value>0&&Number.isFinite(independent)&&Math.abs(value-independent)<step/1000);
  const formatted=[[value.toFixed(precision),"解説の式で求めた値。",true]];
  for(const [x,msg] of rng.shuffled(wrong)){
    if(formatted.length===5)break;
    if(!Number.isFinite(x)||x<=0||formatted.some(([t])=>Math.abs(+t-x)<Math.max(2*step,0.02*value)))continue;
    formatted.push([x.toFixed(precision),msg,false]);
  }
  formatted.sort((a,b)=>+a[0]-b[0]);
  return select(formatted,t=>Math.abs(+t-independent)<=step*0.50001);
}
function sphere(rng){
  const cm=rng.int(32,215);
  if(cm===90)return;
  const r=cm/100,cap=4*Math.PI*8.85*r;
  // Independently put 1 pC on the sphere, compute the surface potential
  // in SI units, and divide that charge (in pC) by this potential.
  const voltage=(1e-12/(4*Math.PI*8.85e-12))/r;
  return {
    params:[cm],
    stem:`真空中の球形の金属衛星は半径 ${r.toFixed(2)} m。周囲に他の物体はなく、無限遠を電位の基準とし、真空の誘電率を 8.85 pF/m とする。`,
    prompt:"この衛星の静電容量［pF］に最も近い値はどれか。",
    lines:["導体球の外から見れば、電荷 Q が中心に集まった場合と同じ電界になる。半径 r の表面の電位は V＝Q/(4πε₀r)。",
      `電位 1 V あたりの電荷を求めるので C＝Q/V＝4πε₀r。4π×8.85×${r.toFixed(2)} ≒ ${cap.toFixed(1)} pF。pF/m に m を掛けているため、単位はそのまま pF になる。`],
    ...numeric(ordering(cm),cap,1/voltage,1,[
      [cap/2,"半径を直径と読んで半分にしている。"],[2*cap,"半径でなく直径を用いた。"],
      [8.85*r,"係数 4π が抜けている。"],[cap*r,"表面積と同じように半径を二乗している。"],
      [cap/Math.PI,"係数の π が抜けている。"],[cap*Math.PI,"π を重ねて掛けている。"],
      [cap/r**2,"半径に反比例するのは、一定電荷のときの表面電位。"]])
  };
}
function induction(rng){
  const n=rng.int(25,90), end=20*rng.int(3,8), first=end+20*rng.int(11,23), t=10*rng.int(4,11);
  const e=n*(first-end)/t,linkedFlux=(first*1e-3)*n-(end*1e-3)*n;
  return {
    params:[n,first,end,t],
    stem:`${n} 回巻きのコイルの各巻を貫く磁束は等しく、表のように時間とともに直線的に変化した。`,
    figure:'<table><thead><tr><th scope="col">経過時間 [ms]</th><th scope="col">磁束 [mWb]</th></tr></thead>'+
      `<tbody><tr><td>0</td><td>${first}</td></tr><tr><td>${t}</td><td>${end}</td></tr></tbody></table>`,
    prompt:"この間の誘導起電力の大きさ［V］に最も近い値はどれか。",
    lines:[`表の上下の値を引く。変化量の大きさは ${first}−${end}＝${first-end} mWb、経過時間は ${t} ms。`,
      `1巻の起電力は磁束の変化量を時間で割ったもの。分子・分母の「ミリ」は相殺される。各巻の分を足すと |e|＝${n}×${first-end}/${t} ≒ ${e.toFixed(1)} V。問われているのは向きではなく大きさ。`],
    ...numeric(ordering(n,first,end,t),e,linkedFlux/(t/1000),1,[
      [e/n,"1巻の値で止めた。"],[n*first/t,"終わりの磁束を 0 とした。"],
      [n*end/t,"終わりの磁束だけを使った。"],[n*(first+end)/t,"同方向の磁束は差を取る。"],
      [e/2,"変化の速さは一定。三角形の面積のように半分にはしない。"],
      [2*e,"1巻を往路と復路で二重に数えた。"]])
  };
}
function turbine(rng){
  const p=10*rng.int(8,26), percent=rng.int(80,94), hi=3400, lo=20*rng.int(112,126);
  if(p===180&&percent===90&&lo===2400)return;
  const drop=hi-lo, work=drop*percent/100, ideal=p*3600/drop;
  const flow=p*3600/work, actualExit=lo+drop*(100-percent)/100;
  // Power in kW -> kg/s, independently via the actual outlet enthalpy.
  const viaExit=(p*1000/(hi-actualExit))*3600/1000;
  return {
    params:[p,percent,lo],
    prompt:`抽気のない蒸気タービン。入口比エンタルピーは ${hi} kJ/kg、同じ排気圧まで等エントロピーで膨張した場合の出口比エンタルピーは ${lo} kJ/kg。内部効率は ${percent} %、軸出力は ${p} MW で、機械損失は無視できる。毎時の蒸気量［t/h］に最も近い値はどれか。`,
    lines:[`まず蒸気 1 kg の仕事を求める。理想落差は ${hi}−${lo}＝${drop} kJ/kg。実際に軸の仕事になるのはその ${percent} %、つまり ${work} kJ/kg。`,
      `${p} MW は毎秒 ${p*1000} kJ。これを 1 kg 分の仕事で割り、毎時に直してトンで表すと、(${p*1000}÷${work})×3600÷1000 ≒ ${flow.toFixed(1)} t/h。効率が低いほど、同じ出力に必要な蒸気は増える。`],
    ...numeric(ordering(p,percent,lo),flow,viaExit,1,[
      [ideal,"効率を 100 % とみなしている。"],[ideal*percent/100,"仕事が減るほど必要な流量は増える。効率は割る。"],
      [flow/3.6,"kg/s を t/h に換算していない。"],[flow*100/percent,"効率を二重に適用した。"],
      [flow*2,"1回の通過で生じる仕事を半分とした。"],[p*3600/hi,"入口比エンタルピーの全量が仕事になるわけではない。"]])
  };
}
function distribution(rng){
  const a=rng.int(65,83), b=rng.int(90,99);
  if(a===80&&b===96)return;
  const k=b/a;
  // Reconstruct line currents at a common reference loss, voltage and R.
  const active=pf=>Math.sqrt(3)*6600*Math.sqrt(300/(3*0.25))*(pf/100);
  return {
    params:[a,b],
    prompt:`平衡三相3線式の配電線で受電端の遅れ力率を ${a} % から ${b} % に改善したが、線路の抵抗損は変わらなかった。受電端線間電圧・各線抵抗は一定、線路の静電容量は無視する。変更後の受電端有効電力は変更前の何倍か。最も近い値を選べ。`,
    lines:["各線抵抗 R と損失 3I²R が一定なら、線電流の大きさ I も変わらない。",
      `有効電力 P＝√3VIcosφ のうち、√3VI が前後の比で消える。変更後÷変更前＝${b}/${a} ≒ ${k.toFixed(3)}。電流は同じでも、仕事をする成分が増えた。`],
    ...numeric(ordering(a,b),k,active(b)/active(a),3,[
      [1/k,"変更前と変更後を逆にしている。"],[1/k**2,"力率比を逆にした上で二乗している。"],
      [1,"不変なのは皮相電力。"],[k**2,"電流の二乗に比例するのは抵抗損。"],
      [1+(b-a)/100,"力率の差をそのまま増加率とした。"],[k*Math.sqrt(3),"三相の係数は前後で共通なので消える。"]])
  };
}
function leakage(rng){
  const max=2*rng.int(25,100), actual=2*rng.int(5,20);
  if(max===80&&actual===32)return;
  const limit=max*1000/2000;
  return {
    params:[max,actual],
    prompt:`供給用の低圧電線路中の絶縁部分について、最大供給電流は ${max} A、実際の供給電流は ${actual} A である。電気設備技術基準の絶縁性能の判定に用いる電圧と、許容される漏えい電流の最大値［mA］の組を選べ。`,
    lines:[`供給用の電線路なので、使用電圧を加えたときに最大供給電流の 1/2000 以下という条件を使う。実際に流れている ${actual} A は基準ではない。`,
      `${max} A÷2000＝${(max/2000).toFixed(3)} A。mA なら 1000 倍で ${limit} mA。需要場所の絶縁抵抗を問う条件とは異なる。`],
    basis:"電気設備に関する技術基準を定める省令第22条。使用電圧と最大供給電流が基準。",
    ...select(ordering(max,actual).shuffled([
      [`使用電圧・${limit}`,"最大供給電流の 1/2000 を mA で表した。",true],
      [`使用電圧・${actual/2}`,"実電流は使わない。",false],
      [`対地電圧・${actual/2}`,"電圧も基準電流も異なる。",false],
      [`最大使用電圧・${limit}`,"電流は正しいが、使用電圧の指定が違う。",false],
      [`使用電圧・${max}`,"分母を 1000 としている。",false]
    ]),text=>{const [v,i]=text.split("・");return v==="使用電圧"&&Number(i)*2===max;})
  };
}
function duct(rng){
  const s=rng.int(32,240)*50;
  if(s===3000)return;
  const general=s*20/100, control=s*50/100, other=s*32/100;
  return {
    params:[s],
    prompt:`低圧屋内配線の金属ダクトの内部断面積は ${s} mm²。一般動力回路を収める場合と自動制御回路だけの場合の、絶縁被覆を含む電線断面積の合計の上限［mm²］を順に選べ。占積率だけで判定する。`,
    lines:[`ダクト内に占める割合を使う。動力回路は原則の 20 %、したがって ${s}×0.20＝${general} mm²。`,
      `自動制御回路だけなら 50 % までなので ${s}×0.50＝${control} mm²。動力線も混在する場合は「のみ」に当たらない。`],
    basis:"電気設備の技術基準の解釈第162条第1項第2号。被覆込みで原則20％、制御回路等のみの特例50％。",
    ...select(ordering(s).shuffled([
      [`${general}・${control}`,"原則と特例の順。",true],
      [`${control}・${general}`,"原則と特例が逆。",false],
      [`${general}・${general}`,"専用の場合の上限を低くした。",false],
      [`${other}・${control}`,"動力回路を 32 % としている。",false],
      [`${other}・${s*48/100}`,"32 % と 48 % はこの規定ではない。",false]
    ]),text=>{const [a,b]=text.split("・").map(Number);return a*5===s&&b*2===s;})
  };
}
const recipes={theory:[sphere,induction],power:[turbine,distribution],law:[leakage,duct]};
function balanced(rows,choices){
  return (choices.length?choices:[-1]).every(excluded=>{
    const keys=rows.flatMap(({row},i)=>i===excluded?[]:row.parts.map(p=>p.correct));
    return keys.every((v,i)=>!(keys[i-1]===v&&keys[i-2]===v)&&
      keys.filter(k=>k===v).length<keys.length*0.4);
  });
}
// Empty in the checked-in worker. A private, locally pinned QA build can
// exercise finite numeric variants without changing catalog or historic IDs.
// No client parameter, stored plan or course supplies these rows. Enabling a
// real release requires separate review; this code conveys no permission.
const PRIVATE_BATCH = Object.freeze({});

function numericBatch(subject,sourceRows,rules,version,slots,avoid){
  const b=PRIVATE_BATCH[subject];
  if(!b)return null;
  const index=b.slot-1,src=sourceRows[index];
  assert(Number.isSafeInteger(b.slot)&&src&&!slots.includes(b.slot)&&!rules.slots[index].group&&
    b.base===src.meta.id&&b.sitting===rules.sitting&&b.version===version&&
    b.day===src.meta.day&&b.sourceVersion===src.meta.origin.sourceVersion&&
    Array.isArray(b.pool)&&b.pool.length>0&&b.pool.length<=64);
  const seen=new Set();
  for(const {id,row} of b.pool){
    assert(typeof id==="string"&&id.startsWith(b.base+"-b1-")&&/^[1-9][0-9]*$/.test(id.slice(b.base.length+4))&&
      !seen.has(id)&&String(row.number)===src.row.number&&row.stem.includes("出典：")&&
      row.parts.length===src.row.parts.length&&row.parts.every((p,i)=>
        p.number===src.row.parts[i].number&&p.points===src.row.parts[i].points&&
        Number.isInteger(p.correct)&&p.correct>=1&&p.correct<=5&&
        p.choices.length===5&&p.rationales.length===5&&p.lines.length>0));
    seen.add(id);
  }
  return {index,available:b.pool.filter(v=>!avoid.has(v.id))};
}

export function generateVariant({subject,mode="C",seed,sourceRows,rules,avoid=new Set()}){
  assert(Object.hasOwn(series,subject)&&mode==="C"&&Number.isInteger(seed)&&seed>=0&&seed<=4294967295);
  const [version,title,slots,count]=series[subject];
  const rng=random(seed),choices=subject==="theory"?[16,17]:[];
  assert(avoid instanceof Set && rules?.profile?.subject===subject && Array.isArray(sourceRows) &&
    sourceRows.length===count && new Set(sourceRows.map(x=>x.meta.id)).size===count && rules.slots.length===count &&
    (subject!=="law"||rules.profile.legal_reference_day==="2025-04-01"));
  sourceRows.forEach(({meta,row},i)=>{
    const slot=rules.slots[i],o=meta.origin;
    assert(o.kind==="modified"&&o.recipeVersion===version&&o.position===slot.section+slot.number&&
      meta.id===version.replace(/-r(\d+)$/,":"+String(i+1).padStart(2,"0")+"-r$1")&&
      o.status==="official-written"&&o.sitting===rules.sitting&&meta.day===rules.profile.legal_reference_day&&
      row.number===slot.number&&row.parts.length===slot.points.length&&
      row.parts.every((p,k)=>p.points===slot.points[k]&&Number.isInteger(p.correct)&&p.correct>=1&&p.correct<=5)&&row.stem.includes("出典："));
  });
  const batch=numericBatch(subject,sourceRows,rules,version,slots,avoid);
  for(let trial=0;trial<64;trial++){
    const rows=sourceRows.slice();
    let changed=0;
    for(const [index,n] of slots.entries()){
      const data=recipes[subject][index](rng);
      if(!data)continue;
      const {meta,row}=sourceRows[n-1];
      const id=meta.id+"-n1-"+data.params.join("-");
      if(avoid.has(id))continue;
      const source=row.stem.slice(row.stem.lastIndexOf("出典：")).replace("独自の審査稿。","学習用に数値を再設定。");
      const part={number:"",columns:[],points:row.parts[0].points,prompt:data.prompt,formula:"",
        choices:data.choices,correct:data.correct,rationales:data.rationales,lines:data.lines};
      if(data.basis)part.teaching={basis:data.basis,referenceDay:meta.day,afterIdea:false,mathml:[]};
      rows[n-1]={
        meta:{...meta,id,revision:meta.revision+1,origin:{...meta.origin,recipeVersion:version+":numeric-v1"},
          demand:{level:"standard",skills:meta.secondary.slice(),stages:2}},
        row:{number:row.number,stem:[data.stem,source].filter(Boolean).join("\n"),
          figure:data.figure??"",solution_figure:"",parts:[part]}
      };
      changed++;
    }
    if(changed!==slots.length)continue;
    let supplement="";
    if(batch?.available.length){
      const {index,available}=batch;
      const {meta,row}=sourceRows[index];
      let found=false;
      for(const candidate of rng.shuffled(available)){
        rows[index]={meta:{...meta,id:candidate.id,revision:meta.revision+2,
          origin:{...meta.origin,recipeVersion:version+":batch-v1"}},
          row:{...candidate.row,number:row.number}};
        if(balanced(rows,choices)){found=true;break;}
      }
      if(!found)continue;
      changed++;
      supplement="、事前に作成した数値変種を1大問使用";
    }else if(!balanced(rows,choices))continue;
    return {subject,mode,seed,kind:"hybrid",rows,choices,generated:changed,maximum:100,
      seconds:rules.profile.minutes*60,listed:rows.reduce((n,x)=>n+x.row.parts.length,0),
      label:title+" 改変（数値再生成）",
      note:`公表筆記の改変版。全${count}大問のうち${slots.length}大問の数値・選択肢・解説を再計算し${supplement}、残り${count-changed}大問は固定です。`+
        (subject==="law"?"法令基準日 2025-04-01（出題当時）。":"")};
  }
  throw new RangeError("C: exhausted");
}
