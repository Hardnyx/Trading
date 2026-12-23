import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { MONTHLY_LOSS, RISK_BUDGET, engineRisk, monthlyLoss } from "../scripts/fund_review.mjs";
import { monthlyRecords, priceMarket, windows } from "../scripts/fund_monthly_loss.mjs";
import { seededRandom, normalGenerator } from "../dist/assets/js/random.mjs?v=0.35.0";

const design = JSON.parse(readFileSync("docs/estudio-perdida-mensual-v1.json", "utf8")), mix = design.targets.find(t => t.id === "fund_mix"),
  settings = { ...MONTHLY_LOSS, paths: 1000 }, near = (a, b, e = 1e-6) => assert.ok(Math.abs(a - b) <= e, `${a} != ${b}`);

/** Weekday returns in percent; `chained` is the part of a day repeated the next one. */
function simulated(chained, days = 1500, sd = 1) {
  const normal = normalGenerator(seededRandom(91)), rows = [], past = {};
  for (let t = Date.UTC(1960, 0, 4); rows.length < days; t += 86400000) {
    const day = new Date(t);
    if (!(day.getUTCDay() % 6)) continue;
    const row = { date: day.toISOString().slice(0, 10) };
    for (const k of ["us", "developed", "treasury"]) row[k] = past[k] = chained * (past[k] || 0) + sd * normal();
    rows.push(row);
  }
  return rows;
}
const marketAt = (rows, parts, n = rows.length) => {
  const { dates, assets } = priceMarket(rows.slice(0, n), parts);
  return { price_as_of: dates.at(-1), assets };
}, one = [{ symbol: "SPY", series: "us", sector: "Índice amplio", weight: 1 }];

test("the monthly loss is the zero-mean kernel, widened only when days follow one another", () => {
  const calm = monthlyLoss(marketAt(simulated(-0.2), one), one, settings), chained = monthlyLoss(marketAt(simulated(0.3), one), one, settings);
  assert.ok(calm.autocorrelation < -0.1);
  assert.equal(calm.factor, 1);
  assert.equal(calm.var95, calm.unadjusted);
  near(chained.factor, Math.sqrt((1 + chained.autocorrelation) / (1 - chained.autocorrelation)), 1e-5);
  near(chained.var95, chained.factor * chained.unadjusted, 1e-5);
  assert.ok(chained.factor > 1.2 && chained.factor < Math.sqrt(3) + 1e-9);
  // about 1.645 daily deviations times the root of 21 sessions
  near(calm.unadjusted / (1.645 * Math.sqrt(21) * 0.01), 1, 0.2);
  assert.ok(monthlyLoss(marketAt(simulated(0.95), one), one, settings).factor <= Math.sqrt(3) + 1e-6);
});

test("it uses the last 500 sessions of the held mix and nothing after the cut", () => {
  const rows = simulated(0.2), cut = 900, now = monthlyLoss(marketAt(rows, mix.parts, cut), mix.parts, settings);
  const later = { ...marketAt(rows, mix.parts), price_as_of: rows[cut - 1].date };
  assert.deepEqual(monthlyLoss(later, mix.parts, settings), now);
  assert.deepEqual(monthlyLoss({ ...later, assets: later.assets.map(a => ({ ...a, history: a.history.slice(cut - 601) })) }, mix.parts, settings), now);
  assert.deepEqual(monthlyLoss(later, [...mix.parts, { symbol: "CASH", weight: 0.05 }], settings), now);
  const half = monthlyLoss(later, mix.parts.map(p => ({ ...p, weight: p.weight / 2 })), settings);
  near(half.var95, now.var95 / 2, 1e-5);
  assert.equal(half.autocorrelation, now.autocorrelation);
});

test("records pair each month end with the 21 sessions that follow", () => {
  const rows = simulated(0.1), span = { first: "1963-01-01", last: "1963-03-31" }, records = monthlyRecords(rows, mix, span, { settings });
  assert.deepEqual(records.map(r => r.cut), ["1963-01-31", "1963-02-28", "1963-03-29"]);
  const { dates, assets } = priceMarket(rows, mix.parts), [r] = records, i = dates.indexOf(r.cut);
  assert.equal(r.maturity_date, dates[i + 21]);
  near(r.realized, mix.parts.reduce((s, p, k) => s + p.weight * (assets[k].history[i + 21].adj_close / assets[k].history[i].adj_close - 1), 0), 1e-12);
  const announced = monthlyLoss({ price_as_of: r.cut, assets }, mix.parts, settings);
  assert.deepEqual([r.var95, r.unadjusted, r.factor], [announced.var95, announced.unadjusted, announced.factor]);
  const crash = monthlyRecords(rows.map(x => x.date > r.cut ? { ...x, us: x.us - 1 } : x), mix, span, { settings })[0];
  assert.equal(crash.var95, r.var95);
  assert.ok(crash.realized < r.realized - 0.05);
});

test("the registered windows cover the period once and the settings are the deployed ones", () => {
  const w = windows(design.period);
  assert.equal(w[0].first, design.period.first_cut);
  assert.equal(w.at(-1).last, design.period.last_cut);
  w.slice(1).forEach((x, i) => assert.equal(Number(x.first.slice(0, 4)), Number(w[i].last.slice(0, 4)) + 1));
  assert.deepEqual(design.engine.settings, MONTHLY_LOSS);
});

test("sharing its simulation leaves the yearly figure as it was", () => {
  const market = marketAt(simulated(0.1), mix.parts), year = engineRisk(market, mix.parts, { ...RISK_BUDGET, paths: 500 });
  assert.deepEqual(Object.keys(year), ["method", "paths", "var95", "cvar95", "volatility", "budget", "within_budget"]);
  assert.ok(year.var95 > monthlyLoss(market, mix.parts, settings).var95);
});
