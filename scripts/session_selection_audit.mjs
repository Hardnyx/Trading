/**
 * Frozen-input audit of the final choice of a web proposal: the same searches,
 * decided by the registered rule and by the one that discounts sample luck.
 *
 *   git show <commit>:dist/data/market.json > market.json        (and volatility.json)
 *   node scripts/session_selection_audit.mjs market.json volatility.json \
 *     [--seeds=20261024] [--starts=3] [--searches=<folder of saved searches>]
 *
 * Both choices are then measured on paths that neither rule has used. This is
 * numerical error of the simulator, not evidence about future returns.
 */
import { createHash } from 'node:crypto';
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { composePortfolio, prepareComposition, reconcileStarts, startSeeds } from '../dist/assets/js/composer.mjs?v=0.35.0';
import { expectedGross, reconcileSession, withoutSampleLuck } from '../dist/assets/js/session-selection.mjs?v=0.35.0';
import { compositionSettings } from '../dist/assets/js/stock-selection.mjs?v=0.35.0';
import { referenceRequest } from '../dist/assets/js/reference-preset.mjs?v=0.35.0';
import { MODEL_VARIANTS, variantInputs } from '../dist/assets/js/robust-core.mjs?v=0.35.0';
import { generatePaths, evaluatePaths, utilityCertaintyEquivalent } from '../dist/assets/js/path-model.mjs?v=0.35.0';
import { tradePlan } from '../dist/assets/js/policy.mjs?v=0.35.0';

const SEARCH = { candidates: 300, paths: 600, finalPaths: 3000, deferRobustDecision: true };
const FRESH = { seeds: [101, 202, 303, 404], paths: 1000 };
const mean = a => a.reduce((s, v) => s + v, 0) / a.length;

/** Worst-model value of 100,000 USD for each mix on every fresh sample, with
 * and without the luck of that sample. */
export function freshValues(x, mixes) {
  const capital = x.current.capital, rows = mixes.map(mix => ({ mix, simulated: [], exact: [],
    weights: x.assets.map(a => mix[a.symbol] || 0),
    cost: tradePlan(x.assets, Object.entries(mix).map(([symbol, weight]) => ({ symbol, weight })), x.current.positions, capital, x.costs).total }));
  for (const seed of FRESH.seeds) {
    const worst = rows.map(() => [Infinity, Infinity]);
    for (const variant of MODEL_VARIANTS) {
      const model = variantInputs(x, variant), sample = generatePaths(model, FRESH.paths, seed, 52), expected = expectedGross(model);
      rows.forEach((row, k) => {
        const { pathUtilities } = evaluatePaths(row.weights, sample, { capital, cost: row.cost, pathUtilities: true });
        worst[k][0] = Math.min(worst[k][0], mean(pathUtilities));
        worst[k][1] = Math.min(worst[k][1], mean(withoutSampleLuck(pathUtilities, row.weights, sample, expected)));
      });
    }
    rows.forEach((row, k) => ['simulated', 'exact'].forEach((name, j) =>
      row[name].push(Math.round(utilityCertaintyEquivalent(worst[k][j], x.policy, capital)))));
  }
  return rows.map(({ mix, simulated, exact }) => ({ mix, worst_model_value: Math.round(mean(exact)),
    each_sample: exact, each_sample_with_luck: simulated }));
}

export function auditCut(snapshot, { seeds = [20261024], starts = 3, load = null } = {}) {
  const { settings: registered, overrides, rules } = referenceRequest(snapshot),
    weights = p => Object.fromEntries(p.positions.map(r => [r.symbol, Math.round(r.weight * 1e6) / 1e6])), result = {};
  for (const scope of ['stocks', 'funds']) {
    const base = scope === 'stocks' ? registered : compositionSettings(registered), choices = [];
    for (const seed of seeds) {
      const settings = { ...base, seed }, find = k => composePortfolio(snapshot, { ...settings, seed: startSeeds(seed)[k] }, overrides, rules, SEARCH),
        searches = Array.from({ length: starts }, (_, k) => load ? load(scope, seed, k, () => find(k)) : find(k)),
        summary = p => ({ status: p.status, mix: weights(p), unresolved: p.diagnostics?.stability?.unresolved ?? null,
          median_return: p.metrics?.medianReturn, cvar95: p.metrics?.cvar95, loss_probability: p.metrics?.lossProbability });
      choices.push({ seed, candidates: searches.reduce((n, p) => n + (p.candidate_pool?.length || 0), 0),
        registered: summary(reconcileStarts(snapshot, settings, overrides, rules, structuredClone(searches))),
        session: summary(reconcileSession(snapshot, settings, overrides, rules, structuredClone(searches))) });
    }
    const mixes = [...new Map(choices.flatMap(c => [c.registered.mix, c.session.mix]).map(m => [JSON.stringify(Object.entries(m).sort()), m])).values()];
    result[scope] = { choices, fresh_samples: freshValues(prepareComposition(snapshot, base, overrides, rules), mixes) };
  }
  return result;
}

if (process.argv[1]?.endsWith('session_selection_audit.mjs')) {
  const files = process.argv.slice(2).filter(a => !a.startsWith('--')),
    option = (name, fallback) => process.argv.find(a => a.startsWith(`--${name}=`))?.slice(name.length + 3) ?? fallback,
    bytes = files.map(path => readFileSync(path)), [market, volatility] = bytes.map(b => JSON.parse(b)), folder = option('searches', null),
    load = folder && ((scope, seed, k, find) => {
      const path = `${folder}/${market.price_as_of}-${scope}-${seed}-${k}.json`;
      if (!existsSync(path)) writeFileSync(path, JSON.stringify(find()));
      return JSON.parse(readFileSync(path));
    });
  console.log(JSON.stringify({ price_as_of: market.price_as_of, generated_at: market.generated_at,
    market_sha256: createHash('sha256').update(bytes[0]).digest('hex'), volatility_sha256: createHash('sha256').update(bytes[1]).digest('hex'),
    starts: Number(option('starts', 3)), fresh: FRESH,
    ...auditCut({ ...market, volatility }, { seeds: option('seeds', '20261024').split(',').map(Number), starts: Number(option('starts', 3)), load }) }, null, 1));
}
