import test from "node:test";
import assert from "node:assert/strict";
import { ageDays, compare, observedAfter, withRecords } from "../scripts/holdings_addition_audit.mjs";
import { actualHoldings } from "../dist/assets/js/economic-exposure.mjs?v=0.35.0";

const record = (observed = "2026-12-28T06:28:19Z", asOf = "2026-12-24") => ({ as_of: asOf, observed_at: observed,
  positions: [{ symbol: "AAPL", weight: 0.5 }, { symbol: "MSFT", weight: 0.4 }], expense_ratio: 0.0003 });
const market = () => ({ price_as_of: "2026-12-28", assets: [
  { symbol: "VV", type: "etf" }, { symbol: "SPY", type: "etf", holdings: record("2026-12-25T01:57:19Z", "2026-12-22") },
  { symbol: "AAPL", type: "stock" }, { symbol: "IWF", type: "etf" }] });

test("records go only to funds without holdings; existing holdings, other assets and refusals are kept apart", () => {
  const m = market(), before = JSON.stringify(m);
  const out = withRecords(m, { VV: record(), SPY: record(), AAPL: record(), IWF: { error: "ValueError: Missing constituents" }, ZZZ: record() });
  assert.deepEqual(out.added, ["VV"]);
  assert.deepEqual(out.kept, ["SPY"]);
  assert.deepEqual(out.missing, ["ZZZ"]);
  assert.deepEqual(Object.keys(out.refused).sort(), ["AAPL", "IWF"]);
  assert.deepEqual(out.market.assets[0].holdings, record());
  assert.equal(out.market.assets[1], m.assets[1]);
  assert.equal(out.market.assets[2], m.assets[2]);
  assert.equal(out.market.assets[3].holdings, undefined);
  assert.equal(JSON.stringify(m), before);
});

test("an added record is used by the engine only if it was observed by the information date and is young enough", () => {
  const added = withRecords(market(), { VV: record() }).market.assets[0];
  assert.ok(actualHoldings(added, "2026-12-28", "2026-12-28"));
  assert.equal(actualHoldings(added, "2026-12-24", "2026-12-24"), null);
  const old = withRecords(market(), { VV: record("2026-12-28T06:28:19Z", "2026-08-31") }).market.assets[0];
  assert.equal(ageDays("2026-08-31", "2026-12-28"), 119);
  assert.ok(actualHoldings(old, "2026-12-28", "2026-12-28"));
  assert.equal(ageDays("2026-08-31", "2026-12-31"), 122);
  assert.equal(actualHoldings(old, "2026-12-31", "2026-12-31"), null);
});

test("look-ahead is judged on the New York calendar, as the engine judges observations", () => {
  const records = { A: record("2026-12-28T06:28:19Z"), B: record("2026-12-29T04:59:00Z"), C: record("2026-12-29T05:01:00Z"),
    D: { error: "refused" } };
  assert.deepEqual(observedAfter(records, "2026-12-28"), ["C"]);
  assert.deepEqual(observedAfter(records, "2026-12-24"), ["A", "B", "C"]);
  assert.deepEqual(observedAfter(records, "2026-12-29"), []);
});

const p = (...pairs) => pairs.map(([symbol, weight]) => ({ symbol, weight }));
const run = (kind, seed, added, positions) => ({ kind, seed, added, status: "proposed", positions });

test("each seed's run with the records is compared with its own run without them", () => {
  const A = p(["LQD", 0.35], ["SPY", 0.35], ["IGSB", 0.25], ["CASH", 0.05]);
  const B = p(["LQD", 0.35], ["VV", 0.35], ["IGSB", 0.25], ["CASH", 0.05]);
  const C = p(["LQD", 0.35], ["SPY", 0.35], ["TIP", 0.25], ["CASH", 0.05]);
  const runs = [run("reference", 1, false, A), run("reference", 1, true, B), run("reference", 2, false, A), run("reference", 2, true, A),
    run("reference", 3, false, C), run("reference", 3, true, A), run("web-default", 1, false, A), run("web-default", 1, true, A)];
  const out = compare(runs, ["VV", "IWF"]);
  assert.equal(out.reference.moved_by, "some_seeds");
  assert.equal(out.reference.distinct_bases, 2);
  assert.deepEqual(out.reference.seeds.map(s => [s.seed, s.turnover_vs_base, s.holds_added, s.portfolio_no_base_gives]),
    [[1, 0.35, ["VV"], true], [2, 0, [], false], [3, 0.25, [], false]]);
  assert.equal(out["web-default"].moved_by, "no_seed");
  const every = compare([run("reference", 1, false, A), run("reference", 1, true, B), run("web-default", 1, false, A),
    run("web-default", 1, true, C)], []);
  assert.equal(every.reference.moved_by, "every_seed");
  assert.equal(every["web-default"].moved_by, "every_seed");
});
