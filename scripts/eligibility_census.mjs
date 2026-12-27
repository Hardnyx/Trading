/** What the engine can buy on a sealed day, and why it cannot buy the rest. Research only.
 *
 * docs/pendientes.md items 3 and 18: an asset enters a proposal only if the mandate admits it and
 * the engine can ground an expected return for it: a bond profile for a bond fund, holdings usable
 * at the information date or an issuer valuation for an equity fund, or the stock's own forecast.
 * From the market of the proposal sealed under this engine version on a date (read back from Git
 * by its SHA-256, as in scripts/cap_sensitivity_audit.mjs), this runs the engine's own preparation
 * of both requests, the sealed reference and the page's default, and lists for each asset its
 * economic class, the anchors it carries and what the engine does with it: studies it, keeps it
 * eligible outside the studied sample, or excludes it, with the engine's reason. An equity fund
 * gets a holdings anchor only if at least 70 % of its usable holdings are stocks with their own
 * forecast, so the census also follows that covered weight for every equity fund on each day
 * sealed under this engine version, with the assets whose price is not from that day's session,
 * which the engine excludes. The same list is given for every market published from midnight UTC
 * of the day before the first of those days, with the markets whose session is older than that of
 * a market published before them. No search runs; nothing is sealed, scored or changed.
 *
 *   node scripts/eligibility_census.mjs <output.json> [date]
 */
import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { referenceRequest } from "../dist/assets/js/reference-preset.mjs?v=0.35.0";
import { prepareComposition, DEFAULT_COMPOSITION_RULES } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { actualHoldings, economicClass } from "../dist/assets/js/economic-exposure.mjs?v=0.35.0";
import { constituentForecasts, HOLDINGS_ANCHOR_MIN_COVERAGE } from "../dist/assets/js/return-model.mjs?v=0.35.0";
import { pageDefaultRequest } from "./page_default_request.mjs";
import { inputFields, KINDS, sealedInputs } from "./cap_sensitivity_audit.mjs";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
const show = (commit, path) => JSON.parse(execFileSync("git", ["show", `${commit}:${path}`], { cwd: ROOT, maxBuffer: 1 << 30 }));

/** What the engine does with each asset of a prepared request: studied, comparison, eligible or excluded. */
export function statuses(x) {
  const out = new Map();
  x.assets.forEach((a, i) => { if (a.symbol !== "CASH") out.set(a.symbol, { status: x.buyAllowed[i] ? "studied" : "comparison", reason: null }); });
  for (const symbol of x.selection.outsideSample) out.set(symbol, { status: "eligible", reason: null });
  for (const e of x.excluded) out.set(e.symbol, { status: "excluded", reason: e.reason });
  return out;
}

/** The part of an exclusion reason before its explanation. */
export const reasonKind = reason => reason == null ? null : reason.split(":")[0].replace(/\.$/, "");

/** Counts by economic class and by what the engine does, and by exclusion reason. */
export function tally(rows, kind) {
  const byClass = {}, byReason = {};
  for (const r of rows) {
    const s = r.engine[kind];
    byClass[r.class] ??= { studied: 0, comparison: 0, eligible: 0, excluded: 0 };
    byClass[r.class][s.status]++;
    if (s.status === "excluded") byReason[reasonKind(s.reason)] = (byReason[reasonKind(s.reason)] ?? 0) + 1;
  }
  return { by_class: byClass, by_reason: byReason };
}

/** Weight of a fund's usable holdings in stocks with their own forecast, as holdingsAnchor counts it. */
export function coveredWeight(asset, lookup, informationAsOf) {
  const h = asset.type === "etf" ? actualHoldings(asset, informationAsOf, informationAsOf) : null;
  if (!h) return null;
  return h.positions.reduce((s, p) => s + (p.weight > 0 && p.symbol !== asset.symbol && lookup(p.symbol) ? p.weight : 0), 0);
}

function prepared(kind, market, volatility) {
  const rules = { ...DEFAULT_COMPOSITION_RULES };
  const preset = kind === "reference" ? referenceRequest({ ...market, volatility }) : pageDefaultRequest(market, volatility);
  const x = prepareComposition(kind === "reference" ? market : { ...market, volatility }, preset.settings, preset.overrides, rules);
  const lookup = constituentForecasts(market.assets, { asOf: x.asOf, informationAsOf: x.informationAsOf,
    research: preset.settings.research || {} }, preset.overrides);
  return { x, covered: asset => coveredWeight(asset, lookup, x.informationAsOf) };
}

/** The assets whose price is not from the market's own session (cash aside), which the engine excludes. */
export const staleAssets = market => market.assets.filter(a => a.type !== "cash" && a.symbol !== "CASH" && a.price_date !== market.price_as_of)
  .map(a => a.symbol).sort();

/** Every market published from midnight UTC of a date, with its session, its stale assets and whether its session is
 *  older than that of a market published before it. Git reads a bare date as that day at the current time, so the
 *  midnight is explicit and the list is the same at any hour. */
export function publishedMarkets(since, root = ROOT) {
  let latest = "";
  return execFileSync("git", ["log", "--reverse", "--format=%H", `--since=${since}T00:00:00Z`, "--", "dist/data/market.json"],
    { cwd: root, encoding: "utf8" })
    .split("\n").filter(Boolean).map(commit => {
      const m = JSON.parse(execFileSync("git", ["show", `${commit}:dist/data/market.json`], { cwd: root, maxBuffer: 1 << 30 }));
      const behind = latest > m.price_as_of ? latest : null;
      if (m.price_as_of > latest) latest = m.price_as_of;
      return { commit, generated_at: m.generated_at, price_as_of: m.price_as_of, assets: m.assets.length, stale: staleAssets(m),
        behind_session: behind };
    });
}

/** Each equity fund's covered weight on every day sealed under this engine version, with the reference request. */
function coverageByDay(sealed) {
  return sealed.map(s => {
    const { marketCommit, volatilityCommit } = sealedInputs(s.date);
    const market = show(marketCommit, "dist/data/market.json"), volatility = show(volatilityCommit, "dist/data/volatility.json");
    const preset = referenceRequest({ ...market, volatility });
    const lookup = constituentForecasts(market.assets, { asOf: market.price_as_of, informationAsOf: preset.settings.informationAsOf,
      research: preset.settings.research || {} }, preset.overrides);
    const covered = Object.fromEntries(market.assets.filter(a => a.type === "etf" && economicClass(a) === "us-equity")
      .map(a => [a.symbol, coveredWeight(a, lookup, preset.settings.informationAsOf)]).filter(([, w]) => w !== null));
    return { date: s.date, market_commit: marketCommit, information_as_of: preset.settings.informationAsOf, stale: staleAssets(market),
      sealed: s.positions.map(p => p.symbol).sort(), covered };
  });
}

/** For each fund, its lowest and highest covered weight and the days it reached the threshold. */
export function coverageRange(days, threshold = HOLDINGS_ANCHOR_MIN_COVERAGE) {
  const funds = [...new Set(days.flatMap(d => Object.keys(d.covered)))].sort();
  return Object.fromEntries(funds.map(f => {
    const values = days.map(d => d.covered[f]).filter(w => w != null);
    return [f, { days: values.length, min: Math.min(...values), max: Math.max(...values), at_least_threshold: values.filter(w => w >= threshold).length }];
  }));
}

async function main(output, date = null) {
  const { sealed, seal, marketCommit, volatilityCommit, seed } = sealedInputs(date);
  const market = show(marketCommit, "dist/data/market.json"), volatility = show(volatilityCommit, "dist/data/volatility.json");
  const prep = Object.fromEntries(KINDS.map(kind => [kind, prepared(kind, market, volatility)]));
  const runs = Object.fromEntries(KINDS.map(kind => [kind, prep[kind].x]));
  const status = Object.fromEntries(KINDS.map(kind => [kind, statuses(runs[kind])]));
  const info = runs.reference.informationAsOf;
  if (KINDS.some(kind => runs[kind].informationAsOf !== info)) throw Error("the two requests use different information dates");
  const rows = market.assets.filter(a => a.type !== "cash" && a.symbol !== "CASH").map(a => ({
    symbol: a.symbol, name: a.name ?? null, type: a.type, class: economicClass(a), sector: a.sector ?? null,
    holdings_as_of: a.holdings?.as_of ?? null,
    holdings_usable: a.type === "etf" ? !!actualHoldings(a, info, info) : null,
    holdings_covered: Object.fromEntries(KINDS.map(kind => [kind, prep[kind].covered(a)])),
    bond_profile_date: a.bond_profile?.date ?? null, equity_valuation_date: a.equity_valuation?.date ?? null,
    engine: Object.fromEntries(KINDS.map(kind => [kind, status[kind].get(a.symbol) ?? { status: "missing", reason: null }])),
  }));
  const days = coverageByDay(sealed.filter(s => s.date <= seal.date));
  const since = new Date(Date.parse(days[0].date) - 86400000).toISOString().slice(0, 10), published = publishedMarkets(since);
  const result = {
    schema: "eligibility-census-v1", research_only: true, frozen_inputs: true,
    question: "On the sealed day, which assets can the engine buy, which does it study, and why does it exclude the rest?",
    ...inputFields(seal, seed, marketCommit, volatilityCommit),
    information_as_of: Object.fromEntries(KINDS.map(kind => [kind, runs[kind].informationAsOf])),
    holdings_anchor_min_coverage: HOLDINGS_ANCHOR_MIN_COVERAGE,
    summary: Object.fromEntries(KINDS.map(kind => [kind, tally(rows, kind)])),
    assets: rows,
    coverage_by_day: days, coverage_range: coverageRange(days),
    published_since: since, published_markets: published,
    limits: "One day. What the engine can buy changes with the data each refresh brings: a fund gains or loses a profile, holdings or a valuation. The census says what the engine does, not what it should be able to buy.",
  };
  writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify({ information_as_of: result.information_as_of, summary: result.summary,
    stale_days: days.filter(d => d.stale.length).map(d => [d.date, d.stale.length]),
    stale_markets: published.filter(m => m.stale.length).map(m => [m.generated_at, m.price_as_of, m.stale.length]), markets: published.length }));
}

if (process.argv[1] && resolve(process.argv[1]) === HERE) await main(...process.argv.slice(2));
