// Miniflare test graph only. Both dependencies below are virtual (do not exist
// on disk). Production therefore cannot load this reader or opt into it with an env var.
export * from "./native-empirical-runtime.mjs";
import {empiricalSummary as nativeSummary} from "./native-empirical-runtime.mjs";
// No historical bounds or psychometric diagnostics were certified for this
// rehearsal. Do not display the production "observed cohort" panel for it.
export function empiricalSummary(record,selected){
  return record.localRehearsal===true?null:nativeSummary(record,selected);
}
import {cfg} from "./v25-local-fixture-config.mjs";
import {fingerprint} from "./contracts.mjs";
export function originalMockReleases(c,p,b){
  if(c?.personal?.purpose!=="denken3-owner-only-v1"||p!==cfg.pin||b!==cfg.binding||Date.now()/1000>=cfg.until)return {};
  return {[cfg.subject]:{catalog:p,manifest:cfg.manifest,admission:cfg.admission,until:cfg.until}};
}
export async function buildEmpirical({bucket,release,subject,rules,originalMock,seed,label}){
  const ok=x=>{if(!x)throw Error("local fixture HOLD");};
  ok(originalMock===true&&subject===cfg.subject&&release.catalog===cfg.pin&&release.manifest===cfg.manifest&&
     release.admission===cfg.admission&&Date.now()/1000<cfg.until&&await fingerprint(rules)===cfg.rulesHash);
  const item=async k=>{
    const blob=await bucket.get("cbt/v1/"+k);ok(blob&&blob.size>0&&blob.size<2000000);
    const x=JSON.parse(await blob.text());ok(await fingerprint(x)===k);return x;
  };
  const gate=await item(cfg.admission),m=await item(cfg.manifest);
  ok(gate.scope==="local-rehearsal-never-authorized"&&gate.productionEligible===false&&gate.manifest===cfg.manifest&&
    m.scope===gate.scope&&m.rules===cfg.rulesHash&&m.subject===subject&&m.digests.length===rules.slots.length);
  const rows=[];for(const k of m.digests)rows.push(await item(k));
  return {kind:"empirical",seed,rows,generated:0,choices:cfg.choices,maximum:cfg.facts.maximum,seconds:cfg.facts.seconds,
    label:label+"・完全オリジナル模試（隔離検証）",note:"未承認の候補を隔離環境で試験中。教材登録・本番の難易度認定はありません。",
    empirical:{originalMock:true,manifest:cfg.manifest,admission:cfg.admission,items:m.digests,ancestors:rows.map(()=>null),
      localRehearsal:true}};
}
