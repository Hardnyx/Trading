/** Frozen-input reproduction of the prospective kernel ledger. Research only.
 *
 * The ledger (data/simulator-validation/forecasts) pools its origins by PRICE_KERNEL_VERSION.
 * Each origin keeps the SHA-256 of the market and volatility it used, its engine version and
 * source_kernel_sha256, a hash of five kernel files that also changes with edits that do not
 * change any number (import version strings, for example) and misses the engine code that sets
 * the anchors. So the pool is one computation only if today's code gives every origin again from
 * its own inputs: this audit recovers both inputs from Git by their hash, passes the origin's own
 * sealed reference basket, and compares every record. Nothing is sealed, scored or changed.
 *
 *   node scripts/kernel_reproduction_audit.mjs <output.json>
 */
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { gunzipSync } from "node:zlib";
import { buildKernelForecast } from "./simulator_validation.mjs";
import { PRICE_KERNEL_VERSION } from "../dist/assets/js/path-model.mjs?v=0.35.0";
import { MODEL_VERSION } from "../dist/assets/js/policy.mjs?v=0.35.0";

const HERE = fileURLToPath(import.meta.url);
const ROOT = resolve(HERE, "../..");
const FORECASTS = "data/simulator-validation/forecasts";
/** Difference allowed: another Node release moved the last digits by up to 4.4e-13 relative, and numeric zeros of
 * order 1e-13 (docs/protocolo-confirmacion-integral-v3.md). Any change to the computation moves them far more. */
export const TOLERANCE = 1e-9, ZERO = 1e-12;
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const git = (...args) => execFileSync("git", args, { cwd: ROOT, maxBuffer: 1 << 30 });

/** Every sealed kernel origin, oldest first. */
export function kernelOrigins() {
  return readdirSync(resolve(ROOT, FORECASTS)).filter(f => /^\d{4}-\d{2}-\d{2}\.json\.gz$/.test(f)).sort()
    .map(f => ({ file: `${FORECASTS}/${f}`, ...JSON.parse(gunzipSync(readFileSync(resolve(ROOT, FORECASTS, f)))) }));
}

/** The version of `path` whose bytes have `digest`: the one in the commit that added the origin, else the first later one. */
function committedVersion(origin, path, digest) {
  const added = git("log", "--diff-filter=A", "--format=%H", "--", origin.file).toString().trim().split("\n").at(-1);
  if (!/^[0-9a-f]{40}$/.test(added || "")) throw Error(`No commit adds ${origin.file}: the audit needs the Git history`);
  // From midnight UTC: git reads a bare date as that day at the current time of day.
  const later = git("log", "--reverse", "--format=%H", `--since=${origin.input_price_as_of}T00:00:00Z`, "--", path).toString().trim().split("\n");
  for (const commit of [added, ...later.filter(Boolean)]) {
    const bytes = git("show", `${commit}:${path}`);
    if (sha(bytes) === digest) return { value: JSON.parse(bytes), commit };
  }
  throw Error(`${path} with SHA-256 ${digest} (${origin.file}) is not in the Git history`);
}

/** Today's code on the origin's own market, volatility and sealed reference basket. */
export function recompute(origin) {
  const market = committedVersion(origin, "dist/data/market.json", origin.market_sha256),
    volatility = committedVersion(origin, "dist/data/volatility.json", origin.volatility_sha256),
    basket = origin.records.find(r => r.symbol === "PORTFOLIO:reference-decision");
  const forecast = buildKernelForecast(market.value, volatility.value, origin.issued_at,
    { paths: origin.paths, referenceDecision: basket ? { positions: basket.weights } : null });
  return { forecast, marketCommit: market.commit, volatilityCommit: volatility.commit };
}

/** Paths where today's value differs from the sealed one: numbers beyond TOLERANCE, anything else at all. */
export function differences(today, sealed, path = "records") {
  if (typeof sealed === "number" && typeof today === "number")
    return Math.abs(today - sealed) <= TOLERANCE * Math.abs(sealed) + ZERO ? [] : [{ path, today, sealed }];
  if (sealed && typeof sealed === "object" && today && typeof today === "object") {
    const keys = [...new Set([...Object.keys(today), ...Object.keys(sealed)])];
    return keys.flatMap(k => differences(today[k], sealed[k], `${path}.${k}`));
  }
  return Object.is(today, sealed) ? [] : [{ path, today, sealed }];
}

function largest(today, sealed) {
  if (typeof sealed === "number" && typeof today === "number") return Math.abs(today - sealed);
  if (sealed && typeof sealed === "object" && today && typeof today === "object")
    return Math.max(0, ...Object.keys(sealed).map(k => largest(today[k], sealed[k])));
  return 0;
}

function main(output) {
  const rows = kernelOrigins().map(origin => {
    const { forecast, marketCommit, volatilityCommit } = recompute(origin), found = differences(forecast.records, origin.records);
    return { date: origin.input_price_as_of, issued_at: origin.issued_at, engine_version: origin.engine_version,
      price_kernel_version: origin.price_kernel_version, source_kernel_sha256: origin.source_kernel_sha256 || null,
      market_commit: marketCommit, volatility_commit: volatilityCommit, records: origin.records.length,
      identical: JSON.stringify(forecast.records) === JSON.stringify(origin.records),
      within_tolerance: found.length === 0, largest_difference: largest(forecast.records, origin.records),
      first_differences: found.slice(0, 5) };
  });
  const byKernel = {};
  for (const r of rows) {
    const k = (byKernel[r.price_kernel_version] ||= { origins: 0, identical: 0, within_tolerance: 0, source_kernel_hashes: [], engine_versions: [] });
    k.origins++; k.identical += r.identical; k.within_tolerance += r.within_tolerance;
    if (!k.source_kernel_hashes.includes(r.source_kernel_sha256)) k.source_kernel_hashes.push(r.source_kernel_sha256);
    if (!k.engine_versions.includes(r.engine_version)) k.engine_versions.push(r.engine_version);
  }
  const report = { schema: "kernel-reproduction-audit-v1", research_only: true, frozen_inputs: true,
    question: "Does today's code give every sealed kernel origin again from its own market, volatility and reference basket?",
    code_commit: git("rev-parse", "HEAD").toString().trim(), node: process.version,
    engine_version_today: MODEL_VERSION, price_kernel_version_today: PRICE_KERNEL_VERSION, tolerance: { relative: TOLERANCE, absolute: ZERO },
    origins: rows.length, first_date: rows[0]?.date, last_date: rows.at(-1)?.date, by_kernel_version: byKernel, rows,
    limits: "Reproduction shows that the pooled origins share one computation on their own inputs. It says nothing about whether the kernel's forecasts are accurate, and it cannot show that inputs nobody archived were right." };
  writeFileSync(output, JSON.stringify(report, null, 1) + "\n");
  console.log(JSON.stringify({ origins: rows.length, by_kernel_version: byKernel }));
}

if (process.argv[1] && resolve(process.argv[1]) === HERE) {
  if (process.argv.length !== 3) throw Error("usage: node scripts/kernel_reproduction_audit.mjs <output.json>");
  main(process.argv[2]);
}
