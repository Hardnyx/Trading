"""The assumption seed audit is the archived run on the sealed inputs, and the backlog and verdict quote it."""
import json
import unittest
from pathlib import Path

from test_convention_sensitivity_audit import flat, turnover

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs/auditorias/semillas-supuestos-2026-12-24.json"
# The 24-dic audit, then the two month-end sessions sealed under the same engine version, chosen before running.
DAYS = ("2026-12-24", "2026-10-30", "2026-11-30")
COMPARED = "each seed's run of the unchanged assumptions; those runs with the sealed proposal"
ARCHIVES = {"caps": "sensibilidad-topes", "cash": "sensibilidad-efectivo", "withholding": "sensibilidad-retencion",
            "universe": "sensibilidad-universo", "conventions": "sensibilidad-convenciones"}
DEFAULTS = {"cash": "default_cash_yield", "withholding": "default_withholding", "universe": "default_universe_limit"}
FIELDS = {"cash": ("cashYield", "cash_yield"), "withholding": ("dividendWithholding", "withholding"),
          "universe": ("compositionUniverseLimit", "universe_limit")}


def load(name, day="2026-12-24"):
    return json.loads((ROOT / f"docs/auditorias/{name}-{day}.json").read_text(encoding="utf-8"))


def available():
    return [day for day in DAYS if (ROOT / f"docs/auditorias/semillas-supuestos-{day}.json").exists()]


def classification(runs, references, bases):
    """What the audit records for a variant, recomputed: each seed against its reference, and the portfolios no base gives."""
    moved = [turnover(ref, r["positions"]) > 1e-9 for r, ref in zip(runs, references, strict=True)]
    found, known = {portfolio_key(r["positions"]) for r in runs}, {portfolio_key(b) for b in bases}
    return {"seeds_moved": sum(moved), "seeds": len(runs), "sealed_seed_moved": moved[0], "distinct_portfolios": len(found),
            "portfolios_no_base_gives": len(found - known),
            "moved_by": "every_seed" if all(moved) else "some_seeds" if any(moved) else "no_seed"}


def archived_key(mode, run, archive):
    """How each of the five audits names a variant, as (rule, value); the unchanged assumptions are (None, None)."""
    if mode == "caps":
        return run["rule"], run["value"]
    if mode == "conventions":
        return run["convention"], run["value"]
    rule, field = FIELDS[mode]
    return (None, None) if run[field] == archive[DEFAULTS[mode]] else (rule, run[field])


def portfolio_key(positions):
    return tuple(sorted((p["symbol"], round(p["weight"] * 1e6)) for p in positions))


class AssumptionSeedAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(AUDIT.read_text(encoding="utf-8"))
        cls.archives = {mode: load(name) for mode, name in ARCHIVES.items()}
        cls.convergence = load("convergencia-busqueda")
        cls.backlog = flat((ROOT / "docs/pendientes.md").read_text(encoding="utf-8"))
        cls.verdict = flat((ROOT / "docs/conclusion-validacion-predictiva.md").read_text(encoding="utf-8"))
        cls.moved = [v for v in cls.audit["variants"] if v["mode"] != "base"]

    def test_it_repeats_every_variant_of_the_five_audits_on_their_inputs_with_the_convergence_seeds(self):
        days = available()
        self.assertIn("2026-12-24", days)
        for day in days:
            a = load("semillas-supuestos", day)
            self.assertEqual(a["schema"], "assumption-seed-v2", day)
            self.assertEqual(a["compared_with"], COMPARED)
            self.assertTrue(a["research_only"] and a["frozen_inputs"])
            # The seeds and the budget are the 24-dic convergence audit's on every day.
            self.assertEqual(a["seeds"], self.convergence["seeds"])
            self.assertEqual(a["search"], self.convergence["budgets"]["sealed"])
            self.assertEqual((a["date"], a["seed"]), (day, self.convergence["seeds"][0]))
            for mode, name in ARCHIVES.items():
                archive = load(name, day)
                self.assertEqual(a["archives"][mode], f"docs/auditorias/{name}-{day}.json")
                self.assertTrue(archive["base_reproduces_sealed"], f"{day} {mode}")
                for key in ("engine_version", "date", "sealed", "seed", "market_commit", "market_sha256", "volatility_commit",
                            "volatility_sha256", "reference_search"):
                    self.assertEqual(a[key], archive[key], f"{day} {mode} {key}")
                runs = {archived_key(mode, r, archive): r for r in archive["runs"] if r["kind"] == "reference"}
                mine = [v for v in a["variants"] if v["mode"] == mode]
                self.assertEqual({(v["rule"], v["value"]) for v in mine}, set(runs) - {(None, None)})
                for v in mine:
                    first = v["runs"][0]
                    self.assertEqual((first["seed"], first["source"]), (a["seed"], "archive"))
                    self.assertEqual(first["positions"], runs[(v["rule"], v["value"])]["positions"])
            self.assertEqual(len([v for v in a["variants"] if v["mode"] != "base"]), 40)
            self.assertEqual([v["mode"] for v in a["variants"]][0], "base")

    def test_each_classification_follows_from_its_runs(self):
        for day in available():
            a = load("semillas-supuestos", day)
            sealed, moved_list = a["sealed"], [v for v in a["variants"] if v["mode"] != "base"]
            bases = [r["positions"] for r in a["variants"][0]["runs"]]
            for v in a["variants"]:
                self.assertEqual([r["seed"] for r in v["runs"]], a["seeds"])
                self.assertEqual([r["source"] for r in v["runs"]], ["archive", "run", "run", "run"])
                for r, base in zip(v["runs"], bases, strict=True):
                    self.assertAlmostEqual(r["turnover_vs_sealed"], turnover(sealed, r["positions"]), places=12)
                    self.assertAlmostEqual(r["turnover_vs_seed_base"], turnover(base, r["positions"]), places=12)
                # The unchanged assumptions against the sealed proposal; each variant against each seed's unchanged run.
                references = [sealed] * 4 if v["mode"] == "base" else bases
                recorded = {k: v[k] for k in ("seeds_moved", "seeds", "sealed_seed_moved", "distinct_portfolios",
                                              "portfolios_no_base_gives", "moved_by")}
                self.assertEqual(recorded, classification(v["runs"], references, bases), f"{day} {v['mode']} {v['rule']} {v['value']}")
            summary = a["summary"]["overall"]
            self.assertEqual(summary["variants"], 40)
            self.assertEqual(summary["sealed_seed_moved"], sum(v["sealed_seed_moved"] for v in moved_list))
            self.assertEqual(summary["moved_every_seed"], sum(v["sealed_seed_moved"] and v["moved_by"] == "every_seed" for v in moved_list))
            self.assertEqual(summary["moved_some_seeds"], sum(v["sealed_seed_moved"] and v["moved_by"] == "some_seeds" for v in moved_list))
            self.assertEqual(summary["kept_moved_by_another_seed"],
                             sum(not v["sealed_seed_moved"] and v["moved_by"] != "no_seed" for v in moved_list))
            self.assertEqual(summary["moved_only_to_base_portfolios"],
                             sum(v["moved_by"] != "no_seed" and v["portfolios_no_base_gives"] == 0 for v in moved_list))
            self.assertEqual(a["base_reproduces_sealed_every_seed"], a["variants"][0]["seeds_moved"] == 0)

    def test_the_unchanged_assumptions_repeat_the_convergence_audit(self):
        base = self.audit["variants"][0]
        self.assertEqual((base["mode"], base["rule"], base["value"]), ("base", None, None))
        self.assertTrue(self.audit["base_reproduces_sealed_every_seed"])
        self.assertEqual(base["seeds_moved"], 0)
        # The same seeds and budget as the convergence audit's sealed runs, computed again: the same portfolios.
        earlier = {r["seed"]: r["positions"] for r in self.convergence["runs"] if r["budget"] == "sealed"}
        for r in base["runs"][1:]:
            self.assertEqual(r["positions"], earlier[r["seed"]])

    def variant(self, mode, rule, value):
        return next(v for v in self.audit["variants"] if (v["mode"], v["rule"], v["value"]) == (mode, rule, value))

    def test_the_backlog_and_the_verdict_quote_it(self):
        o, modes = self.audit["summary"]["overall"], self.audit["summary"]["by_mode"]
        listed = lambda values: ", ".join(f"{round(x * 100)} %" for x in values[:-1]) + f" o {round(values[-1] * 100)} %"
        every = lambda mode, rule=None: [v["value"] for v in self.moved if v["mode"] == mode and v["moved_by"] == "every_seed"
                                         and v["sealed_seed_moved"] and (rule is None or v["rule"] == rule)]
        some = [(v["mode"], v["rule"], v["value"], v["seeds_moved"]) for v in self.moved if v["sealed_seed_moved"] and v["moved_by"] == "some_seeds"]
        grid = self.archives["withholding"]["withholdings"]
        self.assertEqual(every("cash"), [0.03, 0.04])
        self.assertEqual(every("withholding"), [w for w in grid if w >= 0.15])
        self.assertEqual(every("universe"), [20, 50, 80])
        self.assertEqual(every("caps"), every("caps", "maxGlobal"))
        self.assertEqual(every("caps"), [0.25, 0.3])
        conv = modes["conventions"]
        self.assertEqual(o["moved_every_seed"], 2 + 3 + 3 + 2 + conv["moved_every_seed"])
        self.assertEqual(sorted(some), [("caps", "maxEquity", 0.4, 2), ("caps", "maxEquity", 0.45, 2), ("caps", "maxEquity", 0.55, 1),
                                        ("caps", "maxRiskyCredit", 0.1, 1), ("caps", "maxRiskyCredit", 0.15, 1),
                                        ("caps", "maxRiskyCredit", 0.3, 1), ("conventions", "confidence", 0.4, 3)])
        same = sum(v["moved_by"] == "every_seed" and v["sealed_seed_moved"] and v["distinct_portfolios"] == 1 for v in self.moved)
        small, mid = self.variant("universe", "compositionUniverseLimit", 20), self.variant("universe", "compositionUniverseLimit", 50)
        trio = [("IGSB", 35), ("TIP", 35), ("SHV", 25), ("CASH", 5)]
        weights = lambda r: [(p["symbol"], round(p["weight"] * 100)) for p in r["positions"]]
        self.assertTrue(all(weights(r) == trio for r in small["runs"]))
        self.assertEqual(weights(mid["runs"][0]), [("CASH", 100)])
        self.assertTrue(all(weights(r) != [("CASH", 100)] for r in mid["runs"][1:]))
        for phrase in (
            "sin mover ningún supuesto, las cuatro semillas dan la sellada.",
            f"De los {o['sealed_seed_moved']} casos en que un supuesto la movía con su semilla, {o['moved_every_seed']} la mueven con "
            f"las cuatro: el efectivo al 3 % o 4 %, la retención del 15 % o más, estudiar 20, 50 u 80 activos, el tope por fondo en "
            f"25 % o 30 % y {conv['moved_every_seed']} de los {conv['sealed_seed_moved']} cambios de las convenciones.",
            f"Los otros {o['moved_some_seeds']} la mueven solo con algunas: los topes de acciones en {listed([0.4, 0.45, 0.55])} y de alto "
            f"rendimiento en {listed([0.1, 0.15, 0.3])}, que la propuesta no alcanza, con 1 o 2 de las cuatro, y la confianza en 0,4, con 3.",
            f"De los {o['kept_by_sealed_seed']} casos en que no la movía, otra semilla sí la mueve en {o['kept_moved_by_another_seed']}.",
            f"Que un supuesto la mueva con las cuatro semillas no dice adónde: solo en {same} de esos {o['moved_every_seed']} dan las "
            "cuatro la misma cartera. Con 20 activos dan IGSB, TIP y SHV, y con 50 solo la semilla sellada deja todo en efectivo",
        ):
            self.assertIn(phrase, self.backlog)
        # Item 22: the caps the proposal does not reach, and the per-fund cap that it does.
        unreached = [self.variant("caps", rule, value) for rule, value in
                     [("maxEquity", 0.4), ("maxEquity", 0.45), ("maxEquity", 0.55), ("maxRiskyCredit", 0.1), ("maxRiskyCredit", 0.15),
                      ("maxRiskyCredit", 0.3)]]
        others = [r for v in unreached for r in v["runs"][1:]]
        kept = sum(r["turnover_vs_sealed"] < 1e-9 for r in others)
        tight = [self.variant("caps", "maxGlobal", x) for x in (0.25, 0.3)]
        self.assertTrue(all(v["moved_by"] == "every_seed" and v["distinct_portfolios"] == 4 for v in tight))
        loose = [self.variant("caps", "maxGlobal", 0.45), self.variant("caps", "maxTreasury", 0.5)]
        self.assertTrue(all(not v["sealed_seed_moved"] and v["moved_by"] == "some_seeds" for v in loose))
        self.assertEqual(modes["caps"]["kept_moved_by_another_seed"], len(loose))
        self.assertIn(f"los seis topes que no alcanza dan la sellada en {kept} de {len(others)} corridas: lo que cambiaba era lo que "
                      "encontraba la búsqueda con la semilla sellada. Bajar el tope por fondo a 25 % o 30 % la cambia con las cuatro, pero "
                      "cada una da otra cartera; subirlo al 45 % o bajar el de Treasuries al 50 % la cambia con alguna de las otras", self.backlog)
        self.assertIn(f"con otras tres semillas sale la sellada en {kept} de {len(others)} corridas", self.verdict)
        for x in (0.03, 0.04):
            self.assertTrue(all(weights(r) == [("IGSB", 35), ("SHY", 35), ("TIP", 25), ("CASH", 5)]
                                for r in self.variant("cash", "cashYield", x)["runs"]))
        self.assertIn("cambia un 70 %, a IGSB 35 %, SHY 35 %, TIP 25 % y efectivo 5 %, con las cuatro semillas.", self.backlog)
        # Item 19: the same portfolio as the sealed seed's under how many seeds.
        alike = {x: sum(weights(r) == weights(self.variant("withholding", "dividendWithholding", x)["runs"][0])
                        for r in self.variant("withholding", "dividendWithholding", x)["runs"]) for x in (0.15, 0.2, 0.3)}
        self.assertEqual(alike, {0.15: 3, 0.2: 4, 0.3: 3})
        self.assertIn("la sellada cambia igual: con el 20 % dan las cuatro semillas esa cartera, y con el 15 % y el 30 %, tres de las "
                      "cuatro", self.backlog)
        # Item 12: the convention changes, their runs that give IGSB, TIP and SHV, and the two another seed moves.
        moved = [v for v in self.moved if v["mode"] == "conventions" and v["sealed_seed_moved"] and v["moved_by"] == "every_seed"]
        runs = [r for v in moved for r in v["runs"]]
        late = sorted((v["rule"], v["value"]) for v in self.moved if v["mode"] == "conventions" and not v["sealed_seed_moved"]
                      and v["moved_by"] != "no_seed")
        self.assertEqual(late, [("priorReturn", 0.07), ("reratingHalfLife", 14)])
        self.assertIn(f"Con las otras tres semillas de la auditoría de convergencia, {len(moved)} de esos {conv['sealed_seed_moved']} "
                      f"cambios se repiten con las cuatro, y en {sum(weights(r) == trio for r in runs)} de sus {len(runs)} corridas sale "
                      "IGSB, TIP y SHV; el de la confianza en 0,4 se repite con tres. El prior al 7 % y la vida media de 14 años, que no la "
                      "cambiaban, la cambian con alguna de las otras", self.backlog)
        # The verdict: cash, withholding and conventions, and the sample size.
        self.assertEqual((modes["cash"]["moved_every_seed"], modes["cash"]["sealed_seed_moved"]), (2, 2))
        self.assertEqual((modes["withholding"]["moved_every_seed"], modes["withholding"]["sealed_seed_moved"]), (3, 3))
        self.assertIn("Estos cambios del efectivo, la retención y las convenciones se repiten con las cuatro semillas, salvo el de la "
                      "confianza en 0,4, que se repite con tres", self.verdict)
        self.assertEqual(modes["universe"]["moved_every_seed"], 3)
        self.assertIn("Estudiar 20, 50 u 80 activos en vez de 40 también la cambia, con las cuatro semillas", self.verdict)
        self.assertIn("auditorias/semillas-supuestos-2026-12-24.json", self.verdict)
