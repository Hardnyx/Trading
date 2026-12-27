/** Which fund holdings the coming month-end captures will not use, and what that does. Research only.
 *
 * docs/pendientes.md item 18: the engine uses a fund's holdings only while they are at most
 * HOLDINGS_MAX_AGE_DAYS old at the information date (actualHoldings in economic-exposure.mjs).
 * Eleven equity funds get theirs from SEC N-PORT reports, which become public quarterly, 60 days
 * after the quarter ends, so they are between about 60 and 150 days old; three more (QQQ, RSP and
 * SPLV) keep an October record because their provider now serves an older N-PORT one. From the
 * market of the proposal sealed under this engine version on a date (read back from Git by its
 * SHA-256, as in scripts/cap_sensitivity_audit.mjs), this lists, for each of the next month-end
 * cuts, the funds whose holdings would be too old by then if no newer record arrived. It then
 * reruns the sealed proposal and the page's default on that day's inputs with exactly those
 * holdings expired: their date is moved past the limit, so actualHoldings drops them as it will on
 * the cut. Everything else, the seed and the search stay as sealed. Nothing is sealed, scored or
 * changed.
 *
 *   node scripts/holdings_expiry_audit.mjs <output.json> [date] [workers]
 */
import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { isMainThread, parentPort, workerData } from "node:worker_threads";
import { referenceRequest } from "../dist/assets/js/reference-preset.mjs?v=0.35.0";
import { composeMultiStart, prepareComposition, DEFAULT_COMPOSITION_RULES } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { HOLDINGS_MAX_AGE_DAYS } from "../dist/assets/js/economic-exposure.mjs?v=0.35.0";
import { pageDefaultRequest, pageDefaultProposal } from "./page_default_request.mjs";
import { inputFields, KINDS, runJobs, sealedInputs, sorted } from "./cap_sensitivity_audit.mjs";
import { SEARCH, turnover } from "./seal_stability_audit.mjs";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
/** The next four month-end cuts of the v3 captures (docs/protocolo-confirmacion-integral-v3.md). */
export const CUTS = ["2026-12-31", "2027-01-29", "2027-02-26", "2027-03-31"];
const DAY = 86400000;
const show = (commit, path) => JSON.parse(execFileSync("git", ["show", `${commit}:${path}`], { cwd: ROOT, maxBuffer: 1 << 30 }));

/** Days from a holdings date to a cut. */
export const ageAt = (asOf, cut) => (Date.parse(cut) - Date.parse(asOf)) / DAY;

/** Funds whose holdings are older than the limit at a cut, if no newer record arrives. */
export function expiredAt(holdings, cut, limit = HOLDINGS_MAX_AGE_DAYS) {
  return holdings.filter(h => ageAt(h.as_of, cut) > limit).map(h => h.symbol).sort();
}

/** A copy of the market in which these funds' holdings are just past the limit at the information date. */
export function expire(market, symbols, informationAsOf, limit = HOLDINGS_MAX_AGE_DAYS) {
  const date = new Date(Date.parse(informationAsOf) - (limit + 1) * DAY).toISOString().slice(0, 10);
  return { ...market, assets: market.assets.map(a => symbols.includes(a.symbol) ? { ...a, holdings: { ...a.holdings, as_of: date } } : a) };
}

/** Why the engine leaves each watched fund out of what it studies, if it does. */
const reasons = (x, watch) => Object.fromEntries(watch.map(s => [s, x.excluded?.find(e => e.symbol === s)?.reason ?? null]));

function compute({ kind, rule, value, symbols, watch, seed, marketCommit, volatilityCommit }) {
  const raw = show(marketCommit, "dist/data/market.json"), volatility = show(volatilityCommit, "dist/data/volatility.json");
  const rules = { ...DEFAULT_COMPOSITION_RULES };
  if (kind === "reference") {
    const preset = referenceRequest({ ...raw, volatility });
    preset.settings.seed = seed;
    const market = expire(raw, symbols, preset.settings.informationAsOf);
    const model = composeMultiStart(market, preset.settings, preset.overrides, rules, SEARCH);
    const x = prepareComposition(market, preset.settings, preset.overrides, rules);
    return { kind, rule, value, status: model.status, positions: sorted(model.positions || []), excluded: reasons(x, watch),
      sample: x.assets.map(a => a.symbol).filter(s => s !== "CASH").sort(), information_as_of: preset.settings.informationAsOf };
  }
  const preset = pageDefaultRequest(raw, volatility);
  const market = expire(raw, symbols, preset.settings.informationAsOf);
  const model = pageDefaultProposal(market, volatility, { ...preset, rules });
  const x = prepareComposition({ ...market, volatility }, preset.settings, preset.overrides, rules);
  return { kind, rule, value, status: model.status, positions: sorted(model.positions || []), excluded: reasons(x, watch),
    sample: x.assets.map(a => a.symbol).filter(s => s !== "CASH").sort(), information_as_of: preset.settings.informationAsOf };
}

async function main(output, date = null, workers = "4") {
  const { seal, marketCommit, volatilityCommit, seed } = sealedInputs(date);
  const market = show(marketCommit, "dist/data/market.json");
  const holdings = market.assets.filter(a => a.holdings?.as_of)
    .map(a => ({ symbol: a.symbol, as_of: a.holdings.as_of, source_layer: a.holdings.source_layer ?? null }))
    .sort((a, b) => a.as_of.localeCompare(b.as_of) || a.symbol.localeCompare(b.symbol));
  const scenarios = CUTS.map(cut => ({ cut, expired: expiredAt(holdings, cut) }));
  const jobs = KINDS.flatMap(kind => [{ kind, rule: null, value: null, symbols: [] },
    ...scenarios.map(s => ({ kind, rule: "cut", value: s.cut, symbols: s.expired }))])
    .map(j => ({ ...j, watch: scenarios.at(-1).expired, seed, marketCommit, volatilityCommit }));
  const find = await runJobs(jobs, workers, HERE);
  const runs = jobs.map(j => {
    const r = find(j.kind, j.rule, j.value), base = find(j.kind, null, null);
    const held = r.positions.map(p => p.symbol);
    return { kind: j.kind, cut: j.value, expired: j.symbols, status: r.status, positions: r.positions,
      turnover_vs_base: turnover(base.positions, r.positions), information_as_of: r.information_as_of, excluded: r.excluded,
      sample_removed: base.sample.filter(s => !r.sample.includes(s)), sample_added: r.sample.filter(s => !base.sample.includes(s)),
      expired_in_base_sample: j.symbols.filter(s => base.sample.includes(s)), expired_held_by_base: j.symbols.filter(s => base.positions.some(p => p.symbol === s)),
      held_expired: held.filter(s => j.symbols.includes(s)) };
  });
  const base = runs.find(r => r.kind === "reference" && r.cut === null);
  const result = {
    schema: "holdings-expiry-v1", research_only: true, frozen_inputs: true,
    question: "Which fund holdings will be too old for the engine at the next month-end cuts if no newer record arrives, and what does expiring them do to the proposals of the sealed day?",
    ...inputFields(seal, seed, marketCommit, volatilityCommit),
    holdings_max_age_days: HOLDINGS_MAX_AGE_DAYS, cuts: CUTS,
    holdings: holdings.map(h => ({ ...h, age_at_cuts: Object.fromEntries(CUTS.map(c => [c, ageAt(h.as_of, c)])) })),
    scenarios,
    base_reproduces_sealed: turnover(sorted(seal.positions), base.positions) < 1e-9,
    runs,
    limits: "Holdings dates frozen at the sealed day: a provider that publishes a newer record before a cut keeps that fund's holdings. The reruns use the sealed day's prices, forecasts and seed, so they isolate the expired holdings, not what the cut will propose. One seed per request.",
  };
  writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify({ base_reproduces_sealed: result.base_reproduces_sealed, scenarios,
    runs: runs.map(r => [r.kind, r.cut, r.status, Math.round(r.turnover_vs_base * 100), r.positions.map(p => `${p.symbol}:${Math.round(p.weight * 100)}`).join(" "),
      r.sample_removed.join(" "), r.sample_added.join(" ")]) }));
}

if (!isMainThread && workerData?.module === HERE) parentPort.on("message", job => parentPort.postMessage(compute(job)));
else if (isMainThread && process.argv[1] && resolve(process.argv[1]) === HERE) await main(...process.argv.slice(2));
