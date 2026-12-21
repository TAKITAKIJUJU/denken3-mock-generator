// Public, synthetic integration evidence; never a production release.
import {canonicalBytes,fingerprint} from "./contracts.mjs";
import {ownerNaturalV26Rules,v26Purpose} from "./owner-natural.mjs";

const fast={look:"出発点を決める",steps:["条件から候補を外す"],shortcut:"係数をそろえる",conditions:"基準がそろう場合",pitfalls:"対象を取り違えない"};
const calc={schema:"explanation-2way/v1",kind:"calculation",fast,
  detailed:{intuition:"二つの量を同じ単位で扱う",symbols:[{symbol:"x",meaning:"試験用の長さ"}],
    steps:[{text:"二つの因子を掛け合わせる",math:"x = a × b"},{text:"所与の測定値を代入する",math:"2 × 3 = 6"}]}};
const know={schema:"explanation-2way/v1",kind:"knowledge",fast,select:"true",
  detailed:{intuition:"比較対象を分けて考える",symbols:[],steps:[{text:"基準を一語ずつ照合する"}]},
  choices:["対象","時点","順序","条件","範囲"].map((word,index)=>({index,correct:index===0,
    reason:word+"に着目して定義と照合する",correction:index===0?null:word+"をテスト基準に合わせる"}))};
const svg='<svg xmlns="http://www.w3.org/2000/svg" width="160" height="80" viewBox="0 0 160 80"><path d="M10 65h140M10 65V10" stroke="#14243b"/><path d="m10 65 110-45" stroke="#375d97"/></svg>';
export async function makeV26Fixture({catalog,owner,counts={law:1},replace=[]}){
  const envelope={schema:v26Purpose,catalog,zipSha256:"e".repeat(64),releases:{}},objects=new Map(),docs=new Map();
  const put=async obj=>{
    const key=await fingerprint(obj);
    docs.set(key,obj);
    objects.set("cbt/v26-owner/v1/"+key,canonicalBytes(obj));
    return key;
  };
  for(const [subject,count] of Object.entries(counts)){
    const rules=ownerNaturalV26Rules(owner,subject),law=subject==="law";
    const base={purpose:v26Purpose,catalog,subject,rules:await fingerprint(rules),zipSha256:envelope.zipSha256};
    const forms=[];
    for(let form=1;form<=count;form++){
      const digests=[];
      for(const s of rules.slots){
        const knowledge=law&&s.section==="A",id=[subject,"v26",form,s.number].join("-");
        const topic=!law?"合成":!knowledge?"facility_management":Number(s.number)<9?"statutes":"technical_standards";
        const meta={id,family:id,topic,origin:{kind:"original"},legal:law,day:law?"2026-04-01":null,revision:1,secondary:[]};
        if(law)meta.evidence={kind:!knowledge?"principle":topic==="statutes"?"statute":"interpretation",publication:"合成資料",
          locator:"試験用の条項",version:"test-fixture",as_of:"2026-04-01",excerpt:"検証用の架空の根拠",
          scope:"ローカルテスト限定",reviewer:"test-fixture",status:"verified"};
        const row={stem:"合成設問"+s.number,figure:!knowledge&&s.number==="11"?svg:"",number:s.number,solution_figure:"",
          parts:s.points.map((points,j)=>({points,number:s.section==="A"?"":j?"(b)":"(a)",prompt:"合成条件を確認せよ。",
            correct:1,formula:"",columns:[],lines:["合成の途中式を確認する。"],
            rationales:["合成正答","合成理由A","合成理由B","合成理由C","合成理由D"],
            explanation2way:structuredClone(knowledge?know:calc),
            choices:["Alpha","Bravo","Charlie","Delta","Echo"].map((value,k)=>({id:"c"+(k+1),
              text:knowledge?"記述："+value:String(6+k*7)+" m",math:"",cells:[]}))}))};
        digests.push(await put({row,meta}));
      }
      forms.push({id:subject+"-v26-form-"+form,digests});
    }
    const until=Math.floor(Date.now()/1000)+3600;
    const manifest=await put({...base,forms});
    const change=replace.includes(subject)?{replacesRoute1:true}:{};
    const admission=await put({...base,manifest,until,scope:"owner-personal-only",independentEditorialApproval:false,...change});
    envelope.releases[subject]={manifest,admission,until,forms:count,...change};
  }
  return {envelope,objects,docs,put,load:async key=>structuredClone(docs.get(key))};
}
