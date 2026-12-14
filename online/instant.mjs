// On-demand, server-only numerical and decision recipes. No outside service or
// material store. The owner controller owns identity, authorization, validated D
// inputs, admission, lifecycle and deduplication against prior exposed IDs.
// Numerical keys are exact integers in the printed unit. Every candidate,
// not just the key, is substituted in a second relation on each request.
import {requireDisplay,summary} from "./contracts.mjs";

const subjects = {theory:"理論", power:"電力", law:"法規"};
const check = (v, reason="recipe integrity") => { if (!v) throw new RangeError(reason); };
const day="2026-04-01";
const legal={
  scope:"電気事業法施行規則第56条の表・三（四及び六の範囲を除く）。発電所だけでなく蓄電所にも出力制限がある。",
  insulation:"電気設備に関する技術基準を定める省令第58条の表。電気使用場所の低圧電路で絶縁抵抗により判定する場合。"
};
function rng(seed) {
  let state=seed;
  // Deterministic, not an authentication secret. The caller generates a random seed.
  const draw=(n)=>{
    state=(state+0x9e3779b9)>>>0;
    let v=state;
    v=Math.imul(v^(v>>>16),0x21f0aaad);
    v=Math.imul(v^(v>>>15),0x735a2d97);
    return ((v^(v>>>15))>>>0)%n;
  };
  return {
    int:(lo,hi)=>lo+draw(hi-lo+1),
    pick:choices=>choices[draw(choices.length)],
    shuffle:items=>{
      const a=[...items];
      for(let i=a.length-1;i>0;i--){const j=draw(i+1);[a[i],a[j]]=[a[j],a[i]];}
      return a;
    }
  };
}
const m=(...parts)=>'<math xmlns="http://www.w3.org/1998/Math/MathML" display="block"><mrow>'+parts.join("")+'</mrow></math>';
const t=s=>"<mtext>"+s+"</mtext>";
const frac=(a,b)=>"<mfrac>"+t(a)+t(b)+"</mfrac>";
const diagram=(title,inside,h=124)=>'<svg xmlns="http://www.w3.org/2000/svg" width="300" height="'+h+
  '" viewBox="0 0 300 '+h+'" font-size="13" font-family="sans-serif" fill="#142c45" role="img" aria-label="'+
  title+'"><title>'+title+'</title>'+inside+'</svg>';
const line=d=>'<path d="'+d+'" stroke="#183658" stroke-width="2" fill="none"/>';
const txt=(x,y,v)=>'<text text-anchor="middle" x="'+x+'" y="'+y+'">'+v+'</text>';
const dot=(x,y)=>'<circle cx="'+x+'" cy="'+y+'" r="3"/>';
const box=(x,y,w,h)=>'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" stroke="#183658" stroke-width="2" fill="white"/>';
function table(header,data) {
  const width=300/header.length, all=[header,...data];
  return diagram(all.map(row=>row.join(" ")).join("。"),
    all.map((row,i)=>'<rect x="1" y="'+(i*26+1)+'" width="298" height="26" fill="'+
      (i===0?"#d2e6f4":i%2?"#f3f6fa":"#fff")+'"/>'+row.map((v,j)=>txt(width*(j+.5),i*26+19,v)).join("")).join(""),
    all.length*26+2);
}

function part(prompt,ordered,verify,lines,mathml,basis="") {
  const flags=ordered.map(([v])=>verify(v));
  check(ordered.length===5 && flags.filter(Boolean).length===1 && flags.every(v=>typeof v==="boolean"));
  check(ordered.every(([v,why])=>String(v) && why?.length>0));
  return {number:"",prompt,columns:[],points:5,correct:1+flags.indexOf(true),
    choices:ordered.map(([v],i)=>({id:"c"+(i+1),text:String(v),cells:[],math:""})),
    lines,rationales:ordered.map(([,why])=>why),formula:"",
    teaching:{mathml,basis,referenceDay:"",afterIdea:true}};
}
function ask(r,prompt,value,verify,lines,mathml,distractors,basis) {
  check(Number.isSafeInteger(value) && verify(value));
  const wrong=new Map();
  for(const [v,reason] of distractors) {
    if (!Number.isSafeInteger(v) || v===value || wrong.has(v)) continue;
    check(!verify(v));
    wrong.set(v,reason);
  }
  check(wrong.size>=4,"few distinct distractors");
  const answers=[[value,lines.at(-1)],...r.shuffle(wrong).slice(0,4)].sort((a,b)=>a[0]-b[0]);
  return part(prompt+"として正しいものを一つ選べ。",answers,verify,lines,mathml,basis);
}
const item=(parameters,stem,parts,figure="",solution="")=>({parameters,stem,parts,figure,solution_figure:solution});

// The approach in phase3b_power_numeric.py (dimensional distractors, explicit
// assumptions and a separate balance check) is applied to the online recipes.
// Original recipes form new variants only; they do not constitute an AI author.
const recipes={};
function recipe(subject,topic,id,skill,stages,build){
  (recipes[subject]??={})[topic]={id,skill,stages,build};
}
recipe("theory","静電気","redistribute","孤立系の電荷保存",2,r=>{
  const a=r.int(2,8),b=a+r.int(1,7),x=r.int(2,12),v=(a+b)*x,q=a*v,y=a*x;
  return item([a,b,v],a+" μF のコンデンサ甲を "+v+" V に充電し、電源から切り離した。未充電の "+b+" μF の乙を、甲と並列に抵抗を介して接続した。両コンデンサの漏れを無視する。",
    [ask(r,"十分時間がたったときの甲の端子電圧の大きさ [V]",y,z=>(z*a+z*b===q),
      ["つなぎ替えで電源は外れている。二つの上側極板を一組にすると、その自由電荷の和は保存される。",
       "最初の電荷は "+a+" × "+v+" ＝ "+q+" μC。十分時間がたてば抵抗の電圧降下はゼロになり、両方が同じ電圧になる。",
       "合計 "+(a+b)+" μF で電荷を分けるので、電圧は "+y+" V。最初の電圧より下がる。"],
      [m(t("V ＝ "),frac("Q","C甲 ＋ C乙"),t(" ＝ "),frac(q,a+b))],
      [[v,"最初の電圧。電源をつないだままなら維持される。"],[b*x,"乙の容量を初めに充電した扱いになる。"],
       [x,"初めの電荷を計算するとき、甲の容量を掛け忘れている。"],[y*2,"電荷保存で必要な値の2倍になる。"],
       [y+x,"甲を実際より1 μF大きく見て初期電荷を増やしている。"],[y-x,"初めの電荷が足りない計算。"]])]);
});
recipe("theory","電磁気","flux-ramp","誘導起電力と磁束変化",2,r=>{
  const n=20*r.int(4,18),a=r.int(2,7),b=r.int(1,6),duration=r.pick([2,4,5]),v=n*(a+b)/duration;
  return item([n,a,b,duration],n+" 回巻の開放コイルを貫く磁束が "+duration+" ms の間に −"+a+" mWb から ＋"+b+" mWb まで直線的に変化する。磁束は全ての巻線に等しく鎖交する。",
    [ask(r,"この間の誘導起電力の大きさ [V]",v,z=>z*duration===n*b-(-a*n),
      ["磁束そのものではなく、磁束のグラフの傾きに巻数を掛ける。",
       "負から正へ移るので変化量は "+b+" − (−"+a+") ＝ "+(a+b)+" mWb。分子と分母のミリは打ち消し合う。",
       "大きさは "+n+" × "+(a+b)+" ÷ "+duration+" ＝ "+v+" V。向きを示す負号は大きさに付けない。"],
      [m(t("|e| ＝ N "),frac("|ΔΦ|","Δt"))],
      [[n*b/duration,"終点の磁束だけでは変化量にならない。"],[n*a/duration,"ゼロに達するまでの変化分しか数えていない。"],
       [n*(a+b),"時間を1 msとして計算した値。"],[v*2,"傾きを二重に数えている。"],[v*duration*duration,"変化量を時間で割らずに掛けた値。"],
       [v*1000,"mWb のミリを無視すると1000倍になる。"]])]);
});
recipe("theory","直流回路","divider","分流と節点の電流保存",2,r=>{
  const a=r.int(2,9),b=a+r.int(1,9),x=r.int(1,7),i=(a+b)*x,y=b*x;
  return item([a,b,i],"一定の直流電流 "+i+" A が、図の二つの抵抗に分かれる。配線の抵抗は無視する。",
    [ask(r,a+" Ω の枝を流れる電流の大きさ [A]",y,z=>a*z===b*(i-z),
      ["並列の両枝は端子が共通で、電圧が等しい。小さい抵抗の方に多く流れる。",
       "求める電流を I と置くと、もう一方は "+i+" − I。等しい電圧を両側に書き、"+a+"I ＝ "+b+"("+i+" − I)。",
       "I の項を集めると "+(a+b)+"I ＝ "+b*i+"。よって "+y+" A。"],
      [m(t("I ＝ "),frac(b+" × "+i,a+" ＋ "+b))],
      [[a*x,"逆の枝を選んだ値。分子に入れるのは他方の抵抗。"],[i,"分かれる前の全電流。"],[x,"抵抗の比の1単位に当たり、さらに他方の抵抗値を掛ける必要がある。"],
       [y-x,"両枝の電圧が等しくならない。"],[y+x,"もう一方の枝の電圧が低くなってしまう。"],[i/2,"2等分できるのは抵抗が同じとき。"]])],
    diagram("左端から並列接続した "+a+" Ω と "+b+" Ω に流入して右端に合流する。",
      line("M12 65H70V29H232V99H70V65 M232 65H284 M37 59L46 65L37 71")+
      dot(70,65)+dot(232,65)+box(120,17,60,24)+box(120,87,60,24)+txt(150,34,a+" Ω")+txt(150,104,b+" Ω")+txt(36,47,i+" A")));
});
recipe("theory","単相交流","parallel-rl","並列枝の直交電流",2,r=>{
  const k=r.int(1,8),s=r.int(1,12),v=12*k*s, R=4*k,X=3*k, y=5*s;
  return item([v,R,X],"抵抗 "+R+" Ω と誘導性リアクタンス "+X+" Ω の理想コイルを並列にして、実効値 "+v+" V の正弦波電源をつないだ。定常状態とする。",
    [ask(r,"電源電流の実効値 [A]",y,z=>z>0 && (z*R*X)**2===v*v*(R*R+X*X),
      ["並列なので、先に各枝の電流を出す。同じ電圧でも電流の位相はそろわない。",
       "抵抗電流は "+v+" ÷ "+R+" ＝ "+3*s+" A。コイル電流は "+v+" ÷ "+X+" ＝ "+4*s+" A で90°遅れ、複素数では −j"+4*s+" A。",
       "直角三角形の斜辺に相当するから、大きさは "+y+" A。枝電流の和より小さく、各枝より大きい。"],
      [m(t("I ＝ "),"<msqrt>"+t((3*s)+"² ＋ "+(4*s)+"²")+"</msqrt>")],
      [[3*s,"抵抗の枝だけの値。"],[4*s,"コイルの枝だけの値。"],[7*s,"向きを無視して二つの大きさを加えている。"],[s,"逆向きの電流と仮定した差。位相差は180°ではない。"],[12*s,"リアクタンスと抵抗の差だけを分母にできない。"]])],"",
    diagram("右に抵抗電流、下にコイル電流、対角線が合成電流",
      line("M54 18H126V114 M54 18L126 114 M117 13L126 18L117 23 M121 105L126 114L131 105 M116 109L126 114L124 103")+
      txt(92,13,3*s+" A")+txt(184,69,"−j"+(4*s)+" A")+txt(59,88,y+" A")));
});
recipe("theory","過渡現象","rc-step","一次遅れと残差",2,r=>{
  const a=r.int(2,15),d=4*r.int(3,20),k=r.int(2,8),c=r.int(2,10),f=a+d,y=a+3*d/4;
  return item([a,f,k,c],"初め "+a+" V に充電した "+c+" μF のコンデンサの正極側を、"+k+" kΩ の抵抗を通じて "+f+" V の直流電源の正極へ接続した。負極同士は直結し、電源とコンデンサは理想的とする。指数関数の値は exp(−1.386) ≒ 0.25 とする。",
    [ask(r,"接続から "+(1.386*k*c).toFixed(3)+" ms 後のコンデンサ電圧に最も近い値 [V]",y,z=>4*(f-z)===f-a,
      ["指数関数で減るのは到達値までの差。電圧そのものがゼロに近づくわけではない。",
       "時定数は "+k+" kΩ × "+c+" μF ＝ "+k*c+" ms。経過時間はその1.386倍なので、差は約1/4に減る。",
       "差 "+d+" V のうち残るのは約 "+d/4+" V。最終値 "+f+" V から引いて約 "+y+" V。"],
      [m(t("V ＝ "+f+" − "+d+" × 0.25"))],
      [[a,"切替直後の値。"],[a+d/4,"残った差を電圧の増加分と混同した。"],[f,"十分に時間がたった値。"],[d/4,"最終値までの差。"],[3*d/4,"増加分であって初期値が抜けている。"],[a+d/2,"差が半減した段階で止めている。"]])]);
});
recipe("theory","電子回路","transistor","直流電流増幅率と電流の合流",1,r=>{
  const h=r.int(5,18)*10, b=5*r.int(2,33),e=(h+1)*b;
  return item([h,b],"能動領域で動作する NPN トランジスタの直流電流増幅率は "+h+"、ベース電流は "+b+" μA である。コレクタ・ベースには電流が流れ込み、エミッタから流れ出る。",
    [ask(r,"エミッタ電流の大きさ [μA]",e,z=>(z-b)===h*b,
      ["電流増幅率が直接教えてくれるのは、ベース電流に対するコレクタ電流の比。",
       "コレクタ電流は "+h+" × "+b+" ＝ "+h*b+" μA。端子での電流保存からベース電流も加える。",
       "エミッタ電流は "+h*b+" ＋ "+b+" ＝ "+e+" μA。"],
      [m(t("Iᴇ ＝ (β ＋ 1) Iʙ"))],
      [[h*b,"コレクタ電流だけの値。"],[(h-1)*b,"ベース電流を差し引いている。"],[b,"流れ込む電流のうちベース側しか数えていない。"],[(h+2)*b,"ベース電流を2回足している。"],[10*e,"単位はどちらもμAなので10倍の補正は不要。"]])]);
});
recipe("theory","電気計測","shunt","分流器による測定範囲の拡大",2,r=>{
  const x=r.int(2,29), n=r.int(3,11),a=r.int(1,8),res=x*(n-1);
  return item([res,n,a],"内部抵抗 "+res+" Ω、最大目盛 "+a+" mA の直流電流計に分流抵抗を並列接続し、最大 "+a*n+" mA まで測れるようにする。配線抵抗を無視する。",
    [ask(r,"必要な分流抵抗 [Ω]",x,z=>(a*n-a)*z===res*a,
      ["電流計自身には、最大目盛の電流だけを残す。残りを横の抵抗に逃がす。",
       "分流抵抗の電流は "+a*n+" − "+a+" ＝ "+a*(n-1)+" mA。両枝の端子電圧は "+res+" × "+a+" ＝ "+res*a+" mV。",
       "電圧を分流電流で割ると "+x+" Ω になる。"],
      [m(t("R ＝ "),frac(res*a+" mV",a*(n-1)+" mA"))],
      [[res,"同じ抵抗では測定範囲は2倍にしかならない。"],[res*(n-1),"電流比と抵抗比が同じ向きになっている。"],[res*n,"大きな抵抗では必要な電流を逃がせない。"],[res+x,"並列なのに枝の抵抗を足した値。"],[x/2,"必要な分流電流が2倍になってしまう。"],[x*2,"必要な分流電流の半分しか流せない。"]])]);
});
recipe("theory","三相交流","star-delta","相電圧と三相電力",3,r=>{
  const v=r.pick([100,120,180,200,220,240,360,400]),r0=r.pick([5,10,20,25]),p=v*v/r0;
  return item([v,r0],"線間電圧 "+v+" V の平衡三相正弦波電源に、各相 "+r0+" Ω の等しい抵抗3本を Y 接続した。その後、同じ抵抗を Δ 接続に切り替える。電圧は実効値で一定とし、配線の抵抗を無視する。",
    [ask(r,"Y 接続時の合計消費電力 [W]",p,z=>z*r0===v*v,
      ["Y で一本の抵抗に掛かるのは線間電圧の 1/√3。電力は電圧の二乗に比例する。",
       "各相は V²/(3R)。3相分を足すと、3と1/3が消える。",
       "よって "+v+"² ÷ "+r0+" ＝ "+p+" W。"],
      [m(t("Pʏ ＝ 3 × "),frac("(V / √3)²","R"),t(" ＝ "),frac("V²","R"))],
      [[3*p,"各抵抗に線間電圧がそのまま掛かるのは Δ。"],[p/3,"これは1相分。3相全体の値を求める。"],[2*p,"抵抗の数は2本でなく3本。相電圧も確認する。"],[p/2,"線間から見た直列2本だけを計算した値。"],[p/4,"相電圧は線間電圧の1/2ではない。"],[4*p,"Y と Δ の消費電力を合計する必要はない。"]]),
    ask(r,"切替により増えた合計消費電力 [W]",2*p,z=>(z+p)*r0===3*v*v,
      ["Δ では各抵抗が線間に直結する。線間電圧を変えず、結線だけを変えた場合である。",
       "一本当たり "+p+" W なので、Δ では合計 "+3*p+" W。求めるのは切替後の値そのものではない。",
       "切替後から切替前を引き、増加は "+2*p+" W。"],
      [m(t("ΔP ＝ 3Pʏ − Pʏ ＝ 2Pʏ"))],
      [[3*p,"切替後の値であり増加分ではない。"],[p,"切替前の合計消費電力。"],[4*p,"二つの状態を加算している。"],[0,"線間電圧が同じでも相電圧が変わる。"],[6*p,"増加後の電力を基準にしている。"]])]);
});

// Flow, power, work and volume are intentionally not interchangeable. Choose
// input tuples giving exact kW and integer m³, not rounded answer keys.
recipe("power","水力発電","hydro-flow","水量収支と水力出力",2,r=>{
  const h=25*r.int(2,8),q=r.int(4,20),inflow=r.int(1,q-1),hours=r.int(2,8),p=196*(h/25)*q,draw=(q-inflow)*hours*3600;
  return item([h,q,inflow,hours],"有効落差 "+h+" m、総合効率80 % の水力発電所で、調整池から毎秒 "+q+" m³ を使い、"+hours+" 時間連続で発電する。この間、池には毎秒 "+inflow+" m³ の水が流入する。落差・効率は一定、水の密度は1 000 kg/m³、重力加速度は9.8 m/s² とする。放流や漏れなど他の出入りはない。",
    [ask(r,"発電端出力 [kW]",p,z=>z*50===49*8*h*q,
      ["水車を通る全流量から、毎秒失う位置エネルギーを求める。",
       "質量流量は "+q*1000+" kg/s。重力加速度と有効落差を掛けて W にし、効率を掛けた後に1000で割る。",
       "9.8 × "+h+" × "+q+" × 0.8 ＝ "+p+" kW。池への流入は発電用の流量から引かない。"],
      [m(t("P [kW] ＝ "),frac("ρ g Q H η","1000"))],
      [[p*5/4,"効率を掛ける前の水の出力。"],[p*hours,"出力に時間を掛けた値は発電電力量。"],[196*(h/25)*(q-inflow),"池の正味の減少量を水車の流量と混同した。"],[196*(h/25)*inflow,"池への流入分だけが水車を通るわけではない。"],[1000*p,"W と kW の換算が抜けている。"],[p/4,"80 % ではなく20 % の損失を求めている。"]]),
    ask(r,"この間の貯水量の減少量 [m³]",draw,z=>z+hours*inflow*3600===q*3600*hours,
      ["池を囲んで収支を考える。発電機の効率は水の出入りに影響しない。",
       "毎秒の減少量は "+q+" − "+inflow+" ＝ "+(q-inflow)+" m³。"+hours+" 時間は "+hours*3600+" 秒。",
       "両者の積は "+draw+" m³。水車を通る総水量より小さい。"],
      [m(t("ΔV ＝ (Q出 − Q入) × t"))],
      [[q*3600*hours,"流入を差し引いていない。"],[(q+inflow)*3600*hours,"流入と流出をどちらも減少分とした。"],[draw/60,"時間を分にしたところで止めている。"],[draw/3600,"毎秒の量に時間数を直接掛けた。"],[draw*4/5,"発電効率を貯水量に掛けている。"]])]);
});
recipe("power","火力発電","net-heat","燃料熱量と送電端出力",3,r=>{
  const flow=5*r.int(2,12),heat=5*r.int(4,9),eff=r.pick([32,36,40,44]),aux=r.int(3,9),
    thermal=flow*heat,gross=thermal*eff/100,net=gross*(100-aux)*10;
  return item([flow,heat,eff,aux],"火力発電所で低位発熱量 "+heat+" MJ/kg の燃料を毎秒 "+flow+" kg 消費する。発電端熱効率は同じ低位発熱量基準で "+eff+" %、発電端出力の "+aux+" % を所内で消費する。定常運転で、ほかに発電端と送電端の間の損失はない。",
    [ask(r,"送電端出力 [kW]",net,z=>z*10===flow*heat*eff*(100-aux),
      ["取り出せるのは燃料の熱の一部。さらに、送電できるのは発電した電力から所内消費を除いた分。",
       heat+" MJ/kg × "+flow+" kg/s ＝ "+thermal+" MW。これに "+eff+" % を掛けると発電端 "+gross+" MW。",
       "所内分を除くと "+gross+" × "+(100-aux)+" ÷ 100 × 1000 ＝ "+net+" kW。"],
      [m(t("P送 ＝ P発 × "),frac("100 − "+aux,"100"))],
      [[gross*1000,"発電端までの結果で、所内分を引いていない。"],[thermal*1000,"投入した熱を全て送れるとした値。"],[gross*aux*10,"これは所内電力。"],[thermal*(eff-aux)*10,"二つの百分率は基準が違うため、直接引けない。"],[gross*(100+aux)*10,"所内消費を出力に加えている。"],[net/10,"MW を kW にする倍率は100ではなく1000。"]])]);
});
recipe("power","原子力発電","capacity-factor","定格出力と設備利用率",2,r=>{
  const p=100*r.int(5,13),days=r.int(17,28),fraction=r.pick([50,60,70,75,80,90]),result=p*days*24*fraction/100;
  return item([p,days,fraction],"定格電気出力 "+p+" MW の原子力発電所が、30 日間のうち "+days+" 日間は定格の "+fraction+" % で連続発電し、残りの期間は停止した。出力は発電端で評価し、移行時間は無視する。",
    [ask(r,"この30日間の発電電力量 [MW·h]",result,z=>z*100===p*fraction*(30-(30-days))*24,
      ["設備の定格と、運転中の実出力を分ける。停止中の電力量はゼロ。",
       "運転中の出力は "+p*fraction/100+" MW。運転時間は "+days+" × 24 ＝ "+days*24+" h。",
       "実出力と運転時間を掛けると "+result+" MW·h。"],
      [m(t("W ＝ P定格 × "),frac(fraction,"100"),t(" × "+days*24))],
      [[p*24*30,"全期間定格運転した最大電力量。"],[p*24*days,"部分負荷であることを無視した。"],[result/24,"日を時間に換算していない。"],[p*24*30*fraction/100,"停止日にも発電した計算になっている。"],[p*24*(30-days)*fraction/100,"停止日数と運転日数を取り違えている。"]])]);
});
recipe("power","その他の発電","wind-curtail","風速と出力制約",2,r=>{
  const f=r.int(2,4),p=8*r.int(3,32),y=27*p/8,cap=p*2+r.int(2,10),loss=y-cap;
  return item([2*f,p,cap],"ある風力発電機の出力は風速 "+2*f+" m/s で "+p+" kW である。空気密度と受風面積は一定、出力制限前の変換効率は同じとする。風速 "+3*f+" m/s での出力上限は "+cap+" kW とし、制限前の出力が上限を超えるときは上限値で運転する。",
    [ask(r,"風速 "+3*f+" m/s で出力制限によって抑えられる電力 [kW]",loss,z=>8*(z+cap)===27*p,
      ["単位時間に入ってくる空気の質量が風速に比例し、各質量の運動エネルギーが風速の二乗に比例する。",
       "風速比は3/2。制限前の出力は "+p+" × 27/8 ＝ "+y+" kW。",
       "上限 "+cap+" kW を超える分は "+loss+" kW。"],
      [m(t("P自由 ＝ "+p+" × "),frac("3³","2³"))],
      [[y,"出力制限前の値であって、抑制分ではない。"],[cap,"実際の出力であって、抑制分ではない。"],[y-p,"最初の出力との差を取っている。"],[cap-p,"もとの出力から上限までの余裕。"],[p,"初めの出力。"],[p*9/4-cap,"風速の二乗比だけを用いている。"]].filter(([x])=>x>0))]);
});
recipe("power","変電設備","transformer-loss","負荷電流比と変圧器損失",2,r=>{
  const core=r.int(2,12)*20,k=r.int(2,6),cu=100*r.int(2,15),p=core+cu*k*k/100;
  return item([core,cu,k],"変圧器を定格電圧・定格周波数で使用する。鉄損は "+core+" W、定格電流時の銅損は "+cu+" W。鉄損と巻線抵抗は一定で、他の損失を無視する。",
    [ask(r,"負荷電流が定格の "+10*k+" % のときの合計損失 [W]",p,z=>(z-core)*100===cu*k*k,
      ["鉄損はこの条件では一定。一方、巻線の発熱は抵抗で消費する電力なので電流の二乗に比例する。",
       "このときの銅損は "+cu+" × ("+k+"/10)² ＝ "+(p-core)+" W。",
       "鉄損 "+core+" W を足すと "+p+" W。"],
      [m(t("P損 ＝ P鉄 ＋ P銅定格 × "),frac(k+"²","10²"))],
      [[cu+core,"定格時の全損失。"],[cu*k/10+core,"銅損を電流の一乗に比例させている。"],[core,"銅損を除いている。"],[p-core,"鉄損を加える前の値。"],[cu*k/10,"銅損を一乗比例にし、鉄損も落としている。"],[cu+2*core,"鉄損は1回だけ計上し、銅損は電流比の二乗で補正する。"]])]);
});
recipe("power","架空送電","sag","たるみと水平張力",2,r=>{
  const a=r.int(2,6),b=a+r.int(1,4),k=r.int(10,30),d=a*a*k,y=b*b*k;
  return item([a,b,k],"高さの等しい支持点間で、径間が "+a*40+" m のとき電線のたるみは "+d+" cm であった。比較する別の区間では径間が "+b*40+" m である。水平単位長さ当たりの一様な荷重と最低点の水平張力は両区間で等しい。無風・無着氷、放物線近似とする。",
    [ask(r,"別の区間のたるみ [cm]",y,z=>z*a*a===d*b*b,
      ["径間が延びると、荷重の総量とその作用する腕の長さがともに増す。このため径間の二乗が効く。",
       "たるみは単位荷重 × 径間² ÷ (8 × 水平張力)。変わらない項は比を取ると消える。",
       d+" × ("+b+"/"+a+")² ＝ "+y+" cm。"],
      [m(t("d₂ ＝ d₁ × "),frac("S₂²","S₁²"))],
      [[a*b*k,"径間の一乗比で計算した。"],[d,"径間による変化が抜けている。"],[y-d,"求めたのは増加分。"],[k*(b-a)**2,"径間の差を二乗した値は、変更後のたるみにはならない。"],[2*y,"両端の支持点ごとにたるみが生じるわけではない。"],[d+y,"二つの区間のたるみを合算している。"]])]);
});
recipe("power","地中送電","insulation-length","絶縁漏れの並列和",2,r=>{
  const a=r.int(1,5),b=a+r.int(1,7),k=r.int(2,20),R=(a+b)*k,y=a*k;
  return item([a,b,R],"一様な単心地中ケーブルを "+a+" km だけ用いたとき、導体と大地の間の絶縁抵抗が "+R+" MΩ であった。同じ仕様のケーブルをさらに "+b+" km 継ぎ足す。導体の全長で対地電圧は同じとし、端末・接続部の漏れ及び導体抵抗を無視する。",
    [ask(r,"継ぎ足した後の全区間の絶縁抵抗 [MΩ]",y,z=>z*(a+b)===R*a,
      ["ここで求めるのは銅線の端から端への抵抗ではなく、各位置から大地へ並列に漏れる経路の合成抵抗。",
       "同じ電圧なら長さに比例して漏れ電流が増えるので、絶縁抵抗は長さに反比例する。",
       "もとの "+a+" km から全長 "+(a+b)+" km になり、"+R+" × "+a+" ÷ "+(a+b)+" ＝ "+y+" MΩ。"],
      [m(t("R全長 ＝ R元 × "),frac("元の長さ","全長"))],
      [[R,"漏れ経路が増えても変わらないとした。"],[R*2,"銅線の長手方向の抵抗のように加算している。"],[b*k,"比の分子には追加分ではなく元の長さを入れる。"],[R/2,"半分になるのは同じ長さを追加した場合。"],[y*2,"全長は折り返さないので2倍にする必要はない。"],[y*3,"単心1本の測定。3相分を掛ける必要はない。"]])]);
});
recipe("power","配電","branched-dc","区間電流と抵抗損",3,r=>{
  const a=r.int(4,15),b=r.int(3,12),x=r.int(1,4),y=r.int(1,5),i=a+b,
    drop=i*x+b*y, loss=i*i*x+b*b*y;
  return item([a,b,x,y],"直流二線式配電線の往復分の電線抵抗は、電源端 S から分岐点 M まで "+x+" Ω、M から末端 N まで "+y+" Ω である。M で "+a+" A、N で "+b+" A を取り出す。両負荷の電流は一定で、電源の電圧は十分高い。",
    [ask(r,"S と N の線間電圧の差（S − N）[V]",drop,z=>z-b*(x+y)===a*x,
      ["最初の区間を通る電流には、先の負荷に届ける電流も含まれる。",
       "S–M には "+a+" ＋ "+b+" ＝ "+i+" A、M–N には "+b+" A。電線抵抗は往復分なので2倍しない。",
       "各区間の電圧降下を足して "+i*x+" ＋ "+b*y+" ＝ "+drop+" V。"],
      [m(t("ΔV ＝ "+i+" × "+x+" ＋ "+b+" × "+y))],
      [[a*x+b*y,"S–M にも末端負荷分が流れる。"],[i*(x+y),"M で分かれた電流まで末端に流れた計算。"],[b*(x+y),"中間の負荷を落としている。"],[2*drop,"往復抵抗を重ねて2倍した。"],[i*x,"最初の区間だけの降下。"],[b*y,"最終区間だけの降下。"]]),
    ask(r,"両区間を合わせた線路の抵抗損 [W]",loss,z=>z===a*(i*x)+b*(i*x+b*y),
      ["同じ電流が全区間を流れるのではない。区間ごとに電流を二乗してから抵抗を掛ける。",
       "S–M は "+i+"² × "+x+" ＝ "+i*i*x+" W。M–N は "+b+"² × "+y+" ＝ "+b*b*y+" W。",
       "合計 "+loss+" W。各負荷の電流と、そこまでの電圧降下の積を足しても一致する。"],
      [m(t("P損 ＝ "+i+"² × "+x+" ＋ "+b+"² × "+y))],
      [[a*a*x+b*b*y,"分岐前の電流に末端負荷を含めていない。"],[i*i*(x+y),"分岐後にも全電流が流れるとした。"],[i*i*x,"最初の区間だけで止めている。"],[2*loss,"往復分をさらに倍にした。"],[b*b*y,"最終区間だけの損失。"],[b*b*(x+y),"中間の負荷を落とした結果。"]])],
    diagram("S、M、N の順に並ぶ往復分の等価線路。MとNでそれぞれ負荷へ分岐。",
      line("M17 45H271 M156 45V83 M271 45V83 M150 74L156 83L162 74 M265 74L271 83L277 74")+
      box(56,32,54,26)+box(188,32,54,26)+dot(17,45)+dot(156,45)+dot(271,45)+
      txt(17,25,"S")+txt(156,25,"M")+txt(271,25,"N")+txt(83,50,x+" Ω")+txt(215,50,y+" Ω")+
      txt(156,103,a+" A")+txt(271,103,b+" A")));
});
recipe("power","電気材料","wire","抵抗率と体積保存",2,r=>{
  const a=r.int(3,9),b=a+r.int(1,4),k=r.int(1,7),res=k*a*a,y=k*b*b;
  return item([a,b,k],"一様な金属線の長さ "+a*10+" m、抵抗 "+res+" Ω を測定した。これを全体が一様になるように長さ "+b*10+" m まで引き延ばす。体積・温度・抵抗率は変化しないものとする。",
    [ask(r,"加工後の抵抗 [Ω]",y,z=>z*a*a===res*b*b,
      ["長さが増えるだけでなく、その分だけ断面積が小さくなる。二つの効果が同じ向きに働く。",
       "長さの比は "+b+"/"+a+"、断面積の比は逆数。抵抗は長さに比例、断面積に反比例する。",
       "従って "+res+" × ("+b+"/"+a+")² ＝ "+y+" Ω。"],
      [m(t("R ＝ "),frac("ρ ℓ","S"),t(" ＝ "),frac("ρ ℓ²","体積"))],
      [[a*b*k,"断面積を一定とした計算。"],[res,"抵抗率が同じでも抵抗は寸法により変わる。"],[y-res,"増加量と加工後の値は異なる。"],[2*y,"1本の金属線なので往復分を掛けない。"],[y+res,"加工前の抵抗を追加している。"],[k*(b-a)**2,"長さの増分を二乗するのではなく、長さの比を二乗する。"]])]);
});

// Rechecked with e-Gov law_data?asof=2026-04-01. No broader inference about
// other exam years, exception permits, individual installation advice or law changes.
// https://laws.e-gov.go.jp/law/407M50000400077/ (art.56)
// https://laws.e-gov.go.jp/law/409M50000400052/ (art.58)
recipe("law","法令","scope","免状の監督範囲の境界",2,r=>{
  const voltage=[6.6,11,22,33,44,50,66], power=[2500,3600,4800,4950,4999,5000,5100,6000],
    v1=r.pick(voltage.slice(0,5)),v2=r.pick(voltage.slice(0,5)),v3=r.pick(voltage.slice(4)),v4=r.pick(voltage),
    x=r.pick(power.slice(0,5)),y=r.pick(power.slice(5)),h=r.pick(power),
    sites=r.shuffle([["太陽電池発電所",v1,x],["蓄電所",v2,y],["需要設備",v3,null],["太陽電池発電所",v4,h]]),
    labels=["甲","乙","丙","丁"];
  const mask=sites.reduce((a,[,v,p],i)=>v<50 && (p===null || p<5000) ? a+(1<<i) : a,0);
  const show=n=>labels.filter((_,i)=>n & (1<<i)).join("・");
  const options=r.shuffle([1,2,4,8].map(k=>mask^k).filter(n=>n>0));
  if(options.length<4)options.push(mask===1?6:mask===2?5:3);
  const list=r.shuffle([mask,...options]).map(n=>[show(n),n===mask?"電圧と出力の両方を確認している。":
    labels.filter((_,i)=>(n^mask)&(1<<i)).map(l=>l+"の扱いが逆。").join("")]);
  const verify=z=>sites.every(([,v,p],i)=>z.includes(labels[i])===!(v>=50 || (p!==null && p>=5000)));
  return item(sites.flatMap(([,v,p])=>[v*10,p??0]),"電気事業法施行規則における第三種電気主任技術者免状の監督範囲を考える。表の各設備は互いに独立した事業用電気工作物で、電圧はそれぞれ最高の使用電圧である。第56条の表の四・六に該当する事項と特例は除く。",
    [part("工事、維持及び運用の保安の監督ができるものを過不足なく挙げた組合せはどれか。",list,verify,
      ["まず電圧が50 kV未満かを見る。次に発電所・蓄電所だけは出力も5000 kW未満でなければならない。",
       ...sites.map(([,v,p],i)=>labels[i]+"："+v+" kV。"+(v>=50?"電圧だけで範囲外。":p===null?"需要設備なので発電所等の出力の除外なし。範囲内。":p+" kW は"+(p>=5000?"5000 kW以上で範囲外。":"5000 kW未満で範囲内。"))),
       "境界の値そのものは含まない。残るのは "+show(mask)+"。"],[],legal.scope)],
    table(["設備","最高電圧 kV","出力 kW"],sites.map(([kind,v,p],i)=>[labels[i]+" "+kind,v,p??"―"])).replace('font-size="13"','font-size="11.5"'));
});
recipe("law","技術基準・解釈","insulation","低圧電路の絶縁抵抗",2,r=>{
  const cases=[[100,100,10],[200,100,10],[200,200,20],[220,220,20],[400,400,40],[440,440,40]],
    circuits=r.shuffle([r.pick(cases.slice(0,2)),r.pick(cases.slice(2,4)),r.pick(cases.slice(4))]),
    rows=circuits.map(([u,g,limit])=>[u,g,limit+r.pick([-3,-2,-1,0,1,2,3])]), labels=["甲","乙","丙"];
  const show=n=>[0,1,2].map(i=>(n & (1<<i))?"適合":"不適合").join(" ／ ");
  const mask=rows.reduce((a,[,,v],i)=>v>=circuits[i][2] ? a+(1<<i) : a,0);
  const list=r.shuffle([mask,mask^1,mask^2,mask^4,mask^7]).map(n=>[show(n),n===mask?"3回路とも下限以上かどうかを区別している。":
    labels.filter((_,i)=>(n^mask)&(1<<i)).join("・")+"の判定が反対。「以上」なのでちょうど下限なら適合する。"]);
  const verify=z=>rows.every(([u,g,x],i)=>{
    const min=u<=300?(g<=150?100:200):400;
    return (z.split(" ／ ")[i]==="適合")===(10*x>=min);
  });
  return item(rows.flat(),"電気使用場所で、開閉器ごとに区切った低圧電路の絶縁抵抗を測った。表の測定値は電線相互間及び電路と大地との間の最小値である。測定誤差を無視し、絶縁抵抗によって判定する。甲は（ア）、乙は（イ）、丙は（ウ）である。",
    [part("（ア）～（ウ）の判定をこの順に並べた正しい組合せはどれか。",list,verify,
      ["使用電圧が300 Vを超えれば0.40 MΩ。300 V以下のときだけ対地電圧を見て、150 V以下なら0.10 MΩ、それ以外は0.20 MΩ。",
       ...rows.map(([u,g,x],i)=>labels[i]+"："+u+" V、対地 "+g+" V。測定値 "+(x/100).toFixed(2)+" MΩ は下限 "+(circuits[i][2]/100).toFixed(2)+" MΩ "+(x>=circuits[i][2]?"以上。適合。":"未満。不適合。"))],
      [],legal.insulation)],table(["電路","使用 V","対地 V","測定 MΩ"],rows.map(([u,g,x],i)=>[labels[i],u,g,(x/100).toFixed(2)])));
});
recipe("law","電気施設管理","demand","最大需要電力と負荷曲線の面積",3,r=>{
  const cap=100*r.int(3,18),peak=r.int(6,9),off=r.int(1,4),hours=r.pick([6,8,12]),
    high=cap*peak/10,low=cap*off/10,energy=high*hours+low*(24-hours),base="電気施設管理。設備容量と需要電力はどちらも有効電力で比較。需要率の分母と日負荷率の分母は異なる。";
  const lowY=Math.round(116-79*low/high);
  return item([cap,peak,off,hours],"設備容量の合計が "+cap+" kW の工場で、ある1日の需要電力が図のように変わった。各区間では一定とし、設備容量は全て有効電力で表した値とする。",
    [ask(r,"この日の需要率 [%]",10*peak,z=>cap*z===100*Math.max(high,low),
      ["需要率は『設備を全て使うときの容量のうち、ピーク時に実際に使うのはどれだけか』を見る指標。",
       "図の高い方が最大需要電力 "+high+" kW。ここでは継続時間で平均しない。",
       high+" ÷ "+cap+" × 100 ＝ "+10*peak+" %。"],
      [m(t("需要率 ＝ "),frac("最大需要電力","設備容量"),t(" × 100"))],
      [[off*10,"これは小さい方の需要電力の割合。"],[100,"設備を全て同時に定格で使った場合。"],[(peak+off)*5,"二つの負荷の平均ではなく最大を使う。"],[100-peak*10,"これはピーク時の未使用分の割合。"],[(peak-off)*10,"需要の増加分を設備容量で割っている。"],[peak,"百分率にする倍率が不足。"]],base),
    ask(r,"この日の消費電力量 [kW·h]",energy,z=>z-24*low===hours*(high-low),
      ["負荷曲線の下の面積が電力量。高さは kW、幅が h なので、長方形ごとに掛けて足す。",
       "高い区間の長さは "+hours+" h、低い区間の合計は "+(24-hours)+" h。",
       high+" × "+hours+" ＋ "+low+" × "+(24-hours)+" ＝ "+energy+" kW·h。"],
      [m(t("W ＝ P高 t高 ＋ P低 t低"))],
      [[high*24,"終日ピークの値で計算している。"],[low*24,"ピーク時の増分が足りない。"],[high*hours,"低負荷時の電力量を忘れている。"],[low*(24-hours),"高負荷時の電力量を忘れている。"],[cap*24,"設備容量で終日運転した仮定。"],[hours*(high-low),"低負荷の基礎電力量を落としている。"]],base)],
    diagram("需要電力。0時から6時と"+(6+hours)+"時から24時は"+low+" kW、6時から"+(6+hours)+"時は"+high+" kW。",
      line("M51 16V116H273 M51 "+lowY+"H105V37H"+(105+9*hours)+"V"+lowY+"H267")+
      txt(30,16,"kW")+txt(26,42,high)+txt(26,lowY+5,low)+txt(51,134,"0")+txt(105,134,"6")+
      txt(105+9*hours,134,6+hours)+txt(267,134,"24時")+line("M51 37H58M105 116V112M"+(105+9*hours)+" 116v-4M267 116v-4"),144));
});


export function instantTopics(subject){
  return Object.hasOwn(subjects,subject) ? Object.keys(recipes[subject]) : [];
}
const dSlots = {
  theory:[[1,"静電気"],[3,"電磁気"],[7,"直流回路"],[8,"単相交流"],[14,"電気計測"],[15,"三相交流"]],
  power:[[2,"火力発電"],[13,"地中送電"],[17,"配電"]],
  law:[[2,"法令"],[9,"技術基準・解釈"],[11,"電気施設管理"]]
};
function next(subject,topic,number,r,avoid,points){
  const recipe=recipes[subject][topic];
  for (let t=0;t<40;t++){
    let built;
    try {built=recipe.build(r);}
    catch(e){
      if(e instanceof RangeError && e.message==="few distinct distractors")continue;
      throw e;
    }
    const {parameters,...body}=built;
    check(parameters.every(Number.isSafeInteger));
    const family="iv1-"+recipe.id, id=family+"-"+parameters.join("-");
    if(avoid.has(id))continue;
    const row={number:String(number),...body};
    const legalCase=subject==="law";
    points??=legalCase ? (row.parts.length===1?[6]:[6,7]) : row.parts.map(()=>5);
    check(points.length===row.parts.length);
    for(const [i,p] of row.parts.entries()){
      p.number=row.parts.length>1 ? ["(a)","(b)"][i] : "";
      p.points=points[i];
      if(legalCase){
        check(p.teaching.basis);
        p.teaching.referenceDay=day;
      }
    }
    requireDisplay(row,"original",{enforceDisplay:true});
    const meta={id,revision:1,family,origin:{kind:"original"},topic,secondary:[recipe.skill],
      demand:{skills:[recipe.skill],stages:recipe.stages,level:recipe.stages===1?"foundation":"standard"},
      legal:legalCase,day:legalCase?day:null};
    return {row,meta};
  }
  throw new RangeError("instant exhausted");
}
function balanced(rows,choices) {
  return (choices.length?choices:[null]).every(selected=>{
    const keys=rows.flatMap(({row},i)=>choices.includes(i) && i!==selected?[]:row.parts.map(p=>p.correct));
    return keys.every((v,i)=>!(v===keys[i-1] && v===keys[i-2])) &&
      [1,2,3,4,5].every(j=>keys.filter(x=>x===j).length < keys.length*.4);
  });
}

export function makeInstant({subject,mode,topic,seed,sourceRows,rules,avoid=new Set()}){
  check(Object.hasOwn(subjects,subject) && Number.isInteger(seed) && seed>=0 && seed<=0xffffffff &&
    ["D","F"].includes(mode) && avoid instanceof Set);
  if(rules)check(rules.profile.subject===subject &&
    (subject!=="law" || rules.profile.legal_reference_day===day),"profile");
  const r=rng(seed);
  if(mode==="F"){
    check(instantTopics(subject).includes(topic),"unsupported topic");
    const generated=next(subject,topic,1,r,avoid);
    const parts=generated.row.parts;
    return {subject,mode,seed,rows:[generated],label:subjects[subject]+" F · "+topic,
      note:"検算したレシピ変種1問。同じ解法を使う問題が再登場する場合があります。",
      choices:[],kind:"recipe",generated:1,listed:parts.length,seconds:parts.length===2?600:300,
      maximum:parts.reduce((s,p)=>s+p.points,0)};
  }
  check(topic===undefined && rules && Array.isArray(sourceRows) && sourceRows.length===rules.slots.length);
  const choices=[];
  sourceRows.forEach(({row,meta},i)=>{
    const slot=rules.slots[i];
    if(slot.group)choices.push(i);
    check(meta?.origin?.kind==="original" && typeof meta.id==="string" && meta.id.length>0 &&
      Number.isSafeInteger(meta.revision) && meta.revision>0 && row.number===slot.number && row.parts.length===slot.points.length &&
      row.parts.every((p,j)=>p.points===slot.points[j] && Number.isInteger(p.correct) && p.correct>=1 && p.correct<=5));
  });
  check(new Set(sourceRows.map(x=>x.meta.id)).size===sourceRows.length);
  const changed=dSlots[subject],generated=changed.length;
  for(const [n,topic] of changed)check(sourceRows[n-1].meta.topic===topic,"D blueprint mismatch");
  // Rebuild only recipe slots, never re-order an original or its alternatives.
  for(let t=0;t<24;t++){
    const rows=sourceRows.slice();
    for(const [n,topic] of changed)
      rows[n-1]=next(subject,topic,n,r,avoid,rules.slots[n-1].points);
    if(!balanced(rows,choices))continue;
    const {maximum,listed,seconds}=summary({rules,keys:rows.map(x=>x.meta.id),choices,shuffled:false});
    return {subject,mode,seed,rows,label:subjects[subject]+" D · 変種入り模試",
      note:"全"+rows.length+"大問のうち "+generated+"問は今回のレシピ生成、残り"+(rows.length-generated)+
        "問は既存のオリジナル。全問新作ではありません。",choices,kind:"hybrid",generated,listed,seconds,maximum};
  }
  throw new RangeError("position review");
}
