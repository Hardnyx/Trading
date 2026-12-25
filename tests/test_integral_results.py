"""The figures of both integral reports must be the ones stored by each registered test."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import web_proposal_history_score as scorer

DESIGN = json.loads(scorer.DESIGN.read_text(encoding="utf-8"))
WORDS = {"supported": "Respaldada", "not-supported": "No respaldada", "inconclusive": "Inconclusa"}


def stored(name):
    return json.loads((ROOT / f"docs/auditorias/{name}.json").read_text(encoding="utf-8"))


def es(value, places, sign=False):
    value = round(value, places) or 0.0
    return f"{value:{'+' if sign and value else ''}.{places}f}".replace(".", ",").replace("-", "−")


def chance(p):
    return "p < 0,001" if p < .001 else f"p = {es(p, 3 if p < .1 else 2)}"


class PredictiveReport(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "docs/resultados-predictivos-integrales.md").read_text(encoding="utf-8")

    def test_expected_return_of_each_stock(self):
        data = stored("horizontes-acciones-2011-2022")
        for months, name in ((1, "1 mes"), (3, "3 meses"), (12, "12 meses")):
            level, order, cover = data["primary"][f"mse:{months}"], data["primary"][f"ic:{months}"], data["coverage"][str(months)]
            error = [100*v/level["reference_error"] for v in (level["mean"], *level["interval95"])]
            ic = [order["mean"], *order["interval95"]]
            p = [es(t["one_sided_p"], 3 if t["one_sided_p"] < .1 else 2) for t in (level, order)]
            self.assertIn(f"| {name} | {cover['origins']} · {cover['forecasts']:,}".replace(",", ".") +
                          f" | {es(error[0], 1)} % menos ({es(error[1], 1, True)} a {es(error[2], 1, True)}) | {p[0]} | "
                          f"{es(ic[0], 3, True)} ({es(ic[1], 3, True)} a {es(ic[2], 3, True)}) | {p[1]} | Inconclusas |", self.text)
        self.assertEqual(set(data["verdicts"].values()), {"inconclusive"})
        year = data["against_common_mean"]["mse:12"]
        self.assertIn(f"se equivoca un {es(-100*year['mean']/year['reference_error'], 1)} % menos que el motor", self.text)

    def test_announced_losses(self):
        cells, lines = stored("riesgo-fondo-1928-2018")["descriptive"], self.text.split("## H4.2")[1].splitlines()
        for key, name in (("1_sessions", "1 día"), ("5_sessions", "1 semana"), ("21_sessions", "1 mes"), ("yearly", "1 año")):
            line = next(x for x in lines if x.startswith(f"| {name} |"))
            for target in ("us_market", "fund_mix"):
                if key == "yearly":
                    n = next(c for c in stored("riesgo-fondo-1928-2018")["C"] if c["target"] == target)
                else:
                    n, gain = cells[target][key]["coverage"], cells[target][key]["crps_gain_over_constant_risk"]
                    self.assertIn(f"{es(100*gain['relative'], 1, True)} %, {chance(gain['one_sided_p'])}", line)
                self.assertIn(f"{n['exceptions']} de {n['origins']} ({es(100*n['rate'], 1)} %)", line)
        monthly = stored("perdida-mensual-1992-2021")
        hits = [c["exceptions"] for c in monthly["A"]]
        self.assertIn(f"{hits[0]}, {hits[1]} y {hits[2]} de {monthly['A'][0]['origins']}", self.text)
        self.assertIn(f"{es(100*monthly['B']['relative'], 1, True)} % sobre la anterior, {chance(monthly['B']['one_sided_p'])}", self.text)


    def test_loss_and_largest_fall_of_a_year(self):
        data = stored("perdida-caida-1966-2022")
        loss = {**data["loss_probability"], "market": data["descriptive"]["market_loss_probability"]}
        for key, name in (("fund_mix", "Mezcla del fondo, 70/25/5"), ("proposal", "Propuesta de la web"), ("market", "Fondo de acciones de EE. UU.")):
            x, fall = loss[key], data["largest_fall"][key]
            tail = "< 0,001" if fall["excess_p"] < .001 else es(fall["excess_p"], 3)
            self.assertIn(f"| {name} | {es(x['announced_with_loss'], 1)} y {x['with_loss']} de {x['years']} | "
                          f"{es(100*x['gain']/x['brier_history'], 1)} % menor | {es(x['one_sided_p'], 2)} | "
                          f"{fall['worse']} de {fall['years']} ({es(100*fall['rate'], 1)} %) | {tail} |", self.text)
        verdicts = [WORDS[data["verdicts"][k]] for k in ("loss_probability", "largest_fall")]
        self.assertIn(f"| **Veredicto** | | **{verdicts[0]}** | | **{verdicts[1]}** | |", self.text)
        rates = [20*data["largest_fall"][k]["rate"] for k in ("fund_mix", "proposal")]
        self.assertIn(f"Se superó entre {es(rates[0], 1)} y {es(rates[1], 1)} veces más a menudo de lo previsto", self.text)
        worse = [d for d, *_ in data["descriptive"]["proposal"]["worse_than_announced"]]
        self.assertIn(f"{sum(d < '1987' for d in worse)} de los {len(worse)} años peores de la propuesta", self.text)


class EconomicReport(unittest.TestCase):
    COMPARISONS = {"growth:deployed": "Propuesta automática frente a la mezcla del fondo", "same_risk:deployed": "Propuesta automática a igual riesgo",
                   "same_beta:deployed": "Propuesta automática frente a acciones y efectivo con la misma beta",
                   "growth:risk_only": "Variante frente a la mezcla del fondo", "same_risk:risk_only": "Variante a igual riesgo"}
    ACCOUNTS = (("deployed", "own", "Propuesta automática"), ("risk_only", "own", "Variante"), ("deployed", "mix", "Mezcla del fondo, 70/25/5"),
                ("deployed", "mandate", "Mezcla más prudente, 50/45/5"), ("deployed", "same_risk", "Mezcla del fondo, al riesgo de la propuesta"),
                ("risk_only", "same_risk", "Mezcla del fondo, al riesgo de la variante"),
                ("deployed", "bonds", "Solo bonos, AGG 95 %"), ("deployed", "same_beta", "Acciones y efectivo con la misma beta"),
                ("deployed", "hold", "Mantener la primera propuesta"))

    def setUp(self):
        self.text = (ROOT / "docs/resultados-economicos-integrales.md").read_text(encoding="utf-8")
        self.first, self.final = stored("propuesta-web-1966-2022"), stored("propuesta-web-1966-2022-enmienda-1")

    def test_comparisons(self):
        def cell(data, key):
            x = data["primary"][key]
            return f"{es(100*x['yearly'], 1, True)} ({es(100*x['interval95'][0], 1, True)} a {es(100*x['interval95'][1], 1, True)})"
        for key, name in self.COMPARISONS.items():
            p = self.final["final_least_favourable"][key]["one_sided_p"]
            self.assertIn(f"| {name} | {cell(self.first, key)} | {cell(self.final, key)} | {es(p, 3 if p < .1 else 2)} | "
                          f"**{WORDS[self.final['final_verdicts'][key]]}** |", self.text)

    def test_what_the_loss_of_credit_changes(self):
        both, credit = (self.first, self.final), "with_the_credit_loss_of_the_engine"
        gains = [100*(d[credit][k]["yearly"] - d["primary"][k]["yearly"]) for d in both for k in d["primary"]]
        self.assertIn(f"todas las diferencias mejoran entre {es(min(gains), 1)} y {es(max(gains), 1)} puntos", self.text)
        supported = [{k for k, v in scorer.verdicts([d[credit]], DESIGN)[0].items() if v == "supported"} for d in both]
        self.assertEqual(supported, [{"same_beta:deployed"}, {"same_beta:deployed", "same_risk:risk_only"}])
        limits = [100*v for d in both for k in ("primary", credit) for v in d[k]["same_risk:deployed"]["interval95"]]
        self.assertIn(f"una ventaja de hasta {es(max(limits), 1)} puntos al año sigue siendo posible, y una desventaja de hasta {es(-min(limits), 1)}", self.text)

    def test_what_the_stock_limit_changes(self):
        folder = ROOT / "data/historical/web-proposal-history-v1"
        registered, page = (json.loads((folder / f"{n}.json").read_text())["rebuilt_funds"] for n in ("decisions", "decisions-page-limit"))
        weights = [{d: r["deployed"]["weights"] for d, r in x.items()} for x in (registered, page)]
        changed = sum(weights[0][d] != weights[1][d] for d in registered)
        self.assertIn(f"solo cambia en {changed} de las {len(registered)} fechas", self.text)
        self.assertEqual([sum("SPY" in w for w in x.values()) for x in weights], [2, 3])
        self.assertEqual(sum(set(w) != {"CASH"} for w in weights[0].values()), 54)

    def test_accounts(self):
        for rule, key, name in self.ACCOUNTS:
            a = self.first["accounts"][rule][key]
            self.assertIn(f"| {name} | {es(a['final_value_of_one'], 0)} | {es(100*a['yearly_growth'], 1)} % | {es(100*a['volatility'], 1)} % | "
                          f"{es(100*a['worst_drawdown'], 1)} % | {es(100*a['worst_year'], 1)} % | {a['years_with_loss']} |", self.text)

    def test_shown_figures(self):
        f = self.first["shown_figures"]["deployed"]
        self.assertIn(f"| Rendimiento medio del año | {es(100*f['average_expected'], 1)} % | {es(100*f['average_result'], 1)} % |", self.text)
        self.assertIn(f"| Años con pérdida | {es(f['expected_years_with_loss'], 1)} | {f['years_with_loss']} |", self.text)
        self.assertIn(f"| Años peores que el límite del 5 % | {es(.05*f['origins'], 1)} | {f['exceptions']} |", self.text)
        self.assertEqual(self.final["final_verdicts"]["shown_loss"], "inconclusive")


class SingleStocksReport(unittest.TestCase):
    """Section of the economic report on the option that allows single stocks."""
    def setUp(self):
        text = (ROOT / "docs/resultados-economicos-integrales.md").read_text(encoding="utf-8")
        self.text = text.split("## Con acciones sueltas permitidas, 2011–2022")[1].split("\n## ")[0]
        self.page, self.engine = stored("cartera-acciones-2011-2022"), stored("cartera-acciones-2011-2022-enmienda-1")

    def test_comparisons(self):
        def cell(data, key):
            x = data["primary"][f"{key}:stocks"]
            return f"{es(100*x['yearly'], 1, True)} ({es(100*x['interval95'][0], 1, True)} a {es(100*x['interval95'][1], 1, True)})"
        for key, name in (("growth", "Frente a la mezcla del fondo"), ("same_risk", "Frente a la misma mezcla a igual riesgo"),
                          ("stocks_added", "Frente a la página sin acciones")):
            words = [WORDS[self.engine["final_verdicts"][f"{key}:{rule}"]] for rule in ("stocks", "reference")]
            self.assertIn(f"| {name} | {cell(self.page, key)} | **{words[0]}** | {cell(self.engine, key)} | **{words[1]}** |", self.text)

    def test_accounts(self):
        for data, key, name in ((self.page, "own", "Página con acciones permitidas"), (self.engine, "own", "Motor registrado"),
                                (self.page, "mix", "Mezcla del fondo, 70/25/5"), (self.page, "same_risk", "La misma mezcla, al riesgo de la página")):
            a = data["accounts"][key]
            self.assertIn(f"| {name} | {es(a['final_value_of_one'], 2)} | {es(100*a['yearly_growth'], 1)} % | {es(100*a['volatility'], 1)} % | "
                          f"{es(100*a['worst_drawdown'], 1)} % | {a['years_with_loss']} |", self.text)

    def test_what_was_bought(self):
        stocks = [sum(n > 0 for n in d["stocks_per_decision"].values()) for d in (self.page, self.engine)]
        self.assertEqual([len(d["stocks_per_decision"]) for d in (self.page, self.engine)], [11, 11])
        self.assertEqual(stocks, [0, 0])
        self.assertIn("**Ninguna de las dos compró una sola acción en las 11 fechas.**", self.text)


if __name__ == "__main__":
    unittest.main()
