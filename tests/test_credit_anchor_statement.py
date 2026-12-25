"""The verdict's statement on the credit anchor, tied to the files it describes."""
import glob
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERDICT = ROOT / "docs/conclusion-validacion-predictiva.md"
DESIGN = ROOT / "docs/estudio-propuesta-web-1966-2022-v1.json"
CORPORATE = {"LQD", "IGSB", "HYG"}
LAST_COUNTED = "2026-12-24"


def percent(x, digits=2):
    return f"{100 * x:.{digits}f} %".replace(".", ",")


def engine_conventions():
    text = (ROOT / "dist/assets/js/research-model.mjs").read_text(encoding="utf-8")
    block = text[text.index("export const CREDIT_CONVENTIONS"):text.index("export function bondAssumptions")]
    return {s: float(v) for s, v in re.findall(r"(\w+): \{ expectedLoss: ([0-9.]+)", block)}


class CreditAnchorStatementTests(unittest.TestCase):
    def setUp(self):
        self.text = VERDICT.read_text(encoding="utf-8")
        self.design = json.loads(DESIGN.read_text(encoding="utf-8"))

    def test_the_engine_losses_are_the_deployed_conventions(self):
        conventions = engine_conventions()
        self.assertEqual({k: conventions[k] for k in ("AGG", "LQD", "IGSB", "HYG")},
                         {"AGG": 0.0008, "LQD": 0.0025, "IGSB": 0.0025, "HYG": 0.02})
        self.assertIn("0,08 % al año en AGG, 0,25 % en LQD e IGSB y 2 % en HYG", self.text)

    def test_the_losses_that_reproduce_the_funds_are_the_sealed_ones(self):
        realized, extra = self.design["funds"]["realized_credit_loss"], self.design["engine_credit_loss_extra_return"]
        conventions = engine_conventions()
        for symbol, loss in realized.items():
            self.assertAlmostEqual(loss - conventions[symbol], extra[symbol], places=9)
        quoted = f"{percent(realized['AGG'])}, {percent(realized['LQD'])} y {percent(realized['IGSB'])} al año"
        self.assertEqual(quoted, "0,82 %, 1,07 % y 1,16 % al año")
        self.assertIn(quoted, self.text)
        points = f"entre {100 * min(extra.values()):.1f} y {100 * max(extra.values()):.1f} puntos al año más".replace(".", ",")
        self.assertEqual(points, "entre 0,7 y 0,9 puntos al año más")
        self.assertIn(points, self.text)

    def test_the_power_statement_comes_from_the_archived_funds(self):
        """Credit return of LQD over Treasuries matched by regression on IEF and TLT, 2002-2022."""
        import csv
        import gzip
        import io
        import numpy as np
        from scipy.stats import norm
        raw = (ROOT / "data/historical/web-proposal-history-v1/etf.csv.gz").read_bytes()
        monthly = {}
        for row in csv.DictReader(io.StringIO(gzip.decompress(raw).decode("utf-8"))):
            if row["LQD"] and row["IEF"] and row["TLT"]:
                m = monthly.setdefault(row["date"][:7], {"LQD": 1.0, "IEF": 1.0, "TLT": 1.0})
                for k in m:
                    m[k] *= 1 + float(row[k]) / 100
        months = sorted(monthly)[1:-1]  # first and last months are partial
        self.assertEqual((months[0], months[-1]), ("2002-11", "2022-09"))
        lqd, ief, tlt = (np.array([monthly[m][k] - 1 for m in months]) for k in ("LQD", "IEF", "TLT"))
        x = np.column_stack([np.ones_like(ief), ief, tlt])
        beta = np.linalg.lstsq(x, lqd, rcond=None)[0]
        sigma = float((lqd - x[:, 1:] @ beta[1:]).std(ddof=1) * np.sqrt(12))
        years = ((norm.ppf(0.95) + norm.ppf(0.80)) * sigma / 0.008) ** 2
        self.assertEqual((round(100 * sigma), 50 * round(years / 50)), (6, 350))
        self.assertIn("varió en torno a un 6 % al año entre 2002 y 2022", self.text)
        self.assertIn("distinguir 0,8 puntos al año con un 80 % de probabilidad exigiría unos 350 años", self.text)

    def test_the_sensitivity_is_the_archived_run(self):
        archived = json.loads((ROOT / "docs/auditorias/sensibilidad-perdida-credito-2026-12-24.json").read_text(encoding="utf-8"))
        script = (ROOT / "scripts/credit_loss_sensitivity.mjs").read_text(encoding="utf-8")
        seal = (ROOT / "scripts/seal_forecast.mjs").read_text(encoding="utf-8")
        self.assertIn("search={candidates:300,paths:600,finalPaths:3000}", seal)
        self.assertEqual(archived["search"], {"candidates": 300, "paths": 600, "finalPaths": 3000})
        self.assertIn("export const SEARCH = { candidates: 300, paths: 600, finalPaths: 3000 };", script)
        self.assertTrue(archived["research_only"])
        self.assertEqual(archived["price_as_of"], "2026-12-24")
        self.assertEqual(archived["extra_credit_loss"], self.design["engine_credit_loss_extra_return"])
        conventions = engine_conventions()
        self.assertEqual(archived["engine_credit_loss"], {s: conventions[s] for s in ("AGG", "LQD", "IGSB", "HYG")})
        runs = {(r["convention"], r["seed"]): r for r in archived["runs"]}
        self.assertEqual(set(runs), {(c, s) for c in ("engine", "sealed-2002-2022") for s in archived["seeds"]})
        self.assertEqual(len(archived["seeds"]), 2)
        for seed in archived["seeds"]:
            engine, sealed = runs[("engine", seed)], runs[("sealed-2002-2022", seed)]
            self.assertAlmostEqual(engine["corporate_credit_share"], 0.60, places=9)
            self.assertEqual({p["symbol"] for p in engine["positions"]} & CORPORATE, {"LQD", "IGSB"})
            self.assertEqual(sealed["corporate_credit_share"], 0)
            self.assertFalse({p["symbol"] for p in sealed["positions"]} & (CORPORATE | {"AGG"}))
            held = {p["symbol"] for p in sealed["positions"]}
            self.assertLessEqual({"C", "MDT"}, held)
            self.assertTrue(held & {"SHY", "SGOV", "SHV", "IEI", "IEF", "TLT", "TIP"})
        self.assertIn("lleva un 60 % en LQD e IGSB con la pérdida del motor; con la de 2002–2022 no lleva ninguno", self.text)
        self.assertIn("auditorias/sensibilidad-perdida-credito-2026-12-24.json", self.text)
        summary = self.text[self.text.index("## Dictamen"):self.text.index("## Historia")]
        self.assertIn("**La propuesta de hoy descansa en un supuesto que no se puede comprobar.**", summary)
        self.assertIn("llevan un 60 % en fondos de crédito corporativo; con la pérdida de crédito que hizo falta en 2002–2022 no llevarían ninguno", summary)

    def test_the_web_default_sensitivity_is_the_archived_run(self):
        archived = json.loads((ROOT / "docs/auditorias/sensibilidad-perdida-credito-web-2026-12-24.json").read_text(encoding="utf-8"))
        reference = json.loads((ROOT / "docs/auditorias/sensibilidad-perdida-credito-2026-12-24.json").read_text(encoding="utf-8"))
        script = (ROOT / "scripts/credit_loss_sensitivity.mjs").read_text(encoding="utf-8")
        app = (ROOT / "dist/assets/js/app.mjs").read_text(encoding="utf-8")
        # The page's own request and search, as the script replicates them.
        self.assertIn('...(forComposition ? compositionSettings(state.settings) : settings),', app)
        self.assertIn('state.settings.stockSelection ??= "off";', app)
        self.assertIn('(registered ? reconcileStarts : reconcileSession)', (ROOT / "dist/assets/js/composer-worker.mjs").read_text(encoding="utf-8"))
        replica = (ROOT / "scripts/page_default_request.mjs").read_text(encoding="utf-8")
        self.assertIn('effectiveRegimes(regimes(structuredClone(DEFAULT_REGIMES)), "curve"', replica)
        self.assertIn('import { pageDefaultRequest, pageDefaultProposal } from "./page_default_request.mjs";', script)
        # The browser test fails if the page stops asking what the replica asks.
        parity = (ROOT / "scripts/test_browser_parity.mjs").read_text(encoding="utf-8")
        self.assertIn("comparableRequest(pageDefaultRequest(market,volatility).settings)", parity)
        self.assertIn("scripts/page_default_request.mjs", (ROOT / ".github/workflows/browser-parity-ui.yml").read_text(encoding="utf-8"))
        self.assertEqual(archived["search"], {"starts": 3, "per_start": "composePortfolio defaults", "final_choice": "reconcileSession"})
        self.assertIn("funds only, information coefficient 0, curve-conditioned scenarios", archived["request"])
        self.assertNotIn("reference_request", archived)
        for key in ("price_as_of", "market_generated_at", "market_sha256", "volatility_sha256", "extra_credit_loss", "engine_credit_loss", "seeds"):
            self.assertEqual(archived[key], reference[key], key)
        runs = {(r["convention"], r["seed"]): r for r in archived["runs"]}
        self.assertEqual(set(runs), {(c, s) for c in ("engine", "sealed-2002-2022") for s in archived["seeds"]})
        weights = lambda run: {p["symbol"]: round(100 * p["weight"]) for p in run["positions"]}
        for seed in archived["seeds"]:
            engine, sealed = runs[("engine", seed)], runs[("sealed-2002-2022", seed)]
            self.assertEqual(weights(engine), {"AGG": 35, "LQD": 35, "IGSB": 25, "CASH": 5})
            self.assertEqual(weights(sealed), {"AGG": 35, "SHY": 35, "TIP": 25, "CASH": 5})
            self.assertAlmostEqual(engine["corporate_credit_share"], 0.60, places=9)
            self.assertEqual(sealed["corporate_credit_share"], 0)
        self.assertIn("AGG 35 %, LQD 35 %, IGSB 25 % y efectivo 5 % con la pérdida del motor; "
                      "AGG 35 %, SHY 35 %, TIP 25 % y efectivo 5 % con la de 2002–2022", self.text)
        self.assertIn("auditorias/sensibilidad-perdida-credito-web-2026-12-24.json", self.text)

    def test_the_share_of_credit_in_the_sealed_proposals(self):
        weights = []
        for path in sorted(glob.glob(str(ROOT / "data/forecasts/2026-*.json"))):
            if Path(path).stem > LAST_COUNTED:
                continue
            positions = json.loads(Path(path).read_text(encoding="utf-8"))["positions"]
            weights.append(sum(p["weight"] for p in positions if p["symbol"] in CORPORATE))
        held = sum(1 for w in weights if w > 0)
        mean = sum(weights) / len(weights)
        self.assertIn(f"{held} de las {len(weights)} propuestas selladas hasta el 24-dic-2026, con un {round(100 * mean)} % de media",
                      self.text)


    def test_the_stability_figures_of_the_sealed_proposals(self):
        proposals = []
        for path in sorted(glob.glob(str(ROOT / "data/forecasts/2026-*.json"))):
            if Path(path).stem <= LAST_COUNTED:
                positions = json.loads(Path(path).read_text(encoding="utf-8"))["positions"]
                proposals.append({p["symbol"]: p["weight"] for p in positions})
        turnover = [0.5 * sum(abs(a.get(k, 0) - b.get(k, 0)) for k in set(a) | set(b)) for a, b in zip(proposals, proposals[1:])]
        half = sum(t >= 0.5 - 1e-9 for t in turnover)
        distinct = len({tuple(sorted(p.items())) for p in proposals})
        mean = round(100 * sum(turnover) / len(turnover))
        self.assertIn(f"cambió al menos la mitad de la cartera en {half} de {len(turnover)} días, con una rotación media del {mean} % "
                      f"y {distinct} carteras distintas en {len(proposals)} días", self.text)
        self.assertEqual(Path(sorted(glob.glob(str(ROOT / "data/forecasts/2026-*.json")))[0]).stem, "2026-10-23")

    def test_the_single_stocks_in_the_sealed_proposals(self):
        # Funds and stocks as the universe defines them, not as today's snapshot lists them.
        from scripts.refresh_data import ASSETS
        from scripts.universe import expanded_universe
        kind = {}
        for spec in ASSETS + expanded_universe():
            kind.setdefault(spec[0], "stock" if spec[3] else "etf")
        weights = []
        for path in sorted(glob.glob(str(ROOT / "data/forecasts/2026-*.json"))):
            if Path(path).stem <= LAST_COUNTED:
                positions = json.loads(Path(path).read_text(encoding="utf-8"))["positions"]
                self.assertFalse([p["symbol"] for p in positions if p["symbol"] != "CASH" and p["symbol"] not in kind])
                weights.append(sum(p["weight"] for p in positions if kind.get(p["symbol"]) == "stock"))
        held = [w for w in weights if w > 0]
        self.assertIn(f"{len(held)} de las {len(weights)} propuestas selladas entre el 23-oct y el 24-dic-2026 llevaron alguna, "
                      f"con un {round(100 * sum(held) / len(held))} % de media esos días", self.text)

if __name__ == "__main__":
    unittest.main()
