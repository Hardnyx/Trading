import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { referenceRequest } from "../dist/assets/js/reference-preset.mjs?v=0.35.0";
import { prepareComposition, validWeights } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { MODEL_VERSION } from "../dist/assets/js/policy.mjs?v=0.35.0";
import { pageDefaultRequest } from "../scripts/page_default_request.mjs";
import { SEARCH } from "../scripts/seal_stability_audit.mjs";
import { sorted } from "../scripts/cap_sensitivity_audit.mjs";
import { FIXED_WEIGHTS, KINDS, PAGE_SEED, engineMixes, keyOf, pageMixes, sealedDays, summarize }
  from "../scripts/fixed_mix_audit.mjs";

const RECORD = "docs/auditorias/combinaciones-fijas-2026-12-24.json";
const archived = JSON.parse(readFileSync(RECORD, "utf8"));
const show = (commit, path) => JSON.parse(execFileSync("git", ["show", `${commit}:${path}`], { maxBuffer: 1 << 30 }));
const compact = source => source.replace(/\s+/g, "");

test("the replica's weights and loops are the ones written in the engine's and the page's final choice", () => {
  assert.deepEqual(FIXED_WEIGHTS, { pair: 0.35, third: 0.25 });
  const engine = compact(readFileSync("dist/assets/js/composer.mjs", "utf8"));
  for (const line of [
    "constfunds=x.assets.map((a,i)=>i).filter(i=>x.buyAllowed[i]&&(x.anchors[i].bond||x.assets[i].symbol===x.policy.benchmark));",
    "w[funds[a]]=Math.min(.35,positionLimit(x.assets[funds[a]],x));w[funds[b]]=Math.min(.35,positionLimit(x.assets[funds[b]],x));w[cash]=1-w[funds[a]]-w[funds[b]];",
    "add=Math.max(0,Math.min(.25,positionLimit(x.assets[funds[c]],x),v[cash]-x.requiredCash));v[funds[c]]=add;v[cash]-=add;",
    "for(letequity=0;equity<=1.0001;equity+=0.05)for(constbondShareof[0,0.5,1]){",
    "for(constwofpassiveCandidates(x))candidates.push(",
    "functionpositionLimit(a,x){constlegacy=a.type===\"cash\"?1:a.type===\"stock\"?x.rules.maxPosition:a.symbol===\"SHY\"?x.rules.reserveCap:x.rules.maxFund;"
      + "constexception=qualifiedOpportunity(a,x.opportunityEvidence?.[a.symbol],x.asOf);"
      + "constglobal=a.type===\"cash\"?1:(exception?x.rules.maxOpportunity:x.rules.maxGlobal);returnMath.min(legacy,global);}",
  ]) assert.ok(engine.includes(line), line);
  const page = compact(readFileSync("dist/assets/js/session-selection.mjs", "utf8"));
  for (const line of [
    "most=i=>Math.min(.35,i===shy?x.rules.reserveCap:x.rules.maxFund,x.rules.maxGlobal);",
    "constfunds=x.assets.flatMap((a,i)=>x.buyAllowed[i]&&(x.anchors[i].bond||i===market)?[[i,most(i)]]:[]);",
    "constthird=Math.min(.25,wc,1-wa-wb-x.requiredCash);",
    "for(letk=0;k<=20;k++)for(constshareof[0,.5,1]){",
    "selectWithoutSampleLuck(x,[...pool,...referenceMixes(x)],",
  ]) assert.ok(page.includes(line), line);
});

test("the archived record covers every proposal sealed under this engine version up to its last day", () => {
  assert.equal(archived.schema, "fixed-mix-audit-v1");
  assert.equal(archived.engine_version, MODEL_VERSION);
  assert.deepEqual(archived.reference_search, SEARCH);
  assert.equal(archived.web_default.seed, PAGE_SEED);
  assert.deepEqual(archived.fixed_weights, FIXED_WEIGHTS);
  const days = sealedDays(archived.last_date);
  assert.equal(archived.days, days.length);
  assert.equal(archived.first_date, days[0].date);
  for (const [i, day] of days.entries()) {
    const row = archived.rows[i];
    for (const field of ["date", "seed", "market_sha256", "volatility_sha256", "market_commit", "volatility_commit"])
      assert.equal(row[field], day[field], `${day.date} ${field}`);
    assert.deepEqual(row.sealed, day.sealed);
    assert.equal(row.reference.seed, day.seed);
    assert.equal(row["web-default"].seed, PAGE_SEED);
  }
});

test("every replica gave the engine's own choice and pool size, and the reference runs reproduce the seal", () => {
  for (const row of archived.rows) for (const kind of KINDS) {
    const run = row[kind];
    assert.equal(run.final_choice, true, `${row.date} ${kind}`);
    assert.equal(run.replica_reproduces, true, `${row.date} ${kind}`);
    assert.equal(run.pool.discovered.engine, run.pool.discovered.with_fixed, `${row.date} ${kind}`);
    assert.ok(run.pool.discovered.without_fixed <= run.pool.discovered.with_fixed);
    for (const value of Object.values(run.worst_certainty_equivalent)) assert.ok(Number.isFinite(value));
    assert.ok(run.finalists.fixed_among_them <= run.finalists.with_fixed);
    if (run.chosen_in.fixed) assert.ok(run.finalists.fixed_among_them >= 1, `${row.date} ${kind}`);
    if (run.without_fixed.turnover < 1e-9) {
      assert.equal(run.finalists.alternative_among_them, true, `${row.date} ${kind}`);
      assert.equal(run.worst_certainty_equivalent.with_fixed, run.worst_certainty_equivalent.without_fixed);
    }
    if (run.without_fixed.status !== "proposed") assert.deepEqual(run.without_fixed.positions, [{ symbol: "CASH", weight: 1 }]);
  }
  for (const row of archived.rows) {
    assert.equal(row.reference.reproduces_seal, true, row.date);
    assert.deepEqual(row.reference.engine.positions, row.sealed, row.date);
  }
  assert.deepEqual(archived.summary, summarize(archived.rows));
});

test("each day's fixed combinations, rebuilt from its frozen inputs, give the archived pool sizes and census", () => {
  for (const row of archived.rows) {
    const market = show(row.market_commit, "dist/data/market.json"), volatility = show(row.volatility_commit, "dist/data/volatility.json");
    const reference = referenceRequest({ ...market, volatility });
    const x = prepareComposition(market, { ...reference.settings, seed: row.seed }, reference.overrides, reference.rules);
    const page = pageDefaultRequest(market, volatility);
    const y = prepareComposition({ ...market, volatility }, page.settings, page.overrides, page.rules);
    for (const [kind, inputs, mixes] of [["reference", x, engineMixes(x)], ["web-default", y, pageMixes(y)]]) {
      const run = row[kind], chosen = keyOf(run.engine.positions), has = list => list.some(p => keyOf(p) === chosen);
      assert.equal(run.pool.fixed, mixes.fixed.length, `${row.date} ${kind}`);
      assert.equal(run.pool.passive, mixes.passive.length, `${row.date} ${kind}`);
      assert.equal(run.chosen_in.fixed, has(mixes.fixed), `${row.date} ${kind}`);
      assert.equal(run.chosen_in.passive, has(mixes.passive), `${row.date} ${kind}`);
      for (const mix of mixes.fixed) {
        const w = inputs.assets.map(a => mix.find(p => p.symbol === a.symbol)?.weight || 0);
        assert.ok(validWeights(w, inputs));
        const funds = sorted(mix).filter(p => p.symbol !== "CASH");
        assert.ok(funds.every(p => inputs.anchors[inputs.assets.findIndex(a => a.symbol === p.symbol)].bond || p.symbol === "SPY"));
        const weights = funds.map(p => p.weight);
        assert.ok([[0.35, 0.35], [0.35, 0.35, 0.25]].some(shape => shape.length === weights.length
          && shape.every((v, i) => Math.abs(v - weights[i]) < 1e-12)), `${row.date} ${kind} ${JSON.stringify(mix)}`);
      }
    }
  }
});
