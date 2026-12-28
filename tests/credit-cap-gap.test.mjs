import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { sealedInputs } from "../scripts/cap_sensitivity_audit.mjs";
import { referenceRequest } from "../dist/assets/js/reference-preset.mjs?v=0.35.0";
import { prepareComposition, validWeights, DEFAULT_COMPOSITION_RULES } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { exposureReport } from "../dist/assets/js/economic-exposure.mjs?v=0.35.0";

// docs/pendientes.md item 22: which class caps the engine's admissibility check applies, on the sealed 24-dic inputs.
const DAY = "2026-12-24";
const TREASURY = { TLT: 0.35, IEF: 0.3, SHY: 0.3, CASH: 0.05 };
const CREDIT = { LQD: 0.35, IGSB: 0.35, HYG: 0.2, AGG: 0.05, CASH: 0.05 };
const pct = value => `${Math.round(value * 100)} %`;
const listed = portfolio => {
  const parts = Object.entries(portfolio).map(([s, w]) => `${s === "CASH" ? "efectivo" : s} ${pct(w)}`);
  return `${parts.slice(0, -1).join(", ")} y ${parts.at(-1)}`;
};

test("the engine caps Treasury funds and risky credit, not investment-grade credit or mixed bond funds", () => {
  const r = DEFAULT_COMPOSITION_RULES;
  assert.deepEqual(Object.keys(r).filter(k => /treasury|credit|bond/i.test(k)), ["maxTreasury", "maxRiskyCredit"]);
  const { marketCommit, volatilityCommit } = sealedInputs(DAY);
  const show = (commit, path) => JSON.parse(execFileSync("git", ["show", `${commit}:${path}`], { maxBuffer: 1 << 30 }));
  const market = show(marketCommit, "dist/data/market.json"), volatility = show(volatilityCommit, "dist/data/volatility.json");
  const preset = referenceRequest({ ...market, volatility });
  const x = prepareComposition(market, preset.settings, preset.overrides, { ...r });
  const weights = p => {
    for (const symbol of Object.keys(p)) assert.ok(x.assets.some(a => a.symbol === symbol), symbol);
    return x.assets.map(a => p[a.symbol] || 0);
  };
  const sleeves = p => exposureReport(x.assets, weights(p), x.asOf, x.informationAsOf, x.securitySectors).sleeves;
  assert.equal(validWeights(weights(TREASURY), x), false);
  assert.ok(sleeves(TREASURY).treasury > r.maxTreasury);
  assert.equal(validWeights(weights(CREDIT), x), true);
  const s = sleeves(CREDIT);
  assert.ok(Math.abs(s.credit - 0.9) < 1e-9 && Math.abs(s.mixedBonds - 0.05) < 1e-9 && Math.abs(s.riskyCredit - r.maxRiskyCredit) < 1e-9);
  const text = readFileSync("docs/pendientes.md", "utf8").split(/\s+/).join(" ");
  assert.ok(text.includes(`**Sin tope para el crédito (28-dic-2026):** el motor limita los fondos del Tesoro al ${pct(r.maxTreasury)} `
    + `y el alto rendimiento y la deuda emergente al ${pct(r.maxRiskyCredit)}, pero no los fondos de crédito con grado de inversión ni `
    + `los mixtos. Con las entradas del 24-dic, su comprobación de topes rechaza ${listed(TREASURY)}, y acepta ${listed(CREDIT)}, `
    + `un ${pct(s.credit)} en fondos de crédito.`));
});
