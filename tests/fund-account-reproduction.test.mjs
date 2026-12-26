// The simulated funds fondo-v2 and fondo-v3 keep an account: each review values the fund
// from its earlier reviews and stored state on the published market, then holds or
// rebalances. Today's review code must write again, from the inputs each was written
// from, the first review recorded after the last documented change to that code and the
// latest review. That change (635a21a8, 23 Dec 2026) counts the distributions the price
// source lists late; the nine reviews of 9 to 21 Dec were written before it and
// undervalue the funds (docs/auditorias/cuentas-fondos-2026-12-24.json). They are not
// redone. Stored figures are rounded; one unit of the stored place is tolerated.
import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { FUNDS, reviewNames, recomputeReview, differences } from "../scripts/fund_account_reproduction_audit.mjs";
import { addingCommit } from "../scripts/sealed_inputs.mjs";

// A deliberate change to the account code names its commit and its first review here,
// with a dated row in docs/plan-validacion-predictiva.md.
const ACCOUNT_CODE = { commit: "635a21a84849ae352433cf5ac383afaad3d1c9c9", first_review: "2026-12-22" };
const ROOT = new URL("../", import.meta.url);
const descends = commit => {
  try { execFileSync("git", ["merge-base", "--is-ancestor", ACCOUNT_CODE.commit, commit], { cwd: ROOT }); return true; }
  catch (error) { if (error.status === 1) return false; throw error; }
};

test("the anchor is the first review of each fund recorded after the account code changed", () => {
  for (const { dir } of FUNDS) {
    const names = reviewNames(dir), first = names.indexOf(`${ACCOUNT_CODE.first_review}.json`);
    assert.ok(first > 0, `${dir}: no review of ${ACCOUNT_CODE.first_review}`);
    assert.ok(descends(addingCommit(`${dir}/reviews/${names[first]}`)), `${dir}/${names[first]} was recorded before ${ACCOUNT_CODE.commit}`);
    assert.ok(!descends(addingCommit(`${dir}/reviews/${names[first - 1]}`)), `${dir}/${names[first - 1]} was recorded after ${ACCOUNT_CODE.commit}`);
  }
});

test("today's code writes the first review since that change and the latest review of each fund again", () => {
  const markets = new Map();
  for (const fund of FUNDS) {
    for (const name of new Set([`${ACCOUNT_CODE.first_review}.json`, reviewNames(fund.dir).at(-1)])) {
      const { record, sealed } = recomputeReview(fund, name, markets);
      assert.equal(sealed.policy, fund.policy.id);
      assert.match(sealed.market_sha256, /^[0-9a-f]{64}$/);
      const diff = differences(record, sealed);
      assert.deepEqual(diff, [], `${fund.dir}/reviews/${name} differs (the account code changed: revert it, or record the change in ACCOUNT_CODE and the plan): `
        + diff.slice(0, 4).map(d => `${d.path} ${JSON.stringify(d.today)} today, ${JSON.stringify(d.sealed)} sealed`).join("; "));
    }
  }
});
