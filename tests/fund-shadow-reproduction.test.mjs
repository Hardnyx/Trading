// fondo-v3 is a registered shadow (docs/fondo-v3-registro.json) that permits no
// change after registration. Each review stores the hash of its market; its
// volatility also reads the Kenneth French archive as the repository held it,
// and that archive is revised (13 Dec 2026). So today's code must give the
// volatility, equity share and target of the first and the latest review again
// from the review's own market and archive. The first review (13 Nov) had an
// unclipped equity share and the latest ones sit at the 60 % floor, so both
// branches of the rule are recomputed. Stored values are rounded to 6 decimals;
// two units of that place are tolerated so that another Node release that flips
// a rounding does not count as a change.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, rmSync } from "node:fs";
import { v3Mix, marketReturns } from "../scripts/fund_review.mjs";
import { FUND_V3, mixWeights } from "../dist/assets/js/strategic-fund.mjs";
import { addingCommit, versionWithHash, folderAt } from "../scripts/sealed_inputs.mjs";

const ROOT = new URL("../", import.meta.url), DIR = "data/fund/fondo-v3/reviews", FACTORS = "data/history/factors/ff5-daily";
const registration = JSON.parse(readFileSync(new URL("docs/fondo-v3-registro.json", ROOT), "utf8"));
const reviews = readdirSync(new URL(DIR + "/", ROOT)).filter(f => /^\d{4}-\d{2}-\d{2}\.json$/.test(f)).sort()
  .map(f => ({ file: `${DIR}/${f}`, ...JSON.parse(readFileSync(new URL(`${DIR}/${f}`, ROOT), "utf8")) }));
const round = (value, digits = 6) => Math.round(value * 10 ** digits) / 10 ** digits;
const near = (today, sealed, tolerance, what) =>
  assert.ok(Math.abs(today - sealed) <= tolerance, `${what}: ${today} today, ${sealed} sealed`);

test("every fondo-v3 review is a research-only shadow of the registered policy", () => {
  assert.ok(reviews.length > 0, "No fondo-v3 review");
  assert.equal(registration.policy, FUND_V3.id);
  assert.equal(registration.post_hoc_changes_permitted, false);
  for (const review of reviews) {
    assert.equal(review.schema, "simulated-fund-review-v2", review.file);
    assert.equal(review.policy, registration.policy, review.file);
    assert.equal(review.research_only, true, review.file);
    assert.equal(review.engine_tilts, "disabled", review.file);
    assert.match(review.market_sha256, /^[0-9a-f]{64}$/, review.file);
  }
});

test("today's code gives the first and the latest fondo-v3 target again from each review's own inputs", () => {
  for (const review of new Set([reviews[0], reviews.at(-1)])) {
    const commit = addingCommit(review.file),
      market = JSON.parse(versionWithHash("dist/data/market.json", review.market_sha256, commit, review.date)),
      factors = folderAt(commit, FACTORS);
    let mix, volatility;
    try { ({ mix, volatility } = v3Mix(marketReturns(market, factors.path), market.price_as_of)); }
    finally { rmSync(factors.root, { recursive: true, force: true }); }
    const what = `${review.file} (the registered shadow permits no change after registration: revert it, or register a new shadow)`;
    assert.ok(volatility && review.volatility, `${what}: volatility missing`);
    assert.equal(volatility.monthEnd, review.volatility.month_end, what);
    assert.equal(volatility.monthEnds, review.volatility.month_ends, what);
    near(round(volatility.sigma), review.volatility.sigma, 2e-6, `${what} sigma`);
    near(round(volatility.sigmaBar), review.volatility.sigma_bar, 2e-6, `${what} sigma_bar`);
    near(round(mix.equity), review.equity_target, 2e-6, `${what} equity share`);
    const today = Object.fromEntries(mixWeights(mix, FUND_V3).map(p => [p.symbol, p.weight]));
    assert.deepEqual(Object.keys(today).sort(), review.target.map(p => p.symbol).sort(), what);
    for (const p of review.target) near(today[p.symbol], p.weight, 1e-12 * Math.max(1, Math.abs(p.weight)), `${what} ${p.symbol}`);
  }
});
