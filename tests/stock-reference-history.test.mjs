import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { reference } from '../scripts/stock_reference_history.mjs';
import { referenceRequest } from '../dist/assets/js/reference-preset.mjs?v=0.35.0';

test('The reference is asked for exactly as the engine seals it, with single stocks allowed', () => {
  const flat = readFileSync('scripts/seal_forecast.mjs', 'utf8').replace(/\s+/g, '');
  assert.match(flat, /composeMultiStart\(snapshot,preset\.settings,preset\.overrides,preset\.rules,search\)/);
  assert.match(flat, /search=\{candidates:300,paths:600,finalPaths:3000\}/);
  const snapshot = { price_as_of: '2016-09-30', generated_at: '2016-09-30T21:00:00Z', macro: [], assets: [] }, asked = [],
    made = { status: 'proposed', positions: [{ symbol: 'XYZ', weight: .2 }, { symbol: 'CASH', weight: .8 }],
      metrics: { meanReturn: .05, medianReturn: .04, p05: -.1, p95: .2, cvar95: .15, lossProbability: .3, drawdownProbability: 0 } },
    p = reference(snapshot, (...values) => { asked.push(values); return made; }), preset = referenceRequest(snapshot);
  assert.deepEqual(asked, [[snapshot, preset.settings, preset.overrides, preset.rules, { candidates: 300, paths: 600, finalPaths: 3000 }]]);
  assert.equal(preset.settings.purchaseTypes, undefined);
  assert.deepEqual(p, { status: 'proposed', weights: { XYZ: .2, CASH: .8 },
    forecast: { mean: .05, median: .04, p05: -.1, p95: .2, cvar95: .15, loss_probability: .3, drawdown_probability: 0 } });
});
