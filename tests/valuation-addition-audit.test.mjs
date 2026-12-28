import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { compare } from "../scripts/holdings_addition_audit.mjs";
import { afterInformation, fundTable, LEFT_OUT, recordDay, RECORDS, studiedFunds, valuations, withValuations }
  from "../scripts/valuation_addition_audit.mjs";
import { KINDS, sealedInputs, sorted } from "../scripts/cap_sensitivity_audit.mjs";
import { SEEDS } from "../scripts/search_convergence_audit.mjs";
import { valuationAnchor, VALUATION_MAX_AGE_DAYS } from "../dist/assets/js/return-model.mjs?v=0.35.0";

/** Each archived audit and the page record it read. */
const AUDITS = [["docs/auditorias/valoracion-anadida-2026-12-24.json", "docs/auditorias/paginas-ishares-2026-12-24.json"],
  ["docs/auditorias/valoracion-anadida-vanguard-2026-12-24.json", "docs/auditorias/paginas-vanguard-2026-12-24.json"]];

const page = (symbol, accepted = true, read = false, saved = "2026-12-24T20:37:44Z") => ({
  symbol, url: `https://www.ishares.com/us/products/${symbol}`, sha256: symbol.padEnd(64, "0"), saved_at: saved,
  engine_reads_valuation: read,
  valuation: accepted ? { accepted: true, priceEarnings: 26.3, date: "2026-12-23", expenseRatio: 0.0003 }
    : { accepted: false, error: "Issuer P/E missing or relabelled" } });
const ishares = (...funds) => ({ schema: "ishares-product-page-fields-v1", funds });
const vanguardPage = (symbol, kind = "equity", saved = "2026-12-24T20:45:59Z") => ({
  symbol, kind, url: `https://investor.vanguard.com/investment-products/etfs/profile/${symbol.toLowerCase()}`,
  sha256: symbol.padEnd(64, "1"), saved_at: saved, expense_ratio: { text: "0.03%", value: 0.0003, date: "2026-04-28" },
  ...(kind === "equity" ? { price_earnings: { text: "22.6x", value: 22.6, date: "2026-11-30" } } : {}) });

test("the readings the engine does not use become valuations, except the funds left out for a stated reason", () => {
  const out = valuations(ishares(page("ITOT"), page("EFA", true, true), page("MUB", false), page("IWM")));
  assert.deepEqual(Object.keys(out.valuations), ["ITOT"]);
  assert.deepEqual(out.valuations.ITOT, { priceEarnings: 26.3, date: "2026-12-23", expenseRatio: 0.0003,
    source_url: "https://www.ishares.com/us/products/ITOT", observed_at: "2026-12-24T20:37:44Z", source_sha256: "ITOT".padEnd(64, "0") });
  assert.deepEqual(out.left_out, { IWM: LEFT_OUT.IWM });
});

test("Vanguard pages give the P/E and the expense ratio they state, for their equity funds only", () => {
  const out = valuations({ schema: "vanguard-profile-page-fields-v1", funds: [vanguardPage("VV"), vanguardPage("BND", "bond")] });
  assert.deepEqual(out, { left_out: {}, valuations: { VV: { priceEarnings: 22.6, date: "2026-11-30", expenseRatio: 0.0003,
    expense_date: "2026-04-28", issuer: "Vanguard", source_url: "https://investor.vanguard.com/investment-products/etfs/profile/vv",
    observed_at: "2026-12-24T20:45:59Z", source_sha256: "VV".padEnd(64, "1") } } });
  const anchor = valuationAnchor({ symbol: "VV", type: "etf", equity_valuation: out.valuations.VV },
    { informationAsOf: "2026-12-24", yieldCurve: { T10YIE: 2.3 } });
  assert.match(anchor.source, /^Vanguard, P\/E 22\.6 al 2026-11-30/);
  assert.throws(() => valuations({ schema: "other-v1", funds: [] }), /unknown page record other-v1/);
  assert.deepEqual(Object.keys(RECORDS).sort(), ["ishares-product-page-fields-v1", "vanguard-profile-page-fields-v1"]);
});

test("a record's pages give the sealed day only if they were all saved on one New York day, that of its census", () => {
  assert.equal(recordDay(ishares(page("A"), page("B", true, false, "2026-12-25T04:59:00Z"))), "2026-12-24");
  assert.throws(() => recordDay(ishares(page("A"), page("B", true, false, "2026-12-25T05:01:00Z"))), /pages saved on 2 days/);
  assert.throws(() => recordDay({ ...ishares(page("A")), census: { date: "2026-12-23" } }), /census of 2026-12-23, pages of 2026-12-24/);
  assert.equal(recordDay({ ...ishares(page("A")), census: { date: "2026-12-24" } }), "2026-12-24");
});

const market = () => ({ assets: [{ symbol: "ITOT", type: "etf" }, { symbol: "EFA", type: "etf", equity_valuation: { priceEarnings: 18.9 } },
  { symbol: "AAPL", type: "stock" }] });
const valuation = (date = "2026-12-23", observed = "2026-12-24T20:37:44Z") =>
  ({ priceEarnings: 26.3, date, expenseRatio: 0.0003, source_url: "u", observed_at: observed, source_sha256: "s" });

test("valuations go only to funds without one; existing valuations, other assets and unknown symbols are kept apart", () => {
  const m = market(), before = JSON.stringify(m);
  const out = withValuations(m, { ITOT: valuation(), EFA: valuation(), AAPL: valuation(), ZZZ: valuation() });
  assert.deepEqual([out.added, out.kept, out.missing, Object.keys(out.refused)], [["ITOT"], ["EFA"], ["ZZZ"], ["AAPL"]]);
  assert.deepEqual(out.market.assets[0].equity_valuation, valuation());
  assert.equal(out.market.assets[1], m.assets[1]);
  assert.equal(out.market.assets[2], m.assets[2]);
  assert.equal(JSON.stringify(m), before);
});

test("look-ahead is judged by the valuation date and, on the New York calendar, by its observation", () => {
  const found = { A: valuation(), B: valuation("2026-12-23", "2026-12-25T04:59:00Z"), C: valuation("2026-12-23", "2026-12-25T05:01:00Z"),
    D: valuation("2026-12-25") };
  assert.deepEqual(afterInformation(found, "2026-12-24"), ["C", "D"]);
  assert.deepEqual(afterInformation(found, "2026-12-23"), ["A", "B", "C", "D"]);
  assert.deepEqual(afterInformation(found, "2026-12-25"), []);
});

test("the engine anchors an added valuation as it anchors the ones it reads, and drops it when it is too old", () => {
  const asset = withValuations(market(), { ITOT: valuation() }).market.assets[0];
  const settings = { informationAsOf: "2026-12-24", yieldCurve: { T10YIE: 2.3 } };
  const anchor = valuationAnchor(asset, settings);
  assert.ok(Math.abs(anchor.earningsYield - 1 / 26.3) < 1e-12);
  assert.equal(anchor.expenseRatio, 0.0003);
  assert.match(anchor.source, /^iShares, P\/E 26\.3 al 2026-12-23/);
  assert.equal(valuationAnchor(asset, { ...settings, informationAsOf: "2026-12-22" }), null);
  const old = withValuations(market(), { ITOT: valuation("2026-11-08", "2026-11-09T20:00:00Z") }).market.assets[0];
  assert.equal(VALUATION_MAX_AGE_DAYS, 45);
  assert.ok(valuationAnchor(old, { ...settings, informationAsOf: "2026-12-23" }));
  assert.equal(valuationAnchor(old, settings), null);
});

test("the studied funds are the ETFs the engine may buy in its sample, with their expected return", () => {
  const x = { assets: [{ symbol: "SPY", type: "etf" }, { symbol: "AAPL", type: "stock" }, { symbol: "IWM", type: "etf" },
    { symbol: "AGG", type: "etf" }, { symbol: "CASH", type: "cash" }],
    buyAllowed: [true, true, false, true, true], anchors: [0.0622321, 0.07, 0.05, 0.0531, 0.04].map(annual => ({ annual })) };
  assert.deepEqual(Object.entries(studiedFunds(x)), [["AGG", 0.0531], ["SPY", 0.062232]]);
});

for (const [RECORD, PAGES] of AUDITS) {
const archived = existsSync(RECORD) ? JSON.parse(readFileSync(RECORD, "utf8")) : null;
const name = RECORD.split("/").at(-1);

test(`${name}: the archived audit names its inputs and recomputes from them`, { skip: !archived && "no archived audit" }, () => {
  const pages = readFileSync(PAGES);
  assert.equal(archived.page_record, PAGES);
  assert.equal(archived.page_record_sha256, createHash("sha256").update(pages).digest("hex"));
  const record = JSON.parse(pages);
  assert.equal(archived.date, recordDay(record));
  assert.match(archived.question, new RegExp(`P/E of the ${RECORDS[record.schema].issuer} equity funds`));
  assert.ok(archived.limits.includes(`The engine treats each added P/E as it treats ${RECORDS[record.schema].reads}: `));
  const { valuations: found, left_out } = valuations(record);
  assert.deepEqual(archived.valuations, found);
  assert.deepEqual(archived.left_out, left_out);
  const { seal, marketCommit, volatilityCommit, seed } = sealedInputs(archived.date);
  assert.deepEqual([archived.market_commit, archived.volatility_commit, archived.seed, archived.market_sha256],
    [marketCommit, volatilityCommit, seed, seal.market_sha256]);
  assert.deepEqual(archived.sealed, sorted(seal.positions));
  assert.deepEqual(archived.seeds, SEEDS);
  const show = path => JSON.parse(execFileSync("git", ["show", `${marketCommit}:${path}`], { maxBuffer: 1 << 30 }));
  const market = show("dist/data/market.json");
  assert.equal(volatilityCommit, marketCommit);
  const volatility = show("dist/data/volatility.json");
  const added = withValuations(market, found);
  assert.deepEqual([archived.added, archived.kept, archived.missing, archived.refused], [added.added, added.kept, added.missing, added.refused]);
  assert.deepEqual(archived.funds, Object.fromEntries(KINDS.map(kind => [kind, fundTable(kind, market, volatility, found)])));
});

test(`${name}: the archived reruns are each seed with and without the readings, and the comparison is theirs`,
  { skip: !archived && "no archived audit" }, () => {
  const jobs = run => `${run.kind}:${run.seed}:${run.added}`;
  const webSeed = archived.runs.find(r => r.kind === "web-default").seed;
  assert.deepEqual(archived.runs.map(jobs).sort(), [...SEEDS.flatMap(s => [false, true].map(a => `reference:${s}:${a}`)),
    ...[false, true].map(a => `web-default:${webSeed}:${a}`)].sort());
  const base = archived.runs.find(r => r.kind === "reference" && r.seed === archived.seed && !r.added);
  assert.equal(archived.base_reproduces_sealed, JSON.stringify(base.positions) === JSON.stringify(archived.sealed));
  assert.equal(archived.base_reproduces_sealed, true);
  assert.deepEqual(archived.comparison, compare(archived.runs, archived.added));
});

test(`${name}: before the readings, the engine does with each fund what the census of that day says`,
  { skip: !archived && "no archived audit" }, () => {
  const census = JSON.parse(readFileSync("docs/auditorias/censo-elegibles-2026-12-24.json", "utf8"));
  assert.equal(census.date, archived.date);
  const rows = new Map(census.assets.map(a => [a.symbol, a]));
  for (const kind of KINDS) for (const f of archived.funds[kind].funds) {
    const row = rows.get(f.symbol);
    assert.deepEqual(f.before, row.engine[kind], `${kind} ${f.symbol}`);
    assert.equal(row.equity_valuation_date, null, f.symbol);
    assert.equal(f.class, row.class, f.symbol);
  }
  for (const symbol of archived.kept) assert.notEqual(rows.get(symbol).equity_valuation_date, null, symbol);
});
}
