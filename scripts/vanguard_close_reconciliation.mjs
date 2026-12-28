/** Yahoo's archived daily closes against the market closes Vanguard publishes.
 *
 * The product-details file of each of the six Vanguard bond ETFs read on
 * 2026-12-28 (scripts/vanguard_bond_profile_probe.mjs) carries a year of daily
 * market closes and of NAVs. This compares each close with the one the refresh
 * archived from Yahoo in data/history/prices, session by session. Only counts and
 * the sessions that differ are kept; the issuer files are not archived. No new
 * request is made.
 *
 *   node scripts/vanguard_close_reconciliation.mjs <probe-dir> <output.json>
 */
import { readFileSync, writeFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { FUNDS, sha } from './vanguard_bond_profile_probe.mjs';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
export const PROBE = 'docs/auditorias/perfiles-vanguard-2026-12-28.json';
export const PRICES = 'data/history/prices';

/** Yahoo's archived closes of one fund between two dates, as written, with a digest of those rows. */
export function yahooCloses(symbol, from, to) {
  const rows = [];
  for (let year = Number(from.slice(0, 4)); year <= Number(to.slice(0, 4)); year++) {
    const text = gunzipSync(readFileSync(resolve(ROOT, `${PRICES}/${symbol}/${year}.csv.gz`))).toString('utf8').trim().split('\n');
    const head = text[0].split(','), date = head.indexOf('date'), close = head.indexOf('close');
    for (const line of text.slice(1)) {
      const cells = line.split(',');
      if (cells[date] >= from && cells[date] <= to) rows.push({ date: cells[date], close: cells[close] });
    }
  }
  return { rows, digest: sha(rows.map(r => `${r.date},${r.close}`).join('\n')) };
}

/** How an issuer close compares with Yahoo's: equal to the cent, a half cent Yahoo rounds, or different. */
export function classify(issuer, yahoo) {
  const gap = Math.abs(issuer - yahoo), mills = Math.round(issuer * 1000);
  if (gap < 0.0005) return 'equal';
  if (mills % 10 === 5 && Math.abs(gap - 0.005) < 0.0005) return yahoo > issuer ? 'half_cent_up' : 'half_cent_down';
  return 'differs';
}

export function reconcile(symbol, body, apiSha, read = yahooCloses) {
  const data = body.data, market = data['pricing.daily.MKTP'], nav = Object.fromEntries(data['pricing.navHistorical']['1'].map(r => [r.date, r.price]));
  const issuer = Object.fromEntries(market.map(r => [r.effectiveDate, r.price])), dates = Object.keys(issuer).sort();
  if (dates.length !== market.length) throw Error(`${symbol}: repeated session`);
  const { rows, digest } = read(symbol, dates[0], dates.at(-1)), yahoo = Object.fromEntries(rows.map(r => [r.date, Number(r.close)]));
  const yahooDates = rows.map(r => r.date), common = dates.filter(d => d in yahoo);
  const tally = { equal: 0, half_cent_up: 0, half_cent_down: 0 }, differs = [];
  common.forEach((date, i) => {
    const kind = classify(issuer[date], yahoo[date]);
    if (kind !== 'differs') { tally[kind]++; return; }
    const before = common[i - 1];
    differs.push({ date, issuer_close: issuer[date], issuer_previous: issuer[before] ?? null, issuer_nav: nav[date] ?? null,
      issuer_nav_previous: nav[before] ?? null, yahoo_close: yahoo[date], yahoo_previous: yahoo[before] ?? null,
      issuer_repeated_previous: before !== undefined && issuer[date] === issuer[before] && nav[date] !== nav[before] });
  });
  return { symbol, api_sha256: apiSha, from: dates[0], to: dates.at(-1), issuer_sessions: dates.length, yahoo_sessions: yahooDates.length,
    issuer_only: dates.filter(d => !(d in yahoo)), yahoo_only: yahooDates.filter(d => !(d in issuer)), compared: common.length,
    ...tally, differs, yahoo_rows_digest: digest };
}

export function reconciliation(dir) {
  const probe = JSON.parse(readFileSync(resolve(ROOT, PROBE), 'utf8'));
  const funds = Object.keys(FUNDS).map(symbol => {
    const bytes = readFileSync(`${dir}/api/${symbol}.json`), recorded = probe.funds.find(f => f.symbol === symbol).api.sha256;
    if (sha(bytes) !== recorded) throw Error(`${symbol}: not the file the probe read`);
    return reconcile(symbol, JSON.parse(bytes), recorded);
  });
  const all = funds.flatMap(f => f.differs), total = key => funds.reduce((n, f) => n + f[key], 0);
  return {
    schema: 'vanguard-yahoo-closes-v1', probe: PROBE, probe_sha256: sha(readFileSync(resolve(ROOT, PROBE))), prices: PRICES,
    summary: { funds: funds.length, compared: total('compared'), equal: total('equal'), half_cent_up: total('half_cent_up'),
      half_cent_down: total('half_cent_down'), differs: all.length, differing_dates: [...new Set(all.map(r => r.date))].sort(),
      issuer_repeated_previous: all.filter(r => r.issuer_repeated_previous).length },
    funds,
    limits: [
      'Six bond ETFs and one year of sessions, read once; the issuer files are not archived and the comparison cannot be repeated from Git.',
      "Yahoo's archived close and the issuer's market close are compared as published; neither is the exchange's official record.",
      'A half cent is a close the issuer gives to the tenth of a cent and Yahoo to the cent.',
    ],
  };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const [dir, output] = process.argv.slice(2);
  if (!output) throw Error('usage: node scripts/vanguard_close_reconciliation.mjs <probe-dir> <output.json>');
  const result = reconciliation(dir);
  writeFileSync(resolve(process.cwd(), output), JSON.stringify(result, null, 1) + '\n');
  console.log(JSON.stringify(result.summary));
}
