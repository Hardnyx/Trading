/** How much of the final choice comes from the fixed fund combinations the code adds. Research only.
 *
 * The engine's final choice (finalizeCompositionDecision, composer.mjs) and the page's
 * (reconcileSession, session-selection.mjs) add to the search's candidates portfolios whose
 * weights are written in the code: passive mixes of the benchmark, SHY and cash, and every pair
 * of buyable bond funds and the benchmark at 35 % each (or the fund's limit, if lower), alone or
 * with a third at 25 %, the rest in cash. This audit replays every proposal sealed under the
 * current engine version, on its frozen inputs and with its search, and asks:
 *   - census: is the final choice one of the fixed pairs or trios, and was it also among the
 *     search's own candidates?
 *   - counterfactual: with the same search candidates, what does the final choice pick when the
 *     fixed pairs and trios are left out? The passive mixes stay.
 * The final choice draws its decision paths from fixed seeds, so the two choices differ only by
 * the fixed combinations. Each run first checks that the replica of the final pool, with the
 * fixed combinations, gives the engine's own choice and pool size.
 *
 * Kind reference is the sealed request with the seal's seed and search; kind web-default is what
 * the page proposes by default today (scripts/page_default_request.mjs) on the same inputs, with
 * the page's seed. Nothing is sealed, scored or changed.
 *
 *   node scripts/fixed_mix_audit.mjs <output.json> [last-date] [workers]
 */
import { execFileSync } from "node:child_process";
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { isMainThread, parentPort, workerData } from "node:worker_threads";
import { referenceRequest, REFERENCE_ID } from "../dist/assets/js/reference-preset.mjs?v=0.35.0";
import { composePortfolio, finalizeCompositionDecision, prepareComposition, reconcileStarts, startSeeds, validWeights,
  MULTI_START_COUNT } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { reconcileSession, selectWithoutSampleLuck } from "../dist/assets/js/session-selection.mjs?v=0.35.0";
import { selectReliableCandidate } from "../dist/assets/js/reliable-selection.mjs?v=0.35.0";
import { qualifiedOpportunity } from "../dist/assets/js/economic-exposure.mjs?v=0.35.0";
import { MODEL_VERSION } from "../dist/assets/js/policy.mjs?v=0.35.0";
import { pageDefaultRequest } from "./page_default_request.mjs";
import { SEARCH, turnover, versions } from "./seal_stability_audit.mjs";
import { pool } from "./assumption_seed_audit.mjs";
import { sorted } from "./cap_sensitivity_audit.mjs";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
export const KINDS = ["reference", "web-default"];
/** pageDefaultRequest's seed: the page searches with it on a fresh workspace. */
export const PAGE_SEED = 20261024;
/** The weights written in the code: each fund of a pair, and the third fund of a trio. */
export const FIXED_WEIGHTS = { pair: 0.35, third: 0.25 };
const SAME = 1e-9;
const show = (commit, path) => execFileSync("git", ["show", `${commit}:${path}`], { cwd: ROOT, maxBuffer: 1 << 30 });

/** composer.mjs positionLimit, which the engine's fixed combinations use. */
export function positionLimit(a, x) {
  const legacy = a.type === "cash" ? 1 : a.type === "stock" ? x.rules.maxPosition : a.symbol === "SHY" ? x.rules.reserveCap : x.rules.maxFund;
  const exception = qualifiedOpportunity(a, x.opportunityEvidence?.[a.symbol], x.asOf);
  const global = a.type === "cash" ? 1 : (exception ? x.rules.maxOpportunity : x.rules.maxGlobal);
  return Math.min(legacy, global);
}

const positionsOf = (x, w) => x.assets.flatMap((a, i) => w[i] > SAME ? [{ symbol: a.symbol, weight: w[i] }] : []);
/** The final choices' key: symbols in order, weights to 1e-8. */
export const keyOf = positions => positions.map(p => [p.symbol, Math.round(p.weight * 1e8)])
  .sort((a, b) => a[0].localeCompare(b[0])).map(p => p.join(":")).join("|");

/** finalizeCompositionDecision's candidates with weights written in the code: passiveCandidates, then the pairs and trios. */
export function engineMixes(x) {
  const market = x.assets.findIndex(a => a.symbol === x.policy.benchmark), cash = x.assets.findIndex(a => a.symbol === "CASH"),
    bond = x.assets.findIndex(a => a.symbol === "SHY"), passive = [], fixed = [];
  if (market >= 0)
    for (let equity = 0; equity <= 1.0001; equity += 0.05)
      for (const bondShare of [0, 0.5, 1]) {
        const w = Array(x.assets.length).fill(0);
        w[market] = Math.round(equity * 100) / 100;
        const rest = 1 - w[market];
        w[cash] = Math.max(x.requiredCash, rest * (1 - bondShare));
        if (w[cash] > rest + 1e-8) continue;
        if (bond >= 0) w[bond] = rest - w[cash];
        else w[cash] = rest;
        if (validWeights(w, x)) passive.push(positionsOf(x, w));
      }
  const funds = x.assets.map((a, i) => i).filter(i => x.buyAllowed[i] && (x.anchors[i].bond || x.assets[i].symbol === x.policy.benchmark));
  for (let a = 0; a < funds.length; a++) for (let b = a + 1; b < funds.length; b++) {
    const w = Array(x.assets.length).fill(0);
    w[funds[a]] = Math.min(FIXED_WEIGHTS.pair, positionLimit(x.assets[funds[a]], x));
    w[funds[b]] = Math.min(FIXED_WEIGHTS.pair, positionLimit(x.assets[funds[b]], x));
    w[cash] = 1 - w[funds[a]] - w[funds[b]];
    if (validWeights(w, x)) fixed.push(positionsOf(x, w));
    for (let c = b + 1; c < funds.length; c++) {
      const v = w.slice(), add = Math.max(0, Math.min(FIXED_WEIGHTS.third, positionLimit(x.assets[funds[c]], x), v[cash] - x.requiredCash));
      v[funds[c]] = add;
      v[cash] -= add;
      if (add > 0 && validWeights(v, x)) fixed.push(positionsOf(x, v));
    }
  }
  return { passive, fixed };
}

/** session-selection.mjs referenceMixes, split the same way: index with cash or SHY, then the pairs and trios. */
export function pageMixes(x) {
  const cash = x.assets.findIndex(a => a.symbol === "CASH"), shy = x.assets.findIndex(a => a.symbol === "SHY"),
    market = x.assets.findIndex(a => a.symbol === x.policy.benchmark), passive = [], fixed = [],
    mix = entries => {
      const w = Array(x.assets.length).fill(0);
      for (const [i, v] of entries) w[i] += v;
      w[cash] += 1 - w.reduce((s, v) => s + v, 0);
      return w;
    },
    keep = (list, w) => { if (validWeights(w, x)) list.push(positionsOf(x, w)); },
    most = i => Math.min(FIXED_WEIGHTS.pair, i === shy ? x.rules.reserveCap : x.rules.maxFund, x.rules.maxGlobal);
  if (market >= 0) for (let k = 0; k <= 20; k++) for (const share of [0, .5, 1]) {
    const reserve = Math.max(x.requiredCash, (1 - k / 20) * (1 - share));
    keep(passive, mix([[market, k / 20], ...(shy >= 0 ? [[shy, Math.max(0, 1 - k / 20 - reserve)]] : [])]));
  }
  const funds = x.assets.flatMap((a, i) => x.buyAllowed[i] && (x.anchors[i].bond || i === market) ? [[i, most(i)]] : []);
  funds.forEach(([a, wa], i) => funds.slice(i + 1).forEach(([b, wb], j) => {
    keep(fixed, mix([[a, wa], [b, wb]]));
    for (const [c, wc] of funds.slice(i + j + 2)) {
      const third = Math.min(FIXED_WEIGHTS.third, wc, 1 - wa - wb - x.requiredCash);
      if (third > SAME) keep(fixed, mix([[a, wa], [b, wb], [c, third]]));
    }
  }));
  return { passive, fixed };
}

/** The search's starts, the composition inputs and the code's mixes, for one request on one day. */
export function searches(kind, market, volatility, seed) {
  if (kind === "reference") {
    const preset = referenceRequest({ ...market, volatility });
    preset.settings.seed = seed;
    const settings = { ...preset.settings, seed: seed >>> 0 };
    const proposals = startSeeds(settings.seed, MULTI_START_COUNT).map(start =>
      composePortfolio(market, { ...settings, seed: start }, preset.overrides, preset.rules, { ...SEARCH, deferRobustDecision: true }));
    const x = prepareComposition(market, settings, preset.overrides, preset.rules);
    return { data: market, preset, settings, proposals, x, mixes: engineMixes(x) };
  }
  const preset = pageDefaultRequest(market, volatility), data = { ...market, volatility };
  if (preset.settings.seed !== seed) throw Error(`the page searches with seed ${preset.settings.seed}, not ${seed}`);
  const proposals = startSeeds(seed >>> 0).map(start =>
    composePortfolio(data, { ...preset.settings, seed: start }, preset.overrides, preset.rules, { deferRobustDecision: true }));
  const x = prepareComposition(data, preset.settings, preset.overrides, preset.rules);
  return { data, preset, settings: preset.settings, proposals, x, mixes: pageMixes(x) };
}

/** The search's candidates, the mixes and a final choice over any list of candidates, for one request on one day.
 * reconcileStarts and reconcileSession prepare their own composition inputs, so preparing x first changes nothing. */
function decision(kind, market, volatility, seed) {
  const { data, preset, settings, proposals, x, mixes } = searches(kind, market, volatility, seed);
  const { candidate_pool: _pool, ...prototype } = proposals.find(p => p?.model_inputs) || proposals.find(p => p?.positions?.length) || proposals[0];
  if (kind === "reference") {
    const engine = reconcileStarts(data, settings, preset.overrides, preset.rules, proposals, SEARCH.finalPaths);
    const paths = Math.max(100, Math.min(1000, SEARCH.finalPaths));
    const choose = candidates => {
      const s = selectReliableCandidate(x, candidates, { paths, validWeights, starts: proposals.length });
      return { final: finalizeCompositionDecision({ ...prototype, status: "proposed", positions: s.positions }, x, SEARCH.finalPaths), selection: s.selection };
    };
    return { proposals, engine, x, mixes, choose };
  }
  const engine = reconcileSession(data, preset.settings, preset.overrides, preset.rules, proposals);
  const choose = candidates => {
    const s = selectWithoutSampleLuck(x, candidates, { starts: proposals.length });
    return { final: finalizeCompositionDecision({ ...prototype, status: "proposed", positions: s.positions }, x, 1000), selection: s.selection };
  };
  return { proposals, engine, x, mixes, choose };
}

/** Every start's own proposal and candidate pool, duplicates included: what the final choice receives from the search. */
export const searchedOf = proposals => proposals.flatMap(p => [p?.positions, ...(p?.candidate_pool || [])]).filter(Boolean);

const worst = selection => selection.candidates.find(c => c.selected)?.worstCertaintyEquivalent ?? null;
const round = v => Number.isFinite(v) ? Math.round(v * 1e6) / 1e6 : v;

export function compute({ date, kind, seed, marketCommit, volatilityCommit }) {
  const market = JSON.parse(show(marketCommit, "dist/data/market.json"));
  const volatility = JSON.parse(show(volatilityCommit, "dist/data/volatility.json"));
  const { proposals, engine, mixes, choose } = decision(kind, market, volatility, seed);
  const searched = searchedOf(proposals);
  const engineSelection = engine.diagnostics?.reliableSelection;
  if (!engineSelection || !proposals.some(p => p?.candidate_pool?.length))
    return { date, kind, seed, engine: { status: engine.status, positions: sorted(engine.positions || []) }, final_choice: false };
  const full = choose([...searched, ...mixes.passive, ...mixes.fixed]);
  const without = choose([...searched, ...mixes.passive]);
  const chosen = keyOf(engine.positions), has = list => list.some(p => keyOf(p) === chosen);
  const fixedKeys = new Set(mixes.fixed.map(keyOf)), alternative = keyOf(without.final.positions);
  return {
    date, kind, seed, final_choice: true,
    engine: { status: engine.status, positions: sorted(engine.positions) },
    replica_reproduces: full.final.status === engine.status && turnover(full.final.positions, engine.positions) < SAME
      && full.selection.discovered === engineSelection.discovered,
    pool: { searched: searched.length, passive: mixes.passive.length, fixed: mixes.fixed.length,
      discovered: { engine: engineSelection.discovered, with_fixed: full.selection.discovered, without_fixed: without.selection.discovered } },
    chosen_in: { fixed: has(mixes.fixed), passive: has(mixes.passive), searched: has(searched) },
    finalists: { with_fixed: full.selection.finalists, fixed_among_them: full.selection.candidates.filter(c => fixedKeys.has(keyOf(c.positions))).length,
      without_fixed: without.selection.finalists,
      alternative_among_them: full.selection.candidates.some(c => keyOf(c.positions) === alternative) },
    without_fixed: { status: without.final.status, positions: sorted(without.final.positions),
      turnover: round(turnover(engine.positions, without.final.positions)) },
    worst_certainty_equivalent: { with_fixed: round(worst(full.selection)), without_fixed: round(worst(without.selection)) },
  };
}

const mean = values => values.length ? values.reduce((s, v) => s + v, 0) / values.length : null;

/** Per kind: how many final choices are fixed combinations, and what leaving them out changes. */
export function summarize(rows) {
  return Object.fromEntries(KINDS.map(kind => {
    const runs = rows.map(r => r[kind]).filter(r => r?.final_choice);
    const fixed = runs.filter(r => r.chosen_in.fixed), changed = runs.filter(r => r.without_fixed.turnover > SAME);
    return [kind, {
      runs: runs.length, replica_reproduces: runs.filter(r => r.replica_reproduces).length,
      chosen_fixed: fixed.length, chosen_fixed_not_searched: fixed.filter(r => !r.chosen_in.searched).length,
      chosen_passive: runs.filter(r => r.chosen_in.passive).length,
      chosen_searched_only: runs.filter(r => r.chosen_in.searched && !r.chosen_in.fixed && !r.chosen_in.passive).length,
      without_fixed: {
        changed: changed.length, hold: runs.filter(r => r.without_fixed.status !== "proposed").length,
        mean_turnover: round(mean(runs.map(r => r.without_fixed.turnover))),
        mean_turnover_changed: round(mean(changed.map(r => r.without_fixed.turnover))),
        lower_worst_certainty_equivalent: changed.filter(r => r.worst_certainty_equivalent.without_fixed < r.worst_certainty_equivalent.with_fixed).length,
        alternative_among_finalists_with_fixed: changed.filter(r => r.finalists.alternative_among_them).length,
      },
    }];
  }));
}

/** Every proposal sealed under this engine version up to `last`, with the commits of its frozen inputs. */
export function sealedDays(last) {
  const sealed = readdirSync(resolve(ROOT, "data/forecasts")).filter(f => /^\d{4}-\d{2}-\d{2}\.json$/.test(f) && f.slice(0, 10) <= last).sort()
    .map(f => ({ date: f.slice(0, 10), ...JSON.parse(readFileSync(resolve(ROOT, "data/forecasts", f), "utf8")) }))
    .filter(s => s.engine_version === MODEL_VERSION);
  const since = sealed[0].date;
  const markets = versions("dist/data/market.json", since), vols = versions("dist/data/volatility.json", since);
  const days = sealed.map(s => ({ date: s.date, seed: s.model_settings.seed, sealed: sorted(s.positions),
    market_sha256: s.market_sha256, volatility_sha256: s.volatility_sha256,
    market_commit: markets.get(s.market_sha256), volatility_commit: vols.get(s.volatility_sha256) }));
  const missing = days.filter(d => !d.market_commit || !d.volatility_commit).map(d => d.date);
  if (missing.length) throw Error(`inputs not found in Git for ${missing.join(", ")}`);
  return days;
}

async function main(output, last = "2026-12-24", workers = "4") {
  const days = sealedDays(last);
  const jobs = days.flatMap(d => KINDS.map(kind => ({ date: d.date, kind, seed: kind === "reference" ? d.seed : PAGE_SEED,
    marketCommit: d.market_commit, volatilityCommit: d.volatility_commit })));
  const out = await pool(HERE, jobs, workers);
  const run = (date, kind) => {
    const { seconds: _seconds, ...r } = out.find(o => o.date === date && o.kind === kind);
    return r;
  };
  const rows = days.map(d => {
    const reference = run(d.date, "reference");
    return { ...d, reference: { ...reference, reproduces_seal: turnover(d.sealed, reference.engine.positions) < SAME },
      "web-default": run(d.date, "web-default") };
  });
  const result = {
    schema: "fixed-mix-audit-v1", research_only: true, frozen_inputs: true,
    question: "How often is the final choice one of the fund combinations whose weights are written in the code, "
      + "and what does the same search's final choice pick without them?",
    engine_version: MODEL_VERSION, reference_request: REFERENCE_ID, reference_search: SEARCH,
    web_default: { request: "scripts/page_default_request.mjs pageDefaultRequest: funds only, curve-conditioned scenarios",
      seed: PAGE_SEED, search: { starts: MULTI_START_COUNT, final_choice: "reconcileSession" } },
    fixed_weights: FIXED_WEIGHTS, first_date: rows[0].date, last_date: rows.at(-1).date, days: rows.length,
    summary: summarize(rows), rows,
    limits: "Replays of each sealed day's frozen inputs with today's code, one seed per request: the seal's for the reference "
      + "request and the page's for its default. The counterfactual leaves out only the pairs and trios; the passive mixes, "
      + "the search's candidates and the final choice's decision paths are the same, so a different choice comes from the "
      + "fixed combinations alone. Certainty equivalents are the engine's own worst-model estimates on its decision paths, "
      + "not validated returns. Nothing here says which weights would be right.",
  };
  writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify(result.summary));
}

if (!isMainThread && workerData?.module === HERE) parentPort.on("message", job => parentPort.postMessage(compute(job)));
else if (isMainThread && process.argv[1] && resolve(process.argv[1]) === HERE) await main(...process.argv.slice(2));
