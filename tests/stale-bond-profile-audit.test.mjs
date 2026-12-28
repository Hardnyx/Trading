import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import {
  dailyFiles, dailyMarket, historicalCuts, historicalCut, evaluate, curveAt, MODULE,
} from '../scripts/stale_bond_profile_audit.mjs';
import { bondAssumptions } from '../dist/assets/js/research-model.mjs?v=0.35.0';
import { FUNDS, historicalSnapshot } from '../scripts/web_proposal_history.mjs';
import { SEEDS, VARIANTS } from '../scripts/stale_bond_profile_whatif.mjs';

const AUDIT = 'docs/auditorias/perfiles-bonos-vencidos-2026-12-28.json';
const audit = JSON.parse(readFileSync(AUDIT, 'utf8'));
const WHATIF = 'docs/auditorias/perfiles-bonos-vencidos-decisiones-2026-12-28.json';
const whatif = JSON.parse(readFileSync(WHATIF, 'utf8'));
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const sameEngine = sha(readFileSync(MODULE)) === audit.rule.module_sha256;
const why = 'the audit describes the engine of its module hash; a later engine needs a new audit';

test('the audit lists every archived daily market and every development cut, with their bytes', () => {
  assert.deepEqual(audit.daily.files.map(f => f.path), dailyFiles().filter(p => p <= audit.daily.files.at(-1).path));
  assert.deepEqual(audit.historical.files.map(f => f.path), historicalCuts());
  for (const f of audit.daily.files) assert.equal(sha(readFileSync(f.path)), f.sha256, f.path);
  for (const f of audit.historical.files) {
    assert.equal(sha(readFileSync(f.path)), f.sha256, f.path);
    assert.equal(sha(readFileSync(f.decision_path)), f.decision_sha256, f.decision_path);
  }
});

test('sampled markets and cuts recompute from the archives', { skip: !sameEngine && why }, () => {
  const files = audit.daily.files;
  // The 15-dic evening market carries profiles from 1 to 4 days old.
  const mixed = files.find(f => f.path === 'data/snapshots/2026-12/2026-12-15T221348380282Z.json');
  for (const f of [files[0], files[40], files[100], mixed, files.at(-1)])
    assert.deepEqual(dailyMarket(f.path).summary, f);
  const ages = dailyMarket(mixed.path).funds.map(r => r.age_days);
  assert.ok(Math.min(...ages) < mixed.max_age_days && Math.max(...ages) === mixed.max_age_days);
  const cuts = new Set([...audit.historical.stale.map(r => r.cut), '2024-12-31']);
  for (const f of audit.historical.files.filter(c => cuts.has(c.cut))) {
    const { stale, ...rest } = historicalCut(f.path);
    assert.deepEqual(rest, f);
    assert.deepEqual(stale, audit.historical.stale.filter(r => r.cut === f.cut));
  }
});

test('the curve holds each value dated on or before the information date, as the composer builds it', () => {
  const macro = [{ id: 'DGS2', value: 3.6, date: '2025-09-30' }, { id: 'DGS5', value: 3.7, date: '2025-09-26' },
    { id: 'DGS30', value: 4.8, date: '2025-10-01' }];
  assert.deepEqual(curveAt({ macro }, '2025-09-30'), { DGS2: 3.6, DGS5: 3.7 });
});

test('every recorded fund row recomputes from its recorded inputs', { skip: !sameEngine && why }, () => {
  for (const c of audit.historical.files)
    for (const r of c.funds)
      assert.deepEqual(evaluate(r.symbol, r.profile, c.price_as_of, c.information_as_of, c.curve, r.held), r,
        `${c.cut} ${r.symbol}`);
});

test('the summaries are the tally of the rows', () => {
  const h = audit.historical, d = audit.daily;
  assert.equal(h.cuts, h.files.length);
  assert.equal(h.profiles, h.files.reduce((n, c) => n + c.funds.length, 0));
  const stale = h.files.flatMap(c => c.funds.filter(r => r.stale).map(r => [c.cut, r.symbol]));
  assert.deepEqual(h.stale.map(r => [r.cut, r.symbol]), stale);
  for (const r of h.stale) {
    const c = h.files.find(f => f.cut === r.cut), row = c.funds.find(f => f.symbol === r.symbol);
    assert.equal(r.age_days, row.age_days);
    assert.equal(r.yield_used, row.yield_used);
    assert.equal(r.held, row.held);
    assert.deepEqual(r.curve, c.curve);
    assert.ok(r.age_days > audit.rule.stale_after_days);
  }
  for (const c of h.files)
    for (const r of c.funds) assert.equal(r.stale === true, r.age_days > audit.rule.stale_after_days, `${c.cut} ${r.symbol}`);
  assert.deepEqual(h.stale_held, h.stale.filter(r => r.held > 0));
  assert.equal(d.markets, d.files.length);
  assert.equal(d.from, d.files[0].information_as_of);
  assert.equal(d.to, d.files.at(-1).information_as_of);
  assert.equal(d.max_age_days, Math.max(...d.files.map(f => f.max_age_days ?? 0)));
  assert.equal(Math.max(...Object.values(d.oldest_by_fund).map(o => o.age_days)), d.max_age_days);
  assert.deepEqual(d.stale.map(r => r.path), d.files.flatMap(f => f.stale.map(() => f.path)));
});

test('a Treasury fund other than SHY takes the 30-year yield once its profile passes 45 days', { skip: !sameEngine && why }, () => {
  const curve = { DGS2: 3.6, DGS5: 3.8, DGS30: 4.8, T10YIE: 2.3 };
  const fund = (symbol, date, extra = {}) => bondAssumptions(
    { symbol, bond_profile: { date, yieldToMaturity: 0.038, duration: 4.25, expenseRatio: 0.0015, ...extra } },
    { asOf: '2025-09-30', informationAsOf: '2025-09-30', yieldCurve: curve });
  assert.equal(fund('IEI', '2025-08-16').yieldToMaturity, 0.038);  // 45 days: still the fund's own yield
  assert.equal(fund('IEI', '2025-08-15').yieldToMaturity, curve.DGS30 / 100);  // 46 days: the 30-year yield
  assert.equal(fund('SGOV', '2025-08-15', { duration: 0.1 }).yieldToMaturity, curve.DGS30 / 100);
  assert.equal(fund('SGOV', '2025-08-15', { duration: 0.1 }).duration, 0.1);
  assert.equal(fund('SHY', '2025-08-15').yieldToMaturity, curve.DGS2 / 100);
  assert.equal(fund('LQD', '2025-08-15'), null);
  assert.equal(fund('TIP', '2025-08-15', { inflationLinked: true, realYield: 0.017 }), null);
});

test('the 1966-2022 history behind H4.2 and H5 dates every bond profile at its decision', () => {
  // So its bond funds never reach the 45-day rule, whatever the date of the profile it was given.
  const symbols = Object.keys(FUNDS), date = '1999-09-30';
  const rows = ['1999-09-29', date].map(d => ({ date: d, bill_yield: 4.7, ten_year_yield: 5.9,
    ...Object.fromEntries(symbols.map(s => [s, 0.1])) }));
  const old = { yieldToMaturity: 0.06, duration: 5, expenseRatio: 0.0015, date: '1999-01-01' };
  const profiles = Object.fromEntries(symbols.filter(s => s !== 'SPY').map(s => [s, old]));
  const snapshot = historicalSnapshot(rows, { profiles, dividend_yield: 0.02, price_earnings: 20, inflation: 0.02 }, date);
  const bonds = snapshot.assets.filter(a => a.bond_profile);
  assert.equal(bonds.length, symbols.length - 1);
  for (const a of bonds) assert.equal(a.bond_profile.date, date, a.symbol);
});

test('the repeated decisions cover every stale case, and the published engine gives the archived decision', () => {
  assert.equal(whatif.audit, AUDIT);
  assert.equal(whatif.audit_sha256, sha(readFileSync(AUDIT)));
  assert.deepEqual(whatif.runs.map(r => [r.cut, r.symbol, r.variant, r.seed]),
    audit.historical.stale.flatMap(s => SEEDS.flatMap(seed => VARIANTS.map(v => [s.cut, s.symbol, v, seed]))));
  for (const r of whatif.runs) {
    const stale = audit.historical.stale.find(s => s.cut === r.cut);
    const decision = JSON.parse(readFileSync(audit.historical.files.find(f => f.cut === r.cut).decision_path));
    assert.equal(r.market_sha256, decision.market_sha256);
    assert.equal(r.information_as_of, r.cut);
    assert.equal(r.yield_used, { as_published: stale.yield_used, unpriced: null, own_yield: stale.profile_yield }[r.variant]);
    assert.equal(r.held, r.positions.find(p => p[0] === r.symbol)?.[1] ?? 0);
    assert.ok(Math.abs(r.positions.reduce((t, p) => t + p[1], 0) - 1) < 1e-9);
    if (r.variant === 'as_published' && r.seed === decision.settings.seed) {
      assert.deepEqual(r.positions, decision.positions.map(p => [p.symbol, p.weight]), r.cut);
      assert.equal(r.status, decision.status);
    }
  }
});

test('the backlog quotes the audit', () => {
  const text = readFileSync('docs/pendientes.md', 'utf8');
  const start = text.indexOf('**Perfiles vencidos (28-dic-2026):**');
  assert.ok(start > 0, 'paragraph missing');
  const paragraph = text.slice(start, text.indexOf('\n- ', start)).replace(/\s+/g, ' ');
  const pct = x => (100 * x).toFixed(2).replace('.', ',') + ' %';
  const d = audit.daily, h = audit.historical;
  assert.ok(paragraph.includes(`los ${d.markets} mercados diarios archivados`), 'daily count');
  assert.ok(paragraph.includes(`el perfil más viejo tenía ${d.max_age_days} días`), 'daily age');
  assert.ok(paragraph.includes(`${h.cuts} cortes de desarrollo`) && paragraph.includes(`${h.profiles} perfiles`), 'cuts');
  const [iei] = h.stale_held;
  assert.equal(h.stale_held.length, 1);
  for (const quote of [`${iei.symbol} el 30-sep-2025, a los ${iei.age_days} días`, `tomó un ${pct(iei.yield_used)}`,
    `su propia TIR era un ${pct(iei.profile_yield)}`, `la de cinco años, un ${pct(iei.curve.DGS5 / 100)}`,
    `con un ${Math.round(iei.held * 100)} % de la cartera`])
    assert.ok(paragraph.includes(quote), quote);
  for (const r of h.stale.filter(r => r.held === 0))
    assert.ok(paragraph.includes(`${r.symbol} (${r.age_days} días`), r.symbol);
  const month = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
  const day = iso => `${Number(iso.slice(8))}-${month[Number(iso.slice(5, 7)) - 1]}`;
  assert.ok(paragraph.includes(`entre el ${day(d.from)} y el ${day(d.to)} no pasó nunca`) && d.stale.length === 0, 'daily range');
  const run = (cut, variant, seed) => whatif.runs.find(r => r.cut === cut && r.variant === variant && r.seed === seed);
  const [first, second] = SEEDS;
  const own = run(iei.cut, 'own_yield', first), bare = run(iei.cut, 'unpriced', first), other = run(iei.cut, 'as_published', second);
  assert.ok(paragraph.includes(`IEI pasa del ${Math.round(iei.held * 100)} al ${Math.round(own.held * 100)} %`), 'own yield');
  assert.ok(bare.status === 'hold' && bare.positions.length === 1 && bare.positions[0][0] === 'CASH' &&
    paragraph.includes('sin precio, el motor se queda en efectivo'), 'unpriced');
  assert.ok(other.held === 0 && paragraph.includes('con la otra semilla el motor publicado no compra IEI'), 'other seed');
  const unchanged = h.stale.filter(s => SEEDS.every(seed =>
    JSON.stringify(run(s.cut, 'own_yield', seed).positions) === JSON.stringify(run(s.cut, 'as_published', seed).positions)));
  assert.deepEqual(unchanged.map(s => [s.cut, s.symbol]), [['2025-12-31', 'IEF']]);
  assert.ok(paragraph.includes('Solo el 31-dic-2025 dar a IEF su propia TIR deja igual las dos decisiones'), 'unchanged');
});
