import test from 'node:test';
import assert from 'node:assert/strict';
import { FUNDS, RULES, historicalSnapshot } from '../scripts/web_proposal_history.mjs';
import { prepareComposition, validWeights } from '../dist/assets/js/composer.mjs';
import { compositionSettings } from '../dist/assets/js/stock-selection.mjs';
import { referenceRequest } from '../dist/assets/js/reference-preset.mjs';
import { FUND_POLICY } from '../dist/assets/js/fund-policy.mjs';

const YIELDS = { SHV: .05, SHY: .055, IEF: .06, TLT: .065, AGG: .062, LQD: .07, IGSB: .058 },
  known = { profiles: Object.fromEntries(Object.entries(YIELDS).map(([k, y]) => [k, { yieldToMaturity: y, duration: 3, expenseRatio: .001 }])),
    price_earnings: 16, dividend_yield: .02, inflation: .03 };
/** 700 invented weekdays: every fund moves a little on its own and with the market. */
function days(shock = 0) {
  const start = Date.UTC(1990, 0, 1), rows = [];
  for (let k = 0; rows.length < 700; k++) {
    const day = new Date(start + k * 864e5);
    if (day.getUTCDay() % 6 === 0) continue;
    const n = rows.length, wave = Math.sin(n * 1.7), row = { date: day.toISOString().slice(0, 10), BILL: .02, bill_yield: 5, ten_year_yield: 6 };
    Object.keys(FUNDS).forEach((s, i) => { row[s] = (s === 'SPY' ? .8 : .05) * wave + .1 * Math.sin(n * (2.3 + i)) + (n > 650 ? shock : 0); });
    rows.push(row);
  }
  return rows;
}

test('A past snapshot holds the known prices and nothing after the cut', () => {
  const rows = days(), date = rows[640].date, snapshot = historicalSnapshot(rows, known, date),
    history = snapshot.assets.find(a => a.symbol === 'AGG').history;
  assert.equal(history.at(-1).date, date);
  assert.equal(history.at(-1).adj_close, 100);
  assert.ok(Math.abs(100 * (history.at(-1).adj_close / history.at(-2).adj_close - 1) - rows[640].AGG) < 1e-9);
  assert.deepEqual(historicalSnapshot(days(5), known, date), snapshot);
  assert.ok(snapshot.macro.every(r => r.history.every(h => h.date <= date)));
  assert.throws(() => historicalSnapshot(rows, known, '1980-01-01'));
});

test('The engine prices the eight funds from what was known, and cannot buy stocks without a valid P/E', () => {
  const rows = days(), date = rows[640].date, prepare = facts => {
    const snapshot = historicalSnapshot(rows, facts, date), { settings, overrides, rules } = referenceRequest(snapshot);
    return prepareComposition(snapshot, compositionSettings(settings), overrides, rules);
  }, x = prepare(known), at = s => x.assets.findIndex(a => a.symbol === s);
  for (const symbol of Object.keys(FUNDS)) assert.equal(x.buyAllowed[at(symbol)], true, symbol);
  assert.ok(Math.abs(x.anchors[at('SHY')].annual - (.055 - .001)) < 1e-12);
  assert.ok(Math.abs(x.anchors[at('LQD')].annual - (.07 - .001 - .0025)) < 1e-12);
  assert.ok(Math.abs(x.anchors[at('SPY')].annual - (.06 + .6 * (1 / 16 + .03 - .06) - .0003)) < 1e-12);
  assert.equal(x.riskFree, .05);
  const costly = prepare({ ...known, price_earnings: 139 });
  assert.equal(costly.buyAllowed[costly.assets.findIndex(a => a.symbol === 'SPY')], false);
});

test('Amendment 1 gives the stock fund the limit of the page, and nothing else', () => {
  const rows = days(), date = rows[640].date, prepare = options => {
    const snapshot = historicalSnapshot(rows, known, date, options), { settings, overrides, rules } = referenceRequest(snapshot);
    return prepareComposition(snapshot, compositionSettings(settings), overrides, rules);
  }, registered = prepare(), amended = prepare({ pageStockLimit: true }),
    allowed = (x, stocks) => validWeights(x.assets.map(a => ({ SPY: stocks, SHY: .3, CASH: .7 - stocks })[a.symbol] ?? 0), x);
  assert.deepEqual([.2, .25].map(w => allowed(registered, w)), [true, false]);
  assert.deepEqual([.35, .4].map(w => allowed(amended, w)), [true, false]);
  assert.deepEqual(amended.anchors, registered.anchors);
  assert.deepEqual(amended.covariance, registered.covariance);
});

test('The variant is the rule the fund already declares', () => {
  assert.deepEqual(RULES.risk_only.riskOnlyModels, [...FUND_POLICY.riskOnlyModels]);
  assert.deepEqual(RULES.deployed, {});
});
