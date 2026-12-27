import test from "node:test";
import assert from "node:assert/strict";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { AUDITS, archivedRuns, assemble, classify, plan, resultKey, summarize } from "../scripts/assumption_seed_audit.mjs";
import { sealedInputs, sorted } from "../scripts/cap_sensitivity_audit.mjs";
import { SEEDS } from "../scripts/search_convergence_audit.mjs";
import { turnover } from "../scripts/seal_stability_audit.mjs";

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const ARCHIVE = resolve(ROOT, "docs/auditorias/semillas-supuestos-2026-12-24.json");
const sealed = [{ symbol: "LQD", weight: 0.35 }, { symbol: "SPY", weight: 0.35 }, { symbol: "IGSB", weight: 0.25 }, { symbol: "CASH", weight: 0.05 }];
const other = [{ symbol: "IGSB", weight: 0.35 }, { symbol: "TIP", weight: 0.35 }, { symbol: "SHV", weight: 0.25 }, { symbol: "CASH", weight: 0.05 }];
const third = [{ symbol: "CASH", weight: 1 }];
const runsOf = (...portfolios) => portfolios.map((positions, i) => ({ seed: SEEDS[i], positions }));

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
  assert.deepEqual(classify(runsOf(sealed, sealed, sealed, sealed), sealed),
    { seeds_moved: 0, seeds: 4, sealed_seed_moved: false, distinct_portfolios: 1, moved_by: "no_seed" });
  assert.deepEqual(classify(runsOf(other, other, other, other), sealed),
    { seeds_moved: 4, seeds: 4, sealed_seed_moved: true, distinct_portfolios: 1, moved_by: "every_seed" });
  assert.deepEqual(classify(runsOf(other, sealed, third, other), sealed),
    { seeds_moved: 3, seeds: 4, sealed_seed_moved: true, distinct_portfolios: 3, moved_by: "some_seeds" });
  assert.deepEqual(classify(runsOf(sealed, other, sealed, sealed), sealed),
    { seeds_moved: 1, seeds: 4, sealed_seed_moved: false, distinct_portfolios: 2, moved_by: "some_seeds" });
  // Weights within a millionth are the same portfolio; the order of positions does not matter.
  const nudged = sealed.map(p => ({ ...p, weight: p.weight + 1e-12 })).reverse();
  const near = classify(runsOf(sealed, sorted(nudged), sealed, sealed), sealed);
  assert.equal(near.moved_by, "no_seed");
  assert.equal(near.distinct_portfolios, 1);
  const v = (mode, ...p) => ({ mode, ...classify(runsOf(...p), sealed) });
  assert.deepEqual(summarize([v("caps", other, other, other, other), v("caps", other, sealed, sealed, sealed),
    v("cash", sealed, sealed, sealed, sealed), v("cash", sealed, third, sealed, sealed)]), {
    overall: { variants: 4, sealed_seed_moved: 2, moved_every_seed: 1, moved_some_seeds: 1, kept_by_sealed_seed: 2,
      kept_moved_by_another_seed: 1, one_portfolio_every_seed: 2 },
    by_mode: {
      caps: { variants: 2, sealed_seed_moved: 2, moved_every_seed: 1, moved_some_seeds: 1, kept_by_sealed_seed: 0,
        kept_moved_by_another_seed: 0, one_portfolio_every_seed: 1 },
      cash: { variants: 2, sealed_seed_moved: 0, moved_every_seed: 0, moved_some_seeds: 0, kept_by_sealed_seed: 2,
        kept_moved_by_another_seed: 1, one_portfolio_every_seed: 1 } } });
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
  const missing = new Map(results);
  missing.delete(resultKey(planned[1], SEEDS[2]));
  assert.throws(() => assemble(planned, archives, missing, SEEDS[0], extra, sealed), /no run of caps\|maxGlobal\|0.25\|20261026/);
  const wrong = new Map(results);
  wrong.set(resultKey(planned[1], SEEDS[3]), { ...fill(planned[1]), value: 0.3 });
  assert.throws(() => assemble(planned, archives, wrong, SEEDS[0], extra, sealed), /no run of/);
});

test("the archived audit agrees with its runs and with the five archives it reads", { skip: !existsSync(ARCHIVE) }, () => {
  const a = JSON.parse(readFileSync(ARCHIVE, "utf8"));
  const inputs = sealedInputs(a.date);
  assert.equal(a.schema, "assumption-seed-v1");
  assert.equal(a.research_only && a.frozen_inputs, true);
  assert.deepEqual(a.seeds, SEEDS);
  assert.equal(a.market_commit, inputs.marketCommit);
  assert.equal(a.volatility_commit, inputs.volatilityCommit);
  assert.equal(a.seed, inputs.seed);
  const seal = sorted(inputs.seal.positions);
  assert.deepEqual(a.sealed, seal);
  const planned = plan();
  assert.deepEqual(a.variants.map(v => [v.mode, v.rule, v.value]), planned.map(p => [p.mode, p.variant.rule, p.variant.value]));
  for (const v of a.variants) {
    const audit = AUDITS.find(x => x.mode === (v.mode === "base" ? "caps" : v.mode));
    const archived = archivedRuns(audit, a.date, inputs).runs.get(JSON.stringify([v.rule, v.value]));
    assert.deepEqual(v.runs[0], { seed: SEEDS[0], source: "archive", status: archived.status, positions: archived.positions,
      turnover_vs_sealed: turnover(seal, archived.positions) });
    assert.deepEqual(v.runs.map(r => r.seed), SEEDS);
    assert.deepEqual(v.runs.slice(1).map(r => r.source), ["run", "run", "run"]);
    for (const r of v.runs) assert.equal(r.turnover_vs_sealed, turnover(seal, r.positions));
    const { runs, mode, rule, value, ...classes } = v;
    assert.deepEqual(classes, classify(runs, seal), `${mode} ${rule} ${value}`);
  }
  assert.equal(a.base_reproduces_sealed_every_seed, a.variants[0].seeds_moved === 0);
  assert.deepEqual(a.summary, summarize(a.variants.filter(v => v.mode !== "base")));
  // The sealed seed moves the proposal in the same 24 of 40 variants the five audits report.
  assert.equal(a.summary.overall.sealed_seed_moved, 24);
  assert.equal(a.summary.overall.variants, 40);
});
