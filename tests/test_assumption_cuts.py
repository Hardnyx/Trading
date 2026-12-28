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
from test_assumption_seed_audit import portfolio_key
from test_cap_sensitivity_audit import flat, subprocess_show, turnover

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


def weights(positions):
    return sorted(((p["symbol"], round(p["weight"] * 100)) for p in positions), key=lambda x: (-x[1], x[0]))


class Quoted(unittest.TestCase):
    """What the backlog and the verdict say about the two days, recomputed from the archives."""

    @classmethod
    def setUpClass(cls):
        cls.seeds = {day: load("semillas-supuestos", day) for day in ("2026-12-24",) + DAYS}
        cls.oct, cls.nov = (cls.seeds[day] for day in DAYS)
        cls.backlog = flat((ROOT / "docs/pendientes.md").read_text(encoding="utf-8"))
        cls.verdict = flat((ROOT / "docs/conclusion-validacion-predictiva.md").read_text(encoding="utf-8"))

    def variant(self, day, mode, rule, value):
        return next(v for v in self.seeds[day]["variants"] if (v["mode"], v["rule"], v["value"]) == (mode, rule, value))

    @staticmethod
    def moved(audit, mode=None):
        return [v for v in audit["variants"] if v["mode"] != "base" and mode in (None, v["mode"])]

    def other_bases(self):
        """The 30-nov portfolios of the other three seeds with nothing moved."""
        return {portfolio_key(r["positions"]) for r in self.nov["variants"][0]["runs"][1:]}

    def web_moved(self, day):
        return sorted((name, r.get("rule"), r.get("value"), round(r["turnover_vs_base"] * 100))
                      for name, *_rest in AUDITS.values() for r in load(name, day)["runs"]
                      if r["kind"] == "web-default" and r["turnover_vs_base"] > 1e-9)

    def test_the_two_days_one_the_seeds_agree_on_and_one_they_do_not(self):
        self.assertTrue(self.oct["base_reproduces_sealed_every_seed"])
        self.assertFalse(self.nov["base_reproduces_sealed_every_seed"])
        bases = self.nov["variants"][0]["runs"]
        lqd_spy = [("LQD", 35), ("SPY", 35)]
        self.assertEqual([weights(r["positions"]) for r in bases[1:]],
                         [lqd_spy + [("TIP", 25), ("CASH", 5)], lqd_spy + [("IGSB", 25), ("CASH", 5)], lqd_spy + [("TIP", 25), ("CASH", 5)]])
        self.assertEqual(sorted({round(r["turnover_vs_sealed"] * 100) for r in bases[1:]}), [60, 85])
        self.assertIn("El 30-nov, sin mover nada, las otras tres dan LQD 35 %, SPY 35 % y TIP 25 % o IGSB 25 %, con efectivo 5 %, y "
                      "cambian el 85 % o el 60 % de la sellada.", self.backlog)
        # The 30-oct seal is the 24-dic one.
        self.assertEqual(turnover(self.oct["sealed"], self.seeds["2026-12-24"]["sealed"]), 0)
        self.assertIn("el 30-oct, en que las cuatro dan la sellada, y el 30-nov, en que no. El 30-oct la sellada es la del 24-dic", self.backlog)

    def test_the_backlog_quotes_both_days_and_the_six_variants_of_all_three(self):
        o, n = self.oct["summary"]["overall"], self.nov["summary"]["overall"]
        self.assertEqual(n["sealed_seed_moved"], n["variants"])
        toward = sum(portfolio_key(v["runs"][0]["positions"]) in self.other_bases() for v in self.moved(self.nov))
        self.assertIn(
            f"El 30-oct, en que las cuatro semillas dan la sellada sin mover nada, la cambian con su semilla {o['sealed_seed_moved']} de "
            f"las {o['variants']} variantes, {o['moved_every_seed']} con las cuatro, y otra semilla cambia {o['kept_moved_by_another_seed']} "
            f"de las {o['kept_by_sealed_seed']} restantes. El 30-nov las otras tres ya dan otras carteras sin mover nada, y las "
            f"{n['variants']} la cambian con su semilla, {toward} hacia una de esas carteras; frente a la corrida sin cambios de cada "
            f"semilla, solo {n['moved_every_seed']} la cambian con las cuatro, y en {n['moved_only_to_base_portfolios']} las cuatro dan "
            "solo carteras que alguna semilla ya da sin mover nada.", self.backlog)
        size = lambda audit: [v["value"] for v in self.moved(audit, "universe") if v["moved_by"] == "every_seed"]
        self.assertEqual((size(self.oct), size(self.nov)), ([20, 50], []))
        self.assertIn("Estudiar 20 o 50 activos la cambia el 30-oct con las cuatro semillas; el 30-nov, ningún tamaño.", self.backlog)
        every = lambda audit: [(v["mode"], v["rule"], v["value"]) for v in self.moved(audit) if v["moved_by"] == "every_seed"]
        six = [k for k in every(self.seeds["2026-12-24"]) if all(k in every(self.seeds[day]) for day in DAYS)]
        self.assertEqual(six, [("caps", "maxGlobal", 0.25), ("caps", "maxGlobal", 0.3), ("cash", "cashYield", 0.04),
                               ("withholding", "dividendWithholding", 0.15), ("conventions", "priorReturn", 0.04),
                               ("conventions", "reratingHalfLife", 5)])
        for k in six:
            found = [{portfolio_key(r["positions"]) for r in self.variant(day, *k)["runs"]} for day in self.seeds]
            self.assertEqual(set.intersection(*found), set(), k)
        listed = ("el tope por fondo en 25 % o 30 %, el efectivo al 4 %, la retención del 15 %, el prior al 4 % y la vida media de "
                  "5 años")
        self.assertIn(f"Seis variantes la cambian con las cuatro semillas los tres días: {listed}; ninguna da una misma cartera los "
                      "tres días", self.backlog)
        self.assertIn(f"solo seis variantes la cambian con las cuatro semillas los tres días: {listed}, y ninguna da una misma cartera "
                      f"los tres días. El 30-nov, en que otras tres semillas ya dan otras carteras sin mover nada, {toward} de las "
                      f"{n['variants']} variantes llevan la sellada a una de ellas", self.verdict)
        for text in (self.backlog, self.verdict):
            for day in DAYS:
                self.assertIn(f"(auditorias/semillas-supuestos-{day}.json)", text)

    def test_item_22_caps_and_cash(self):
        caps = self.moved(self.oct, "caps")
        tight = [v for v in caps if v["sealed_seed_moved"]]
        self.assertEqual([(v["rule"], v["value"], v["moved_by"], v["distinct_portfolios"]) for v in tight],
                         [("maxGlobal", 0.25, "every_seed", 4), ("maxGlobal", 0.3, "every_seed", 4)])
        others = [r for v in caps if not v["sealed_seed_moved"] for r in v["runs"][1:]]
        kept = sum(r["turnover_vs_sealed"] < 1e-9 for r in others)
        self.assertIn(f"solo la cambia el tope por fondo en 25 % o 30 %, con las cuatro semillas y otra cartera con cada una; los otros "
                      f"{len(caps) - len(tight)} topes la dejan igual con su semilla, y con las otras tres, en {kept} de {len(others)} "
                      "corridas.", self.backlog)
        caps = self.moved(self.nov, "caps")
        toward = sum(portfolio_key(v["runs"][0]["positions"]) in self.other_bases() for v in caps)
        self.assertTrue(all(v["sealed_seed_moved"] for v in caps))
        self.assertEqual([(v["rule"], v["value"]) for v in caps if v["moved_by"] == "every_seed"], [("maxGlobal", 0.25), ("maxGlobal", 0.3)])
        self.assertIn(f"Ese día los {len(caps)} topes la cambian con su semilla, {toward} hacia una de esas carteras; frente a la corrida "
                      "sin cambios de cada semilla, solo el tope por fondo en 25 % o 30 % la cambia con las cuatro.", self.backlog)
        # Cash at 4 %: every seed, 30 % left in cash, and the 3-month bill of each day's sealed market.
        left = {"2026-10-30": [("IGSB", 35), ("TIP", 35), ("CASH", 30)], "2026-11-30": [("IGSB", 35), ("SHY", 35), ("CASH", 30)]}
        rates = []
        for day in DAYS:
            v = self.variant(day, "cash", "cashYield", 0.04)
            self.assertEqual(v["moved_by"], "every_seed", day)
            self.assertTrue(all(weights(r["positions"]) == left[day] for r in v["runs"]), day)
            market = json.loads(subprocess_show(self.seeds[day]["market_commit"]))
            rate = next(r for r in market["macro"] if r["id"] == "DGS3MO")
            self.assertEqual(rate["date"], day)
            self.assertGreater(rate["value"] / 100, 0.04)
            rates.append(f"{rate['value']:.2f}".replace(".", ","))
        self.assertIn(f"El efectivo al 4 %, menos de lo que rendían las letras a tres meses ({rates[0]} % y {rates[1]} %), la cambia los "
                      "dos días con las cuatro semillas y deja un 30 % sin invertir: IGSB 35 % y TIP 35 % el 30-oct, e IGSB 35 % y SHY 35 % "
                      "el 30-nov.", self.backlog)
        low = (0.01, 0.02, 0.03)
        self.assertTrue(all(self.variant("2026-10-30", "cash", "cashYield", y)["moved_by"] == "no_seed" for y in low))
        self.assertTrue(all((self.variant("2026-11-30", "cash", "cashYield", y)["seeds_moved"],
                             self.variant("2026-11-30", "cash", "cashYield", y)["sealed_seed_moved"]) == (1, True) for y in low))
        self.assertIn("Del 1 % al 3 % no la cambia el 30-oct con ninguna semilla, y el 30-nov solo con la sellada.", self.backlog)
        # The page's default proposal, one seed: only the per-fund cap, on both days.
        for day in DAYS:
            self.assertEqual(self.web_moved(day), [("sensibilidad-topes", "maxGlobal", 0.25, 45), ("sensibilidad-topes", "maxGlobal", 0.3, 30)])
        self.assertIn("La de la web, con una semilla, cambia los dos días solo con el tope por fondo en 25 % o 30 %, un 45 % y un 30 %",
                      self.backlog)
        self.assertIn("El 30-oct y el 30-nov, con una semilla, también cambia solo con el tope por fondo en 25 % o 30 %.", self.verdict)
        self.assertIn("**Falta:** que el propietario confirme los topes y el rendimiento del efectivo o una validación de cada uno. Tres "
                      "días y cuatro semillas describen cuánto mueve cada supuesto la propuesta; no dicen qué valor es el correcto.",
                      self.backlog)

    def test_item_19_withholding(self):
        swapped = sorted([("TIP", w) if s == "IGSB" else (s, w) for s, w in weights(self.oct["sealed"])], key=lambda x: (-x[1], x[0]))
        for x in (0.1, 0.15, 0.2, 0.3):
            v = self.variant("2026-10-30", "withholding", "dividendWithholding", x)
            self.assertEqual((v["moved_by"], v["distinct_portfolios"]), ("every_seed", 1), x)
            expected = swapped if x < 0.3 else [("AGG", 35), ("SPY", 35), ("LQD", 25), ("CASH", 5)]
            self.assertTrue(all(weights(r["positions"]) == expected for r in v["runs"]), x)
            self.assertEqual({round(r["turnover_vs_seed_base"] * 100) for r in v["runs"]}, {25 if x < 0.3 else 35}, x)
        nov = self.moved(self.nov, "withholding")
        self.assertEqual([(v["value"], v["distinct_portfolios"]) for v in nov if v["moved_by"] == "every_seed"], [(0.15, 3)])
        for day in DAYS:
            self.assertFalse([m for m in self.web_moved(day) if m[0] == "sensibilidad-retencion"], day)
        self.assertIn("los cuatro tipos la cambian con las cuatro semillas, cada uno a una sola cartera: con el 10 %, 15 % o 20 %, TIP "
                      "sustituye a IGSB, un 25 % de la cartera, y con el 30 % sale AGG 35 %, SPY 35 %, LQD 25 % y efectivo 5 %, un 35 %. "
                      "El 30-nov, en que las otras semillas ya dan otra cartera sin mover nada, solo el 15 % la cambia con las cuatro, "
                      "cada una frente a su corrida sin cambios, y a tres carteras distintas. La de la web, con una semilla, sale igual "
                      "con los cuatro los dos días", self.backlog)

    def test_item_12_conventions(self):
        conv = self.moved(self.oct, "conventions")
        every = [(v["rule"], v["value"]) for v in conv if v["moved_by"] == "every_seed"]
        self.assertEqual((sum(v["sealed_seed_moved"] for v in conv), len(conv)), (7, 12))
        self.assertEqual(every, [("priorReturn", 0.04), ("confidence", 0.7), ("confidence", 0.8), ("reratingHalfLife", 5)])
        trio = [("IGSB", 35), ("SGOV", 35), ("TIP", 25), ("CASH", 5)]
        swapped = sorted([("TIP", w) if s == "IGSB" else (s, w) for s, w in weights(self.oct["sealed"])], key=lambda x: (-x[1], x[0]))
        for rule, value in every:
            expected = trio if rule == "priorReturn" else swapped
            self.assertTrue(all(weights(r["positions"]) == expected for r in self.variant("2026-10-30", "conventions", rule, value)["runs"]))
        late = [(v["rule"], v["value"]) for v in self.moved(self.nov, "conventions") if v["moved_by"] == "every_seed"]
        self.assertEqual(late, [("priorReturn", 0.04), ("priorReturn", 0.05), ("reratingHalfLife", 5)])
        for rule, value in late:
            self.assertTrue(all(weights(r["positions"]) == trio for r in self.variant("2026-11-30", "conventions", rule, value)["runs"]))
        for day in DAYS:
            self.assertEqual(load("sensibilidad-convenciones", day)["web"]["changed"], 0, day)
        self.assertIn("la cambian con su semilla 7 de los 12, y 4 con las cuatro: el prior al 4 %, a IGSB 35 %, SGOV 35 %, TIP 25 % y "
                      "efectivo 5 %, y la confianza en 0,7 u 0,8 y la vida media de 5 años, que ponen TIP en vez de IGSB. El 30-nov, en "
                      "que las otras semillas ya dan otra cartera sin mover nada, solo la cambian con las cuatro, cada una frente a su "
                      "corrida sin cambios, el prior al 4 % o 5 % y la vida media de 5 años, las tres a esa cartera de IGSB, SGOV y TIP. "
                      "La de la web, con una semilla, sale igual con los 12 los dos días", self.backlog)
        self.assertIn("**Falta:** medir el error de cada convención con datos fechados. 13.", self.backlog)


if __name__ == "__main__":
    unittest.main()
