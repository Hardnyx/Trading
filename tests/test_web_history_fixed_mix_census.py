"""The census of fixed fund combinations in the registered historical tests, and the texts that quote it."""
import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import web_history_fixed_mix_census as census  # noqa: E402

RECORD = ROOT / "docs/auditorias/combinaciones-fijas-1966-2022.json"
MONTHS = "ene feb mar abr may jun jul ago sep oct nov dic".split()


def flat(path):
    return " ".join((ROOT / path).read_text(encoding="utf-8").split())


def compact(text):
    return "".join(text.split())


# The fixed weights in the page's final choice (session-selection.mjs) and in the engine's (composer.mjs).
PAGE_LITERALS = ("most = i => Math.min(.35", "const third = Math.min(.25")
ENGINE_LITERALS = ("w[funds[a]]=Math.min(.35,positionLimit(x.assets[funds[a]],x));",
                   "w[funds[b]]=Math.min(.35,positionLimit(x.assets[funds[b]],x));w[cash]=1-w[funds[a]]-w[funds[b]];",
                   "add=Math.max(0,Math.min(.25,positionLimit(x.assets[funds[c]],x),v[cash]-x.requiredCash));")


def code_at(decisions, module):
    """A module as it was at the commit that last wrote a decisions file, and as it is now."""
    commit = subprocess.run(["git", "log", "-1", "--format=%H", "--", decisions], cwd=ROOT, check=True,
                            capture_output=True, text=True).stdout.strip()
    then = subprocess.run(["git", "show", f"{commit}:dist/assets/js/{module}"], cwd=ROOT, check=True,
                          capture_output=True, text=True).stdout
    return then, (ROOT / f"dist/assets/js/{module}").read_text(encoding="utf-8")


class WebHistoryFixedMixCensus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = json.loads(RECORD.read_text(encoding="utf-8"))

    def test_the_archive_is_the_census_of_the_scored_decision_files(self):
        self.assertEqual(self.record, json.loads(json.dumps(census.census(), ensure_ascii=False)))
        stocks = self.record["stocks_allowed"]["readings"]
        self.assertEqual(sorted(stocks), ["engine", "page"])
        for reading, r in [*self.record["readings"].items(), *stocks.items()]:
            self.assertEqual(r["decisions_sha256"], hashlib.sha256((ROOT / r["decisions"]).read_bytes()).hexdigest())
            self.assertEqual(r["decisions_sha256"], r["record_decisions_sha256"], reading)
            self.assertEqual(json.loads((ROOT / r["record"]).read_text(encoding="utf-8"))["decisions_sha256"], r["decisions_sha256"])

    def test_the_weights_are_the_page_code_that_made_the_decisions(self):
        design = json.loads((ROOT / census.DESIGN).read_text(encoding="utf-8"))
        self.assertIn("reconcileSession of dist/assets/js/session-selection.mjs", design["rules"]["deployed"])
        self.assertEqual(design["decisions_file"], census.READINGS["registered"][0])
        stocks = json.loads((ROOT / census.STOCK_DESIGN).read_text(encoding="utf-8"))
        self.assertIn("reconcileSession of dist/assets/js/session-selection.mjs", stocks["rules"]["on"])
        self.assertEqual(stocks["decisions_file"], census.STOCK_READINGS["page"][0])
        for decisions in (census.READINGS["registered"][0], census.STOCK_READINGS["page"][0]):
            for code in code_at(decisions, "session-selection.mjs"):
                for literal in PAGE_LITERALS:
                    self.assertIn(compact(literal), compact(code), decisions)
        self.assertIn("export const FIXED_WEIGHTS = { pair: 0.35, third: 0.25 };",
                      (ROOT / "scripts/fixed_mix_audit.mjs").read_text(encoding="utf-8"))
        self.assertEqual(census.FIXED_WEIGHTS, {"pair": 0.35, "third": 0.25})

    def test_the_weights_are_the_engine_code_that_made_the_stock_test_decisions(self):
        design = json.loads((ROOT / census.STOCK_DESIGN).read_text(encoding="utf-8"))
        self.assertEqual(design["sealed_files"]["cuts"], {"path": census.CUTS, "sha256": self.record["cuts_sha256"]})
        amendment = json.loads((ROOT / "docs/estudio-cartera-acciones-2011-2022-v1-enmienda-1.json").read_text(encoding="utf-8"))
        self.assertEqual(amendment["decisions_file"], census.STOCK_READINGS["engine"][0])
        self.assertIn("composeMultiStart", amendment["added_rule"]["reference"])
        for code in code_at(census.STOCK_READINGS["engine"][0], "composer.mjs"):
            for literal in ENGINE_LITERALS:
                self.assertIn(compact(literal), compact(code))

    def test_classify(self):
        bonds = {"AGG", "LQD", "IGSB", "TLT"}
        p = lambda status="proposed", **w: {"status": status, "weights": w}
        self.assertEqual(census.classify(p("hold", CASH=1.0), bonds), ("hold", []))
        self.assertEqual(census.classify(p(AGG=0.35, LQD=0.35, IGSB=0.25, CASH=0.05), bonds), ("trio", ["AGG", "IGSB", "LQD"]))
        self.assertEqual(census.classify(p(AGG=0.35, SPY=0.35, IGSB=0.25, CASH=0.05), bonds)[0], "trio")
        self.assertEqual(census.classify(p(AGG=0.35, LQD=0.35, CASH=0.3), bonds)[0], "pair")
        self.assertEqual(census.classify(p(AGG=0.35, LQD=0.35, XLE=0.25, CASH=0.05), bonds)[0], "other")
        self.assertEqual(census.classify(p(AGG=0.35, LQD=0.35, IGSB=0.2, CASH=0.1), bonds)[0], "other")
        self.assertEqual(census.classify(p(AGG=0.35, LQD=0.35, IGSB=0.15, TLT=0.1, CASH=0.05), bonds)[0], "other")
        self.assertEqual(census.classify(p(AGG=0.35, LQD=0.3, IGSB=0.3, CASH=0.05), bonds)[0], "other")

    def numbers(self):
        s = self.record["summary"]
        deployed, limit = s["registered"]["rebuilt_funds"]["deployed"], s["page_limit"]["rebuilt_funds"]["deployed"]
        real = [s[r]["real_funds"]["deployed"] for r in ("registered", "page_limit")]
        # What the wording takes for granted.
        self.assertEqual(deployed["years"], 56)
        self.assertEqual(deployed["invested"], limit["invested"])
        self.assertEqual(deployed["fixed"], deployed["trio"] + deployed["pair"])
        self.assertEqual(limit["fixed"], limit["trio"] + limit["pair"])
        self.assertEqual(real[0], real[1])
        self.assertEqual(real[0]["fixed"], real[0]["invested"])
        self.assertEqual(list(deployed["fixed_funds"])[0], "AGG+IGSB+LQD")
        self.assertEqual(deployed["fixed_funds"]["AGG+IGSB+LQD"], limit["fixed_funds"]["AGG+IGSB+LQD"])
        today = json.loads((ROOT / "docs/auditorias/combinaciones-fijas-2026-12-24.json").read_text(encoding="utf-8"))
        self.assertEqual({p["symbol"] for p in today["rows"][-1]["web-default"]["engine"]["positions"]} - {"CASH"},
                         set(list(deployed["fixed_funds"])[0].split("+")))
        stocks = self.record["stocks_allowed"]
        on, off, engine = (stocks["summary"][k] for k in ("on", "off", "reference"))
        self.assertTrue(stocks["same_weights_with_and_without_stocks"])
        self.assertEqual(on, off)
        for series in (on, engine):
            self.assertEqual(series["years"], 11)
            self.assertEqual(series["fixed"], series["invested"])
            self.assertEqual(series["fixed"], series["trio"])
        year, month, day = today["rows"][-1]["date"].split("-")
        return {"day": f"{int(day)}-{MONTHS[int(month) - 1]}-{year}",
                "invested": deployed["invested"], "fixed": deployed["fixed"], "trio": deployed["trio"], "pair": deployed["pair"],
                "limit": limit["fixed"], "same": deployed["fixed_funds"]["AGG+IGSB+LQD"], "real": real[0]["fixed"],
                "stocks_page": on["fixed"], "stocks_engine": engine["fixed"]}

    def test_the_report_the_verdict_and_item_20_quote_it(self):
        n = self.numbers()
        self.assertIn(
            f"- **Que el motor eligiera los porcentajes.** En {n['fixed']} de los {n['invested']} años en que invirtió, "
            f"{n['limit']} con el tope de la página, la propuesta automática fue una de las combinaciones que el código añade a "
            f"su elección final, con los pesos escritos en él: dos fondos de bonos al 35 % y un tercero al 25 %, con un 5 % de "
            f"efectivo, en {n['trio']}, y dos al 35 % con el resto en efectivo en {n['pair']}. AGG, IGSB y LQD, los fondos que "
            f"la web proponía por defecto el {n['day']}, salieron en {n['same']} años. Con los fondos reales, en los {n['real']} años en que invirtió. "
            f"La prueba midió sobre todo qué fondos elige el motor con esos pesos "
            f"([censo](auditorias/combinaciones-fijas-1966-2022.json)).",
            flat("docs/resultados-economicos-integrales.md"))
        self.assertIn(
            f"- **Los porcentajes los puso el código:** en los {n['stocks_page']} años en que invirtió, la página con acciones "
            f"permitidas propuso lo mismo que sin ellas, y siempre una de las combinaciones del código: dos fondos de bonos al "
            f"35 % y un tercero al 25 %, con un 5 % de efectivo. El motor registrado, también en sus {n['stocks_engine']} años "
            f"([censo](auditorias/combinaciones-fijas-1966-2022.json)).",
            flat("docs/resultados-economicos-integrales.md"))
        self.assertIn(
            f"En la prueba de 1966 a 2022, la propuesta de la web fue una de ellas en {n['fixed']} de los {n['invested']} años "
            f"en que invirtió, y AGG, IGSB y LQD, los de la que proponía por defecto el {n['day']}, en {n['same']}: esa prueba midió sobre todo qué "
            f"fondos elige el motor con esos pesos ([censo](auditorias/combinaciones-fijas-1966-2022.json)). En la de 2011 a "
            f"2022 con acciones permitidas, la web y el motor registrado eligieron una de ellas en todos los años en que "
            f"invirtieron, {n['stocks_page']} y {n['stocks_engine']}.",
            flat("docs/conclusion-validacion-predictiva.md"))
        self.assertIn(
            f"**En la prueba de 1966–2022 (28-dic-2026):** la propuesta automática de la web fue una de esas combinaciones en "
            f"{n['fixed']} de los {n['invested']} años en que invirtió, {n['limit']} con el tope de acciones de la página, y en "
            f"los {n['real']} años con fondos reales ([censo](auditorias/combinaciones-fijas-1966-2022.json)). En la de 2011–2022 "
            f"con acciones permitidas, lo fue en los {n['stocks_page']} años en que invirtió la página, con acciones o sin ellas, "
            f"y en los {n['stocks_engine']} del motor registrado. El censo solo lee los pesos de las decisiones registradas: no "
            f"dice si la búsqueda sola las habría encontrado.",
            flat("docs/pendientes.md"))
        stocks = self.record["stocks_allowed"]["summary"]
        self.assertTrue(all(stocks[k]["fixed"] == stocks[k]["invested"] for k in ("on", "off", "reference")))
        self.assertIn(
            f"En las pruebas con el pasado también: la propuesta de la web fue una de ellas en {n['fixed']} de los "
            f"{n['invested']} años en que invirtió de 1966 a 2022, y la web y el motor registrado, con acciones permitidas, en "
            f"todos los años en que invirtieron de 2011 a 2022 ([censo](docs/auditorias/combinaciones-fijas-1966-2022.json)).",
            flat("README.md"))


if __name__ == "__main__":
    unittest.main()
