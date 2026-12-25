/** How a proposal depends on the credit loss the engine assumes. Research only.
 *
 * One frozen snapshot and volatility calibration, one request and its own search, and two
 * seeds. The request is the reference one the daily seal uses, or what the page asks for on a
 * fresh workspace (funds only, scenarios conditioned on the curve, three starts reconciled
 * without sampling luck). Only one input changes: the expected credit loss of AGG, LQD
 * and IGSB, from the engine's convention to the yearly loss that reproduced each fund from its
 * start to September 2022 in the sealed 1966-2022 study. The change enters as a lower yield to
 * maturity, so the engine's own convention still applies on top of it. The engine is not changed.
 */
import { readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { Worker, isMainThread, parentPort, workerData } from "node:worker_threads";
import { referenceRequest, REFERENCE_ID } from "../dist/assets/js/reference-preset.mjs?v=0.35.0";
import { composeMultiStart, composePortfolio, startSeeds, DEFAULT_COMPOSITION_RULES, MULTI_START_COUNT }
  from "../dist/assets/js/composer.mjs?v=0.35.0";
import { reconcileSession } from "../dist/assets/js/session-selection.mjs?v=0.35.0";
import { DEFAULT_MANDATE, DEFAULT_EXECUTION, DEFAULT_REGIMES, informationDate, mandate, execution, regimes,
  effectiveRegimes } from "../dist/assets/js/policy.mjs?v=0.35.0";
import { CREDIT_CONVENTIONS } from "../dist/assets/js/research-model.mjs?v=0.35.0";
import { compositionSettings } from "../dist/assets/js/stock-selection.mjs?v=0.35.0";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
export const STUDY = "docs/estudio-propuesta-web-1966-2022-v1.json";
export const SEARCH = { candidates: 300, paths: 600, finalPaths: 3000 };
export const SEEDS = [20261024, 20261025];
export const CORPORATE = ["LQD", "IGSB", "HYG"];
const sha = bytes => createHash("sha256").update(bytes).digest("hex");

/** Per symbol: the yearly loss added on top of the engine's convention. */
export function conventions(study) {
  const extra = study.engine_credit_loss_extra_return;
  return { engine: {}, "sealed-2002-2022": extra };
}

/** Which proposal: the one the daily seal computes, or the page's default, which buys funds only. */
export const REQUESTS = ["reference", "web-default"];

/** What the page asks for on a fresh workspace: app.mjs calculationOptions(true) with its default state. */
export function webDefaultRequest(market, volatility) {
  const data = { ...market, volatility }, info = informationDate(data);
  const settings = { model: "merton", horizon: 1, paths: 3000, seed: 20261024, driftMode: "fundamental",
    manualReturn: 0.06, lambda: 0.94, jumpIntensity: 0.35, jumpMean: -0.12, jumpVol: 0.08,
    uncertainFundamentals: true, volatilityMode: "hybrid", stockSelection: "off" };
  return {
    settings: { ...compositionSettings(settings), asOf: data.price_as_of, informationAsOf: info,
      mandate: mandate({ ...DEFAULT_MANDATE, horizon: settings.horizon }), execution: execution({ ...DEFAULT_EXECUTION }),
      macroRegimes: effectiveRegimes(regimes(structuredClone(DEFAULT_REGIMES)), "curve", data.macro || [], info).rows,
      regimeProbabilities: "curve", capital: 100000, research: {}, assetAssumptions: {},
      yieldCurve: Object.fromEntries((data.macro || []).map(r => [r.id, r.value])), volatilityData: volatility ?? null,
      account: { enabled: false, cash: 0, positions: [] }, baseline: null },
    overrides: {}, rules: { ...DEFAULT_COMPOSITION_RULES } };
}

/** The request with the extra loss taken out of each fund's published yield. */
export function request(market, volatility, extra, seed, kind = "reference") {
  if (!REQUESTS.includes(kind)) throw Error(`unknown request ${kind}`);
  const preset = kind === "reference" ? referenceRequest({ ...market, volatility }) : webDefaultRequest(market, volatility);
  preset.settings.seed = seed;
  for (const [symbol, add] of Object.entries(extra)) {
    const profile = market.assets.find(a => a.symbol === symbol)?.bond_profile;
    if (!profile) throw Error(`${symbol} has no yield profile in the snapshot`);
    preset.settings.assetAssumptions[symbol] = {
      yieldToMaturity: profile.yieldToMaturity - add, duration: profile.duration, expenseRatio: profile.expenseRatio };
  }
  return preset;
}

export function summary(model) {
  const positions = (model.positions || []).map(p => ({ symbol: p.symbol, weight: p.weight }))
    .sort((a, b) => b.weight - a.weight || (a.symbol < b.symbol ? -1 : 1));
  const share = set => positions.filter(p => set.includes(p.symbol)).reduce((s, p) => s + p.weight, 0);
  return { status: model.status, positions, corporate_credit_share: share(CORPORATE),
    expected_return: model.metrics?.meanReturn ?? null, probability_loss: model.metrics?.lossProbability ?? null };
}

function compute({ label, extra, seed, kind, marketPath, volatilityPath }) {
  const market = JSON.parse(readFileSync(marketPath, "utf8")), volatility = JSON.parse(readFileSync(volatilityPath, "utf8"));
  const preset = request(market, volatility, extra, seed, kind), { settings, overrides, rules } = preset;
  if (kind === "reference") return { convention: label, seed, ...summary(composeMultiStart(market, settings, overrides, rules, SEARCH)) };
  // As the page: independent starts with the default search, then the final choice without sampling luck.
  const data = { ...market, volatility }, proposals = startSeeds(seed >>> 0).map(start =>
    composePortfolio(data, { ...settings, seed: start }, overrides, rules, { deferRobustDecision: true }));
  return { convention: label, seed, ...summary(reconcileSession(data, settings, overrides, rules, proposals)) };
}

async function main(output = "docs/auditorias/sensibilidad-perdida-credito.json",
                    marketPath = "dist/data/market.json", volatilityPath = "dist/data/volatility.json", kind = "reference") {
  const study = JSON.parse(readFileSync(resolve(ROOT, STUDY), "utf8"));
  const marketBytes = readFileSync(resolve(ROOT, marketPath)), volatilityBytes = readFileSync(resolve(ROOT, volatilityPath));
  const market = JSON.parse(marketBytes);
  const jobs = Object.entries(conventions(study)).flatMap(([label, extra]) => SEEDS.map(seed => ({
    label, extra, seed, kind, marketPath: resolve(ROOT, marketPath), volatilityPath: resolve(ROOT, volatilityPath) })));
  const runs = await Promise.all(jobs.map(job => new Promise((done, fail) =>
    new Worker(HERE, { workerData: { module: HERE, job } }).on("message", done).on("error", fail))));
  const result = {
    schema: "credit-loss-sensitivity-v1", research_only: true,
    question: `Does the ${kind === "reference" ? "reference proposal" : "page's default proposal"} keep its credit funds if they lose what reproduced them in 2002-2022?`,
    ...(kind === "reference" ? { reference_request: REFERENCE_ID, search: SEARCH }
      : { request: "app.mjs calculationOptions(true) on a fresh workspace: funds only, information coefficient 0, curve-conditioned scenarios",
          search: { starts: MULTI_START_COUNT, per_start: "composePortfolio defaults", final_choice: "reconcileSession" } }),
    seeds: SEEDS,
    price_as_of: market.price_as_of, market_generated_at: market.generated_at,
    market_sha256: sha(marketBytes), volatility_sha256: sha(volatilityBytes), study: STUDY,
    engine_credit_loss: Object.fromEntries(["AGG", "LQD", "IGSB", "HYG"].map(s => [s, CREDIT_CONVENTIONS[s].expectedLoss])),
    extra_credit_loss: study.engine_credit_loss_extra_return,
    runs: runs.sort((a, b) => (a.convention + a.seed < b.convention + b.seed ? -1 : 1)),
    limits: "One snapshot. The sealed losses come from one period with two crises and also absorb the mismatch between Moody's spreads and each fund; they are not a better estimate, only a plausible alternative that no available data can rule out.",
  };
  writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify(result.runs.map(r => [r.convention, r.seed, Math.round(r.corporate_credit_share * 100), r.positions.map(p => p.symbol).join(" ")])));
}

if (!isMainThread && workerData?.module === HERE) parentPort.postMessage(compute(workerData.job));
else if (isMainThread && process.argv[1] && resolve(process.argv[1]) === HERE) await main(...process.argv.slice(2));
