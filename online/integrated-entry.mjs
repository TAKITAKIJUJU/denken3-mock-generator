// Opt-in owner worker source only. The legacy production build does not load it.
// Neither page choice nor protocol negotiation conveys a grant to materials.
import {guestHandler} from "./guest-entry.mjs";
import {hasPrivateSession,personalHandler} from "./personal-entry.mjs";
import {unifiedHandler} from "./unified-entry.mjs";

export function integratedHandler({page,csp,ownerPage,ownerCsp,release}) {
  if(!release||typeof release.matchStarted!=="function")throw RangeError("archive compatibility is required");
  const owner=personalHandler(ownerPage,ownerCsp,{retireSource:false,retireAuthored:true,release,
    formalModes:true,integratedOwner:true});
  const delegate=guestHandler(page,csp,{retireSource:false,retireAuthored:false,release,ownerDelegate:owner});
  return unifiedHandler(delegate,hasPrivateSession,{formalModes:true,ownerFormalOnly:true});
}
