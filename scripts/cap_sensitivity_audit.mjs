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
 * Nothing is sealed, scored or changed.
 *
 *   node scripts/cap_sensitivity_audit.mjs <output.json> [date] [workers]
 */
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { Worker, isMainThread, parentPort, workerData } from "node:worker_threads";
import { referenceRequest, REFERENCE_ID } from "../dist/assets/js/reference-preset.mjs?v=0.35.0";
import { composeMultiStart, DEFAULT_COMPOSITION_RULES, MULTI_START_COUNT } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { economicClass, RISKY_CREDIT } from "../dist/assets/js/economic-exposure.mjs?v=0.35.0";
import { MODEL_VERSION } from "../dist/assets/js/policy.mjs?v=0.35.0";
import { pageDefaultRequest, pageDefaultProposal } from "./page_default_request.mjs";
import { SEARCH, turnover } from "./seal_stability_audit.mjs";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
/** The caps item 22 lists as unvalidated, by rule name. */
export const CAPS = ["maxGlobal", "maxEquity", "maxTreasury", "maxRiskyCredit"];
/** Absolute changes of one cap at a time, fixed before any run. */
export const STEPS = [-0.10, -0.05, 0.05, 0.10];
export const KINDS = ["reference", "web-default"];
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

const sorted = positions => positions.map(p => ({ symbol: p.symbol, weight: p.weight }))
  .sort((a, b) => b.weight - a.weight || (a.symbol < b.symbol ? -1 : 1));

function compute({ kind, rule, value, rules, seed, marketCommit, volatilityCommit }) {
  const market = JSON.parse(show(marketCommit, "dist/data/market.json"));
  const volatility = JSON.parse(show(volatilityCommit, "dist/data/volatility.json"));
  if (kind === "reference") {
    const preset = referenceRequest({ ...market, volatility });
    preset.settings.seed = seed;
    const model = composeMultiStart(market, preset.settings, preset.overrides, rules, SEARCH);
    return { kind, rule, value, status: model.status, positions: sorted(model.positions || []) };
  }
  const preset = pageDefaultRequest(market, volatility);
  const model = pageDefaultProposal(market, volatility, { ...preset, rules });
  return { kind, rule, value, status: model.status, positions: sorted(model.positions || []) };
}

/** The commit of a file whose bytes have this SHA-256, searched from a date on. */
function commitWith(path, digest, since) {
  const commits = execFileSync("git", ["log", "--reverse", "--format=%H", `--since=${since}`, "--", path],
    { cwd: ROOT, encoding: "utf8" }).split("\n").filter(Boolean);
  const found = commits.find(commit => sha(show(commit, path)) === digest);
  if (!found) throw Error(`${path} with SHA-256 ${digest} not found in Git since ${since}`);
  return found;
}

async function main(output, date = null, workers = "4") {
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
  const typeOf = symbol => types.get(symbol);
  const seed = seal.model_settings.seed;
  const jobs = KINDS.flatMap(kind => variants().map(v => ({ kind, ...v, seed, marketCommit, volatilityCommit })));
  const results = [];
  let next = 0;
  await Promise.all(Array.from({ length: Number(workers) }, () => new Promise((done, fail) => {
    const worker = new Worker(HERE, { workerData: { module: HERE } });
    const feed = () => next < jobs.length ? worker.postMessage(jobs[next++]) : worker.terminate().then(done);
    worker.on("message", result => { results.push(result); feed(); }).on("error", fail);
    feed();
  })));
  const find = (kind, rule, value) => results.find(r => r.kind === kind && r.rule === rule && r.value === value);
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
    engine_version: MODEL_VERSION, date: seal.date, sealed: sorted(seal.positions), seed,
    market_commit: marketCommit, market_sha256: seal.market_sha256,
    volatility_commit: volatilityCommit, volatility_sha256: seal.volatility_sha256,
    reference_request: REFERENCE_ID, reference_search: SEARCH,
    web_default: { request: "scripts/page_default_request.mjs pageDefaultRequest: funds only, curve-conditioned scenarios, seed 20261024",
      search: { starts: MULTI_START_COUNT, final_choice: "reconcileSession" } },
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
