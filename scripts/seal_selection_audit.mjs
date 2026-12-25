/** Does the engine's final choice tell apart the proposals the stability audit compared? Research only.
 *
 * The frozen-input stability audit (docs/auditorias/estabilidad-propuesta-sellada-2026-12-24.json)
 * found that a second search seed changes the sealed proposal of the same day, and that the sealed
 * proposal changes a lot from one day to the next. The search seed changes only the candidates:
 * the engine's final choice (selectReliableCandidate) always draws its decision paths from
 * DECISION_EXPERIMENT_SEEDS. This audit gives that final choice exactly two portfolios, on the
 * frozen inputs of one day, with the seal's path count, and records its own verdict on the one it
 * ranks second: a practical tie (its opportunity loss is bounded by the engine's indifference
 * threshold), unresolved (not shown to lose more than that threshold), or clearly worse.
 *
 * Same day: the sealed proposal and the second seed's, on that day's inputs. A clearly worse one
 * means that seed's search missed a portfolio the engine itself ranks higher: search uncertainty.
 * Day to day: yesterday's sealed proposal and today's, on today's inputs. A tie or an unresolved
 * pair means today's data did not require the change; yesterday's being clearly worse, infeasible
 * or no longer admissible means it did. Every day carries the same engine version, so no change
 * comes from a model correction.
 *
 * With two portfolios the engine's multiplicity correction is smaller than in the seal's own pool,
 * so a difference is easier to resolve here than in the seal. Nothing is sealed, scored or changed.
 *
 *   node scripts/seal_selection_audit.mjs <output.json> [workers]
 */
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { Worker, isMainThread, parentPort, workerData } from "node:worker_threads";
import { referenceRequest } from "../dist/assets/js/reference-preset.mjs?v=0.35.0";
import { prepareComposition, validWeights } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { selectReliableCandidate } from "../dist/assets/js/reliable-selection.mjs?v=0.35.0";
import { DECISION_EXPERIMENT_SEEDS } from "../dist/assets/js/robust-decision.mjs?v=0.35.0";
import { MODEL_VERSION } from "../dist/assets/js/policy.mjs?v=0.35.0";
import { turnover } from "./seal_stability_audit.mjs";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
export const STABILITY = "docs/auditorias/estabilidad-propuesta-sellada-2026-12-24.json";
/** finalizeCompositionDecision gives the final choice max(100, min(1000, finalPaths)) paths; the seal's finalPaths is 3000. */
export const SELECTION_PATHS = 1000;
const SAME = 1e-6;
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const show = (commit, path) => execFileSync("git", ["show", `${commit}:${path}`], { cwd: ROOT, maxBuffer: 1 << 30 });

/** The engine's verdict on the portfolio it ranks second, from its own regret bounds. */
export function verdict(a, b, indifference) {
  if (!a || !b) return { verdict: "not_comparable", missing: [!a && "a", !b && "b"].filter(Boolean) };
  if (!a.feasible || !b.feasible)
    return { verdict: a.feasible || b.feasible ? "one_infeasible" : "both_infeasible",
      infeasible: [!a.feasible && "a", !b.feasible && "b"].filter(Boolean) };
  const leader = a.leader ? "a" : "b", second = leader === "a" ? b : a;
  return { verdict: second.regret.upper <= indifference ? "tie" : second.regret.lower <= indifference ? "unresolved" : "worse",
    leader, second_regret: second.regret };
}

export function compute({ date, pair, marketCommit, volatilityCommit, a, b }) {
  const record = JSON.parse(readFileSync(resolve(ROOT, "data/forecasts", `${date}.json`), "utf8"));
  const marketBytes = show(marketCommit, "dist/data/market.json"), volatilityBytes = show(volatilityCommit, "dist/data/volatility.json");
  if (sha(marketBytes) !== record.market_sha256 || sha(volatilityBytes) !== record.volatility_sha256)
    throw Error(`${date}: the inputs are not the ones the seal recorded`);
  const market = JSON.parse(marketBytes), volatility = JSON.parse(volatilityBytes);
  const preset = referenceRequest({ ...market, volatility });
  preset.settings.seed = record.model_settings.seed;
  const x = prepareComposition(market, preset.settings, preset.overrides, preset.rules);
  const result = selectReliableCandidate(x, [a, b], { paths: SELECTION_PATHS, validWeights, starts: 2 });
  const leader = result.selection.pointLeader?.positions;
  const entry = positions => {
    const c = result.selection.candidates.find(r => turnover(r.positions, positions) < SAME);
    return c ? { feasible: c.feasible, leader: !!leader && turnover(leader, positions) < SAME,
      worst_certainty_equivalent: c.worstCertaintyEquivalent,
      regret: c.regret ? { gain: c.regret.gain, lower: c.regret.lowerGain, upper: c.regret.upperGain } : null } : null;
  };
  // Why the final choice did not take a portfolio in: the same checks, in the same order, as its add().
  const excluded = positions => {
    const absent = positions.filter(p => !x.assets.some(asset => asset.symbol === p.symbol)).map(p => p.symbol);
    if (absent.length) return { reason: "absent_from_universe", symbols: absent };
    const w = x.assets.map(asset => Math.round((positions.find(p => p.symbol === asset.symbol)?.weight || 0) * 1e8) / 1e8);
    const blocked = x.assets.filter((asset, i) => w[i] > 1e-8 && !x.buyAllowed[i]).map(asset => asset.symbol);
    if (blocked.length) return { reason: "not_buyable", symbols: blocked };
    return { reason: validWeights(w, x) ? "trade_plan_or_screen" : "invalid_weights" };
  };
  const indifference = result.selection.indifferenceDollars;
  const ea = entry(a), eb = entry(b);
  return { date, pair, capital: x.current.capital, indifference_dollars: indifference, simulated_assets: x.assets.length,
    a: ea ?? { excluded: excluded(a) }, b: eb ?? { excluded: excluded(b) }, ...verdict(ea, eb, indifference) };
}

async function main(output, workers = "4") {
  const stability = JSON.parse(readFileSync(resolve(ROOT, STABILITY), "utf8"));
  if (stability.engine_version !== MODEL_VERSION) throw Error("the stability audit is of another engine version");
  const rows = stability.rows;
  const jobs = [
    ...rows.filter(r => turnover(r.rerun_sealed_seed, r.second_seed) > SAME).map(r => ({ date: r.date, pair: "same-day",
      marketCommit: r.market_commit, volatilityCommit: r.volatility_commit, a: r.sealed, b: r.second_seed })),
    ...rows.slice(1).flatMap((r, i) => turnover(rows[i].sealed, r.sealed) > SAME ? [{ date: r.date, pair: "day-to-day",
      previous_date: rows[i].date, marketCommit: r.market_commit, volatilityCommit: r.volatility_commit, a: rows[i].sealed, b: r.sealed }] : []),
  ];
  const results = [];
  let next = 0;
  await Promise.all(Array.from({ length: Number(workers) }, () => new Promise((done, fail) => {
    const worker = new Worker(HERE, { workerData: { module: HERE } });
    const feed = () => next < jobs.length ? worker.postMessage(jobs[next++]) : worker.terminate().then(done);
    worker.on("message", result => { results.push(result); feed(); }).on("error", fail);
    feed();
  })));
  const ordered = jobs.map(j => ({ ...(j.previous_date ? { previous_date: j.previous_date } : {}),
    ...results.find(r => r.date === j.date && r.pair === j.pair) }));
  const count = (pair, test) => ordered.filter(r => r.pair === pair && test(r)).length;
  const median = values => { const v = [...values].sort((p, q) => p - q), m = v.length >> 1; return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2; };
  const medians = regrets => regrets.length ? { median_gain: median(regrets.map(r => r.gain)),
    median_lower: median(regrets.map(r => r.lower)), median_upper: median(regrets.map(r => r.upper)) } : null;
  const tally = (pair, a, b) => ({
    compared: count(pair, () => true),
    tie: count(pair, r => r.verdict === "tie"), unresolved: count(pair, r => r.verdict === "unresolved"),
    [`${a}_worse`]: count(pair, r => r.verdict === "worse" && r.leader === "b"),
    [`${b}_worse`]: count(pair, r => r.verdict === "worse" && r.leader === "a"),
    [`${a}_infeasible`]: count(pair, r => r.verdict === "one_infeasible" && r.infeasible[0] === "a"),
    [`${b}_infeasible`]: count(pair, r => r.verdict === "one_infeasible" && r.infeasible[0] === "b"),
    both_infeasible: count(pair, r => r.verdict === "both_infeasible"),
    [`${a}_not_admissible`]: count(pair, r => r.verdict === "not_comparable" && r.missing.includes("a")),
    [`${b}_not_admissible`]: count(pair, r => r.verdict === "not_comparable" && r.missing.includes("b")),
    not_admissible_reasons: Object.fromEntries([...new Set(ordered.filter(r => r.pair === pair && r.verdict === "not_comparable")
      .flatMap(r => r.missing.map(k => r[k].excluded.reason)))].sort().map(reason => [reason,
      ordered.filter(r => r.pair === pair && r.verdict === "not_comparable" && r.missing.some(k => r[k].excluded.reason === reason)).length])),
    second_regret_dollars: medians(ordered.filter(r => r.pair === pair && r.second_regret).map(r => r.second_regret)),
  });
  const result = {
    schema: "seal-selection-audit-v1", research_only: true, frozen_inputs: true,
    question: "Does the engine's own final choice tell apart the portfolios the stability audit compared?",
    engine_version: MODEL_VERSION, stability_audit: STABILITY,
    final_choice: { function: "selectReliableCandidate", paths: SELECTION_PATHS, decision_seeds: DECISION_EXPERIMENT_SEEDS,
      candidates: 2, rule: "tie: regret upper bound within the indifference threshold; unresolved: lower bound within it; worse: lower bound above it" },
    days: rows.length, first_date: rows[0].date, last_date: rows.at(-1).date,
    identical_same_day: rows.length - count("same-day", () => true),
    identical_day_to_day: rows.length - 1 - count("day-to-day", () => true),
    same_day: tally("same-day", "sealed", "second_seed"),
    day_to_day: tally("day-to-day", "yesterday", "today"),
    rows: ordered,
    limits: "One second seed per day. The verdicts rest on the engine's own model and Monte Carlo bounds, not on outcomes; a tie means the engine cannot tell the portfolios apart, not that they would earn the same. With two candidates the multiplicity correction is smaller than in the seal's pool.",
  };
  writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify({ same_day: result.same_day, day_to_day: result.day_to_day,
    identical_same_day: result.identical_same_day, identical_day_to_day: result.identical_day_to_day }));
}

if (!isMainThread && workerData?.module === HERE) parentPort.on("message", job => parentPort.postMessage(compute(job)));
else if (isMainThread && process.argv[1] && resolve(process.argv[1]) === HERE) await main(...process.argv.slice(2));
