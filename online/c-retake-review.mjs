// Offline editorial aid only. This does not admit or rank sets for CBT.
import {summary, validCIndex, validCPacket} from "./contracts.mjs";

const totals = rows => ({
  majors: rows.length,
  fields: rows.reduce((n, x) => n + x.points.length, 0),
  points: rows.reduce((n, x) => n + x.points.reduce((a, p) => a + p, 0), 0),
});
const range = (routes, key, op) => Object.fromEntries(
  ["majors", "fields", "points"].map(k => [k, op(...routes.map(r => r[key][k]))]));

export async function compareCScoredPaths(index, trustedBase, baseline, candidate) {
  if (index?.schema !== "c-index-v2" || !validCIndex(index, trustedBase))
    throw new Error("C review: invalid index");
  const a = index.editions.find(e => e.key === baseline?.packageSha);
  const b = index.editions.find(e => e.key === candidate?.packageSha);
  if (!a?.set_id || !b?.set_id || a.set_id === b.set_id || a.sitting !== b.sitting)
    throw new Error("C review: select two different v2 sets of the same sitting");
  if (!await validCPacket(baseline, a) || !await validCPacket(candidate, b))
    throw new Error("C review: packet does not match the index");
  const {rules, choices} = candidate;
  summary({rules, choices, keys: b.units.map(u => u.family), shuffled: false});
  const rows = rules.slots.map((slot, i) => {
    const prior = a.units[i], next = b.units[i];
    return {number: slot.number, points: slot.points, optional: slot.group === "B",
      changed: prior.variant !== next.variant, sameShape: prior.shape === next.shape,
      declaredChange: next.change};
  });
  const routes = (choices.length ? choices.map(i => rows[i].number) : [null]).map(option => {
    const scored = rows.filter(r => !r.optional || r.number === option);
    const changed = scored.filter(r => r.changed);
    const changedByDeclaredSourceClass = Object.fromEntries(
      [...new Set(changed.map(r => r.declaredChange))].sort()
        .map(k => [k, totals(changed.filter(r => r.declaredChange === k))]));
    return {option, totals: totals(scored), changedSlotExposure: totals(changed),
      sameMaskedShapeExposure: totals(changed.filter(r => r.sameShape)), changedByDeclaredSourceClass};
  });
  return {routes, minChangedSlotExposure: range(routes, "changedSlotExposure", Math.min),
    maxChangedSlotExposure: range(routes, "changedSlotExposure", Math.max),
    hasUnchangedScoredPath: routes.some(r => r.changedSlotExposure.majors === 0)};
}

if (typeof process !== "undefined" && process.argv[1]) {
  const {pathToFileURL} = await import("node:url");
  if (import.meta.url === pathToFileURL(process.argv[1]).href) {
    const args = process.argv.slice(2);
    if (args.length !== 4) {
      console.error("Usage: node c-retake-review.mjs INDEX TRUSTED_BASE_SHA BASELINE_PACKET CANDIDATE_PACKET");
      process.exitCode = 2;
    } else {
      try {
        const [indexPath, base, priorPath, nextPath] = args;
        const {readFile} = await import("node:fs/promises");
        const [index, prior, next] = await Promise.all(
          [indexPath, priorPath, nextPath].map(async p => JSON.parse(await readFile(p, "utf8"))));
        console.log(JSON.stringify(await compareCScoredPaths(index, base, prior, next), null, 2));
      } catch {
        // Keep filenames and malformed input (which can contain answers) out of logs.
        console.error("C review: invalid or incompatible input");
        process.exitCode = 1;
      }
    }
  }
}
