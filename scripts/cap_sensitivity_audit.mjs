/** How the sealed proposal and the page's default depend on the prudential caps. Research only.
 *
 * docs/pendientes.md item 22: the per-fund cap (maxGlobal, 35 %), the equity cap (50 %), the
 * Treasury cap (60 %) and the high-yield and emerging-debt cap (20 %) are policy choices that no
 * study has validated. For the latest proposal sealed under the current engine version, its
 * market and volatility are read back from Git by their SHA-256, as in
 * scripts/seal_stability_audit.mjs. Each of the four caps then moves alone by STEPS while every
 * other input, the sealed seed and the search stay as sealed, and the seal's own computation runs
 * again. The page's default request (scripts/page_default_request.mjs) runs on the same market
 * with its own seed and search. The grid was fixed before any run and every run is reported.
 * A census of all sealed proposals of this engine version says which caps their weights reach.
 * The cash mode does the same with the yield the mandate declares for uninvested cash, 0 % by
 * default (DEFAULT_MANDATE.cashYield, a contractual rate, not a forecast), at CASH_YIELDS. The
 * withholding mode does it with the tax withheld from every distribution, 0 % by default
 * (DEFAULT_MANDATE.dividendWithholding, an assumption, not an exemption: item 19), at WITHHOLDINGS.
 * The universe mode does it with the number of assets the engine studies, 40 by default
 * (compositionUniverseLimit, which the engine allows from 20 to 80), at UNIVERSE_LIMITS: the
 * sample keeps the fixed comparators it can study and fills the rest by forward valuation and
 * sector (item 20).
 * Nothing is sealed, scored or changed.
 *
 *   node scripts/cap_sensitivity_audit.mjs <output.json> [date] [workers] [caps|cash|withholding|universe]
 */
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { Worker, isMainThread, parentPort, workerData } from "node:worker_threads";
import { referenceRequest, REFERENCE_ID } from "../dist/assets/js/reference-preset.mjs?v=0.35.0";
import { composeMultiStart, compositionUniverseLimit, prepareComposition, DEFAULT_COMPOSITION_RULES, MULTI_START_COUNT } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { annualDistributionYield } from "../dist/assets/js/cashflows.mjs?v=0.35.0";
import { economicClass, RISKY_CREDIT } from "../dist/assets/js/economic-exposure.mjs?v=0.35.0";
import { DEFAULT_MANDATE, MODEL_VERSION } from "../dist/assets/js/policy.mjs?v=0.35.0";
import { pageDefaultRequest, pageDefaultProposal } from "./page_default_request.mjs";
import { SEARCH, turnover } from "./seal_stability_audit.mjs";
import { fromMidnight } from "./sealed_inputs.mjs";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
/** The caps item 22 lists as unvalidated, by rule name. */
export const CAPS = ["maxGlobal", "maxEquity", "maxTreasury", "maxRiskyCredit"];
/** Absolute changes of one cap at a time, fixed before any run. */
export const STEPS = [-0.10, -0.05, 0.05, 0.10];
export const KINDS = ["reference", "web-default"];
/** Net yields of uninvested cash, fixed before any run: from the default 0 % to about the 4.46 % of the
 *  three-month bill on 24-dic-2026. */
export const CASH_YIELDS = [0.01, 0.02, 0.03, 0.04];
/** Rates withheld from every distribution, fixed before any run: from 10 % to the 30 % that the United States
 *  withholds by law from dividends paid to non-residents without a treaty rate. */
export const WITHHOLDINGS = [0.10, 0.15, 0.20, 0.30];
/** Assets the engine studies, fixed before any run: the two ends the engine allows and 10 either side of 40. */
export const UNIVERSE_LIMITS = [20, 30, 50, 80];
const EQUITY = new Set(["us-equity", "direct-equity", "international-equity", "global-equity"]);
const TOLERANCE = 1e-9;
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const show = (commit, path) => execFileSync("git", ["show", `${commit}:${path}`], { cwd: ROOT, maxBuffer: 1 << 30 });

/** The unchanged rules, then each cap moved alone by each step, rounded to whole basis points. */
export function variants(rules = DEFAULT_COMPOSITION_RULES, caps = CAPS, steps = STEPS) {
  const out = [{ rule: null, value: null, rules: { ...rules } }];
  for (const rule of caps)
    for (const step of steps) {
      const value = Math.round((rules[rule] + step) * 1e4) / 1e4;
      if (!(value > 0 && value <= 1)) throw Error(`${rule} ${value} is outside (0, 1]`);
      out.push({ rule, value, rules: { ...rules, [rule]: value } });
    }
  return out;
}

/** Which of the four caps a set of positions reaches under the given rules. */
export function capsReached(positions, rules, typeOf) {
  const sleeves = { equity: 0, treasury: 0, riskyCredit: 0 };
  const atFund = [];
  for (const { symbol, weight } of positions) {
    const type = symbol === "CASH" ? "cash" : typeOf(symbol);
    if (!type) throw Error(`${symbol} has no asset type`);
    const k = economicClass({ symbol, type });
    if (EQUITY.has(k)) sleeves.equity += weight;
    if (k === "treasury") sleeves.treasury += weight;
    if (RISKY_CREDIT.has(symbol)) sleeves.riskyCredit += weight;
    if (type === "etf" && weight >= rules.maxGlobal - TOLERANCE) atFund.push(symbol);
  }
  return {
    funds_at_maxGlobal: atFund.sort(),
    maxEquity: sleeves.equity >= rules.maxEquity - TOLERANCE,
    maxTreasury: sleeves.treasury >= rules.maxTreasury - TOLERANCE,
    maxRiskyCredit: sleeves.riskyCredit >= rules.maxRiskyCredit - TOLERANCE,
    sleeves,
  };
}

/** For a list of sealed proposals, how many reach each cap under the default rules. */
export function census(sealed, typeOf, rules = DEFAULT_COMPOSITION_RULES) {
  const tally = { proposals: sealed.length, a_fund_at_maxGlobal: 0, maxEquity: 0, maxTreasury: 0, maxRiskyCredit: 0, none: 0 };
  const days = sealed.map(s => {
    const reached = capsReached(s.positions, rules, typeOf);
    const hits = [reached.funds_at_maxGlobal.length > 0, reached.maxEquity, reached.maxTreasury, reached.maxRiskyCredit];
    tally.a_fund_at_maxGlobal += hits[0];
    tally.maxEquity += hits[1];
    tally.maxTreasury += hits[2];
    tally.maxRiskyCredit += hits[3];
    tally.none += !hits.some(Boolean);
    return { date: s.date, funds_at_maxGlobal: reached.funds_at_maxGlobal, maxEquity: reached.maxEquity,
      maxTreasury: reached.maxTreasury, maxRiskyCredit: reached.maxRiskyCredit };
  });
  return { ...tally, days };
}

export const sorted = positions => positions.map(p => ({ symbol: p.symbol, weight: p.weight }))
  .sort((a, b) => b.weight - a.weight || (a.symbol < b.symbol ? -1 : 1));

/** The assets the engine studies for a request: its sample, without cash. */
const sampleOf = x => x.assets.map(a => a.symbol).filter(s => s !== "CASH").sort();
/** Why the engine did not propose a trade: its reason and, for a hold, the gain it saw against its threshold. */
const decisionOf = model => model.status === "proposed" ? null
  : { reason: model.reason ?? null, benefit: model.benefit ?? null, hurdle: model.hurdle ?? null };

function compute({ kind, rule, value, rules, mandate = {}, settings = {}, withSample = false, seed, marketCommit, volatilityCommit }) {
  const market = JSON.parse(show(marketCommit, "dist/data/market.json"));
  const volatility = JSON.parse(show(volatilityCommit, "dist/data/volatility.json"));
  if (kind === "reference") {
    const preset = referenceRequest({ ...market, volatility });
    preset.settings.seed = seed;
    preset.settings.mandate = { ...preset.settings.mandate, ...mandate };
    Object.assign(preset.settings, settings);
    const model = composeMultiStart(market, preset.settings, preset.overrides, rules, SEARCH);
    return { kind, rule, value, status: model.status, positions: sorted(model.positions || []),
      ...(withSample ? { sample: sampleOf(prepareComposition(market, preset.settings, preset.overrides, rules)),
        decision: decisionOf(model) } : {}) };
  }
  const preset = pageDefaultRequest(market, volatility);
  preset.settings.mandate = { ...preset.settings.mandate, ...mandate };
  Object.assign(preset.settings, settings);
  const model = pageDefaultProposal(market, volatility, { ...preset, rules });
  return { kind, rule, value, status: model.status, positions: sorted(model.positions || []),
    ...(withSample ? { sample: sampleOf(prepareComposition({ ...market, volatility }, preset.settings, preset.overrides, rules)),
      decision: decisionOf(model) } : {}) };
}

/** The unchanged mandate, then each declared cash yield, with the default rules. */
export function cashVariants(yields = CASH_YIELDS) {
  for (const value of yields) if (!(value >= 0 && value <= 0.2)) throw Error(`cash yield ${value} is outside [0, 0.2]`);
  return [{ rule: null, value: null, rules: { ...DEFAULT_COMPOSITION_RULES }, mandate: {} },
    ...yields.map(value => ({ rule: "cashYield", value, rules: { ...DEFAULT_COMPOSITION_RULES }, mandate: { cashYield: value } }))];
}

/** The unchanged mandate, then each withholding rate, with the default rules. */
export function withholdingVariants(rates = WITHHOLDINGS) {
  for (const value of rates) if (!(value > 0 && value <= 1)) throw Error(`withholding ${value} is outside (0, 1]`);
  return [{ rule: null, value: null, rules: { ...DEFAULT_COMPOSITION_RULES }, mandate: {} },
    ...rates.map(value => ({ rule: "dividendWithholding", value, rules: { ...DEFAULT_COMPOSITION_RULES },
      mandate: { dividendWithholding: value } }))];
}

/** The default sample size, then each other one, with the default rules and mandate; each run lists its sample. */
export function universeVariants(limits = UNIVERSE_LIMITS) {
  const base = compositionUniverseLimit({});
  for (const value of limits)
    if (value === base || compositionUniverseLimit({ compositionUniverseLimit: value }) !== value) throw Error(`bad universe limit ${value}`);
  return [{ rule: null, value: null, rules: { ...DEFAULT_COMPOSITION_RULES }, mandate: {}, settings: {}, withSample: true },
    ...limits.map(value => ({ rule: "compositionUniverseLimit", value, rules: { ...DEFAULT_COMPOSITION_RULES }, mandate: {},
      settings: { compositionUniverseLimit: value }, withSample: true }))];
}

/** The commit of a file whose bytes have this SHA-256, searched from a date on. */
export function commitWith(path, digest, since) {
  const commits = execFileSync("git", ["log", "--reverse", "--format=%H", `--since=${fromMidnight(since)}`, "--", path],
    { cwd: ROOT, encoding: "utf8" }).split("\n").filter(Boolean);
  const found = commits.find(commit => sha(show(commit, path)) === digest);
  if (!found) throw Error(`${path} with SHA-256 ${digest} not found in Git since ${since}`);
  return found;
}

/** The sealed proposal of a date (default: the latest) and the commits of its inputs. */
export function sealedInputs(date) {
  const sealed = readdirSync(resolve(ROOT, "data/forecasts")).filter(f => /^\d{4}-\d{2}-\d{2}\.json$/.test(f)).sort()
    .map(f => ({ date: f.slice(0, 10), ...JSON.parse(readFileSync(resolve(ROOT, "data/forecasts", f), "utf8")) }))
    .filter(s => s.engine_version === MODEL_VERSION);
  const seal = date ? sealed.find(s => s.date === date) : sealed.at(-1);
  if (!seal) throw Error(`no proposal sealed on ${date} under ${MODEL_VERSION}`);
  const since = new Date(Date.parse(seal.date) - 5 * 86400000).toISOString().slice(0, 10);
  const marketCommit = commitWith("dist/data/market.json", seal.market_sha256, since);
  const volatilityCommit = commitWith("dist/data/volatility.json", seal.volatility_sha256, since);
  const market = JSON.parse(show(marketCommit, "dist/data/market.json"));
  const types = new Map(market.assets.map(a => [a.symbol, a.type]));
  return { sealed, seal, marketCommit, volatilityCommit, typeOf: symbol => types.get(symbol), seed: seal.model_settings.seed };
}

/** Run jobs in worker threads of a module that answers each job message with its result. */
export async function runJobs(jobs, workers, module = HERE) {
  const results = [];
  let next = 0;
  await Promise.all(Array.from({ length: Number(workers) }, () => new Promise((done, fail) => {
    const worker = new Worker(module, { workerData: { module } });
    const feed = () => next < jobs.length ? worker.postMessage(jobs[next++]) : worker.terminate().then(done);
    worker.on("message", result => { results.push(result); feed(); }).on("error", fail);
    feed();
  })));
  return (kind, rule, value) => results.find(r => r.kind === kind && r.rule === rule && r.value === value);
}

export const inputFields = (seal, seed, marketCommit, volatilityCommit) => ({
  engine_version: MODEL_VERSION, date: seal.date, sealed: sorted(seal.positions), seed,
  market_commit: marketCommit, market_sha256: seal.market_sha256,
  volatility_commit: volatilityCommit, volatility_sha256: seal.volatility_sha256,
  reference_request: REFERENCE_ID, reference_search: SEARCH,
  web_default: { request: "scripts/page_default_request.mjs pageDefaultRequest: funds only, curve-conditioned scenarios, seed 20261024",
    search: { starts: MULTI_START_COUNT, final_choice: "reconcileSession" } },
});

async function mainCash(output, date, workers) {
  const { seal, marketCommit, volatilityCommit, seed } = sealedInputs(date);
  const jobs = KINDS.flatMap(kind => cashVariants().map(v => ({ kind, ...v, seed, marketCommit, volatilityCommit })));
  const find = await runJobs(jobs, workers);
  const runs = jobs.map(job => {
    const r = find(job.kind, job.rule, job.value), base = find(job.kind, null, null);
    const cash = r.positions.find(p => p.symbol === "CASH")?.weight ?? 0;
    return { kind: job.kind, cash_yield: job.value ?? DEFAULT_MANDATE.cashYield, status: r.status, positions: r.positions,
      cash_weight: cash, turnover_vs_base: turnover(base.positions, r.positions) };
  });
  const base = runs.find(r => r.kind === "reference" && r.cash_yield === DEFAULT_MANDATE.cashYield);
  const result = {
    schema: "cash-yield-sensitivity-v1", research_only: true, frozen_inputs: true,
    question: "How do the sealed proposal and the page's default change when the account pays a yield on uninvested cash?",
    ...inputFields(seal, seed, marketCommit, volatilityCommit),
    default_cash_yield: DEFAULT_MANDATE.cashYield, minimum_cash: DEFAULT_MANDATE.minimumCash, cash_yields: CASH_YIELDS,
    base_reproduces_sealed: turnover(sorted(seal.positions), base.positions) < 1e-9,
    runs,
    limits: "One sealed day and one seed per request. The yield is what an account would pay on uninvested cash, net of fees; the engine treats it as certain. It measures how the proposals depend on that declaration, not which yield an account pays.",
  };
  writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify(runs.map(r => [r.kind, r.cash_yield, r.turnover_vs_base, r.positions.map(p => `${p.symbol}:${Math.round(p.weight * 100)}`).join(" ")])));
}

/** Annual distribution yield of each asset the engine studies for a request, as its paths use it. */
function distributionYields(kind, marketCommit, volatilityCommit, seed) {
  const market = JSON.parse(show(marketCommit, "dist/data/market.json"));
  const volatility = JSON.parse(show(volatilityCommit, "dist/data/volatility.json"));
  const rules = { ...DEFAULT_COMPOSITION_RULES };
  const x = kind === "reference"
    ? (() => { const p = referenceRequest({ ...market, volatility }); p.settings.seed = seed;
      return prepareComposition(market, p.settings, p.overrides, rules); })()
    : (() => { const p = pageDefaultRequest(market, volatility);
      return prepareComposition({ ...market, volatility }, p.settings, p.overrides, rules); })();
  return new Map(x.assets.map(a => [a.symbol, annualDistributionYield(a)]));
}

async function mainWithholding(output, date, workers) {
  const { seal, marketCommit, volatilityCommit, seed } = sealedInputs(date);
  const jobs = KINDS.flatMap(kind => withholdingVariants().map(v => ({ kind, ...v, seed, marketCommit, volatilityCommit })));
  const find = await runJobs(jobs, workers);
  const yields = Object.fromEntries(KINDS.map(kind => [kind, distributionYields(kind, marketCommit, volatilityCommit, seed)]));
  const runs = jobs.map(job => {
    const r = find(job.kind, job.rule, job.value), base = find(job.kind, null, null);
    const y = yields[job.kind];
    const yieldOf = p => p.symbol === "CASH" ? 0 : y.get(p.symbol);
    if (r.positions.some(p => !Number.isFinite(yieldOf(p)))) throw Error(`a held asset of ${job.kind} has no distribution yield`);
    return { kind: job.kind, withholding: job.value ?? DEFAULT_MANDATE.dividendWithholding, status: r.status, positions: r.positions,
      distribution_yield: Math.round(r.positions.reduce((s, p) => s + p.weight * yieldOf(p), 0) * 1e6) / 1e6,
      turnover_vs_base: turnover(base.positions, r.positions) };
  });
  const held = kind => [...new Set(runs.filter(r => r.kind === kind).flatMap(r => r.positions.map(p => p.symbol)))]
    .filter(s => s !== "CASH").sort();
  const base = runs.find(r => r.kind === "reference" && r.withholding === DEFAULT_MANDATE.dividendWithholding);
  const result = {
    schema: "withholding-sensitivity-v1", research_only: true, frozen_inputs: true,
    question: "How do the sealed proposal and the page's default change when tax is withheld from every distribution?",
    ...inputFields(seal, seed, marketCommit, volatilityCommit),
    default_withholding: DEFAULT_MANDATE.dividendWithholding, dividend_policy: DEFAULT_MANDATE.dividendPolicy, withholdings: WITHHOLDINGS,
    base_reproduces_sealed: turnover(sorted(seal.positions), base.positions) < 1e-9,
    distribution_yields: Object.fromEntries(KINDS.map(kind => [kind, Object.fromEntries(held(kind)
      .map(s => [s, Math.round(yields[kind].get(s) * 1e6) / 1e6]))])),
    runs,
    limits: "One sealed day and one seed per request. The engine withholds one rate from every distribution, as this audit does; it has no rules by instrument or jurisdiction, such as exempt interest-related dividends or treaty forms. It measures how the proposals depend on that declaration, not which rate applies to an account.",
  };
  writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify(runs.map(r => [r.kind, r.withholding, r.turnover_vs_base, r.distribution_yield,
    r.positions.map(p => `${p.symbol}:${Math.round(p.weight * 100)}`).join(" ")])));
}

async function mainUniverse(output, date, workers) {
  const { seal, marketCommit, volatilityCommit, seed } = sealedInputs(date);
  // The largest samples first, so the workers finish together.
  const jobs = KINDS.flatMap(kind => universeVariants().map(v => ({ kind, ...v, seed, marketCommit, volatilityCommit })))
    .sort((a, b) => (b.value ?? 40) - (a.value ?? 40));
  const find = await runJobs(jobs, workers);
  const order = KINDS.flatMap(kind => universeVariants().map(v => ({ kind, ...v })));
  const runs = order.map(job => {
    const r = find(job.kind, job.rule, job.value), base = find(job.kind, null, null);
    const held = r.positions.map(p => p.symbol).filter(s => s !== "CASH");
    return { kind: job.kind, universe_limit: job.value ?? compositionUniverseLimit({}), status: r.status, decision: r.decision,
      positions: r.positions,
      turnover_vs_base: turnover(base.positions, r.positions), sample_size: r.sample.length,
      sample_added: r.sample.filter(s => !base.sample.includes(s)), sample_removed: base.sample.filter(s => !r.sample.includes(s)),
      held_outside_base_sample: held.filter(s => !base.sample.includes(s)) };
  });
  const base = runs.find(r => r.kind === "reference" && r.universe_limit === compositionUniverseLimit({}));
  const result = {
    schema: "universe-sensitivity-v1", research_only: true, frozen_inputs: true,
    question: "How do the sealed proposal and the page's default change when the engine studies fewer or more assets than its default 40?",
    ...inputFields(seal, seed, marketCommit, volatilityCommit),
    default_universe_limit: compositionUniverseLimit({}), universe_limits: UNIVERSE_LIMITS,
    base_samples: Object.fromEntries(KINDS.map(kind => [kind, find(kind, null, null).sample])),
    base_reproduces_sealed: turnover(sorted(seal.positions), base.positions) < 1e-9,
    runs,
    limits: "One sealed day and one seed per request. The sample keeps the account's holdings and the fixed comparators the engine can study, then fills half the free places by forward valuation and half by sector; a larger sample also changes the search, which draws its candidates from it. It measures how the proposals depend on the sample size, not which size is right.",
  };
  writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify(runs.map(r => [r.kind, r.universe_limit, r.sample_size, r.turnover_vs_base,
    r.positions.map(p => `${p.symbol}:${Math.round(p.weight * 100)}`).join(" "), r.held_outside_base_sample.join(" ")])));
}

async function main(output, date = null, workers = "4", mode = "caps") {
  if (mode === "universe") return mainUniverse(output, date, workers);
  if (mode === "cash") return mainCash(output, date, workers);
  if (mode === "withholding") return mainWithholding(output, date, workers);
  if (mode !== "caps") throw Error(`unknown mode ${mode}`);
  const { sealed, seal, marketCommit, volatilityCommit, typeOf, seed } = sealedInputs(date);
  const jobs = KINDS.flatMap(kind => variants().map(v => ({ kind, ...v, seed, marketCommit, volatilityCommit })));
  const find = await runJobs(jobs, workers);
  const runs = jobs.map(job => {
    const r = find(job.kind, job.rule, job.value), base = find(job.kind, null, null);
    return { kind: job.kind, rule: job.rule, value: job.value, status: r.status, positions: r.positions,
      turnover_vs_base: turnover(base.positions, r.positions), caps_reached: capsReached(r.positions, job.rules, typeOf) };
  });
  const summary = kind => {
    const own = runs.filter(r => r.kind === kind && r.rule);
    return { variants: own.length, changed: own.filter(r => r.turnover_vs_base > 1e-9).length,
      by_rule: Object.fromEntries(CAPS.map(rule => [rule, own.filter(r => r.rule === rule)
        .map(r => ({ value: r.value, turnover_vs_base: r.turnover_vs_base }))])) };
  };
  const base = runs.find(r => r.kind === "reference" && !r.rule);
  const result = {
    schema: "cap-sensitivity-v1", research_only: true, frozen_inputs: true,
    question: "How do the sealed proposal and the page's default change when one unvalidated prudential cap moves while everything else stays as sealed?",
    ...inputFields(seal, seed, marketCommit, volatilityCommit),
    default_caps: Object.fromEntries(CAPS.map(rule => [rule, DEFAULT_COMPOSITION_RULES[rule]])), steps: STEPS,
    base_reproduces_sealed: turnover(sorted(seal.positions), base.positions) < 1e-9,
    reference: summary("reference"), web: summary("web-default"),
    census_of_sealed: census(sealed, typeOf),
    runs,
    limits: "One sealed day, one seed per request and one cap at a time; caps that interact are not moved together. A cap the result does not reach can still change it, because the search and the reserve construction read the caps. The census reads weights only: a fund at 35 % is reported at the per-fund cap even if another rule also stops it there. It measures how much the caps shape the weights, not which caps are right.",
  };
  writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify({ base_reproduces_sealed: result.base_reproduces_sealed, reference: result.reference, web: result.web,
    census: { ...result.census_of_sealed, days: undefined } }));
}

if (!isMainThread && workerData?.module === HERE) parentPort.on("message", job => parentPort.postMessage(compute(job)));
else if (isMainThread && process.argv[1] && resolve(process.argv[1]) === HERE) await main(...process.argv.slice(2));
