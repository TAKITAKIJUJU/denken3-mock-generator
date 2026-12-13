// Explicit entry for isolated use only. Do not include it in deploy.mjs.
import {handler} from "./worker.mjs";
import {multiPurpose} from "./completion-multi.mjs";
import {shardReader} from "./completion-shards.mjs";
import {matches} from "./completion-admission.mjs";
import {checkpointFrom,readAuthority,activeAdmissionSQL,admissionBindings} from "./completion-authority.mjs";
import * as jobs from "./completion-jobs.mjs";
import * as study from "./completion-study.mjs";

export function completionHandler(page,csp) {
  const isolated = handler(page,csp,{jobs,study,admission:{matches,readAuthority,checkpointFrom,activeAdmissionSQL,admissionBindings,multiPurpose,readShards:shardReader()}});
  // When the mode binding is missing/wrong the legacy worker remains unchanged;
  // the new generation/study routes cannot appear outside the isolated mode.
  return isolated;
}
