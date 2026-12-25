"""The frozen-input audit of the sealed daily proposals is the archived run, and the verdict quotes it."""
import hashlib
import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs/auditorias/estabilidad-propuesta-sellada-2026-12-24.json"


def turnover(a, b):
    x = {p["symbol"]: p["weight"] for p in a}
    y = {p["symbol"]: p["weight"] for p in b}
    return sum(abs(x.get(s, 0) - y.get(s, 0)) for s in set(x) | set(y)) / 2


class SealStabilityAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(AUDIT.read_text(encoding="utf-8"))
        cls.verdict = (ROOT / "docs/conclusion-validacion-predictiva.md").read_text(encoding="utf-8")

    def test_it_is_the_seal_computation_of_the_current_engine(self):
        version = re.search(r'export const MODEL_VERSION = "([^"]+)"', (ROOT / "dist/assets/js/policy.mjs").read_text(encoding="utf-8")).group(1)
        script = (ROOT / "scripts/seal_stability_audit.mjs").read_text(encoding="utf-8")
        seal = (ROOT / "scripts/seal_forecast.mjs").read_text(encoding="utf-8")
        self.assertIn("search={candidates:300,paths:600,finalPaths:3000}", seal)
        self.assertIn("const model=composeMultiStart(snapshot,preset.settings,preset.overrides,", seal)
        self.assertIn("composeMultiStart(market, preset.settings, preset.overrides, preset.rules, SEARCH)", script)
        self.assertEqual(self.audit["search"], {"candidates": 300, "paths": 600, "finalPaths": 3000})
        self.assertEqual((self.audit["engine_version"], self.audit["second_seed"]), (version, 20261025))
        self.assertTrue(self.audit["research_only"] and self.audit["frozen_inputs"])

    def test_the_rows_are_every_sealed_proposal_of_that_engine(self):
        sealed = {}
        for path in sorted((ROOT / "data/forecasts").glob("2026-*.json")):
            if path.stem <= self.audit["last_date"]:
                record = json.loads(path.read_text(encoding="utf-8"))
                if record["engine_version"] == self.audit["engine_version"]:
                    sealed[path.stem] = record
        rows = self.audit["rows"]
        self.assertEqual([r["date"] for r in rows], sorted(sealed))
        self.assertEqual(self.audit["days"], len(rows))
        for row in rows:
            record = sealed[row["date"]]
            self.assertEqual(row["sealed"], record["positions"])
            self.assertEqual(record["model_settings"]["seed"], 20261024)
            # The inputs are the committed files whose SHA-256 the seal recorded.
            for commit, path, digest in ((row["market_commit"], "dist/data/market.json", record["market_sha256"]),
                                         (row["volatility_commit"], "dist/data/volatility.json", record["volatility_sha256"])):
                blob = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=ROOT, capture_output=True, check=True).stdout
                self.assertEqual(hashlib.sha256(blob).hexdigest(), digest, (row["date"], path))

    def test_the_summary_follows_from_the_rows(self):
        rows = self.audit["rows"]
        for row in rows:
            self.assertEqual(row["reproduced"], turnover(row["sealed"], row["rerun_sealed_seed"]) < 1e-9)
            self.assertAlmostEqual(row["same_day_seed_turnover"], turnover(row["rerun_sealed_seed"], row["second_seed"]), places=12)
        pairs = [turnover(a["sealed"], b["sealed"]) for a, b in zip(rows, rows[1:])]
        seeds = [r["same_day_seed_turnover"] for r in rows]
        self.assertEqual(self.audit["reproduced"], sum(r["reproduced"] for r in rows))
        self.assertEqual(self.audit["day_to_day"]["pairs"], len(pairs))
        self.assertAlmostEqual(self.audit["day_to_day"]["mean_turnover"], sum(pairs) / len(pairs), places=12)
        self.assertEqual(self.audit["day_to_day"]["at_least_half"], sum(t >= 0.5 - 1e-9 for t in pairs))
        self.assertAlmostEqual(self.audit["same_day_other_seed"]["mean_turnover"], sum(seeds) / len(seeds), places=12)
        self.assertEqual(self.audit["same_day_other_seed"]["at_least_half"], sum(t >= 0.5 - 1e-9 for t in seeds))
        self.assertEqual(self.audit["same_day_other_seed"]["identical"], sum(t < 1e-9 for t in seeds))


    def test_the_verdict_quotes_the_audit(self):
        a = self.audit
        same, pairs = a["same_day_other_seed"], a["day_to_day"]
        self.assertEqual((a["reproduced"], a["days"], a["first_date"]), (38, 38, "2026-10-28"))
        self.assertIn(f"Las {a['reproduced']} selladas con la versión actual del motor, desde el 28-oct, se reproducen exactamente", self.verdict)
        self.assertIn(f"cambia de media un {round(100 * same['mean_turnover'])} % de la cartera, frente al "
                      f"{round(100 * pairs['mean_turnover'])} % de un día a otro con esa versión; cambia la mitad o más en "
                      f"{same['at_least_half']} de {same['days']} días y solo sale igual en {same['identical']}", self.verdict)
        self.assertIn("auditorias/estabilidad-propuesta-sellada-2026-12-24.json", self.verdict)
        summary = self.verdict[self.verdict.index("## Dictamen"):self.verdict.index("## Historia")]
        self.assertIn("la sellada cambia mucho de un día a otro, en buena parte por el azar de la búsqueda; la de la web, con su código de "
                      "hoy, habría sido la misma del 28-oct al 24-dic", summary)

    def test_the_stock_purchases_depend_on_the_seed(self):
        from scripts.refresh_data import ASSETS
        from scripts.universe import expanded_universe
        kind = {}
        for spec in ASSETS + expanded_universe():
            kind.setdefault(spec[0], "stock" if spec[3] else "etf")
        holds = lambda positions: any(kind.get(p["symbol"]) == "stock" for p in positions)
        sealed = [r for r in self.audit["rows"] if holds(r["rerun_sealed_seed"])]
        kept = [r for r in sealed if holds(r["second_seed"])]
        self.assertIn(f"de los {len(sealed)} días con acciones de la versión actual, con otra semilla solo {len(kept)} las mantiene", self.verdict)


class WebAuditChecks:
    """The same days and inputs through what the page proposes today."""
    ARCHIVE = PHRASE = None

    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads((ROOT / "docs/auditorias" / cls.ARCHIVE).read_text(encoding="utf-8"))
        cls.sealed = json.loads(AUDIT.read_text(encoding="utf-8"))
        cls.verdict = (ROOT / "docs/conclusion-validacion-predictiva.md").read_text(encoding="utf-8")

    def test_it_is_the_page_request_on_the_sealed_inputs(self):
        script = (ROOT / "scripts/seal_stability_audit.mjs").read_text(encoding="utf-8")
        self.assertIn(': pageDefaultRequest(market, volatility, { stockSelection: kind === "web-stocks" ? "on" : "off" });', script)
        self.assertIn(": pageDefaultProposal(market, volatility, preset);", script)
        self.assertIn("scripts/page_default_request.mjs", self.audit["request"])
        self.assertIn(self.PHRASE, self.audit["request"])
        self.assertEqual(self.audit["search"], {"starts": 3, "per_start": "composePortfolio defaults", "final_choice": "reconcileSession"})
        self.assertNotIn("reproduced", self.audit)
        self.assertEqual((self.audit["engine_version"], self.audit["second_seed"]), (self.sealed["engine_version"], 20261025))
        self.assertEqual([(r["date"], r["market_commit"], r["volatility_commit"]) for r in self.audit["rows"]],
                         [(r["date"], r["market_commit"], r["volatility_commit"]) for r in self.sealed["rows"]])

    def test_the_summary_follows_from_the_rows(self):
        rows = self.audit["rows"]
        for row in rows:
            self.assertAlmostEqual(row["same_day_seed_turnover"], turnover(row["first_seed"], row["second_seed"]), places=12)
        pairs = [turnover(a["first_seed"], b["first_seed"]) for a, b in zip(rows, rows[1:])]
        seeds = [r["same_day_seed_turnover"] for r in rows]
        self.assertAlmostEqual(self.audit["day_to_day"]["mean_turnover"], sum(pairs) / len(pairs), places=12)
        self.assertEqual(self.audit["day_to_day"]["at_least_half"], sum(t >= 0.5 - 1e-9 for t in pairs))
        self.assertAlmostEqual(self.audit["same_day_other_seed"]["mean_turnover"], sum(seeds) / len(seeds), places=12)
        self.assertEqual(self.audit["same_day_other_seed"]["at_least_half"], sum(t >= 0.5 - 1e-9 for t in seeds))
        self.assertEqual(self.audit["same_day_other_seed"]["identical"], sum(t < 1e-9 for t in seeds))


class PageDefaultStability(WebAuditChecks, unittest.TestCase):
    ARCHIVE, PHRASE = "estabilidad-propuesta-web-2026-12-24.json", "by default"

    def test_the_verdict_quotes_the_page_default(self):
        fmt = lambda positions: ", ".join(f"{p['symbol']} {round(100 * p['weight'])} %" for p in positions)
        proposals = {fmt(r[k]) for r in self.audit["rows"] for k in ("first_seed", "second_seed")}
        self.assertEqual(len(proposals), 1)
        self.assertEqual((self.audit["day_to_day"]["mean_turnover"], self.audit["same_day_other_seed"]["identical"]), (0, self.audit["days"]))
        only = proposals.pop().replace(", CASH 5 %", " y efectivo 5 %")
        self.assertEqual(only, "AGG 35 %, LQD 35 %, IGSB 25 % y efectivo 5 %")
        self.assertIn(f"habría sido {only} los {self.audit['days']} días, con las dos semillas", self.verdict)
        self.assertIn("auditorias/estabilidad-propuesta-web-2026-12-24.json", self.verdict)
        self.assertIn("del 28-oct al 24-dic habría sido siempre AGG, LQD, IGSB y efectivo", self.verdict)
        self.assertEqual((self.audit["first_date"], self.audit["last_date"]), ("2026-10-28", "2026-12-24"))



class PageStocksStability(WebAuditChecks, unittest.TestCase):
    ARCHIVE, PHRASE = "estabilidad-propuesta-web-acciones-2026-12-24.json", "with single stocks allowed"

    def test_the_page_bought_no_stock_and_the_verdict_says_so(self):
        from scripts.refresh_data import ASSETS
        from scripts.universe import expanded_universe
        kind = {}
        for spec in ASSETS + expanded_universe():
            kind.setdefault(spec[0], "stock" if spec[3] else "etf")
        symbols = {p["symbol"] for r in self.audit["rows"] for k in ("first_seed", "second_seed") for p in r[k]}
        self.assertFalse(symbols - set(kind) - {"CASH"})
        self.assertFalse({s for s in symbols if kind.get(s) == "stock"})
        self.assertIn(f"la web no compró ninguna aun activado: ni en la prueba de 2011 a 2021 ni, con su código de hoy, en los "
                      f"{self.audit['days']} días del 28-oct al 24-dic-2026", self.verdict)
        self.assertIn("auditorias/estabilidad-propuesta-web-acciones-2026-12-24.json", self.verdict)

if __name__ == "__main__":
    unittest.main()
