/** What the search's own candidates look like, and how far they are from the portfolio the final choice picks.
 * Research only.
 *
 * The fixed-mix audit (fixed_mix_audit.mjs, docs/auditorias/combinaciones-fijas-2026-12-24.json) found that the
 * final choice is often one of the combinations whose weights are written in the code, two funds at 35 % and a
 * third at 25 %, and that the search had not found any of them. This audit reruns the same searches, on the same
 * frozen inputs and with the same seeds, and describes the candidates they hand to the final choice:
 *   - how many positions besides cash each holds, and the largest weight it gives one position;
 *   - how many hold one position, or two, at 35 % or more, and how many hold three positions or fewer;
 *   - how far (share of the portfolio that changes) the nearest of them is from the engine's own choice.
 * The passive mixes of the benchmark, SHY and cash that the search also scores are left out of the shape counts,
 * not of the distance. The random generator and the local exchanges it describes are composer.mjs candidate()
 * and neighborCandidate(); tests/search-reach-audit.test.mjs pins their steps.
 *
 *   node scripts/search_reach_audit.mjs <output.json> [fixed-mix record] [workers]
 */
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { isMainThread, parentPort, workerData } from "node:worker_threads";
import { MODEL_VERSION } from "../dist/assets/js/policy.mjs?v=0.35.0";
import { KINDS, PAGE_SEED, keyOf, searchedOf, searches } from "./fixed_mix_audit.mjs";
import { SEARCH, turnover } from "./seal_stability_audit.mjs";
import { pool } from "./assumption_seed_audit.mjs";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
export const RECORD = "docs/auditorias/combinaciones-fijas-2026-12-24.json";
/** The weights the shape counts ask about: the code's pair weight, and its third. */
export const THRESHOLDS = { pair: 0.35, third: 0.25 };
const SAME = 1e-9;
const show = (commit, path) => execFileSync("git", ["show", `${commit}:${path}`], { cwd: ROOT, maxBuffer: 1 << 30 });
const round = v => Math.round(v * 1e6) / 1e6;

/** The positions other than cash. */
export const held = positions => positions.filter(p => p.symbol !== "CASH" && p.weight > SAME);

/** Shape counts over a list of candidates: positions besides cash, largest weight in whole percent, and the 35 % and 25 % counts. */
export function shapes(candidates) {
  const positions = {}, largest = {};
  let one = 0, two = 0, few = 0;
  for (const c of candidates) {
    const h = held(c), top = Math.max(0, ...h.map(p => p.weight)), big = h.filter(p => p.weight >= THRESHOLDS.pair - SAME).length;
    positions[h.length] = (positions[h.length] || 0) + 1;
    const pct = Math.round(top * 100);
    largest[pct] = (largest[pct] || 0) + 1;
    if (big >= 1) one++;
    if (big >= 2) two++;
    if (h.length <= 3) few++;
  }
  return { positions, largest_weight_percent: largest, one_at_35: one, two_at_35: two, three_or_fewer: few };
}

/** The candidate nearest to `chosen`, ties broken by key so the answer does not depend on the order. */
export function nearest(chosen, candidates) {
  let best = null;
  for (const c of candidates) {
    const d = turnover(chosen, c), key = keyOf(c);
    if (!best || d < best.d - SAME || (Math.abs(d - best.d) <= SAME && key < best.key)) best = { d, key, c };
  }
  return { turnover: round(best.d), positions: held(best.c).length, portfolio: best.key };
}

export function compute({ date, kind, seed, marketCommit, volatilityCommit, chosen }) {
  const market = JSON.parse(show(marketCommit, "dist/data/market.json"));
  const volatility = JSON.parse(show(volatilityCommit, "dist/data/volatility.json"));
  const { proposals, mixes } = searches(kind, market, volatility, seed);
  const searched = searchedOf(proposals), passive = new Set(mixes.passive.map(keyOf)), distinct = new Map();
  for (const c of searched) distinct.set(keyOf(c), c);
  const own = [...distinct].filter(([key]) => !passive.has(key)).map(([, c]) => c);
  return { date, kind, seed, searched: searched.length, distinct: distinct.size, own: own.length, ...shapes(own),
    nearest: nearest(chosen, [...distinct.values()]) };
}

const merge = maps => maps.reduce((all, m) => {
  for (const [k, v] of Object.entries(m)) all[k] = (all[k] || 0) + v;
  return all;
}, {});
const keys = m => Object.keys(m).map(Number).sort((a, b) => a - b);
const median = values => {
  const s = [...values].sort((a, b) => a - b), h = s.length >> 1;
  return s.length % 2 ? s[h] : (s[h - 1] + s[h]) / 2;
};
/** The median of a histogram's keys, weighting each key by its count. */
const histogramMedian = m => median(keys(m).flatMap(k => Array(m[k]).fill(k)));

/** Per kind: the shape of every run's own candidates together, and the distance from the chosen fixed combination. */
export function summarize(rows) {
  return Object.fromEntries(KINDS.map(kind => {
    const runs = rows.map(r => r[kind]), fixed = runs.filter(r => r.chosen_fixed);
    const positions = merge(runs.map(r => r.positions)), largest = merge(runs.map(r => r.largest_weight_percent));
    const distances = fixed.map(r => r.nearest.turnover);
    return [kind, {
      runs: runs.length, searched_as_recorded: runs.filter(r => r.searched_as_recorded).length,
      own: runs.reduce((s, r) => s + r.own, 0), own_per_run: { min: Math.min(...runs.map(r => r.own)), max: Math.max(...runs.map(r => r.own)) },
      positions: { min: keys(positions)[0], median: histogramMedian(positions), max: keys(positions).at(-1) },
      largest_weight_percent: { median: histogramMedian(largest), max: keys(largest).at(-1) },
      one_at_35: runs.reduce((s, r) => s + r.one_at_35, 0), two_at_35: runs.reduce((s, r) => s + r.two_at_35, 0),
      three_or_fewer: runs.reduce((s, r) => s + r.three_or_fewer, 0),
      chosen_fixed: fixed.length,
      nearest_to_chosen_fixed: distances.length ? { min: Math.min(...distances), median: median(distances), max: Math.max(...distances) } : null,
      nearest_zero_when_searched: runs.every(r => (r.nearest.turnover < SAME) === r.chosen_searched),
    }];
  }));
}

async function main(output, recordPath = RECORD, workers = "4") {
  const record = JSON.parse(readFileSync(resolve(ROOT, recordPath), "utf8"));
  if (record.engine_version !== MODEL_VERSION) throw Error(`the record is for ${record.engine_version}, the code is ${MODEL_VERSION}`);
  const jobs = record.rows.flatMap(r => KINDS.map(kind => ({ date: r.date, kind, seed: kind === "reference" ? r.seed : PAGE_SEED,
    marketCommit: r.market_commit, volatilityCommit: r.volatility_commit, chosen: r[kind].engine.positions })));
  const out = await pool(HERE, jobs, workers);
  const rows = record.rows.map(r => ({ date: r.date, seed: r.seed, market_commit: r.market_commit, volatility_commit: r.volatility_commit,
    ...Object.fromEntries(KINDS.map(kind => {
      const { seconds: _seconds, ...run } = out.find(o => o.date === r.date && o.kind === kind);
      return [kind, { ...run, chosen: r[kind].engine.positions, chosen_fixed: r[kind].chosen_in.fixed, chosen_searched: r[kind].chosen_in.searched,
        searched_as_recorded: run.searched === r[kind].pool.searched }];
    })) }));
  const result = {
    schema: "search-reach-audit-v1", research_only: true, frozen_inputs: true,
    question: "What do the search's own candidates look like, and how far is the nearest of them from the portfolio the "
      + "final choice picks, on the days the fixed-mix audit replayed?",
    engine_version: MODEL_VERSION, fixed_mix_record: recordPath, reference_search: SEARCH,
    web_default: record.web_default, thresholds: THRESHOLDS,
    first_date: rows[0].date, last_date: rows.at(-1).date, days: rows.length,
    summary: summarize(rows), rows,
    limits: "Reruns of the searches of the fixed-mix audit, same inputs, seeds and code, and its record's choices. Shape counts "
      + "are over each run's distinct candidates without the passive mixes; the distance is over all of them. They describe "
      + "where this search looks, not where good portfolios are, and say nothing about returns.",
  };
  writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify(result.summary));
}

if (!isMainThread && workerData?.module === HERE) parentPort.on("message", job => parentPort.postMessage(compute(job)));
else if (isMainThread && process.argv[1] && resolve(process.argv[1]) === HERE) await main(...process.argv.slice(2));
