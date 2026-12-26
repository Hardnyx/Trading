// The kernel ledger pools its origins by PRICE_KERNEL_VERSION, and AGENTS.md asks
// for a new kernel version on any material change to the return law, anchoring
// rules, volatility procedure or causal forecast definition. So today's code must
// give the first and the latest origin of the current kernel version again from
// their own market, volatility and reference basket; a change that moves their
// numbers needs a new kernel version, which keeps the old cohort apart.
// docs/auditorias/reproduccion-nucleo-2026-12-24.json checked every origin.
import test from "node:test";
import assert from "node:assert/strict";
import { kernelOrigins, recompute, differences } from "../scripts/kernel_reproduction_audit.mjs";
import { PRICE_KERNEL_VERSION } from "../dist/assets/js/path-model.mjs?v=0.35.0";

test("today's code gives the first and the latest origin of the current kernel version again", () => {
  const current = kernelOrigins().filter(origin => origin.price_kernel_version === PRICE_KERNEL_VERSION);
  if (!current.length) return; // a new kernel version has no origin yet
  for (const origin of new Set([current[0], current.at(-1)])) {
    const found = differences(recompute(origin).forecast.records, origin.records);
    assert.deepEqual(found.slice(0, 3), [], `Today's code no longer gives the kernel origin ${origin.file} ` +
      `(${found.length} differences). Pooled under kernel ${PRICE_KERNEL_VERSION}, its forecasts would mix two ` +
      "computations: revert the change, or increment PRICE_KERNEL_VERSION so that the old cohort stays apart.");
  }
});
