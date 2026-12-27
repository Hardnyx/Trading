import test from 'node:test';
import assert from 'node:assert/strict';
import { withSourceNoise, comparisonFor, NOISE_LIMIT } from '../scripts/source_noise_audit.mjs';

const market = (rows, extra = {}) => ({ price_as_of: '2026-12-24', assets: [
  { symbol: 'LQD', price: 110, history: rows }, { symbol: 'SPY', price: 600, history: [{ date: '2026-12-24', close: 600, adj_close: 600, volume: 9 }] },
], ...extra });

test('only adjusted closes moved by rounding take the other download', () => {
  const sealed = market([
    { date: '2026-12-22', close: 110, adj_close: 100, volume: 5 },
    { date: '2026-12-23', close: 111, adj_close: 101, volume: 6 },
    { date: '2026-12-24', close: 112, adj_close: 102, volume: 7 },
  ]);
  const other = market([
    { date: '2026-12-22', close: 999, adj_close: 100 * (1 + 1e-7), volume: 1 },  // rounding: taken
    { date: '2026-12-23', close: 111, adj_close: 101 * (1 - 0.003), volume: 6 },  // a distribution re-adjustment: kept
    { date: '2026-12-25', close: 113, adj_close: 103, volume: 8 },                // a row the sealed market lacks
  ]);
  const before = JSON.stringify(sealed), otherBefore = JSON.stringify(other);
  const { market: noisy, compared, replaced, largest } = withSourceNoise(sealed, other);
  assert.equal(JSON.stringify(sealed), before);
  assert.equal(JSON.stringify(other), otherBefore);
  const rows = noisy.assets[0].history;
  assert.deepEqual(rows.map(r => r.adj_close), [100 * (1 + 1e-7), 101, 102]);
  assert.deepEqual(rows.map(r => [r.date, r.close, r.volume]), sealed.assets[0].history.map(r => [r.date, r.close, r.volume]));
  assert.equal(rows.length, 3);
  assert.equal(compared, 3);  // two LQD rows and the SPY row both downloads have
  assert.equal(replaced, 1);
  assert.ok(largest > 0 && largest < NOISE_LIMIT);
  assert.equal(noisy.price_as_of, sealed.price_as_of);
  assert.equal(noisy.assets[1].history[0].adj_close, 600);
  assert.equal(noisy.assets[0].price, 110);
});

test('a change at the limit is not rounding', () => {
  const sealed = market([{ date: '2026-12-24', close: 1, adj_close: 100, volume: 1 }]);
  const other = market([{ date: '2026-12-24', close: 1, adj_close: 100 * (1 + NOISE_LIMIT * 1.01), volume: 1 }]);
  assert.equal(withSourceNoise(sealed, other).replaced, 0);
});

test('the other download is a later one of the same close, else the next one', () => {
  const v = [
    { commit: 'a', sha256: 'A', price_as_of: '2026-12-22' },
    { commit: 'b', sha256: 'B', price_as_of: '2026-12-23' },
    { commit: 'c', sha256: 'C', price_as_of: '2026-12-24' },
    { commit: 'd', sha256: 'D', price_as_of: '2026-12-24' },
  ];
  assert.deepEqual(comparisonFor(v, 'C'), { ...v[3], kind: 'same-close' });
  assert.deepEqual(comparisonFor(v, 'A'), { ...v[1], kind: 'next-close' });
  assert.equal(comparisonFor(v, 'D'), null);
  assert.equal(comparisonFor(v, 'missing'), null);
});
