/** What the engine would do with the holdings of the equity funds the collector does not ask for. Research only.
 *
 * docs/pendientes.md item 18: 23 equity funds of the universe are not in EQUITY_ETFS of scripts/etf_holdings.py,
 * so the market carries no holdings for them, and the engine buys an equity fund only with a grounded expected
 * return: a holdings anchor, which needs at least 70 % of the usable holdings in stocks with their own forecast,
 * or an issuer valuation. Their source's responses, observed on one day, are archived with their SHA-256 (for
 * example docs/auditorias/respuestas-composicion-2026-12-28/), and scripts/holdings_records.py turns them into
 * the records the collector would write, with its own parse_fund. On the frozen inputs of a proposal sealed
 * under this engine version (read back from Git by its SHA-256, as in scripts/cap_sensitivity_audit.mjs), whose
 * information date must not be before the day the responses were observed, this adds those records to the funds
 * that have no holdings, and lists for each fund the age of its holdings, whether the engine can use them, the
 * weight in stocks with their own forecast, and what the engine does with the fund before and after, with the
 * anchor it gets if it studies it, and the age the holdings would have at the next month-end cuts
 * (scripts/holdings_expiry_audit.mjs) if no newer record arrived. It then reruns the sealed proposal with each of the four seeds of
 * scripts/search_convergence_audit.mjs, and the page's default with its own, with and without the added records,
 * so that the change the records make can be told apart from the search's. Everything else stays as sealed.
 * Nothing is sealed, scored or changed.
 *
 *   node scripts/holdings_addition_audit.mjs <output.json> <responses-dir> [date] [workers]
 */
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { isMainThread, parentPort, workerData } from "node:worker_threads";
import { referenceRequest } from "../dist/assets/js/reference-preset.mjs?v=0.35.0";
import { composeMultiStart, prepareComposition, DEFAULT_COMPOSITION_RULES } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { actualHoldings, economicClass, HOLDINGS_MAX_AGE_DAYS } from "../dist/assets/js/economic-exposure.mjs?v=0.35.0";
import { observationDate } from "../dist/assets/js/observation.mjs?v=0.35.0";
import { constituentForecasts, HOLDINGS_ANCHOR_MIN_COVERAGE } from "../dist/assets/js/return-model.mjs?v=0.35.0";
import { pageDefaultRequest, pageDefaultProposal } from "./page_default_request.mjs";
import { pool } from "./assumption_seed_audit.mjs";
import { inputFields, KINDS, sealedInputs, sorted } from "./cap_sensitivity_audit.mjs";
import { coveredWeight, statuses } from "./eligibility_census.mjs";
import { CUTS } from "./holdings_expiry_audit.mjs";
import { SEEDS } from "./search_convergence_audit.mjs";
import { SEARCH, turnover } from "./seal_stability_audit.mjs";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
const TOLERANCE = 1e-9;
const show = (commit, path) => JSON.parse(execFileSync("git", ["show", `${commit}:${path}`], { cwd: ROOT, maxBuffer: 1 << 30 }));

/** The records the collector would write from the archived responses at a price cut (scripts/holdings_records.py). */
export function holdingsRecords(dir, cut, root = ROOT) {
  return JSON.parse(execFileSync("python3", ["-I", resolve(root, "scripts/holdings_records.py"), resolve(root, dir), cut],
    { cwd: root, encoding: "utf8", maxBuffer: 1 << 28 }));
}

/** A copy of the market with each record as the holdings of a fund that has none; what was added, kept or refused. */
export function withRecords(market, records) {
  const assets = new Map(market.assets.map(a => [a.symbol, a]));
  const added = [], kept = [], missing = [], refused = {};
  for (const [symbol, record] of Object.entries(records)) {
    const asset = assets.get(symbol);
    if (!asset) missing.push(symbol);
    else if (record.error) refused[symbol] = record.error;
    else if (asset.type !== "etf") refused[symbol] = `not an ETF in the market: ${asset.type}`;
    else if (asset.holdings) kept.push(symbol);
    else added.push(symbol);
  }
  return { market: { ...market, assets: market.assets.map(a => added.includes(a.symbol) ? { ...a, holdings: records[a.symbol] } : a) },
    added: added.sort(), kept: kept.sort(), missing: missing.sort(), refused };
}

/** Records first observed after an information date, by the engine's New York calendar: adding them would be look-ahead. */
export const observedAfter = (records, informationAsOf) => Object.entries(records)
  .filter(([, r]) => !r.error && !(observationDate(r.observed_at) <= informationAsOf)).map(([symbol]) => symbol).sort();

/** Days from a holdings date to an information date. */
export const ageDays = (asOf, informationAsOf) => (Date.parse(informationAsOf) - Date.parse(asOf)) / 86400000;

/** A request's settings on a market. */
function request(kind, market, volatility, seed = null) {
  const preset = kind === "reference" ? referenceRequest({ ...market, volatility }) : pageDefaultRequest(market, volatility);
  if (kind === "reference" && seed !== null) preset.settings.seed = seed;
  return preset;
}

/** The engine's preparation of a request, with the forecasts it can count in a fund's holdings. */
function prepare(kind, market, volatility) {
  const preset = request(kind, market, volatility), rules = { ...DEFAULT_COMPOSITION_RULES };
  const x = prepareComposition(kind === "reference" ? market : { ...market, volatility }, preset.settings, preset.overrides, rules);
  const lookup = constituentForecasts(market.assets, { asOf: x.asOf, informationAsOf: x.informationAsOf,
    research: preset.settings.research || {} }, preset.overrides);
  return { x, covered: asset => coveredWeight(asset, lookup, x.informationAsOf) };
}

const sampleOf = x => x.assets.map(a => a.symbol).filter(s => s !== "CASH").sort();
const round = (value, digits = 6) => value === null ? null : Math.round(value * 10 ** digits) / 10 ** digits;

/** For each added fund and request: its holdings, whether the engine can use them, and what it does before and after. */
export function fundTable(kind, market, volatility, records) {
  const { market: after, added } = withRecords(market, records);
  const b = prepare(kind, market, volatility), a = prepare(kind, after, volatility);
  const before = statuses(b.x), now = statuses(a.x);
  return {
    information_as_of: a.x.informationAsOf,
    sample_added: sampleOf(a.x).filter(s => !sampleOf(b.x).includes(s)),
    sample_removed: sampleOf(b.x).filter(s => !sampleOf(a.x).includes(s)),
    funds: added.map(symbol => {
      const asset = after.assets.find(x => x.symbol === symbol), h = asset.holdings, i = a.x.assets.findIndex(x => x.symbol === symbol);
      const anchor = i >= 0 ? a.x.anchors[i] : null;
      return { symbol, class: economicClass(asset), source_layer: h.source_layer, as_of: h.as_of, observed_at: h.observed_at,
        age_days: ageDays(h.as_of, a.x.informationAsOf), age_at_cuts: Object.fromEntries(CUTS.map(c => [c, ageDays(h.as_of, c)])), usable: !!actualHoldings(asset, a.x.informationAsOf, a.x.informationAsOf),
        covered_weight: round(a.covered(asset)), before: before.get(symbol) ?? null, after: now.get(symbol) ?? null,
        anchor: anchor ? { annual: round(anchor.annual), low: round(anchor.low), high: round(anchor.high), source: anchor.source } : null };
    }),
  };
}

function compute({ kind, seed, added, records, marketCommit, volatilityCommit }) {
  const raw = show(marketCommit, "dist/data/market.json"), volatility = show(volatilityCommit, "dist/data/volatility.json");
  const market = added ? withRecords(raw, records).market : raw, rules = { ...DEFAULT_COMPOSITION_RULES };
  const preset = request(kind, market, volatility, seed);
  const model = kind === "reference" ? composeMultiStart(market, preset.settings, preset.overrides, rules, SEARCH)
    : pageDefaultProposal(market, volatility, { ...preset, rules });
  return { kind, seed: preset.settings.seed, added, status: model.status, positions: sorted(model.positions || []) };
}

const key = positions => positions.map(p => `${p.symbol}:${p.weight.toFixed(6)}`).join(" ");

/** Each seed's run with the added records against its run without them, and the portfolios no unchanged run gives. */
export function compare(runs, added) {
  const out = {};
  for (const kind of KINDS) {
    const own = runs.filter(r => r.kind === kind);
    const seeds = [...new Set(own.map(r => r.seed))];
    const bases = new Set(own.filter(r => !r.added).map(r => key(r.positions)));
    const rows = seeds.map(seed => {
      const base = own.find(r => r.seed === seed && !r.added), next = own.find(r => r.seed === seed && r.added);
      const move = turnover(base.positions, next.positions);
      return { seed, base: base.positions, with_records: next.positions, status: next.status, turnover_vs_base: move,
        holds_added: next.positions.map(p => p.symbol).filter(s => added.includes(s)),
        portfolio_no_base_gives: move > TOLERANCE && !bases.has(key(next.positions)) };
    });
    const moved = rows.filter(r => r.turnover_vs_base > TOLERANCE).length;
    out[kind] = { seeds: rows, moved_by: moved === rows.length ? "every_seed" : moved ? "some_seeds" : "no_seed",
      distinct_bases: bases.size };
  }
  return out;
}

async function main(output, dir, date = null, workers = "4") {
  if (!output || !dir) throw Error("usage: node scripts/holdings_addition_audit.mjs <output.json> <responses-dir> [date] [workers]");
  const { seal, marketCommit, volatilityCommit, seed } = sealedInputs(date);
  if (seed !== SEEDS[0]) throw Error(`sealed seed ${seed} is not the first convergence seed ${SEEDS[0]}`);
  const market = show(marketCommit, "dist/data/market.json"), volatility = show(volatilityCommit, "dist/data/volatility.json");
  const records = holdingsRecords(dir, market.price_as_of);
  for (const kind of KINDS) {
    const info = request(kind, market, volatility).settings.informationAsOf, late = observedAfter(records, info);
    if (late.length) throw Error(`${late.join(" ")} first observed after the ${kind} information date ${info}: adding them would be look-ahead`);
  }
  const { added, kept, missing, refused } = withRecords(market, records);
  if (!added.length) throw Error("no fund without holdings to add a record to");
  const funds = Object.fromEntries(KINDS.map(kind => [kind, fundTable(kind, market, volatility, records)]));
  const jobs = [...SEEDS.flatMap(s => [false, true].map(a => ({ kind: "reference", seed: s, added: a }))),
    ...[false, true].map(a => ({ kind: "web-default", seed: null, added: a }))]
    .map(j => ({ ...j, records, marketCommit, volatilityCommit }));
  const runs = (await pool(HERE, jobs, workers)).map(({ seconds, ...r }) => r);
  const sealedBase = runs.find(r => r.kind === "reference" && r.seed === seed && !r.added);
  const result = {
    schema: "holdings-addition-v1", research_only: true, frozen_inputs: true,
    question: "What would the engine do on a sealed day if the collector had also asked its source for the holdings of the equity funds it leaves out?",
    ...inputFields(seal, seed, marketCommit, volatilityCommit),
    responses: dir, responses_manifest_sha256: createHash("sha256").update(readFileSync(resolve(ROOT, dir, "manifest.json"))).digest("hex"),
    price_cut: market.price_as_of, cuts: CUTS,
    holdings_max_age_days: HOLDINGS_MAX_AGE_DAYS, holdings_anchor_min_coverage: HOLDINGS_ANCHOR_MIN_COVERAGE,
    seeds: SEEDS, search: SEARCH,
    records: { added, kept, missing, refused },
    funds,
    base_reproduces_sealed: turnover(sorted(seal.positions), sealedBase.positions) < TOLERANCE,
    comparison: compare(runs, added),
    runs,
    limits: "One observation of the source for these funds, made before the sealed day's close; the collector would observe them after it and could get a newer date. The reruns keep the sealed day's prices, forecasts, other holdings and seeds, so they isolate the added records, at the sealed search budget. Only the two requests of the census: a mandate open to other countries would also use the international and global funds. The covered weight counts the stocks with their own forecast on that day; which stocks have one is not changed. It measures what the engine would do with these records, not whether the anchors they give forecast returns.",
  };
  writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify({ base_reproduces_sealed: result.base_reproduces_sealed, records: result.records,
    funds: Object.fromEntries(KINDS.map(k => [k, funds[k].funds.map(f => `${f.symbol} ${f.usable ? "" : "unusable "}${f.covered_weight} ${f.before?.status}->${f.after?.status}`)])),
    comparison: Object.fromEntries(KINDS.map(k => [k, [result.comparison[k].moved_by, ...result.comparison[k].seeds.map(s =>
      `${s.seed} ${Math.round(s.turnover_vs_base * 100)}% ${s.with_records.map(p => `${p.symbol}:${Math.round(p.weight * 100)}`).join(" ")}`)]])) }));
}

if (!isMainThread && workerData?.module === HERE) parentPort.on("message", job => parentPort.postMessage(compute(job)));
else if (isMainThread && process.argv[1] && resolve(process.argv[1]) === HERE) await main(...process.argv.slice(2));
