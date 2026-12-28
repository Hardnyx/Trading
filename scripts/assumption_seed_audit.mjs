/** Whether the assumption audits measured the assumptions or the seed. Research only.
 *
 * docs/pendientes.md items 20, 22, 12 and 19: on the frozen inputs of the latest proposal sealed
 * under this engine version, and with its seed, moving one unvalidated assumption at a time changed
 * the sealed proposal in many of the 40 cases of scripts/cap_sensitivity_audit.mjs (caps, cash,
 * withholding and universe modes) and scripts/convention_sensitivity_audit.mjs. The seed also
 * drives the search and its scenarios, so a changed input can change the portfolio found without
 * changing which portfolio the engine prefers. With the unchanged assumptions and the sealed
 * budget, the four seeds of scripts/search_convergence_audit.mjs, fixed before any run, all give
 * the sealed proposal. Here the unchanged assumptions and each of the 40 variants run again with
 * the other three of those seeds, on the same inputs and budget and through each audit's own
 * computation; the sealed seed's runs are read from the archived audits, whose inputs must match.
 * Each seed's run of a variant is compared with that seed's run of the unchanged assumptions, which
 * on another day need not be the sealed proposal: a variant that moves the proposal under all four
 * seeds moves it through the assumption at this budget; one that moves it under only some shows how
 * much of the change the seed decides. A variant can also move a seed's proposal only to a portfolio
 * that another seed already gives with the unchanged assumptions, so the portfolios that no seed
 * gives without the change are counted apart. Finished runs are kept next to the output, with the
 * inputs they belong to, and a later call with the same output and inputs resumes from them.
 * Nothing is sealed, scored or changed.
 *
 *   node scripts/assumption_seed_audit.mjs <output.json> [date] [workers]
 */
import { existsSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { Worker } from "node:worker_threads";
import { cashVariants, inputFields, sealedInputs, sorted, universeVariants, variants, withholdingVariants } from "./cap_sensitivity_audit.mjs";
import { conventionVariants, GRIDS, halfLifeCopy } from "./convention_sensitivity_audit.mjs";
import { SEEDS } from "./search_convergence_audit.mjs";
import { SEARCH, turnover } from "./seal_stability_audit.mjs";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
const CAP_MODULE = resolve(ROOT, "scripts/cap_sensitivity_audit.mjs");
const CONVENTION_MODULE = resolve(ROOT, "scripts/convention_sensitivity_audit.mjs");
const TOLERANCE = 1e-9;

/** Each audit: its archive, the module whose computation it ran, its variants and how its archive names a variant. */
export const AUDITS = [
  { mode: "caps", archive: "sensibilidad-topes", module: CAP_MODULE, variants: () => variants(),
    key: r => [r.rule, r.value] },
  { mode: "cash", archive: "sensibilidad-efectivo", module: CAP_MODULE, variants: () => cashVariants(),
    key: (r, a) => r.cash_yield === a.default_cash_yield ? [null, null] : ["cashYield", r.cash_yield] },
  { mode: "withholding", archive: "sensibilidad-retencion", module: CAP_MODULE, variants: () => withholdingVariants(),
    key: (r, a) => r.withholding === a.default_withholding ? [null, null] : ["dividendWithholding", r.withholding] },
  { mode: "universe", archive: "sensibilidad-universo", module: CAP_MODULE, variants: () => universeVariants(),
    key: (r, a) => r.universe_limit === a.default_universe_limit ? [null, null] : ["compositionUniverseLimit", r.universe_limit] },
  { mode: "conventions", archive: "sensibilidad-convenciones", module: CONVENTION_MODULE, variants: () => conventionVariants(),
    key: r => [r.convention, r.value] },
];

/** The archived runs of the sealed proposal's request, by variant, after checking the archive's inputs. */
export function archivedRuns(audit, date, inputs, root = ROOT) {
  const file = `docs/auditorias/${audit.archive}-${date}.json`;
  const archive = JSON.parse(readFileSync(resolve(root, file), "utf8"));
  for (const [field, value] of [["date", date], ["seed", inputs.seed], ["market_commit", inputs.marketCommit],
    ["volatility_commit", inputs.volatilityCommit]])
    if (archive[field] !== value) throw Error(`${file}: ${field} ${archive[field]} is not ${value}`);
  if (archive.base_reproduces_sealed !== true) throw Error(`${file}: its base run does not reproduce the sealed proposal`);
  const runs = new Map();
  for (const r of archive.runs.filter(r => r.kind === "reference")) {
    const id = JSON.stringify(audit.key(r, archive));
    if (runs.has(id)) throw Error(`${file}: two reference runs for ${id}`);
    runs.set(id, r);
  }
  return { file, runs };
}

/** Run jobs in worker threads of a module, keeping each result next to the job it answers and telling `done` of each. */
export async function pool(module, jobs, workers, onResult = () => {}) {
  const out = new Array(jobs.length);
  let next = 0;
  await Promise.all(Array.from({ length: Math.min(Number(workers), jobs.length) }, () => new Promise((finish, fail) => {
    const worker = new Worker(module, { workerData: { module } });
    let current = -1, started = 0;
    const feed = () => {
      if (next >= jobs.length) return worker.terminate().then(finish);
      current = next++;
      started = Date.now();
      worker.postMessage(jobs[current]);
    };
    worker.on("message", result => {
      out[current] = { ...result, seconds: Math.round((Date.now() - started) / 1000) };
      process.stderr.write(`${out.filter(Boolean).length}/${jobs.length} ${result.rule ?? "base"} ${result.value ?? ""} ${out[current].seconds}s\n`);
      onResult(current, out[current]);
      feed();
    }).on("error", fail);
    feed();
  })));
  return out;
}

/** A portfolio as its symbols in order with weights to a millionth, so near-equal weights and position order do not count. */
const portfolioKey = positions => JSON.stringify(positions.map(p => [p.symbol, Math.round(p.weight * 1e6)])
  .sort((x, y) => x[0] < y[0] ? -1 : x[0] > y[0] ? 1 : 0));

/** How a variant's proposals compare, seed by seed, with each seed's reference (its run of the unchanged assumptions,
 *  or the sealed proposal for those runs themselves), with each other and with the portfolios in `bases`. */
export function classify(runs, references, bases = references) {
  if (references.length !== runs.length) throw Error("one reference per run");
  const moved = runs.filter((r, i) => turnover(references[i], r.positions) > TOLERANCE);
  const known = new Set(bases.map(portfolioKey)), found = new Set(runs.map(r => portfolioKey(r.positions)));
  return { seeds_moved: moved.length, seeds: runs.length, sealed_seed_moved: turnover(references[0], runs[0].positions) > TOLERANCE,
    distinct_portfolios: found.size, portfolios_no_base_gives: [...found].filter(k => !known.has(k)).length,
    moved_by: moved.length === runs.length ? "every_seed" : moved.length ? "some_seeds" : "no_seed" };
}

/** Counts by mode and overall: the variants the sealed seed moved, and under how many seeds each moves. */
export function summarize(variantsOut) {
  const tally = list => {
    const moved = list.filter(v => v.sealed_seed_moved), kept = list.filter(v => !v.sealed_seed_moved);
    return { variants: list.length, sealed_seed_moved: moved.length,
      moved_every_seed: moved.filter(v => v.moved_by === "every_seed").length,
      moved_some_seeds: moved.filter(v => v.moved_by === "some_seeds").length,
      kept_by_sealed_seed: kept.length,
      kept_moved_by_another_seed: kept.filter(v => v.moved_by !== "no_seed").length,
      one_portfolio_every_seed: list.filter(v => v.distinct_portfolios === 1).length,
      moved_only_to_base_portfolios: list.filter(v => v.moved_by !== "no_seed" && v.portfolios_no_base_gives === 0).length };
  };
  const modes = [...new Set(variantsOut.map(v => v.mode))];
  return { overall: tally(variantsOut), by_mode: Object.fromEntries(modes.map(m => [m, tally(variantsOut.filter(v => v.mode === m))])) };
}

/** The unchanged assumptions once, from the caps audit, then every variant of every audit. */
export function plan(audits = AUDITS) {
  return [{ mode: "base", audit: audits[0], variant: audits[0].variants()[0] },
    ...audits.flatMap(audit => audit.variants().filter(v => v.rule !== null).map(variant => ({ mode: audit.mode, audit, variant })))];
}

export const resultKey = (p, seed) => `${p.mode}|${p.variant.rule}|${p.variant.value}|${seed}`;

/** Each planned variant with the sealed seed's archived run and the other seeds' runs, classified against each seed's
 *  run of the unchanged assumptions; those runs themselves are classified against the sealed proposal. */
export function assemble(planned, archives, results, seed, extra, sealed) {
  const all = planned.map(p => {
    const archived = archives[p.audit.mode].runs.get(JSON.stringify([p.variant.rule, p.variant.value]));
    if (!archived) throw Error(`no archived run for ${p.audit.mode} ${p.variant.rule} ${p.variant.value}`);
    return { p, runs: [{ seed, source: "archive", status: archived.status, positions: archived.positions },
      ...extra.map(s => {
        const r = results.get(resultKey(p, s));
        if (!r || r.rule !== p.variant.rule || r.value !== p.variant.value || r.kind !== "reference")
          throw Error(`no run of ${resultKey(p, s)}`);
        return { seed: s, source: "run", status: r.status, positions: r.positions, seconds: r.seconds };
      })] };
  });
  const base = all.filter(x => x.p.mode === "base");
  if (base.length !== 1) throw Error("the plan needs the unchanged assumptions once");
  const bases = base[0].runs.map(r => r.positions);
  return all.map(({ p, runs }) => ({ mode: p.mode, rule: p.variant.rule, value: p.variant.value,
    ...classify(runs, p.mode === "base" ? runs.map(() => sealed) : bases, bases),
    runs: runs.map((r, i) => ({ ...r, turnover_vs_sealed: turnover(sealed, r.positions), turnover_vs_seed_base: turnover(bases[i], r.positions) })) }));
}

/** The finished runs kept next to an output, if they belong to these inputs and seeds. */
export function resumable(file, inputs, seeds) {
  if (!existsSync(file)) return new Map();
  const kept = JSON.parse(readFileSync(file, "utf8"));
  const expected = { date: inputs.seal.date, market_commit: inputs.marketCommit, volatility_commit: inputs.volatilityCommit, seeds };
  for (const [field, value] of Object.entries(expected))
    if (JSON.stringify(kept[field]) !== JSON.stringify(value)) throw Error(`${file}: ${field} ${JSON.stringify(kept[field])} is not ${JSON.stringify(value)}`);
  return new Map(kept.results);
}

async function main(output, date = null, workers = "4") {
  const inputs = sealedInputs(date);
  const { seal, marketCommit, volatilityCommit, seed } = inputs;
  if (seed !== SEEDS[0]) throw Error(`the sealed seed ${seed} is not the first of the convergence audit's SEEDS`);
  const extra = SEEDS.slice(1), sealed = sorted(seal.positions);
  const archives = Object.fromEntries(AUDITS.map(a => [a.mode, archivedRuns(a, seal.date, inputs)]));
  const partial = resolve(ROOT, output) + ".partial";
  const results = resumable(partial, inputs, SEEDS);
  // Keep every finished run, so a failure later does not cost the whole computation.
  const keep = () => writeFileSync(partial, JSON.stringify({ date: seal.date, market_commit: marketCommit, volatility_commit: volatilityCommit,
    seeds: SEEDS, results: [...results] }) + "\n");
  const copies = {};
  try {
    for (const value of GRIDS.reratingHalfLife) copies[value] = halfLifeCopy(value);
    const planned = plan();
    const job = (p, s) => ({ kind: "reference", ...p.variant, seed: s, marketCommit, volatilityCommit,
      ...(p.audit.module === CONVENTION_MODULE ? { modules: p.variant.rule === "reratingHalfLife" ? copies[p.variant.value] : null } : {}) });
    for (const module of [CAP_MODULE, CONVENTION_MODULE]) {
      const mine = planned.filter(p => p.audit.module === module);
      // The largest samples first, so the workers finish together.
      const order = mine.flatMap(p => extra.map(s => ({ p, s }))).filter(({ p, s }) => !results.has(resultKey(p, s)))
        .sort((a, b) => (b.p.variant.settings?.compositionUniverseLimit ?? 40) - (a.p.variant.settings?.compositionUniverseLimit ?? 40));
      await pool(module, order.map(({ p, s }) => job(p, s)), workers, (i, r) => { results.set(resultKey(order[i].p, order[i].s), r); keep(); });
    }
    const variantsOut = assemble(planned, archives, results, seed, extra, sealed);
    const base = variantsOut.find(v => v.mode === "base"), assumptions = variantsOut.filter(v => v.mode !== "base");
    const result = {
      schema: "assumption-seed-v2", research_only: true, frozen_inputs: true,
      question: "Of the changes that one unvalidated assumption made to the sealed proposal under its seed, which also appear under the other three seeds the convergence audit fixed, with the same inputs and budget?",
      compared_with: "each seed's run of the unchanged assumptions; those runs with the sealed proposal",
      ...inputFields(seal, seed, marketCommit, volatilityCommit),
      seeds: SEEDS, search: SEARCH,
      archives: Object.fromEntries(AUDITS.map(a => [a.mode, archives[a.mode].file])),
      base_reproduces_sealed_every_seed: base.seeds_moved === 0,
      summary: summarize(assumptions),
      variants: variantsOut,
      limits: "One sealed day, one budget and four seeds, the sealed one included; a change seen under all four is not shown for every seed or for a larger budget, and one seen under some is not shown to vanish with more seeds. On a day when the seeds already disagree without any change, a variant can move a seed's proposal only because it changes what that seed's search finds. Only the sealed proposal's request is repeated: the page's default keeps its own seed. It separates what the seed decides from what the assumption decides at this budget; it does not say which assumption is right, nor which portfolio earns more.",
    };
    writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
    rmSync(partial, { force: true });
    console.log(JSON.stringify({ base_reproduces_sealed_every_seed: result.base_reproduces_sealed_every_seed, summary: result.summary,
      variants: variantsOut.map(v => [v.mode, v.rule, v.value, v.moved_by, v.seeds_moved, v.distinct_portfolios]) }));
  } finally {
    for (const dir of Object.values(copies)) rmSync(dir, { recursive: true, force: true });
  }
}

if (process.argv[1] && resolve(process.argv[1]) === HERE) await main(...process.argv.slice(2));
