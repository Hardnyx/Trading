import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { createHash } from 'node:crypto';
import {
  robotsAllows, pagePayload, parAt, parCurve, engineView, engineProfile, firstStale, pageUrl, apiUrl, FUNDS, TREASURY, LATEST,
} from '../scripts/vanguard_bond_profile_probe.mjs';
import { bondAssumptions, CREDIT_CONVENTIONS } from '../dist/assets/js/research-model.mjs?v=0.35.0';

const RECORD = 'docs/auditorias/perfiles-vanguard-2026-12-28.json';
const record = JSON.parse(readFileSync(RECORD, 'utf8'));
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const sameEngine = sha(readFileSync(record.engine.module)) === record.engine.module_sha256;
const why = 'research-model.mjs changed after the probe; the record keeps what the probed engine did';
const curveNow = (() => { try { return parCurve(record.month_end); } catch { return null; } })();
const sameCurve = JSON.stringify(curveNow) === JSON.stringify(record.par_curve);

test('robots rules: the longest matching rule of the any-client group decides', () => {
  // Another client's group, before and after the any-client group, does not apply.
  const text = '# comment\nUser-agent: Early\nDisallow: /investments/\n\nUser-agent: *\nAllow: /\nDisallow: /sign-in/ # private\n' +
    'Disallow: /a/\nAllow: /a/b/\n\nUser-agent: Other\nDisallow: /investments/\n\nUser-agent: Bot\nUser-agent: *\nDisallow: /p/\n' +
    'Sitemap: https://example.invalid/s.xml\n';
  assert.equal(robotsAllows(text, '/investments/products/bnd/x'), true);
  assert.equal(robotsAllows(text, '/sign-in/form'), false);
  assert.equal(robotsAllows(text, '/a/c'), false);
  assert.equal(robotsAllows(text, '/a/b/c'), true);
  assert.equal(robotsAllows(text, '/p/q'), false);
  assert.equal(robotsAllows('User-agent: *\nDisallow: /investments/', '/investments/products/api/product-details/0928'), false);
  assert.equal(robotsAllows('', '/anything'), true);
});

test('page payloads are read as data, braces and quotes inside strings included', () => {
  const html = '<script>window.__X__ = {"a":"}{\\"","b":{"c":[1,{"d":"x"}]}};\nconst y = window.__X__;</script>';
  assert.deepEqual(pagePayload(html, '__X__'), { a: '}{"', b: { c: [1, { d: 'x' }] } });
  assert.throws(() => pagePayload(html + html, '__X__'), /repeated/);
  assert.throws(() => pagePayload(html, '__Y__'), /missing/);
  assert.throws(() => pagePayload('window.__X__ = [1]', '__X__'), /not an object/);
  assert.throws(() => pagePayload('window.__X__ = {"a":1', '__X__'), /unterminated/);
});

test('the par curve is read by straight lines between the history nodes', () => {
  const curve = { DGS3MO: 0.04, DGS1: 0.042, DGS2: 0.044, DGS5: 0.047, DGS10: 0.05, DGS20: 0.055 };
  assert.ok(Math.abs(parAt(curve, 1.5) - 0.043) < 1e-12);
  assert.ok(Math.abs(parAt(curve, 7.5) - 0.0485) < 1e-12);
  assert.equal(parAt(curve, 2), 0.044);
  assert.equal(parAt(curve, 25), 0.055);
  assert.throws(() => parAt(curve, 0.1), /outside/);
});

test('the record lists the six funds, read once each and at least 2 s apart', () => {
  assert.equal(record.schema, 'vanguard-bond-profiles-v1');
  assert.deepEqual(record.funds.map(f => f.symbol), Object.keys(FUNDS));
  const requests = record.funds.flatMap(f => [f.page, f.api]).sort((a, b) => a.requested_at.localeCompare(b.requested_at));
  assert.equal(requests.length, record.fetch.requests);
  assert.equal(new Set(requests.map(r => r.url)).size, requests.length);
  for (const [a, b] of requests.slice(1).map((r, i) => [requests[i], r]))
    assert.ok(Date.parse(b.requested_at) - Date.parse(a.requested_at) >= 2000, b.url);
  assert.deepEqual([requests[0].requested_at, requests.at(-1).requested_at], [record.fetch.from, record.fetch.to]);
  for (const f of record.funds) {
    assert.equal(f.page.url, pageUrl(f.symbol));
    assert.equal(f.api.url, apiUrl(f.port_id));
    assert.ok([f.page, f.api].every(r => r.status === 200 && /^[0-9a-f]{64}$/.test(r.sha256)));
    assert.equal(f.kind, TREASURY.includes(f.symbol) ? 'treasury' : 'credit');
    assert.equal(f.credit_convention_in_engine, Boolean(CREDIT_CONVENTIONS[f.symbol]));
    assert.equal(f.yield_to_maturity.date, record.month_end);
    assert.equal(f.duration.date, record.month_end);
    assert.ok(f.sec_yield.date > record.month_end && f.sec_yield.date <= record.observed_on);
  }
});

test('the curve is the row of that day in each archived FRED file', () => {
  for (const f of parCurve(record.month_end).files) {
    const lines = gunzipSync(readFileSync(`data/history/macro/${f.id}/2026.csv.gz`)).toString('utf8').trim().split('\n');
    assert.equal(lines[0].split(',')[0], 'date');
    assert.equal(f.row, lines.find(line => line.startsWith(`${record.month_end},`)));
    assert.equal(f.value, Number((Number(f.row.split(',')[1]) / 100).toFixed(6)));
  }
});

test('the recorded curve is the archived one', { skip: !sameCurve && 'the archived FRED rows of that day changed after the probe' }, () => {
  assert.deepEqual(curveNow, record.par_curve);
});

test('every comparison recomputes from the recorded curve', () => {
  assert.deepEqual(Object.keys(record.par_curve.curve), record.par_curve.files.map(f => f.id));
  for (const f of record.par_curve.files) assert.equal(record.par_curve.curve[f.id], f.value);
  assert.deepEqual(record.comparison.map(r => r.symbol), record.funds.map(f => f.symbol));
  for (const f of record.funds) {
    const r = record.comparison.find(c => c.symbol === f.symbol), curve = parAt(record.par_curve.curve, f.average_effective_maturity.value);
    assert.equal(r.par_at_maturity, Number(curve.toFixed(8)));
    assert.equal(r.gap_bp, Math.round((f.yield_to_maturity.value - curve) * 1e5) / 10);
    assert.equal(r.option_adjusted_spread_bp, f.option_adjusted_spread_bp === null ? null : Math.round(f.option_adjusted_spread_bp * 10) / 10);
    assert.equal(r.option_adjusted_spread_bp === null, f.kind === 'treasury');
  }
});

test('the engine view recomputes, and a fund without a credit convention is priced as a Treasury fund', { skip: !sameEngine && why }, () => {
  assert.equal(record.engine.market, LATEST);
  assert.equal(record.engine.sha256, sha(readFileSync(LATEST)));
  assert.deepEqual(engineView(record.funds), record.engine);
  const curve = { DGS2: 4.85, DGS30: 5.43 };
  for (const row of record.engine.rows) {
    assert.deepEqual(row.profile, engineProfile(record.funds.find(f => f.symbol === row.symbol)));
    assert.equal(row.credit_convention, null);
    assert.ok(row.priced && !row.stale && row.expected_loss === 0 && row.spread_beta === 0);
    assert.ok(Math.abs(row.carry - (row.profile.yieldToMaturity - row.profile.expenseRatio)) < 1e-12);
    const late = bondAssumptions({ symbol: row.symbol, bond_profile: row.profile },
      { informationAsOf: row.first_stale.information_as_of, yieldCurve: curve });
    assert.equal(late.yieldToMaturity, curve.DGS30 / 100);
    assert.deepEqual(firstStale(row.symbol, row.profile), row.first_stale);
  }
  // With a credit convention the same profile is withdrawn when stale, as LQD is.
  const lqd = bondAssumptions({ symbol: 'LQD', bond_profile: record.engine.rows[0].profile },
    { informationAsOf: record.engine.rows[0].first_stale.information_as_of, yieldCurve: curve });
  assert.equal(lqd, null);
});

test('the backlog quotes the probe', () => {
  const text = readFileSync('docs/pendientes.md', 'utf8');
  const start = text.indexOf('- **Fuente de Vanguard (28-dic-2026):**');
  assert.ok(start >= 0);
  const paragraph = text.slice(start, text.indexOf('\n- ', start + 1)).replace(/\s+/g, ' ');
  const comma = (x, digits) => x.toFixed(digits).replace('.', ',').replace('-', '−');
  const rows = record.comparison;
  const treasury = rows.filter(r => r.kind === 'treasury').map(r => r.gap_bp), credit = rows.filter(r => r.kind === 'credit');
  assert.ok(paragraph.includes(`difieren entre ${comma(Math.min(...treasury), 1)} y ${comma(Math.max(...treasury), 1)} puntos básicos`));
  assert.deepEqual(credit.map(r => r.symbol), ['BND', 'VCIT', 'VCSH']);
  assert.ok(paragraph.includes(`quedan ${credit.map(r => Math.round(r.gap_bp)).join(', ').replace(/, (\d+)$/, ' y $1')} puntos por encima`));
  assert.ok(paragraph.includes(`(${credit.map(r => Math.round(r.option_adjusted_spread_bp)).join(', ').replace(/, (\d+)$/, ' y $1')})`));
  assert.equal(record.month_end, '2026-11-30');
  assert.ok(paragraph.includes('la última TIR era la del 30-nov'));
  assert.ok(record.engine.rows.every(r => r.first_stale.information_as_of === '2027-01-15'));
  assert.ok(paragraph.includes('desde el 15-ene-2027'));
  assert.ok(paragraph.includes('trataría a los seis como fondos del Tesoro'));
  assert.ok(paragraph.includes('[sondeo](auditorias/perfiles-vanguard-2026-12-28.json)'));
});
