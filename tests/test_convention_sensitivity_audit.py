"""The convention sensitivity audit is the archived run on the sealed inputs, and the backlog and verdict quote it."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs/auditorias/sensibilidad-convenciones-2026-12-24.json"
CAP_AUDIT = ROOT / "docs/auditorias/sensibilidad-topes-2026-12-24.json"
BONDS = ("LQD", "IGSB", "TIP", "SHV", "AGG", "SHY")
WORDS = {2: "dos", 3: "tres", 4: "cuatro", 5: "cinco", 6: "seis", 7: "siete", 8: "ocho"}


def turnover(a, b):
    x = {p["symbol"]: p["weight"] for p in a}
    y = {p["symbol"]: p["weight"] for p in b}
    return sum(abs(x.get(s, 0) - y.get(s, 0)) for s in set(x) | set(y)) / 2


def pct(value):
    return f"{round(value * 100)} %"


def flat(text):
    return " ".join(text.split())


def decimal(value, places=2):
    return f"{value * 100:.{places}f}".replace(".", ",") + " %"


def portfolio(positions):
    rest = [f"{p['symbol']} {pct(p['weight'])}" for p in positions if p["symbol"] != "CASH"]
    cash = next(p["weight"] for p in positions if p["symbol"] == "CASH")
    return ", ".join(rest) + f" y efectivo {pct(cash)}"


def sealed_days(positions, engine_version, until):
    """The days up to `until` whose sealed proposal under this engine version holds exactly these weights.

    Bounded by the audited day, so a later seal does not change what the archive and the docs quote."""
    target = {p["symbol"]: round(p["weight"], 9) for p in positions}
    days = []
    for path in sorted((ROOT / "data/forecasts").glob("????-??-??.json")):
        if path.stem > until:
            continue
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("engine_version") == engine_version and \
                {p["symbol"]: round(p["weight"], 9) for p in record.get("positions", [])} == target:
            days.append(path.stem)
    return days


class ConventionSensitivityAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(AUDIT.read_text(encoding="utf-8"))
        cls.caps = json.loads(CAP_AUDIT.read_text(encoding="utf-8"))
        cls.backlog = flat((ROOT / "docs/pendientes.md").read_text(encoding="utf-8"))
        cls.verdict = flat((ROOT / "docs/conclusion-validacion-predictiva.md").read_text(encoding="utf-8"))
        cls.runs = {(r["kind"], r["convention"], r["value"]): r for r in cls.audit["runs"]}

    def variants(self, kind):
        return [r for r in self.audit["runs"] if r["kind"] == kind and r["convention"]]

    def test_it_is_the_grid_of_the_script_on_the_inputs_of_the_cap_audit(self):
        a = self.audit
        script = (ROOT / "scripts/convention_sensitivity_audit.mjs").read_text(encoding="utf-8")
        self.assertIn('export const GRIDS = { priorReturn: [0.04, 0.05, 0.07, 0.08], confidence: [0.4, 0.5, 0.7, 0.8],\n'
                      '  reratingHalfLife: [5, 7, 14, 20] };', script)
        self.assertEqual(a["grids"], {"priorReturn": [0.04, 0.05, 0.07, 0.08], "confidence": [0.4, 0.5, 0.7, 0.8],
                                      "reratingHalfLife": [5, 7, 14, 20]})
        policy = (ROOT / "dist/assets/js/policy.mjs").read_text(encoding="utf-8")
        analytics = (ROOT / "dist/assets/js/analytics.mjs").read_text(encoding="utf-8")
        self.assertIn("  confidence: 0.6,\n  priorReturn: 0.06,\n", policy)
        self.assertIn("export const RERATING_HALF_LIFE_YEARS = 10;", analytics)
        self.assertEqual(a["defaults"], {"priorReturn": 0.06, "confidence": 0.6, "reratingHalfLife": 10})
        self.assertEqual(a["schema"], "convention-sensitivity-v1")
        self.assertTrue(a["research_only"] and a["frozen_inputs"] and a["base_reproduces_sealed"])
        for key in ("engine_version", "date", "sealed", "seed", "market_commit", "market_sha256", "volatility_commit",
                    "volatility_sha256", "reference_search", "web_default"):
            self.assertEqual(a[key], self.caps[key], key)
        expected = {(k, None, None) for k in ("reference", "web-default")} | {
            (k, rule, v) for k in ("reference", "web-default") for rule, values in a["grids"].items() for v in values}
        self.assertEqual(set(self.runs), expected)
        for kind, summary in (("reference", a["reference"]), ("web-default", a["web"])):
            base = self.runs[(kind, None, None)]
            caps_base = next(r for r in self.caps["runs"] if r["kind"] == kind and r["rule"] is None)
            self.assertEqual(turnover(base["positions"], caps_base["positions"]), 0, kind)
            self.assertEqual((base["sample_added"], base["sample_removed"]), ([], []))
            own = self.variants(kind)
            self.assertEqual(summary["variants"], len(own))
            self.assertEqual(summary["changed"], sum(r["turnover_vs_base"] > 1e-9 for r in own))
            for r in own:
                self.assertAlmostEqual(r["turnover_vs_base"], turnover(base["positions"], r["positions"]), places=12)
                self.assertEqual(len(r["sample_added"]), len(r["sample_removed"]))
                self.assertEqual(r["status"], "proposed")

    def test_the_conventions_do_not_reach_the_bond_funds(self):
        for kind in ("reference", "web-default"):
            base = self.runs[(kind, None, None)]["anchors"]
            for r in self.variants(kind):
                for symbol in BONDS:
                    if symbol in base:
                        self.assertEqual(r["anchors"][symbol], base[symbol], (kind, r["convention"], r["value"], symbol))

    def test_the_backlog_and_the_verdict_quote_it(self):
        ref, web = self.variants("reference"), self.variants("web-default")
        changed = [r for r in ref if r["turnover_vs_base"] > 1e-9]
        shapes = {}
        for r in changed:
            shapes.setdefault(json.dumps(r["positions"]), []).append(r)
        mode = max(shapes.values(), key=len)
        other = [r for r in changed if r not in mode]
        self.assertEqual(len(other), 1)
        other = other[0]
        self.assertEqual((other["convention"], other["value"]), ("reratingHalfLife", 5))
        self.assertEqual({round(r["turnover_vs_base"], 9) for r in mode}, {round(mode[0]["turnover_vs_base"], 9)})
        base = self.runs[("reference", None, None)]
        spy = {v: self.runs[("reference", "priorReturn", v)] for v in (0.04, 0.08)}
        for r in spy.values():
            self.assertNotIn("SPY", [p["symbol"] for p in r["positions"]])
            self.assertIn(r, mode)
        self.assertIn("SPY", [p["symbol"] for p in base["positions"]])
        self.assertEqual(sealed_days(mode[0]["positions"], self.audit["engine_version"], self.audit["date"]), ["2026-12-21", "2026-12-23"])
        moved = [len(r["sample_added"]) for r in ref]
        self.assertTrue(all(moved))
        composer = (ROOT / "dist/assets/js/composer.mjs").read_text(encoding="utf-8")
        self.assertIn("settings.compositionUniverseLimit??settings.researchUniverseLimit??40;", composer)
        self.assertEqual({len(r["positions"]) for r in web} | {0}, {0, len(self.runs[("web-default", None, None)]["positions"])})
        for phrase in (
            f"La sellada ({portfolio(base['positions'])}) cambia en {len(changed)} de los {len(ref)} casos: en {len(mode)} pasa a "
            f"{portfolio(mode[0]['positions'])}, la sellada el 21 y el 23-dic, un cambio del {pct(mode[0]['turnover_vs_base'])}, y con "
            f"la vida media de 5 años cambia un {pct(other['turnover_vs_base'])}, a {WORDS[len(other['positions'])]} posiciones.",
            f"con el prior al 8 %, que sube el ancla de SPY del {decimal(base['anchors']['SPY'])} al "
            f"{decimal(spy[0.08]['anchors']['SPY'])}, la propuesta deja SPY, igual que con el 4 %, que la baja al "
            f"{decimal(spy[0.04]['anchors']['SPY'])}.",
            f"Lo que cambia en los {len(ref)} casos es la muestra: entre {min(moved)} y {max(moved)} de los 40 activos",
            f"La de la web sale igual en los {len(web)}",
            "el prior al 4 %, 5 %, 7 % y 8 %, la confianza a 0,4, 0,5, 0,7 y 0,8, y la vida media a 5, 7, 14 y 20 años",
        ):
            self.assertIn(phrase, self.backlog)
        self.assertFalse([r for r in web if r["turnover_vs_base"] > 1e-9])
        self.assertIn(f"o la vida media de 10 años de las anclas la cambia en {len(changed)} de {len(ref)} casos, y no en un solo "
                      "sentido: con el prior al 4 % o al 8 % sale la misma cartera sin SPY", self.verdict)
        self.assertIn("Remunerar el efectivo hasta un 4 % no la cambia, ni retener hasta un 30 % de los repartos, ni mover esas tres "
                      "convenciones", self.verdict)

    def test_the_proposal_backlog_item_sums_up_the_assumption_audits(self):
        def read(name):
            return json.loads((ROOT / "docs/auditorias" / name).read_text(encoding="utf-8"))

        def tally(audit, kind, field, default):
            own = [r for r in audit["runs"] if r["kind"] == kind and r[field] != default]
            return sum(r["turnover_vs_base"] > 1e-9 for r in own), len(own)

        cash, withholding = read("sensibilidad-efectivo-2026-12-24.json"), read("sensibilidad-retencion-2026-12-24.json")
        universe = read("sensibilidad-universo-2026-12-24.json")
        counts = []
        for kind, key in (("reference", "reference"), ("web-default", "web")):
            caps = (self.caps[key]["changed"], self.caps[key]["variants"])
            yields = tally(cash, kind, "cash_yield", cash["default_cash_yield"])
            withheld = tally(withholding, kind, "withholding", withholding["default_withholding"])
            conventions = (self.audit[key]["changed"], self.audit[key]["variants"])
            sizes = tally(universe, kind, "universe_limit", universe["default_universe_limit"])
            counts.append((caps, yields, withheld, conventions, sizes))
        (rc, ry, rw, rv, rs), (wc, wy, ww, wv, ws) = counts
        self.assertIn(f"mover de uno en uno los topes cambia la sellada en {rc[0]} de {rc[1]} casos, el rendimiento del efectivo en "
                      f"{ry[0]} de {ry[1]}, la retención de los repartos en {rw[0]} de {rw[1]}, tres convenciones de las anclas en "
                      f"{rv[0]} de {rv[1]} y el número de activos que estudia en {rs[0]} de {rs[1]}; la de la web cambia en "
                      f"{wc[0]} de {wc[1]}, {wy[0]} de {wy[1]}, {ww[0]} de {ww[1]}, {wv[0]} de {wv[1]} y {ws[0]} de {ws[1]} "
                      "(pendientes 22, 19 y 12, y el párrafo siguiente).", self.backlog)


if __name__ == "__main__":
    unittest.main()
