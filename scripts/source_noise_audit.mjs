/** Whether the sealed proposal depends on the price source's rounding noise. Research only.
 *
 * Two downloads of the same Yahoo series differ in the adjusted close of about half the history
 * rows, by a median of 1e-7 and at most about 1e-6 relative (docs/pendientes.md, item 27). That is
 * rounding, not information. For every daily proposal sealed under the current engine version,
 * the market and volatility it was sealed from are read back from Git by their SHA-256, as in
 * scripts/seal_stability_audit.mjs. Only the adjusted closes that another committed download
 * moved by less than NOISE_LIMIT are replaced by that download's value; every other field, the
 * volatility calibration and the sealed seed stay as sealed. The seal's own computation runs again
 * and the proposal is compared with the sealed one. The other download is a later one of the same
 * close when it exists, else the next committed one. Nothing is sealed, scored or changed.
 *
 *   node scripts/source_noise_audit.mjs <output.json> [last-date] [workers]
 */
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { Worker, isMainThread, parentPort, workerData } from "node:worker_threads";
import { referenceRequest, REFERENCE_ID } from "../dist/assets/js/reference-preset.mjs?v=0.35.0";
import { composeMultiStart } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { MODEL_VERSION } from "../dist/assets/js/policy.mjs?v=0.35.0";
import { SEARCH, turnover } from "./seal_stability_audit.mjs";
import { fromMidnight } from "./sealed_inputs.mjs";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
/** Real re-adjustments for a distribution or split move every earlier row by far more than this. */
export const NOISE_LIMIT = 1e-5;
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const show = (commit, path) => execFileSync("git", ["show", `${commit}:${path}`], { cwd: ROOT, maxBuffer: 1 << 30 });

/** The sealed market with only the other download's rounding of the adjusted close.
 *  Returns a new market; neither input is changed. */
export function withSourceNoise(sealed, other, limit = NOISE_LIMIT) {
  const rows = new Map();
  for (const asset of other.assets || [])
    rows.set(asset.symbol, new Map((asset.history || []).map(row => [row.date, row.adj_close])));
  let replaced = 0, compared = 0, largest = 0;
  const assets = (sealed.assets || []).map(asset => {
    const theirs = rows.get(asset.symbol);
    if (!theirs || !Array.isArray(asset.history)) return asset;
    const history = asset.history.map(row => {
      const value = theirs.get(row.date);
      if (!Number.isFinite(value) || !Number.isFinite(row.adj_close) || row.adj_close === 0) return row;
      compared += 1;
      const change = Math.abs(value / row.adj_close - 1);
      if (value === row.adj_close || !(change < limit)) return row;
      replaced += 1;
      largest = Math.max(largest, change);
      return { ...row, adj_close: value };
    });
    return { ...asset, history };
  });
  return { market: { ...sealed, assets }, compared, replaced, largest };
}

/** Every committed version of the market since a date, oldest first, with its SHA-256 and close. */
export function marketVersions(since) {
  const commits = execFileSync("git", ["log", "--reverse", "--format=%H", `--since=${fromMidnight(since)}`, "--", "dist/data/market.json"],
    { cwd: ROOT, encoding: "utf8" }).split("\n").filter(Boolean);
  return commits.map(commit => {
    const bytes = show(commit, "dist/data/market.json");
    return { commit, sha256: sha(bytes), price_as_of: JSON.parse(bytes).price_as_of };
  });
}

/** A later download of the same close when there is one, else the next committed version. */
export function comparisonFor(versions, sealedSha) {
  const at = versions.findIndex(v => v.sha256 === sealedSha);
  if (at < 0) return null;
  const close = versions[at].price_as_of, later = versions.slice(at + 1);
  const same = later.find(v => v.price_as_of === close && v.sha256 !== sealedSha);
  if (same) return { ...same, kind: "same-close" };
  const next = later.find(v => v.sha256 !== sealedSha);
  return next ? { ...next, kind: "next-close" } : null;
}

function compute({ date, seed, marketCommit, volatilityCommit, otherCommit }) {
  const sealed = JSON.parse(show(marketCommit, "dist/data/market.json"));
  const other = JSON.parse(show(otherCommit, "dist/data/market.json"));
  const volatility = JSON.parse(show(volatilityCommit, "dist/data/volatility.json"));
  const { market, compared, replaced, largest } = withSourceNoise(sealed, other);
  const preset = referenceRequest({ ...market, volatility });
  preset.settings.seed = seed;
  const model = composeMultiStart(market, preset.settings, preset.overrides, preset.rules, SEARCH);
  return { date, compared, replaced, largest, status: model.status,
    positions: (model.positions || []).map(p => ({ symbol: p.symbol, weight: p.weight })) };
}

async function main(output, last = "9999-12-31", workers = "4") {
  const sealed = readdirSync(resolve(ROOT, "data/forecasts")).filter(f => /^\d{4}-\d{2}-\d{2}\.json$/.test(f) && f.slice(0, 10) <= last)
    .sort().map(f => ({ date: f.slice(0, 10), ...JSON.parse(readFileSync(resolve(ROOT, "data/forecasts", f), "utf8")) }))
    .filter(s => s.engine_version === MODEL_VERSION);
  const markets = marketVersions(sealed[0].date);
  const vols = new Map();
  for (const commit of execFileSync("git", ["log", "--format=%H", `--since=${fromMidnight(sealed[0].date)}`, "--", "dist/data/volatility.json"],
    { cwd: ROOT, encoding: "utf8" }).split("\n").filter(Boolean)) {
    const digest = sha(show(commit, "dist/data/volatility.json"));
    if (!vols.has(digest)) vols.set(digest, commit);
  }
  const days = sealed.map(s => {
    const own = markets.find(v => v.sha256 === s.market_sha256), other = comparisonFor(markets, s.market_sha256);
    return { date: s.date, sealed: s.positions, seed: s.model_settings.seed, marketCommit: own?.commit,
      volatilityCommit: vols.get(s.volatility_sha256), otherCommit: other?.commit, comparison: other?.kind };
  });
  const missing = days.filter(d => !d.marketCommit || !d.volatilityCommit || !d.otherCommit).map(d => d.date);
  if (missing.length) throw Error(`inputs not found in Git for ${missing.join(", ")}`);
  const results = [];
  let next = 0;
  await Promise.all(Array.from({ length: Number(workers) }, () => new Promise((done, fail) => {
    const worker = new Worker(HERE, { workerData: { module: HERE } });
    const feed = () => next < days.length ? worker.postMessage(days[next++]) : worker.terminate().then(done);
    worker.on("message", result => { results.push(result); feed(); }).on("error", fail);
    feed();
  })));
  const rows = days.map(d => {
    const r = results.find(x => x.date === d.date);
    return { date: d.date, market_commit: d.marketCommit, volatility_commit: d.volatilityCommit,
      comparison_commit: d.otherCommit, comparison: d.comparison, rows_compared: r.compared, rows_replaced: r.replaced,
      largest_relative_change: r.largest, sealed: d.sealed, with_source_noise: r.positions,
      turnover: turnover(d.sealed, r.positions) };
  });
  const summary = list => ({ days: list.length, identical: list.filter(r => r.turnover < 1e-9).length,
    at_least_half: list.filter(r => r.turnover >= 0.5 - 1e-9).length,
    mean_turnover: list.length ? list.reduce((s, r) => s + r.turnover, 0) / list.length : null });
  const result = {
    schema: "source-noise-audit-v1", research_only: true, frozen_inputs: true,
    question: "Does the sealed proposal change when only the price source's rounding of the adjusted close changes?",
    engine_version: MODEL_VERSION, reference_request: REFERENCE_ID, search: SEARCH, noise_limit: NOISE_LIMIT,
    perturbation: "adjusted closes another committed download moved by less than noise_limit; all other fields, the volatility file and the sealed seed as sealed",
    first_date: rows[0].date, last_date: rows.at(-1).date,
    all: summary(rows), same_close: summary(rows.filter(r => r.comparison === "same-close")),
    next_close: summary(rows.filter(r => r.comparison === "next-close")),
    rows,
    limits: "One other download per day. The sealed computation reproduces each sealed proposal with this code (docs/auditorias/estabilidad-propuesta-sellada-2026-12-24.json), so a change here comes from the replaced closes alone. The volatility calibration keeps its sealed values even though it is estimated from the same closes. It measures sensitivity, not which download is right.",
  };
  writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify({ all: result.all, same_close: result.same_close, next_close: result.next_close }));
}

if (!isMainThread && workerData?.module === HERE) parentPort.on("message", job => parentPort.postMessage(compute(job)));
else if (isMainThread && process.argv[1] && resolve(process.argv[1]) === HERE) await main(...process.argv.slice(2));
