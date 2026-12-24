/**
 * Default proposal of the web on past dates, with what was known on each one.
 *
 *   node scripts/web_proposal_history.mjs --output=<folder> [--cuts=1966,1967] [--prices=etf.csv.gz] [--stock-limit=page]
 *
 * Every cut runs the page's own code: three searches and the session's final
 * choice, from cash and with the default settings. The same searches are also
 * decided by the variant in which the most pessimistic model limits the risk
 * without ranking the portfolios, the rule the fund already declares. Nothing
 * after the cut reaches the engine, and no realized return is read here.
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { composePortfolio, startSeeds } from '../dist/assets/js/composer.mjs?v=0.35.0';
import { reconcileSession } from '../dist/assets/js/session-selection.mjs?v=0.35.0';
import { compositionSettings } from '../dist/assets/js/stock-selection.mjs?v=0.35.0';
import { referenceRequest } from '../dist/assets/js/reference-preset.mjs?v=0.35.0';

const DATA = new URL('../data/historical/web-proposal-history-v1/', import.meta.url).pathname;
/** Five years of prices and two of macro, what the page downloads today. */
const PRICES = 1254, MACRO = 494;
export const FUNDS = {
  SPY: ['SPDR S&P 500', 'Índice amplio'], SHV: ['iShares Short Treasury', 'Treasuries cortos'],
  SHY: ['iShares 1–3 Year Treasury', 'Treasuries cortos'], IEF: ['iShares 7–10 Year Treasury', 'Treasuries medios'],
  TLT: ['iShares 20+ Year Treasury', 'Treasuries largos'], AGG: ['iShares Core U.S. Aggregate Bond', 'Bonos agregados'],
  LQD: ['iShares iBoxx Investment Grade Corporate Bond', 'Crédito grado de inversión'],
  IGSB: ['iShares 1–5 Year Investment Grade Corporate Bond', 'Crédito grado de inversión'],
};
export const RULES = { deployed: {}, risk_only: { riskOnlyModels: ['low_conviction'] } };
/** Amendment 1. Without its companies the engine takes the stock fund for one
 * unknown company and limits it to 20 percent; the page knows them and allows
 * 35. The list of each date is not free: equal unnamed companies state that the
 * fund is broad, and no plausible list would make another limit bind. */
const COMPANIES = Array.from({ length: 100 }, (_, i) => ({ symbol: `US${i}`, weight: .01 }));

export function readFunds(path) {
  const [head, ...lines] = gunzipSync(readFileSync(path)).toString().trim().split('\n').map(l => l.split(','));
  return lines.map(cells => Object.fromEntries(head.map((k, i) => [k, k === 'date' ? cells[i] : cells[i] === '' ? null : Number(cells[i])])));
}

/** What the page would have downloaded at the close of `date`. */
export function historicalSnapshot(rows, known, date, { pageStockLimit = false } = {}) {
  const end = rows.findIndex(r => r.date === date) + 1;
  if (!end) throw Error(`No hay cierre el ${date}`);
  const seen = rows.slice(0, end), observed = `${date}T21:30:00Z`, close = 100,
    assets = Object.entries(FUNDS).map(([symbol, [name, sector]]) => {
      const days = seen.filter(r => r[symbol] !== null).slice(-PRICES), history = [];
      let price = close;
      for (let k = days.length - 1; k >= 0; k--) {
        history.unshift({ date: days[k].date, close: price, adj_close: price, volume: 0 });
        price /= 1 + days[k][symbol] / 100;
      }
      const bond = known.profiles[symbol], distributed = bond ? bond.yieldToMaturity - bond.expenseRatio : known.dividend_yield;
      return { symbol, name, sector, type: 'etf', currency: 'USD', price: close, price_date: date, price_observed_at: observed,
        history, splits: [], change: 0, dividend_per_share: Math.max(0, distributed) * close, financials: null,
        ...(bond ? { bond_profile: { ...bond, date, observed_at: observed } }
          : { equity_valuation: { issuer: 'iShares', priceEarnings: known.price_earnings, expenseRatio: .0003, date, observed_at: observed },
            ...(pageStockLimit && { holdings: { as_of: date, observed_at: observed, positions: COMPANIES } }) }) };
    }),
    series = (id, column) => {
      const history = seen.filter(r => r[column] !== null).slice(-MACRO).map(r => ({ date: r.date, value: r[column] }));
      return { id, value: history.at(-1).value, date: history.at(-1).date, history, observed_at: observed };
    };
  return { schema_version: 1, generated_at: observed, requested_as_of: date, price_as_of: date, assets,
    macro: [series('DGS3MO', 'bill_yield'), series('DGS10', 'ten_year_yield'),
      { id: 'T10YIE', value: known.inflation * 100, date, history: [{ date, value: known.inflation * 100 }], observed_at: observed }] };
}

/** The proposal of each rule at one date, from the same searches. */
export function decide(snapshot, search = {}) {
  const { settings: registered, overrides, rules } = referenceRequest(snapshot), base = compositionSettings(registered),
    proposals = startSeeds(base.seed).map(seed =>
      composePortfolio(snapshot, { ...base, seed }, overrides, rules, { ...search, deferRobustDecision: true }));
  return Object.fromEntries(Object.entries(RULES).map(([name, extra]) => {
    const p = reconcileSession(snapshot, { ...base, ...extra }, overrides, rules, structuredClone(proposals)), m = p.metrics,
      round = v => Number.isFinite(v) ? Math.round(v * 1e6) / 1e6 : null;
    return [name, { status: p.status, weights: Object.fromEntries(p.positions.map(r => [r.symbol, Math.round(r.weight * 1e8) / 1e8])),
      forecast: m && { mean: round(m.meanReturn), median: round(m.medianReturn), p05: round(m.p05), p95: round(m.p95),
        cvar95: round(m.cvar95), loss_probability: round(m.lossProbability), drawdown_probability: round(m.drawdownProbability) },
      ...(p.status === 'proposed' ? {} : { reason: p.reason }) }];
  }));
}

if (process.argv[1]?.endsWith('web_proposal_history.mjs')) {
  const option = (name, fallback) => process.argv.find(a => a.startsWith(`--${name}=`))?.slice(name.length + 3) ?? fallback,
    output = option('output', null), years = option('cuts', null)?.split(','), pageStockLimit = option('stock-limit', null) === 'page';
  if (!output) throw Error('Falta --output=<carpeta>');
  mkdirSync(output, { recursive: true });
  const rows = readFunds(DATA + option('prices', 'funds.csv.gz')), { cuts } = JSON.parse(readFileSync(DATA + 'cuts.json'));
  for (const [date, known] of Object.entries(cuts)) {
    const path = `${output}/${date}.json`;
    if (years && !years.includes(date.slice(0, 4)) || existsSync(path)) continue;
    writeFileSync(path, JSON.stringify({ date, ...decide(historicalSnapshot(rows, known, date, { pageStockLimit })) }) + '\n');
  }
}
