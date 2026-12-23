/** Stock ranking of the deployed engine on historical as-of inputs.
 *
 * Reads one JSON object per line ({cut, rate, benchmark, stocks}) and writes
 * one line per cut with what the engine would have forecast for every stock.
 * Forecasts and anchors come from the functions the application calls, with
 * the reference settings and no overrides. No outcome is read here.
 */
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { constituentForecasts, buildReturnAnchors, marketExposure, BLUME_BETA_WEIGHT }
  from '../dist/assets/js/return-model.mjs?v=0.35.0';
import { fundamentalForecast } from '../dist/assets/js/research-model.mjs?v=0.35.0';
import { DEFAULT_MANDATE } from '../dist/assets/js/policy.mjs?v=0.35.0';

export function engineSignals({ cut, information = cut, rate, benchmark, stocks }) {
  if (!Number.isFinite(rate)) throw Error(`${cut}: missing short rate`);
  if ([benchmark, ...stocks].some(a => a.history.some(r => r.date > cut)))
    throw Error(`${cut}: price after the cut`);
  const universe = [benchmark, ...stocks],
    settings = { asOf: cut, informationAsOf: information, research: {}, yieldCurve: { DGS3MO: rate },
      mandate: DEFAULT_MANDATE, driftMode: 'fundamental' },
    lookup = constituentForecasts(universe, settings, {}),
    anchors = new Map(buildReturnAnchors(stocks, settings, {}, universe).map(a => [a.symbol, a]));
  if (!lookup.refinement) throw Error(`${cut}: no cross-sectional refinement`);
  const blume = beta => BLUME_BETA_WEIGHT * beta + 1 - BLUME_BETA_WEIGHT,
    any = [...lookup.refinement.values()][0], benchmarkBeta = blume(any.rawBeta) / any.beta;
  const rows = stocks.map(asset => {
    const f = lookup(asset.symbol), r = f?.refinement;
    if (!f || !r) {
      // The market exposure needs prices only, so stocks without a forecast have it too.
      const detail = fundamentalForecast(asset, {}, {}, { asOf: information, priceAsOf: cut }),
        exposure = marketExposure(asset, benchmark, cut);
      return { symbol: asset.symbol, status: 'unavailable',
        reason: detail.valid ? 'Fewer than 250 common sessions with the benchmark' : detail.error,
        beta: exposure ? blume(exposure.beta) / benchmarkBeta : null, omega: exposure?.omega ?? null };
    }
    return { symbol: asset.symbol, status: 'forecast', anchor: anchors.get(asset.symbol).annual,
      alpha: r.alpha, beta: r.beta, omega: r.omega, score: r.score,
      raw_signal: f.model.annualReturn, confidence: f.confidence,
      earnings_yield: f.effectiveBaseEPS / asset.price };
  });
  return { cut, risk_free: any.riskFree, market_return: any.marketReturn, covered_weight: any.coveredWeight, rows };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  for await (const line of createInterface({ input: process.stdin, crlfDelay: Infinity }))
    if (line.trim()) process.stdout.write(JSON.stringify(engineSignals(JSON.parse(line))) + '\n');
}
