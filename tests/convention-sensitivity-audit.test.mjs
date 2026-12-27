import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, rmSync, statSync } from "node:fs";
import { join } from "node:path";
import { conventionVariants, researchFor, halfLifeCopy, GRIDS, DEFAULTS, HALF_LIFE_LINE } from "../scripts/convention_sensitivity_audit.mjs";
import { DEFAULT_RESEARCH } from "../dist/assets/js/policy.mjs?v=0.35.0";
import { RERATING_HALF_LIFE_YEARS } from "../dist/assets/js/analytics.mjs?v=0.35.0";

const ROOT = new URL("..", import.meta.url).pathname;

test("the grid moves one convention at a time around the engine's defaults", () => {
  assert.deepEqual(DEFAULTS, { priorReturn: DEFAULT_RESEARCH.priorReturn, confidence: DEFAULT_RESEARCH.confidence, reratingHalfLife: RERATING_HALF_LIFE_YEARS });
  assert.deepEqual(DEFAULTS, { priorReturn: 0.06, confidence: 0.6, reratingHalfLife: 10 });
  const grid = conventionVariants();
  assert.deepEqual(grid[0], { rule: null, value: null });
  assert.equal(grid.length, 1 + Object.values(GRIDS).flat().length);
  for (const [rule, values] of Object.entries(GRIDS))
    assert.deepEqual(grid.filter(v => v.rule === rule).map(v => v.value), values);
  assert.throws(() => conventionVariants({ priorReturn: [0.06] }), /outside|default/);
  assert.throws(() => conventionVariants({ confidence: [1.2] }), /outside/);
  assert.throws(() => conventionVariants({ multiple: [10] }), /unknown/);
});

test("prior and confidence reach every asset through its research settings; the half-life does not", () => {
  assert.deepEqual(researchFor(["SPY", "C"], "priorReturn", 0.04), { SPY: { priorReturn: 0.04 }, C: { priorReturn: 0.04 } });
  assert.deepEqual(researchFor(["SPY", "C"], "confidence", 0.8), { SPY: { confidence: 0.8 }, C: { confidence: 0.8 } });
  assert.deepEqual(researchFor(["SPY"], "reratingHalfLife", 5), {});
  assert.deepEqual(researchFor(["SPY"], null, null), {});
});

test("the half-life copy differs from the engine only in the half-life line", () => {
  const dir = halfLifeCopy(20);
  try {
    const files = root => readdirSync(root, { recursive: true }).filter(f => statSync(join(root, f)).isFile()).sort();
    const original = join(ROOT, "dist/assets/js"), copy = join(dir, "dist/assets/js");
    assert.deepEqual(files(copy), files(original));
    for (const f of files(original)) {
      const a = readFileSync(join(original, f), "utf8"), b = readFileSync(join(copy, f), "utf8");
      if (f === "analytics.mjs") {
        assert.notEqual(a, b);
        assert.equal(b.replace(HALF_LIFE_LINE(20), HALF_LIFE_LINE(10)), a);
      } else assert.equal(b, a, f);
    }
    assert.equal(readFileSync(join(dir, "scripts/page_default_request.mjs"), "utf8"),
      readFileSync(join(ROOT, "scripts/page_default_request.mjs"), "utf8"));
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
