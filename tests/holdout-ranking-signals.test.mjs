import test from "node:test";
import assert from "node:assert/strict";
import { engineSignals } from "../scripts/holdout_ranking_signals.mjs";
import { buildReturnAnchors, constituentForecasts } from "../dist/assets/js/return-model.mjs?v=0.35.0";
import { DEFAULT_MANDATE } from "../dist/assets/js/policy.mjs?v=0.35.0";
import { seededRandom, normalGenerator } from "../dist/assets/js/random.mjs?v=0.35.0";

const dates = Array.from({ length: 420 }, (_, k) => new Date(Date.UTC(2014, 0, 1) + k * 86400000).toISOString().slice(0, 10)),
  cut = dates.at(-1);
function inputs() {
  const normal = normalGenerator(seededRandom(41)), market = dates.map(() => 0.009 * normal()),
    path = returns => { let p = 100; return dates.map((date, k) => ({ date, close: p *= Math.exp(returns[k]), adj_close: p })); },
    stocks = Array.from({ length: 24 }, (_, i) => {
      const history = path(market.map(m => m * (0.5 + i / 24) + 0.01 * normal()));
      return { symbol: "S" + i, type: "stock", name: "Stock " + i, sector: "Industrial", price: history.at(-1).close, price_date: cut,
        history, dividend_per_share: 0.4, assumptions: { growth: 0.03 + i / 1000, multiple: 18, horizon: 3, discount: 0.1 },
        financials: { observed_at: cut + "T20:00:00Z", eps: { value: i === 5 ? -1 : 3 + i / 8, filed: dates.at(-40), period_end: dates.at(-70),
          method: "TTM", components: [{ filed: dates.at(-40), val: 3 + i / 8 }] } } };
    }), history = path(market);
  return { cut, rate: 0.05, stocks, benchmark: { symbol: "SPY", type: "etf", name: "SPY", price: history.at(-1).close, price_date: cut, history,
    holdings: { as_of: cut, observed_at: cut + "T21:00:00Z", positions: stocks.map(a => ({ symbol: a.symbol, weight: 1 / 24 })) } } };
}

test("historical signals are the forecasts and anchors the application computes", () => {
  const x = inputs(), before = JSON.stringify(x), out = engineSignals(x), universe = [x.benchmark, ...x.stocks],
    settings = { asOf: cut, informationAsOf: cut, research: {}, yieldCurve: { DGS3MO: 0.05 }, mandate: DEFAULT_MANDATE, driftMode: "fundamental" },
    lookup = constituentForecasts(universe, settings, {}), anchors = buildReturnAnchors(x.stocks, settings, {}, universe);
  assert.equal(JSON.stringify(x), before);
  assert.equal(out.rows.length, 24);
  assert.ok(Math.abs(out.risk_free - 0.0005) < 1e-12);
  for (const r of out.rows.filter(r => r.symbol !== "S5")) {
    const f = lookup(r.symbol);
    assert.equal(r.status, "forecast");
    assert.equal(r.anchor, anchors.find(a => a.symbol === r.symbol).annual);
    assert.deepEqual([r.alpha, r.beta, r.omega, r.raw_signal], [f.refinement.alpha, f.refinement.beta, f.refinement.omega, f.model.annualReturn]);
  }
});

test("a stock without a forecast keeps its reason and its market exposure", () => {
  const x = inputs(), out = engineSignals(x), r = out.rows.find(r => r.symbol === "S5"), next = out.rows.find(r => r.symbol === "S6");
  assert.equal(r.status, "unavailable");
  assert.ok(r.reason.length > 5);
  assert.ok(r.omega > 0 && Math.abs(r.beta - next.beta) < 0.4);
});

test("prices after the cut and missing rates are refused", () => {
  const x = inputs();
  assert.throws(() => engineSignals({ ...x, rate: undefined }), /missing short rate/);
  assert.throws(() => engineSignals({ ...x, cut: dates.at(-2) }), /price after the cut/);
});
