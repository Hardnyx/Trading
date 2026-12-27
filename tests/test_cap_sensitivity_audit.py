"""The cap sensitivity audit is the archived run on the sealed inputs, and the backlog and verdict quote it."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs/auditorias/sensibilidad-topes-2026-12-24.json"
CASH_AUDIT = ROOT / "docs/auditorias/sensibilidad-efectivo-2026-12-24.json"
WITHHOLDING_AUDIT = ROOT / "docs/auditorias/sensibilidad-retencion-2026-12-24.json"
STABILITY = ROOT / "docs/auditorias/estabilidad-propuesta-sellada-2026-12-24.json"
CAPS = ("maxGlobal", "maxEquity", "maxTreasury", "maxRiskyCredit")
STEPS = (-0.10, -0.05, 0.05, 0.10)


def turnover(a, b):
    x = {p["symbol"]: p["weight"] for p in a}
    y = {p["symbol"]: p["weight"] for p in b}
    return sum(abs(x.get(s, 0) - y.get(s, 0)) for s in set(x) | set(y)) / 2


def pct(value):
    return f"{round(value * 100)} %"


def listed(values):
    words = [pct(v) for v in values]
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " o " + words[-1]


def flat(text):
    return " ".join(text.split())


class CapSensitivityAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(AUDIT.read_text(encoding="utf-8"))
        cls.stability = json.loads(STABILITY.read_text(encoding="utf-8"))
        cls.backlog = flat((ROOT / "docs/pendientes.md").read_text(encoding="utf-8"))
        cls.verdict = flat((ROOT / "docs/conclusion-validacion-predictiva.md").read_text(encoding="utf-8"))
        cls.runs = {(r["kind"], r["rule"], r["value"]): r for r in cls.audit["runs"]}

    def changed(self, kind, rule, moved=True):
        return [v for (k, r, v), run in sorted(self.runs.items(), key=lambda i: (i[0][0], str(i[0][1]), i[0][2] or 0))
                if k == kind and r == rule and (run["turnover_vs_base"] > 1e-9) == moved]

    def test_it_is_the_seal_computation_on_the_sealed_inputs(self):
        script = (ROOT / "scripts/cap_sensitivity_audit.mjs").read_text(encoding="utf-8")
        self.assertIn("composeMultiStart(market, preset.settings, preset.overrides, rules, SEARCH)", script)
        self.assertIn("pageDefaultProposal(market, volatility, { ...preset, rules })", script)
        self.assertIn('export const CAPS = ["maxGlobal", "maxEquity", "maxTreasury", "maxRiskyCredit"];', script)
        self.assertIn("export const STEPS = [-0.10, -0.05, 0.05, 0.10];", script)
        a = self.audit
        self.assertTrue(a["research_only"] and a["frozen_inputs"])
        self.assertEqual((a["engine_version"], a["reference_search"]), (self.stability["engine_version"], self.stability["search"]))
        # The stability audit's own test checks these commits against the SHA-256 the seal recorded.
        row = next(r for r in self.stability["rows"] if r["date"] == a["date"])
        self.assertEqual((a["market_commit"], a["volatility_commit"]), (row["market_commit"], row["volatility_commit"]))
        seal = json.loads((ROOT / f"data/forecasts/{a['date']}.json").read_text(encoding="utf-8"))
        self.assertEqual((a["market_sha256"], a["volatility_sha256"], a["seed"]),
                         (seal["market_sha256"], seal["volatility_sha256"], seal["model_settings"]["seed"]))
        self.assertEqual(turnover(a["sealed"], seal["positions"]), 0)

    def test_the_grid_is_complete_and_the_control_reproduces_the_seal(self):
        a = self.audit
        defaults = a["default_caps"]
        self.assertEqual(defaults, {"maxGlobal": 0.35, "maxEquity": 0.5, "maxTreasury": 0.6, "maxRiskyCredit": 0.2})
        expected = {(None, None)} | {(rule, round(defaults[rule] + step, 4)) for rule in CAPS for step in STEPS}
        for kind in ("reference", "web-default"):
            self.assertEqual({(r, v) for k, r, v in self.runs if k == kind}, expected)
        self.assertEqual(len(a["runs"]), 2 * len(expected))
        base = self.runs[("reference", None, None)]
        self.assertTrue(a["base_reproduces_sealed"])
        self.assertEqual(turnover(base["positions"], a["sealed"]), 0)
        self.assertTrue(all(r["status"] == "proposed" for r in a["runs"]))

    def test_the_summaries_follow_from_the_runs(self):
        a = self.audit
        for run in a["runs"]:
            base = self.runs[(run["kind"], None, None)]
            self.assertAlmostEqual(run["turnover_vs_base"], turnover(base["positions"], run["positions"]), places=12)
            self.assertAlmostEqual(sum(p["weight"] for p in run["positions"]), 1, places=9)
            cap = run["value"] if run["rule"] == "maxGlobal" else a["default_caps"]["maxGlobal"]
            at = {p["symbol"] for p in run["positions"] if p["symbol"] != "CASH" and p["weight"] >= cap - 1e-9}
            self.assertTrue(set(run["caps_reached"]["funds_at_maxGlobal"]) <= at, run)
        for kind, key in (("reference", "reference"), ("web-default", "web")):
            moved = [r for r in a["runs"] if r["kind"] == kind and r["rule"]]
            self.assertEqual(a[key]["variants"], len(moved))
            self.assertEqual(a[key]["changed"], sum(r["turnover_vs_base"] > 1e-9 for r in moved))

    def test_the_census_reads_the_sealed_weights(self):
        census = self.audit["census_of_sealed"]
        sealed = []
        for path in sorted((ROOT / "data/forecasts").glob("*.json")):
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}\.json", path.name):
                seal = json.loads(path.read_text(encoding="utf-8"))
                if seal["engine_version"] == self.audit["engine_version"]:
                    sealed.append((path.stem, seal["positions"]))
        self.assertEqual([d["date"] for d in census["days"]], [d for d, _ in sealed])
        self.assertEqual(census["proposals"], len(sealed))
        source = (ROOT / "dist/assets/js/economic-exposure.mjs").read_text(encoding="utf-8")
        treasury = set(re.findall(r'"([A-Z]+)"', re.search(r"export const TREASURY=new Set\(\[([^\]]*)\]\)", source)[1]))
        for (date, positions), day in zip(sealed, census["days"]):
            funds = sorted(p["symbol"] for p in positions if p["symbol"] != "CASH" and p["weight"] >= 0.35 - 1e-9)
            self.assertEqual(day["funds_at_maxGlobal"], funds, date)
            self.assertEqual(day["maxTreasury"], sum(p["weight"] for p in positions if p["symbol"] in treasury) >= 0.6 - 1e-9, date)
        for key, field in (("a_fund_at_maxGlobal", "funds_at_maxGlobal"), ("maxEquity", "maxEquity"),
                           ("maxTreasury", "maxTreasury"), ("maxRiskyCredit", "maxRiskyCredit")):
            self.assertEqual(census[key], sum(bool(d[field]) for d in census["days"]), key)
        self.assertEqual(census["none"], sum(not (d["funds_at_maxGlobal"] or d["maxEquity"] or d["maxTreasury"] or d["maxRiskyCredit"])
                                             for d in census["days"]))

    def test_the_backlog_and_the_verdict_quote_the_audit(self):
        a, census = self.audit, self.audit["census_of_sealed"]
        base = self.runs[("reference", None, None)]["positions"]
        web = self.runs[("web-default", None, None)]["positions"]
        weights = lambda positions: ", ".join(f"{p['symbol']} {pct(p['weight'])}" for p in positions if p["symbol"] != "CASH")
        cash = lambda positions: pct(next(p["weight"] for p in positions if p["symbol"] == "CASH"))
        sealed = sorted(a["sealed"], key=lambda p: (p["symbol"] == "CASH", -p["weight"], p["symbol"] != "SPY"))
        tight_fund, loose_fund = self.changed("reference", "maxGlobal"), self.changed("reference", "maxGlobal", False)
        equity, risky = self.changed("reference", "maxEquity"), self.changed("reference", "maxRiskyCredit")
        moved = [self.runs[("reference", r, v)]["turnover_vs_base"] for r, values in (("maxEquity", equity), ("maxRiskyCredit", risky)) for v in values]
        fund_turnover = {round(self.runs[("reference", "maxGlobal", v)]["turnover_vs_base"], 9) for v in tight_fund}
        web_moved = [(r, v) for k, r, v in self.runs if k == "web-default" and r and self.runs[(k, r, v)]["turnover_vs_base"] > 1e-9]
        web_turnover = {round(self.runs[("web-default", r, v)]["turnover_vs_base"], 9) for r, v in web_moved}
        self.assertEqual(len(fund_turnover), 1)
        self.assertEqual(len(web_turnover), 1)
        self.assertEqual({r for r, _ in web_moved}, {"maxGlobal"})
        self.assertEqual(self.changed("reference", "maxTreasury"), [])
        for phrase in (
            f"publican las {len(a['runs']) - 2} variantes",
            f"repite la sellada: {weights(sealed)} y efectivo {cash(sealed)}",
            f"La sellada cambia en {a['reference']['changed']} de las {a['reference']['variants']} variantes",
            f"Con el tope por fondo en {listed(tight_fund)} cambia el {pct(fund_turnover.pop())} de la cartera; "
            f"con {listed(loose_fund)} sale igual, así que ese día el 35 % no lo impone el tope",
            f"Con el de acciones en {listed(equity)}, o el de alto rendimiento en {listed(risky)}, cambia entre el "
            f"{pct(min(moved))} y el {pct(max(moved))}",
            f"Con {listed(self.changed('reference', 'maxEquity', False))} de acciones o "
            f"{listed(self.changed('reference', 'maxRiskyCredit', False))} de alto rendimiento también sale igual",
            "El de Treasuries no la cambia",
            f"solo cambia con el tope por fondo en {listed(sorted(v for _, v in web_moved))}, un {pct(web_turnover.pop())} de la cartera; "
            f"en las otras {a['web']['variants'] - a['web']['changed']} variantes sale {weights(web)} y efectivo {cash(web)}",
            f"De las {census['proposals']} propuestas selladas con esta versión del motor, {census['a_fund_at_maxGlobal']} tienen "
            f"algún fondo en el 35 %, {census['maxTreasury']} están en el tope de Treasuries, {census['maxEquity']} en el de "
            f"acciones y ninguna en el de alto rendimiento",
        ):
            self.assertIn(phrase, self.backlog)
        self.assertEqual(census["maxRiskyCredit"], 0)
        self.assertIn(f"poner el de acciones en {listed(equity)}, o el de alto rendimiento en {listed(risky)}, cambia entre el "
                      f"{pct(min(moved))} y el {pct(max(moved))} de la cartera", self.verdict)
        self.assertIn(f"salvo bajar el tope por fondo a {listed(sorted(v for _, v in web_moved))}, por debajo del 35 % que llevan "
                      f"AGG y LQD: entonces cambia un {pct(self.runs[('web-default', 'maxGlobal', 0.25)]['turnover_vs_base'])}", self.verdict)
        self.assertIn("auditorias/sensibilidad-topes-2026-12-24.json", self.verdict)
        second = next(r for r in self.stability["rows"] if r["date"] == a["date"])["same_day_seed_turnover"]
        self.assertEqual(second, 0)
        self.assertIn("y no cambia con otra semilla", self.verdict)



class CashYieldAudit(unittest.TestCase):
    """The cash mode of the same script, on the same sealed inputs, quoted by the backlog and the verdict."""

    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(CASH_AUDIT.read_text(encoding="utf-8"))
        cls.caps = json.loads(AUDIT.read_text(encoding="utf-8"))
        cls.backlog = flat((ROOT / "docs/pendientes.md").read_text(encoding="utf-8"))
        cls.verdict = flat((ROOT / "docs/conclusion-validacion-predictiva.md").read_text(encoding="utf-8"))
        cls.runs = {(r["kind"], r["cash_yield"]): r for r in cls.audit["runs"]}

    def moved(self, kind, changed=True):
        return sorted(y for (k, y), r in self.runs.items() if k == kind and y and (r["turnover_vs_base"] > 1e-9) == changed)

    def test_it_runs_on_the_inputs_of_the_cap_audit(self):
        script = (ROOT / "scripts/cap_sensitivity_audit.mjs").read_text(encoding="utf-8")
        self.assertIn("export const CASH_YIELDS = [0.01, 0.02, 0.03, 0.04];", script)
        self.assertIn("preset.settings.mandate = { ...preset.settings.mandate, ...mandate };", script)
        a = self.audit
        self.assertEqual(a["schema"], "cash-yield-sensitivity-v1")
        self.assertTrue(a["research_only"] and a["frozen_inputs"] and a["base_reproduces_sealed"])
        for key in ("engine_version", "date", "sealed", "seed", "market_commit", "market_sha256", "volatility_commit",
                    "volatility_sha256", "reference_search", "web_default"):
            self.assertEqual(a[key], self.caps[key], key)
        self.assertEqual((a["default_cash_yield"], a["minimum_cash"], a["cash_yields"]), (0, 0.05, [0.01, 0.02, 0.03, 0.04]))
        self.assertEqual(set(self.runs), {(k, y) for k in ("reference", "web-default") for y in (0, 0.01, 0.02, 0.03, 0.04)})
        for kind in ("reference", "web-default"):
            base = self.runs[(kind, 0)]
            caps_base = next(r for r in self.caps["runs"] if r["kind"] == kind and r["rule"] is None)
            self.assertEqual(turnover(base["positions"], caps_base["positions"]), 0, kind)
        for run in a["runs"]:
            base = self.runs[(run["kind"], 0)]
            self.assertAlmostEqual(run["turnover_vs_base"], turnover(base["positions"], run["positions"]), places=12)
            self.assertEqual(run["cash_weight"], next(p["weight"] for p in run["positions"] if p["symbol"] == "CASH"))
            self.assertEqual(run["status"], "proposed")

    def test_the_backlog_and_the_verdict_quote_it(self):
        same, changed = self.moved("reference", False), self.moved("reference")
        turnovers = {round(self.runs[("reference", y)]["turnover_vs_base"], 9) for y in changed}
        self.assertEqual(len(turnovers), 1)
        moved_to = self.runs[("reference", changed[0])]["positions"]
        self.assertTrue(all(self.runs[("reference", y)]["positions"] == moved_to for y in changed))
        weights = ", ".join(f"{p['symbol']} {pct(p['weight'])}" for p in moved_to if p["symbol"] != "CASH")
        cash = pct(next(p["weight"] for p in moved_to if p["symbol"] == "CASH"))
        self.assertEqual(self.moved("web-default"), [])
        self.assertEqual({r["cash_weight"] for r in self.audit["runs"]}, {self.audit["minimum_cash"]})
        rate = next(r["value"] for r in json.loads(subprocess_show(self.audit["market_commit"]))["macro"] if r["id"] == "DGS3MO")
        for phrase in (
            f"remunerado al {listed(same)} la sellada sale igual; al {listed(changed)} cambia un {pct(turnovers.pop())}, "
            f"a {weights} y efectivo {cash}",
            f"La de la web sale igual con los {['dos', 'tres', 'cuatro', 'cinco'][len(self.moved('web-default', False)) - 2]}.",
            f"En ninguna corrida pasa el efectivo del mínimo del {pct(self.audit['minimum_cash'])}, aunque las letras a tres meses "
            f"rendían ese día un {f'{rate:.2f}'.replace('.', ',')} %",
        ):
            self.assertIn(phrase, self.backlog)
        self.assertIn(f"Remunerar el efectivo al {listed(changed)}, en vez del 0 % por defecto, la cambia un "
                      f"{pct(self.runs[('reference', changed[0])]['turnover_vs_base'])}", self.verdict)
        self.assertIn(f"Remunerar el efectivo hasta un {pct(max(self.moved('web-default', False)))} no la cambia", self.verdict)


def subprocess_show(commit):
    import subprocess
    return subprocess.run(["git", "show", f"{commit}:dist/data/market.json"], cwd=ROOT, capture_output=True, check=True).stdout


class WithholdingAudit(unittest.TestCase):
    """The withholding mode of the same script, on the same sealed inputs, quoted by the backlog and the verdict."""

    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(WITHHOLDING_AUDIT.read_text(encoding="utf-8"))
        cls.caps = json.loads(AUDIT.read_text(encoding="utf-8"))
        cls.backlog = flat((ROOT / "docs/pendientes.md").read_text(encoding="utf-8"))
        cls.verdict = flat((ROOT / "docs/conclusion-validacion-predictiva.md").read_text(encoding="utf-8"))
        cls.runs = {(r["kind"], r["withholding"]): r for r in cls.audit["runs"]}

    def moved(self, kind, changed=True):
        return sorted(y for (k, y), r in self.runs.items() if k == kind and y and (r["turnover_vs_base"] > 1e-9) == changed)

    def test_it_runs_on_the_inputs_of_the_cap_audit(self):
        script = (ROOT / "scripts/cap_sensitivity_audit.mjs").read_text(encoding="utf-8")
        self.assertIn("export const WITHHOLDINGS = [0.10, 0.15, 0.20, 0.30];", script)
        self.assertIn("mandate: { dividendWithholding: value }", script)
        policy = (ROOT / "dist/assets/js/policy.mjs").read_text(encoding="utf-8")
        self.assertIn('  dividendPolicy: "cash",\n  dividendWithholding: 0,\n', policy)
        a = self.audit
        self.assertEqual(a["schema"], "withholding-sensitivity-v1")
        self.assertTrue(a["research_only"] and a["frozen_inputs"] and a["base_reproduces_sealed"])
        for key in ("engine_version", "date", "sealed", "seed", "market_commit", "market_sha256", "volatility_commit",
                    "volatility_sha256", "reference_search", "web_default"):
            self.assertEqual(a[key], self.caps[key], key)
        self.assertEqual((a["default_withholding"], a["dividend_policy"], a["withholdings"]), (0, "cash", [0.1, 0.15, 0.2, 0.3]))
        self.assertEqual(set(self.runs), {(k, y) for k in ("reference", "web-default") for y in (0, 0.1, 0.15, 0.2, 0.3)})
        for kind in ("reference", "web-default"):
            caps_base = next(r for r in self.caps["runs"] if r["kind"] == kind and r["rule"] is None)
            self.assertEqual(turnover(self.runs[(kind, 0)]["positions"], caps_base["positions"]), 0, kind)
        for run in a["runs"]:
            base = self.runs[(run["kind"], 0)]
            self.assertAlmostEqual(run["turnover_vs_base"], turnover(base["positions"], run["positions"]), places=12)
            yields = a["distribution_yields"][run["kind"]]
            expected = sum(p["weight"] * (0 if p["symbol"] == "CASH" else yields[p["symbol"]]) for p in run["positions"])
            self.assertAlmostEqual(run["distribution_yield"], expected, places=5)
            self.assertEqual(run["status"], "proposed")

    def test_the_backlog_and_the_verdict_quote_it(self):
        same, changed = self.moved("reference", False), self.moved("reference")
        self.assertEqual(same, [0.1])
        self.assertEqual(changed, [0.15, 0.2, 0.3])
        moved_to = self.runs[("reference", changed[0])]
        self.assertTrue(all(self.runs[("reference", y)]["positions"] == moved_to["positions"] for y in changed))
        base = self.runs[("reference", 0)]
        weights = lambda run: {p["symbol"]: p["weight"] for p in run["positions"]}
        before, after = weights(base), weights(moved_to)
        self.assertEqual((before.get("AGG", 0), after["AGG"]), (0, 0.35))
        self.assertEqual((before["IGSB"], after.get("IGSB", 0)), (0.25, 0))
        self.assertEqual((before["LQD"], after["LQD"]), (0.35, 0.25))
        self.assertEqual(before["SPY"], after["SPY"])
        web = self.runs[("web-default", 0)]
        self.assertEqual(self.moved("web-default"), [])
        two = lambda v: f"{v * 100:.2f}".replace(".", ",") + " %"
        for phrase in (
            f"con una retención del 10 %, 15 %, 20 % y 30 % sobre todos los repartos, rejilla fijada antes de correr; el 30 % es lo que "
            "EE. UU. retiene por ley a los no residentes sin convenio.",
            f"La sellada sale igual con el {pct(same[0])}; con el {pct(changed[0])} o más cambia un {pct(moved_to['turnover_vs_base'])}: "
            f"entra AGG con un {pct(after['AGG'])}, sale IGSB y LQD baja del {pct(before['LQD'])} al {pct(after['LQD'])}, y sus repartos "
            f"bajan del {two(base['distribution_yield'])} al {two(moved_to['distribution_yield'])} al año.",
            f"La de la web, que reparte un {two(web['distribution_yield'])}, sale igual con las cuatro",
        ):
            self.assertIn(phrase, self.backlog)
        self.assertIn(f"y retener un {pct(changed[0])} o más de los repartos, un {pct(moved_to['turnover_vs_base'])} "
                      "([retención](auditorias/sensibilidad-retencion-2026-12-24.json))", self.verdict)
        self.assertIn(f"ni retener hasta un {pct(max(self.moved('web-default', False)))} de los repartos", self.verdict)

if __name__ == "__main__":
    unittest.main()
