"""The engine's own final choice on the pairs of the stability audit is the archived run, and the verdict quotes it."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs/auditorias/eleccion-final-propuesta-sellada-2026-12-24.json"
STABILITY = ROOT / "docs/auditorias/estabilidad-propuesta-sellada-2026-12-24.json"
SAME = 1e-6


def turnover(a, b):
    x = {p["symbol"]: p["weight"] for p in a}
    y = {p["symbol"]: p["weight"] for p in b}
    return sum(abs(x.get(s, 0) - y.get(s, 0)) for s in set(x) | set(y)) / 2


def median(values):
    v = sorted(values)
    m = len(v) // 2
    return v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2


def percent(dollars, capital):
    """Share of capital with one decimal and a decimal comma, signed when negative."""
    return f"{dollars / capital * 100:.1f}".replace(".", ",").replace("-", "−")


class SealSelectionAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(AUDIT.read_text(encoding="utf-8"))
        cls.stability = json.loads(STABILITY.read_text(encoding="utf-8"))
        cls.verdict = (ROOT / "docs/conclusion-validacion-predictiva.md").read_text(encoding="utf-8")
        cls.script = (ROOT / "scripts/seal_selection_audit.mjs").read_text(encoding="utf-8")

    def test_it_is_the_engine_final_choice_with_the_seal_paths(self):
        self.assertIn("selectReliableCandidate(x, [a, b], { paths: SELECTION_PATHS, validWeights, starts: 2 })", self.script)
        self.assertIn("export const SELECTION_PATHS = 1000;", self.script)
        # The seal's final choice gets max(100, min(1000, finalPaths)) paths, and the seal searches with finalPaths 3000.
        composer = (ROOT / "dist/assets/js/composer.mjs").read_text(encoding="utf-8")
        self.assertIn("const x=inputs, count=Math.max(100,Math.min(1000,paths));", composer)
        self.assertIn("selection=selectReliableCandidate(x,candidates,{paths:count,validWeights,starts:proposals.length});", composer)
        self.assertEqual(self.stability["search"]["finalPaths"], 3000)
        # Its decision paths do not depend on the search seed.
        selection = (ROOT / "dist/assets/js/reliable-selection.mjs").read_text(encoding="utf-8")
        self.assertIn("generatePaths(altered,100,DECISION_EXPERIMENT_SEEDS.screen,12)", selection)
        self.assertIn("generatePaths(altered,paths,DECISION_EXPERIMENT_SEEDS.selection,52)", selection)
        self.assertIn("const audit=reviewRobustDecision(x,chosen.positions,{paths,validWeights});", selection)
        robust = (ROOT / "dist/assets/js/robust-decision.mjs").read_text(encoding="utf-8")
        self.assertIn("const verificationSeed = seed ?? DECISION_EXPERIMENT_SEEDS.confirmation;", robust)
        self.assertEqual(self.audit["final_choice"]["decision_seeds"], {"screen": 0x31b749a5, "selection": 0x2545f491, "confirmation": 0x79bdf135})
        self.assertEqual((self.audit["final_choice"]["paths"], self.audit["engine_version"]), (1000, self.stability["engine_version"]))
        self.assertIn("record.market_sha256", self.script)
        self.assertIn("record.volatility_sha256", self.script)

    def test_the_pairs_are_every_change_of_the_stability_audit(self):
        rows = self.stability["rows"]
        same = [(r["date"], r["sealed"], r["second_seed"]) for r in rows if turnover(r["rerun_sealed_seed"], r["second_seed"]) > SAME]
        daily = [(b["date"], a["date"], a["sealed"], b["sealed"]) for a, b in zip(rows, rows[1:]) if turnover(a["sealed"], b["sealed"]) > SAME]
        got_same = [r for r in self.audit["rows"] if r["pair"] == "same-day"]
        got_daily = [r for r in self.audit["rows"] if r["pair"] == "day-to-day"]
        self.assertEqual([r["date"] for r in got_same], [d for d, _, _ in same])
        self.assertEqual([(r["date"], r["previous_date"]) for r in got_daily], [(d, p) for d, p, _, _ in daily])
        self.assertEqual((len(same), len(daily)), (20, 26))
        self.assertEqual((self.audit["identical_same_day"], self.audit["identical_day_to_day"]), (len(rows) - 20, len(rows) - 1 - 26))
        self.assertEqual((self.audit["days"], self.audit["first_date"], self.audit["last_date"]), (len(rows), rows[0]["date"], rows[-1]["date"]))

    def test_each_verdict_follows_from_the_regret_bounds(self):
        for row in self.audit["rows"]:
            a, b, indifference = row["a"], row["b"], row["indifference_dollars"]
            self.assertEqual((row["capital"], indifference), (100000, 100))
            if "excluded" in a or "excluded" in b:
                self.assertEqual(row["verdict"], "not_comparable")
                self.assertEqual(row["missing"], [k for k in ("a", "b") if "excluded" in row[k]])
                continue
            self.assertTrue(a["feasible"] and b["feasible"], row["date"])
            self.assertNotEqual(a["leader"], b["leader"])
            leader, second = (a, b) if a["leader"] else (b, a)
            # Against itself the point and upper loss are zero; cross-model pairs can push the lower bound below zero.
            self.assertEqual((leader["regret"]["gain"], leader["regret"]["upper"]), (0, 0))
            self.assertLessEqual(leader["regret"]["lower"], 0)
            self.assertGreaterEqual(leader["worst_certainty_equivalent"], second["worst_certainty_equivalent"])
            expected = "tie" if second["regret"]["upper"] <= indifference else "unresolved" if second["regret"]["lower"] <= indifference else "worse"
            self.assertEqual(row["verdict"], expected, row["date"])
            self.assertEqual(row["second_regret"], second["regret"])

    def test_the_exclusions_name_positions_of_the_previous_day(self):
        excluded = [r for r in self.audit["rows"] if r["verdict"] == "not_comparable"]
        previous = {r["date"]: r["sealed"] for r in self.stability["rows"]}
        for row in excluded:
            self.assertEqual((row["pair"], row["missing"]), ("day-to-day", ["a"]))
            held = {p["symbol"] for p in previous[row["previous_date"]]}
            reason = row["a"]["excluded"]
            self.assertIn(reason["reason"], {"absent_from_universe", "not_buyable"})
            self.assertTrue(set(reason["symbols"]) <= held and reason["symbols"])
            self.assertEqual(row["simulated_assets"], 40)
        self.assertEqual(sorted(r["a"]["excluded"]["reason"] for r in excluded), ["absent_from_universe"] * 4 + ["not_buyable"])
        self.assertEqual([r["a"]["excluded"]["symbols"] for r in excluded if r["a"]["excluded"]["reason"] == "not_buyable"], [["SPY"]])

    def test_the_summary_follows_from_the_rows(self):
        for pair, key, a, b in (("same-day", "same_day", "sealed", "second_seed"), ("day-to-day", "day_to_day", "yesterday", "today")):
            rows = [r for r in self.audit["rows"] if r["pair"] == pair]
            tally = self.audit[key]
            self.assertEqual(tally["compared"], len(rows))
            self.assertEqual(tally["tie"], sum(r["verdict"] == "tie" for r in rows))
            self.assertEqual(tally["unresolved"], sum(r["verdict"] == "unresolved" for r in rows))
            self.assertEqual(tally[f"{a}_worse"], sum(r["verdict"] == "worse" and r["leader"] == "b" for r in rows))
            self.assertEqual(tally[f"{b}_worse"], sum(r["verdict"] == "worse" and r["leader"] == "a" for r in rows))
            self.assertEqual(tally[f"{a}_not_admissible"], sum(r["verdict"] == "not_comparable" and "a" in r["missing"] for r in rows))
            regrets = [r["second_regret"] for r in rows if r.get("second_regret")]
            for field, name in (("gain", "median_gain"), ("lower", "median_lower"), ("upper", "median_upper")):
                self.assertAlmostEqual(tally["second_regret_dollars"][name], median([g[field] for g in regrets]), places=9)
        self.assertEqual((self.audit["same_day"]["unresolved"], self.audit["same_day"]["compared"]), (20, 20))
        self.assertEqual((self.audit["day_to_day"]["unresolved"], self.audit["day_to_day"]["yesterday_not_admissible"]), (21, 5))
        self.assertEqual(self.audit["day_to_day"]["not_admissible_reasons"], {"absent_from_universe": 4, "not_buyable": 1})
        for key in ("same_day", "day_to_day"):
            worse = [k for k in self.audit[key] if k.endswith("_worse") or k.endswith("_infeasible")]
            self.assertEqual([self.audit[key][k] for k in worse], [0] * len(worse))

    def test_the_verdict_quotes_the_audit(self):
        same, daily = self.audit["same_day"], self.audit["day_to_day"]
        m = same["second_regret_dollars"]
        self.assertIn(f"esa elección final no sabe cuál es mejor en ninguno de los {same['compared']} días en que difieren: estima entre "
                      f"ellas una diferencia mediana del {percent(m['median_gain'], 100000)} % del capital en un año, con un margen de "
                      f"{percent(m['median_lower'], 100000)} % a +{percent(m['median_upper'], 100000)} %", self.verdict)
        changes = daily["compared"]
        self.assertIn(f"De los {changes} cambios de un día a otro, {daily['unresolved']} no los pedían los datos nuevos", self.verdict)
        reasons = daily["not_admissible_reasons"]
        self.assertIn(f"En {reasons['absent_from_universe']}, un activo de la víspera dejó de estar entre los 40 que el motor estudia ese "
                      f"día, y en {reasons['not_buyable']} SPY no se podía comprar. En ninguno era la de la víspera claramente peor", self.verdict)
        self.assertIn("auditorias/eleccion-final-propuesta-sellada-2026-12-24.json", self.verdict)
        self.assertIn("La semilla solo cambia los candidatos que encuentra la búsqueda: la elección final entre ellos usa siempre las mismas "
                      "trayectorias", self.verdict)
        self.assertNotIn("La semilla fija a la vez los candidatos y las trayectorias simuladas", self.verdict)
        summary = self.verdict.split("## Historia")[0]
        self.assertIn(f"en {daily['unresolved']} de sus {changes} cambios el propio motor no distinguía la cartera nueva de la anterior", summary)
        self.assertTrue(re.search(r"\b40\b", self.verdict))


if __name__ == "__main__":
    unittest.main()
