/** Frozen-input audit of one collector data change: a TTM EPS whose components mix per-share bases.
 * Research only.
 *
 * Since 26-dic-2026 scripts/refresh_data.py blocks a TTM EPS whose components were filed on both
 * sides of a change of cover-page shares that the price provider does not list as a split
 * (eps_share_basis_problem; HON in 2026). This audit applies that rule, through the Python function
 * itself, to the frozen inputs of every daily proposal sealed under the current engine version and of
 * every monthly stock signal, and computes both again with their sealed seeds, with and without the
 * rule. Code, seeds and the rest of each snapshot are the same in both runs, so a difference between
 * them is the data change, carried through the search. How much the same proposals move with another
 * seed is in docs/auditorias/estabilidad-propuesta-sellada-2026-12-24.json. Nothing is sealed, scored
 * or rewritten.
 *
 *   node scripts/share_basis_audit.mjs <output.json> [last-date] [workers]
 */
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { Worker, isMainThread, parentPort, workerData } from "node:worker_threads";
import { referenceRequest, REFERENCE_ID } from "../dist/assets/js/reference-preset.mjs?v=0.35.0";
import { composeMultiStart } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { MODEL_VERSION } from "../dist/assets/js/policy.mjs?v=0.35.0";
import { SEARCH, turnover } from "./seal_stability_audit.mjs";
import { fromMidnight } from "./sealed_inputs.mjs";
import { buildSignalForecast, rankCorrelation } from "./signal_ledger.mjs";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
export const FLAG = "eps_share_basis_change_unlisted";
const MARKET = "dist/data/market.json", VOLATILITY = "dist/data/volatility.json";
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const git = args => execFileSync("git", args, { cwd: ROOT, maxBuffer: 1 << 30 });
const show = (commit, path) => git(["show", `${commit}:${path}`]);

/** The stocks the collector's rule blocks in a snapshot, decided by the Python function itself. */
export function blockedBy(marketBytes) {
  const program = [
    "import json, sys",
    `sys.path.insert(0, ${JSON.stringify(resolve(ROOT, "scripts"))})`,
    "import refresh_data",
    "market = json.load(sys.stdin)",
    "blocked = {}",
    "for asset in market['assets']:",
    "    if asset.get('type') == 'stock' and asset.get('financials'):",
    "        message = refresh_data.eps_share_basis_problem(asset, market['price_as_of'])",
    "        if message:",
    "            blocked[asset['symbol']] = message",
    "print(json.dumps(blocked))"].join("\n");
  return JSON.parse(execFileSync("python3", ["-I", "-c", program], { cwd: ROOT, input: marketBytes, maxBuffer: 1 << 30,
    env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" } }));
}

/** The snapshot as the collector writes it under the rule: the value kept aside, flagged and reported. */
export function applyBlock(market, blocked) {
  const copy = structuredClone(market);
  for (const asset of copy.assets) {
    if (!blocked[asset.symbol]) continue;
    asset.financials.eps_unverified = asset.financials.eps;
    asset.financials.eps = null;
    asset.quality_flags = [...(asset.quality_flags || []), FLAG];
  }
  copy.errors = [...(copy.errors || []), ...Object.values(blocked)];
  return copy;
}

/** Every committed version of a file between two dates, by the SHA-256 of its bytes. */
export function versions(path, since, until) {
  const found = new Map();
  const range = [`--since=${fromMidnight(since)}`, ...(until ? [`--until=${fromMidnight(until)}`] : [])];
  for (const commit of git(["log", "--format=%H", ...range, "--", path]).toString().split("\n").filter(Boolean)) {
    const digest = sha(show(commit, path));
    if (!found.has(digest)) found.set(digest, commit);
  }
  return found;
}

function compute({ date, seed, marketCommit, volatilityCommit, blocked }) {
  const raw = JSON.parse(show(marketCommit, MARKET));
  const market = blocked ? applyBlock(raw, blocked) : raw;
  const volatility = JSON.parse(show(volatilityCommit, VOLATILITY));
  const preset = referenceRequest({ ...market, volatility });
  preset.settings.seed = seed;
  const model = composeMultiStart(market, preset.settings, preset.overrides, preset.rules, SEARCH);
  return { date, blocked: Boolean(blocked), status: model.status,
    positions: (model.positions || []).map(p => ({ symbol: p.symbol, weight: p.weight })) };
}

const KEYS = ["raw_signal", "score", "annual_return_anchor", "zero_ic_annual_anchor"];

/** One monthly signal: the seal again from its own snapshot, then with the rule. */
function signalCase(file) {
  const seal = JSON.parse(gunzipSync(readFileSync(file)).toString());
  const day = seal.market_collected_at.slice(0, 10);
  const shift = (d, n) => new Date(Date.parse(d + "T00:00:00Z") + n * 864e5).toISOString().slice(0, 10);
  let marketCommit, market, bytes;
  for (const commit of versions(MARKET, shift(day, -1), shift(day, 2)).values()) {
    const candidate = show(commit, MARKET), parsed = JSON.parse(candidate);
    if (parsed.generated_at === seal.market_collected_at) { marketCommit = commit; market = parsed; bytes = candidate; break; }
  }
  if (!market) return { month: seal.month, status: "snapshot not found in Git" };
  let volatility;
  for (const commit of versions(VOLATILITY, shift(day, -1), shift(day, 2)).values()) {
    const parsed = JSON.parse(show(commit, VOLATILITY));
    if (parsed.source_market_generated_at === seal.market_collected_at && parsed.as_of === seal.input_price_as_of) { volatility = parsed; break; }
  }
  if (!volatility) return { month: seal.month, market_commit: marketCommit, status: "volatility calibration not found in Git" };
  const blocked = blockedBy(bytes);
  const rows = forecast => new Map(forecast.rows.map(r => [r.symbol, r]));
  const sealed = rows(seal), before = rows(buildSignalForecast(market, volatility, seal.issued_at)),
    after = rows(buildSignalForecast(applyBlock(market, blocked), volatility, seal.issued_at));
  const same = (a, b) => a?.status === b?.status && KEYS.every(k => a?.[k] === b?.[k]);
  const reproduced = [...sealed.keys()].every(s => same(sealed.get(s), before.get(s)));
  const changed = [...before.keys()].filter(s => !same(before.get(s), after.get(s)));
  const largest = Object.fromEntries(KEYS.map(k => [k, Math.max(0, ...[...before.keys()].filter(s => !blocked[s])
    .map(s => Math.abs((after.get(s)?.[k] ?? 0) - (before.get(s)?.[k] ?? 0))).filter(Number.isFinite))]));
  const others = [...before.keys()].filter(s => !blocked[s] && before.get(s).status === "sealed" && after.get(s)?.status === "sealed");
  const ranks = Object.fromEntries(["score", "annual_return_anchor"].map(k =>
    [k, rankCorrelation(others.map(s => before.get(s)[k]), others.map(s => after.get(s)[k]))]));
  const brief = r => r && { status: r.status, ...(r.status === "sealed"
    ? { raw_signal: r.raw_signal, score: r.score, earnings_yield: r.earnings_yield, effective_eps: r.effective_eps }
    : { reason: r.reason }) };
  return { month: seal.month, issued_at: seal.issued_at, cohort_id: seal.cohort_id, market_commit: marketCommit,
    sealed_stocks: [...sealed.values()].filter(r => r.status === "sealed").length,
    reproduced_with_current_code: reproduced, blocked: Object.keys(blocked),
    rows_changed: changed, largest_change_of_the_other_stocks: largest,
    rank_correlation_of_the_other_stocks: { stocks: others.length, ...ranks },
    blocked_rows: Object.fromEntries(Object.keys(blocked).map(s => [s, { sealed: brief(sealed.get(s)), with_rule: brief(after.get(s)) }])) };
}

async function main(output, last = "9999-12-31", workers = "4") {
  const sealed = readdirSync(resolve(ROOT, "data/forecasts")).filter(f => /^\d{4}-\d{2}-\d{2}\.json$/.test(f) && f.slice(0, 10) <= last)
    .sort().map(f => ({ date: f.slice(0, 10), ...JSON.parse(readFileSync(resolve(ROOT, "data/forecasts", f), "utf8")) }))
    .filter(s => s.engine_version === MODEL_VERSION);
  const markets = versions(MARKET, sealed[0].date), vols = versions(VOLATILITY, sealed[0].date);
  const days = sealed.map(s => ({ date: s.date, sealed: s.positions, seed: s.model_settings.seed,
    marketCommit: markets.get(s.market_sha256), volatilityCommit: vols.get(s.volatility_sha256) }));
  const missing = days.filter(d => !d.marketCommit || !d.volatilityCommit).map(d => d.date);
  if (missing.length) throw Error(`inputs not found in Git for ${missing.join(", ")}`);
  for (const d of days) d.blocked = blockedBy(show(d.marketCommit, MARKET));
  const jobs = days.flatMap(d => [{ date: d.date, seed: d.seed, marketCommit: d.marketCommit, volatilityCommit: d.volatilityCommit },
    ...(Object.keys(d.blocked).length ? [{ date: d.date, seed: d.seed, marketCommit: d.marketCommit,
      volatilityCommit: d.volatilityCommit, blocked: d.blocked }] : [])]);
  const results = [];
  let next = 0;
  await Promise.all(Array.from({ length: Number(workers) }, () => new Promise((done, fail) => {
    const worker = new Worker(HERE, { workerData: { module: HERE } });
    const feed = () => next < jobs.length ? worker.postMessage(jobs[next++]) : worker.terminate().then(done);
    worker.on("message", result => { results.push(result); feed(); }).on("error", fail);
    feed();
  })));
  const run = (date, blocked) => results.find(r => r.date === date && r.blocked === blocked);
  const rows = days.map(d => {
    const original = run(d.date, false), ruled = run(d.date, true) || original;
    return { date: d.date, market_commit: d.marketCommit, volatility_commit: d.volatilityCommit, blocked: Object.keys(d.blocked),
      sealed: d.sealed, rerun_sealed_seed: original.positions, reproduced: turnover(d.sealed, original.positions) < 1e-9,
      with_rule: ruled.positions, turnover_from_the_rule: turnover(original.positions, ruled.positions) };
  });
  const moved = rows.filter(r => r.turnover_from_the_rule > 1e-9);
  const noise = JSON.parse(readFileSync(resolve(ROOT, "docs/auditorias/estabilidad-propuesta-sellada-2026-12-24.json"), "utf8"));
  const signals = readdirSync(resolve(ROOT, "data/signal-validation/forecasts")).filter(f => f.endsWith(".json.gz")).sort()
    .map(f => signalCase(resolve(ROOT, "data/signal-validation/forecasts", f)));
  const result = {
    schema: "share-basis-data-change-audit-v1", research_only: true, frozen_inputs: true,
    change: "scripts/refresh_data.py eps_share_basis_problem, 26-dic-2026: a TTM EPS whose components were filed on both sides of an unlisted split-like change of cover-page shares is kept aside as eps_unverified and not valued",
    question: "With code, seeds and the rest of each frozen snapshot unchanged, what does the rule change in the sealed daily proposals and in the monthly stock signals?",
    engine_version: MODEL_VERSION, reference_request: REFERENCE_ID, search: SEARCH,
    proposals: { first_date: rows[0].date, last_date: rows.at(-1).date, days: rows.length,
      reproduced: rows.filter(r => r.reproduced).length,
      days_with_a_blocked_stock: rows.filter(r => r.blocked.length).length,
      blocked_symbols: [...new Set(rows.flatMap(r => r.blocked))].sort(),
      days_the_rule_moves: moved.length,
      mean_turnover_from_the_rule: rows.reduce((s, r) => s + r.turnover_from_the_rule, 0) / rows.length,
      for_comparison_same_day_other_seed: noise.same_day_other_seed, rows },
    signals,
    limits: "Each blocked list comes from the Python rule applied to the committed snapshot; the snapshot is otherwise the one the seal read. A proposal that moves under the rule moves through a different search path as well as a different HON input, so this run does not separate the two; the other-seed figures show how far the search alone moves the same days. The rule's own evidence (filed components, cover-page shares, net income) is the provider's current response, not a verified vintage. Software checks do not show that blocking improves any forecast.",
  };
  writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify({ proposals: { ...result.proposals, rows: undefined },
    signals: signals.map(s => ({ month: s.month, reproduced: s.reproduced_with_current_code, blocked: s.blocked, rows_changed: s.rows_changed })) }));
}

if (!isMainThread && workerData?.module === HERE) parentPort.on("message", job => parentPort.postMessage(compute(job)));
else if (isMainThread && process.argv[1] && resolve(process.argv[1]) === HERE) await main(...process.argv.slice(2));
