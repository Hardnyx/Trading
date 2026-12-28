import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { gunzipSync } from 'node:zlib';
import { classify, reconcile, yahooCloses, PROBE } from '../scripts/vanguard_close_reconciliation.mjs';
import { FUNDS } from '../scripts/vanguard_bond_profile_probe.mjs';

const RECORD = 'docs/auditorias/cierres-vanguard-yahoo-2026-12-28.json';
const record = JSON.parse(readFileSync(RECORD, 'utf8'));
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const archived = record.funds.map(f => yahooCloses(f.symbol, f.from, f.to));
const sameHistory = record.funds.every((f, i) => archived[i].digest === f.yahoo_rows_digest);
const why = 'the archived Yahoo history was rewritten after 2026-12-28; the record keeps what it held then';

test('closes are equal to the cent, a half cent Yahoo rounds, or different', () => {
  assert.equal(classify(70.88, 70.879997), 'equal');
  assert.equal(classify(72.515, 72.519997), 'half_cent_up');
  assert.equal(classify(72.515, 72.510002), 'half_cent_down');
  assert.equal(classify(70.93, 70.879997), 'differs');
  assert.equal(classify(57.6, 57.580002), 'differs');
  assert.equal(classify(72.51, 72.519997), 'differs');   // a full cent is not rounding
  assert.equal(classify(58.775, 58.779999), 'half_cent_up');
  assert.equal(classify(70.88, 70.875), 'differs');       // the half cent must be the issuer's
});

test('Yahoo rows are the archived close column between the two dates, both included', () => {
  const f = record.funds[0], text = ['2025', '2026'].flatMap(year =>
    gunzipSync(readFileSync(`data/history/prices/${f.symbol}/${year}.csv.gz`)).toString('utf8').trim().split('\n').slice(1));
  const expected = text.map(line => line.split(',')).filter(([date]) => date >= f.from && date <= f.to).map(c => ({ date: c[0], close: c[4] }));
  assert.deepEqual(yahooCloses(f.symbol, f.from, f.to).rows, expected);
});

test('a repeated issuer close is flagged only when its NAV moved', () => {
  const yahoo = [['2026-01-02', '10.010000'], ['2026-01-05', '10.050000'], ['2026-01-06', '10.100000'], ['2026-01-07', '10.150000'], ['2026-01-08', '10.200000']];
  const read = () => ({ rows: yahoo.map(([date, close]) => ({ date, close })), digest: 'x' });
  const market = [['2026-01-02', 10.01], ['2026-01-05', 10.045], ['2026-01-06', 10.045], ['2026-01-07', 10.045], ['2026-01-08', 10.2]];
  const nav = [['2026-01-02', 10], ['2026-01-05', 10.04], ['2026-01-06', 10.09], ['2026-01-07', 10.09], ['2026-01-08', 10.19]];
  const body = { data: { 'pricing.daily.MKTP': market.map(([effectiveDate, price]) => ({ effectiveDate, price })),
    'pricing.navHistorical': { 1: nav.map(([date, price]) => ({ date, price })) } } };
  const r = reconcile('TEST', body, 'sha', read);
  assert.deepEqual([r.compared, r.equal, r.half_cent_up, r.half_cent_down], [5, 2, 1, 0]);
  assert.deepEqual(r.differs.map(d => [d.date, d.issuer_repeated_previous]), [['2026-01-06', true], ['2026-01-07', false]]);
  assert.deepEqual(r.differs[0], { date: '2026-01-06', issuer_close: 10.045, issuer_previous: 10.045, issuer_nav: 10.09,
    issuer_nav_previous: 10.04, yahoo_close: 10.1, yahoo_previous: 10.05, issuer_repeated_previous: true });
  assert.throws(() => reconcile('TEST', { data: { ...body.data, 'pricing.daily.MKTP': [...body.data['pricing.daily.MKTP'], body.data['pricing.daily.MKTP'][0]] } }, 'sha', read), /repeated/);
});

test('the record compares the files the profile probe read, fund by fund', () => {
  const probe = JSON.parse(readFileSync(PROBE, 'utf8'));
  assert.equal(record.probe, PROBE);
  assert.equal(record.probe_sha256, sha(readFileSync(PROBE)));
  assert.deepEqual(record.funds.map(f => f.symbol), Object.keys(FUNDS));
  for (const f of record.funds) {
    assert.equal(f.api_sha256, probe.funds.find(p => p.symbol === f.symbol).api.sha256);
    assert.equal(f.equal + f.half_cent_up + f.half_cent_down + f.differs.length, f.compared);
    assert.equal(f.compared, f.issuer_sessions - f.issuer_only.length);
    assert.equal(f.compared, f.yahoo_sessions - f.yahoo_only.length);
  }
  const s = record.summary, sum = key => record.funds.reduce((n, f) => n + f[key], 0), rows = record.funds.flatMap(f => f.differs);
  assert.deepEqual([s.compared, s.equal, s.half_cent_up, s.half_cent_down, s.differs],
    [sum('compared'), sum('equal'), sum('half_cent_up'), sum('half_cent_down'), rows.length]);
  assert.deepEqual(s.differing_dates, [...new Set(rows.map(r => r.date))].sort());
  assert.equal(s.issuer_repeated_previous, rows.filter(r => r.issuer_repeated_previous).length);
  for (const r of rows) {
    assert.equal(classify(r.issuer_close, r.yahoo_close), 'differs');
    assert.equal(r.issuer_repeated_previous, r.issuer_close === r.issuer_previous && r.issuer_nav !== r.issuer_nav_previous);
  }
});

test('every differing session holds the archived Yahoo closes of that day and the one before', { skip: !sameHistory && why }, () => {
  record.funds.forEach((f, i) => {
    const rows = archived[i].rows, dates = rows.map(r => r.date);
    assert.equal(rows.length, f.yahoo_sessions);
    assert.deepEqual([dates[0], dates.at(-1)], [f.from, f.to]);
    for (const r of f.differs) {
      const k = dates.indexOf(r.date);
      assert.equal(r.yahoo_close, Number(rows[k].close));
      assert.equal(r.yahoo_previous, Number(rows[k - 1].close));
    }
  });
});

test('the backlog quotes the reconciliation', () => {
  const text = readFileSync('docs/pendientes.md', 'utf8');
  const start = text.indexOf('**Vanguard como segundo proveedor (28-dic-2026):**');
  assert.ok(start >= 0);
  const paragraph = text.slice(start, text.indexOf('**Hacer', start)).replace(/\s+/g, ' ');
  const s = record.summary, n = x => String(x).replace(/\B(?=(\d{3})+$)/g, '.');
  const sessions = new Set(record.funds.map(f => f.compared));
  assert.equal(sessions.size, 1);
  assert.ok(paragraph.includes(`En sus ${[...sessions][0]} sesiones`));
  assert.ok(record.funds.every(f => f.from === '2025-12-29' && f.to === '2026-12-24') && paragraph.includes('del 29-dic-2025 al 24-dic-2026'));
  assert.ok(paragraph.includes(`los ${n(s.compared)} cierres de los seis fondos`));
  assert.ok(paragraph.includes(`${n(s.equal)} al céntimo y ${s.half_cent_up} en que Vanguard da medio céntimo`));
  assert.equal(s.half_cent_down, 0);
  assert.deepEqual(s.differing_dates, ['2026-12-08']);
  assert.ok(paragraph.includes(`Los otros ${s.differs} son del 8-dic-2026`));
  const rows = record.funds.flatMap(f => f.differs);
  assert.ok(rows.every(r => r.issuer_repeated_previous && r.issuer_nav < r.issuer_nav_previous && r.yahoo_close < r.yahoo_previous));
  assert.ok(paragraph.includes(`repite el del 7-dic en ${['', 'un', 'dos', 'tres', 'cuatro', 'cinco'][s.issuer_repeated_previous]} fondos`));
  assert.ok(paragraph.includes('[conciliación](auditorias/cierres-vanguard-yahoo-2026-12-28.json)'));
});
