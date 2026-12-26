/** Frozen-input audit of the fondo-v3 shadow reviews: code and data, apart. Research only.
 *
 * A review stores its market's SHA-256, but its volatility also reads the Kenneth French daily
 * archive (data/history/factors/ff5-daily) as the repository held it, and that archive is revised
 * and extended. For every review this audit recomputes the volatility, equity share and target
 * with today's code twice: with the review's own market and archive, both recovered from Git, which
 * isolates the code; and with the same market but today's archive, which isolates the data. It
 * also compares, day by day, the market returns that changed source between the two archives.
 * Nothing is reviewed, sealed or changed.
 *
 *   node scripts/fund_shadow_reproduction_audit.mjs <output.json>
 */
import { readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { v3Mix, marketReturns } from "./fund_review.mjs";
import { FUND_V3, mixWeights } from "../dist/assets/js/strategic-fund.mjs";
import { addingCommit, versionWithHash, folderAt } from "./sealed_inputs.mjs";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
const DIR = "data/fund/fondo-v3/reviews", FACTORS = "data/history/factors/ff5-daily";
const round = (value, digits = 6) => Math.round(value * 10 ** digits) / 10 ** digits;

function rule(market, factors) {
  const { mix, volatility } = v3Mix(marketReturns(market, factors), market.price_as_of);
  return { mix, volatility, summary: { month_end: volatility?.monthEnd ?? null, sigma: volatility ? round(volatility.sigma) : null,
    sigma_bar: volatility ? round(volatility.sigmaBar) : null, equity: round(mix.equity) } };
}


function main(output) {
  const today = resolve(ROOT, FACTORS), rows = [];
  let switched = null;
  for (const name of readdirSync(resolve(ROOT, DIR)).filter(f => /^\d{4}-\d{2}-\d{2}\.json$/.test(f)).sort()) {
    const file = `${DIR}/${name}`, review = JSON.parse(readFileSync(resolve(ROOT, file), "utf8")), commit = addingCommit(file);
    const market = JSON.parse(versionWithHash("dist/data/market.json", review.market_sha256, commit, review.date));
    const own = folderAt(commit, FACTORS);
    let mine, ownLast;
    try {
      mine = rule(market, own.path);
      ownLast = marketReturns({ ...market, assets: [] }, own.path).at(-1)?.date ?? null;
    } finally { rmSync(own.root, { recursive: true, force: true }); }
    const now = rule(market, today), todayLast = marketReturns({ ...market, assets: [] }, today).at(-1)?.date ?? null;
    const weights = Object.fromEntries(mixWeights(mine.mix, FUND_V3).map(p => [p.symbol, p.weight]));
    const sealed = { month_end: review.volatility?.month_end ?? null, sigma: review.volatility?.sigma ?? null,
      sigma_bar: review.volatility?.sigma_bar ?? null, equity: review.equity_target };
    rows.push({ date: review.date, review_commit: commit, own_archive_last_day: ownLast, todays_archive_last_day: todayLast, sealed,
      own_archive: mine.summary, todays_archive: now.summary,
      code_reproduces: JSON.stringify(mine.summary) === JSON.stringify(sealed)
        && review.target.length === Object.keys(weights).length && review.target.every(p => weights[p.symbol] === p.weight),
      data_changes_target: now.summary.equity !== sealed.equity });
    if (!switched && ownLast && todayLast && ownLast < todayLast) switched = { market, from: ownLast, to: todayLast };
  }
  // Days whose return came from VTI under the review's archive and from the archive today.
  let comparison = null;
  if (switched) {
    const french = new Map(marketReturns({ ...switched.market, assets: [] }, today).map(r => [r.date, r.r]));
    const vti = switched.market.assets.find(a => a.symbol === "VTI").history, gaps = [];
    for (let i = 1; i < vti.length; i++) {
      const d = vti[i].date;
      if (d > switched.from && d <= switched.to && french.has(d) && vti[i - 1].adj_close > 0)
        gaps.push({ date: d, vti: vti[i].adj_close / vti[i - 1].adj_close - 1, archive: french.get(d) });
    }
    const abs = gaps.map(g => Math.abs(g.vti - g.archive)), squares = key => gaps.reduce((s, g) => s + g[key] ** 2, 0);
    comparison = { from_exclusive: switched.from, to: switched.to, days: gaps.length,
      mean_abs_difference: round(abs.reduce((a, b) => a + b, 0) / abs.length), max_abs_difference: round(Math.max(...abs)),
      days_over_0_001: abs.filter(x => x > 0.001).length, sum_squares_vti: round(squares("vti")), sum_squares_archive: round(squares("archive")) };
  }
  const byMonthEnd = {};
  for (const r of rows) {
    const m = (byMonthEnd[r.sealed.month_end] ||= { reviews: 0, first: r.date, last: r.date, sealed_equity: [], todays_archive_equity: [] });
    m.reviews++; m.last = r.date;
    if (!m.sealed_equity.includes(r.sealed.equity)) m.sealed_equity.push(r.sealed.equity);
    if (!m.todays_archive_equity.includes(r.todays_archive.equity)) m.todays_archive_equity.push(r.todays_archive.equity);
  }
  const report = { schema: "fund-shadow-reproduction-audit-v1", research_only: true, frozen_inputs: true, policy: FUND_V3.id,
    registration: "docs/fondo-v3-registro.json",
    question: "Does today's code give every fondo-v3 review again from its own inputs, and how much do revisions of the factor archive move its target?",
    code_commit: execFileSync("git", ["rev-parse", "HEAD"], { cwd: ROOT }).toString().trim(), node: process.version,
    reviews: rows.length, first_date: rows[0]?.date, last_date: rows.at(-1)?.date,
    code_reproduces: rows.filter(r => r.code_reproduces).length, data_changes_target: rows.filter(r => r.data_changes_target).length,
    by_month_end: byMonthEnd, source_switch: comparison, rows,
    limits: "Sealed reviews are never redone: the shadow keeps the targets it published. The archive's sensitivity is part of the registered procedure, which uses the archive until its last day and VTI after it. Nothing here says whether either target is better." };
  writeFileSync(output, JSON.stringify(report, null, 1) + "\n");
  console.log(JSON.stringify({ reviews: rows.length, code_reproduces: report.code_reproduces, data_changes_target: report.data_changes_target,
    by_month_end: byMonthEnd, source_switch: comparison }));
}

if (process.argv[1] && resolve(process.argv[1]) === HERE) {
  if (process.argv.length !== 3) throw Error("usage: node scripts/fund_shadow_reproduction_audit.mjs <output.json>");
  main(process.argv[2]);
}
