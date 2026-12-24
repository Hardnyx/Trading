import test from 'node:test';
import assert from 'node:assert/strict';
import {compositionSettings} from '../dist/assets/js/stock-selection.mjs?v=0.35.0';
import {referenceRequest} from '../dist/assets/js/reference-preset.mjs?v=0.35.0';
import {signalSourceHashes} from '../scripts/signal_ledger.mjs';

test('unless the user asks for stocks, a proposal buys only funds and ignores the stock ranking',()=>{
  const saved={seed:7,horizon:1};
  for(const choice of ['off',undefined,'other'])
    assert.deepEqual(compositionSettings({...saved,stockSelection:choice}),
      {...saved,purchaseTypes:['etf'],informationCoefficient:0});
  assert.deepEqual(compositionSettings({...saved,stockSelection:'on'}),saved);
});

test('the choice of the web never reaches the registered reference or the sealed signals',()=>{
  const {settings}=referenceRequest({price_as_of:'2026-12-23',generated_at:'2026-12-24T02:04:29Z',macro:[],assets:[]});
  for(const key of ['purchaseTypes','informationCoefficient','stockSelection'])assert.equal(key in settings,false,key);
  const sources=Object.keys(signalSourceHashes());
  assert.ok(sources.includes('dist/assets/js/composer.mjs'));
  assert.equal(sources.includes('dist/assets/js/stock-selection.mjs'),false);
});
