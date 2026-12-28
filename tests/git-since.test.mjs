// The audits that find a sealed day's inputs in Git list the commits since a date. Git reads a bare
// date as that day at the current time of day, so a lookup run late in the day missed the first
// sealed day's market, committed on 28-oct-2026 at 22:18:53 UTC. GIT_TEST_DATE_NOW sets the time
// git takes as now. The 18-dic market was also committed on its own day, at 22:38:43 UTC, with
// fewer versions after it to read: from that date, at 23:00 UTC, each lookup must find it.
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

process.env.GIT_TEST_DATE_NOW = String(Date.parse("2026-12-27T23:00:00Z") / 1000);

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const { versions: stabilityVersions } = await import("../scripts/seal_stability_audit.mjs");
const { marketVersions } = await import("../scripts/source_noise_audit.mjs");
const { versions: shareBasisVersions } = await import("../scripts/share_basis_audit.mjs");
const { commitWith } = await import("../scripts/cap_sensitivity_audit.mjs");
const { fromMidnight } = await import("../scripts/sealed_inputs.mjs");

const read = path => JSON.parse(readFileSync(`${ROOT}/${path}`, "utf8"));
const DAY = "2026-12-18";
const seal = read(`data/forecasts/${DAY}.json`);
// The stability audit's own test checks these commits against the SHA-256 the seal recorded.
const row = read("docs/auditorias/estabilidad-propuesta-sellada-2026-12-24.json").rows.find(r => r.date === DAY);
const MARKET = "dist/data/market.json", VOLATILITY = "dist/data/volatility.json";

const git = (...args) => execFileSync("git", args, { cwd: ROOT, encoding: "utf8" }).trim();

test("the market of that day was committed on that day before the hour git takes as now", () => {
  assert.equal(Number(git("show", "-s", "--format=%ct", row.market_commit)), Date.parse("2026-12-18T22:38:43Z") / 1000);
  // The hazard itself, under the clock set above: from the bare date, git does not list that commit. If git ignores
  // GIT_TEST_DATE_NOW, this fails, instead of the lookups below passing at any hour without testing anything.
  assert.ok(!git("log", "--format=%H", `--since=${DAY}`, "--", MARKET).split("\n").includes(row.market_commit));
  assert.ok(git("log", "--format=%H", `--since=${fromMidnight(DAY)}`, "--", MARKET).split("\n").includes(row.market_commit));
});

test("a bare date is read from its first instant in UTC", () => {
  assert.equal(fromMidnight(DAY), `${DAY}T00:00:00Z`);
  assert.equal(fromMidnight(`${DAY}T22:00:00Z`), `${DAY}T22:00:00Z`);
});

test("the stability audit finds a day's inputs committed late that day", () => {
  assert.equal(stabilityVersions(MARKET, DAY).get(seal.market_sha256), row.market_commit);
  assert.equal(stabilityVersions(VOLATILITY, DAY).get(seal.volatility_sha256), row.volatility_commit);
});

test("the source noise audit finds a day's market committed late that day", () => {
  const found = marketVersions(DAY).find(v => v.sha256 === seal.market_sha256);
  assert.equal(found?.commit, row.market_commit);
});

test("the share basis audit finds a day's market committed late that day", () => {
  assert.equal(shareBasisVersions(MARKET, DAY).get(seal.market_sha256), row.market_commit);
});

test("the cap audit finds a day's inputs committed late that day", () => {
  assert.equal(commitWith(MARKET, seal.market_sha256, DAY), row.market_commit);
  assert.equal(commitWith(VOLATILITY, seal.volatility_sha256, DAY), row.volatility_commit);
});
