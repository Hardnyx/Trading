import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { DAILY_RISK, nextSessionRisk, outcomesAfter } from "../scripts/fund_review.mjs";
import { FUND_V2, mixWeights } from "../dist/assets/js/strategic-fund.mjs";
import { liveTest } from "../dist/assets/js/ui/fund-view.mjs";
import { PRICE_KERNEL_VERSION } from "../dist/assets/js/path-model.mjs?v=0.35.0";
import { seededRandom, normalGenerator } from "../dist/assets/js/random.mjs?v=0.35.0";

const design = JSON.parse(readFileSync("docs/estudio-riesgo-diario-en-vivo-v1.json", "utf8")), target = mixWeights(FUND_V2.mix),
  settings = { ...DAILY_RISK, paths: 2000 }, near = (a, b, e) => assert.ok(Math.abs(a - b) <= e, `${a} != ${b}`);

/** Daily bars whose risk doubles in the last 60 sessions of the first `known`. */
function market(known = 1100, extra = 6, late = 1) {
  const dates = [];
  for (let t = Date.UTC(2020, 0, 2); dates.length < known + extra; t += 86400000)
    if (new Date(t).getUTCDay() % 6) dates.push(new Date(t).toISOString().slice(0, 10));
  const assets = Object.values(FUND_V2.instruments).map((symbol, k) => {
    const normal = normalGenerator(seededRandom(17 + k)); // its own stream: later bars do not move earlier ones
    let level = 100;
    return { symbol, type: "etf", sector: "x", history: dates.map((date, i) => {
      level *= 1 + (i < known ? 1 : late) * (i >= known - 60 && i < known ? 2 : 1) * [0.01, 0.009, 0.003][k] * normal();
      return { date, close: level, adj_close: level };
    }) };
  });
  return { price_as_of: dates[known - 1], dates, assets };
}

test("the sealed risk is the registered one and rises when recent days move more", () => {
  assert.deepEqual(design.engine.settings, DAILY_RISK);
  assert.equal(design.engine.price_kernel_version, PRICE_KERNEL_VERSION);
  assert.equal(design.engine.policy, FUND_V2.id);
  const risk = nextSessionRisk(market(), target, settings);
  assert.deepEqual(Object.fromEntries(risk.parts.map(p => [p.symbol, p.weight])), design.engine.weights);
  for (const p of risk.parts) {
    assert.ok(p.expected > 1.4 * p.average && p.expected < 2.6 * p.average, JSON.stringify(p));
    near(p.average_move / p.average, Math.sqrt(2 / Math.PI), 0.08);
  }
  assert.ok(risk.limit > 0 && risk.limit < 1.645 * risk.parts.reduce((s, p) => s + p.weight * p.expected, 0));
});

test("nothing after the cut reaches the forecast", () => {
  assert.deepEqual(nextSessionRisk(market(1100, 6, 9), target, settings), nextSessionRisk(market(1100, 1), target, settings));
  assert.throws(() => nextSessionRisk(market(900), target, settings), /Falta historia diaria/);
});

test("each outcome is the first later bar, recorded once with its date", () => {
  const m = market(), cut = m.price_as_of, next = m.dates[1100], after = m.dates[1101], forecast = nextSessionRisk(m, target, settings),
    sealed = [{ cut, forecast, outcomes: [] }];
  assert.deepEqual(outcomesAfter(sealed, m), []);
  const [o] = outcomesAfter(sealed, { ...m, price_as_of: next });
  assert.deepEqual([o.cut, o.session, Object.keys(o.returns)], [cut, next, ["VTI", "VXUS", "AGG"]]);
  const bars = m.assets[0].history;
  near(o.returns.VTI, bars[1100].adj_close / bars[1099].adj_close - 1, 1e-8);
  const later = [...sealed, { cut: next, forecast: null, outcomes: [o] }];
  assert.deepEqual(outcomesAfter(later, { ...m, price_as_of: after }), []);
  // a close the source has not published yet gives a later date, and the right one is still added when it appears
  const gap = { ...m, price_as_of: after, assets: m.assets.map(a => ({ ...a, history: a.history.filter(r => r.date !== next) })) },
    [wrong] = outcomesAfter(sealed, gap);
  assert.equal(wrong.session, after);
  assert.equal(outcomesAfter([...sealed, { cut: after, forecast: null, outcomes: [wrong] }], { ...m, price_as_of: after })[0].session, next);
  const partial = { ...m, price_as_of: after, assets: m.assets.map((a, k) => k ? a : { ...a, history: a.history.filter(r => r.date !== next) }) };
  assert.deepEqual(outcomesAfter(sealed, partial), []);
});

test("the page counts sessions towards the next look and never shows a result", () => {
  const looks = design.sample.looks.map(l => l.sessions);
  assert.match(liveTest({ looks, sessions: 5 }), /lleva 5 de las 63 sesiones/);
  assert.match(liveTest({ looks, sessions: 63 }), /lleva 63 de las 126 sesiones/);
  assert.equal(liveTest({ looks, sessions: 252 }), "");
  assert.equal(liveTest(undefined), "");
});
