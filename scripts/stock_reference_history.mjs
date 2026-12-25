/**
 * Portfolio of the registered engine on the dates of the test with single stocks.
 *
 *   node scripts/stock_reference_history.mjs --output=<folder> [--cuts=2011,2012]
 *
 * Amendment 1 of docs/registro-cartera-acciones-2011-2022.md. With stocks
 * allowed, the page bought none at those dates, so the registered reading does
 * not measure single stocks. This is the clean reference of the page, the same
 * call that seals the daily forecast and the monthly captures of protocol v3,
 * and it may buy them. It receives the data of the registered program.
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { composeMultiStart } from '../dist/assets/js/composer.mjs?v=0.35.0';
import { referenceRequest } from '../dist/assets/js/reference-preset.mjs?v=0.35.0';
import { FUNDS, readHistory, readMembers, snapshotWithStocks } from './stock_proposal_history.mjs';
import { readFunds } from './web_proposal_history.mjs';

/** The registered engine's own portfolio from cash, as scripts/seal_forecast.mjs asks for it. */
export function reference(snapshot, compose = composeMultiStart, search = { candidates: 300, paths: 600, finalPaths: 3000 }) {
  const { settings, overrides, rules } = referenceRequest(snapshot),
    p = compose(snapshot, settings, overrides, rules, search), m = p.metrics,
    round = v => Number.isFinite(v) ? Math.round(v * 1e6) / 1e6 : null;
  return { status: p.status, weights: Object.fromEntries(p.positions.map(r => [r.symbol, Math.round(r.weight * 1e8) / 1e8])),
    forecast: m && { mean: round(m.meanReturn), median: round(m.medianReturn), p05: round(m.p05), p95: round(m.p95),
      cvar95: round(m.cvar95), loss_probability: round(m.lossProbability), drawdown_probability: round(m.drawdownProbability) },
    ...(p.status === 'proposed' ? {} : { reason: p.reason }) };
}

if (process.argv[1]?.endsWith('/stock_reference_history.mjs')) {
  const option = name => process.argv.find(a => a.startsWith(`--${name}=`))?.slice(name.length + 3),
    output = option('output'), years = option('cuts')?.split(',');
  if (!output) throw Error('Falta --output=<carpeta>');
  mkdirSync(output, { recursive: true });
  const funds = readFunds(`${FUNDS}etf.csv.gz`), { cuts } = JSON.parse(readFileSync(`${FUNDS}cuts.json`)), history = readHistory();
  for (const [date, members] of Object.entries(readMembers())) {
    const path = `${output}/${date}.json`;
    if (years && !years.includes(date.slice(0, 4)) || existsSync(path)) continue;
    writeFileSync(path, JSON.stringify({ date, ...reference(snapshotWithStocks(funds, cuts[date], members, history, date)) }) + '\n');
  }
}
