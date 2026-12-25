import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { PORTFOLIOS, announced } from '../scripts/loss_drawdown_history.mjs';
import { historicalSnapshot, readFunds } from '../scripts/web_proposal_history.mjs';

const DATA = 'data/historical/web-proposal-history-v1/', rows = readFunds(`${DATA}funds.csv.gz`), date = '1995-09-29',
  { cuts } = JSON.parse(readFileSync(`${DATA}cuts.json`)), made = JSON.parse(readFileSync(`${DATA}decisions-page-limit.json`)).rebuilt_funds[date].deployed,
  design = JSON.parse(readFileSync('docs/estudio-perdida-caida-1966-2022-v1.json'));

test('The announced figures repeat those archived with the proposal and grow with the risk of the portfolio', () => {
  assert.deepEqual(PORTFOLIOS, { market: design.portfolios.market, fund_mix: design.portfolios.fund_mix });
  const said = announced(historicalSnapshot(rows, cuts[date], date, { pageStockLimit: true }), { ...PORTFOLIOS, proposal: made.weights }, 2000);
  assert.ok(Math.abs(said.proposal.loss_probability - made.forecast.loss_probability) < .04);
  assert.ok(Math.abs(said.proposal.p05 - made.forecast.p05) < .02);
  assert.ok(said.market.fall_p05 < said.fund_mix.fall_p05 && said.fund_mix.fall_p05 < said.proposal.fall_p05 && said.proposal.fall_p05 < 0);
  assert.ok(said.market.fall_beyond_25 > said.fund_mix.fall_beyond_25);
  assert.throws(() => announced(historicalSnapshot(rows, cuts[date], date), { odd: { NONE: 1 } }, 100));
});
