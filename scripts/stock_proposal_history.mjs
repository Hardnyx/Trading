/**
 * Proposal of the web with single stocks on past dates, with what was known on each one.
 *
 *   node scripts/stock_proposal_history.mjs --output=<folder> [--cuts=2011,2012] [--stocks=on]
 *
 * Every cut runs the page's own code twice on the same data: with single
 * stocks allowed and with the default setting, which buys only funds. The
 * engine receives the real funds and the largest members of the S&P 500 at
 * that close, with their filed statements and their prices until then: as
 * many as needed to cover with their own forecasts the same 71 percent of the
 * index as the companies of the page. Nothing after the cut reaches it, and
 * this program never opens the file with what each stock earned.
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { composePortfolio, startSeeds } from '../dist/assets/js/composer.mjs?v=0.35.0';
import { reconcileSession } from '../dist/assets/js/session-selection.mjs?v=0.35.0';
import { compositionSettings } from '../dist/assets/js/stock-selection.mjs?v=0.35.0';
import { referenceRequest } from '../dist/assets/js/reference-preset.mjs?v=0.35.0';
import { historicalSnapshot, readFunds } from './web_proposal_history.mjs';

const HERE = new URL('../data/historical/', import.meta.url).pathname;
export const STOCKS = `${HERE}stock-proposal-history-v1/`, FUNDS = `${HERE}web-proposal-history-v1/`;

/** Daily returns in percent of every price series, by date. */
export function readHistory(path = `${STOCKS}history.csv.gz`) {
  const [head, ...lines] = gunzipSync(readFileSync(path)).toString().trim().split('\n'), names = head.split(',').slice(1),
    dates = [], columns = names.map(() => []);
  for (const line of lines) {
    const cells = line.split(',');
    dates.push(cells[0]);
    for (let i = 0; i < names.length; i++) columns[i].push(cells[i + 1] === '' ? null : Number(cells[i + 1]));
  }
  return { dates, series: new Map(names.map((name, i) => [name, columns[i]])) };
}

export const readMembers = (path = `${STOCKS}members.json.gz`) => JSON.parse(gunzipSync(readFileSync(path))).cuts;

/** Total-return prices that end at the price of the cut. */
export function stockAsset({ series, history_from: first, ...stock }, { dates, series: returns }, date) {
  const column = returns.get(series), end = dates.indexOf(date), history = [];
  if (!column || end < 0) throw Error(`Falta la serie de ${stock.symbol} al ${date}`);
  let price = stock.price;
  for (let k = end; k >= 0 && dates[k] > first; k--) {
    if (column[k] === null) continue;
    history.unshift({ date: dates[k], close: price, adj_close: price, volume: 0 });
    price /= 1 + column[k] / 100;
  }
  history.unshift({ date: first, close: price, adj_close: price, volume: 0 });
  return { ...stock, history };
}

/** What the page would have downloaded at the close of `date`. As there, the
 * index fund is valued by its own companies, not by a published P/E. */
export function snapshotWithStocks(funds, known, members, history, date) {
  const snapshot = historicalSnapshot(funds, known, date), index = snapshot.assets.find(a => a.symbol === 'SPY');
  delete index.equity_valuation;
  index.holdings = { as_of: date, observed_at: snapshot.generated_at, expense_ratio: .0009,
    positions: Object.entries(members.weights).map(([symbol, weight]) => ({ symbol, weight })) };
  snapshot.assets.push(...members.stocks.map(stock => stockAsset(stock, history, date)));
  return snapshot;
}

/** The page's proposal from cash: three searches and the final choice of the session. */
export function propose(snapshot, stockSelection, search = {}) {
  const { settings: registered, overrides, rules } = referenceRequest(snapshot),
    settings = compositionSettings({ ...registered, stockSelection }),
    proposals = startSeeds(settings.seed).map(seed =>
      composePortfolio(snapshot, { ...settings, seed }, overrides, rules, { ...search, deferRobustDecision: true })),
    p = reconcileSession(snapshot, settings, overrides, rules, proposals), m = p.metrics,
    round = v => Number.isFinite(v) ? Math.round(v * 1e6) / 1e6 : null;
  return { status: p.status, weights: Object.fromEntries(p.positions.map(r => [r.symbol, Math.round(r.weight * 1e8) / 1e8])),
    forecast: m && { mean: round(m.meanReturn), median: round(m.medianReturn), p05: round(m.p05), p95: round(m.p95),
      cvar95: round(m.cvar95), loss_probability: round(m.lossProbability), drawdown_probability: round(m.drawdownProbability) },
    ...(p.status === 'proposed' ? {} : { reason: p.reason }) };
}

if (process.argv[1]?.endsWith('/stock_proposal_history.mjs')) {
  const option = (name, fallback) => process.argv.find(a => a.startsWith(`--${name}=`))?.slice(name.length + 3) ?? fallback,
    output = option('output', null), years = option('cuts', null)?.split(','), only = option('stocks', null);
  if (!output) throw Error('Falta --output=<carpeta>');
  mkdirSync(output, { recursive: true });
  const funds = readFunds(`${FUNDS}etf.csv.gz`), { cuts } = JSON.parse(readFileSync(`${FUNDS}cuts.json`)),
    history = readHistory();
  for (const [date, members] of Object.entries(readMembers())) {
    if (years && !years.includes(date.slice(0, 4))) continue;
    for (const setting of only ? [only] : ['on', 'off']) {
      const path = `${output}/${date}-${setting}.json`;
      if (existsSync(path)) continue;
      writeFileSync(path, JSON.stringify({ date, stocks: setting,
        ...propose(snapshotWithStocks(funds, cuts[date], members, history, date), setting) }) + '\n');
    }
  }
}
