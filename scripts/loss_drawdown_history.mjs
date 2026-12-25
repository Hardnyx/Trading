/**
 * What the simulation of the page announced for the next year on past dates:
 * the probability of losing money and the largest fall.
 *
 *   node scripts/loss_drawdown_history.mjs --output=<folder> [--cuts=1966,1967]
 *
 * Three portfolios at every September close of the test of the default
 * proposal: the US stock fund, the mix of the fund and the proposal the page
 * made that day. Same data, same base model and same weekly steps as the
 * figures the page shows; only the number of paths is larger, to reduce the
 * noise of the simulation. No realized return is read here.
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { prepareComposition } from '../dist/assets/js/composer.mjs?v=0.35.0';
import { compositionSettings } from '../dist/assets/js/stock-selection.mjs?v=0.35.0';
import { referenceRequest } from '../dist/assets/js/reference-preset.mjs?v=0.35.0';
import { evaluatePaths, generatePaths } from '../dist/assets/js/path-model.mjs?v=0.35.0';
import { tradePlan } from '../dist/assets/js/policy.mjs?v=0.35.0';
import { historicalSnapshot, readFunds } from './web_proposal_history.mjs';

const DATA = new URL('../data/historical/web-proposal-history-v1/', import.meta.url).pathname;
export const PORTFOLIOS = { market: { SPY: 1 }, fund_mix: { SPY: .7, AGG: .25, CASH: .05 } }, STEPS = 52;

/** Figures of the page for fixed weights bought from cash at the close of the snapshot. */
export function announced(snapshot, portfolios, paths = 10000) {
  const { settings, overrides, rules } = referenceRequest(snapshot),
    x = prepareComposition(snapshot, compositionSettings(settings), overrides, rules),
    sample = generatePaths(x, paths, settings.seed, STEPS), round = v => Math.round(v * 1e6) / 1e6;
  return Object.fromEntries(Object.entries(portfolios).map(([name, weights]) => {
    const missing = Object.keys(weights).filter(s => !x.assets.some(a => a.symbol === s));
    if (missing.length) throw Error(`${snapshot.price_as_of}: faltan ${missing}`);
    const positions = Object.entries(weights).map(([symbol, weight]) => ({ symbol, weight })),
      cost = tradePlan(x.assets, positions, x.current.positions, x.current.capital, x.costs).total,
      m = evaluatePaths(x.assets.map(a => weights[a.symbol] || 0), sample, { capital: x.current.capital, cost });
    return [name, { weights, mean: round(m.meanReturn), p05: round(m.p05), loss_probability: round(m.lossProbability),
      fall_beyond_25: round(m.drawdownProbability), fall_p05: round(m.worstDrawdownP05) }];
  }));
}

if (process.argv[1]?.endsWith('/loss_drawdown_history.mjs')) {
  const option = (name, fallback) => process.argv.find(a => a.startsWith(`--${name}=`))?.slice(name.length + 3) ?? fallback,
    output = option('output', null), years = option('cuts', null)?.split(',');
  if (!output) throw Error('Falta --output=<carpeta>');
  mkdirSync(output, { recursive: true });
  const rows = readFunds(`${DATA}funds.csv.gz`), { cuts } = JSON.parse(readFileSync(`${DATA}cuts.json`)),
    { rebuilt_funds: made } = JSON.parse(readFileSync(`${DATA}decisions-page-limit.json`));
  for (const [date, known] of Object.entries(cuts)) {
    const path = `${output}/${date}.json`;
    if (years && !years.includes(date.slice(0, 4)) || existsSync(path)) continue;
    const proposal = made[date].deployed, portfolios = { ...PORTFOLIOS, ...(proposal.status === 'proposed' ? { proposal: proposal.weights } : {}) };
    writeFileSync(path, JSON.stringify({ date, ...announced(historicalSnapshot(rows, known, date, { pageStockLimit: true }), portfolios) }) + '\n');
  }
}
