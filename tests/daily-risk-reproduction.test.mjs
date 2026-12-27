// The live daily-risk test (docs/registro-riesgo-diario-en-vivo.md) permits no
// change after registration. Today's code must give the same forecast that was
// sealed, from the very market each seal used, recovered from Git by its hash.
// Recomputing every seal would grow with the test, so the first and the latest
// forecasts are recomputed; every seal is checked against the registered policy
// and kernel. Values are rounded to 8 decimals when sealed; a difference of up
// to two units in that place is tolerated so that another Node release that
// flips a rounding does not count as a change.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { DAILY_RISK, nextSessionRisk } from "../scripts/fund_review.mjs";
import { FUND_V2, mixWeights } from "../dist/assets/js/strategic-fund.mjs";

const ROOT = new URL("../", import.meta.url), DIR = "data/fund/daily-risk";
const design = JSON.parse(readFileSync(new URL("docs/estudio-riesgo-diario-en-vivo-v1.json", ROOT), "utf8"));
const seals = readdirSync(new URL(DIR + "/", ROOT)).filter(f => /^\d{4}-\d{2}-\d{2}\.json$/.test(f)).sort()
  .map(f => ({ file: `${DIR}/${f}`, ...JSON.parse(readFileSync(new URL(`${DIR}/${f}`, ROOT), "utf8")) }));
const forecasts = seals.filter(s => s.forecast);
const git = (...args) => execFileSync("git", args, { cwd: ROOT, maxBuffer: 1 << 30 });
const sha = bytes => createHash("sha256").update(bytes).digest("hex");

/** The market a seal used: the one in the commit that added the seal, else the first later version with its hash. */
function sealedMarket(seal) {
  const added = git("log", "--diff-filter=A", "--format=%H", "--", seal.file).toString().trim().split("\n").at(-1);
  assert.match(added || "", /^[0-9a-f]{40}$/, `No commit adds ${seal.file}: the test needs the Git history`);
  // From midnight UTC: git reads a bare date as that day at the current time of day.
  const candidates = [added, ...git("log", "--reverse", "--format=%H", `--since=${seal.cut}T00:00:00Z`, "--", "dist/data/market.json")
    .toString().trim().split("\n").filter(Boolean)];
  for (const commit of candidates) {
    const bytes = git("show", `${commit}:dist/data/market.json`);
    if (sha(bytes) === seal.market_sha256) return JSON.parse(bytes);
  }
  assert.fail(`The market of ${seal.file} (${seal.market_sha256}) is not in the Git history`);
}

function same(actual, sealed, path = "forecast") {
  if (typeof sealed === "number") {
    assert.equal(typeof actual, "number", path);
    assert.ok(Math.abs(actual - sealed) <= 2e-8, `${path}: ${actual} today, ${sealed} sealed`);
  } else if (sealed && typeof sealed === "object") {
    assert.deepEqual(Object.keys(actual).sort(), Object.keys(sealed).sort(), path);
    for (const key of Object.keys(sealed)) same(actual[key], sealed[key], `${path}.${key}`);
  } else assert.equal(actual, sealed, path);
}

test("every sealed daily risk names the registered policy and kernel", () => {
  assert.ok(forecasts.length > 0, "No sealed daily-risk forecast");
  for (const seal of seals) {
    assert.equal(seal.schema, "fund-daily-risk-v1", seal.file);
    assert.equal(seal.policy, design.engine.policy, seal.file);
    assert.equal(seal.price_kernel_version, design.engine.price_kernel_version, seal.file);
    assert.match(seal.market_sha256, /^[0-9a-f]{64}$/, seal.file);
  }
});

test("today's code gives the first and the latest sealed daily risk from their own markets", () => {
  for (const seal of new Set([forecasts[0], forecasts.at(-1)])) {
    const again = nextSessionRisk(sealedMarket(seal), mixWeights(FUND_V2.mix), DAILY_RISK);
    try { same(again, seal.forecast); } catch (error) {
      error.message = `Today's code no longer gives the daily risk sealed in ${seal.file}. The registered live test ` +
        `permits no change after registration: revert it, or register a new study. ${error.message}`;
      throw error;
    }
  }
});
