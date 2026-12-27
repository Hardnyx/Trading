/** Whether the sealed proposal's search converges when it gets more budget. Research only.
 *
 * docs/pendientes.md items 20 and 21: another search seed changes the sealed proposal of the same
 * day by 34 % on average (scripts/seal_stability_audit.mjs), and nothing shows whether the finite
 * search converges. On the inputs of scripts/cap_sensitivity_audit.mjs (a proposal sealed under this
 * engine version, read back from Git by SHA-256), the seal's own computation runs with four seeds
 * under three budgets fixed before any run: the sealed one, four times the candidates, and four
 * times the search paths, with the same final paths. If more budget made the seeds agree, the
 * differences between seeds would be search noise that budget removes; if they still disagree, the
 * search keeps finding different portfolios. For each pair of different portfolios found, the
 * engine's own final choice (scripts/seal_selection_audit.mjs compute) then says on the same inputs
 * whether it can tell them apart. Nothing is sealed, scored or changed.
 *
 *   node scripts/search_convergence_audit.mjs <output.json> [date] [workers]
 */
import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { isMainThread, parentPort, workerData } from "node:worker_threads";
import { referenceRequest } from "../dist/assets/js/reference-preset.mjs?v=0.35.0";
import { composeMultiStart, DEFAULT_COMPOSITION_RULES, MULTI_START_COUNT } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { inputFields, runJobs, sealedInputs, sorted } from "./cap_sensitivity_audit.mjs";
import { SEARCH, turnover } from "./seal_stability_audit.mjs";
import { compute as finalChoice, SELECTION_PATHS } from "./seal_selection_audit.mjs";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
/** The sealed seed first, then three more, fixed before any run. */
export const SEEDS = [20261024, 20261025, 20261026, 20261027];
/** The sealed search, then four times its candidates, then four times its search paths. */
export const BUDGETS = {
  sealed: { ...SEARCH },
  candidates_x4: { ...SEARCH, candidates: SEARCH.candidates * 4 },
  paths_x4: { ...SEARCH, paths: SEARCH.paths * 4 },
};

/** Every pair of seeds: turnover between their proposals. */
export function pairs(runs) {
  const out = [];
  for (let i = 0; i < runs.length; i++)
    for (let j = i + 1; j < runs.length; j++)
      out.push({ seeds: [runs[i].seed, runs[j].seed], turnover: turnover(runs[i].positions, runs[j].positions) });
  return out;
}

/** Mean and largest turnover between seeds, and how many different portfolios they found. */
export function agreement(runs) {
  const p = pairs(runs), key = r => JSON.stringify(r.positions.map(x => [x.symbol, Math.round(x.weight * 1e6)]));
  return { pairs: p.length, mean_turnover: p.reduce((s, x) => s + x.turnover, 0) / p.length,
    max_turnover: Math.max(...p.map(x => x.turnover)), identical_pairs: p.filter(x => x.turnover < 1e-9).length,
    distinct_portfolios: new Set(runs.map(key)).size };
}

function compute({ budget, seed, marketCommit, volatilityCommit }) {
  const show = path => JSON.parse(execFileSync("git", ["show", `${path[0]}:${path[1]}`], { cwd: ROOT, maxBuffer: 1 << 30 }));
  const market = show([marketCommit, "dist/data/market.json"]), volatility = show([volatilityCommit, "dist/data/volatility.json"]);
  const preset = referenceRequest({ ...market, volatility });
  preset.settings.seed = seed;
  const started = Date.now();
  const model = composeMultiStart(market, preset.settings, preset.overrides, { ...DEFAULT_COMPOSITION_RULES }, BUDGETS[budget]);
  return { kind: budget, rule: null, value: seed, status: model.status, positions: sorted(model.positions || []),
    seconds: Math.round((Date.now() - started) / 1000) };
}

async function main(output, date = null, workers = "4") {
  const { seal, marketCommit, volatilityCommit, seed: sealedSeed } = sealedInputs(date);
  if (sealedSeed !== SEEDS[0]) throw Error(`the sealed seed ${sealedSeed} is not the first of SEEDS`);
  // The costlier budgets first, so the workers finish together.
  const order = ["candidates_x4", "paths_x4", "sealed"];
  const jobs = order.flatMap(budget => SEEDS.map(seed => ({ budget, seed, marketCommit, volatilityCommit })));
  const find = await runJobs(jobs.map(j => ({ ...j, kind: j.budget, rule: null, value: j.seed })), workers, HERE);
  const runs = Object.keys(BUDGETS).flatMap(budget => SEEDS.map(seed => {
    const r = find(budget, null, seed);
    return { budget, seed, status: r.status, positions: r.positions, seconds: r.seconds,
      turnover_vs_sealed: turnover(sorted(seal.positions), r.positions) };
  }));
  // The engine's own final choice between each pair of different portfolios the runs found.
  const distinct = [];
  for (const r of runs) if (!distinct.some(d => turnover(d, r.positions) < 1e-9)) distinct.push(r.positions);
  const choices = [];
  for (let i = 0; i < distinct.length; i++)
    for (let j = i + 1; j < distinct.length; j++) {
      const c = finalChoice({ date: seal.date, pair: "found", marketCommit, volatilityCommit, a: distinct[i], b: distinct[j] });
      choices.push({ a: distinct[i], b: distinct[j], turnover: turnover(distinct[i], distinct[j]), verdict: c.verdict,
        leader: c.leader ?? null, second_regret: c.second_regret ?? null, indifference_dollars: c.indifference_dollars, capital: c.capital });
    }
  const result = {
    schema: "search-convergence-v1", research_only: true, frozen_inputs: true,
    question: "Do the seeds of the sealed proposal's search agree more when the search gets four times the candidates or four times the search paths?",
    ...inputFields(seal, sealedSeed, marketCommit, volatilityCommit),
    seeds: SEEDS, budgets: BUDGETS, starts_per_search: MULTI_START_COUNT,
    base_reproduces_sealed: runs.find(r => r.budget === "sealed" && r.seed === SEEDS[0]).turnover_vs_sealed < 1e-9,
    agreement: Object.fromEntries(Object.keys(BUDGETS).map(b => [b, agreement(runs.filter(r => r.budget === b))])),
    pair_turnovers: Object.fromEntries(Object.keys(BUDGETS).map(b => [b, pairs(runs.filter(r => r.budget === b))])),
    runs,
    final_choice: { function: "selectReliableCandidate via scripts/seal_selection_audit.mjs compute", paths: SELECTION_PATHS,
      rule: "tie: regret upper bound within the indifference threshold; unresolved: lower bound within it; worse: lower bound above it",
      pairs: choices },
    limits: "One sealed day, four seeds and three budgets; four times the budget is not the limit of a search, and the final paths stay at the sealed number. It measures whether more budget makes the seeds agree, not whether the portfolio found is better.",
  };
  writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify({ base_reproduces_sealed: result.base_reproduces_sealed, agreement: result.agreement,
    final_choice: choices.map(c => [c.verdict, c.leader, c.second_regret]),
    runs: runs.map(r => [r.budget, r.seed, r.seconds, r.positions.map(p => `${p.symbol}:${Math.round(p.weight * 100)}`).join(" ")]) }));
}

if (!isMainThread && workerData?.module === HERE) parentPort.on("message", job => parentPort.postMessage(compute(job)));
else if (isMainThread && process.argv[1] && resolve(process.argv[1]) === HERE) await main(...process.argv.slice(2));
