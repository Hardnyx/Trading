import test from "node:test";
import assert from "node:assert/strict";
import { SEEDS, BUDGETS, pairs, agreement } from "../scripts/search_convergence_audit.mjs";
import { SEARCH } from "../scripts/seal_stability_audit.mjs";

test("the budgets scale one part of the sealed search at a time and keep the final paths", () => {
  assert.deepEqual(SEARCH, { candidates: 300, paths: 600, finalPaths: 3000 });
  assert.deepEqual(BUDGETS, { sealed: SEARCH, candidates_x4: { ...SEARCH, candidates: 1200 }, paths_x4: { ...SEARCH, paths: 2400 } });
  assert.equal(SEEDS[0], 20261024);
  assert.equal(new Set(SEEDS).size, 4);
});

test("agreement counts pairs, identical pairs and distinct portfolios", () => {
  const a = [{ symbol: "SPY", weight: 0.35 }, { symbol: "LQD", weight: 0.6 }, { symbol: "CASH", weight: 0.05 }];
  const b = [{ symbol: "AGG", weight: 0.35 }, { symbol: "LQD", weight: 0.6 }, { symbol: "CASH", weight: 0.05 }];
  const runs = [{ seed: 1, positions: a }, { seed: 2, positions: a }, { seed: 3, positions: b }, { seed: 4, positions: b }];
  assert.equal(pairs(runs).length, 6);
  const out = agreement(runs);
  assert.equal(out.pairs, 6);
  assert.equal(out.identical_pairs, 2);
  assert.equal(out.distinct_portfolios, 2);
  assert.ok(Math.abs(out.max_turnover - 0.35) < 1e-12);
  assert.ok(Math.abs(out.mean_turnover - 0.35 * 4 / 6) < 1e-12);
});
