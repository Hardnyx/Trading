/** How much of the day-to-day change of the sealed proposal comes from the search. Research only.
 *
 * Frozen inputs: for every daily proposal sealed under the current engine version, the market
 * snapshot and volatility calibration it was sealed from are read back from Git by their SHA-256.
 * The seal's own computation (reference request, composeMultiStart with the seal's search) runs
 * again with the sealed seed and with a second seed. The first run checks that the current code
 * reproduces the sealed proposal; the second measures how much the proposal of the same day
 * depends on the search's random draws alone. Nothing is sealed, scored or changed.
 *
 * With kind web-default, the same days and inputs go through what the page proposes by default
 * today (scripts/page_default_request.mjs). That proposal was not sealed, so there is nothing
 * to reproduce: the audit measures how it would have moved from day to day and between seeds.
 * Kind web-stocks does the same with single stocks allowed, as the page's proposal limits offer.
 *
 *   node scripts/seal_stability_audit.mjs <output.json> [last-date] [workers] [reference|web-default|web-stocks]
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
import { pageDefaultRequest, pageDefaultProposal } from "./page_default_request.mjs";
import { fromMidnight } from "./sealed_inputs.mjs";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
export const SEARCH = { candidates: 300, paths: 600, finalPaths: 3000 };
export const SECOND_SEED = 20261025;
const sha = bytes => createHash("sha256").update(bytes).digest("hex");

/** Half the sum of absolute weight differences: the share of the portfolio that changes. */
export function turnover(a, b) {
  const x = new Map(a.map(p => [p.symbol, p.weight])), y = new Map(b.map(p => [p.symbol, p.weight]));
  let total = 0;
  for (const symbol of new Set([...x.keys(), ...y.keys()])) total += Math.abs((x.get(symbol) ?? 0) - (y.get(symbol) ?? 0));
  return total / 2;
}

/** Every committed version of a file since a date, by the SHA-256 of its bytes. */
export function versions(path, since) {
  const found = new Map();
  for (const commit of execFileSync("git", ["log", "--format=%H", `--since=${fromMidnight(since)}`, "--", path], { cwd: ROOT, encoding: "utf8" }).split("\n").filter(Boolean)) {
    const bytes = execFileSync("git", ["show", `${commit}:${path}`], { cwd: ROOT, maxBuffer: 1 << 30 });
    const digest = sha(bytes);
    if (!found.has(digest)) found.set(digest, commit);
  }
  return found;
}

function compute({ date, seed, marketCommit, volatilityCommit, kind = "reference" }) {
  const market = JSON.parse(execFileSync("git", ["show", `${marketCommit}:dist/data/market.json`], { cwd: ROOT, maxBuffer: 1 << 30 }));
  const volatility = JSON.parse(execFileSync("git", ["show", `${volatilityCommit}:dist/data/volatility.json`], { cwd: ROOT, maxBuffer: 1 << 30 }));
  const preset = kind === "reference" ? referenceRequest({ ...market, volatility })
    : pageDefaultRequest(market, volatility, { stockSelection: kind === "web-stocks" ? "on" : "off" });
  preset.settings.seed = seed;
  const model = kind === "reference"
    ? composeMultiStart(market, preset.settings, preset.overrides, preset.rules, SEARCH)
    : pageDefaultProposal(market, volatility, preset);
  return { date, seed, status: model.status, model_version: model.model_version,
    positions: (model.positions || []).map(p => ({ symbol: p.symbol, weight: p.weight })) };
}

async function main(output, last = "9999-12-31", workers = "4", kind = "reference") {
  if (!["reference", "web-default", "web-stocks"].includes(kind)) throw Error(`unknown kind ${kind}`);
  const sealed = readdirSync(resolve(ROOT, "data/forecasts")).filter(f => /^\d{4}-\d{2}-\d{2}\.json$/.test(f) && f.slice(0, 10) <= last)
    .sort().map(f => ({ date: f.slice(0, 10), ...JSON.parse(readFileSync(resolve(ROOT, "data/forecasts", f), "utf8")) }));
  const current = sealed.filter(s => s.engine_version === MODEL_VERSION);
  const since = current[0].date;
  const markets = versions("dist/data/market.json", since), vols = versions("dist/data/volatility.json", since);
  const days = current.map(s => ({ date: s.date, sealed: s.positions, seed: s.model_settings.seed,
    marketCommit: markets.get(s.market_sha256), volatilityCommit: vols.get(s.volatility_sha256) }));
  const missing = days.filter(d => !d.marketCommit || !d.volatilityCommit).map(d => d.date);
  if (missing.length) throw Error(`inputs not found in Git for ${missing.join(", ")}`);
  const jobs = days.flatMap(d => [d.seed, SECOND_SEED].map(seed => ({ date: d.date, seed, kind, marketCommit: d.marketCommit, volatilityCommit: d.volatilityCommit })));
  const results = [];
  let next = 0;
  await Promise.all(Array.from({ length: Number(workers) }, () => new Promise((done, fail) => {
    const worker = new Worker(HERE, { workerData: { module: HERE } });
    const feed = () => next < jobs.length ? worker.postMessage(jobs[next++]) : worker.terminate().then(done);
    worker.on("message", result => { results.push(result); feed(); }).on("error", fail);
    feed();
  })));
  const run = (date, seed) => results.find(r => r.date === date && r.seed === seed);
  const rows = days.map(d => {
    const first = run(d.date, d.seed), second = run(d.date, SECOND_SEED);
    const common = { date: d.date, market_commit: d.marketCommit, volatility_commit: d.volatilityCommit };
    return kind === "reference"
      ? { ...common, sealed: d.sealed, rerun_sealed_seed: first.positions, reproduced: turnover(d.sealed, first.positions) < 1e-9,
          second_seed: second.positions, same_day_seed_turnover: turnover(first.positions, second.positions) }
      : { ...common, first_seed: first.positions, second_seed: second.positions,
          same_day_seed_turnover: turnover(first.positions, second.positions) };
  });
  const mean = values => values.reduce((s, v) => s + v, 0) / values.length;
  const daily = r => kind === "reference" ? r.sealed : r.first_seed;
  const sealedPairs = rows.slice(1).map((r, i) => turnover(daily(rows[i]), daily(r)));
  const seedTurnover = rows.map(r => r.same_day_seed_turnover);
  const result = {
    schema: "seal-stability-audit-v1", research_only: true, frozen_inputs: true,
    question: `How much of the day-to-day change of the ${kind === "reference" ? "sealed proposal"
      : kind === "web-stocks" ? "page's proposal with single stocks allowed" : "page's default proposal"} comes from the search's random draws?`,
    engine_version: MODEL_VERSION, ...(kind === "reference" ? { reference_request: REFERENCE_ID, search: SEARCH }
      : { request: `scripts/page_default_request.mjs: what the page proposes today${kind === "web-stocks" ? " with single stocks allowed" : " by default"}, on each day's sealed inputs`,
          search: { starts: 3, per_start: "composePortfolio defaults", final_choice: "reconcileSession" } }),
    second_seed: SECOND_SEED, first_date: rows[0].date, last_date: rows.at(-1).date, days: rows.length,
    ...(kind === "reference" ? { reproduced: rows.filter(r => r.reproduced).length } : {}),
    day_to_day: { pairs: sealedPairs.length, mean_turnover: mean(sealedPairs), at_least_half: sealedPairs.filter(t => t >= 0.5 - 1e-9).length },
    same_day_other_seed: { days: seedTurnover.length, mean_turnover: mean(seedTurnover), at_least_half: seedTurnover.filter(t => t >= 0.5 - 1e-9).length,
      identical: seedTurnover.filter(t => t < 1e-9).length },
    rows,
    limits: "One second seed per day, not a distribution over seeds. Inputs are the committed snapshots whose SHA-256 the seal recorded; code is the current checkout, so a proposal that is not reproduced means the code changed under the same version label.",
  };
  writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify({ days: result.days, reproduced: result.reproduced, day_to_day: result.day_to_day, same_day_other_seed: result.same_day_other_seed }));
}

if (!isMainThread && workerData?.module === HERE) parentPort.on("message", job => parentPort.postMessage(compute(job)));
else if (isMainThread && process.argv[1] && resolve(process.argv[1]) === HERE) await main(...process.argv.slice(2));
