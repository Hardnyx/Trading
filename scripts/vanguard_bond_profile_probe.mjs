/** What Vanguard publishes for its six bond ETFs that have no profile in the engine.
 *
 * Reads each fund page and the product-details JSON the page loads, fetched once
 * each, 2 s apart, with a generic client name, and the fetch log. Checks every file
 * against the log and robots.txt, and records the dated yield to maturity, duration,
 * SEC yield and expense ratio with the files' SHA-256; the files are not archived.
 * Sets each month-end yield beside the Treasury par curve of that day at the fund's
 * average effective maturity, read by the straight-line rule of the 1966-2022
 * history (scripts/web_proposal_history_inputs.py, at_maturity). No collector reads
 * this source.
 *
 *   node scripts/vanguard_bond_profile_probe.mjs <probe-dir> <output.json>
 *
 * <probe-dir> holds pages/<SYMBOL>.html, api/<SYMBOL>.json, robots.txt,
 * sitemap-products.xml and fetch-log.jsonl.
 */
import { readFileSync, writeFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { gunzipSync } from 'node:zlib';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { bondAssumptions, CREDIT_CONVENTIONS } from '../dist/assets/js/research-model.mjs?v=0.35.0';
import { informationDate } from '../dist/assets/js/policy.mjs?v=0.35.0';
import { curveAt } from './stale_bond_profile_audit.mjs';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
export const HOST = 'https://advisors.vanguard.com';
export const FUNDS = {
  BND: 'vanguard-total-bond-market-etf', VCIT: 'vanguard-intermediate-term-corporate-bond-etf',
  VCSH: 'vanguard-short-term-corporate-bond-etf', VGIT: 'vanguard-intermediate-term-treasury-etf',
  VGLT: 'vanguard-long-term-treasury-etf', VGSH: 'vanguard-short-term-treasury-etf',
};
export const TREASURY = ['VGSH', 'VGIT', 'VGLT'];
/** Curve nodes of the 1966-2022 history, in years; at 20 years and beyond, the 20-year yield. */
export const NODES = [[0.25, 'DGS3MO'], [1, 'DGS1'], [2, 'DGS2'], [5, 'DGS5'], [10, 'DGS10'], [20, 'DGS20']];
/** The last daily market archived when the pages were read. */
export const LATEST = 'data/snapshots/2026-12/2026-12-28T031137683580Z.json';
export const pageUrl = symbol => `${HOST}/investments/products/${symbol.toLowerCase()}/${FUNDS[symbol]}`;
export const apiUrl = port => `${HOST}/investments/products/api/product-details/${port}`;
export const sha = bytes => createHash('sha256').update(bytes).digest('hex');

/** Whether robots.txt lets any client read a path: the longest matching rule of the `*` group wins. */
export function robotsAllows(text, path) {
  const rules = [];
  let group = false, agents = false;
  for (const raw of text.split('\n')) {
    const line = raw.replace(/#.*/, '').trim(), [key, ...rest] = line.split(':'), value = rest.join(':').trim();
    if (!line) continue;
    if (/^user-agent$/i.test(key)) { if (!agents) group = false; agents = true; group ||= value === '*'; continue; }
    agents = false;
    if (group && /^(allow|disallow)$/i.test(key) && value) rules.push([value, /^allow$/i.test(key)]);
  }
  const match = rules.filter(([prefix]) => path.startsWith(prefix)).sort((a, b) => b[0].length - a[0].length || b[1] - a[1])[0];
  return match ? match[1] : true;
}

/** The JSON object assigned to window.<name> in a page, read without running any script. */
export function pagePayload(html, name) {
  const marker = `window.${name} = `, start = html.indexOf(marker);
  if (start < 0 || html.indexOf(marker, start + 1) >= 0) throw Error(`${name}: missing or repeated`);
  let i = start + marker.length, depth = 0, quoted = false;
  if (html[i] !== '{') throw Error(`${name}: not an object`);
  for (; i < html.length; i++) {
    const c = html[i];
    if (quoted) { if (c === '\\') i++; else if (c === '"') quoted = false; continue; }
    if (c === '"') quoted = true;
    else if (c === '{') depth++;
    else if (c === '}' && --depth === 0) return JSON.parse(html.slice(start + marker.length, i + 1));
  }
  throw Error(`${name}: unterminated`);
}

/** The par yield at a maturity, by straight lines between the history's nodes. */
export function parAt(curve, maturity) {
  if (maturity >= 20) return curve.DGS20;
  for (const [[a, ka], [b, kb]] of NODES.slice(0, -1).map((node, i) => [node, NODES[i + 1]]))
    if (a <= maturity && maturity <= b) return curve[ka] + (curve[kb] - curve[ka]) * (maturity - a) / (b - a);
  throw Error(`maturity ${maturity} outside the curve`);
}

/** The par curve of one day, from the FRED files archived in data/history/macro. */
export function parCurve(date) {
  const files = NODES.map(([, id]) => {
    // The weekly archive rewrites the yearly file, so the record keeps the day's row, not the file's hash.
    const path = `data/history/macro/${id}/${date.slice(0, 4)}.csv.gz`;
    const row = gunzipSync(readFileSync(resolve(ROOT, path))).toString('utf8').trim().split('\n').slice(1)
      .find(line => line.split(',')[0] === date);
    const value = Number(row?.split(',')[1]);
    if (!Number.isFinite(value)) throw Error(`${id}: no value on ${date}`);
    return { id, path, row, value: Number((value / 100).toFixed(6)) };
  });
  return { date, curve: Object.fromEntries(files.map(f => [f.id, f.value])), files };
}

const dated = (row, what) => {
  const value = Number(row?.percent);
  if (!Number.isFinite(value) || !/^\d{4}-\d{2}-\d{2}$/.test(row?.effectiveDate ?? '')) throw Error(`${what} missing`);
  return { value: Number((value / 100).toFixed(12)), date: row.effectiveDate };
};

/** The fund's dated characteristics, from its page and its product-details JSON. */
export function characteristics(symbol, html, api) {
  const identity = pagePayload(html, '__INITIAL_FUND_DATA__'), hero = pagePayload(html, '__HERO_STATS__');
  const benchmark = pagePayload(html, '__BENCHMARK_PROFILE__');
  if (identity.fundIdentifier !== symbol || !identity.isETF || !identity.isFixedIncome) throw Error(`${symbol}: page identity`);
  const body = JSON.parse(api);
  if (body.portId !== identity.portId) throw Error(`${symbol}: product-details for another fund`);
  const data = body.data, yields = data['analytics.yields'], fee = data['funds.fees'].adjustedExpenseRatio;
  const fundamentals = data['analytics.fundamentals'], duration = Number(fundamentals.averageDuration.value);
  const maturity = Number(fundamentals.averageEffectiveMaturity?.value), spread = fundamentals.optionAdjustedSpread?.value;
  const durationDate = data['analytics.portfolioStatistics'].effectiveDate;
  if (!Number.isFinite(duration) || !Number.isFinite(maturity) || hero.averageDuration?.effectiveDate !== durationDate)
    throw Error(`${symbol}: duration or maturity`);
  return {
    port_id: identity.portId, benchmark: benchmark.primary?.longName ?? null,
    yield_to_maturity: dated(yields.yieldToMaturity, 'yield to maturity'),
    duration: { value: duration, date: durationDate },
    average_effective_maturity: { value: maturity, date: durationDate },
    option_adjusted_spread_bp: spread === undefined ? null : Number(spread),
    sec_yield: dated(yields.secYield, 'SEC yield'),
    expense_ratio: { value: Number((Number(fee.value) / 100).toFixed(12)), date: fee.effectiveDate },
    benchmark_yield_to_maturity: dated(data['benchmark.yields'].yieldToMaturity, 'benchmark yield'),
  };
}

/** The profile bondAssumptions would read, built from the issuer's month-end figures. */
export const engineProfile = f => ({ date: f.yield_to_maturity.date, yieldToMaturity: f.yield_to_maturity.value,
  duration: f.duration.value, expenseRatio: f.expense_ratio.value });

const addDays = (date, n) => new Date(Date.parse(`${date}T00:00:00Z`) + n * 864e5).toISOString().slice(0, 10);

/** The first information date on which the engine treats a profile as stale. */
export function firstStale(symbol, profile, curve = { DGS2: 4, DGS30: 5 }) {
  for (let n = 1; n <= 120; n++) {
    const info = addDays(profile.date, n), used = bondAssumptions({ symbol, bond_profile: profile }, { informationAsOf: info, yieldCurve: curve });
    if (!used || used.stale) return { information_as_of: info, age_days: n, priced: !!used };
  }
  throw Error(`${symbol}: never stale`);
}

/** What the engine would take from each profile on the last archived market's information date. */
export function engineView(funds, path = LATEST) {
  const bytes = readFileSync(resolve(ROOT, path)), raw = JSON.parse(bytes);
  const market = { ...raw, generated_at: raw.generated_at ?? raw.collected_at };
  const info = informationDate(market), curve = curveAt(market, info);
  return {
    module: 'dist/assets/js/research-model.mjs', module_sha256: sha(readFileSync(resolve(ROOT, 'dist/assets/js/research-model.mjs'))),
    market: path, sha256: sha(bytes), price_as_of: market.price_as_of, information_as_of: info,
    rows: funds.map(f => {
      const profile = engineProfile(f), used = bondAssumptions({ symbol: f.symbol, bond_profile: profile, price_date: market.price_as_of },
        { asOf: market.price_as_of, informationAsOf: info, yieldCurve: curve });
      return { symbol: f.symbol, credit_convention: CREDIT_CONVENTIONS[f.symbol] ?? null, profile, priced: !!used,
        stale: used?.stale ?? null, yield_used: used?.yieldToMaturity ?? null, carry: used?.carry ?? null,
        expected_loss: used?.expectedLoss ?? null, spread_beta: used?.spreadBeta ?? null, first_stale: firstStale(f.symbol, profile) };
    }),
  };
}

export function probe(dir) {
  const log = readFileSync(`${dir}/fetch-log.jsonl`, 'utf8').trim().split('\n').map(line => JSON.parse(line));
  const robots = readFileSync(`${dir}/robots.txt`), sitemap = readFileSync(`${dir}/sitemap-products.xml`, 'utf8');
  const fetched = (url, bytes) => {
    const rows = log.filter(r => r.url === url);
    if (rows.length !== 1) throw Error(`${url}: fetched ${rows.length} times`);
    const [r] = rows;
    if (r.status !== 200 || r.final_url !== url || r.sha256 !== sha(bytes) || r.bytes !== bytes.length)
      throw Error(`${url}: file does not match the fetch log`);
    if (!robotsAllows(robots.toString('utf8'), new URL(url).pathname)) throw Error(`${url}: disallowed by robots.txt`);
    return { url, requested_at: r.requested_at, status: r.status, content_type: r.content_type, bytes: r.bytes, sha256: r.sha256 };
  };
  const funds = Object.keys(FUNDS).map(symbol => {
    const html = readFileSync(`${dir}/pages/${symbol}.html`), api = readFileSync(`${dir}/api/${symbol}.json`);
    const profile = characteristics(symbol, html.toString('utf8'), api.toString('utf8'));
    if (!sitemap.includes(`<loc>${pageUrl(symbol)}</loc>`)) throw Error(`${symbol}: page not in the product sitemap`);
    return { symbol, page: fetched(pageUrl(symbol), html), api: fetched(apiUrl(profile.port_id), api), ...profile,
      kind: TREASURY.includes(symbol) ? 'treasury' : 'credit', credit_convention_in_engine: Boolean(CREDIT_CONVENTIONS[symbol]),
    };
  });
  if (log.length !== 2 * funds.length) throw Error('the fetch log holds other requests');
  const month = [...new Set(funds.flatMap(f => [f.yield_to_maturity.date, f.duration.date]))];
  if (month.length !== 1) throw Error(`month-end dates differ: ${month}`);
  const par = parCurve(month[0]);
  const times = log.map(r => r.requested_at).sort();
  return {
    schema: 'vanguard-bond-profiles-v1', observed_on: times[0].slice(0, 10), month_end: month[0],
    fetch: {
      from: times[0], to: times.at(-1), requests: log.length, client: 'Mozilla/5.0 (compatible; research-client)', pause_seconds: 2,
      before: 'robots.txt, sitemap.xml and the product sitemap, read once at 07:54-07:55Z and not logged',
      robots: { url: `${HOST}/robots.txt`, sha256: sha(robots) },
      product_sitemap: { url: `${HOST}/sitemap-products.xml`, sha256: sha(sitemap) },
      kept: 'SHA-256 only; the pages and files are not archived',
    },
    funds,
    engine: engineView(funds),
    par_curve: par,
    comparison: funds.map(f => {
      const curve = parAt(par.curve, f.average_effective_maturity.value);
      return { symbol: f.symbol, kind: f.kind, yield_to_maturity: f.yield_to_maturity.value, maturity: f.average_effective_maturity.value,
        par_at_maturity: Number(curve.toFixed(8)), gap_bp: Math.round((f.yield_to_maturity.value - curve) * 1e5) / 10,
        option_adjusted_spread_bp: f.option_adjusted_spread_bp === null ? null : Math.round(f.option_adjusted_spread_bp * 10) / 10 };
    }),
    limits: [
      'One day of pages; the yield to maturity and the duration change once a month, the SEC yield daily.',
      'The par curve is a yield of new issues at par, read at the average maturity; it is a plausibility check of the published yields, not their method.',
      'No iShares yield in the archived markets is dated at this month end (they are dated 27-nov and 1-dic), so the issuers are not compared on the same day.',
      'A Vanguard profile in the engine needs a collector, credit conventions for BND, VCIT and VCSH, a staleness rule for monthly figures and a universe change after the v3 activation.',
    ],
  };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const [dir, output] = process.argv.slice(2);
  if (!output) throw Error('usage: node scripts/vanguard_bond_profile_probe.mjs <probe-dir> <output.json>');
  const result = probe(dir);
  writeFileSync(resolve(process.cwd(), output), JSON.stringify(result, null, 1) + '\n');
  console.log(JSON.stringify(result.comparison));
}
