// Item 18 of docs/pendientes.md quotes which ETFs of the 24-dic sealed market lack holdings and what that costs.
import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { actualHoldings, economicClass, exposureReport } from "../dist/assets/js/economic-exposure.mjs?v=0.35.0";
import { DEFAULT_COMPOSITION_RULES } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { informationDate } from "../dist/assets/js/policy.mjs?v=0.35.0";

const ROOT = new URL("..", import.meta.url).pathname;
const MARKET_COMMIT = "310c72b043";
const EQUITY = new Set(["us-equity", "international-equity", "global-equity"]);
const show = path => execFileSync("git", ["show", `${MARKET_COMMIT}:${path}`], { cwd: ROOT, maxBuffer: 1 << 30 });
const backlog = readFileSync(new URL("../docs/pendientes.md", import.meta.url), "utf8").split(/\s+/).join(" ");

test("the backlog counts the ETFs of the sealed market without holdings", () => {
  const market = JSON.parse(show("dist/data/market.json")), info = informationDate(market);
  const etfs = market.assets.filter(a => a.type === "etf");
  const missing = etfs.filter(a => !actualHoldings(a, market.price_as_of, info));
  const equity = missing.filter(a => EQUITY.has(economicClass(a)));
  const count = k => equity.filter(a => economicClass(a) === k).length;
  const listed = new Set(show("scripts/etf_holdings.py").toString().match(/EQUITY_ETFS=frozenset\("""([^"]*)"""/)[1].split(/\s+/).filter(Boolean));
  assert.ok(equity.every(a => !listed.has(a.symbol)));
  assert.ok(etfs.filter(a => !missing.includes(a)).every(a => listed.has(a.symbol)));
  for (const phrase of [
    `**Holdings:** ${missing.length} de ${etfs.length} ETF sin composición`,
    `de los ${missing.length}, ${missing.length - equity.length} son de bonos, oro o plata`,
    `Los otros ${equity.length} son de acciones: ${count("us-equity")} de EE. UU., ${count("international-equity")} internacionales y ${count("global-equity")} globales`,
    `que pide la composición de ${listed.size} fondos`,
    `añadir esos ${equity.length} a la lista`,
    `los ${equity.length} tengan composición fechada`,
  ]) assert.ok(backlog.includes(phrase), phrase);
  assert.ok(missing.filter(a => !EQUITY.has(economicClass(a))).every(a => ["treasury", "credit", "mixed-bond", "municipal-bond", "gold", "silver"].includes(economicClass(a))));
});

test("an equity fund without holdings counts wholly as an unknown issuer, capped at the smaller stock cap", () => {
  const fund = symbol => ({ symbol, type: "etf" });
  const report = exposureReport([fund("IJH"), fund("IJR"), fund("AGG"), { symbol: "CASH", type: "cash" }], [0.15, 0.10, 0.7, 0.05], "2026-12-24");
  assert.equal(Math.round(report.unclassifiedIssuerWeight * 1e9) / 1e9, 0.25);
  const limit = Math.min(DEFAULT_COMPOSITION_RULES.maxPosition, DEFAULT_COMPOSITION_RULES.maxGlobal);
  assert.equal(limit, 0.2);
  assert.ok(backlog.includes(`juntos no pueden pasar del ${Math.round(limit * 100)} % (el menor entre \`maxPosition\` y \`maxGlobal\`)`));
  assert.ok(backlog.includes(`Un fondo con composición puede llegar al ${Math.round(DEFAULT_COMPOSITION_RULES.maxGlobal * 100)} %`));
  // A bond fund without holdings adds nothing to the unknown-issuer weight.
  assert.equal(exposureReport([fund("LQD"), { symbol: "CASH", type: "cash" }], [0.95, 0.05], "2026-12-24").unclassifiedIssuerWeight, 0);
});
