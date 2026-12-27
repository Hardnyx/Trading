"""The source-noise audit of the sealed daily proposals is the archived run, and the verdict quotes it."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs/auditorias/ruido-fuente-propuesta-sellada-2026-12-24.json"
STABILITY = ROOT / "docs/auditorias/estabilidad-propuesta-sellada-2026-12-24.json"


def turnover(a, b):
    x = {p["symbol"]: p["weight"] for p in a}
    y = {p["symbol"]: p["weight"] for p in b}
    return sum(abs(x.get(s, 0) - y.get(s, 0)) for s in set(x) | set(y)) / 2


class SourceNoiseAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(AUDIT.read_text(encoding="utf-8"))
        cls.stability = json.loads(STABILITY.read_text(encoding="utf-8"))
        cls.verdict = (ROOT / "docs/conclusion-validacion-predictiva.md").read_text(encoding="utf-8")

    def test_it_is_the_seal_computation_with_only_the_rounding_changed(self):
        script = (ROOT / "scripts/source_noise_audit.mjs").read_text(encoding="utf-8")
        self.assertIn("composeMultiStart(market, preset.settings, preset.overrides, preset.rules, SEARCH)", script)
        self.assertIn('import { SEARCH, turnover } from "./seal_stability_audit.mjs";', script)
        self.assertIn("export const NOISE_LIMIT = 1e-5;", script)
        self.assertEqual(self.audit["search"], self.stability["search"])
        self.assertEqual((self.audit["engine_version"], self.audit["noise_limit"]), (self.stability["engine_version"], 1e-5))
        self.assertTrue(self.audit["research_only"] and self.audit["frozen_inputs"])

    def test_the_rows_are_the_sealed_proposals_and_inputs_of_the_stability_audit(self):
        # That audit's test checks each commit against the SHA-256 the seal recorded,
        # and its sealed-seed rerun reproduces every one of these proposals.
        before = {r["date"]: r for r in self.stability["rows"]}
        rows = self.audit["rows"]
        self.assertEqual([r["date"] for r in rows], sorted(before))
        for row in rows:
            old = before[row["date"]]
            self.assertTrue(old["reproduced"], row["date"])
            self.assertEqual((row["market_commit"], row["volatility_commit"], row["sealed"]),
                             (old["market_commit"], old["volatility_commit"], old["sealed"]))
            self.assertNotEqual(row["comparison_commit"], row["market_commit"])
            self.assertIn(row["comparison"], ("same-close", "next-close"))
            self.assertGreater(row["rows_replaced"], 0, row["date"])
            self.assertLessEqual(row["rows_replaced"], row["rows_compared"])
            self.assertLess(row["largest_relative_change"], self.audit["noise_limit"])

    def test_the_summary_follows_from_the_rows(self):
        for row in self.audit["rows"]:
            self.assertAlmostEqual(row["turnover"], turnover(row["sealed"], row["with_source_noise"]), places=12)
        for key, kinds in (("all", ("same-close", "next-close")), ("same_close", ("same-close",)), ("next_close", ("next-close",))):
            rows = [r for r in self.audit["rows"] if r["comparison"] in kinds]
            summary = self.audit[key]
            self.assertEqual(summary["days"], len(rows))
            self.assertEqual(summary["identical"], sum(r["turnover"] < 1e-9 for r in rows))
            self.assertEqual(summary["at_least_half"], sum(r["turnover"] >= 0.5 - 1e-9 for r in rows))
            if rows:
                self.assertAlmostEqual(summary["mean_turnover"], sum(r["turnover"] for r in rows) / len(rows), places=12)

    def test_the_verdict_quotes_the_audit(self):
        a, rows = self.audit, self.audit["rows"]
        self.assertEqual((a["all"]["days"], a["all"]["identical"], a["first_date"]), (38, 38, "2026-10-28"))
        replaced = [r["rows_replaced"] for r in rows]
        mantissa, exponent = f"{max(r['largest_relative_change'] for r in rows):.1e}".split("e")
        thousands = lambda n: f"{round(n / 1000)}.000"
        self.assertIn(f"que cambia entre {thousands(min(replaced))} y {thousands(max(replaced))} filas en como mucho un "
                      f"{mantissa.replace('.', ',')}e{int(exponent)}, deja igual las {a['all']['identical']} propuestas", self.verdict)
        self.assertIn("auditorias/ruido-fuente-propuesta-sellada-2026-12-24.json", self.verdict)
        backlog = (ROOT / "docs/pendientes.md").read_text(encoding="utf-8")
        self.assertIn(f"con la misma\n    semilla no cambia ninguna de las {a['all']['days']} propuestas selladas desde el\n    28-oct", backlog)


if __name__ == "__main__":
    unittest.main()
