/** Synthetic only. Never use this illustrative fixture as an authoring source. */
export const schema="explanation-2way/v1";
const text=["白","赤","青","黄","緑"];
export function calc(wide=false){
  return {schema,kind:"calculation",
    fast:{look:"同じものを二つ合わせる。",steps:["一つ分の数を倍にする。"],shortcut:"数の単位は個。",conditions:"二つとも同じ数のとき。",pitfalls:"差ではなく合計。"},
    detailed:{intuition:"一つずつ隣に置くと、二組を数えることになる。",symbols:[{symbol:"N",meaning:"合計の個数"}],steps:[
      {text:"二組を足して全体を式にする。",math:"N = 1 + 1"},
      {text:"足し算で全体を確かめる。",math:"1 + 1 = 2"},
      ...(wide?[{text:"横幅だけを確認する表示試験。",math:"長い確認用の式 ".repeat(16)+"= 2"}]:[])
    ]}};
}
export function knowledge(select="false"){
  return {schema,kind:"knowledge",select,
    fast:{look:"問いにある札の色を探す。",steps:["札の色と選択肢の色を比べる。"],shortcut:"単位は使わない。",conditions:"色の名前は指示の通りに読む。",pitfalls:"選ぶのが正しいものか誤りかを先に見る。"},
    detailed:{intuition:"色の見本と書かれた名前を並べるつもりで照合する。",symbols:[],steps:[{text:"最初に札の色を確認し、それぞれの色名を照らし合わせる。"}]},
    choices:text.map((s,index)=>{
      const truth=(index===1)===(select==="true");
      return {index,correct:truth,reason:`${s}の札の条件を確認する。`,correction:truth?null:`${s}の札の条件を書き直す。`};
    })};
}
function part(id,b=false,k=false,wide=false){
  return {id,stem:(b?"共通条件を使う。\n":"")+"隔離表示用の条件を確認せよ。",status:"candidate",gates_passed:true,svg:"",
    answer_index:1,answer_id:"c1",points:5,steps:["旧表示ではここに単線の値が入る。"],
    distractor_reasons:{c0:"合成誤答",c2:"合成誤答",c3:"合成誤答",c4:"合成誤答"},
    choices:text.map((s,i)=>({id:"c"+i,text:k?s:String(i+1)+" 個"})),explanation2way:k?knowledge():calc(wide)};
}
const item=(n,b=false,k=false,wide=false)=>({id:"fixture-"+n,domain:"dc",kind:"fixture-"+n,number:n,section:b?"B":"A",
  shared_stem:b?"共通条件を使う。":"",source_type:k?"knowledge":"calculation",parts:b?[part(n+"a",true,k,wide),part(n+"b",true,k,wide)]:[part(n+"a",false,k,wide)]});
export const annual=()=>({explanationPolicy:schema,schema:"v25-theory-full-exam/1",mode:"annual_partial",term:"second",year:2025,source_slots:2,items:[item(1,false,false,true)],holds:[{number:2,reason:"synthetic fixture"}]});
export const original=()=>({explanationPolicy:schema,schema:"v25-theory-full-exam/1",mode:"original",duration_minutes:90,max_points:100,items:Array.from({length:17},(_,i)=>item(i+1,i>=14,i===0,i===1))});
export const practice=()=>({explanationPolicy:schema,schema:"v25-sector-set/1",presentation:"learner",subject:"power",mode:"practice",approval:"isolated_only",law_date:null,max_points:25,duration_minutes:10,
  items:Array.from({length:5},(_,i)=>({...item(i+1,false,false,true),domain:"transmission"}))});
