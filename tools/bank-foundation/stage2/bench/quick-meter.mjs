// Offline single-fixture acceptance check, not an optimizer or production benchmark.
import {writeFile} from "node:fs/promises";
import {benchmark, prepare, sampleCases, stress, syntheticFixture} from "./benchmark.mjs";
import {moduleHash, sha} from "./fixture-host.mjs";

const [online, output] = process.argv.slice(2);
if (!online || !output) throw new Error("Usage: node quick-meter.mjs ONLINE NEW_JSON");
const f = prepare(await syntheticFixture(online, "theory", 50));
const implementations = Object.fromEntries(await Promise.all(
  ["empirical-d", "empirical-runtime"].map(async n => [n, await moduleHash(online, n)])));
const cpu0 = process.cpuUsage(), wall0 = process.hrtime.bigint(), rss0 = process.memoryUsage.rss();
const result = await benchmark(f, online, "online-mrv", 4);
const measurements = {
  scope: "local Node process; profiling included; not Workers CPU or isolated selector allocation",
  elapsedNs: Number(process.hrtime.bigint() - wall0),
  cpuUs: process.cpuUsage(cpu0),
  rssBeforeBytes: rss0, rssAfterBytes: process.memoryUsage.rss(),
  maxProcessRssKiB: process.platform === "linux" ? process.resourceUsage().maxRSS : null,
};
const probe = stress(f);
const shortages = Object.fromEntries(["allMissing", "missingProof", "capped", "invalid"].map(
  k => [k, {status:probe[k].status, reason:probe[k].reason}]));
const record = {
  schema: "d-bench/quick-meter-v1", runtime: process.version,
  platform: process.platform, arch: process.arch,
  fixture: f.fixtureHash, constraintsHash: sha(JSON.stringify(f.rules)),
  implementations, seedSpec: sampleCases, measurements, shortages,
  notRun: Object.fromEntries(["branch-bound","beam","prepared-pool","cp-sat"].map(
    k => [k, {status:"NOT_RUN", reason:"algorithm-not-linked"}])),
  result,
};
await writeFile(output, JSON.stringify(record, null, 2) + "\n", {mode:0o600, flag:"wx"});
if (result.status !== "PASS") process.exitCode = 1;
