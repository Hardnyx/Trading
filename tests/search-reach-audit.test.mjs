import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { KINDS, PAGE_SEED, keyOf } from "../scripts/fixed_mix_audit.mjs";
import { RECORD, THRESHOLDS, held, nearest, shapes, summarize } from "../scripts/search_reach_audit.mjs";
import { turnover } from "../scripts/seal_stability_audit.mjs";

const read = path => JSON.parse(readFileSync(new URL(`../${path}`, import.meta.url), "utf8"));
const record = read("docs/auditorias/alcance-busqueda-2026-12-24.json");
const fixedMix = read(RECORD);
const compact = text => text.replace(/\s+/g, "");
const total = (map, keep = () => true) => Object.entries(map).filter(([k]) => keep(Number(k))).reduce((s, [, v]) => s + v, 0);

test("the generator, the local exchanges and the caps the audit describes are the engine's", () => {
  const code = compact(readFileSync(new URL("../dist/assets/js/composer.mjs", import.meta.url), "utf8"));
  for (const line of [
    "step = 0.05;",
    ".slice(0, x.rules.maxPositions - 1);",
    "const { i } = available[Math.floor(random() * available.length)]; w[i] += step;",
    "const randomBudget = Math.max(evaluated, Math.floor(target * 0.65));",
    "const parent = ranked[Math.floor(random() * Math.min(8, ranked.length))];",
    "w[donor] = Math.max(0, Math.round((w[donor] - 0.05) * 1000) / 1000);",
    "w[receiver] = Math.round((w[receiver] + 0.05) * 1000) / 1000;",
    "maxGlobal: 0.35,",
    "maxPositions: 8,",
    "w.filter(v=>v>1e-8).length>x.rules.maxPositions",
  ]) assert.ok(code.includes(compact(line)), line);
});

test("shapes and nearest count what they say", () => {
  const c = (...pairs) => pairs.map(([symbol, weight]) => ({ symbol, weight }));
  const list = [c(["A", 0.35], ["B", 0.35], ["C", 0.25], ["CASH", 0.05]), c(["A", 0.35], ["B", 0.3], ["CASH", 0.35]),
    c(["A", 0.2], ["B", 0.2], ["C", 0.2], ["D", 0.2], ["CASH", 0.2])];
  assert.deepEqual(shapes(list), { positions: { 2: 1, 3: 1, 4: 1 }, largest_weight_percent: { 20: 1, 35: 2 },
    one_at_35: 2, two_at_35: 1, three_or_fewer: 2 });
  assert.deepEqual(nearest(list[0], list.slice(1)), { turnover: 0.3, positions: 2, portfolio: keyOf(list[1]) });
  const a = c(["A", 0.35], ["CASH", 0.65]), b = c(["B", 0.35], ["CASH", 0.65]);
  assert.equal(nearest(c(["CASH", 1]), [b, a]).portfolio, keyOf(a));
  assert.equal(nearest(c(["CASH", 1]), [a, b]).portfolio, keyOf(a));
});

test("the record reruns the fixed-mix audit's searches and keeps its choices", () => {
  assert.equal(record.fixed_mix_record, RECORD);
  assert.equal(record.engine_version, fixedMix.engine_version);
  assert.deepEqual(record.thresholds, THRESHOLDS);
  assert.deepEqual(THRESHOLDS, fixedMix.fixed_weights);
  assert.equal(record.days, fixedMix.days);
  assert.deepEqual(record.rows.map(r => [r.date, r.seed, r.market_commit, r.volatility_commit]),
    fixedMix.rows.map(r => [r.date, r.seed, r.market_commit, r.volatility_commit]));
  record.rows.forEach((row, n) => {
    const old = fixedMix.rows[n];
    for (const kind of KINDS) {
      const run = row[kind], was = old[kind];
      assert.deepEqual([run.date, run.kind, run.seed], [row.date, kind, kind === "reference" ? old.seed : PAGE_SEED]);
      assert.deepEqual(run.chosen, was.engine.positions);
      assert.equal(run.chosen_fixed, was.chosen_in.fixed);
      assert.equal(run.chosen_searched, was.chosen_in.searched);
      assert.equal(run.searched, was.pool.searched, `${row.date} ${kind}`);
      assert.equal(run.searched_as_recorded, true);
    }
  });
});

test("every run's counts add up and its nearest candidate is as far as recorded", () => {
  for (const row of record.rows) for (const kind of KINDS) {
    const run = row[kind], at = `${row.date} ${kind}`;
    assert.equal(total(run.positions), run.own, at);
    assert.equal(total(run.largest_weight_percent), run.own, at);
    assert.ok(run.own <= run.distinct && run.distinct <= run.searched, at);
    assert.ok(run.two_at_35 <= run.one_at_35, at);
    assert.equal(run.three_or_fewer, total(run.positions, k => k <= 3), at);
    assert.equal(run.one_at_35, total(run.largest_weight_percent, k => k >= 35), at);
    assert.ok(Math.max(...Object.keys(run.largest_weight_percent).map(Number)) <= 35, at);
    assert.ok(Math.max(...Object.keys(run.positions).map(Number)) <= 7, at);
    const portfolio = run.nearest.portfolio.split("|").map(p => {
      const [symbol, weight] = p.split(":");
      return { symbol, weight: Number(weight) / 1e8 };
    });
    assert.equal(Math.round(turnover(run.chosen, portfolio) * 1e6) / 1e6, run.nearest.turnover, at);
    assert.equal(held(portfolio).length, run.nearest.positions, at);
    assert.equal(run.nearest.turnover === 0, run.chosen_searched, at);
  }
  assert.deepEqual(record.summary, summarize(record.rows));
});
