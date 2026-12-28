import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { ANALOGS, afterInformation, comparisons, fundTable, profiles, RULES, VARIANTS, withConventions, withProfiles }
  from "../scripts/bond_profile_addition_audit.mjs";
import { KINDS, sealedInputs, sorted } from "../scripts/cap_sensitivity_audit.mjs";
import { SEEDS } from "../scripts/search_convergence_audit.mjs";
import { recordDay } from "../scripts/valuation_addition_audit.mjs";
import { bondAssumptions, CREDIT_CONVENTIONS } from "../dist/assets/js/research-model.mjs?v=0.35.0";
import { DEFAULT_COMPOSITION_RULES } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { MODEL_VARIANTS } from "../dist/assets/js/robust-core.mjs?v=0.35.0";

const RECORD = "docs/auditorias/perfiles-anadidos-2026-12-24.json";
const PAGES = ["docs/auditorias/paginas-vanguard-2026-12-24.json", "docs/auditorias/paginas-ishares-2026-12-24.json"];

const vanguardBond = (symbol, saved = "2026-12-24T20:45:49Z") => ({ symbol, kind: "bond", url: `https://investor.vanguard.com/x/${symbol}`,
  sha256: symbol.padEnd(64, "2"), saved_at: saved, expense_ratio: { text: "0.03%", value: 0.0003, date: "2026-12-18" },
  sec_yield: { text: "5.98%", value: 0.0598, date: "2026-12-22" },
  bond: { yieldToMaturity: { text: "5.9", value: 0.059, date: "2026-11-30" }, averageDuration: { text: "5.9 years", value: 5.9, date: "2026-11-30" },
    averageMaturity: { text: "7.6 years", value: 7.6, date: "2026-11-30" } } });
const isharesBond = (symbol, accepted = true) => ({ symbol, kind: "bond", url: `https://www.ishares.com/us/products/${symbol}`,
  sha256: symbol.padEnd(64, "3"), saved_at: "2026-12-24T20:38:26Z",
  profile: accepted ? { accepted: true, yieldToMaturity: 0.0434, yieldToMaturity_date: "2026-12-23", duration: 7.16372,
    duration_date: "2026-12-23", secYield: 0.040347, secYield_date: "2026-12-23", expenseRatio: 0.0005, date: "2026-12-23" }
    : { accepted: false, error: "Average Yield to Maturity missing or relabelled" } });
const records = (v = [vanguardBond("VCIT")], i = [isharesBond("MUB")]) => [
  { schema: "vanguard-profile-page-fields-v1", funds: [...v, { symbol: "VTI", kind: "equity", saved_at: "2026-12-24T20:45:20Z" }] },
  { schema: "ishares-product-page-fields-v1", funds: [...i, { symbol: "QUAL", kind: "equity", saved_at: "2026-12-24T20:37:44Z" }] }];

test("the profiles are what the collector would write from each page, for its bond funds only", () => {
  const out = profiles(...records());
  assert.deepEqual(Object.keys(out), ["VCIT", "MUB"]);
  assert.deepEqual(out.VCIT, { source_url: "https://investor.vanguard.com/x/VCIT", observed_at: "2026-12-24T20:45:49Z",
    expenseRatio: 0.0003, expense_date: "2026-12-18", duration: 5.9, duration_date: "2026-11-30", yieldToMaturity: 0.059,
    yieldToMaturity_date: "2026-11-30", secYield: 0.0598, secYield_date: "2026-12-22", date: "2026-11-30",
    source_sha256: "VCIT".padEnd(64, "2"), issuer: "Vanguard" });
  assert.deepEqual(out.MUB, { source_url: "https://www.ishares.com/us/products/MUB", observed_at: "2026-12-24T20:38:26Z",
    yieldToMaturity: 0.0434, yieldToMaturity_date: "2026-12-23", duration: 7.16372, duration_date: "2026-12-23",
    secYield: 0.040347, secYield_date: "2026-12-23", expenseRatio: 0.0005, date: "2026-12-23", source_sha256: "MUB".padEnd(64, "3") });
  const old = vanguardBond("BND");
  old.bond.averageDuration.date = "2026-10-31";
  assert.equal(profiles(...records([old])).BND.date, "2026-10-31");
  assert.throws(() => profiles(...records([], [isharesBond("MUB", false)])), /MUB: the engine's profile reader refuses its page/);
  const bare = vanguardBond("VGIT");
  delete bare.bond.averageDuration;
  assert.throws(() => profiles(...records([bare])), /VGIT: page lacks a yield, a duration or an expense ratio/);
  assert.throws(() => profiles(records()[1], records()[0]), /unexpected page records/);
});

const market = () => ({ assets: [{ symbol: "VCIT", type: "etf" }, { symbol: "LQD", type: "etf", bond_profile: { date: "2026-12-23" } },
  { symbol: "AAPL", type: "stock" }] });

test("profiles go only to funds without one; existing profiles, other assets and unknown symbols are kept apart", () => {
  const found = profiles(...records([vanguardBond("VCIT"), vanguardBond("LQD"), vanguardBond("AAPL"), vanguardBond("ZZZ")], []));
  const m = market(), before = JSON.stringify(m), out = withProfiles(m, found);
  assert.deepEqual([out.added, out.kept, out.missing, Object.keys(out.refused)], [["VCIT"], ["LQD"], ["ZZZ"], ["AAPL"]]);
  assert.deepEqual(out.market.assets[0].bond_profile, found.VCIT);
  assert.equal(out.market.assets[1], m.assets[1]);
  assert.equal(JSON.stringify(m), before);
});

test("look-ahead is judged by the profile date and, on the New York calendar, by its observation", () => {
  const found = profiles(...records([vanguardBond("A"), vanguardBond("B", "2026-12-25T04:59:00Z"), vanguardBond("C", "2026-12-25T05:01:00Z")], []));
  assert.deepEqual(afterInformation(found, "2026-12-24"), ["C"]);
  assert.deepEqual(afterInformation(found, "2026-11-29"), ["A", "B", "C"]);
  assert.equal(recordDay(records()[0]), "2026-12-24");
});

test("the analog conventions are the engine's own, exist only while a run lasts, and change the fund's price", () => {
  assert.deepEqual(ANALOGS, { BND: "AGG", VCIT: "LQD", VCSH: "IGSB" });
  assert.deepEqual(VARIANTS, ["as_read", "analog_conventions"]);
  const asset = withProfiles(market(), profiles(...records())).market.assets[0];
  const settings = { informationAsOf: "2026-12-24", yieldCurve: { DGS30: 5.1, DGS2: 4.5 } };
  const plain = withConventions("as_read", () => bondAssumptions(asset, settings));
  assert.deepEqual([plain.expectedLoss, plain.spreadBeta, plain.carry], [0, 0, 0.059 - 0.0003]);
  const analog = withConventions("analog_conventions", () => {
    assert.equal(CREDIT_CONVENTIONS.VCIT.expectedLoss, CREDIT_CONVENTIONS.LQD.expectedLoss);
    assert.equal(CREDIT_CONVENTIONS.BND.spreadBeta, CREDIT_CONVENTIONS.AGG.spreadBeta);
    return bondAssumptions(asset, settings);
  });
  assert.deepEqual([analog.expectedLoss, analog.spreadBeta], [CREDIT_CONVENTIONS.LQD.expectedLoss, CREDIT_CONVENTIONS.LQD.spreadBeta]);
  assert.ok(Math.abs(analog.carry - (0.059 - 0.0003 - 0.0025)) < 1e-12);
  assert.deepEqual(Object.keys(CREDIT_CONVENTIONS), ["LQD", "IGSB", "AGG", "HYG", "EMB"]);
  assert.throws(() => withConventions("analog_conventions", () => { throw Error("run failed"); }), /run failed/);
  assert.deepEqual(Object.keys(CREDIT_CONVENTIONS), ["LQD", "IGSB", "AGG", "HYG", "EMB"]);
  assert.throws(() => withConventions("other", () => 1), /unknown variant other/);
  CREDIT_CONVENTIONS.VCIT = { expectedLoss: 0.01, spreadBeta: 2, label: "test" };
  try {
    assert.throws(() => withConventions("analog_conventions", () => 1), /VCIT already has a credit convention/);
    assert.equal(CREDIT_CONVENTIONS.VCIT.label, "test");
  } finally { delete CREDIT_CONVENTIONS.VCIT; }
  assert.deepEqual(Object.keys(CREDIT_CONVENTIONS), ["LQD", "IGSB", "AGG", "HYG", "EMB"]);
});

test("the limits the record cites are the engine's: an ETF's cap and the correlation that keeps two apart", () => {
  const r = DEFAULT_COMPOSITION_RULES;
  assert.deepEqual(RULES, { per_fund_cap: Math.min(r.maxFund, r.maxGlobal), max_correlation: r.maxCorrelation });
  assert.deepEqual(RULES, { per_fund_cap: 0.35, max_correlation: 0.95 });
});

test("without a convention, the credit stress the engine tests its candidates with changes nothing", () => {
  assert.equal(MODEL_VARIANTS.filter(v => v.creditStress).length, 3);
  assert.ok(MODEL_VARIANTS.find(v => v.id === "margin_stress").description.includes("doubled expected credit loss and 1.5x spread exposure"));
  const asset = withProfiles(market(), profiles(...records())).market.assets[0];
  const settings = { informationAsOf: "2026-12-24", yieldCurve: { DGS30: 5.1, DGS2: 4.5 } };
  const stressed = { ...settings, creditStress: { lossMultiplier: 2, spreadMultiplier: 1.5 } };
  const pick = b => [b.expectedLoss, b.spreadBeta, b.carry];
  assert.deepEqual(pick(bondAssumptions(asset, stressed)), pick(bondAssumptions(asset, settings)));
  withConventions("analog_conventions", () => {
    const plain = bondAssumptions(asset, settings), hit = bondAssumptions(asset, stressed);
    assert.deepEqual([hit.expectedLoss, hit.spreadBeta], [2 * plain.expectedLoss, 1.5 * plain.spreadBeta]);
    assert.ok(hit.carry < plain.carry);
  });
});

const p = (...pairs) => pairs.map(([symbol, weight]) => ({ symbol, weight }));
const run = (kind, seed, variant, positions) => ({ kind, seed, variant, status: "proposed", positions });

test("each variant is compared seed by seed with the runs without profiles", () => {
  const A = p(["LQD", 0.35], ["SPY", 0.35], ["IGSB", 0.25], ["CASH", 0.05]);
  const B = p(["VCIT", 0.35], ["SPY", 0.35], ["IGSB", 0.25], ["CASH", 0.05]);
  const runs = [run("reference", 1, null, A), run("reference", 1, "as_read", B), run("reference", 1, "analog_conventions", A),
    run("web-default", 1, null, A), run("web-default", 1, "as_read", A), run("web-default", 1, "analog_conventions", B)];
  const out = comparisons(runs, ["VCIT"]);
  assert.deepEqual(Object.keys(out), VARIANTS);
  assert.deepEqual([out.as_read.reference.moved_by, out.as_read["web-default"].moved_by], ["every_seed", "no_seed"]);
  assert.deepEqual(out.as_read.reference.seeds[0].holds_added, ["VCIT"]);
  assert.deepEqual([out.analog_conventions.reference.moved_by, out.analog_conventions["web-default"].moved_by], ["no_seed", "every_seed"]);
});

const archived = existsSync(RECORD) ? JSON.parse(readFileSync(RECORD, "utf8")) : null;

test("the archived audit names its inputs and recomputes from them", { skip: !archived && "no archived audit" }, () => {
  const bytes = PAGES.map(path => readFileSync(path));
  assert.deepEqual(archived.page_records, PAGES.map((path, i) => ({ path, sha256: createHash("sha256").update(bytes[i]).digest("hex") })));
  const [vanguard, ishares] = bytes.map(b => JSON.parse(b));
  assert.equal(archived.date, recordDay(vanguard));
  assert.equal(archived.date, recordDay(ishares));
  const found = profiles(vanguard, ishares);
  assert.deepEqual(archived.profiles, found);
  assert.deepEqual([archived.variants, archived.analogs], [VARIANTS, ANALOGS]);
  assert.deepEqual(archived.engine_conventions, Object.fromEntries(Object.entries(CREDIT_CONVENTIONS)
    .map(([s, c]) => [s, { expectedLoss: c.expectedLoss, spreadBeta: c.spreadBeta }])));
  const { seal, marketCommit, volatilityCommit, seed } = sealedInputs(archived.date);
  assert.deepEqual([archived.market_commit, archived.volatility_commit, archived.seed, archived.market_sha256],
    [marketCommit, volatilityCommit, seed, seal.market_sha256]);
  assert.deepEqual(archived.sealed, sorted(seal.positions));
  assert.deepEqual(archived.seeds, SEEDS);
  assert.deepEqual(archived.rules, RULES);
  const show = path => JSON.parse(execFileSync("git", ["show", `${marketCommit}:${path}`], { maxBuffer: 1 << 30 }));
  const m = show("dist/data/market.json"), volatility = show("dist/data/volatility.json");
  assert.equal(volatilityCommit, marketCommit);
  const added = withProfiles(m, found);
  assert.deepEqual([archived.added, archived.kept, archived.missing, archived.refused], [added.added, added.kept, added.missing, added.refused]);
  assert.deepEqual(archived.funds, Object.fromEntries(VARIANTS.map(variant =>
    [variant, Object.fromEntries(KINDS.map(kind => [kind, fundTable(kind, m, volatility, found, variant)]))])));
});

test("the archived reruns are each seed without the profiles and with each variant, and the comparison is theirs",
  { skip: !archived && "no archived audit" }, () => {
  const webSeed = archived.runs.find(r => r.kind === "web-default").seed;
  assert.deepEqual(archived.runs.map(r => `${r.kind}:${r.seed}:${r.variant}`).sort(), [null, ...VARIANTS].flatMap(v =>
    [...SEEDS.map(s => `reference:${s}:${v}`), `web-default:${webSeed}:${v}`]).sort());
  const base = archived.runs.find(r => r.kind === "reference" && r.seed === archived.seed && r.variant === null);
  assert.equal(archived.base_reproduces_sealed, JSON.stringify(base.positions) === JSON.stringify(archived.sealed));
  assert.equal(archived.base_reproduces_sealed, true);
  assert.deepEqual(archived.comparison, comparisons(archived.runs, archived.added));
  for (const r of archived.runs) {
    assert.deepEqual(Object.keys(r.metrics), ["certainty_equivalent", "expected_return", "loss_probability"]);
    assert.ok(Object.values(r.metrics).every(Number.isFinite), `${r.kind} ${r.seed} ${r.variant}`);
  }
});

test("before the profiles, the engine does with each fund what the census of that day says", { skip: !archived && "no archived audit" }, () => {
  const census = JSON.parse(readFileSync("docs/auditorias/censo-elegibles-2026-12-24.json", "utf8"));
  assert.equal(census.date, archived.date);
  const rows = new Map(census.assets.map(a => [a.symbol, a]));
  for (const variant of VARIANTS) for (const kind of KINDS) for (const f of archived.funds[variant][kind].funds) {
    const row = rows.get(f.symbol);
    assert.deepEqual(f.before, row.engine[kind], `${variant} ${kind} ${f.symbol}`);
    assert.equal(row.bond_profile_date, null, f.symbol);
    assert.equal(f.class, row.class, f.symbol);
  }
});
