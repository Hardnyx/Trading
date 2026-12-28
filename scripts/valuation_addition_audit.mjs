/** What the engine would do with the issuer P/E of the iShares equity funds whose pages the refresh already reads. Research only.
 *
 * docs/pendientes.md item 2: scripts/equity_valuation.py reads the issuer P/E of five iShares funds and VTI (VALUATION_URLS),
 * and an equity fund without a holdings anchor gets an expected return only from such a valuation. The refresh
 * already downloads the product pages of 34 iShares funds for their distributions (scripts/issuer_page_distributions.py),
 * and scripts/ishares_profile_page_audit.py archived what the engine's own valuation reader returns for copies of
 * them saved on a sealed day (docs/auditorias/paginas-ishares-2026-12-24.json). On the frozen inputs of the proposal
 * sealed that day (read back from Git by its SHA-256, as in scripts/cap_sensitivity_audit.mjs), this adds those
 * readings as the equity_valuation of the funds that have none, except IWM, whose issuer P/E leaves out the
 * companies with losses, and lists for each one what the engine does with it before and after, with the anchor
 * it gets if it studies it. It then reruns the sealed proposal with each of the four seeds of
 * scripts/search_convergence_audit.mjs, and the page's default with its own, with and without the added readings,
 * so that the change they make can be told apart from the search's (compare() of scripts/holdings_addition_audit.mjs).
 * Everything else stays as sealed. Nothing is sealed, scored or changed.
 *
 * It reads in the same way the P/E of the Vanguard equity funds that scripts/vanguard_profile_page_audit.py archived
 * from the investor pages the refresh reads for their distributions (docs/auditorias/paginas-vanguard-2026-12-24.json),
 * with the expense ratio the same page states; the engine already reads VTI's from the advisors page.
 *
 *   node scripts/valuation_addition_audit.mjs <output.json> <page-record.json> [workers]
 */
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { isMainThread, parentPort, workerData } from "node:worker_threads";
import { referenceRequest } from "../dist/assets/js/reference-preset.mjs?v=0.35.0";
import { composeMultiStart, prepareComposition, DEFAULT_COMPOSITION_RULES } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { economicClass } from "../dist/assets/js/economic-exposure.mjs?v=0.35.0";
import { observationDate } from "../dist/assets/js/observation.mjs?v=0.35.0";
import { VALUATION_MAX_AGE_DAYS } from "../dist/assets/js/return-model.mjs?v=0.35.0";
import { pageDefaultRequest, pageDefaultProposal } from "./page_default_request.mjs";
import { pool } from "./assumption_seed_audit.mjs";
import { inputFields, KINDS, sealedInputs, sorted } from "./cap_sensitivity_audit.mjs";
import { statuses } from "./eligibility_census.mjs";
import { compare } from "./holdings_addition_audit.mjs";
import { SEEDS } from "./search_convergence_audit.mjs";
import { SEARCH, turnover } from "./seal_stability_audit.mjs";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
const TOLERANCE = 1e-9;
/** Funds left out before any run, with the reason the repository already gives for not reading their P/E. */
export const LEFT_OUT = { IWM: "the issuer P/E leaves out the companies with losses, about 40 % of the Russell 2000 (docs/pendientes.md item 2)" };
const show = (commit, path) => JSON.parse(execFileSync("git", ["show", `${commit}:${path}`], { cwd: ROOT, maxBuffer: 1 << 30 }));

/** What each archived page record is, and how the audit words its question and limits for it. */
export const RECORDS = {
  "ishares-product-page-fields-v1": { issuer: "iShares",
    reads: "the five it reads" },
  "vanguard-profile-page-fields-v1": { issuer: "Vanguard",
    reads: "VTI's, which it reads with two decimals from the advisors page (these pages give one)" },
};

/** The page readings of a record, as the valuation the collector would write for each fund. */
function readings(record) {
  if (record.schema === "vanguard-profile-page-fields-v1")
    return record.funds.filter(f => f.kind === "equity" && f.price_earnings).map(f => [f.symbol, {
      priceEarnings: f.price_earnings.value, date: f.price_earnings.date, expenseRatio: f.expense_ratio.value,
      expense_date: f.expense_ratio.date, issuer: "Vanguard", source_url: f.url, observed_at: f.saved_at, source_sha256: f.sha256 }]);
  if (record.schema !== "ishares-product-page-fields-v1") throw Error(`unknown page record ${record.schema}`);
  return record.funds.filter(f => f.valuation.accepted && !f.engine_reads_valuation).map(f => {
    const { priceEarnings, date, expenseRatio } = f.valuation;
    return [f.symbol, { priceEarnings, date, expenseRatio, source_url: f.url, observed_at: f.saved_at, source_sha256: f.sha256 }];
  });
}

/** The valuations the collector would write from the archived page readings the engine does not use yet. */
export function valuations(record) {
  const out = {}, left = {};
  for (const [symbol, valuation] of readings(record)) {
    if (LEFT_OUT[symbol]) left[symbol] = LEFT_OUT[symbol];
    else out[symbol] = valuation;
  }
  return { valuations: out, left_out: left };
}

/** The one New York day on which every page of a record was saved: the sealed day whose inputs get its readings. */
export function recordDay(record) {
  const days = [...new Set(record.funds.map(f => observationDate(f.saved_at)))];
  if (days.length !== 1) throw Error(`pages saved on ${days.length} days`);
  if (record.census && record.census.date !== days[0]) throw Error(`census of ${record.census.date}, pages of ${days[0]}`);
  return days[0];
}

/** A copy of the market with each valuation on a fund that has none; what was added, kept or refused. */
export function withValuations(market, found) {
  const assets = new Map(market.assets.map(a => [a.symbol, a]));
  const added = [], kept = [], missing = [], refused = {};
  for (const symbol of Object.keys(found)) {
    const asset = assets.get(symbol);
    if (!asset) missing.push(symbol);
    else if (asset.type !== "etf") refused[symbol] = `not an ETF in the market: ${asset.type}`;
    else if (asset.equity_valuation) kept.push(symbol);
    else added.push(symbol);
  }
  return { market: { ...market, assets: market.assets.map(a => added.includes(a.symbol) ? { ...a, equity_valuation: found[a.symbol] } : a) },
    added: added.sort(), kept: kept.sort(), missing: missing.sort(), refused };
}

/** Valuations dated or first observed after an information date, by the engine's New York calendar: look-ahead. */
export const afterInformation = (found, informationAsOf) => Object.entries(found)
  .filter(([, v]) => !(v.date <= informationAsOf) || !(observationDate(v.observed_at) <= informationAsOf)).map(([s]) => s).sort();

function request(kind, market, volatility, seed = null) {
  const preset = kind === "reference" ? referenceRequest({ ...market, volatility }) : pageDefaultRequest(market, volatility);
  if (kind === "reference" && seed !== null) preset.settings.seed = seed;
  return preset;
}

function prepare(kind, market, volatility) {
  const preset = request(kind, market, volatility);
  return prepareComposition(kind === "reference" ? market : { ...market, volatility }, preset.settings, preset.overrides,
    { ...DEFAULT_COMPOSITION_RULES });
}

const sampleOf = x => x.assets.map(a => a.symbol).filter(s => s !== "CASH").sort();
const round = (value, digits = 6) => value === null || value === undefined ? null : Math.round(value * 10 ** digits) / 10 ** digits;

/** The expected return of each fund the engine studies for a request. */
export const studiedFunds = x => Object.fromEntries(x.assets.map((asset, i) => [asset, i])
  .filter(([asset, i]) => asset.type === "etf" && x.buyAllowed[i]).map(([asset, i]) => [asset.symbol, round(x.anchors[i].annual)])
  .sort(([a], [b]) => a < b ? -1 : 1));

/** For each added fund and request: what the engine does with it before and after, and the anchor it gets;
 *  and the expected return of every fund the engine studies, before and after. */
export function fundTable(kind, market, volatility, found) {
  const { market: after, added } = withValuations(market, found);
  const b = prepare(kind, market, volatility), a = prepare(kind, after, volatility);
  const before = statuses(b), now = statuses(a);
  return {
    information_as_of: a.informationAsOf,
    sample_added: sampleOf(a).filter(s => !sampleOf(b).includes(s)),
    sample_removed: sampleOf(b).filter(s => !sampleOf(a).includes(s)),
    studied_funds_before: studiedFunds(b), studied_funds_after: studiedFunds(a),
    funds: added.map(symbol => {
      const asset = after.assets.find(x => x.symbol === symbol), v = asset.equity_valuation;
      const i = a.assets.findIndex(x => x.symbol === symbol), anchor = i >= 0 ? a.anchors[i] : null;
      return { symbol, class: economicClass(asset), price_earnings: v.priceEarnings, date: v.date, observed_at: v.observed_at,
        expense_ratio: v.expenseRatio, holdings: asset.holdings ? { as_of: asset.holdings.as_of } : null,
        before: before.get(symbol) ?? null, after: now.get(symbol) ?? null,
        anchor: anchor ? { annual: round(anchor.annual), low: round(anchor.low), high: round(anchor.high), source: anchor.source } : null };
    }),
  };
}

function compute({ kind, seed, added, found, marketCommit, volatilityCommit }) {
  const raw = show(marketCommit, "dist/data/market.json"), volatility = show(volatilityCommit, "dist/data/volatility.json");
  const market = added ? withValuations(raw, found).market : raw, rules = { ...DEFAULT_COMPOSITION_RULES };
  const preset = request(kind, market, volatility, seed);
  const model = kind === "reference" ? composeMultiStart(market, preset.settings, preset.overrides, rules, SEARCH)
    : pageDefaultProposal(market, volatility, { ...preset, rules });
  return { kind, seed: preset.settings.seed, added, status: model.status, positions: sorted(model.positions || []) };
}

async function main(output, recordPath, workers = "4") {
  if (!output || !recordPath) throw Error("usage: node scripts/valuation_addition_audit.mjs <output.json> <page-record.json> [workers]");
  const bytes = readFileSync(resolve(ROOT, recordPath)), record = JSON.parse(bytes);
  const date = recordDay(record), { issuer, reads } = RECORDS[record.schema];
  const { seal, marketCommit, volatilityCommit, seed } = sealedInputs(date);
  if (seed !== SEEDS[0]) throw Error(`sealed seed ${seed} is not the first convergence seed ${SEEDS[0]}`);
  const market = show(marketCommit, "dist/data/market.json"), volatility = show(volatilityCommit, "dist/data/volatility.json");
  const { valuations: found, left_out } = valuations(record);
  for (const kind of KINDS) {
    const info = request(kind, market, volatility).settings.informationAsOf, late = afterInformation(found, info);
    if (late.length) throw Error(`${late.join(" ")} dated or observed after the ${kind} information date ${info}: look-ahead`);
  }
  const { added, kept, missing, refused } = withValuations(market, found);
  if (!added.length) throw Error("no fund without a valuation to add one to");
  const funds = Object.fromEntries(KINDS.map(kind => [kind, fundTable(kind, market, volatility, found)]));
  const jobs = [...SEEDS.flatMap(s => [false, true].map(a => ({ kind: "reference", seed: s, added: a }))),
    ...[false, true].map(a => ({ kind: "web-default", seed: null, added: a }))]
    .map(j => ({ ...j, found, marketCommit, volatilityCommit }));
  const runs = (await pool(HERE, jobs, workers)).map(({ seconds, ...r }) => r);
  const sealedBase = runs.find(r => r.kind === "reference" && r.seed === seed && !r.added);
  const result = {
    schema: "valuation-addition-v1", research_only: true, frozen_inputs: true,
    question: `What would the engine do on a sealed day if the collector also read the issuer P/E of the ${issuer} equity funds whose pages the refresh already downloads?`,
    ...inputFields(seal, seed, marketCommit, volatilityCommit),
    page_record: recordPath, page_record_sha256: createHash("sha256").update(bytes).digest("hex"),
    valuation_max_age_days: VALUATION_MAX_AGE_DAYS, seeds: SEEDS, search: SEARCH,
    valuations: found, left_out, added, kept, missing, refused,
    funds,
    base_reproduces_sealed: turnover(sorted(seal.positions), sealedBase.positions) < TOLERANCE,
    comparison: compare(runs, added),
    runs,
    limits: `One reading of each page, saved after the sealed day's close and before the refresh that made its market; the collector would have read the pages a few hours later and could have read other figures. The reruns keep the sealed day's prices, forecasts, holdings and seeds, so they isolate the added valuations, at the sealed search budget. Only the two requests of the census: a mandate open to other countries would also use the international and global funds. The engine treats each added P/E as it treats ${reads}: it does not know how the issuer treats companies with losses, nor whether an earnings yield anchors a sector or factor fund. It measures what the engine would do with these readings, not whether the anchors they give forecast returns.`,
  };
  writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify({ base_reproduces_sealed: result.base_reproduces_sealed, added, kept, left_out: Object.keys(left_out),
    funds: Object.fromEntries(KINDS.map(k => [k, funds[k].funds.map(f => `${f.symbol} ${f.before?.status}->${f.after?.status} ${f.anchor ? (f.anchor.annual * 100).toFixed(2) : "-"}`)])),
    comparison: Object.fromEntries(KINDS.map(k => [k, [result.comparison[k].moved_by, ...result.comparison[k].seeds.map(s =>
      `${s.seed} ${Math.round(s.turnover_vs_base * 100)}% ${s.with_records.map(p => `${p.symbol}:${Math.round(p.weight * 100)}`).join(" ")}`)]])) }));
}

if (!isMainThread && workerData?.module === HERE) parentPort.on("message", job => parentPort.postMessage(compute(job)));
else if (isMainThread && process.argv[1] && resolve(process.argv[1]) === HERE) await main(...process.argv.slice(2));
