/** Frozen-input audit of the fondo-v2 and fondo-v3 accounts: every review recomputed. Research only.
 *
 * The review script writes each review from the fund's folder (its earlier reviews and stored state),
 * the published market and, for fondo-v3, the factor archive. This audit rebuilds those inputs as
 * they stood just before each review was recorded: the fund folder in the parent of the commit that
 * added the review, the market by the review's SHA-256 and the archive of that commit. It runs
 * today's review code on them and lists the fields that differ. Nothing is reviewed, sealed or changed.
 *
 *   node scripts/fund_account_reproduction_audit.mjs <output.json>
 */
import { readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { currentState, reviewV2, v3Mix, marketReturns } from "./fund_review.mjs";
import { FUND_V2, FUND_V3 } from "../dist/assets/js/strategic-fund.mjs";
import { addingCommit, versionWithHash, folderAt } from "./sealed_inputs.mjs";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
export const FUNDS = [{ dir: "data/fund/fondo-v2", policy: FUND_V2 }, { dir: "data/fund/fondo-v3", policy: FUND_V3 }];
const FACTORS = "data/history/factors/ff5-daily";
const round = (value, digits = 6) => Math.round(value * 10 ** digits) / 10 ** digits;
const sha = bytes => createHash("sha256").update(bytes).digest("hex");

export const reviewNames = dir =>
  readdirSync(resolve(ROOT, dir, "reviews")).filter(f => /^\d{4}-\d{2}-\d{2}\.json$/.test(f)).sort();

/** Review `name` of a fund, recomputed by today's code from the inputs it was written from. */
export function recomputeReview({ dir, policy }, name, markets = new Map()) {
  const file = `${dir}/reviews/${name}`, sealed = JSON.parse(readFileSync(resolve(ROOT, file), "utf8"));
  const commit = addingCommit(file);
  if (!markets.has(sealed.market_sha256))
    markets.set(sealed.market_sha256, versionWithHash("dist/data/market.json", sealed.market_sha256, commit, sealed.date));
  const bytes = markets.get(sealed.market_sha256), market = JSON.parse(bytes);
  const fund = folderAt(`${commit}^`, dir);
  let record;
  try {
    const previous = currentState(fund.path, market, policy);
    let mix = null, volatility = null;
    if (policy.id === FUND_V3.id) {
      const factors = folderAt(commit, FACTORS);
      try { ({ mix, volatility } = v3Mix(marketReturns(market, factors.path), market.price_as_of)); }
      finally { rmSync(factors.root, { recursive: true, force: true }); }
    }
    ({ record } = reviewV2(market, previous, policy, mix));
    if (mix) {
      record.equity_target = round(mix.equity);
      record.volatility = volatility && { month_end: volatility.monthEnd, sigma: round(volatility.sigma),
        sigma_bar: round(volatility.sigmaBar), month_ends: volatility.monthEnds };
    }
    record.market_sha256 = sha(bytes);
  } finally { rmSync(fund.root, { recursive: true, force: true }); }
  return { sealed, record, commit };
}

// One unit of the place each stored number is rounded to; unrounded numbers must agree to 1e-9.
function tolerance(path, sealed) {
  const key = path.split(".").at(-1);
  if (key === "value") return 0.01 + 1e-9;
  if (key === "trade_shares" || key === "target_shares") return 1e-4 + 1e-12;
  if (["drift", "equity_target", "sigma", "sigma_bar"].includes(key) || path.startsWith("current[")) return 1e-6 + 1e-12;
  return 1e-9 * Math.max(1, Math.abs(sealed));
}

/** Paths where today's record differs from the sealed one beyond the rounding of the stored figure. */
export function differences(today, sealed, path = "") {
  if (typeof sealed === "number" && typeof today === "number")
    return Math.abs(today - sealed) <= tolerance(path, sealed) ? [] : [{ path, today, sealed }];
  if (Array.isArray(sealed) && Array.isArray(today) && sealed.length === today.length)
    return sealed.flatMap((value, i) => differences(today[i], value, `${path}[${i}]`));
  if (sealed && today && typeof sealed === "object" && typeof today === "object" && !Array.isArray(sealed) && !Array.isArray(today)) {
    const keys = [...new Set([...Object.keys(sealed), ...Object.keys(today)])].sort();
    return keys.flatMap(key => differences(today[key], sealed[key], path ? `${path}.${key}` : key));
  }
  return JSON.stringify(today) === JSON.stringify(sealed) ? [] : [{ path, today, sealed }];
}

function main(output) {
  const markets = new Map(), funds = {};
  for (const fund of FUNDS) {
    const rows = reviewNames(fund.dir).map(name => {
      const { sealed, record, commit } = recomputeReview(fund, name, markets);
      const diff = differences(record, sealed);
      return { date: sealed.date, review_commit: commit, status: sealed.status, reproduces: diff.length === 0,
        sealed_value: sealed.value, todays_value: record.value,
        value_gap: sealed.value === null || record.value === null ? null : round(record.value - sealed.value, 2),
        differing_fields: [...new Set(diff.map(d => d.path.replace(/\[\d+\]/g, "[]")))] };
    });
    const differing = rows.filter(r => !r.reproduces);
    funds[fund.policy.id] = { reviews: rows.length, first_date: rows[0].date, last_date: rows.at(-1).date,
      reproduce: rows.length - differing.length, differ: differing.length,
      differing_dates: differing.map(r => r.date), largest_value_gap: differing.reduce((m, r) => Math.max(m, Math.abs(r.value_gap ?? 0)), 0),
      rows };
  }
  const report = { schema: "fund-account-reproduction-audit-v1", research_only: true, frozen_inputs: true,
    question: "Does today's review code write every fondo-v2 and fondo-v3 review again from the inputs it was written from?",
    code_commit: execFileSync("git", ["rev-parse", "HEAD"], { cwd: ROOT }).toString().trim(), node: process.version,
    inputs: "fund folder in the parent of the commit that added the review; market by the review's SHA-256; factor archive of that commit (fondo-v3)",
    funds,
    limits: "Published reviews are never redone. A review that differs was written by earlier code; the audit says where and by how much, not which figure is right." };
  writeFileSync(output, JSON.stringify(report, null, 1) + "\n");
  console.log(JSON.stringify(Object.fromEntries(Object.entries(funds).map(([id, f]) =>
    [id, { reviews: f.reviews, reproduce: f.reproduce, differ: f.differ, differing_dates: f.differing_dates, largest_value_gap: f.largest_value_gap,
      fields: [...new Set(f.rows.flatMap(r => r.differing_fields))] }]))));
}

if (process.argv[1] && resolve(process.argv[1]) === HERE) {
  if (process.argv.length !== 3) throw Error("usage: node scripts/fund_account_reproduction_audit.mjs <output.json>");
  main(process.argv[2]);
}
