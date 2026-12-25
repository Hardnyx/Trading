"""The verdicts of the conclusion must be the ones stored by each registered test."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDITS = ROOT / "docs/auditorias"
WORDS = {"supported": "Respaldada", "not-supported": "No respaldada", "inconclusive": "Inconclusa"}
STOCKS, WEB = "horizontes-acciones-2011-2022", "propuesta-web-1966-2022-enmienda-1"
YEAR, SINGLE = "perdida-caida-1966-2022", "cartera-acciones-2011-2022-enmienda-1"
ABROAD, DURATION_ABROAD = "bonos-internacionales-1960-2020", "duracion-internacional-1960-2020"
# A row that joins several tests lists all of them: every one must have its verdict.
CLAIMS = {
    "El rendimiento al vencimiento anticipa los bonos a un año": ("valuation-anchor-oos-1900-2018", "bond_anchor", "verdict"),
    "El rendimiento al vencimiento anticipa los bonos a un año, fuera de EE. UU.": (ABROAD, "yield_anchor", "verdict"),
    "El diferencial de plazos anticipa los bonos largos": ("laboratorio-fondo-v1", "L2", "verdict"),
    "El diferencial de plazos anticipa los bonos largos, fuera de EE. UU.": (ABROAD, "term_spread", "verdict"),
    "Los beneficios anticipan las acciones a un año": ("valuation-anchor-oos-1900-2018", "equity_anchor", "verdict"),
    "Los beneficios anticipan las acciones a cinco años": ("laboratorio-fondo-v1", "L1", "5_years", "engine_trailing_earnings", "verdict"),
    "Los beneficios anticipan las acciones a diez años": ("laboratorio-fondo-v1", "L1", "10_years", "engine_trailing_earnings", "verdict"),
    "El motor ordena las acciones mejor que beneficio/precio a un mes": [("orden-acciones-2011-2022", "verdicts", "H1"), (STOCKS, "verdicts", "ic:1")],
    "El motor ordena las acciones mejor que beneficio/precio a 3 y 12 meses": [(STOCKS, "verdicts", f"ic:{h}") for h in (3, 12)],
    "Lo que espera de cada acción acierta más que su media histórica, a 1, 3 y 12 meses": [(STOCKS, "verdicts", f"mse:{h}") for h in (1, 3, 12)],
    "El orden del motor acierta sin contar el mercado": ("orden-acciones-2011-2022", "verdicts", "H2"),
    "Un modelo publicado de la literatura ordena mejor": ("orden-acciones-2011-2022", "verdicts", "H3"),
    "La pérdida anual se cumple": ("riesgo-fondo-1928-2018", "verdicts", "C_yearly_loss_figure"),
    "La pérdida anual que la web muestra con su propuesta se cumple": (WEB, "final_verdicts", "shown_loss"),
    "La probabilidad de perder en un año acierta más que la historia": (YEAR, "verdicts", "loss_probability"),
    "La caída máxima de 1 de cada 20 años se cumple": (YEAR, "verdicts", "largest_fall"),
    "La pérdida mensual original se cumple": ("riesgo-fondo-1928-2018", "verdicts", "A_monthly_calibration"),
    "La pérdida mensual corregida se cumple": ("perdida-mensual-1992-2021", "verdicts", "A_monthly_loss_holds"),
    "La corrección mejora a la original": ("perdida-mensual-1992-2021", "verdicts", "B_better_than_the_replaced_forecast"),
    "La pérdida mensual se cumple en SPY y tres cestas": ("price-risk-oos-2008-2019", "A_calibration", "verdict"),
    "El modelo mejora a un EWMA sencillo": ("price-risk-oos-2008-2019", "B_improvement", "verdict"),
    "El modelo anticipa el riesgo del mes siguiente": ("riesgo-fondo-1928-2018", "verdicts", "B_anticipates_risk"),
    "Ajustar las acciones por volatilidad mejora la mezcla": ("momento-riesgo-costos", "us_1964_2018", "verdict"),
    "La misma regla mejora fuera de EE. UU.": ("momento-riesgo-costos", "abroad_1995_2021", "verdict"),
    "Elegir la duración de los bonos según la curva mejora": ("duracion-curva-1937-2018", "verdict"),
    "Elegir la duración de los bonos según la curva mejora, fuera de EE. UU.": (DURATION_ABROAD, "verdict"),
    "La propuesta automática de la web gana a la mezcla del fondo": (WEB, "final_verdicts", "growth:deployed"),
    "La propuesta automática gana a la misma mezcla a igual riesgo": (WEB, "final_verdicts", "same_risk:deployed"),
    "La propuesta automática gana a acciones y efectivo con la misma beta": (WEB, "final_verdicts", "same_beta:deployed"),
    "Una variante con más acciones gana a la mezcla del fondo": (WEB, "final_verdicts", "growth:risk_only"),
    "Esa variante gana a la misma mezcla a igual riesgo": (WEB, "final_verdicts", "same_risk:risk_only"),
    "La web, con las acciones sueltas permitidas, gana a la mezcla del fondo": (SINGLE, "final_verdicts", "growth:stocks"),
    "La web, con las acciones sueltas permitidas, gana a la misma mezcla a igual riesgo": (SINGLE, "final_verdicts", "same_risk:stocks"),
    "Permitir acciones sueltas mejora la propuesta de la web": (SINGLE, "final_verdicts", "stocks_added:stocks"),
    "El motor registrado, que también puede comprar acciones sueltas, gana a la mezcla del fondo, a esa mezcla a igual riesgo o a la web sin acciones":
        [(SINGLE, "final_verdicts", f"{k}:reference") for k in ("growth", "same_risk", "stocks_added")],
}


def stored(file, *path):
    value = json.loads((AUDITS / f"{file}.json").read_text(encoding="utf-8"))
    for key in path:
        value = value[key]
    return value


def verdict(paths):
    found = {WORDS[stored(*path)] for path in (paths if isinstance(paths, list) else [paths])}
    return found.pop() if len(found) == 1 else found


class ValidationConclusionTests(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "docs/conclusion-validacion-predictiva.md").read_text(encoding="utf-8")
        rows = re.findall(r"^\| ([^|]+) \|[^|]+\|[^|]+\| (?:\[)?\*\*([^*]+)\*\*(?:\]\(([^)]+)\))? \|$", self.text, re.M)
        self.rows = {claim: (verdict, link) for claim, verdict, link in rows}

    def test_every_verdict_is_the_stored_one(self):
        self.assertEqual({c: v for c, (v, _) in self.rows.items()}, {c: verdict(paths) for c, paths in CLAIMS.items()})

    def test_the_count_of_claims_is_the_one_stated(self):
        found = [v for v, _ in self.rows.values()]
        self.assertIn(f"De las {len(found)} afirmaciones evaluadas, {found.count('Respaldada')} están respaldadas, "
                      f"{found.count('No respaldada')} no lo están y {found.count('Inconclusa')} quedan inconclusas.", self.text)

    def test_every_link_exists(self):
        for link in re.findall(r"\]\(([^)#]+)", self.text):
            self.assertTrue((ROOT / "docs" / link).exists(), link)

    def test_the_correction_for_many_tests_is_the_one_stated(self):
        ranking = stored("orden-acciones-2011-2022", "primary")
        values = {
            "spread": stored("laboratorio-fondo-v1", "L2", "p_one_sided"),
            "carry_abroad": stored(ABROAD, "yield_anchor", "primary", "p_one_sided"),
            "spread_abroad": stored(ABROAD, "term_spread", "primary", "p_one_sided"),
            "carry": stored("valuation-anchor-oos-1900-2018", "bond_anchor", "primary", "p_one_sided"),
            "earnings": stored("valuation-anchor-oos-1900-2018", "equity_anchor", "primary", "p_one_sided"),
            "duration": stored("duracion-curva-1937-2018", "bootstrap_p_one_sided"),
            "duration_abroad": stored(DURATION_ABROAD, "primary", "bootstrap_p_one_sided"),
            "timing": stored("momento-riesgo-costos", "us_1964_2018", "bootstrap_p_one_sided"),
            "abroad": stored("momento-riesgo-costos", "abroad_1995_2021", "bootstrap_p_one_sided"),
            "month": max(x["one_sided_p"] for x in stored("riesgo-fondo-1928-2018", "B")),
            "monthly": stored("perdida-mensual-1992-2021", "B", "one_sided_p"),
            "loss_year": max(stored(YEAR, "loss_probability", k, "one_sided_p") for k in ("fund_mix", "proposal")),
            **{h: ranking[h]["one_sided_p"] for h in ("H1", "H2", "H3")},
            **{k: v["one_sided_p"] for k, v in stored(STOCKS, "primary").items()},
            **{k: v["one_sided_p"] for k, v in stored(WEB, "final_least_favourable").items()},
            **{k: v["one_sided_p"] for k, v in stored(SINGLE, "final_least_favourable").items()}}
        adjusted, worst = {}, 0
        for i, name in enumerate(sorted(values, key=values.get)):
            worst = max(worst, min(1, values[name] * (len(values) - i)))
            adjusted[name] = worst
        self.assertEqual(len(values), 32)
        self.assertEqual([k for k, p in adjusted.items() if p < 0.05], ["carry_abroad", "spread_abroad", "spread"])
        self.assertLess(max(adjusted["carry_abroad"], adjusted["spread_abroad"]), 0.002)
        self.assertIn("treinta y dos con valor p", self.text)
        self.assertIn("(Holm, p < 0,002)", self.text)
        for name, shown in (("spread", "0,015"), ("carry", "0,19"), ("timing", "0,89")):
            self.assertEqual(f"{adjusted[name]:.{len(shown) - 2}f}".replace(".", ","), shown)
            self.assertIn(shown, self.text)


if __name__ == "__main__":
    unittest.main()
