// Artificial material for isolated tests only; no owner input or real solutions.
import {createHash} from "node:crypto";
const enc=new TextEncoder(), hash=bytes=>createHash("sha256").update(bytes).digest("hex");
export function makeTrackAFixture(changeSource=()=>{},changeEnvelope=()=>{}){
  const entries=Array.from({length:105},(_,n)=>{
    const subject=n<79?"theory":"power", id="A:"+subject+"_demo:case"+n, index=n%5;
    return {id,subject,source:{kind:"calculation",stem:"合成例 "+n,choices:["一","二","三","四","五"],answer_index:index,
      reference_result:"合成",reported_unit:null},
      explanation:{tab_a_beginner:{why_this_rule:"合成の前提",steps:["合成の段階一","合成の段階二"],unit_and_sign_pitfalls:["仮の注意"]},
        tab_b_exam:{first_look:"合成の着眼",fast_steps:["合成の方法"],verification:"合成の照合",
          choice_explanations:Array.from({length:5},(_,i)=>({index:i,is_correct:i===index,reason:"合成の根拠"+i,correction:i===index?null:"合成の補足"+i}))},
        related_formulas:["合成の式"]},
      audit:{archive_sha256:"a".repeat(64),input_sha256:hash(enc.encode(id)),batch:1,gate:"PASSED",legacy_status:"DRAFT_REVIEW_REQUIRED",
        preview_selection:"CANDIDATE_PREVIEW",source_approved:false,review:{review_id:"fixture-"+n,scores:{},winner:"test"},
        source_caveats:n>=103?{fixture:true}:{}}};
  });
  const source={schema:"denken3-owner-track-a/v1",entries};changeSource(source);
  const raw=enc.encode(JSON.stringify(source)), sourceSha256=hash(raw);
  const envelope={schema:"denken3-owner-track-a-release/v1",scope:"owner-personal-only",sourceSha256,count:105,
    subjects:{theory:79,power:26},excludedIds:entries.slice(103).map(e=>e.id),enabledCount:103,approval:true};changeEnvelope(envelope);
  const envBytes=enc.encode(JSON.stringify(envelope)),pin=hash(envBytes);
  const files=new Map([[pin,envBytes],[sourceSha256,raw]].map(([k,v])=>["cbt/track-a-owner/v1/"+k,v]));
  const reads=[];const bank={async get(k){reads.push(k);const bytes=files.get(k);
    return bytes?{size:bytes.length,arrayBuffer:async()=>bytes.slice().buffer}:null;}};
  return {pin,files,bank,reads,source,envelope};
}
