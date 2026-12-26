/**
 * Daily review of the simulated fund.
 *
 * The published fund follows fondo-v2 (docs/fondo-v2-registro.json): fixed
 * strategic weights, rebalanced only when a sleeve drifts beyond 5 pp. The
 * archived fondo-v1 engine review (reviewFund) is kept for its record and
 * tests. Holdings roll forward with adjusted closes, so distributions stay
 * invested. Research simulation only: no broker orders.
 */
import { readFileSync, writeFileSync, mkdirSync, existsSync, readdirSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { createHash } from "node:crypto";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { composeMultiStart } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { economicClass } from "../dist/assets/js/economic-exposure.mjs?v=0.35.0";
import { generatePaths, PRICE_KERNEL_VERSION } from "../dist/assets/js/path-model.mjs?v=0.35.0";
import { withinPostCloseWindow } from "./capture_full_engine_origin.mjs";
import { REPLAY_PROTOCOL, replayInputs } from "./price_risk_replay.mjs";
import { SETTLE } from "./simulator_validation.mjs";
import { FUND_POLICY, emptyFundState, fundRequest, overlap, rebalanceOrders } from "../dist/assets/js/fund-policy.mjs";
import { FUND_V2, FUND_V3, mixWeights, reviewStrategic, timedEquityShare, volatilityForCut } from "../dist/assets/js/strategic-fund.mjs";

const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const round = (value, digits = 6) => Math.round(value * 10 ** digits) / 10 ** digits;

function adjustedOn(asset, date) {
  const rows = asset.history.filter(r => r.date <= date);
  return rows.at(-1) || null;
}

/** Reinvest distributions between two cuts by scaling share counts. */
export function rollForward(state, snapshot) {
  if (!state.as_of || state.as_of === snapshot.price_as_of) return structuredClone(state);
  const positions = state.positions.map(p => {
    const asset = snapshot.assets.find(a => a.symbol === p.symbol);
    const start = asset && adjustedOn(asset, state.as_of), end = asset && adjustedOn(asset, snapshot.price_as_of);
    if (!start || !end || !(start.close > 0 && start.adj_close > 0))
      throw Error("Falta historia para revalorizar " + p.symbol);
    const reinvest = (end.adj_close / start.adj_close) / (end.close / start.close);
    return { ...p, quantity: p.quantity * reinvest };
  });
  return { ...structuredClone(state), positions };
}

export function holdingsValue(state, snapshot) {
  const price = s => snapshot.assets.find(a => a.symbol === s)?.price;
  return state.cash + state.positions.reduce((total, p) => total + p.quantity * price(p.symbol), 0);
}

const weightsOf = (state, snapshot) => {
  const value = holdingsValue(state, snapshot),
    price = s => snapshot.assets.find(a => a.symbol === s)?.price;
  return [...state.positions.map(p => ({ symbol: p.symbol, weight: p.quantity * price(p.symbol) / value })),
    { symbol: "CASH", weight: state.cash / value }].filter(p => p.weight > 1e-9);
};

/** Hysteresis: returning to a portfolio left recently needs a larger gain. */
export function hysteresisHurdle(state, target, current, date, hurdle, policy = FUND_POLICY) {
  const recent = (state.held || []).filter(h => h.until && sessionsBetween(h.until, date) <= policy.hysteresis.sessions);
  const revisit = recent.find(h => overlap(h.positions, target) >= policy.hysteresis.overlap &&
    overlap(h.positions, current) < policy.hysteresis.overlap);
  return revisit ? { hurdle: hurdle * policy.hysteresis.multiplier, revisits: revisit.from } : { hurdle, revisits: null };
}

function sessionsBetween(a, b) {
  let count = 0;
  for (let d = new Date(a + "T12:00:00Z"); d < new Date(b + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() + 1))
    if (d.getUTCDay() % 6) count++;
  return count;
}

/** One review: returns the next state and an auditable record. */
export function reviewFund(snapshot, previous, { policy = FUND_POLICY, compose = composeMultiStart } = {}) {
  const state = rollForward(previous, snapshot), date = snapshot.price_as_of;
  const current = weightsOf(state, snapshot), value = holdingsValue(state, snapshot);
  const request = fundRequest(snapshot, state, policy);
  const model = compose(snapshot, request.settings, request.overrides, request.rules, policy.search);
  const audit = model.diagnostics?.robustDecision;
  const decision = audit?.models?.filter(m => m.role !== "risk-only") || [];
  const baseHurdle = audit?.hurdle ?? null;
  let status = "hold", reason = model.reason || null, target = current, gate = null;
  if (model.status === "proposed" && overlap(model.positions, current) < 0.999) {
    gate = hysteresisHurdle(state, model.positions, current, date, baseHurdle, policy);
    const lower = Math.min(...decision.map(m => m.evidence.lowerGain));
    if (lower >= gate.hurdle) { status = "rebalance"; target = model.positions; reason = null; }
    else reason = `Mantener: la ganancia confirmada USD ${Math.round(lower)} no alcanza el umbral ` +
      `USD ${Math.round(gate.hurdle)} por volver a una cartera abandonada el ${gate.revisits}.`;
  } else if (model.status === "proposed") reason = "La cartera vigente ya es la propuesta.";
  const orders = status === "rebalance" ? rebalanceOrders(snapshot, state, target) : null;
  const next = structuredClone(state);
  next.as_of = date;
  next.inception ??= date;
  if (orders) {
    next.positions = orders.positions.filter(p => p.quantity > 1e-9);
    next.cash = orders.cash;
    const leaving = next.held.find(h => !h.until);
    if (leaving) leaving.until = date;
    next.held.push({ from: date, until: null, positions: target.map(p => ({ symbol: p.symbol, weight: round(p.weight) })) });
  }
  const record = {
    schema: "simulated-fund-review-v1", policy: policy.id, date,
    engine_version: model.model_version, status, reason,
    value: round(value, 2), current: current.map(p => ({ ...p, weight: round(p.weight) })),
    target: target.map(p => ({ symbol: p.symbol, weight: round(p.weight) })),
    proposal: model.status === "proposed" ? model.positions.map(p => ({ symbol: p.symbol, weight: round(p.weight) })) : null,
    engine_status: model.status,
    evidence: decision.map(m => ({ model: m.id, gain: round(m.evidence.gain, 2), lower_gain: round(m.evidence.lowerGain, 2),
      failures: m.failures })),
    risk_only: (audit?.models || []).filter(m => m.role === "risk-only").map(m => ({ model: m.id, failures: m.failures })),
    hurdle: baseHurdle, hysteresis: gate,
    metrics: model.metrics ? { median_return: model.metrics.medianReturn, cvar95: model.metrics.cvar95,
      loss_probability: model.metrics.lossProbability } : null,
    orders: orders?.orders.map(o => ({ ...o, trade_shares: round(o.trade_shares, 4), target_shares: round(o.target_shares, 4) })) ?? [],
    search: policy.search, research_only: true, predictive_validation: "not-established",
  };
  return { state: next, record };
}

const EQUITY = new Set(["us-equity", "international-equity", "global-equity", "direct-equity"]);

/**
 * Passive comparators from the fund's inception, total return (adjusted
 * closes): 60/40 SPY/AGG rebalanced at each month end, SPY and Treasury bills.
 */
export function benchmarkReturns(snapshot, inception, asOf) {
  const series = symbol => {
    const rows = snapshot.assets.find(a => a.symbol === symbol)?.history || [];
    return new Map(rows.filter(r => r.date >= inception && r.date <= asOf && r.adj_close > 0).map(r => [r.date, r.adj_close]));
  };
  const spy = series("SPY"), agg = series("AGG"), bil = series("BIL");
  const dates = [...spy.keys()].filter(d => agg.has(d)).sort();
  if (!dates.length || dates[0] !== inception || dates.at(-1) !== asOf) return null;
  let equity = 0.6, bonds = 0.4;
  for (let i = 1; i < dates.length; i++) {
    equity *= spy.get(dates[i]) / spy.get(dates[i - 1]);
    bonds *= agg.get(dates[i]) / agg.get(dates[i - 1]);
    if (i < dates.length - 1 && dates[i].slice(0, 7) !== dates[i + 1].slice(0, 7)) {
      const total = equity + bonds; equity = 0.6 * total; bonds = 0.4 * total;
    }
  }
  const total = (map) => map.has(inception) && map.has(asOf) ? round(map.get(asOf) / map.get(inception) - 1) : null;
  return { method: "total-return-adjusted-closes", balanced_60_40: round(equity + bonds - 1), spy: total(spy), tbills: total(bil) };
}

/** Public summary for the web page: holdings at the latest reviewed cut. */
export function publicFund(state, reviews, snapshot, policy = FUND_POLICY) {
  const asset = s => snapshot.assets.find(a => a.symbol === s);
  const value = holdingsValue(state, snapshot);
  const holdings = state.positions.map(p => {
    const a = asset(p.symbol), amount = p.quantity * a.price;
    return { symbol: p.symbol, name: a.name || p.symbol, class: economicClass(a),
      shares: round(p.quantity, 4), whole_shares: Math.floor(p.quantity + 1e-9), price: a.price,
      value: round(amount, 2), weight: round(amount / value) };
  }).sort((a, b) => b.weight - a.weight);
  const last = reviews.at(-1) || null;
  return {
    schema_version: 1, policy: policy.id, adopted_on: policy.adoptedOn, as_of: state.as_of,
    inception: state.inception, initial_capital: policy.initialCapital, value: round(value, 2),
    return_since_inception: round(value / policy.initialCapital - 1),
    cash: round(state.cash, 2), cash_weight: round(state.cash / value),
    equity_weight: round(holdings.filter(h => EQUITY.has(h.class)).reduce((s, h) => s + h.weight, 0)),
    holdings,
    last_review: last && { date: last.date, status: last.status, reason: last.reason,
      evidence: last.evidence, risk_only: last.risk_only, hurdle: last.hurdle,
      hysteresis: last.hysteresis, metrics: last.metrics, orders: last.orders },
    benchmarks: state.inception ? benchmarkReturns(snapshot, state.inception, state.as_of) : null,
    rebalances: reviews.filter(r => r.status === "rebalance").map(r => r.date),
    history: reviews.map(r => ({ date: r.date, status: r.status, value: r.value,
      benchmarks: state.inception ? benchmarkReturns(snapshot, state.inception, r.date) : null })),
    mandate: { equity: [policy.rules.minEquity, policy.rules.maxEquity], cvar95: policy.rules.cvarBudget,
      purchase: policy.purchaseTypes, risk_only_models: policy.riskOnlyModels,
      min_benefit: policy.execution.minBenefit, benefit_cost_ratio: policy.execution.benefitCostRatio,
      hysteresis: policy.hysteresis },
    research_only: true, predictive_validation: "not-established",
  };
}

/**
 * Risk control by the engine's price kernel (EWMA variance, the component
 * tested out of sample in 2008-2019): one-year simulated distribution of the
 * target mix. It informs a review flag only; it never creates orders.
 */
export const RISK_BUDGET = { cvar95: 0.30, paths: 2000, seed: 0x5eed2026 };
/** Simulated returns of the mix, sorted and without each asset's mean: the
 * recent drift used by the replay setup cannot hide the loss tail. */
function centeredReturns(market, invested, { paths, seed }, stepsPerYear, maxSteps = null) {
  const x = replayInputs(market.assets, market.price_as_of, { ...REPLAY_PROTOCOL, symbols: invested.map(t => t.symbol) });
  const sample = generatePaths(x, paths, seed, stepsPerYear, { maxSteps });
  const steps = sample.steps, returns = new Array(paths).fill(0);
  let drift = 0;
  for (const t of invested) {
    const i = x.assets.findIndex(a => a.symbol === t.symbol), own = [];
    for (let p = 0; p < paths; p++) {
      const offset = p * (steps + 1);
      own.push(sample.gross[i][offset + steps] / sample.gross[i][offset] - 1);
    }
    const mean = own.reduce((a, b) => a + b, 0) / own.length;
    drift += t.weight * mean;
    own.forEach((r, p) => { returns[p] += t.weight * (r - mean); });
  }
  returns.sort((a, b) => a - b);
  return { returns, drift };
}

const investedIn = target => target.filter(t => t.symbol !== "CASH" && t.weight > 0);

export function engineRisk(market, target, budget = RISK_BUDGET) {
  const { returns } = centeredReturns(market, investedIn(target), budget, 52);
  const tail = returns.slice(0, Math.max(1, Math.floor(returns.length * 0.05)));
  const mean = returns.reduce((s, r) => s + r, 0) / returns.length;
  const cvar = -tail.reduce((s, r) => s + r, 0) / tail.length;
  return { method: "engine EWMA price kernel, one year, zero-mean risk only", paths: budget.paths,
    var95: round(-returns[Math.floor(returns.length * 0.05)]), cvar95: round(cvar),
    volatility: round(Math.sqrt(returns.reduce((s, r) => s + (r - mean) ** 2, 0) / (returns.length - 1))),
    budget: budget.cvar95, within_budget: cvar <= budget.cvar95 };
}

/**
 * Loss that one month in twenty should exceed, holding the mix 21 sessions.
 * Same kernel and zero mean as the yearly figure, widened when the daily
 * returns of the mix follow one another: chained days add up to larger months.
 * The fund does not show it: its registered test was inconclusive
 * (docs/registro-perdida-mensual-v1.md).
 */
export const MONTHLY_LOSS = { sessions: 21, lookback: 500, largestAutocorrelation: 0.5, paths: 10000, seed: RISK_BUDGET.seed };
export function monthlyLoss(market, target, settings = MONTHLY_LOSS) {
  const invested = investedIn(target), { returns, drift } = centeredReturns(market, invested, settings, 252, settings.sessions);
  const prices = invested.map(t => new Map(market.assets.find(a => a.symbol === t.symbol).history
    .filter(r => r.date <= market.price_as_of).map(r => [r.date, r.adj_close])));
  const dates = [...prices[0].keys()].filter(d => prices.every(p => p.get(d) > 0)).slice(-settings.lookback - 1);
  const daily = dates.slice(1).map((d, k) => invested.reduce((sum, t, i) =>
    sum + t.weight * (prices[i].get(d) / prices[i].get(dates[k]) - 1), 0));
  const mean = daily.reduce((a, b) => a + b, 0) / daily.length, x = daily.map(r => r - mean);
  const chained = x.slice(1).reduce((sum, r, k) => sum + r * x[k], 0) / x.reduce((sum, r) => sum + r * r, 0);
  const used = Math.min(settings.largestAutocorrelation, Math.max(0, chained)), factor = Math.sqrt((1 + used) / (1 - used));
  const unadjusted = -returns[Math.floor(returns.length * 0.05)];
  return { method: "engine EWMA price kernel, 21 sessions, zero mean, widened by first-order autocorrelation",
    sessions: settings.sessions, paths: settings.paths, var95: round(factor * unadjusted), unadjusted: round(unadjusted),
    drift: round(drift), autocorrelation: round(chained), factor: round(factor) };
}

/**
 * Risk of the next session, for the registered live test
 * (docs/registro-riesgo-diario-en-vivo.md): what the kernel expects of each
 * part, its average over the last 1000 sessions, and the loss that one day in
 * twenty should exceed with the whole mix. It never creates orders.
 */
export const DAILY_RISK = { average: 1000, tail: 0.05, paths: 10000, seed: RISK_BUDGET.seed };
export function nextSessionRisk(market, target, settings = DAILY_RISK) {
  const invested = investedIn(target), size = values => Math.sqrt(values.reduce((sum, r) => sum + r * r, 0) / values.length);
  const parts = invested.map(({ symbol, weight }) => {
    const prices = market.assets.find(a => a.symbol === symbol).history.filter(r => r.date <= market.price_as_of)
      .slice(-settings.average - 1).map(r => r.adj_close), daily = prices.slice(1).map((p, i) => p / prices[i] - 1);
    if (daily.length < settings.average || !daily.every(Number.isFinite)) throw Error("Falta historia diaria de " + symbol);
    return { symbol, weight: round(weight), expected: round(size(centeredReturns(market, [{ symbol, weight: 1 }], settings, 252, 1).returns), 8),
      average: round(size(daily), 8), average_move: round(daily.reduce((sum, r) => sum + Math.abs(r), 0) / daily.length, 8) };
  });
  const { returns } = centeredReturns(market, invested, settings, 252, 1);
  return { parts, limit: round(-returns[Math.floor(returns.length * settings.tail)], 8) };
}

/** Returns of the first bar after each sealed cut, noted once ten later
 * sessions exist: the source discounts some distributions days after they go
 * ex. The date of that bar is kept because a missing close could make it a
 * later session: the scorer accepts only the next exchange session. */
export function outcomesAfter(records, market, settle = SETTLE, recent = 30) {
  const known = new Set(records.flatMap(r => r.outcomes.map(o => o.cut + "|" + o.session)));
  return records.filter(r => r.forecast).slice(-recent).flatMap(({ cut, forecast }) => {
    const bars = forecast.parts.map(p => {
      const history = market.assets.find(a => a.symbol === p.symbol)?.history.filter(r => r.date <= market.price_as_of) || [],
        i = history.findIndex(r => r.date === cut);
      return { symbol: p.symbol, before: history[i], after: i < 0 || history.length < i + 2 + settle ? undefined : history[i + 1] };
    }), session = bars[0].after?.date;
    if (!session || known.has(cut + "|" + session) || !bars.every(b => b.after?.date === session && b.before.adj_close > 0 && b.after.adj_close > 0)) return [];
    return [{ cut, session, returns: Object.fromEntries(bars.map(b => [b.symbol, round(b.after.adj_close / b.before.adj_close - 1, 8)])) }];
  });
}

const V2_DIR = "data/fund/fondo-v2", V1_DIR = "data/fund/fondo-v1", V3_DIR = "data/fund/fondo-v3", DAILY_DIR = "data/fund/daily-risk";

/** Daily market returns: French Mkt-RF + RF, then VTI adjusted closes after its last day. */
export function marketReturns(market, folder = "data/history/factors/ff5-daily") {
  const rows = [];
  for (const file of readdirSync(folder).filter(f => f.endsWith(".csv.gz")).sort()) {
    const lines = gunzipSync(readFileSync(`${folder}/${file}`)).toString("utf8").trim().split("\n");
    const head = lines[0].split(","), m = head.indexOf("Mkt-RF"), f = head.indexOf("RF");
    for (const line of lines.slice(1)) {
      const c = line.split(",");
      rows.push({ date: c[0], r: (Number(c[m]) + Number(c[f])) / 100 });
    }
  }
  const last = rows.at(-1)?.date || "";
  const vti = market.assets.find(a => a.symbol === "VTI")?.history || [];
  for (let i = 1; i < vti.length; i++)
    if (vti[i].date > last && vti[i].date <= market.price_as_of && vti[i - 1].adj_close > 0)
      rows.push({ date: vti[i].date, r: vti[i].adj_close / vti[i - 1].adj_close - 1 });
  return rows;
}

/** fondo-v3 mix for a cut; falls back to the static mix when volatility is unavailable. */
export function v3Mix(returns, cut, policy = FUND_V3) {
  const v = volatilityForCut(returns, cut, policy.timing.lambda);
  const equity = v ? timedEquityShare(v.sigma, v.sigmaBar, policy.timing) : policy.timing.base;
  return { mix: { equity, usShare: policy.mix.usShare, cash: policy.mix.cash }, volatility: v };
}

const readDaily = () => existsSync(DAILY_DIR) ? readdirSync(DAILY_DIR).filter(f => f.endsWith(".json")).sort()
  .map(f => JSON.parse(readFileSync(`${DAILY_DIR}/${f}`, "utf8"))) : [];

/** Writes the record of a cut once. After the next open only outcomes are kept. */
function sealDailyRisk(market, marketBytes, issuedAt = new Date().toISOString()) {
  const path = `${DAILY_DIR}/${market.price_as_of}.json`;
  if (existsSync(path)) return;
  const inTime = withinPostCloseWindow(market.price_as_of, issuedAt);
  if (!inTime && issuedAt.slice(0, 10) <= market.price_as_of) return; // the session may still be open
  const record = { schema: "fund-daily-risk-v1", cut: market.price_as_of, issued_at: issuedAt, policy: FUND_V2.id,
    price_kernel_version: PRICE_KERNEL_VERSION, market_sha256: sha(marketBytes),
    forecast: inTime ? nextSessionRisk(market, mixWeights(FUND_V2.mix)) : null, outcomes: outcomesAfter(readDaily(), market) };
  if (!inTime) record.reason = "El cierre se capturó después de la apertura siguiente.";
  mkdirSync(DAILY_DIR, { recursive: true });
  writeFileSync(path, JSON.stringify(record, null, 1) + "\n", { flag: "wx" });
}

function readReviews(dir) {
  return existsSync(dir + "/reviews") ? readdirSync(dir + "/reviews").filter(f => f.endsWith(".json")).sort()
    .map(f => JSON.parse(readFileSync(`${dir}/reviews/${f}`, "utf8"))) : [];
}

export function emptyStrategicState(policy = FUND_V2) {
  return { schema: "simulated-fund-state-v2", policy: policy.id, inception: null, as_of: null,
    cash: policy.initialCapital, positions: [], peak: null };
}

/**
 * State of a strategic fund at its last review and its value at each one,
 * replayed from the recorded trades on the adjusted closes of `market`.
 * The source discounts some distributions days after they go ex; carried from
 * one cut to the next, the fund lost them for good (0.7 % by 21-dic-2026).
 */
export function replayFund(reviews, market, policy = FUND_V2) {
  const bar = (symbol, date) => {
    const row = market.assets.find(a => a.symbol === symbol)?.history.find(r => r.date === date);
    if (!(row?.close > 0 && row.adj_close > 0)) throw Error(`Falta el cierre de ${symbol} del ${date}`);
    return row;
  };
  let cash = policy.initialCapital, lots = [], peak = null;
  const values = {}, worth = (lot, date) => lot.amount * bar(lot.symbol, date).adj_close / bar(lot.symbol, lot.since).adj_close;
  for (const { date, status, target } of reviews) {
    const value = values[date] = cash + lots.reduce((sum, lot) => sum + worth(lot, date), 0);
    peak = Math.max(peak ?? 0, value);
    if (status !== "rebalance") continue;
    lots = target.filter(t => t.symbol !== "CASH" && t.weight > 0).map(t => ({ symbol: t.symbol, since: date, amount: t.weight * value }));
    cash = value - lots.reduce((sum, lot) => sum + lot.amount, 0);
  }
  const last = reviews.at(-1).date;
  return { values, state: { ...emptyStrategicState(policy), inception: reviews[0].date, as_of: last, cash, peak,
    positions: lots.map(lot => ({ symbol: lot.symbol, quantity: worth(lot, last) / bar(lot.symbol, last).close })) } };
}

/** Stored state of a fund with every distribution known today. */
export function currentState(dir, market, policy) {
  const path = dir + "/state.json", stored = existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : emptyStrategicState(policy);
  if (!stored.as_of) return stored;
  try {
    const { state } = replayFund(readReviews(dir), market, policy);
    if (state.as_of === stored.as_of) return state;
    throw Error(`las revisiones acaban el ${state.as_of}`);
  } catch (error) { console.error(`${policy.id} sin recalcular: ${error.message}`); return stored; }
}

/** Public summary of fondo-v2 for the web page, with fondo-v1 archived. */
export function publicStrategicFund(state, reviews, snapshot, archived = null, policy = FUND_V2) {
  let values = {};
  try { values = replayFund(reviews, snapshot, policy).values; } catch { /* the recorded values stay */ }
  const asset = s => snapshot.assets.find(a => a.symbol === s);
  const value = holdingsValue(state, snapshot),
    target = reviews.at(-1)?.target ?? mixWeights(policy.mix, policy);
  const holdings = state.positions.map(p => {
    const a = asset(p.symbol), amount = p.quantity * a.price;
    return { symbol: p.symbol, name: a.name || p.symbol, class: economicClass(a),
      shares: round(p.quantity, 4), whole_shares: Math.floor(p.quantity + 1e-9), price: a.price,
      value: round(amount, 2), weight: round(amount / value),
      target_weight: round(target.find(t => t.symbol === p.symbol)?.weight || 0) };
  }).sort((a, b) => b.weight - a.weight);
  const last = reviews.at(-1) || null;
  const prices = Object.fromEntries(Object.values(policy.instruments).map(s => [s, asset(s)?.price ?? null]));
  const names = Object.fromEntries(Object.values(policy.instruments).map(s => [s, asset(s)?.name ?? s]));
  return {
    schema_version: 2, policy: policy.id, adopted_on: policy.adoptedOn, as_of: state.as_of,
    inception: state.inception, initial_capital: policy.initialCapital, value: round(value, 2),
    return_since_inception: round(value / policy.initialCapital - 1),
    drawdown: state.peak ? round(value / state.peak - 1) : 0,
    review_flag: state.peak && value / state.peak - 1 < policy.worstHistoricalDrawdown
      ? "Caída mayor que la peor histórica de la mezcla: la regla sigue, sin ventas discrecionales; revisar el mandato." : null,
    cash: round(state.cash, 2), cash_weight: round(state.cash / value),
    equity_weight: round(holdings.filter(h => EQUITY.has(h.class)).reduce((s, h) => s + h.weight, 0)),
    holdings, target: target.map(t => ({ ...t, weight: round(t.weight) })),
    mix: policy.mix, equity_target: reviews.at(-1)?.equity_target ?? policy.mix.equity,
    volatility: reviews.at(-1)?.volatility ?? null, instruments: policy.instruments, threshold: policy.threshold, prices, names,
    last_review: last && { date: last.date, status: last.status, reason: last.reason,
      drift: last.drift, orders: last.orders },
    benchmarks: state.inception ? benchmarkReturns(snapshot, state.inception, state.as_of) : null,
    rebalances: reviews.filter(r => r.status === "rebalance").map(r => r.date),
    history: reviews.map(r => ({ date: r.date, status: r.status, value: values[r.date] ? round(values[r.date], 2) : r.value })),
    evidence: {
      moves_money: ["mandate weights", "broad market diversification", "drift rebalancing"],
      supported_not_yet_used: ["bond carry anchor (docs/registro-anclas-valoracion.md)"],
      disabled: ["equity valuation tilts (not supported)", "bond duration timing", "risk timing", "stock selection"],
    },
    archived, research_only: true,
  };
}

function writePublic(snapshot) {
  const state = currentState(V2_DIR, snapshot, FUND_V2);
  const v1 = existsSync(V1_DIR + "/state.json") ? JSON.parse(readFileSync(V1_DIR + "/state.json", "utf8")) : null;
  const archived = v1 && [{ policy: v1.policy, from: v1.inception, until: "2026-11-14",
    reason: "Reemplazado: sus apuestas regionales se basaban en un ancla de acciones no respaldada.",
    reviews: readReviews(V1_DIR).length }];
  const fund = publicStrategicFund(state, readReviews(V2_DIR), snapshot, archived);
  try { fund.risk = engineRisk(snapshot, fund.target); }
  catch (error) { fund.risk = { error: "Control de riesgo no disponible: " + error.message }; }
  if (fund.risk.within_budget === false)
    fund.review_flag = (fund.review_flag ? fund.review_flag + " " : "") +
      `El riesgo simulado (CVaR 95 % ${(fund.risk.cvar95 * 100).toFixed(1)} %) supera el presupuesto de ${(fund.risk.budget * 100).toFixed(0)} %: revisar el mandato; no genera operaciones.`;
  if (existsSync(V3_DIR + "/state.json")) {
    const shadow = publicStrategicFund(currentState(V3_DIR, snapshot, FUND_V3), readReviews(V3_DIR), snapshot, null, FUND_V3);
    const { archived: _a, evidence: _e, prices: _p, names: _n, ...rest } = shadow;
    fund.shadow = { ...rest, role: "shadow", registration: "docs/fondo-v3-registro.json",
      promotion_rule: "only by a new registration after at least 12 monthly targets" };
  }
  // Progress of the live risk test: sealed forecasts, never a result.
  fund.live_test = { registration: "docs/registro-riesgo-diario-en-vivo.md", looks: [63, 126, 252],
    sealed: readDaily().filter(r => r.forecast).length };
  writeFileSync("dist/data/fund.json", JSON.stringify(fund, null, 1) + "\n");
}

/** One fondo-v2 review on a market snapshot; returns the next state and its record. */
export function reviewV2(market, previous, policy = FUND_V2, mix = null) {
  let state;
  try { state = rollForward(previous, market); }
  catch (error) { state = structuredClone(previous); state.rollError = error.message; }
  const prices = Object.fromEntries(market.assets.map(a => [a.symbol, a.price]));
  const result = state.rollError
    ? { date: market.price_as_of, policy: policy.id, target: mixWeights(mix || policy.mix, policy), status: "hold",
        reason: "Sin operar: " + state.rollError, drift: null, orders: [] }
    : reviewStrategic({ asOf: market.price_as_of, generatedOn: (market.generated_at || "").slice(0, 10), prices, mix }, state, policy);
  const next = structuredClone(state);
  delete next.rollError;
  if (result.status === "rebalance") { next.positions = result.next.positions; next.cash = result.next.cash; }
  next.as_of = market.price_as_of;
  next.inception ??= market.price_as_of;
  const value = state.rollError ? null : holdingsValue(next, market);
  if (value !== null) next.peak = Math.max(next.peak || 0, value);
  const { next: _drop, current, ...rest } = result;
  const record = { schema: "simulated-fund-review-v2", ...rest,
    value: value === null ? null : round(value, 2),
    current: current?.map(p => ({ ...p, weight: round(p.weight) })) ?? null,
    drift: result.drift === null ? null : round(result.drift),
    orders: result.orders.map(o => ({ ...o, trade_shares: round(o.trade_shares, 4), target_shares: round(o.target_shares, 4) })),
    engine_tilts: "disabled", research_only: true };
  return { state: next, record };
}

function reviewShadow(market, marketBytes) {
  const statePath = V3_DIR + "/state.json", previous = currentState(V3_DIR, market, FUND_V3);
  if (previous.as_of && previous.as_of >= market.price_as_of) return;
  const { mix, volatility } = v3Mix(marketReturns(market), market.price_as_of);
  const { state, record } = reviewV2(market, previous, FUND_V3, mix);
  record.equity_target = round(mix.equity);
  record.volatility = volatility && { month_end: volatility.monthEnd, sigma: round(volatility.sigma),
    sigma_bar: round(volatility.sigmaBar), month_ends: volatility.monthEnds };
  record.market_sha256 = sha(marketBytes);
  mkdirSync(V3_DIR + "/reviews", { recursive: true });
  writeFileSync(`${V3_DIR}/reviews/${record.date}.json`, JSON.stringify(record, null, 1) + "\n");
  writeFileSync(statePath, JSON.stringify(state, null, 1) + "\n");
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const marketBytes = readFileSync("dist/data/market.json"), market = JSON.parse(marketBytes);
  if (!process.argv.includes("--publish-only")) {
    reviewShadow(market, marketBytes);
    // The live risk record never stops the review of the fund.
    try { sealDailyRisk(market, marketBytes); }
    catch (error) { console.error("Riesgo diario sin sellar: " + error.message); }
  }
  const statePath = V2_DIR + "/state.json", previous = currentState(V2_DIR, market, FUND_V2);
  if (process.argv.includes("--publish-only") || (previous.as_of && previous.as_of >= market.price_as_of)) {
    if (previous.as_of === market.price_as_of) writePublic(market);
    console.log(JSON.stringify({ skipped: true, reason: "cut already reviewed", as_of: previous.as_of }));
    process.exit(0);
  }
  const { state, record } = reviewV2(market, previous);
  record.market_sha256 = sha(marketBytes);
  mkdirSync(V2_DIR + "/reviews", { recursive: true });
  writeFileSync(`${V2_DIR}/reviews/${record.date}.json`, JSON.stringify(record, null, 1) + "\n");
  writeFileSync(statePath, JSON.stringify(state, null, 1) + "\n");
  writePublic(market);
  console.log(JSON.stringify({ date: record.date, status: record.status, reason: record.reason, drift: record.drift }));
}
