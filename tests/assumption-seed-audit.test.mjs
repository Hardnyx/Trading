import test from "node:test";
import assert from "node:assert/strict";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { AUDITS, archivedRuns, assemble, classify, plan, pool, resultKey, resumable, summarize } from "../scripts/assumption_seed_audit.mjs";
import { sealedInputs, sorted } from "../scripts/cap_sensitivity_audit.mjs";
import { SEEDS } from "../scripts/search_convergence_audit.mjs";
import { turnover } from "../scripts/seal_stability_audit.mjs";

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const ARCHIVES = ["2026-10-30", "2026-11-30", "2026-12-24"].map(d => resolve(ROOT, `docs/auditorias/semillas-supuestos-${d}.json`));
const sealed = [{ symbol: "LQD", weight: 0.35 }, { symbol: "SPY", weight: 0.35 }, { symbol: "IGSB", weight: 0.25 }, { symbol: "CASH", weight: 0.05 }];
const other = [{ symbol: "IGSB", weight: 0.35 }, { symbol: "TIP", weight: 0.35 }, { symbol: "SHV", weight: 0.25 }, { symbol: "CASH", weight: 0.05 }];
const third = [{ symbol: "CASH", weight: 1 }];
const runsOf = (...portfolios) => portfolios.map((positions, i) => ({ seed: SEEDS[i], positions }));
const four = p => [p, p, p, p];

test("the plan repeats the unchanged assumptions once and each of the 40 variants of the five audits", () => {
  const planned = plan();
  assert.equal(planned.length, 41);
  assert.deepEqual(planned.map(p => p.mode).filter((m, i, a) => a.indexOf(m) === i), ["base", "caps", "cash", "withholding", "universe", "conventions"]);
  assert.deepEqual(Object.fromEntries(AUDITS.map(a => [a.mode, planned.filter(p => p.mode === a.mode).length])),
    { caps: 16, cash: 4, withholding: 4, universe: 4, conventions: 12 });
  assert.equal(new Set(planned.map(p => resultKey(p, SEEDS[1]))).size, 41);
  assert.equal(planned[0].variant.rule, null);
  assert.deepEqual(planned[0].variant.rules, AUDITS[0].variants()[0].rules);
  // The other seeds are the convergence audit's, fixed before any run, after the sealed one.
  assert.deepEqual(SEEDS, [20261024, 20261025, 20261026, 20261027]);
});

test("each variant has its archived run with the sealed seed, and an archive with other inputs is refused", () => {
  const inputs = sealedInputs("2026-12-24");
  for (const audit of AUDITS) {
    const { runs } = archivedRuns(audit, "2026-12-24", inputs);
    for (const v of audit.variants()) assert.ok(runs.get(JSON.stringify([v.rule, v.value])), `${audit.mode} ${v.rule} ${v.value}`);
  }
  const dir = mkdtempSync(join(tmpdir(), "seed-audit-"));
  try {
    mkdirSync(join(dir, "docs/auditorias"), { recursive: true });
    const file = "docs/auditorias/sensibilidad-efectivo-2026-12-24.json";
    for (const [field, value] of [["seed", 1], ["market_commit", "0".repeat(40)], ["base_reproduces_sealed", false]]) {
      const archive = JSON.parse(readFileSync(resolve(ROOT, file), "utf8"));
      archive[field] = value;
      writeFileSync(join(dir, file), JSON.stringify(archive));
      assert.throws(() => archivedRuns(AUDITS[1], "2026-12-24", inputs, dir), field === "base_reproduces_sealed" ? /does not reproduce/ : new RegExp(field));
    }
    cpSync(resolve(ROOT, file), join(dir, file));
    const archive = JSON.parse(readFileSync(join(dir, file), "utf8"));
    archive.runs.push(archive.runs.find(r => r.kind === "reference" && r.cash_yield === 0.03));
    writeFileSync(join(dir, file), JSON.stringify(archive));
    assert.throws(() => archivedRuns(AUDITS[1], "2026-12-24", inputs, dir), /two reference runs/);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test("a variant moves the proposal under every seed, some seeds or none", () => {
  const same = four(sealed);
  assert.deepEqual(classify(runsOf(sealed, sealed, sealed, sealed), same),
    { seeds_moved: 0, seeds: 4, sealed_seed_moved: false, distinct_portfolios: 1, portfolios_no_base_gives: 0, moved_by: "no_seed" });
  assert.deepEqual(classify(runsOf(other, other, other, other), same),
    { seeds_moved: 4, seeds: 4, sealed_seed_moved: true, distinct_portfolios: 1, portfolios_no_base_gives: 1, moved_by: "every_seed" });
  assert.deepEqual(classify(runsOf(other, sealed, third, other), same),
    { seeds_moved: 3, seeds: 4, sealed_seed_moved: true, distinct_portfolios: 3, portfolios_no_base_gives: 2, moved_by: "some_seeds" });
  assert.deepEqual(classify(runsOf(sealed, other, sealed, sealed), same),
    { seeds_moved: 1, seeds: 4, sealed_seed_moved: false, distinct_portfolios: 2, portfolios_no_base_gives: 1, moved_by: "some_seeds" });
  // Weights within a millionth are the same portfolio; the order of positions does not matter.
  const nudged = sealed.map(p => ({ ...p, weight: p.weight + 1e-12 })).reverse();
  const near = classify(runsOf(sealed, nudged, sealed, sealed), same);
  assert.equal(near.moved_by, "no_seed");
  assert.equal(near.distinct_portfolios, 1);
  assert.equal(near.portfolios_no_base_gives, 0);
  const off = sealed.map((p, i) => ({ ...p, weight: p.weight + (i ? 0 : 2e-6) - (i === 1 ? 2e-6 : 0) }));
  assert.equal(classify(runsOf(sealed, off, sealed, sealed), same).distinct_portfolios, 2);
  assert.throws(() => classify(runsOf(sealed, sealed, sealed, sealed), [sealed]), /one reference per run/);
  const v = (mode, ...p) => ({ mode, ...classify(runsOf(...p), same) });
  assert.deepEqual(summarize([v("caps", other, other, other, other), v("caps", other, sealed, sealed, sealed),
    v("cash", sealed, sealed, sealed, sealed), v("cash", sealed, third, sealed, sealed)]), {
    overall: { variants: 4, sealed_seed_moved: 2, moved_every_seed: 1, moved_some_seeds: 1, kept_by_sealed_seed: 2,
      kept_moved_by_another_seed: 1, one_portfolio_every_seed: 2, moved_only_to_base_portfolios: 0 },
    by_mode: {
      caps: { variants: 2, sealed_seed_moved: 2, moved_every_seed: 1, moved_some_seeds: 1, kept_by_sealed_seed: 0,
        kept_moved_by_another_seed: 0, one_portfolio_every_seed: 1, moved_only_to_base_portfolios: 0 },
      cash: { variants: 2, sealed_seed_moved: 0, moved_every_seed: 0, moved_some_seeds: 0, kept_by_sealed_seed: 2,
        kept_moved_by_another_seed: 1, one_portfolio_every_seed: 1, moved_only_to_base_portfolios: 0 } } });
});

test("on a day when the seeds disagree, each seed is compared with its own run of the unchanged assumptions", () => {
  // The unchanged assumptions give the sealed proposal under two seeds and another portfolio under the other two.
  const bases = [sealed, other, sealed, other];
  // Swapping which seed finds which of those two portfolios moves every seed, but to nothing the seeds did not already give.
  const swapped = classify(runsOf(other, sealed, other, sealed), bases);
  assert.deepEqual(swapped, { seeds_moved: 4, seeds: 4, sealed_seed_moved: true, distinct_portfolios: 2, portfolios_no_base_gives: 0,
    moved_by: "every_seed" });
  // The same runs as the unchanged ones move nothing, though two of them are not the sealed proposal.
  assert.equal(classify(runsOf(...bases), bases).moved_by, "no_seed");
  const fresh = classify(runsOf(third, third, sealed, other), bases);
  assert.deepEqual([fresh.seeds_moved, fresh.moved_by, fresh.portfolios_no_base_gives], [2, "some_seeds", 1]);
  const summary = summarize([{ mode: "caps", ...swapped }, { mode: "caps", ...fresh }]).overall;
  assert.equal(summary.moved_only_to_base_portfolios, 1);
  assert.equal(summary.moved_every_seed, 1);
});

test("assembling refuses a missing or mislabelled run", () => {
  const inputs = sealedInputs("2026-12-24");
  const planned = plan().slice(0, 2), extra = SEEDS.slice(1);
  const archives = Object.fromEntries(AUDITS.map(a => [a.mode, archivedRuns(a, "2026-12-24", inputs)]));
  const fill = (p, s) => ({ kind: "reference", rule: p.variant.rule, value: p.variant.value, status: "proposed", positions: sealed, seconds: 1 });
  const results = new Map(planned.flatMap(p => extra.map(s => [resultKey(p, s), fill(p, s)])));
  const out = assemble(planned, archives, results, SEEDS[0], extra, sealed);
  assert.deepEqual(out.map(v => [v.mode, v.rule, v.value, v.runs.map(r => r.source)]),
    [["base", null, null, ["archive", "run", "run", "run"]], ["caps", "maxGlobal", 0.25, ["archive", "run", "run", "run"]]]);
  assert.equal(out[1].sealed_seed_moved, true);
  // The sealed seed's archived run of maxGlobal 0.25 moved it; the other seeds' filled runs equal their unchanged runs.
  assert.deepEqual(out[1].runs.map(r => r.turnover_vs_seed_base > 1e-9), [true, false, false, false]);
  assert.equal(out[1].moved_by, "some_seeds");
  // A seed whose unchanged run is another portfolio: the base is compared with the sealed proposal, the variant with that run.
  const shifted = new Map(results);
  shifted.set(resultKey(planned[0], SEEDS[2]), { ...fill(planned[0]), positions: other });
  const moved = assemble(planned, archives, shifted, SEEDS[0], extra, sealed);
  assert.deepEqual([moved[0].seeds_moved, moved[0].moved_by], [1, "some_seeds"]);
  assert.deepEqual(moved[1].runs.map(r => r.turnover_vs_seed_base > 1e-9), [true, false, true, false]);
  assert.throws(() => assemble(planned.slice(1), archives, results, SEEDS[0], extra, sealed), /unchanged assumptions once/);
  const missing = new Map(results);
  missing.delete(resultKey(planned[1], SEEDS[2]));
  assert.throws(() => assemble(planned, archives, missing, SEEDS[0], extra, sealed), /no run of caps\|maxGlobal\|0.25\|20261026/);
  const wrong = new Map(results);
  wrong.set(resultKey(planned[1], SEEDS[3]), { ...fill(planned[1]), value: 0.3 });
  assert.throws(() => assemble(planned, archives, wrong, SEEDS[0], extra, sealed), /no run of/);
});

test("the pool returns only after every job, and reports each result once as it arrives", async () => {
  // A worker that answers each job after a pause that shrinks with its index, so later jobs can finish first.
  const dir = mkdtempSync(join(tmpdir(), "seed-pool-"));
  const module = join(dir, "echo.mjs");
  writeFileSync(module, 'import { parentPort } from "node:worker_threads";\n' +
    'parentPort.on("message", job => setTimeout(() => parentPort.postMessage({ rule: job.rule, value: job.value }), 60 - 5 * job.value));\n');
  try {
    const jobs = Array.from({ length: 11 }, (_, i) => ({ rule: "r", value: i }));
    const seen = [];
    const out = await pool(module, jobs, 3, (index, result) => seen.push([index, result.value]));
    assert.deepEqual(out.map(r => r.value), jobs.map(j => j.value));
    assert.equal(seen.length, jobs.length);
    assert.deepEqual(seen.map(([index]) => index).sort((x, y) => x - y), jobs.map((_, i) => i));
    assert.ok(seen.every(([index, value]) => index === value));
    assert.deepEqual(await pool(module, [], 3, () => assert.fail("no job, no result")), []);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test("finished runs resume only for the same inputs and seeds", () => {
  const inputs = sealedInputs("2026-12-24");
  const dir = mkdtempSync(join(tmpdir(), "seed-resume-"));
  try {
    const file = join(dir, "out.json.partial");
    assert.equal(resumable(file, inputs, SEEDS).size, 0);
    const kept = { date: "2026-12-24", market_commit: inputs.marketCommit, volatility_commit: inputs.volatilityCommit, seeds: SEEDS,
      results: [["base|null|null|20261025", { kind: "reference", rule: null, value: null, positions: sealed }]] };
    writeFileSync(file, JSON.stringify(kept));
    assert.deepEqual([...resumable(file, inputs, SEEDS).keys()], ["base|null|null|20261025"]);
    for (const [field, value] of [["date", "2026-11-30"], ["market_commit", "0".repeat(40)], ["seeds", [1, 2, 3, 4]]]) {
      writeFileSync(file, JSON.stringify({ ...kept, [field]: value }));
      assert.throws(() => resumable(file, inputs, SEEDS), new RegExp(field));
    }
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

for (const ARCHIVE of ARCHIVES) test(`the archived audit ${ARCHIVE.slice(-15, -5)} agrees with its runs and with the five archives it reads`,
  { skip: !existsSync(ARCHIVE) }, () => {
  const a = JSON.parse(readFileSync(ARCHIVE, "utf8"));
  const inputs = sealedInputs(a.date);
  assert.equal(a.schema, "assumption-seed-v2");
  assert.equal(a.compared_with, "each seed's run of the unchanged assumptions; those runs with the sealed proposal");
  assert.equal(a.research_only && a.frozen_inputs, true);
  assert.deepEqual(a.seeds, SEEDS);
  assert.equal(a.market_commit, inputs.marketCommit);
  assert.equal(a.volatility_commit, inputs.volatilityCommit);
  assert.equal(a.seed, inputs.seed);
  const seal = sorted(inputs.seal.positions);
  assert.deepEqual(a.sealed, seal);
  const planned = plan();
  assert.deepEqual(a.variants.map(v => [v.mode, v.rule, v.value]), planned.map(p => [p.mode, p.variant.rule, p.variant.value]));
  const bases = a.variants[0].runs.map(r => r.positions);
  for (const v of a.variants) {
    const audit = AUDITS.find(x => x.mode === (v.mode === "base" ? "caps" : v.mode));
    const archived = archivedRuns(audit, a.date, inputs).runs.get(JSON.stringify([v.rule, v.value]));
    assert.deepEqual(v.runs[0], { seed: SEEDS[0], source: "archive", status: archived.status, positions: archived.positions,
      turnover_vs_sealed: turnover(seal, archived.positions), turnover_vs_seed_base: turnover(bases[0], archived.positions) });
    assert.deepEqual(v.runs.map(r => r.seed), SEEDS);
    assert.deepEqual(v.runs.slice(1).map(r => r.source), ["run", "run", "run"]);
    v.runs.forEach((r, i) => {
      assert.equal(r.turnover_vs_sealed, turnover(seal, r.positions));
      assert.equal(r.turnover_vs_seed_base, turnover(bases[i], r.positions));
    });
    const { runs, mode, rule, value, ...classes } = v;
    const plain = runs.map(({ seed, positions }) => ({ seed, positions }));
    assert.deepEqual(classes, classify(plain, mode === "base" ? four(seal) : bases, bases), `${mode} ${rule} ${value}`);
  }
  assert.equal(a.base_reproduces_sealed_every_seed, a.variants[0].seeds_moved === 0);
  assert.deepEqual(a.summary, summarize(a.variants.filter(v => v.mode !== "base")));
  // The sealed seed moves the proposal in as many of the 40 variants as the five audits report.
  const reported = AUDITS.reduce((n, audit) => n + [...archivedRuns(audit, a.date, inputs).runs.values()]
    .filter(r => r.turnover_vs_base > 1e-9).length, 0);
  assert.equal(a.summary.overall.sealed_seed_moved, reported);
  assert.equal(a.summary.overall.variants, 40);
});
