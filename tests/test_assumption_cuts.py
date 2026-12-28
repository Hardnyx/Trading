"""The assumption audits on the two month-end sessions sealed under the engine version of the 24-dic audits.

docs/pendientes.md items 12, 19, 20 and 22 asked for the same audits on other days, with several seeds per
variant. The days were fixed before running by a rule that needs no result: the month-end sessions sealed
under engine 0.35.0, 30-oct and 30-nov-2026. The grids, the budget and the four seeds are those of the 24-dic
audits. This checks that each archive is the computation on that day's sealed inputs and that its summaries
follow from its runs; the seed audit's own checks are in test_assumption_seed_audit.py.
"""
import json
import unittest
from pathlib import Path

from scripts.exchange_calendar import month_end_session
from test_cap_sensitivity_audit import turnover

ROOT = Path(__file__).resolve().parents[1]
DAYS = ("2026-10-30", "2026-11-30")
STABILITY = ROOT / "docs/auditorias/estabilidad-propuesta-sellada-2026-12-24.json"
# Each audit: its archive name, how a run names its variant, and that name for the unchanged assumptions.
AUDITS = {
    "caps": ("sensibilidad-topes", lambda r, a: (r["rule"], r["value"]), lambda a: (None, None), 16),
    "cash": ("sensibilidad-efectivo", lambda r, a: r["cash_yield"], lambda a: a["default_cash_yield"], 4),
    "withholding": ("sensibilidad-retencion", lambda r, a: r["withholding"], lambda a: a["default_withholding"], 4),
    "universe": ("sensibilidad-universo", lambda r, a: r["universe_limit"], lambda a: a["default_universe_limit"], 4),
    "conventions": ("sensibilidad-convenciones", lambda r, a: (r["convention"], r["value"]), lambda a: (None, None), 12),
}


def load(name, day):
    return json.loads((ROOT / f"docs/auditorias/{name}-{day}.json").read_text(encoding="utf-8"))


class MonthEndAudits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stability = json.loads(STABILITY.read_text(encoding="utf-8"))
        cls.reference = {mode: load(name, "2026-12-24") for mode, (name, *_rest) in AUDITS.items()}

    def test_the_days_are_the_month_end_sessions_sealed_under_that_engine(self):
        version = self.reference["caps"]["engine_version"]
        sealed = sorted(p.stem for p in (ROOT / "data/forecasts").glob("????-??-??.json")
                        if p.stem <= "2026-12-24" and json.loads(p.read_text(encoding="utf-8"))["engine_version"] == version)
        # The sealed days that are the last session of their month; December's is the first v3 cut, after these.
        self.assertEqual(tuple(day for day in sealed if month_end_session(day)), DAYS)

    def test_each_archive_is_the_computation_on_the_sealed_inputs_of_its_day(self):
        for day in DAYS:
            seal = json.loads((ROOT / f"data/forecasts/{day}.json").read_text(encoding="utf-8"))
            row = next(r for r in self.stability["rows"] if r["date"] == day)
            for mode, (name, key, default, variants) in AUDITS.items():
                a, ref = load(name, day), self.reference[mode]
                what = f"{day} {mode}"
                self.assertEqual(a["schema"], ref["schema"], what)
                self.assertTrue(a["research_only"] and a["frozen_inputs"], what)
                self.assertEqual((a["date"], a["engine_version"]), (day, ref["engine_version"]), what)
                # The stability audit's own test checks these commits against the SHA-256 the seal recorded.
                self.assertEqual((a["market_commit"], a["volatility_commit"]), (row["market_commit"], row["volatility_commit"]), what)
                self.assertEqual((a["market_sha256"], a["volatility_sha256"], a["seed"]),
                                 (seal["market_sha256"], seal["volatility_sha256"], seal["model_settings"]["seed"]), what)
                self.assertEqual(turnover(a["sealed"], seal["positions"]), 0, what)
                # The same request, search and grid as on 24-dic.
                for field in ("reference_search", "reference_request"):
                    self.assertEqual(a[field], ref[field], f"{what} {field}")
                for field in ("default_caps", "steps", "cash_yields", "withholdings", "universe_limits", "defaults", "grids"):
                    if field in ref:
                        self.assertEqual(a[field], ref[field], f"{what} {field}")

    def test_the_grid_is_complete_and_the_control_reproduces_the_seal(self):
        for day in DAYS:
            for mode, (name, key, default, variants) in AUDITS.items():
                a, ref = load(name, day), self.reference[mode]
                what = f"{day} {mode}"
                for kind in ("reference", "web-default"):
                    mine = [key(r, a) for r in a["runs"] if r["kind"] == kind]
                    expected = [key(r, ref) for r in ref["runs"] if r["kind"] == kind]
                    self.assertEqual(sorted(map(str, mine)), sorted(map(str, expected)), f"{what} {kind}")
                    self.assertEqual(len(mine), variants + 1, f"{what} {kind}")
                    self.assertEqual(mine.count(default(a)), 1, f"{what} {kind}")
                base = next(r for r in a["runs"] if r["kind"] == "reference" and key(r, a) == default(a))
                self.assertTrue(a["base_reproduces_sealed"], what)
                self.assertEqual(turnover(base["positions"], a["sealed"]), 0, what)

    def test_each_turnover_follows_from_the_runs(self):
        for day in DAYS:
            for mode, (name, key, default, variants) in AUDITS.items():
                a = load(name, day)
                for kind in ("reference", "web-default"):
                    base = next(r for r in a["runs"] if r["kind"] == kind and key(r, a) == default(a))
                    for r in (r for r in a["runs"] if r["kind"] == kind):
                        self.assertAlmostEqual(r["turnover_vs_base"], turnover(base["positions"], r["positions"]), places=12)
                        self.assertAlmostEqual(sum(p["weight"] for p in r["positions"]), 1, places=9)
                if mode in ("caps", "conventions"):
                    for kind, field in (("reference", "reference"), ("web-default", "web")):
                        moved = [r for r in a["runs"] if r["kind"] == kind and key(r, a) != default(a)]
                        self.assertEqual(a[field]["variants"], len(moved), f"{day} {mode} {kind}")
                        self.assertEqual(a[field]["changed"], sum(r["turnover_vs_base"] > 1e-9 for r in moved), f"{day} {mode} {kind}")


if __name__ == "__main__":
    unittest.main()
