import test from "node:test";
import assert from "node:assert/strict";
import { coverageRange, coveredWeight, reasonKind, staleAssets, statuses, tally } from "../scripts/eligibility_census.mjs";

test("each asset gets one status from the engine's own preparation", () => {
  const x = { assets: [{ symbol: "CASH" }, { symbol: "SPY" }, { symbol: "AGG" }], buyAllowed: [true, true, false],
    selection: { outsideSample: ["AAPL"] }, excluded: [{ symbol: "BND", reason: "ETF sin retorno esperado fundamentado: holdings insuficientes" }] };
  const s = statuses(x);
  assert.deepEqual([...s.keys()].sort(), ["AAPL", "AGG", "BND", "SPY"]);
  assert.deepEqual(s.get("SPY"), { status: "studied", reason: null });
  assert.deepEqual(s.get("AGG"), { status: "comparison", reason: null });
  assert.deepEqual(s.get("AAPL"), { status: "eligible", reason: null });
  assert.equal(s.get("BND").status, "excluded");
  assert.equal(reasonKind(s.get("BND").reason), "ETF sin retorno esperado fundamentado");
  assert.equal(reasonKind("ETF sin clasificación económica verificada: revisar."), "ETF sin clasificación económica verificada");
  assert.equal(reasonKind(null), null);
  const rows = [{ class: "treasury", engine: { k: { status: "studied" } } }, { class: "treasury", engine: { k: s.get("BND") } }];
  assert.deepEqual(tally(rows, "k"), { by_class: { treasury: { studied: 1, comparison: 0, eligible: 0, excluded: 1 } },
    by_reason: { "ETF sin retorno esperado fundamentado": 1 } });
});

test("the covered weight counts usable holdings in stocks with a forecast, as the holdings anchor does", () => {
  const fund = { symbol: "F", type: "etf", holdings: { as_of: "2026-12-20", observed_at: "2026-12-21T00:00:00Z",
    positions: [{ symbol: "A", weight: 0.5 }, { symbol: "B", weight: 0.3 }, { symbol: "F", weight: 0.1 }, { symbol: "C", weight: 0.1 }] } };
  const lookup = s => (s === "A" || s === "F" || s === "C") ? { central: 0.05 } : null;
  assert.ok(Math.abs(coveredWeight(fund, lookup, "2026-12-24") - 0.6) < 1e-12);
  assert.equal(coveredWeight({ ...fund, holdings: { ...fund.holdings, as_of: "2026-08-01" } }, lookup, "2026-12-24"), null);
  assert.equal(coveredWeight({ symbol: "S", type: "stock" }, lookup, "2026-12-24"), null);
  const days = [{ covered: { F: 0.69, G: 0.8 } }, { covered: { F: 0.71 } }, { covered: { F: 0.70, G: null } }];
  assert.deepEqual(coverageRange(days), { F: { days: 3, min: 0.69, max: 0.71, at_least_threshold: 2 }, G: { days: 1, min: 0.8, max: 0.8, at_least_threshold: 1 } });
});

test("an asset is stale when its price is not from the market's session", () => {
  const market = { price_as_of: "2026-12-17", assets: [{ symbol: "CASH", type: "cash" }, { symbol: "SPY", price_date: "2026-12-17" },
    { symbol: "META", price_date: "2026-12-16" }, { symbol: "ABBV" }] };
  assert.deepEqual(staleAssets(market), ["ABBV", "META"]);
});
