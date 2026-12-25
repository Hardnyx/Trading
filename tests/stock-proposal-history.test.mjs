import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { FUNDS, readHistory, readMembers, snapshotWithStocks, stockAsset } from '../scripts/stock_proposal_history.mjs';
import { readFunds } from '../scripts/web_proposal_history.mjs';
import { prepareComposition } from '../dist/assets/js/composer.mjs?v=0.35.0';
import { fundamentalForecast } from '../dist/assets/js/research-model.mjs?v=0.35.0';
import { compositionSettings } from '../dist/assets/js/stock-selection.mjs?v=0.35.0';
import { referenceRequest } from '../dist/assets/js/reference-preset.mjs?v=0.35.0';

const design = JSON.parse(readFileSync('docs/estudio-cartera-acciones-2011-2022-v1.json')),
  members = readMembers(), history = readHistory(), funds = readFunds(`${FUNDS}etf.csv.gz`),
  { cuts } = JSON.parse(readFileSync(`${FUNDS}cuts.json`)), date = '2016-09-30',
  snapshot = snapshotWithStocks(funds, cuts[date], members[date], history, date);

test('A past price series ends at the price of the cut and repeats the sealed returns', () => {
  const dates = ['2001-01-02', '2001-01-03', '2001-01-04', '2001-01-05'], column = [10, null, -50, 900],
    asset = stockAsset({ symbol: 'X', price: 55, series: 's', history_from: '2001-01-01' }, { dates, series: new Map([['s', column]]) }, '2001-01-04');
  assert.deepEqual(asset.history.map(r => [r.date, Math.round(r.adj_close * 1e6) / 1e6]), [['2001-01-01', 100], ['2001-01-02', 110], ['2001-01-04', 55]]);
  assert.equal(asset.series, undefined);
  assert.throws(() => stockAsset({ symbol: 'X', price: 1, series: 'other', history_from: '2001-01-01' }, { dates, series: new Map() }, '2001-01-04'));
});

test('The registered dates and companies are the sealed ones, and nothing after the cut reaches the engine', () => {
  assert.deepEqual(Object.fromEntries(Object.entries(members).map(([d, m]) => [d, m.stocks.length])), design.universe.stocks_per_decision);
  const stocks = snapshot.assets.filter(a => a.type === 'stock'), filed = [];
  const walk = value => { if (value && typeof value === 'object') { if (value.filed) filed.push(value.filed); Object.values(value).forEach(walk); } };
  for (const a of stocks) {
    assert.equal(a.history.at(-1).date, date);
    assert.equal(a.history.at(-1).adj_close, a.price);
    assert.ok(a.history.length <= 1254 && a.history.every(r => r.date <= date));
    walk(a.financials);
  }
  assert.ok(filed.length > 1000 && filed.every(day => day <= date));
  assert.doesNotMatch(readFileSync('scripts/stock_proposal_history.mjs', 'utf8'), /outcomes/);
});

test('Every company keeps the forecast sealed in the test of the ranking', () => {
  const [head, ...lines] = gunzipSync(readFileSync('data/historical/holdout-ranking-v1/panel.csv.gz')).toString().trim().split('\n').map(l => l.split(',')),
    at = name => head.indexOf(name), sealed = new Map(lines.filter(r => r[at('cut')] === date && r[at('status')] === 'forecast').map(r => [r[at('ticker')], Number(r[at('raw_signal')])]));
  let compared = 0;
  for (const a of snapshot.assets.filter(a => sealed.has(a.symbol))) {
    const f = fundamentalForecast(a, {}, {}, { asOf: date, priceAsOf: date });
    assert.ok(Math.abs(f.model.annualReturn - sealed.get(a.symbol)) < 1e-5, a.symbol);
    compared++;
  }
  assert.ok(compared > 190);
});

test('The index fund is valued by its companies, and only the option of the page lets stocks in', () => {
  const { settings, overrides, rules } = referenceRequest(snapshot),
    [on, off] = ['on', 'off'].map(stockSelection => prepareComposition(snapshot, compositionSettings({ ...settings, stockSelection }), overrides, rules));
  for (const x of [on, off]) assert.match(x.anchors[x.assets.findIndex(a => a.symbol === 'SPY')].source, /^Holdings al 2016-09-30: 7\d% del peso con ancla propia/);
  assert.ok(on.assets.filter(a => a.type === 'stock').length > 20);
  assert.equal(off.assets.filter(a => a.type === 'stock').length, 0);
});
