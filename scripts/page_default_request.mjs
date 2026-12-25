/** What the page proposes by default, outside the browser.
 *
 * The request is app.mjs calculationOptions(true) on a fresh workspace: funds only, no stock
 * ranking, scenarios conditioned on the yield curve. The search is the page's: independent starts
 * with the default search, then the final choice that removes sampling luck (reconcileSession).
 * scripts/test_browser_parity.mjs checks the request against what the page sends its workers.
 * The page also sends reserveReturn, which only app.mjs reads.
 */
import { composePortfolio, startSeeds, DEFAULT_COMPOSITION_RULES } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { reconcileSession } from "../dist/assets/js/session-selection.mjs?v=0.35.0";
import { compositionSettings } from "../dist/assets/js/stock-selection.mjs?v=0.35.0";
import { DEFAULT_MANDATE, DEFAULT_EXECUTION, DEFAULT_REGIMES, informationDate, mandate, execution, regimes,
  effectiveRegimes } from "../dist/assets/js/policy.mjs?v=0.35.0";

/** The settings, overrides and rules the page sends with its first search on a fresh workspace,
 * or with single stocks allowed when the user turns them on in the proposal limits. */
export function pageDefaultRequest(market, volatility, { stockSelection = "off" } = {}) {
  if (!["off", "on"].includes(stockSelection)) throw Error(`unknown stockSelection ${stockSelection}`);
  const data = { ...market, volatility }, info = informationDate(data);
  const settings = { model: "merton", horizon: 1, paths: 3000, seed: 20261024, driftMode: "fundamental",
    manualReturn: 0.06, lambda: 0.94, jumpIntensity: 0.35, jumpMean: -0.12, jumpVol: 0.08,
    uncertainFundamentals: true, volatilityMode: "hybrid", stockSelection };
  return {
    settings: { ...compositionSettings(settings), asOf: data.price_as_of, informationAsOf: info,
      mandate: mandate({ ...DEFAULT_MANDATE, horizon: settings.horizon }), execution: execution({ ...DEFAULT_EXECUTION }),
      macroRegimes: effectiveRegimes(regimes(structuredClone(DEFAULT_REGIMES)), "curve", data.macro || [], info).rows,
      regimeProbabilities: "curve", capital: 100000, research: {}, assetAssumptions: {},
      yieldCurve: Object.fromEntries((data.macro || []).map(r => [r.id, r.value])), volatilityData: volatility ?? null,
      account: { enabled: false, cash: 0, positions: [] }, baseline: null },
    overrides: {}, rules: { ...DEFAULT_COMPOSITION_RULES } };
}

/** The page's search for a request: one start per seed of startSeeds, then reconcileSession. */
export function pageDefaultProposal(market, volatility, { settings, overrides, rules }) {
  const data = { ...market, volatility }, proposals = startSeeds((settings.seed ?? 20261024) >>> 0).map(start =>
    composePortfolio(data, { ...settings, seed: start }, overrides, rules, { deferRobustDecision: true }));
  return reconcileSession(data, settings, overrides, rules, proposals);
}

/** Same request with keys in a fixed order and without the field only app.mjs reads. */
export function comparableRequest(settings) {
  const canon = v => Array.isArray(v) ? v.map(canon)
    : v && typeof v === "object" ? Object.fromEntries(Object.keys(v).sort().map(k => [k, canon(v[k])])) : v;
  const { reserveReturn, ...rest } = canon(settings);
  return rest;
}
