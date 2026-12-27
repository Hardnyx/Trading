import test from "node:test";
import assert from "node:assert/strict";
import { CUTS, ageAt, expiredAt, expire } from "../scripts/holdings_expiry_audit.mjs";
import { actualHoldings, HOLDINGS_MAX_AGE_DAYS } from "../dist/assets/js/economic-exposure.mjs?v=0.35.0";

const fund = (symbol, asOf) => ({ symbol, type: "etf", holdings: { as_of: asOf, observed_at: "2026-10-28T00:00:00Z",
  positions: [{ symbol: "AAPL", weight: 0.5 }, { symbol: "MSFT", weight: 0.4 }], expense_ratio: 0.0006 } });

test("a fund expires the day after its holdings reach the engine's limit", () => {
  assert.equal(HOLDINGS_MAX_AGE_DAYS, 120);
  assert.equal(ageAt("2026-08-31", "2026-12-31"), 122);
  const list = [{ symbol: "A", as_of: "2026-08-31" }, { symbol: "B", as_of: "2026-09-02" }, { symbol: "C", as_of: "2026-09-01" }];
  assert.deepEqual(expiredAt(list, "2026-12-31"), ["A", "C"]);
  assert.deepEqual(expiredAt(list, "2026-12-30"), ["A"]);
  // The same boundary as the engine: 120 days old is used, 121 is not.
  assert.ok(actualHoldings(fund("B", "2026-09-02"), "2026-12-31", "2026-12-31"));
  assert.equal(actualHoldings(fund("C", "2026-09-01"), "2026-12-31", "2026-12-31"), null);
});

test("expiring moves only the chosen funds just past the limit and keeps the rest of their record", () => {
  const market = { price_as_of: "2026-12-24", assets: [fund("A", "2026-12-23"), fund("B", "2026-12-23"), { symbol: "SPY", type: "etf" }] };
  const out = expire(market, ["A"], "2026-12-24");
  assert.equal(out.assets[0].holdings.as_of, "2026-08-25");
  assert.deepEqual({ ...out.assets[0].holdings, as_of: null }, { ...market.assets[0].holdings, as_of: null });
  assert.equal(out.assets[1], market.assets[1]);
  assert.equal(out.assets[2], market.assets[2]);
  assert.equal(market.assets[0].holdings.as_of, "2026-12-23");
  assert.ok(actualHoldings(market.assets[0], "2026-12-24", "2026-12-24"));
  assert.equal(actualHoldings(out.assets[0], "2026-12-24", "2026-12-24"), null);
  assert.ok(actualHoldings({ ...out.assets[0], holdings: { ...out.assets[0].holdings, as_of: "2026-08-26" } }, "2026-12-24", "2026-12-24"));
});

test("the cuts are the next four month-end cuts of the v3 captures", () => {
  assert.deepEqual(CUTS, ["2026-12-31", "2027-01-29", "2027-02-26", "2027-03-31"]);
});
