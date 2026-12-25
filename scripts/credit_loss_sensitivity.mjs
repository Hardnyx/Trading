/** How the reference proposal depends on the credit loss the engine assumes. Research only.
 *
 * One frozen snapshot and volatility calibration, the reference request the daily seal uses,
 * the same search, and two seeds. Only one input changes: the expected credit loss of AGG, LQD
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
import { composeMultiStart } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { CREDIT_CONVENTIONS } from "../dist/assets/js/research-model.mjs?v=0.35.0";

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

/** The reference request with the extra loss taken out of each fund's published yield. */
export function request(market, volatility, extra, seed) {
  const preset = referenceRequest({ ...market, volatility });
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

function compute({ label, extra, seed, marketPath, volatilityPath }) {
  const market = JSON.parse(readFileSync(marketPath, "utf8")), volatility = JSON.parse(readFileSync(volatilityPath, "utf8"));
  const preset = request(market, volatility, extra, seed);
  return { convention: label, seed, ...summary(composeMultiStart(market, preset.settings, preset.overrides, preset.rules, SEARCH)) };
}

async function main(output = "docs/auditorias/sensibilidad-perdida-credito.json",
                    marketPath = "dist/data/market.json", volatilityPath = "dist/data/volatility.json") {
  const study = JSON.parse(readFileSync(resolve(ROOT, STUDY), "utf8"));
  const marketBytes = readFileSync(resolve(ROOT, marketPath)), volatilityBytes = readFileSync(resolve(ROOT, volatilityPath));
  const market = JSON.parse(marketBytes);
  const jobs = Object.entries(conventions(study)).flatMap(([label, extra]) => SEEDS.map(seed => ({
    label, extra, seed, marketPath: resolve(ROOT, marketPath), volatilityPath: resolve(ROOT, volatilityPath) })));
  const runs = await Promise.all(jobs.map(job => new Promise((done, fail) =>
    new Worker(HERE, { workerData: { module: HERE, job } }).on("message", done).on("error", fail))));
  const result = {
    schema: "credit-loss-sensitivity-v1", research_only: true,
    question: "Does the reference proposal keep its credit funds if they lose what reproduced them in 2002-2022?",
    reference_request: REFERENCE_ID, search: SEARCH, seeds: SEEDS,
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
