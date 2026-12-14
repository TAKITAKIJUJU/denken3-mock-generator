// Operator import only. Bind the two input hashes before calling this helper.
// No MathML, legal basis or marked rationale is part of the timed projection.
export function draftPart(part,sub,proof,teaching) {
  const validText=v=>typeof v==="string" && v.trim().length>0;
  const steps=typeof proof?.steps==="string" ? proof.steps.split(/\r?\n/).filter(x=>x.trim()) : proof?.steps;
  if(!Array.isArray(steps) || !steps.length || !steps.every(validText) ||
     !["","a","b"].includes(sub) || part.id!==(sub || "main") ||
     !Array.isArray(proof.math) || !Array.isArray(teaching?.mathml) ||
     teaching.mathml.length!==proof.math.length || !teaching.mathml.every(validText) ||
     teaching.basis!==(proof.basis??"") || typeof teaching.basis!=="string" ||
     typeof teaching.referenceDay!=="string" ||
     (teaching.referenceDay && (!validText(teaching.basis) || !/^\d{4}-\d{2}-\d{2}$/.test(teaching.referenceDay))) ||
     teaching.afterIdea!==Boolean(proof.idea))
    throw new RangeError("private teaching projection unavailable");
  return {number:sub?"("+sub+")":"",prompt:part.prompt,columns:[],
    choices:part.options.map((text,x)=>({id:"c"+(x+1),text,cells:[],math:""})),points:part.points,
    correct:proof.choice,lines:[...(proof.idea?[proof.idea]:[]),...steps],
    rationales:proof.rationale,formula:"",
    teaching:{mathml:teaching.mathml,basis:teaching.basis,
      referenceDay:teaching.referenceDay,afterIdea:teaching.afterIdea}};
}
