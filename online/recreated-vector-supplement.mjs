// Isolated owner-only delivery reader for RECREATED_VECTOR diagrams.
// Kept separate from official-figure-supplement.mjs (CP49 lossless WebP crops)
// and past-explanations.mjs (CP40/CP43) to avoid schema conflation and merge
// conflicts. Never masquerades a recreated vector diagram as an official PDF
// raster crop. Fail-closed to existing figures on any mismatch or error.
const prefix = "cbt/private-recreated-vector-figures/v1/";
const previousPrefix = "cbt/private-past-presentation/v1/";
const utf8 = new TextEncoder();
const svgNS = "http://www.w3.org/2000/svg";

const hex = s => typeof s === "string" && /^[a-f0-9]{64}$/.test(s);
const obj = o => o !== null && typeof o === "object" && !Array.isArray(o);
const exact = (o, keys) => obj(o) && Object.keys(o).length === keys.length && keys.every(k => Object.hasOwn(o, k));
const equal = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const within = (v, min, max) => Number.isSafeInteger(v) && min <= v && v <= max;
const list = (a, n) => Array.isArray(a) && a.length > 0 && a.length <= n;
const guard = ok => { if (!ok) throw new RangeError("recreated vector figures unavailable"); };
const digest = async bytes =>
  Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)), x => x.toString(16).padStart(2, "0")).join("");

const str = (s, n) =>
  typeof s === "string" && s.length <= n && !/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/u.test(s);
const escaped = s => s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
const numRE = /^-?(?:0|[1-9][0-9]{0,3})(?:\.[0-9]{1,5})?$/;
const num = s => str(s, 16) && numRE.test(s) && Math.abs(Number(s)) <= 4096;
const coords = s => str(s, 1536) && s.length > 0 ? s.trim().split(/[ ,]+/) : [];
const color = s =>
  ["none", "black", "white", "gray", "grey", "red", "blue", "green", "orange", "purple", "brown", "navy", "currentColor"].includes(s) ||
  /^#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?$/.test(s);

const geometry = {
  svg: ["viewBox"],
  g: [],
  title: [],
  line: ["x1", "y1", "x2", "y2"],
  rect: ["x", "y", "width", "height", "rx", "ry"],
  circle: ["cx", "cy", "r"],
  ellipse: ["cx", "cy", "rx", "ry"],
  polyline: ["points"],
  polygon: ["points"],
  path: ["d"],
  text: ["x", "y", "font-size", "text-anchor"],
};
const paint = ["stroke", "fill", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-dasharray"];

function safeAttribute(k, v) {
  if (!str(v, 1536) || !v.length) return false;
  if (k === "viewBox") { const a = coords(v); return a.length === 4 && a.every(num) && +a[2] > 0 && +a[3] > 0; }
  if (k === "points") { const a = coords(v); return a.length >= 4 && a.length <= 160 && a.length % 2 === 0 && a.every(num); }
  if (k === "d") return v.length <= 1024 && /^[Mm][MmLlHhVvCcSsQqTtAaZz0-9., +\-]*$/.test(v);
  if (k === "stroke" || k === "fill") return color(v);
  if (k === "stroke-dasharray") { const a = coords(v); return a.length >= 1 && a.length <= 8 && a.every(s => num(s) && +s >= 0); }
  if (k === "stroke-linecap") return ["butt", "round", "square"].includes(v);
  if (k === "stroke-linejoin") return ["bevel", "round", "miter"].includes(v);
  if (k === "text-anchor") return ["start", "middle", "end"].includes(v);
  return num(v) && (!["width", "height", "r", "rx", "ry", "stroke-width", "font-size"].includes(k) || +v >= 0);
}

export function compileStrictSvgTree(root) {
  let nodes = 0;
  function walk(n, depth) {
    guard(++nodes <= 512 && depth <= 12 && exact(n, ["tag", "attrs", "children"]) && obj(n.attrs) && Array.isArray(n.children) && n.children.length <= 360);
    const tag = n.tag;
    guard(typeof tag === "string" && Object.hasOwn(geometry, tag) && (tag === "svg") === (depth === 0));
    if (!depth) guard(Object.hasOwn(n.attrs, "viewBox") && n.children.length > 0);
    let at = "";
    for (const [k, v] of Object.entries(n.attrs)) {
      guard((geometry[tag].includes(k) || (tag !== "title" && paint.includes(k))) && safeAttribute(k, v));
      at += " " + k + '="' + escaped(v) + '"';
    }
    let body = "";
    if (tag === "text" || tag === "title") {
      guard(n.children.length === 1 && str(n.children[0], 256) && n.children[0].trim());
      body = escaped(n.children[0]);
    } else if (tag === "svg" || tag === "g") {
      body = n.children.map(ch => walk(ch, depth + 1)).join("");
    } else {
      guard(!n.children.length);
    }
    return "<" + tag + (depth === 0 ? ' xmlns="' + svgNS + '"' : "") + at + ">" + body + "</" + tag + ">";
  }
  const markup = walk(root, 0);
  guard(markup.length <= 49152 && utf8.encode(markup).byteLength <= 49152);
  return markup;
}

function identity(v) {
  guard(hex(v?.catalog));
  if (exact(v, ["catalog", "archive"]) && hex(v.archive)) return v.catalog + ":a:" + v.archive;
  guard(exact(v, ["catalog", "members"]) && list(v.members, 40) && v.members.every(hex) && new Set(v.members).size === v.members.length);
  return v.catalog + ":m:" + v.members.join(".");
}

async function readJson(bank, base, pin, limit) {
  guard(hex(pin));
  const b = await bank.get(base + pin);
  guard(b && within(b.size, 1, limit));
  const raw = await b.arrayBuffer();
  guard(raw.byteLength === b.size && await digest(raw) === pin);
  return JSON.parse(new TextDecoder("utf-8", {fatal: true}).decode(raw));
}

function uniqueMap(items, convert) {
  const out = new Map();
  for (const item of items) {
    const [k, v] = convert(item);
    guard(!out.has(k));
    out.set(k, v);
  }
  return out;
}

async function loadPins(bank, pin, previous) {
  const index = await readJson(bank, prefix, pin, 192 * 1024);
  guard(
    exact(index, ["schema", "provenance", "presentationPin", "papers"]) &&
    index.schema === "recreated-vector-figure-index/v1" &&
    index.provenance === "RECREATED_VECTOR" &&
    index.presentationPin === previous &&
    list(index.papers, 256)
  );
  const old = await readJson(bank, previousPrefix, previous, 192 * 1024);
  guard(exact(old, ["schema", "papers"]) && old.schema === "past-presentation-index/v1" && list(old.papers, 256));
  const native = uniqueMap(old.papers, p => {
    guard(exact(p, ["identity", "sha256"]) && hex(p.sha256));
    return [identity(p.identity), p.sha256];
  });
  return uniqueMap(index.papers, p => {
    guard(exact(p, ["identity", "sourcePaperSha256", "sha256"]) && hex(p.sourcePaperSha256) && hex(p.sha256));
    const id = identity(p.identity);
    guard(native.get(id) === p.sourcePaperSha256);
    return [id, p];
  });
}

const assetKeys = [
  "status", "provenance", "number", "part", "choice",
  "previousSha256", "meaningSha256", "renderedSvgSha256",
  "sourceRefs", "svgTree",
];
const sourceRefKeys = ["kind", "sha256", "page"];
const allowedRefKinds = new Set(["official_pdf", "historical_mirror", "secondary_book"]);

function validSourceRefs(refs) {
  if (!list(refs, 8)) return false;
  let hasPrimary = false;
  for (const r of refs) {
    if (!exact(r, sourceRefKeys) || !allowedRefKinds.has(r.kind) || !hex(r.sha256) || !within(r.page, 1, 2000)) return false;
    if (r.kind === "official_pdf" || r.kind === "historical_mirror") hasPrimary = true;
  }
  return hasPrimary;
}

async function renderRecreated(a, existingSvg) {
  // Never replace an already-replaced CP49 WebP crop (data:image/webp) or non-SVG.
  guard(typeof existingSvg === "string" && existingSvg.startsWith("<svg ") && existingSvg.endsWith("</svg>"));
  guard(exact(a, assetKeys) && a.status === "approved" && a.provenance === "RECREATED_VECTOR");
  guard(hex(a.previousSha256) && hex(a.meaningSha256) && hex(a.renderedSvgSha256) && validSourceRefs(a.sourceRefs));
  guard(await digest(utf8.encode(existingSvg)) === a.previousSha256);
  const svg = compileStrictSvgTree(a.svgTree);
  guard(await digest(utf8.encode(svg)) === a.renderedSvgSha256);
  return svg;
}

function planId(record, plan, original, out) {
  guard(
    record?.kind === "past" && record.nativePresentationRequired === true && record.hold !== true &&
    (record.archive ? (!record.status || record.status === "approved") : record.status === "approved") &&
    plan?.authorization === "owner-personal" && plan.edition?.mode === "A" &&
    !plan.generated && !plan.assembly && !plan.ownerNatural && !plan.ownerPractice &&
    plan.catalog === record.catalog && Array.isArray(original) && Array.isArray(out) && out !== original &&
    out.length === original.length && out.length === plan.entries?.length && list(out, 40)
  );
  if (record.archive) {
    guard(plan.archive === record.archive && equal(record.numbers, plan.entries.map(e => e.binding.slot)));
    return identity({catalog: record.catalog, archive: record.archive});
  }
  guard(!plan.archive && equal(record.keys, plan.keys) && equal(plan.edition.keys, plan.keys) && plan.objects?.length === out.length);
  return identity({catalog: record.catalog, members: record.keys});
}

async function replaceVectors(pack, currentRows, original, plan) {
  const groups = new Map();
  for (const a of pack.assets) {
    guard(typeof a?.number === "string" && /^[1-9][0-9]?$/.test(a.number));
    const g = groups.get(a.number) ?? [];
    g.push(a);
    groups.set(a.number, g);
  }
  const changed = currentRows.slice();
  for (const [i, q] of currentRows.entries()) {
    const group = groups.get(q.number), entry = plan.entries[i];
    if (!group || q === original[i] || entry?.binding?.slot !== q.number || currentRows.some((r, j) => j !== i && r.number === q.number)) continue;
    const stems = group.filter(a => a.part === 0 && a.choice === 0);
    if (stems.length === 1) {
      try { changed[i] = {...q, figure: await renderRecreated(stems[0], q.figure)}; } catch {}
    }
    const candidates = group.filter(a => !(a.part === 0 && a.choice === 0));
    if (!candidates.length) continue;
    try {
      const bySlot = uniqueMap(candidates, a => {
        guard(within(a.part, 1, q.parts.length) && within(a.choice, 1, 5));
        return [a.part + "." + a.choice, a];
      });
      let matched = 0;
      const parts = [];
      for (const [j, p] of q.parts.entries()) {
        guard(Array.isArray(p.choices) && p.choices.length === 5 && Array.isArray(entry.order?.[j]) && entry.order[j].length === 5);
        const choices = [];
        for (const [k, c] of p.choices.entries()) {
          const a = bySlot.get((j + 1) + "." + (k + 1));
          if (!c.math) { guard(!a); choices.push(c); continue; }
          // Atomic choice-group replacement: every choice diagram in the question must verify.
          guard(a);
          const math = await renderRecreated(a, c.math);
          matched++;
          choices.push({...c, math});
        }
        parts.push(choices.some((c, k) => c !== p.choices[k]) ? {...p, choices} : p);
      }
      guard(matched === candidates.length);
      changed[i] = {...changed[i], parts};
    } catch {} // Fail closed: retain ALL existing choice figures for this question.
  }
  return changed.some((q, i) => q !== currentRows[i]) ? changed : currentRows;
}

// Statically wired by publication() after officialFigureReader(), never request-selectable.
export function recreatedVectorFigureReader(pin, previous) {
  if (!hex(pin) || !hex(previous)) return null;
  const memo = new WeakMap();
  return async (bank, record, plan, original, out) => {
    try {
      const id = planId(record, plan, original, out);
      let all = memo.get(bank);
      if (!all) { all = await loadPins(bank, pin, previous); memo.set(bank, all); }
      const ref = all.get(id);
      if (!ref) return out;
      const p = await readJson(bank, prefix, ref.sha256, 8 * 1024 * 1024);
      guard(
        exact(p, ["schema", "provenance", "presentationPin", "identity", "sourcePaperSha256", "assets"]) &&
        p.schema === "recreated-vector-figure-paper/v1" &&
        p.provenance === "RECREATED_VECTOR" &&
        p.presentationPin === previous &&
        identity(p.identity) === id &&
        p.sourcePaperSha256 === ref.sourcePaperSha256 &&
        list(p.assets, 256)
      );
      return await replaceVectors(p, out, original, plan);
    } catch { return out; }
  };
}
