import { prepareComposition, reconcileStarts, finalizeCompositionDecision, validWeights } from './composer.mjs?v=0.35.0';
import { MODEL_VARIANTS, variantInputs } from './robust-core.mjs?v=0.35.0';
import { rankRobustCandidates } from './reliable-selection.mjs?v=0.35.0';
import { pairedDecisionEvidence, riskOnlyModels, tailStressInputs, DECISION_EXPERIMENT_SEEDS } from './robust-decision.mjs?v=0.35.0';
import { riskSamplingEvidence } from './simulation-evidence.mjs?v=0.35.0';
import { generatePaths, evaluatePaths, utilityCertaintyEquivalent } from './path-model.mjs?v=0.35.0';
import { centeredTriangularQuantile } from './return-model.mjs?v=0.35.0';
import { tradePlan } from './policy.mjs?v=0.35.0';

/**
 * Final choice among the candidates of a proposal made in the web session.
 *
 * The registered engine (0.35.0) screens them on 100 paths and ranks the
 * finalists on 1,000. The luck of those samples is worth more than the
 * difference between portfolios, and the most volatile ones gain the most
 * from it. The simulator's expected return of every asset is exact, so the
 * simulated return of each portfolio is its own control variate: what it won
 * by luck is subtracted before comparing (Glasserman 2003, sec. 4.1).
 *
 * Candidates, limits, economic models, seeds, number of paths, treatment of
 * ties and independent confirmation are the registered ones. The engine is
 * not edited because sealed forecasts are identified by its source code.
 */

/** Exact expected gross return at the horizon under one set of anchors. */
export function expectedGross(inputs) {
  const H = inputs.options.horizon, uncertain = inputs.options.uncertainFundamentals !== false, grid = 2000;
  return inputs.anchors.map(({ low, annual, high }) => {
    if (H === 1 || !uncertain) return (1 + annual) ** H;
    let total = 0;
    for (let k = 0; k < grid; k++) total += (1 + centeredTriangularQuantile((k + .5) / grid, low, annual, high)) ** H;
    return total / grid;
  });
}

/** Path utilities without the part explained by the portfolio's lucky return. */
export function withoutSampleLuck(utilities, weights, sample, expected) {
  const n = sample.paths, last = sample.steps, luck = new Float64Array(n);
  for (let i = 0; i < weights.length; i++) if (weights[i] > 0)
    for (let p = 0; p < n; p++) luck[p] += weights[i] * (sample.gross[i][p * (last + 1) + last] - expected[i]);
  const mean = a => a.reduce((s, v) => s + v, 0) / n, centre = mean(luck), level = mean(utilities);
  let joint = 0, own = 0;
  for (let p = 0; p < n; p++) { joint += (luck[p] - centre) * (utilities[p] - level); own += (luck[p] - centre) ** 2; }
  const slope = own > 1e-18 ? joint / own : 0;
  return utilities.map((u, p) => u - slope * luck[p]);
}

const mean = values => values.reduce((s, v) => s + v, 0) / values.length;
const positionsOf = (x, w) => x.assets.flatMap((a, i) => w[i] > 1e-9 ? [{ symbol: a.symbol, weight: w[i] }] : []);
const keyOf = positions => positions.map(p => [p.symbol, Math.round(p.weight * 1e8)])
  .sort((a, b) => a[0].localeCompare(b[0])).map(p => p.join(':')).join('|');

/** The engine's reference mixes: index with cash or SHY, and pairs and
 * triples of bond funds and the index at up to 35/35/25%. */
function referenceMixes(x) {
  const cash = x.assets.findIndex(a => a.symbol === 'CASH'), shy = x.assets.findIndex(a => a.symbol === 'SHY'),
    market = x.assets.findIndex(a => a.symbol === x.policy.benchmark), mixes = [],
    mix = entries => {
      const w = Array(x.assets.length).fill(0);
      for (const [i, v] of entries) w[i] += v;
      w[cash] += 1 - w.reduce((s, v) => s + v, 0);
      return w;
    },
    keep = w => { if (validWeights(w, x)) mixes.push(w); },
    most = i => Math.min(.35, i === shy ? x.rules.reserveCap : x.rules.maxFund, x.rules.maxGlobal);
  if (market >= 0) for (let k = 0; k <= 20; k++) for (const share of [0, .5, 1]) {
    const reserve = Math.max(x.requiredCash, (1 - k / 20) * (1 - share));
    keep(mix([[market, k / 20], ...(shy >= 0 ? [[shy, Math.max(0, 1 - k / 20 - reserve)]] : [])]));
  }
  const funds = x.assets.flatMap((a, i) => x.buyAllowed[i] && (x.anchors[i].bond || i === market) ? [[i, most(i)]] : []);
  funds.forEach(([a, wa], i) => funds.slice(i + 1).forEach(([b, wb], j) => {
    keep(mix([[a, wa], [b, wb]]));
    for (const [c, wc] of funds.slice(i + j + 2)) {
      const third = Math.min(.25, wc, 1 - wa - wb - x.requiredCash);
      if (third > 1e-9) keep(mix([[a, wa], [b, wb], [c, third]]));
    }
  }));
  return mixes.map(w => positionsOf(x, w));
}

export function selectWithoutSampleLuck(x, candidates, { paths = 1000, starts = 1 } = {}) {
  const capital = x.current.capital, held = keyOf(x.current.positions), seen = new Set(), rows = [],
    initial = x.current.source === 'Capital inicial en efectivo';
  for (const p of [x.current.positions, ...candidates]) {
    if (!p?.length || p.some(r => !x.assets.some(a => a.symbol === r.symbol))) continue;
    const key = keyOf(p), hold = key === held;
    if (seen.has(key)) continue;
    seen.add(key);
    const weights = x.assets.map(a => Math.round((p.find(r => r.symbol === a.symbol)?.weight || 0) * 1e8) / 1e8);
    if (!hold && !validWeights(weights, x)) continue;
    const plan = tradePlan(x.assets, positionsOf(x, weights), x.current.positions, capital, x.costs);
    if (!hold && (!plan.complete || plan.smallTrades || (!initial && plan.turnover > x.costs.maxTurnover + 1e-8))) continue;
    rows.push({ key, weights, positions: positionsOf(x, weights), plan, hold });
  }
  const riskOnly = riskOnlyModels(x),
    models = MODEL_VARIANTS.map(v => { const inputs = variantInputs(x, v); return { id: v.id, inputs, expected: expectedGross(inputs), decides: !riskOnly.has(v.id) }; }),
    measure = (row, sample, model) => {
      const m = evaluatePaths(row.weights, sample, { capital, cost: row.plan.total, pathUtilities: true });
      return { ...m, utilities: withoutSampleLuck(m.pathUtilities, row.weights, sample, model.expected) };
    };
  for (const row of rows) Object.assign(row, { worstScore: Infinity, maximumRisk: 0, screenPass: true });
  for (const model of models) {
    const sample = generatePaths(model.inputs, 100, DECISION_EXPERIMENT_SEEDS.screen, 12);
    for (const row of rows) {
      const m = measure(row, sample, model);
      if (model.decides) row.worstScore = Math.min(row.worstScore, mean(m.utilities));
      row.maximumRisk = Math.max(row.maximumRisk, m.cvar95);
      if (m.cvar95 > x.rules.cvarBudget + 2 * m.cvar95SE ||
          m.lossProbability > x.rules.maxLossProbability + 2 * m.lossProbabilitySE ||
          m.liquidityFailureProbability > x.policy.maxLiquidityFailure + .05) row.screenPass = false;
    }
  }
  const byScore = (a, b) => b.worstScore - a.worstScore || a.key.localeCompare(b.key),
    screened = rows.filter(r => r.hold || r.screenPass),
    picked = new Set([held, ...[...screened].sort(byScore).slice(0, 16).map(r => r.key),
      ...screened.filter(r => !r.hold).sort((a, b) => a.maximumRisk - b.maximumRisk || byScore(a, b)).slice(0, 6).map(r => r.key)]),
    finalists = screened.filter(r => picked.has(r.key)).map(r => ({ ...r, worstScore: Infinity, maximumRisk: 0,
      minimumLowerGain: Infinity, feasible: true, models: [] })),
    holding = finalists.find(r => r.hold);
  for (const model of models) {
    const sample = generatePaths(model.inputs, paths, DECISION_EXPERIMENT_SEEDS.selection, 52),
      still = measure({ ...holding, plan: { total: 0 } }, sample, model).utilities;
    for (const row of finalists) {
      const m = measure(row, sample, model), risk = riskSamplingEvidence(m, x.rules, x.policy);
      row.maximumRisk = Math.max(row.maximumRisk, risk.rows[0].upper);
      if (risk.failures.length) row.feasible = false;
      if (!model.decides) continue;
      const evidence = pairedDecisionEvidence(m.utilities, still, x.policy, capital),
        hurdle = Math.max(x.costs.minBenefit, row.plan.total * x.costs.benefitCostRatio);
      row.models.push({ id: model.id, utilities: m.utilities });
      row.worstScore = Math.min(row.worstScore, mean(m.utilities));
      row.minimumLowerGain = Math.min(row.minimumLowerGain, evidence.lowerGain);
      if (!row.hold && (evidence.meanUtilityGain <= 0 || evidence.lowerGain < hurdle)) row.feasible = false;
    }
  }
  const tail = generatePaths(tailStressInputs(x), paths, DECISION_EXPERIMENT_SEEDS.selection, 52);
  for (const row of finalists) {
    const risk = riskSamplingEvidence(evaluatePaths(row.weights, tail, { capital, cost: row.plan.total, riskOnly: true }), x.rules, x.policy);
    row.maximumRisk = Math.max(row.maximumRisk, risk.rows[0].upper);
    if (risk.failures.length) row.feasible = false;
  }
  const eligible = finalists.filter(r => !r.hold && r.feasible),
    { leader, unresolved, indifferent, chosen: best } = rankRobustCandidates(eligible, x.policy, capital, x.costs.minBenefit),
    chosen = best || holding, peers = unresolved.filter(r => r !== chosen), spread = [...new Set([...unresolved, chosen])],
    overlap = r => chosen.weights.reduce((s, w, i) => s + Math.min(w, r.weights[i]), 0),
    minimumOverlap = Math.min(1, ...peers.map(overlap)),
    worth = r => utilityCertaintyEquivalent(r.worstScore, x.policy, capital);
  return { positions: chosen.positions,
    stability: { method: 'robust-finite-pool', starts, compared: finalists.length, commonPaths: paths,
      selectionRule: 'bounded-regret', practicalTies: Math.max(0, indifferent.length - 1),
      indifferenceDollars: x.costs.minBenefit, selectedRegretUpper: chosen.regret?.upperGain ?? null,
      unresolved: peers.length, minimumOverlap,
      ranges: x.assets.map((a, i) => ({ symbol: a.symbol, minimum: Math.min(...spread.map(r => r.weights[i])),
        maximum: Math.max(...spread.map(r => r.weights[i])) })).filter(r => r.maximum > 1e-9),
      level: minimumOverlap >= .8 ? 'high' : minimumOverlap >= .6 ? 'medium' : 'low',
      scope: 'Unresolved worst-objective rankings; sampling uncertainty is not parameter or predictive validity' },
    selection: { method: 'registered-pool-with-expected-return-control', discovered: rows.length, screened: screened.length,
      finalists: finalists.length, admissible: eligible.length, seeds: DECISION_EXPERIMENT_SEEDS,
      indifferenceDollars: x.costs.minBenefit, selectedRegret: chosen.regret ?? null,
      pointLeader: leader ? { positions: leader.positions, worstCertaintyEquivalent: worth(leader) } : null,
      confirmationAttempts: 1, globalOptimalityClaim: false, minimumSelectedLowerGain: chosen.minimumLowerGain,
      candidates: finalists.map(r => ({ positions: r.positions, feasible: r.feasible, worstCertaintyEquivalent: worth(r),
        regret: r.regret ?? null, minimumLowerGain: r.minimumLowerGain, maximumRisk: r.maximumRisk,
        turnover: r.plan.turnover, selected: r === chosen })) } };
}

/** Same contract as the engine's reconcileStarts, for the user's own session. */
export function reconcileSession(snapshot, settings = {}, overrides = {}, rules = {}, proposals = []) {
  const x = prepareComposition(snapshot, settings, overrides, rules),
    pool = proposals.flatMap(p => [p?.positions, ...(p?.candidate_pool || [])]).filter(Boolean),
    explained = (a, i) => a.type === 'cash' || x.anchors[i].fundamental || x.anchors[i].bond ||
      (Number.isFinite(x.options.assetAssumptions?.[a.symbol]?.expectedReturn) && x.options.assetAssumptions[a.symbol].uncertainty > 0),
    comparable = Number.isFinite(x.riskFree) && x.assets.every((a, i) => explained(a, i) ||
      !x.current.positions.some(p => p.symbol === a.symbol && p.weight > 0));
  // Without candidates or a complete economic comparison the engine explains why.
  if (!proposals.some(p => p?.candidate_pool?.length) || !comparable) return reconcileStarts(snapshot, settings, overrides, rules, proposals);
  const { positions, stability, selection } = selectWithoutSampleLuck(x, [...pool, ...referenceMixes(x)], { starts: proposals.length }),
    { candidate_pool: _pool, ...prototype } = proposals.find(p => p?.model_inputs) || proposals.find(p => p?.positions?.length) || proposals[0],
    decided = finalizeCompositionDecision({ ...prototype, status: 'proposed', positions }, x, 1000);
  return { ...decided, diagnostics: { ...decided.diagnostics, stability, reliableSelection: selection } };
}
