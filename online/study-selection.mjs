// Offline owner bank only. Preserve the mass of each pedagogically equal
// stratum; never rewrite or shuffle a reviewed choice, key or rationale.
// The caller must filter revoked, ineligible or unverified packets first.
export function studyWeights(bank) {
  const weights=bank.map(()=>64),groups=new Map();
  for (const [i,{approval:a,draft:d}] of bank.entries()) {
    if (!["line","ac"].includes(a.family)) continue;
    const parts=d.row.parts,position=parts[0]?.correct;
    if (parts.length!==1||!Number.isInteger(position)||position<1||position>5)
      throw new RangeError("invalid single-item study candidate");
    const label=JSON.stringify([a.family,d.subject,d.topic,d.skill,d.occurrence,
      d.change,a.difficulty,parts[0].points]);
    if (!groups.has(label)) groups.set(label,[]);
    groups.get(label).push({i,position});
  }
  for (const group of groups.values()) {
    const counts=[0,0,0,0,0,0];
    for (const {position} of group) counts[position]++;
    // Inverse square root with one pseudo-count; cap relative preference at
    // 2:1 even if only one candidate appears at a rare position.
    const peak=Math.max(...counts);
    const raw=group.map(({position})=>Math.min(2,Math.sqrt((1+peak)/(1+counts[position]))));
    const mass=64*group.length,total=raw.reduce((a,b)=>a+b,0);
    let left=mass;
    const residuals=group.map(({i},k)=>{
      const exact=mass*raw[k]/total;
      weights[i]=Math.floor(exact);
      left-=weights[i];
      return {i,rest:exact-weights[i]};
    });
    residuals.sort((a,b)=>b.rest-a.rest||a.i-b.i);
    for (let k=0;k<left;k++) weights[residuals[k].i]++;
  }
  return weights;
}
