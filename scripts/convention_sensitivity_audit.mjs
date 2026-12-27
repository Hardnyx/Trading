/** How the sealed proposal and the page's default depend on three uncalibrated conventions. Research only.
 *
 * docs/pendientes.md item 12: the common prior return of 6 % (DEFAULT_RESEARCH.priorReturn), the
 * subjective confidence of 0.6 (DEFAULT_RESEARCH.confidence) that shrinks each stock's valuation
 * return toward that prior, and the 10-year half-life of the re-rating toward the sector multiple
 * (RERATING_HALF_LIFE_YEARS) are stated conventions, not estimates. Equity funds take their anchors
 * from their constituents' forecasts (holdingsAnchor) or from an earnings yield shrunk toward the
 * prior (valuationAnchor), so the three reach the funds as well as the stocks.
 *
 * On the inputs of scripts/cap_sensitivity_audit.mjs (a proposal sealed under this engine version,
 * its market and volatility read back from Git by SHA-256), each convention moves alone over a grid
 * fixed before any run, while the sealed seed and search stay as sealed; the page's default request
 * runs on the same market. Prior and confidence change through every asset's research settings, as
 * the page lets a user set them. The half-life is a module constant, so its runs load a temporary
 * copy of dist/assets/js and scripts/page_default_request.mjs in which only that line differs.
 * Nothing is sealed, scored or changed.
 *
 *   node scripts/convention_sensitivity_audit.mjs <output.json> [date] [workers]
 */
import { execFileSync } from "node:child_process";
import { cpSync, copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { isMainThread, parentPort, workerData } from "node:worker_threads";
import { DEFAULT_RESEARCH } from "../dist/assets/js/policy.mjs?v=0.35.0";
import { RERATING_HALF_LIFE_YEARS } from "../dist/assets/js/analytics.mjs?v=0.35.0";
import { DEFAULT_COMPOSITION_RULES } from "../dist/assets/js/composer.mjs?v=0.35.0";
import { KINDS, inputFields, runJobs, sealedInputs, sorted } from "./cap_sensitivity_audit.mjs";
import { SEARCH, turnover } from "./seal_stability_audit.mjs";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
/** Each convention's grid, fixed before any run: the prior 1 and 2 points either side of 6 %, the
 *  confidence 0.1 and 0.2 either side of 0.6, and the half-life halved, doubled and about √2 apart. */
export const GRIDS = { priorReturn: [0.04, 0.05, 0.07, 0.08], confidence: [0.4, 0.5, 0.7, 0.8],
  reratingHalfLife: [5, 7, 14, 20] };
export const DEFAULTS = { priorReturn: DEFAULT_RESEARCH.priorReturn, confidence: DEFAULT_RESEARCH.confidence,
  reratingHalfLife: RERATING_HALF_LIFE_YEARS };
export const HALF_LIFE_LINE = value => `export const RERATING_HALF_LIFE_YEARS = ${value};`;

/** The unchanged conventions, then each convention alone at each value of its grid. */
export function conventionVariants(grids = GRIDS) {
  const out = [{ rule: null, value: null }];
  for (const [rule, values] of Object.entries(grids)) {
    if (!(rule in DEFAULTS)) throw Error(`unknown convention ${rule}`);
    for (const value of values) {
      const bounds = rule === "priorReturn" ? [-0.8, 2] : rule === "confidence" ? [0, 1] : [0.5, 100];
      if (!(value >= bounds[0] && value <= bounds[1]) || value === DEFAULTS[rule])
        throw Error(`${rule} ${value} is outside [${bounds}] or the default`);
      out.push({ rule, value });
    }
  }
  return out;
}

/** The research settings that set one convention for every asset; empty for the others. */
export function researchFor(symbols, rule, value) {
  return rule === "priorReturn" || rule === "confidence"
    ? Object.fromEntries(symbols.map(symbol => [symbol, { [rule]: value }])) : {};
}

/** A temporary copy of the engine and of the page's request in which only the half-life line differs. */
export function halfLifeCopy(value, root = ROOT) {
  const dir = mkdtempSync(join(tmpdir(), "half-life-"));
  cpSync(resolve(root, "dist/assets/js"), join(dir, "dist/assets/js"), { recursive: true });
  mkdirSync(join(dir, "scripts"));
  copyFileSync(resolve(root, "scripts/page_default_request.mjs"), join(dir, "scripts/page_default_request.mjs"));
  const file = join(dir, "dist/assets/js/analytics.mjs"), text = readFileSync(file, "utf8");
  const line = HALF_LIFE_LINE(RERATING_HALF_LIFE_YEARS);
  if (text.split(line).length !== 2) throw Error("the half-life line is not unique in analytics.mjs");
  writeFileSync(file, text.replace(line, HALF_LIFE_LINE(value)));
  return dir;
}

async function compute({ kind, rule, value, seed, marketCommit, volatilityCommit, modules }) {
  const base = pathToFileURL((modules ?? ROOT) + "/");
  const load = path => import(new URL(path, base).href);
  const { referenceRequest } = await load("dist/assets/js/reference-preset.mjs?v=0.35.0");
  const { composeMultiStart, prepareComposition } = await load("dist/assets/js/composer.mjs?v=0.35.0");
  const { RERATING_HALF_LIFE_YEARS: halfLife } = await load("dist/assets/js/analytics.mjs?v=0.35.0");
  const { pageDefaultRequest, pageDefaultProposal } = await load("scripts/page_default_request.mjs");
  if (halfLife !== (rule === "reratingHalfLife" ? value : DEFAULTS.reratingHalfLife))
    throw Error(`the engine loaded has a half-life of ${halfLife}`);
  const git = (commit, path) => JSON.parse(execFileSync("git", ["show", `${commit}:${path}`], { cwd: ROOT, maxBuffer: 1 << 30 }));
  const market = git(marketCommit, "dist/data/market.json"), volatility = git(volatilityCommit, "dist/data/volatility.json");
  const research = researchFor(market.assets.map(a => a.symbol), rule, value);
  const rules = { ...DEFAULT_COMPOSITION_RULES };
  let model, x;
  if (kind === "reference") {
    const preset = referenceRequest({ ...market, volatility });
    preset.settings.seed = seed;
    preset.settings.research = research;
    model = composeMultiStart(market, preset.settings, preset.overrides, rules, SEARCH);
    x = prepareComposition(market, preset.settings, preset.overrides, rules);
  } else {
    const preset = pageDefaultRequest(market, volatility);
    preset.settings.research = research;
    model = pageDefaultProposal(market, volatility, { ...preset, rules });
    x = prepareComposition({ ...market, volatility }, preset.settings, preset.overrides, rules);
  }
  return { kind, rule, value, status: model.status, positions: sorted(model.positions || []),
    sample: x.assets.map(a => a.symbol).filter(s => s !== "CASH").sort(),
    anchors: Object.fromEntries(x.assets.map((a, i) => [a.symbol, Math.round(x.anchors[i].annual * 1e6) / 1e6])) };
}

async function main(output, date = null, workers = "4") {
  const { seal, marketCommit, volatilityCommit, seed } = sealedInputs(date);
  const copies = {};
  try {
    for (const value of GRIDS.reratingHalfLife) copies[value] = halfLifeCopy(value);
    const jobs = KINDS.flatMap(kind => conventionVariants().map(v => ({ kind, ...v, seed, marketCommit, volatilityCommit,
      modules: v.rule === "reratingHalfLife" ? copies[v.value] : null })));
    const find = await runJobs(jobs, workers, HERE);
    const runs = jobs.map(job => {
      const r = find(job.kind, job.rule, job.value), base = find(job.kind, null, null);
      return { kind: job.kind, convention: job.rule, value: job.value ?? null, status: r.status, positions: r.positions,
        turnover_vs_base: turnover(base.positions, r.positions),
        sample_added: r.sample.filter(s => !base.sample.includes(s)), sample_removed: base.sample.filter(s => !r.sample.includes(s)),
        anchors: r.anchors };
    });
    // Keep the anchors of the assets some run of the same request holds.
    for (const kind of KINDS) {
      const held = new Set(runs.filter(r => r.kind === kind).flatMap(r => r.positions.map(p => p.symbol)));
      for (const r of runs.filter(r => r.kind === kind))
        r.anchors = Object.fromEntries(Object.entries(r.anchors).filter(([s]) => held.has(s)).sort(([a], [b]) => a < b ? -1 : 1));
    }
    const summary = kind => {
      const own = runs.filter(r => r.kind === kind && r.convention);
      return { variants: own.length, changed: own.filter(r => r.turnover_vs_base > 1e-9).length,
        by_convention: Object.fromEntries(Object.keys(GRIDS).map(rule => [rule, own.filter(r => r.convention === rule)
          .map(r => ({ value: r.value, turnover_vs_base: r.turnover_vs_base }))])) };
    };
    const base = runs.find(r => r.kind === "reference" && !r.convention);
    const result = {
      schema: "convention-sensitivity-v1", research_only: true, frozen_inputs: true,
      question: "How do the sealed proposal and the page's default change when one uncalibrated convention of the return anchors moves while everything else stays as sealed?",
      ...inputFields(seal, seed, marketCommit, volatilityCommit),
      defaults: DEFAULTS, grids: GRIDS,
      how: { priorReturn: "settings.research[symbol].priorReturn for every asset", confidence: "settings.research[symbol].confidence for every asset",
        reratingHalfLife: `a temporary copy of dist/assets/js and scripts/page_default_request.mjs with ${HALF_LIFE_LINE("<value>")} in analytics.mjs` },
      base_reproduces_sealed: turnover(sorted(seal.positions), base.positions) < 1e-9,
      reference: summary("reference"), web: summary("web-default"),
      runs,
      limits: "One sealed day, one seed per request and one convention at a time, each the same for every asset; the page lets a user set prior and confidence per stock, which this does not cover. It measures how the proposals depend on the conventions, not which values are right: that needs their forecast error measured with dated data.",
    };
    writeFileSync(resolve(ROOT, output), JSON.stringify(result, null, 1) + "\n");
    console.log(JSON.stringify(runs.map(r => [r.kind, r.convention, r.value, r.turnover_vs_base,
      r.positions.map(p => `${p.symbol}:${Math.round(p.weight * 100)}`).join(" ")])));
  } finally {
    for (const dir of Object.values(copies)) rmSync(dir, { recursive: true, force: true });
  }
}

if (!isMainThread && workerData?.module === HERE) parentPort.on("message", async job => parentPort.postMessage(await compute(job)));
else if (isMainThread && process.argv[1] && resolve(process.argv[1]) === HERE) await main(...process.argv.slice(2));
