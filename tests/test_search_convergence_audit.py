"""The search convergence audit is the archived run on the sealed inputs, and the backlog and verdict quote it."""
import json
import unittest
from itertools import combinations
from pathlib import Path

from test_convention_sensitivity_audit import flat, sealed_days, turnover

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs/auditorias/convergencia-busqueda-2026-12-24.json"
CAP_AUDIT = ROOT / "docs/auditorias/sensibilidad-topes-2026-12-24.json"


def dollars(value):
    sign = "−" if value < 0 else "+"
    return f"{sign}{abs(round(value)):,}".replace(",", ".") + " $"


class SearchConvergenceAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(AUDIT.read_text(encoding="utf-8"))
        cls.caps = json.loads(CAP_AUDIT.read_text(encoding="utf-8"))
        cls.selection = json.loads((ROOT / "docs/auditorias/eleccion-final-propuesta-sellada-2026-12-24.json").read_text(encoding="utf-8"))
        cls.backlog = flat((ROOT / "docs/pendientes.md").read_text(encoding="utf-8"))
        cls.verdict = flat((ROOT / "docs/conclusion-validacion-predictiva.md").read_text(encoding="utf-8"))

    def by_budget(self, budget):
        return [r for r in self.audit["runs"] if r["budget"] == budget]

    def test_it_is_the_grid_of_the_script_on_the_inputs_of_the_cap_audit(self):
        a = self.audit
        script = (ROOT / "scripts/search_convergence_audit.mjs").read_text(encoding="utf-8")
        self.assertIn("export const SEEDS = [20261024, 20261025, 20261026, 20261027];", script)
        self.assertIn("candidates_x4: { ...SEARCH, candidates: SEARCH.candidates * 4 },", script)
        self.assertIn("paths_x4: { ...SEARCH, paths: SEARCH.paths * 4 },", script)
        self.assertEqual(a["schema"], "search-convergence-v1")
        self.assertTrue(a["research_only"] and a["frozen_inputs"] and a["base_reproduces_sealed"])
        for key in ("engine_version", "date", "sealed", "seed", "market_commit", "market_sha256", "volatility_commit",
                    "volatility_sha256", "reference_search"):
            self.assertEqual(a[key], self.caps[key], key)
        self.assertEqual(a["budgets"], {"sealed": {"candidates": 300, "paths": 600, "finalPaths": 3000},
                                        "candidates_x4": {"candidates": 1200, "paths": 600, "finalPaths": 3000},
                                        "paths_x4": {"candidates": 300, "paths": 2400, "finalPaths": 3000}})
        self.assertEqual(a["seeds"], [20261024, 20261025, 20261026, 20261027])
        self.assertEqual({(r["budget"], r["seed"]) for r in a["runs"]}, {(b, s) for b in a["budgets"] for s in a["seeds"]})
        for budget in a["budgets"]:
            runs = self.by_budget(budget)
            turnovers = [turnover(x["positions"], y["positions"]) for x, y in combinations(runs, 2)]
            agree = a["agreement"][budget]
            self.assertEqual(agree["pairs"], len(turnovers))
            self.assertAlmostEqual(agree["mean_turnover"], sum(turnovers) / len(turnovers), places=12)
            self.assertAlmostEqual(agree["max_turnover"], max(turnovers), places=12)
            self.assertEqual(agree["identical_pairs"], sum(t < 1e-9 for t in turnovers))
            for r in runs:
                self.assertAlmostEqual(r["turnover_vs_sealed"], turnover(a["sealed"], r["positions"]), places=12)
                self.assertEqual(r["status"], "proposed")

    def test_the_final_choice_follows_its_own_rule(self):
        pairs = self.audit["final_choice"]["pairs"]
        distinct = []
        for r in self.audit["runs"]:
            if not any(turnover(d, r["positions"]) < 1e-9 for d in distinct):
                distinct.append(r["positions"])
        self.assertEqual(len(pairs), len(distinct) * (len(distinct) - 1) // 2)
        for c in pairs:
            regret, limit = c["second_regret"], c["indifference_dollars"]
            expected = "tie" if regret["upper"] <= limit else "unresolved" if regret["lower"] <= limit else "worse"
            self.assertEqual(c["verdict"], expected)
            self.assertAlmostEqual(c["turnover"], turnover(c["a"], c["b"]), places=12)

    def test_the_backlog_and_the_verdict_quote_it(self):
        a = self.audit
        sealed, bigger = self.by_budget("sealed"), [b for b in a["budgets"] if b != "sealed"]
        self.assertTrue(all(r["turnover_vs_sealed"] < 1e-9 for r in sealed))
        other = None
        for budget in bigger:
            moved = [r for r in self.by_budget(budget) if r["turnover_vs_sealed"] > 1e-9]
            self.assertEqual(len(moved), 1, budget)
            other = other or moved[0]["positions"]
            self.assertEqual(turnover(moved[0]["positions"], other), 0)
            self.assertGreater(a["agreement"][budget]["mean_turnover"], a["agreement"]["sealed"]["mean_turnover"])
        self.assertEqual(sealed_days(other, a["engine_version"], a["date"]), ["2026-12-21", "2026-12-23"])
        (choice,) = a["final_choice"]["pairs"]
        self.assertEqual((choice["verdict"], choice["capital"], choice["indifference_dollars"]), ("unresolved", 100000, 100))
        self.assertEqual(turnover(choice["a"], a["sealed"]), 0)
        self.assertEqual(turnover(choice["b"], other), 0)
        self.assertEqual(choice["leader"], "a")
        # The same pair on the same inputs is the 23-to-24-dic change of the final-choice audit: the same bounds.
        (row,) = [r for r in self.selection["rows"] if r["pair"] == "day-to-day" and r["date"] == a["date"]]
        previous = json.loads((ROOT / f"data/forecasts/{row['previous_date']}.json").read_text(encoding="utf-8"))["positions"]
        self.assertEqual(turnover(previous, other), 0)
        self.assertEqual((row["verdict"], row["leader"]), ("unresolved", "b"))
        for bound in ("gain", "lower", "upper"):
            self.assertAlmostEqual(row["second_regret"][bound], choice["second_regret"][bound], places=6)
        names = ", ".join(f"{p['symbol']} {round(p['weight'] * 100)} %" for p in other if p["symbol"] != "CASH")
        for phrase in (
            f"con {len(a['seeds'])} semillas y tres presupuestos fijados antes de correr: el sellado, cuatro veces las candidatas y "
            "cuatro veces las trayectorias de búsqueda.",
            f"Con el sellado, las {len(sealed)} semillas dan la sellada. Con cualquiera de los dos mayores, una de las {len(sealed)} da "
            f"{names} y efectivo 5 %, la propuesta sellada el 21 y el 23-dic: más presupuesto no hace que las semillas coincidan más.",
            f"pone primero la sellada, pero la pérdida de oportunidad de la otra va de {dollars(choice['second_regret']['lower'])} a "
            f"{dollars(choice['second_regret']['upper'])} sobre 100.000 $, con {round(choice['second_regret']['gain'])} $ como "
            "estimación central, y el umbral de indiferencia es de 100 $",
        ):
            self.assertIn(phrase, self.backlog)
        self.assertIn("Esa cartera, IGSB, TIP y SHV, es la sellada el 21 y el 23-dic, y también sale con una de cuatro semillas si la "
                      "búsqueda tiene cuatro veces más candidatas o trayectorias; con el presupuesto sellado, las cuatro dan la del 24-dic. "
                      "La elección final del motor no distingue las dos con esos datos", self.verdict)


if __name__ == "__main__":
    unittest.main()
