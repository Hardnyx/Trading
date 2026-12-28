/** What the engine would do with the bond profiles that the issuer pages the refresh already reads carry. Research only.
 *
 * docs/pendientes.md item 3: a bond fund without a dated profile has no expected return, so the engine cannot buy
 * it. The investor pages of the Vanguard bond funds, which the refresh reads for their distributions
 * (scripts/issuer_page_distributions.py), state each fund's average yield to maturity and duration at the last
 * month-end, to a tenth; scripts/vanguard_profile_page_audit.py archived what copies of them saved on a sealed day
 * carry (docs/auditorias/paginas-vanguard-2026-12-24.json). The iShares page of MUB, read for the same reason, is
 * accepted by the engine's own profile reader (docs/auditorias/paginas-ishares-2026-12-24.json). On the frozen
 * inputs of the proposal sealed that day (read back from Git by its SHA-256, as in scripts/cap_sensitivity_audit.mjs),
 * this adds those readings as the bond_profile of the funds that have none, in two variants fixed before any run:
 *
 *   as_read             the engine as it is: a fund without a credit convention is priced as a Treasury fund,
 *                        with no expected loss and no spread move in its scenarios;
 *   analog_conventions  BND, VCIT and VCSH also take the convention of the iShares fund that follows the same kind
 *                        of index (AGG, LQD and IGSB), added to the engine's CREDIT_CONVENTIONS in this process only
 *                        and removed after each run; MUB has no analog and stays as read.
 *
 * For each added fund and request it lists what the engine does with it before and after and the anchor it gets,
 * and the expected return of every fund the engine studies. It then reruns the sealed proposal with each of the four
 * seeds of scripts/search_convergence_audit.mjs, and the page's default with its own, without the profiles and with
 * each variant, so that the change they make can be told apart from the search's (compare() of
 * scripts/holdings_addition_audit.mjs), and keeps the engine's own certainty equivalent, expected return and loss
 * probability of each proposal. Everything else stays as sealed. Nothing is sealed, scored or changed.
 *
 *   node scripts/bond_profile_addition_audit.mjs <output.json> <vanguard-pages.json> <ishares-pages.json> [workers]
 */
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { isMainThread, parentPort, workerData } from "node:worker_threads";
import { referenceRequest } from "../dist/assets/js/reference-preset.mjs?v=0.35.0";
import { composeMultiStart, prepareComposition, DEFAULT_COMPOSITION_RULES } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { economicClass, rawCorrelation } from "../dist/assets/js/economic-exposure.mjs?v=0.35.0";
import { observationDate } from "../dist/assets/js/observation.mjs?v=0.35.0";
import { bondAssumptions, CREDIT_CONVENTIONS } from "../dist/assets/js/research-model.mjs?v=0.35.0";
import { pageDefaultRequest, pageDefaultProposal } from "./page_default_request.mjs";
import { pool } from "./assumption_seed_audit.mjs";
import { inputFields, KINDS, sealedInputs, sorted } from "./cap_sensitivity_audit.mjs";
import { statuses } from "./eligibility_census.mjs";
import { compare } from "./holdings_addition_audit.mjs";
import { SEEDS } from "./search_convergence_audit.mjs";
import { SEARCH, turnover } from "./seal_stability_audit.mjs";
import { recordDay, studiedFunds } from "./valuation_addition_audit.mjs";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
const TOLERANCE = 1e-9;
export const VARIANTS = ["as_read", "analog_conventions"];
/** Each credit fund without a convention and the iShares fund whose convention it takes in the second variant. */
export const ANALOGS = { BND: "AGG", VCIT: "LQD", VCSH: "IGSB" };
/** The limits the paragraph compares with: the most an ETF can weigh (positionLimit in composer.mjs) and the
 *  correlation above which validWeights refuses holding two ETFs together. */
export const RULES = { per_fund_cap: Math.min(DEFAULT_COMPOSITION_RULES.maxFund, DEFAULT_COMPOSITION_RULES.maxGlobal),
  max_correlation: DEFAULT_COMPOSITION_RULES.maxCorrelation };
const show = (commit, path) => JSON.parse(execFileSync("git", ["show", `${commit}:${path}`], { cwd: ROOT, maxBuffer: 1 << 30 }));

/** The bond profiles the collector would write from the two page records, as scripts/bond_profiles.py writes them. */
export function profiles(vanguard, ishares) {
  if (vanguard.schema !== "vanguard-profile-page-fields-v1" || ishares.schema !== "ishares-product-page-fields-v1")
    throw Error(`unexpected page records ${vanguard.schema} ${ishares.schema}`);
  const out = {};
  for (const f of vanguard.funds.filter(f => f.kind === "bond")) {
    const y = f.bond?.yieldToMaturity, d = f.bond?.averageDuration;
    if (!y || !d || !f.expense_ratio) throw Error(`${f.symbol}: page lacks a yield, a duration or an expense ratio`);
    out[f.symbol] = { source_url: f.url, observed_at: f.saved_at, expenseRatio: f.expense_ratio.value,
      expense_date: f.expense_ratio.date, duration: d.value, duration_date: d.date, yieldToMaturity: y.value,
      yieldToMaturity_date: y.date, ...(f.sec_yield ? { secYield: f.sec_yield.value, secYield_date: f.sec_yield.date } : {}),
      date: [y.date, d.date].sort()[0], source_sha256: f.sha256, issuer: "Vanguard" };
  }
  for (const f of ishares.funds.filter(f => f.kind === "bond")) {
    if (!f.profile?.accepted) throw Error(`${f.symbol}: the engine's profile reader refuses its page`);
    const { accepted, ...profile } = f.profile;
    out[f.symbol] = { source_url: f.url, observed_at: f.saved_at, ...profile, source_sha256: f.sha256 };
  }
  return out;
}

/** A copy of the market with each profile on a fund that has none; what was added, kept or refused. */
export function withProfiles(market, found) {
  const assets = new Map(market.assets.map(a => [a.symbol, a]));
  const added = [], kept = [], missing = [], refused = {};
  for (const symbol of Object.keys(found)) {
    const asset = assets.get(symbol);
    if (!asset) missing.push(symbol);
    else if (asset.type !== "etf") refused[symbol] = `not an ETF in the market: ${asset.type}`;
    else if (asset.bond_profile) kept.push(symbol);
    else added.push(symbol);
  }
  return { market: { ...market, assets: market.assets.map(a => added.includes(a.symbol) ? { ...a, bond_profile: found[a.symbol] } : a) },
    added: added.sort(), kept: kept.sort(), missing: missing.sort(), refused };
}

/** Profiles dated or first observed after an information date, by the engine's New York calendar: look-ahead. */
export const afterInformation = (found, informationAsOf) => Object.entries(found)
  .filter(([, p]) => !(p.date <= informationAsOf) || !(observationDate(p.observed_at) <= informationAsOf)).map(([s]) => s).sort();

/** Run fn with the variant's conventions in the engine's CREDIT_CONVENTIONS, and take them out again. */
export function withConventions(variant, fn) {
  if (!VARIANTS.includes(variant)) throw Error(`unknown variant ${variant}`);
  const add = variant === "analog_conventions" ? Object.entries(ANALOGS) : [];
  const taken = add.map(([symbol]) => symbol).filter(symbol => CREDIT_CONVENTIONS[symbol]);
  if (taken.length) throw Error(`${taken.join(" ")} already has a credit convention`);
  for (const [symbol, analog] of add)
    CREDIT_CONVENTIONS[symbol] = { ...CREDIT_CONVENTIONS[analog], label: `${CREDIT_CONVENTIONS[analog].label} (como ${analog})` };
  try { return fn(); } finally { for (const [symbol] of add) delete CREDIT_CONVENTIONS[symbol]; }
}

function request(kind, market, volatility, seed = null) {
  const preset = kind === "reference" ? referenceRequest({ ...market, volatility }) : pageDefaultRequest(market, volatility);
  if (kind === "reference" && seed !== null) preset.settings.seed = seed;
  return preset;
}

function prepare(kind, market, volatility) {
  const preset = request(kind, market, volatility);
  const x = prepareComposition(kind === "reference" ? market : { ...market, volatility }, preset.settings, preset.overrides,
    { ...DEFAULT_COMPOSITION_RULES });
  return { x, settings: { ...preset.settings, informationAsOf: x.informationAsOf, asOf: x.asOf } };
}

const sampleOf = x => x.assets.map(a => a.symbol).filter(s => s !== "CASH").sort();
const round = (value, digits = 6) => value === null || value === undefined ? null : Math.round(value * 10 ** digits) / 10 ** digits;

/** For each added fund and request: what the engine does with it before and after, the bond assumptions and the
 *  anchor it gets, and for a fund with an analog the correlation the engine measures between the two, which its
 *  rule against holding two near-identical funds compares with maxCorrelation; and the expected return of every
 *  fund the engine studies, before and after. */
export function fundTable(kind, market, volatility, found, variant) {
  const { market: after, added } = withProfiles(market, found);
  const b = prepare(kind, market, volatility).x;
  return withConventions(variant, () => {
    const { x: a, settings } = prepare(kind, after, volatility);
    const before = statuses(b), now = statuses(a);
    return {
      information_as_of: a.informationAsOf,
      sample_added: sampleOf(a).filter(s => !sampleOf(b).includes(s)),
      sample_removed: sampleOf(b).filter(s => !sampleOf(a).includes(s)),
      studied_funds_before: studiedFunds(b), studied_funds_after: studiedFunds(a),
      funds: added.map(symbol => {
        const asset = after.assets.find(x => x.symbol === symbol), bond = bondAssumptions(asset, settings);
        const i = a.assets.findIndex(x => x.symbol === symbol), anchor = i >= 0 ? a.anchors[i] : null;
        const j = ANALOGS[symbol] ? a.assets.findIndex(x => x.symbol === ANALOGS[symbol]) : -1;
        return { symbol, class: economicClass(asset), profile_date: asset.bond_profile.date,
          bond: bond ? { yieldToMaturity: round(bond.yieldToMaturity), duration: round(bond.duration), expenseRatio: round(bond.expenseRatio),
            expectedLoss: round(bond.expectedLoss), spreadBeta: round(bond.spreadBeta), carry: round(bond.carry), stale: bond.stale } : null,
          credit_convention: CREDIT_CONVENTIONS[symbol] ? { ...CREDIT_CONVENTIONS[symbol] } : null,
          before: before.get(symbol) ?? null, after: now.get(symbol) ?? null,
          anchor: anchor ? { annual: round(anchor.annual), low: round(anchor.low), high: round(anchor.high), source: anchor.source } : null,
          analog: i >= 0 && j >= 0 ? { symbol: ANALOGS[symbol], correlation: round(rawCorrelation(a.covariance, i, j), 4),
            max_correlation: a.rules.maxCorrelation } : null };
      }),
    };
  });
}

function compute({ kind, seed, variant, found, marketCommit, volatilityCommit }) {
  const raw = show(marketCommit, "dist/data/market.json"), volatility = show(volatilityCommit, "dist/data/volatility.json");
  const market = variant ? withProfiles(raw, found).market : raw, rules = { ...DEFAULT_COMPOSITION_RULES };
  const run = () => {
    const preset = request(kind, market, volatility, seed);
    const model = kind === "reference" ? composeMultiStart(market, preset.settings, preset.overrides, rules, SEARCH)
      : pageDefaultProposal(market, volatility, { ...preset, rules });
    const m = model.metrics || {};
    return { kind, seed: preset.settings.seed, variant, status: model.status, positions: sorted(model.positions || []),
      metrics: { certainty_equivalent: round(m.certaintyEquivalent), expected_return: round(m.meanReturn),
        loss_probability: round(m.lossProbability) } };
  };
  return variant ? withConventions(variant, run) : run();
}

/** The comparison of each variant's runs with the runs without profiles, seed by seed. */
export function comparisons(runs, added) {
  return Object.fromEntries(VARIANTS.map(variant => [variant, compare(runs.filter(r => r.variant === null || r.variant === variant)
    .map(({ variant: v, ...r }) => ({ ...r, added: v !== null })), added)]));
}

async function main(output, vanguardPath, isharesPath, workers = "4") {
  if (!output || !vanguardPath || !isharesPath)
    throw Error("usage: node scripts/bond_profile_addition_audit.mjs <output.json> <vanguard-pages.json> <ishares-pages.json> [workers]");
  const bytes = [vanguardPath, isharesPath].map(p => readFileSync(resolve(ROOT, p)));
  const [vanguard, ishares] = bytes.map(b => JSON.parse(b));
  const date = recordDay(vanguard);
  if (recordDay(ishares) !== date) throw Error(`pages of ${date} and ${recordDay(ishares)}`);
  const { seal, marketCommit, volatilityCommit, seed } = sealedInputs(date);
  if (seed !== SEEDS[0]) throw Error(`sealed seed ${seed} is not the first convergence seed ${SEEDS[0]}`);
  const market = show(marketCommit, "dist/data/market.json"), volatility = show(volatilityCommit, "dist/data/volatility.json");
  const found = profiles(vanguard, ishares);
  for (const kind of KINDS) {
    const info = request(kind, market, volatility).settings.informationAsOf, late = afterInformation(found, info);
    if (late.length) throw Error(`${late.join(" ")} dated or observed after the ${kind} information date ${info}: look-ahead`);
  }
  const { added, kept, missing, refused } = withProfiles(market, found);
  if (!added.length) throw Error("no fund without a profile to add one to");
  const funds = Object.fromEntries(VARIANTS.map(variant =>
    [variant, Object.fromEntries(KINDS.map(kind => [kind, fundTable(kind, market, volatility, found, variant)]))]));
  const jobs = [null, ...VARIANTS].flatMap(variant => [...SEEDS.map(s => ({ kind: "reference", seed: s, variant })),
    { kind: "web-default", seed: null, variant }]).map(j => ({ ...j, found, marketCommit, volatilityCommit }));
  const runs = (await pool(HERE, jobs, workers)).map(({ seconds, ...r }) => r);
  const sealedBase = runs.find(r => r.kind === "reference" && r.seed === seed && r.variant === null);
  const result = {
    schema: "bond-profile-addition-v1", research_only: true, frozen_inputs: true,
    question: "What would the engine do on a sealed day if the collector also took the bond profiles that the Vanguard and iShares pages the refresh already downloads carry?",
    ...inputFields(seal, seed, marketCommit, volatilityCommit),
    page_records: [vanguardPath, isharesPath].map((path, i) => ({ path, sha256: createHash("sha256").update(bytes[i]).digest("hex") })),
    variants: VARIANTS, analogs: ANALOGS,
    engine_conventions: Object.fromEntries(Object.entries(CREDIT_CONVENTIONS).map(([s, c]) => [s, { expectedLoss: c.expectedLoss, spreadBeta: c.spreadBeta }])),
    seeds: SEEDS, search: SEARCH,
    rules: RULES,
    profiles: found, added, kept, missing, refused,
    funds,
    base_reproduces_sealed: turnover(sorted(seal.positions), sealedBase.positions) < TOLERANCE,
    comparison: comparisons(runs, added),
    runs,
    limits: "One reading of each page, saved on the sealed day before its market was committed. The Vanguard pages give the yield and the duration of the last month-end to a tenth, so a yield can be off by up to five basis points; MUB's are of the day before. The analog conventions are the engine's own for funds that follow the same kind of index, not estimates for these funds, and MUB, a municipal fund whose yield is tax-exempt, has none: the engine compares its yield with taxed yields as if it were a Treasury fund. The reruns keep the sealed day's prices, forecasts, holdings and seeds, so they isolate the added profiles, at the sealed search budget, for the two requests of the census. It measures what the engine would do with these readings, not whether the anchors they give forecast returns.",
  };
  writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify({ base_reproduces_sealed: result.base_reproduces_sealed, added, kept,
    funds: Object.fromEntries(VARIANTS.map(v => [v, KINDS.map(k => funds[v][k].funds.map(f =>
      `${k[0]} ${f.symbol} ${f.before?.status}->${f.after?.status} ${f.anchor ? (f.anchor.annual * 100).toFixed(2) : "-"}`))])),
    comparison: Object.fromEntries(VARIANTS.map(v => [v, Object.fromEntries(KINDS.map(k => [k, [result.comparison[v][k].moved_by,
      ...result.comparison[v][k].seeds.map(s => `${s.seed} ${Math.round(s.turnover_vs_base * 100)}% ${s.with_records.map(p => `${p.symbol}:${Math.round(p.weight * 100)}`).join(" ")}`)]]))])) }));
}

if (!isMainThread && workerData?.module === HERE) parentPort.on("message", job => parentPort.postMessage(compute(job)));
else if (isMainThread && process.argv[1] && resolve(process.argv[1]) === HERE) await main(...process.argv.slice(2));
