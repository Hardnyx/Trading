/** The development decisions that met a stale Treasury profile, rerun with two candidate fixes.
 *
 * For each cut the audit lists, reruns the reference decision on three versions
 * of the archived market, at the audited seed and the next one:
 *   as_published  the market as archived; at the audited seed it must give the
 *                 archived decision
 *   unpriced      the stale fund without its profile: the engine does not price it
 *   own_yield     the stale fund's profile dated at the information date: the
 *                 engine takes the fund's own last published yield
 * The engine code is the published one; only the market changes, in memory.
 * Development-period reconstructions: no outcome is read and nothing is evidence
 * of skill.
 *
 *   node scripts/stale_bond_profile_whatif.mjs <audit.json> <output.json> [workers]
 */
import { readFileSync, writeFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { createHash } from 'node:crypto';
import { spawn } from 'node:child_process';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { SEARCH } from './first_cut_engine.mjs';
import { composeMultiStart } from '../dist/assets/js/composer.mjs?v=0.35.0';
import { referenceRequest } from '../dist/assets/js/reference-preset.mjs?v=0.35.0';
import { bondAssumptions } from '../dist/assets/js/research-model.mjs?v=0.35.0';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const SELF = fileURLToPath(import.meta.url);
export const VARIANTS = ['as_published', 'unpriced', 'own_yield'];
export const SEEDS = [20261024, 20261025];
const sha = bytes => createHash('sha256').update(bytes).digest('hex');

/** decisionAtCut of first_cut_engine.mjs, with the seed of the reference request replaced. */
export function decideAt(market, volatility, seed) {
  if (volatility.as_of !== market.price_as_of) throw Error('Volatility is not calibrated on the snapshot cut');
  const snapshot = { ...market, volatility };
  const preset = referenceRequest(snapshot);
  if (preset.settings.informationAsOf !== market.requested_as_of) throw Error('Information date is not the cut');
  const settings = { ...preset.settings, seed };
  return { settings, model: composeMultiStart(snapshot, settings, preset.overrides, preset.rules, SEARCH) };
}

/** The archived market with the stale fund changed as the variant says. */
export function variantMarket(market, symbol, variant, info) {
  if (variant === 'as_published') return market;
  const assets = market.assets.map(a => {
    if (a.symbol !== symbol) return a;
    if (!a.bond_profile) throw Error(`${symbol} has no profile`);
    if (variant === 'unpriced') { const { bond_profile, ...rest } = a; return rest; }
    if (variant === 'own_yield') return { ...a, bond_profile: { ...a.bond_profile, date: info } };
    throw Error(`unknown variant ${variant}`);
  });
  return { ...market, assets };
}

/** One rerun: the decision and the yield the engine gave the stale fund. */
export function job(path, symbol, variant, seed) {
  const plain = gunzipSync(readFileSync(resolve(ROOT, path)));
  const volatility = JSON.parse(gunzipSync(readFileSync(resolve(ROOT, path.replace('.json.gz', '.volatility.json.gz')))));
  const archived = JSON.parse(plain), info = archived.requested_as_of;
  const market = variantMarket(archived, symbol, variant, info);
  const curve = Object.fromEntries((market.macro || []).filter(r => r.date <= info).map(r => [r.id, r.value]));
  const fund = market.assets.find(a => a.symbol === symbol);
  const bond = bondAssumptions(fund, { asOf: market.price_as_of, informationAsOf: info, yieldCurve: curve });
  const started = Date.now();
  const { settings, model } = decideAt(market, volatility, seed);
  return {
    cut: info, symbol, variant, seed, market_sha256: sha(plain), information_as_of: settings.informationAsOf,
    yield_used: bond ? bond.yieldToMaturity : null, status: model.status, reason: model.reason || null,
    positions: (model.positions || []).map(p => [p.symbol, p.weight]),
    held: (model.positions || []).find(p => p.symbol === symbol)?.weight ?? 0,
    seconds: Math.round((Date.now() - started) / 1000),
  };
}

function runChild(args) {
  return new Promise((ok, fail) => {
    const child = spawn(process.execPath, [SELF, '--job', ...args.map(String)], { stdio: ['ignore', 'pipe', 'inherit'] });
    let out = '';
    child.stdout.on('data', chunk => { out += chunk; });
    child.on('close', code => (code === 0 ? ok(JSON.parse(out)) : fail(Error(`job ${args.join(' ')} exited ${code}`))));
  });
}

async function main(auditPath, output, workers = 4) {
  const audit = JSON.parse(readFileSync(resolve(process.cwd(), auditPath), 'utf8'));
  const cases = audit.historical.stale.map(r => ({ ...r, path: audit.historical.files.find(f => f.cut === r.cut).path }));
  const queue = cases.flatMap(c => SEEDS.flatMap(seed => VARIANTS.map(v => [c.path, c.symbol, v, seed])));
  const results = new Array(queue.length);
  let next = 0;
  await Promise.all(Array.from({ length: Math.min(workers, queue.length) }, async () => {
    while (next < queue.length) {
      const i = next++;
      results[i] = await runChild(queue[i]);
      console.error(JSON.stringify([results[i].cut, results[i].variant, results[i].seed, results[i].status, results[i].held]));
    }
  }));
  const record = {
    schema: 'stale-bond-profile-whatif-v1', audit: auditPath, audit_sha256: sha(readFileSync(resolve(process.cwd(), auditPath))),
    engine_version: audit.engine_version, search: SEARCH, seeds: SEEDS, variants: VARIANTS, runs: results,
    limits: [
      'Two seeds show how much the search alone moves each decision; they do not bound it.',
      'The variants change one fund of one market; they are not the fix, which is a model change after the v3 activation.',
    ],
  };
  writeFileSync(resolve(process.cwd(), output), JSON.stringify(record, null, 1) + '\n');
}

if (process.argv[1] && resolve(process.argv[1]) === SELF) {
  if (process.argv[2] === '--job') {
    const [path, symbol, variant, seed] = process.argv.slice(3);
    process.stdout.write(JSON.stringify(job(path, symbol, variant, Number(seed))));
  } else {
    const [auditPath, output, workers] = process.argv.slice(2);
    if (!auditPath || !output) throw Error('usage: node scripts/stale_bond_profile_whatif.mjs <audit.json> <output.json> [workers]');
    await main(auditPath, output, Number(workers || 4));
  }
}
