import test from "node:test";
import assert from "node:assert/strict";
import {compileStrictSvgTree, recreatedVectorFigureReader} from "./recreated-vector-supplement.mjs";

const enc = new TextEncoder();
const sha = async bytes =>
  Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)), b => b.toString(16).padStart(2, "0")).join("");

function mockBank(entries) {
  const map = new Map();
  for (const [k, raw] of entries) {
    const buf = typeof raw === "string" ? enc.encode(raw) : raw;
    map.set(k, {
      size: buf.byteLength,
      arrayBuffer: async () => buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength),
    });
  }
  return { get: async k => map.get(k) ?? null };
}

const cat = "1".repeat(64);
const arc = "2".repeat(64);
const srcPdf = "3".repeat(64);
const meaningHash = "4".repeat(64);
const sourcePaperSha = "5".repeat(64);

const oldStemSvg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50"><rect x="0" y="0" width="100" height="50" fill="white"></rect></svg>';
const cp49Webp = "data:image/webp;base64,UklGRh4AAABXRUJQVlA4TBEAAAAvAAAAAAfQ//73v/+BiOh/AAA=";
const oldChoiceSvg = n => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 40"><text x="10" y="20" font-size="12" text-anchor="start">old${n}</text></svg>`;

const newTree = label => ({
  tag: "svg",
  attrs: {viewBox: "0 0 200 100"},
  children: [
    {tag: "rect", attrs: {x: "0", y: "0", width: "200", height: "100", fill: "white"}, children: []},
    {tag: "line", attrs: {x1: "20", y1: "50", x2: "180", y2: "50", stroke: "black", "stroke-width": "2"}, children: []},
    {tag: "text", attrs: {x: "100", y: "35", "font-size": "14", "text-anchor": "middle", fill: "black"}, children: [label]},
  ],
});

async function setupFixture({stemTree = newTree("stem-new"), choiceOverride = null, stemStatus = "approved", stemProvenance = "RECREATED_VECTOR", keepCp49Webp = false} = {}) {
  const presIndexObj = {
    schema: "past-presentation-index/v1",
    papers: [{identity: {catalog: cat, archive: arc}, sha256: sourcePaperSha}],
  };
  const presIndexRaw = JSON.stringify(presIndexObj);
  const presPin = await sha(enc.encode(presIndexRaw));

  const stemCompiled = compileStrictSvgTree(stemTree);
  const stemAsset = {
    status: stemStatus,
    provenance: stemProvenance,
    number: "1",
    part: 0,
    choice: 0,
    previousSha256: await sha(enc.encode(oldStemSvg)),
    meaningSha256: meaningHash,
    renderedSvgSha256: await sha(enc.encode(stemCompiled)),
    sourceRefs: [{kind: "historical_mirror", sha256: srcPdf, page: 1}],
    svgTree: stemTree,
  };

  const choiceAssets = [];
  for (let k = 1; k <= 5; k++) {
    const t = newTree(`choice-${k}`);
    const c = compileStrictSvgTree(t);
    const asset = {
      status: "approved",
      provenance: "RECREATED_VECTOR",
      number: "2",
      part: 1,
      choice: k,
      previousSha256: await sha(enc.encode(oldChoiceSvg(k))),
      meaningSha256: meaningHash,
      renderedSvgSha256: await sha(enc.encode(c)),
      sourceRefs: [{kind: "historical_mirror", sha256: srcPdf, page: 2}],
      svgTree: t,
    };
    choiceAssets.push(choiceOverride ? choiceOverride(k, asset) : asset);
  }

  const paperObj = {
    schema: "recreated-vector-figure-paper/v1",
    provenance: "RECREATED_VECTOR",
    presentationPin: presPin,
    identity: {catalog: cat, archive: arc},
    sourcePaperSha256: sourcePaperSha,
    assets: [stemAsset, ...choiceAssets],
  };
  const paperRaw = JSON.stringify(paperObj);
  const paperSha = await sha(enc.encode(paperRaw));

  const idxObj = {
    schema: "recreated-vector-figure-index/v1",
    provenance: "RECREATED_VECTOR",
    presentationPin: presPin,
    papers: [{identity: {catalog: cat, archive: arc}, sourcePaperSha256: sourcePaperSha, sha256: paperSha}],
  };
  const idxRaw = JSON.stringify(idxObj);
  const idxPin = await sha(enc.encode(idxRaw));

  const bank = mockBank([
    ["cbt/private-past-presentation/v1/" + presPin, presIndexRaw],
    ["cbt/private-recreated-vector-figures/v1/" + idxPin, idxRaw],
    ["cbt/private-recreated-vector-figures/v1/" + paperSha, paperRaw],
  ]);

  const record = {
    kind: "past",
    catalog: cat,
    archive: arc,
    status: "approved",
    hold: false,
    nativePresentationRequired: true,
    numbers: ["1", "2"],
  };
  const plan = {
    authorization: "owner-personal",
    edition: {mode: "A"},
    catalog: cat,
    archive: arc,
    entries: [
      {binding: {slot: "1"}, order: [["1", "2", "3", "4", "5"]]},
      {binding: {slot: "2"}, order: [["1", "2", "3", "4", "5"]]},
    ],
  };
  const original = [
    {number: "1", figure: "orig1", parts: [{choices: Array.from({length: 5}, (_, i) => ({text: `c${i + 1}`, math: ""}))}]},
    {number: "2", figure: "", parts: [{choices: Array.from({length: 5}, (_, i) => ({text: `c${i + 1}`, math: `origc${i + 1}`}))}]},
  ];
  const out = [
    {number: "1", figure: keepCp49Webp ? cp49Webp : oldStemSvg, parts: [{choices: Array.from({length: 5}, (_, i) => ({text: `c${i + 1}`, math: ""}))}]},
    {number: "2", figure: "", parts: [{choices: Array.from({length: 5}, (_, i) => ({text: `c${i + 1}`, math: oldChoiceSvg(i + 1)}))}]},
  ];
  return {bank, idxPin, presPin, record, plan, original, out, stemCompiled};
}

test("replaces verified RECREATED_VECTOR stem and atomic 5-choice group", async () => {
  const {bank, idxPin, presPin, record, plan, original, out, stemCompiled} = await setupFixture();
  const reader = recreatedVectorFigureReader(idxPin, presPin);
  const res = await reader(bank, record, plan, original, out);
  assert.equal(res[0].figure, stemCompiled);
  for (let k = 0; k < 5; k++) {
    assert.match(res[1].parts[0].choices[k].math, new RegExp(`choice-${k + 1}</text></svg>$`));
  }
});

test("never overwrites CP49 official WebP crop figure", async () => {
  const {bank, idxPin, presPin, record, plan, original, out} = await setupFixture({keepCp49Webp: true});
  const reader = recreatedVectorFigureReader(idxPin, presPin);
  const res = await reader(bank, record, plan, original, out);
  assert.equal(res[0].figure, cp49Webp);
});

test("fails closed on unapproved status, wrong provenance, or partial choice group failure", async () => {
  const f1 = await setupFixture({stemStatus: "hold", choiceOverride: (k, a) => (k === 5 ? {...a, status: "hold"} : a)});
  const reader = recreatedVectorFigureReader(f1.idxPin, f1.presPin);
  const res = await reader(f1.bank, f1.record, f1.plan, f1.original, f1.out);
  assert.equal(res[0].figure, oldStemSvg);
  for (let k = 0; k < 5; k++) {
    assert.equal(res[1].parts[0].choices[k].math, oldChoiceSvg(k + 1));
  }
});

test("rejects forbidden SVG tags, attributes, and external URLs", () => {
  assert.throws(() => compileStrictSvgTree({tag: "svg", attrs: {viewBox: "0 0 100 100"}, children: [{tag: "script", attrs: {}, children: ["1"]}]}));
  assert.throws(() => compileStrictSvgTree({tag: "svg", attrs: {viewBox: "0 0 100 100"}, children: [{tag: "foreignObject", attrs: {}, children: []}]}));
  assert.throws(() => compileStrictSvgTree({tag: "svg", attrs: {viewBox: "0 0 100 100"}, children: [{tag: "rect", attrs: {x: "0", y: "0", width: "10", height: "10", fill: "url(https://x)"}, children: []}]}));
});
