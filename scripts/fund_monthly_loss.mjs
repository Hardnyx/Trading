/** Monthly losses announced by the fund's own function, for the registered test in markets it never saw. */
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { createHash } from "node:crypto";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { isMainThread, parentPort, workerData } from "node:worker_threads";
import { PRICE_KERNEL_VERSION } from "../dist/assets/js/path-model.mjs?v=0.35.0";
import { MONTHLY_LOSS, monthlyLoss } from "./fund_review.mjs";
import { inThreads, readReturns } from "./fund_risk_holdout.mjs";

const HERE = fileURLToPath(import.meta.url), sha = bytes => createHash("sha256").update(bytes).digest("hex");

/** Price indices of the parts of a target, on the days all of them have a return. */
export function priceMarket(rows, parts) {
  const usable = rows.filter(r => parts.every(p => Number.isFinite(r[p.series])));
  return { dates: usable.map(r => r.date), assets: parts.map(p => {
    let level = 100;
    return { symbol: p.symbol, type: "etf", sector: p.sector, history: usable.map(r => {
      level *= 1 + r[p.series] / 100;
      return { date: r.date, close: level, adj_close: level };
    }) };
  }) };
}

export function monthlyRecords(rows, target, { first, last }, { settings }) {
  const { dates, assets } = priceMarket(rows, target.parts), ends = new Map(), { sessions } = settings;
  dates.forEach((d, i) => ends.set(d.slice(0, 7), i));
  return [...ends.values()].filter(i => dates[i] >= first && dates[i] <= last && i + sessions < dates.length).map(i => {
    const known = { price_as_of: dates[i], assets: assets.map(a => ({ ...a, history: a.history.slice(Math.max(0, i - 600), i + 1) })) },
      loss = monthlyLoss(known, target.parts, settings);
    return { target: target.id, cut: dates[i], origin_date: dates[i], maturity_date: dates[i + sessions],
      realized: target.parts.reduce((sum, p, k) => sum + p.weight * (assets[k].history[i + sessions].adj_close / assets[k].history[i].adj_close - 1), 0),
      var95: loss.var95, unadjusted: loss.unadjusted, drift: loss.drift, autocorrelation: loss.autocorrelation, factor: loss.factor };
  });
}

export function windows(period, years = 5) {
  const out = [];
  for (let y = Number(period.first_cut.slice(0, 4)); y <= Number(period.last_cut.slice(0, 4)); y += years)
    out.push({ first: period.first_cut > `${y}-01-01` ? period.first_cut : `${y}-01-01`,
      last: period.last_cut < `${y + years - 1}-12-31` ? period.last_cut : `${y + years - 1}-12-31` });
  return out;
}

async function main(output = "out/fund-monthly-loss.json", registration = "docs/estudio-perdida-mensual-v1.json") {
  const design = JSON.parse(readFileSync(registration, "utf8")), engine = design.engine, bytes = readFileSync(design.data.path);
  if (sha(bytes) !== design.data.sha256) throw Error("The returns differ from the registered file");
  if (engine.price_kernel_version !== PRICE_KERNEL_VERSION || JSON.stringify(engine.settings) !== JSON.stringify(MONTHLY_LOSS))
    throw Error("The deployed function differs from the registration");
  const records = await inThreads(HERE, design.targets.flatMap(target => windows(design.period).map(window => ({ target, window, engine, path: design.data.path }))));
  const key = r => r.target + "|" + r.cut;
  records.sort((a, b) => key(a) < key(b) ? -1 : 1);
  mkdirSync(dirname(output), { recursive: true });
  writeFileSync(output, JSON.stringify({ design_sha256: sha(readFileSync(registration)), returns_sha256: sha(bytes), records }) + "\n");
  console.log(JSON.stringify({ records: records.length }));
}

if (!isMainThread && workerData?.module === HERE)
  parentPort.postMessage(monthlyRecords(readReturns(readFileSync(workerData.path)), workerData.target, workerData.window, workerData.engine));
else if (isMainThread && process.argv[1] && resolve(process.argv[1]) === HERE) await main(...process.argv.slice(2));
