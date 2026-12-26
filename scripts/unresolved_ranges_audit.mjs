/** The engine's own unresolved allocation ranges for each sealed proposal and the page's default. Research only.
 *
 * Both final choices report diagnostics.stability: how many finalists they cannot rank below the
 * chosen portfolio (unresolved), how many they show to be practically equal (practicalTies), the
 * smallest weight overlap of an unresolved finalist with the chosen one, a level (high from 0.8,
 * medium from 0.6, else low), and for every asset the lowest and highest weight among the chosen
 * portfolio and the unresolved finalists (ranges). The daily seal keeps only the positions, so
 * this audit computes them again on the frozen inputs of each day of the stability audit
 * (docs/auditorias/estabilidad-propuesta-sellada-2026-12-24.json): the seal's own computation with
 * the sealed seed, which must give the sealed positions, and what the page proposes by default
 * today (scripts/page_default_request.mjs). Nothing is sealed, scored or changed.
 *
 *   node scripts/unresolved_ranges_audit.mjs <output.json> [workers]
 */
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { Worker, isMainThread, parentPort, workerData } from "node:worker_threads";
import { referenceRequest, REFERENCE_ID } from "../dist/assets/js/reference-preset.mjs?v=0.35.0";
import { composeMultiStart } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { MODEL_VERSION } from "../dist/assets/js/policy.mjs?v=0.35.0";
import { pageDefaultRequest, pageDefaultProposal } from "./page_default_request.mjs";
import { SEARCH, turnover } from "./seal_stability_audit.mjs";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
export const STABILITY = "docs/auditorias/estabilidad-propuesta-sellada-2026-12-24.json";
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const show = (commit, path) => execFileSync("git", ["show", `${commit}:${path}`], { cwd: ROOT, maxBuffer: 1 << 30 });
const positions = p => (p.positions || []).map(r => ({ symbol: r.symbol, weight: r.weight }));

/** The fields of diagnostics.stability that describe what the final choice left unresolved. */
export function unresolvedOf(stability) {
  return { method: stability.method, compared: stability.compared, unresolved: stability.unresolved,
    practical_ties: stability.practicalTies, minimum_overlap: stability.minimumOverlap, level: stability.level,
    ranges: stability.ranges.map(r => ({ symbol: r.symbol, minimum: r.minimum, maximum: r.maximum })) };
}

export function compute({ date, kind, marketCommit, volatilityCommit }) {
  const record = JSON.parse(readFileSync(resolve(ROOT, "data/forecasts", `${date}.json`), "utf8"));
  const marketBytes = show(marketCommit, "dist/data/market.json"), volatilityBytes = show(volatilityCommit, "dist/data/volatility.json");
  if (sha(marketBytes) !== record.market_sha256 || sha(volatilityBytes) !== record.volatility_sha256)
    throw Error(`${date}: the inputs are not the ones the seal recorded`);
  const market = JSON.parse(marketBytes), volatility = JSON.parse(volatilityBytes);
  if (kind === "sealed") {
    const preset = referenceRequest({ ...market, volatility });
    preset.settings.seed = record.model_settings.seed;
    const proposal = composeMultiStart(market, preset.settings, preset.overrides, preset.rules, SEARCH);
    return { date, kind, positions: positions(proposal), reproduced: turnover(record.positions, positions(proposal)) < 1e-9,
      ...unresolvedOf(proposal.diagnostics.stability) };
  }
  const proposal = pageDefaultProposal(market, volatility, pageDefaultRequest(market, volatility));
  return { date, kind, positions: positions(proposal), ...unresolvedOf(proposal.diagnostics.stability) };
}

async function main(output, workers = "4") {
  const stability = JSON.parse(readFileSync(resolve(ROOT, STABILITY), "utf8"));
  if (stability.engine_version !== MODEL_VERSION) throw Error("the stability audit is of another engine version");
  const jobs = stability.rows.flatMap(r => ["sealed", "web"].map(kind =>
    ({ date: r.date, kind, marketCommit: r.market_commit, volatilityCommit: r.volatility_commit })));
  const results = [];
  let next = 0;
  await Promise.all(Array.from({ length: Number(workers) }, () => new Promise((done, fail) => {
    const worker = new Worker(HERE, { workerData: { module: HERE } });
    const feed = () => next < jobs.length ? worker.postMessage(jobs[next++]) : worker.terminate().then(done);
    worker.on("message", result => { results.push(result); feed(); }).on("error", fail);
    feed();
  })));
  const rows = stability.rows.map(r => ({ date: r.date, market_commit: r.market_commit, volatility_commit: r.volatility_commit,
    sealed: results.find(x => x.date === r.date && x.kind === "sealed"), web: results.find(x => x.date === r.date && x.kind === "web") }));
  const tally = kind => ({
    days: rows.length,
    levels: Object.fromEntries(["high", "medium", "low"].map(level => [level, rows.filter(r => r[kind].level === level).length])),
    with_unresolved: rows.filter(r => r[kind].unresolved > 0).length,
    with_practical_ties: rows.filter(r => r[kind].practical_ties > 0).length,
  });
  const result = {
    schema: "unresolved-ranges-audit-v1", research_only: true, frozen_inputs: true,
    question: "Which allocations does the engine's own final choice leave unresolved, for the sealed proposal and for the page's default?",
    engine_version: MODEL_VERSION, reference_request: REFERENCE_ID, search: SEARCH,
    page_request: "scripts/page_default_request.mjs: what the page proposes by default today, on each day's sealed inputs",
    stability_audit: STABILITY, days: rows.length, first_date: rows[0].date, last_date: rows.at(-1).date,
    sealed_reproduced: rows.filter(r => r.sealed.reproduced).length,
    sealed: tally("sealed"), web: tally("web"), rows,
    limits: "Ranges span the chosen portfolio and the finalists the final choice cannot rank below it, under the engine's own model and Monte Carlo bounds; they are not predictive confidence intervals and do not cover portfolios the search never found.",
  };
  writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify({ days: result.days, sealed_reproduced: result.sealed_reproduced, sealed: result.sealed, web: result.web }));
}

if (!isMainThread && workerData?.module === HERE) parentPort.on("message", job => parentPort.postMessage(compute(job)));
else if (isMainThread && process.argv[1] && resolve(process.argv[1]) === HERE) await main(...process.argv.slice(2));
