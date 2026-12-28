import {recreatedVectorFigureReader} from "./recreated-vector-supplement.mjs";
import {officialFigureReader} from "./official-figure-supplement.mjs";
import {pastExplanationReader} from "./past-explanations.mjs";
import {presentPast} from "./past-presentation.mjs";
import {ownerPapers,planPaper,readPaper,presentPaper,pastSourceMetadata} from "./owner-past.mjs";
// An additional allow-list, never a substitute for the catalog's authorization.
// The immutable catalog digest pins the course positions as well as the members.
export function publication(records = [], clock = () => new Date(), resumeOnly = [], presentationPin = null, explanationPin = null, officialFigurePin = null, recreatedVectorPin = null) {
  const recreatedVectors=recreatedVectorFigureReader(recreatedVectorPin,presentationPin);
  const figures=officialFigureReader(officialFigurePin,presentationPin);
  const explanations=pastExplanationReader(explanationPin);
  const modes={past:"A",annual:"C",original:"D",topic:"E"};
  const same = (a,b) => JSON.stringify(a) === JSON.stringify(b);
  function offers(pin,catalog,auth) {
    const day = new Date(+clock()+9*3600000).toISOString().slice(0,10);
    return records.filter(r=>{
      if(r.archive)return auth?.papers?.get(r.archive)===r;
      if(r.catalog!==pin || r.status!=="approved" || r.hold!==false) return false;
      const c=catalog.courses[r.index], p=c?.rules?.profile;
      if(!p || r.subject!==p.subject || !same(c.keys,r.keys) ||
         c.mode!==modes[r.kind]) return false;
      if(r.kind==="past" && (r.year!==c.rules.year || (r.term && r.term!==c.rules.term))) return false;
      if(r.subject==="law" && !(r.unverified_law===true && r.current===false) && !(r.referenceDay===p.legal_reference_day && r.referenceDay<=day && day<=r.validThrough && r.current===true)) return false;
      if(r.kind==="topic") return Boolean(r.topic);
      const law=p.subject==="law", theory=p.subject==="theory";
      return p.minutes===(law?65:90) && p.maximum===100 &&
        p.a.length===(law?10:14) && p.a.every(n=>n===(law?6:5)) &&
        p.required_b.length===(theory?2:3) && p.optional_b.length===(theory?2:0) &&
        [...p.required_b,...p.optional_b].every(pair=>pair.length===2 && (law || pair[0]+pair[1]===10)) &&
        p.required_b.flat().reduce((a,b)=>a+b,0)===(law?40:theory?20:30) &&
        same(c.choices,theory?[16,17]:[]);
    });
  }
  function match(plan,allowed) {
    if(plan.generated || plan.assembly) return;
    if(plan.archive)return allowed.find(r=>r.archive===plan.archive && r.catalog===plan.catalog);
    return allowed.find(r=>!r.archive && r.catalog===plan.catalog && same(r.keys,plan.keys) &&
      plan.edition?.mode===modes[r.kind]);
  }
  function matchStarted(plan,allowed,auth) {
    if(!plan.archive) return match(plan,allowed);
    if(!auth?.ok || auth.mode!=="owner-personal" ||
       plan.authorization!==auth.mode || plan.generated || plan.assembly) return;
    const record=auth.papers?.get(plan.archive);
    if(record?.catalog===plan.catalog) return record;
  }
  function title(plan,allowed,auth) {
    const subject={theory:"理論",power:"電力",law:"法規"}[plan.edition?.rules?.profile?.subject];
    const record=matchStarted(plan,allowed,auth);
    if(record?.scoringRetired===true)return record.title+"（採点訂正前）";
    return record?.title ?? (subject ? subject+" · " : "")+"過去の受験";
  }
  function enrich({keys},record) {
    if(Object.keys(keys).length!==Object.keys(record.slots).length) throw new RangeError("coverage");
    for(const [slot,key] of Object.entries(keys)){
      const item=record.slots[slot];
      if(item?.fallback==="official"){
        if(record.kind!=="past" || record.subject==="law" || item.correct!==key.correct ||
           !key.lines?.length) throw new RangeError("official fallback");
        continue;
      }
      if(!item || item.correct!==key.correct || !!item.formula!==!!key.formula ||
          !same(item.rationales,key.rationales)) throw new RangeError("review mismatch");
      if(record.kind!=="past") key.tabs=item.tabs;
      if(record.subject==="law") key.legal={basis:item.basis||"現行法令未確認（改正注意）",day:record.referenceDay||"未確認",...(record.unverified_law?{unverified:true}:{})};
    }
  }
  // CP38: match the frozen edition, not merely its display title or current year.
  function dashboardRecord(plan){
    if(plan.generated || plan.assembly || plan.ownerNatural || plan.ownerPractice || plan.edition?.mode!=="A")return null;
    return [...records,...resumeOnly].find(r=>r.kind==="past"&&r.catalog===plan.catalog&&
      (plan.archive?r.archive===plan.archive:!r.archive&&same(r.keys,plan.keys)))??null;
  }
  return {offers,match,matchStarted,title,enrich,readPaper,presentPaper,dashboardRecord,
    ...(explanations?{
      pastExplanationSlots:(env,plan,auth,view,keys,selected)=>explanations.slots(env.BANK,match(plan,records),plan,auth,view,keys,selected),
      pastExplanation:(env,plan,auth,view,keys,selected,slot)=>explanations.get(env.BANK,match(plan,records),plan,auth,view,keys,selected,slot)
    }:{}),
    presentPast:async(env,record,plan,rows)=>{
      const out=await presentPast(env.BANK,presentationPin,record,plan,rows);
      if (record?.nativePresentationRequired===true) {
        const n=record.nativePresentationCount;
        const nativePic=s=>!s || (typeof s==="string"&&s.startsWith("<svg ")&&s.endsWith("</svg>"));
        if (!Number.isSafeInteger(n) || n<0 || n>rows.length || out.length!==rows.length ||
            out.filter((q,i)=>q!==rows[i]).length!==n ||
            out.some(q=>!nativePic(q.figure) || q.parts.some(p=>p.choices.some(c=>
              /原図の[（(]\s*[1-5１-５]\s*[)）]/u.test(c.text) ||
              /(?:data:image|https?:\/\/[^"']+\.pdf#page=)/i.test(c.math||"")))))
          throw new RangeError("native presentation unavailable");
      }
      const afterOfficial=figures&&out!==rows&&records.includes(record)?await figures(env.BANK,record,plan,rows,out):out;
      const display=recreatedVectors&&out!==rows&&records.includes(record)?await recreatedVectors(env.BANK,record,plan,rows,afterOfficial):afterOfficial;
      return out===rows?rows:display.map((q,i)=>q===rows[i]?q:{...q,...pastSourceMetadata(rows[i].stem,record)});
    },presentationPin,offlineDisplayPin:[presentationPin,explanationPin,officialFigurePin,recreatedVectorPin].join(":"),planPaper,registry:(pin,auth)=>ownerPapers([...resumeOnly,...records],pin,auth)};
}
