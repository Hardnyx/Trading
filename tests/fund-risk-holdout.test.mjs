import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gzipSync } from "node:zlib";
import { between, execute, marketFrom, monthly, readReturns, tasks, yearly } from "../scripts/fund_risk_holdout.mjs";
import { REPLAY_PROTOCOL } from "../scripts/price_risk_replay.mjs";
import { RISK_BUDGET, engineRisk } from "../scripts/fund_review.mjs";
import { seededRandom, normalGenerator } from "../dist/assets/js/random.mjs?v=0.35.0";

const design = JSON.parse(readFileSync("docs/estudio-riesgo-fondo-1928-2018-v1.json", "utf8")),
  engine = { ...design.engine, paths: 200 }, mix = design.targets.find(t => t.id === "fund_mix"), near = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} != ${b}`);
const normal = normalGenerator(seededRandom(77)), rows = [];
for (let t = Date.UTC(1960, 0, 4); rows.length < 1700; t += 86400000) {
  const day = new Date(t);
  if (day.getUTCDay() % 6) rows.push({ date: day.toISOString().slice(0, 10), market: 0.9 * normal(), treasury: rows.length < 40 ? NaN : 0.3 * normal() });
}
const market = marketFrom(rows, ["SPY", "IEF"]), window = { first: "1965-01-01", last: "1965-03-31" };

test("indices compound the daily returns on the days both series exist", () => {
  const [spy, bond] = market.assets;
  assert.equal(spy.history.length, 1660);
  assert.equal(spy.history[0].date, rows[40].date);
  near(spy.history[9].adj_close / spy.history[8].adj_close - 1, rows[49].market / 100);
  near(bond.history[9].adj_close / bond.history[8].adj_close - 1, rows[49].treasury / 100);
  const read = readReturns(gzipSync("date,market,treasury\n1961-01-03,0.5,\n1961-01-04,-0.25,0.1\n"));
  assert.ok(Number.isNaN(read[0].treasury));
  assert.deepEqual(read[1], { date: "1961-01-04", market: -0.25, treasury: 0.1 });
});

test("monthly forecasts are the kernel's, unchanged by dropping prices it does not read", () => {
  const short = monthly(market, mix, window, engine), long = monthly({ ...market, assets: market.assets.map(a => ({ ...a })) }, mix, { ...window, first: "1964-12-01" }, engine);
  assert.equal(short.length, 3 * engine.models.length * engine.horizons.length);
  assert.deepEqual(short, long.filter(r => r.cut >= window.first));
  const one = short.find(r => r.horizon === 21 && r.model === "targeted_ewma"), [spy, bond] = market.assets.map(a => new Map(a.history.map(h => [h.date, h.adj_close])));
  near(one.realized, 0.7 * (spy.get(one.maturity_date) / spy.get(one.origin_date) - 1) + 0.25 * (bond.get(one.maturity_date) / bond.get(one.origin_date) - 1));
  assert.ok(one.cut < one.origin_date && one.q05 < one.mean);
});

test("the yearly figure is the one the fund shows and knows nothing of the year ahead", () => {
  const span = { first: "1964-12-01", last: "1964-12-31" }, [r] = yearly(market, mix, span, engine),
    known = { price_as_of: r.cut, assets: market.assets.map(a => ({ ...a, history: a.history.filter(h => h.date <= r.cut) })) },
    shown = engineRisk(known, Object.entries(mix.weights).map(([symbol, weight]) => ({ symbol, weight })), { ...RISK_BUDGET, paths: 200 });
  assert.deepEqual([r.var95, r.cvar95, r.volatility], [shown.var95, shown.cvar95, shown.volatility]);
  const worse = marketFrom(rows.map(x => x.date > r.cut ? { ...x, market: x.market - 0.2 } : x), ["SPY", "IEF"]), [s] = yearly(worse, mix, span, engine);
  assert.equal(s.var95, r.var95);
  assert.ok(s.realized < r.realized - 0.2);
});

test("the windows cover every registered cut once and use the deployed protocol", () => {
  for (const target of design.targets) {
    const monthlyTasks = tasks(design).filter(t => t.run === "monthly" && t.target.id === target.id);
    assert.equal(monthlyTasks[0].window.first, target.monthly.first_cut);
    assert.equal(monthlyTasks.at(-1).window.last, target.monthly.last_cut);
    monthlyTasks.slice(1).forEach((t, i) => {
      assert.equal(t.window.first.slice(5), "01-01");
      assert.equal(Number(t.window.first.slice(0, 4)), Number(monthlyTasks[i].window.last.slice(0, 4)) + 1);
    });
  }
  assert.equal(engine.monthly_seed, REPLAY_PROTOCOL.seed);
  assert.equal(engine.yearly_seed, RISK_BUDGET.seed);
  assert.deepEqual(execute({ run: "monthly", target: mix, window }, rows, engine), monthly(market, mix, window, engine));
  assert.ok(between(market, window.first, window.last).assets[0].history.length < market.assets[0].history.length);
});
