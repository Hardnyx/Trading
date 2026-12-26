"""The unresolved allocation ranges of the engine's final choices are the archived run, and the verdict quotes them."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs/auditorias/rangos-sin-resolver-2026-12-24.json"
STABILITY = ROOT / "docs/auditorias/estabilidad-propuesta-sellada-2026-12-24.json"
WEB = ROOT / "docs/auditorias/estabilidad-propuesta-web-2026-12-24.json"


def turnover(a, b):
    x = {p["symbol"]: p["weight"] for p in a}
    y = {p["symbol"]: p["weight"] for p in b}
    return sum(abs(x.get(s, 0) - y.get(s, 0)) for s in set(x) | set(y)) / 2


def kinds():
    """ETF or stock by symbol, from the published universe: a spec with a CIK is a stock."""
    from scripts.refresh_data import ASSETS
    from scripts.universe import expanded_universe
    kind = {}
    for spec in ASSETS + expanded_universe():
        kind.setdefault(spec[0], "stock" if spec[3] else "etf")
    return kind


class UnresolvedRangesAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(AUDIT.read_text(encoding="utf-8"))
        cls.stability = json.loads(STABILITY.read_text(encoding="utf-8"))
        cls.web = json.loads(WEB.read_text(encoding="utf-8"))
        cls.verdict = (ROOT / "docs/conclusion-validacion-predictiva.md").read_text(encoding="utf-8")

    def test_it_is_the_seal_and_the_page_on_the_frozen_inputs(self):
        script = (ROOT / "scripts/unresolved_ranges_audit.mjs").read_text(encoding="utf-8")
        self.assertIn("composeMultiStart(market, preset.settings, preset.overrides, preset.rules, SEARCH)", script)
        self.assertIn("preset.settings.seed = record.model_settings.seed;", script)
        self.assertIn("pageDefaultProposal(market, volatility, pageDefaultRequest(market, volatility))", script)
        self.assertIn("record.market_sha256", script)
        self.assertEqual((self.audit["engine_version"], self.audit["search"]), (self.stability["engine_version"], self.stability["search"]))
        self.assertEqual([(r["date"], r["market_commit"], r["volatility_commit"]) for r in self.audit["rows"]],
                         [(r["date"], r["market_commit"], r["volatility_commit"]) for r in self.stability["rows"]])
        self.assertEqual(self.audit["sealed_reproduced"], self.audit["days"])
        for row, sealed, web in zip(self.audit["rows"], self.stability["rows"], self.web["rows"]):
            self.assertTrue(row["sealed"]["reproduced"])
            self.assertLess(turnover(row["sealed"]["positions"], sealed["sealed"]), 1e-9)
            self.assertLess(turnover(row["web"]["positions"], web["first_seed"]), 1e-9)

    def test_the_ranges_hold_the_chosen_portfolio(self):
        for row in self.audit["rows"]:
            for kind in ("sealed", "web"):
                result = row[kind]
                ranges = {r["symbol"]: (r["minimum"], r["maximum"]) for r in result["ranges"]}
                for p in result["positions"]:
                    low, high = ranges[p["symbol"]]
                    self.assertTrue(low - 1e-9 <= p["weight"] <= high + 1e-9, (row["date"], kind, p))
                held = {p["symbol"] for p in result["positions"]}
                for symbol, (low, high) in ranges.items():
                    self.assertLessEqual(low, high)
                    if symbol not in held:
                        self.assertEqual(low, 0)
                level = "high" if result["minimum_overlap"] >= .8 else "medium" if result["minimum_overlap"] >= .6 else "low"
                self.assertEqual(result["level"], level)
                if result["unresolved"] == 0:
                    self.assertEqual(result["minimum_overlap"], 1)
                    self.assertEqual(set(ranges), held)
                    self.assertTrue(all(low == high for low, high in ranges.values()))

    def test_the_summary_follows_from_the_rows(self):
        rows = self.audit["rows"]
        for kind in ("sealed", "web"):
            tally = self.audit[kind]
            self.assertEqual(tally["days"], len(rows))
            self.assertEqual(tally["levels"], {level: sum(r[kind]["level"] == level for r in rows) for level in ("high", "medium", "low")})
            self.assertEqual(tally["with_unresolved"], sum(r[kind]["unresolved"] > 0 for r in rows))
            self.assertEqual(tally["with_practical_ties"], sum(r[kind]["practical_ties"] > 0 for r in rows))
        self.assertEqual((self.audit["first_date"], self.audit["last_date"], self.audit["days"]),
                         (rows[0]["date"], rows[-1]["date"], len(rows)))

    def test_the_verdict_quotes_the_audit(self):
        rows, sealed, web = self.audit["rows"], self.audit["sealed"], self.audit["web"]
        counts = [r["sealed"]["unresolved"] for r in rows]
        finalists = {r["sealed"]["compared"] for r in rows}
        self.assertEqual(len(finalists), 1)
        self.assertEqual(sealed["with_unresolved"], len(rows))
        self.assertIn(f"en los {len(rows)} días dejó sin resolver entre {min(counts)} y {max(counts)} de sus {finalists.pop()} finalistas, "
                      f"y calificó su estabilidad de baja en {sealed['levels']['low']}", self.verdict)
        cash_only = sum(abs(r["sealed"]["minimum_overlap"] - 0.05) < 1e-9 for r in rows)
        self.assertIn(f"En {cash_only} días, alguna finalista sin resolver solo compartía con la elegida el 5 % de efectivo", self.verdict)
        last = rows[-1]
        self.assertEqual(last["date"], "2026-12-24")
        ranges = {r["symbol"]: (r["minimum"], r["maximum"]) for r in last["sealed"]["ranges"]}
        chosen = sorted(p["symbol"] for p in last["sealed"]["positions"] if p["symbol"] != "CASH")
        self.assertEqual(chosen, ["IGSB", "LQD", "SPY"])
        self.assertTrue(all(ranges[s] == (0, 0.35) for s in chosen))
        kind = kinds()
        others = [s for s in ranges if s not in chosen and s != "CASH"]
        funds, stocks = sum(kind[s] == "etf" for s in others), sum(kind[s] == "stock" for s in others)
        self.assertIn(f"El 24-dic, SPY, LQD e IGSB podían ir cada uno del 0 % al 35 %, y entre esas finalistas aparecían otros {funds} "
                      f"fondos y {stocks} acciones", self.verdict)
        self.assertIn("auditorias/rangos-sin-resolver-2026-12-24.json", self.verdict)
        medium = [r for r in rows if r["web"]["level"] == "medium"]
        self.assertEqual(len(medium), web["levels"]["medium"])
        floor = min(r["web"]["minimum_overlap"] for r in medium)
        self.assertEqual(round(floor * 100), 65)
        self.assertEqual([r["date"] for r in rows if r["web"]["level"] == "high"], ["2026-12-24"])
        self.assertIn(f"calificó su estabilidad de media en {len(medium)} días, con cada finalista sin resolver compartiendo al menos el "
                      f"{round(floor * 100)} % con la elegida, y de alta el 24-dic", self.verdict)


if __name__ == "__main__":
    unittest.main()
