/** Risk forecasts of the deployed price kernel, 1928-2018, for the registered test of the fund's risk figures.
 *
 * Monthly cuts replay the price kernel exactly as price_risk_replay.mjs does.
 * Yearly cuts call engineRisk, the function behind the figure the fund shows.
 * Nothing is scored here beyond recording what happened after each cut.
 */
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { createHash } from "node:crypto";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { Worker, isMainThread, parentPort, workerData } from "node:worker_threads";
import { PRICE_KERNEL_VERSION } from "../dist/assets/js/path-model.mjs?v=0.35.0";
import { REPLAY_PROTOCOL, runPriceRiskReplay } from "./price_risk_replay.mjs";
import { RISK_BUDGET, engineRisk } from "./fund_review.mjs";

const LABELS = { SPY: ["market", "Índice amplio"], IEF: ["treasury", "Treasuries intermedios"] };
const sha = bytes => createHash("sha256").update(bytes).digest("hex");

/** Total-return indices from daily percent returns, on the days every symbol has one. */
export function marketFrom(rows, symbols) {
  const usable = rows.filter(r => symbols.every(s => Number.isFinite(r[LABELS[s][0]])));
  return { price_as_of: usable.at(-1).date, assets: symbols.map(symbol => {
    let level = 100;
    return { symbol, type: "etf", sector: LABELS[symbol][1], history: usable.map(r => {
      level *= 1 + r[LABELS[symbol][0]] / 100;
      return { date: r.date, close: level, adj_close: level };
    }) };
  }) };
}

/** The kernel reads 500 returns: older rows only cost time. */
export function between(market, first, last, before = 600, after = 30) {
  const dates = market.assets[0].history.map(r => r.date), start = dates.findIndex(d => d >= first),
    end = dates.findLastIndex(d => d <= last), cut = h => h.slice(Math.max(0, start - before), end + 1 + after);
  return { price_as_of: dates[Math.min(dates.length - 1, end + after)],
    assets: market.assets.map(a => ({ ...a, history: cut(a.history) })) };
}

export function monthly(market, target, window, engine) {
  const symbols = market.assets.map(a => a.symbol), single = Object.keys(target.weights).length === 1,
    name = single ? symbols[0] : "PORTFOLIO:" + target.id,
    protocol = { ...REPLAY_PROTOCOL, paths: engine.paths, models: engine.models, symbols, baskets: single ? {} : { [target.id]: target.weights } };
  return runPriceRiskReplay(between(market, window.first, window.last), { protocol, cutWindow: window }).records
    .filter(r => r.target === name).map(r => ({ kind: "monthly", target: target.id, model: r.model, horizon: r.horizon, cut: r.cut,
      origin_date: r.origin_date, maturity_date: r.maturity_date, realized: r.realized, mean: r.realized - r.mean_error,
      q05: r.q05, crps: r.crps, qlike: r.qlike, es: r.es_loss_signed, es_residual: r.es_residual }));
}

export function yearly(market, target, window, engine) {
  const dates = market.assets[0].history.map(r => r.date), last = new Map();
  dates.forEach((d, i) => { if (d.slice(5, 7) === "12") last.set(d.slice(0, 4), i); });
  const weights = Object.entries(target.weights).map(([symbol, weight]) => ({ symbol, weight }));
  return [...last.values()].filter(i => dates[i] >= window.first && dates[i] <= window.last && i + engine.year_sessions < dates.length).map(i => {
    const known = { price_as_of: dates[i], assets: market.assets.map(a => ({ ...a, history: a.history.slice(Math.max(0, i - 600), i + 1) })) },
      risk = engineRisk(known, weights, { ...RISK_BUDGET, paths: engine.paths }),
      realized = weights.reduce((total, w) => {
        const h = market.assets.find(a => a.symbol === w.symbol)?.history;
        return h ? total + w.weight * (h[i + engine.year_sessions].adj_close / h[i].adj_close - 1) : total;
      }, 0);
    return { kind: "yearly", target: target.id, cut: dates[i], maturity_date: dates[i + engine.year_sessions], realized,
      var95: risk.var95, cvar95: risk.cvar95, volatility: risk.volatility };
  });
}

export function readReturns(bytes) {
  const [head, ...lines] = gunzipSync(bytes).toString("utf8").trim().split("\n"), names = head.split(",");
  return lines.map(line => Object.fromEntries(line.split(",").map((v, i) => [names[i], i ? (v === "" ? NaN : Number(v)) : v])));
}

/** Windows of a few years, so that threads can share the work. */
export function tasks(design, years = 4) {
  const out = [];
  for (const target of design.targets) {
    const { first_cut: first, last_cut: last } = target.monthly;
    for (let y = Number(first.slice(0, 4)); y <= Number(last.slice(0, 4)); y += years)
      out.push({ run: "monthly", target, window: { first: first > `${y}-01-01` ? first : `${y}-01-01`,
        last: last < `${y + years - 1}-12-31` ? last : `${y + years - 1}-12-31` } });
    out.push({ run: "yearly", target, window: { first: target.yearly.first_cut, last: target.yearly.last_cut } });
  }
  return out;
}

/** Runs a module of this kind once per job, four jobs at a time, and joins the records. */
export async function inThreads(module, jobs) {
  const queue = [...jobs], records = [];
  await Promise.all(Array.from({ length: 4 }, async () => {
    while (queue.length) {
      const job = queue.shift();
      records.push(...await new Promise((done, fail) => new Worker(module, { workerData: { module, ...job } }).on("message", done).on("error", fail)));
    }
  }));
  return records;
}

export const execute = ({ run, target, window }, rows, engine) => (run === "monthly" ? monthly : yearly)(
  marketFrom(rows, Object.keys(target.weights).filter(s => s !== "CASH")), target, window, engine);

async function main(output = "out/fund-risk-holdout.json", registration = "docs/estudio-riesgo-fondo-1928-2018-v1.json") {
  const design = JSON.parse(readFileSync(registration, "utf8")), engine = design.engine, bytes = readFileSync(design.data.path);
  if (sha(bytes) !== design.data.sha256) throw Error("The returns differ from the registered file");
  if (engine.price_kernel_version !== PRICE_KERNEL_VERSION || engine.protocol_id !== REPLAY_PROTOCOL.id ||
    engine.lookback !== REPLAY_PROTOCOL.lookback || engine.monthly_seed !== REPLAY_PROTOCOL.seed || engine.yearly_seed !== RISK_BUDGET.seed)
    throw Error("The deployed kernel differs from the registration");
  const records = await inThreads(fileURLToPath(import.meta.url), tasks(design).map(task => ({ task, engine, path: design.data.path })));
  const key = r => [r.kind, r.target, r.model, String(r.horizon).padStart(3, "0"), r.cut].join("|");
  records.sort((a, b) => key(a) < key(b) ? -1 : 1);
  mkdirSync(dirname(output), { recursive: true });
  writeFileSync(output, JSON.stringify({ design_sha256: sha(readFileSync(registration)), returns_sha256: sha(bytes), records }) + "\n");
  console.log(JSON.stringify({ records: records.length, yearly: records.filter(r => r.kind === "yearly").length }));
}

if (!isMainThread && workerData?.module === fileURLToPath(import.meta.url))
  parentPort.postMessage(execute(workerData.task, readReturns(readFileSync(workerData.path)), workerData.engine));
else if (isMainThread && process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) await main(...process.argv.slice(2));
