import test from "node:test";
import assert from "node:assert/strict";
import { CAPS, STEPS, CASH_YIELDS, WITHHOLDINGS, UNIVERSE_LIMITS, variants, cashVariants, withholdingVariants, universeVariants,
  capsReached, census } from "../scripts/cap_sensitivity_audit.mjs";
import { DEFAULT_COMPOSITION_RULES, compositionUniverseLimit } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { DEFAULT_MANDATE } from "../dist/assets/js/policy.mjs?v=0.35.0";

const types = { SPY: "etf", LQD: "etf", IGSB: "etf", SHY: "etf", SHV: "etf", TIP: "etf", HYG: "etf", EMB: "etf", C: "stock", VTI: "etf" };
const typeOf = symbol => types[symbol];

test("the grid moves one cap at a time and keeps every other rule", () => {
  const grid = variants();
  assert.equal(grid.length, 1 + CAPS.length * STEPS.length);
  assert.deepEqual(grid[0], { rule: null, value: null, rules: { ...DEFAULT_COMPOSITION_RULES } });
  for (const { rule, value, rules } of grid.slice(1)) {
    const changed = Object.keys(rules).filter(k => rules[k] !== DEFAULT_COMPOSITION_RULES[k]);
    assert.deepEqual(changed, [rule]);
    assert.equal(rules[rule], value);
    assert.ok(STEPS.some(step => Math.abs(DEFAULT_COMPOSITION_RULES[rule] + step - value) < 1e-12));
  }
  assert.deepEqual(grid.filter(v => v.rule === "maxGlobal").map(v => v.value), [0.25, 0.3, 0.4, 0.45]);
  assert.throws(() => variants({ ...DEFAULT_COMPOSITION_RULES, maxRiskyCredit: 0.05 }), /outside/);
});

test("a cap counts as reached only when the weights get to it", () => {
  const rules = DEFAULT_COMPOSITION_RULES;
  const sealed = [{ symbol: "SPY", weight: 0.35 }, { symbol: "LQD", weight: 0.35 }, { symbol: "IGSB", weight: 0.25 }, { symbol: "CASH", weight: 0.05 }];
  const reached = capsReached(sealed, rules, typeOf);
  assert.deepEqual(reached.funds_at_maxGlobal, ["LQD", "SPY"]);
  assert.equal(reached.maxEquity, false);
  assert.equal(reached.maxTreasury, false);
  assert.equal(reached.maxRiskyCredit, false);
  const treasuries = [{ symbol: "SHY", weight: 0.35 }, { symbol: "SHV", weight: 0.25 }, { symbol: "IGSB", weight: 0.35 }, { symbol: "CASH", weight: 0.05 }];
  assert.equal(capsReached(treasuries, rules, typeOf).maxTreasury, true);
  assert.equal(capsReached(treasuries, { ...rules, maxTreasury: 0.7 }, typeOf).maxTreasury, false);
  // A stock at 35 % is not a fund at the per-fund cap; it counts in the equity sleeve.
  const stock = capsReached([{ symbol: "C", weight: 0.35 }, { symbol: "VTI", weight: 0.15 }, { symbol: "CASH", weight: 0.5 }], rules, typeOf);
  assert.deepEqual(stock.funds_at_maxGlobal, []);
  assert.equal(stock.maxEquity, true);
  const risky = capsReached([{ symbol: "HYG", weight: 0.1 }, { symbol: "EMB", weight: 0.1 }, { symbol: "CASH", weight: 0.8 }], rules, typeOf);
  assert.equal(risky.maxRiskyCredit, true);
  assert.throws(() => capsReached([{ symbol: "XYZ", weight: 1 }], rules, typeOf), /no asset type/);
});

test("the census counts each proposal once per cap and the ones that reach none", () => {
  const out = census([
    { date: "2026-12-01", positions: [{ symbol: "SPY", weight: 0.35 }, { symbol: "LQD", weight: 0.35 }, { symbol: "IGSB", weight: 0.25 }, { symbol: "CASH", weight: 0.05 }] },
    { date: "2026-12-02", positions: [{ symbol: "SHY", weight: 0.35 }, { symbol: "SHV", weight: 0.25 }, { symbol: "IGSB", weight: 0.35 }, { symbol: "CASH", weight: 0.05 }] },
    { date: "2026-12-03", positions: [{ symbol: "SPY", weight: 0.25 }, { symbol: "LQD", weight: 0.25 }, { symbol: "IGSB", weight: 0.45 }, { symbol: "CASH", weight: 0.05 }] },
  ], typeOf);
  assert.equal(out.proposals, 3);
  assert.equal(out.a_fund_at_maxGlobal, 3);
  assert.equal(out.maxTreasury, 1);
  assert.equal(out.none, 0);
  const none = census([{ date: "2026-12-04", positions: [{ symbol: "SPY", weight: 0.3 }, { symbol: "LQD", weight: 0.3 }, { symbol: "IGSB", weight: 0.3 }, { symbol: "CASH", weight: 0.1 }] }], typeOf);
  assert.equal(none.none, 1);
  assert.deepEqual(none.days[0].funds_at_maxGlobal, []);
});

test("the cash grid changes only the declared yield and keeps the default rules", () => {
  assert.equal(DEFAULT_MANDATE.cashYield, 0);
  const grid = cashVariants();
  assert.equal(grid.length, 1 + CASH_YIELDS.length);
  assert.deepEqual(grid[0].mandate, {});
  for (const v of grid) assert.deepEqual(v.rules, { ...DEFAULT_COMPOSITION_RULES });
  assert.deepEqual(grid.slice(1).map(v => [v.rule, v.value, v.mandate.cashYield]), CASH_YIELDS.map(y => ["cashYield", y, y]));
  assert.throws(() => cashVariants([0.25]), /outside/);
});

test("the withholding grid changes only the rate withheld from distributions", () => {
  assert.equal(DEFAULT_MANDATE.dividendWithholding, 0);
  assert.equal(DEFAULT_MANDATE.dividendPolicy, "cash");
  const grid = withholdingVariants();
  assert.equal(grid.length, 1 + WITHHOLDINGS.length);
  assert.deepEqual(grid[0].mandate, {});
  for (const v of grid) assert.deepEqual(v.rules, { ...DEFAULT_COMPOSITION_RULES });
  assert.deepEqual(grid.slice(1).map(v => [v.rule, v.value, v.mandate.dividendWithholding]),
    WITHHOLDINGS.map(y => ["dividendWithholding", y, y]));
  assert.deepEqual(WITHHOLDINGS, [0.10, 0.15, 0.20, 0.30]);
  assert.throws(() => withholdingVariants([0]), /outside/);
  assert.throws(() => withholdingVariants([1.5]), /outside/);
});

test("the universe grid changes only the sample size, inside the range the engine allows", () => {
  assert.equal(compositionUniverseLimit({}), 40);
  assert.deepEqual(UNIVERSE_LIMITS, [20, 30, 50, 80]);
  const grid = universeVariants();
  assert.equal(grid.length, 1 + UNIVERSE_LIMITS.length);
  assert.deepEqual([grid[0].rule, grid[0].value, grid[0].settings], [null, null, {}]);
  assert.deepEqual(grid.slice(1).map(v => [v.rule, v.value, v.settings.compositionUniverseLimit]),
    UNIVERSE_LIMITS.map(n => ["compositionUniverseLimit", n, n]));
  for (const v of grid) {
    assert.deepEqual(v.rules, DEFAULT_COMPOSITION_RULES);
    assert.deepEqual(v.mandate, {});
    assert.equal(v.withSample, true);
  }
  for (const bad of [[40], [19], [81], [45.5]]) assert.throws(() => universeVariants(bad));
});
