/** Bond profiles older than the engine's limit, and the yield the engine took.
 *
 * Reads the daily markets archived in data/snapshots and the development-period
 * cut snapshots in data/historical/first-cut-snapshot-v1 with their decisions.
 * For every fund with a dated issuer profile it evaluates bondAssumptions with
 * the inputs the composer passes: the information date of the snapshot and the
 * macro values dated on or before it. Reads no outcome and changes no input.
 *
 *   node scripts/stale_bond_profile_audit.mjs <output.json>
 */
import { readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { createHash } from 'node:crypto';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { bondAssumptions, CREDIT_CONVENTIONS } from '../dist/assets/js/research-model.mjs?v=0.35.0';
import { informationDate, MODEL_VERSION } from '../dist/assets/js/policy.mjs?v=0.35.0';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
export const DAILY = 'data/snapshots';
export const HISTORICAL = 'data/historical/first-cut-snapshot-v1';
export const MODULE = 'dist/assets/js/research-model.mjs';
// The curve points bondAssumptions can read, and the nearer tenors for reference.
export const CURVE_KEYS = ['DGS3MO', 'DGS2', 'DGS5', 'DGS10', 'DGS30', 'T10YIE'];
export const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const days = (from, to) => Math.round((Date.parse(to) - Date.parse(from)) / 864e5);
const read = path => readFileSync(resolve(ROOT, path));

/** The curve the composer passes: each macro value dated on or before the information date. */
export function curveAt(market, info) {
  return Object.fromEntries((market.macro || []).filter(r => r.date <= info).map(r => [r.id, r.value]));
}

/** The profile fields bondAssumptions reads. */
export function profileInputs(p) {
  const keep = ['date', 'yieldToMaturity', 'realYield', 'inflationLinked', 'duration', 'expenseRatio'];
  return Object.fromEntries(keep.filter(k => p[k] !== undefined).map(k => [k, p[k]]));
}

/** One row per fund with a profile: its age at the information date and what the engine used. */
export function evaluate(symbol, profile, asOf, info, curve, held = 0) {
  const used = bondAssumptions({ symbol, bond_profile: profile, price_date: asOf },
    { asOf, informationAsOf: info, yieldCurve: curve });
  return {
    symbol, profile, age_days: days(profile.date, info), held,
    class: CREDIT_CONVENTIONS[symbol] ? 'credit' : profile.inflationLinked ? 'inflation' : 'treasury',
    priced: !!used, stale: used ? used.stale : null,
    yield_used: used ? used.yieldToMaturity : null, carry: used ? used.carry : null,
    source: used ? used.source : null,
  };
}

function rows(market, held = {}) {
  const info = informationDate(market), curve = curveAt(market, info);
  const funds = market.assets.filter(a => a.bond_profile)
    .map(a => evaluate(a.symbol, profileInputs(a.bond_profile), market.price_as_of, info, curve, held[a.symbol] ?? 0));
  return { info, curve, funds };
}

/** A fund whose profile the engine treats as too old, and what it took instead. */
const staleRow = (where, info, curve, r) => ({
  ...where, information_as_of: info, symbol: r.symbol, class: r.class, profile_date: r.profile.date,
  age_days: r.age_days, profile_yield: r.profile.yieldToMaturity ?? r.profile.realYield ?? null,
  duration: r.profile.duration, priced: r.priced, yield_used: r.yield_used, source: r.source, held: r.held,
  curve: Object.fromEntries(CURVE_KEYS.filter(t => curve[t] !== undefined).map(t => [t, curve[t]])),
});

export function dailyFiles(directory = DAILY) {
  return readdirSync(resolve(ROOT, directory)).sort()
    .flatMap(month => readdirSync(resolve(ROOT, directory, month)).sort()
      .filter(name => name.endsWith('.json')).map(name => `${directory}/${month}/${name}`));
}

/** One archived daily market: its information date and the oldest profile it carried. */
export function dailyMarket(path) {
  // The archive keeps the market's generation time as collected_at (refresh_data.py).
  const bytes = read(path), raw = JSON.parse(bytes);
  const market = { ...raw, generated_at: raw.generated_at ?? raw.collected_at };
  const { info, curve, funds } = rows(market);
  const top = funds.reduce((a, r) => (!a || r.age_days > a.age_days ? r : a), null);
  return {
    summary: { path, sha256: sha(bytes), information_as_of: info, profiles: funds.length,
      max_age_days: top ? top.age_days : null, oldest: top ? top.symbol : null,
      stale: funds.filter(r => r.stale).map(r => r.symbol) },
    funds, stale: funds.filter(r => r.stale).map(r => staleRow({ path }, info, curve, r)),
  };
}

export function daily(directory = DAILY) {
  const out = [], oldest = {}, stale = [];
  for (const path of dailyFiles(directory)) {
    const one = dailyMarket(path);
    for (const r of one.funds)
      if (!oldest[r.symbol] || r.age_days > oldest[r.symbol].age_days)
        oldest[r.symbol] = { age_days: r.age_days, information_as_of: one.summary.information_as_of,
          profile_date: r.profile.date };
    stale.push(...one.stale);
    out.push(one.summary);
  }
  return { files: out, oldest_by_fund: oldest, stale };
}

export function historicalCuts(directory = HISTORICAL) {
  return readdirSync(resolve(ROOT, directory)).filter(n => /^\d{4}-\d{2}-\d{2}\.json\.gz$/.test(n)).sort()
    .map(name => `${directory}/${name}`);
}

/** One development cut: every fund with a profile, what the engine took and what the decision held. */
export function historicalCut(path) {
  const decisionPath = path.replace('.json.gz', '.decision.json');
  const bytes = read(path), plain = gunzipSync(bytes), market = JSON.parse(plain);
  const decisionBytes = read(decisionPath), decision = JSON.parse(decisionBytes);
  if (decision.cut !== market.requested_as_of || decision.market_sha256 !== sha(plain))
    throw Error(`${path}: decision does not belong to this snapshot`);
  const held = Object.fromEntries((decision.positions || []).map(p => [p.symbol, p.weight]));
  const { info, curve, funds } = rows(market, held);
  return {
    cut: market.requested_as_of, path, sha256: sha(bytes), decision_path: decisionPath,
    decision_sha256: sha(decisionBytes), decision_status: decision.status,
    price_as_of: market.price_as_of, information_as_of: info,
    curve: Object.fromEntries(CURVE_KEYS.filter(t => curve[t] !== undefined).map(t => [t, curve[t]])),
    funds: funds.map(({ symbol, profile, age_days, held, class: kind, priced, stale, yield_used, carry, source }) =>
      ({ symbol, profile, age_days, held, class: kind, priced, stale, yield_used, carry, source })),
    stale: funds.filter(r => r.stale).map(r => staleRow({ cut: market.requested_as_of }, info, curve, r)),
  };
}

export function historical(directory = HISTORICAL) {
  const cuts = historicalCuts(directory).map(historicalCut);
  return { cuts: cuts.map(({ stale, ...rest }) => rest), stale: cuts.flatMap(c => c.stale) };
}

export function audit() {
  const d = daily(), h = historical();
  const profiles = h.cuts.reduce((n, c) => n + c.funds.length, 0);
  return {
    schema: 'stale-bond-profiles-v1', engine_version: MODEL_VERSION,
    rule: { module: MODULE, module_sha256: sha(read(MODULE)), stale_after_days: 45,
      curve_proxy: { SHY: 'DGS2', other_treasury_funds: 'DGS30' },
      credit_and_inflation_funds: 'not priced when stale' },
    daily: { markets: d.files.length, from: d.files[0]?.information_as_of, to: d.files.at(-1)?.information_as_of,
      max_age_days: Math.max(...d.files.map(f => f.max_age_days ?? 0)), stale: d.stale,
      oldest_by_fund: d.oldest_by_fund, files: d.files },
    historical: { cuts: h.cuts.length, profiles, stale: h.stale,
      stale_held: h.stale.filter(r => r.held > 0), files: h.cuts },
    limits: [
      'Ages count calendar days from the profile date to the information date, as the engine does.',
      'The daily markets are the ones archived by the refresh; a market that was never archived is not read.',
      'The historical cuts are development-period reconstructions; their decisions are not evidence of skill.',
    ],
  };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const output = process.argv[2];
  if (!output) throw Error('usage: node scripts/stale_bond_profile_audit.mjs <output.json>');
  const result = audit();
  writeFileSync(resolve(process.cwd(), output), JSON.stringify(result, null, 1) + '\n');
  console.log(JSON.stringify({ daily: { markets: result.daily.markets, max_age_days: result.daily.max_age_days,
    stale: result.daily.stale.length }, historical: { cuts: result.historical.cuts, profiles: result.historical.profiles,
    stale: result.historical.stale.map(r => [r.cut, r.symbol, r.age_days, r.yield_used, r.held]) } }));
}
