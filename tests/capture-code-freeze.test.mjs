// The first v3 capture, at the close of 31 Dec 2026, must run the code that passed the
// rehearsal (docs/primera-captura-motor-integral.md and the plan rows of 25 Dec 2026). A
// month that is lost is not refilled, so until the activation record exists the modules
// the capture loads must equal those of the rehearsed commit. From the activation on,
// `python scripts/v3_activation.py --verify` fails CI when they change. A deliberate change
// before the capture needs a new rehearsal: name its commit in REHEARSED, with a dated row
// in docs/plan-validacion-predictiva.md that names it too.
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { captureModules, sourceHashMap } from "../scripts/capture_full_engine_origin.mjs";

const REHEARSED = { commit: "356689c2ae297e23308d885e4437470e373ace09", on: "25-dic-2026" };
const ROOT = new URL("../", import.meta.url);
const ACTIVATION = new URL("data/confirmatory/v3-activation.json", ROOT);
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const show = path => execFileSync("git", ["show", `${REHEARSED.commit}:${path}`], { cwd: ROOT, maxBuffer: 1 << 30 });

test("until the v3 activation, the capture runs the code that passed the rehearsal", t => {
  if (existsSync(ACTIVATION)) return t.skip("activated: v3_activation.py --verify guards the capture code");
  const rehearsed = Object.fromEntries(captureModules(path => show(path).toString("utf8")).map(path => [path, sha(show(path))]));
  const today = sourceHashMap();
  const changed = [...new Set([...Object.keys(rehearsed), ...Object.keys(today)])].sort().filter(path => rehearsed[path] !== today[path]);
  assert.deepEqual(changed, [], `the first capture would run code that was not rehearsed on ${REHEARSED.on} `
    + `(${REHEARSED.commit.slice(0, 8)}): ${changed.join(", ")}. Revert it, or rehearse again and name that commit in REHEARSED with a dated plan row.`);
});

test("the rehearsed commit is named in the plan", () => {
  const plan = readFileSync(new URL("docs/plan-validacion-predictiva.md", ROOT), "utf8");
  assert.match(REHEARSED.commit, /^[0-9a-f]{40}$/);
  assert.ok(plan.includes(REHEARSED.commit.slice(0, 8)), `${REHEARSED.commit.slice(0, 8)} is not named in the plan`);
});
