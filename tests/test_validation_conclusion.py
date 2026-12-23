"""The verdicts of the conclusion must be the ones stored by each registered test."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDITS = ROOT / "docs/auditorias"
WORDS = {"supported": "Respaldada", "not-supported": "No respaldada", "inconclusive": "Inconclusa"}
CLAIMS = {
    "El rendimiento al vencimiento anticipa los bonos a un año": ("valuation-anchor-oos-1900-2018", "bond_anchor", "verdict"),
    "El diferencial de plazos anticipa los bonos largos": ("laboratorio-fondo-v1", "L2", "verdict"),
    "Los beneficios anticipan las acciones a un año": ("valuation-anchor-oos-1900-2018", "equity_anchor", "verdict"),
    "Los beneficios anticipan las acciones a cinco años": ("laboratorio-fondo-v1", "L1", "5_years", "engine_trailing_earnings", "verdict"),
    "Los beneficios anticipan las acciones a diez años": ("laboratorio-fondo-v1", "L1", "10_years", "engine_trailing_earnings", "verdict"),
    "El motor ordena las acciones mejor que beneficio/precio": ("orden-acciones-2011-2022", "verdicts", "H1"),
    "El orden del motor acierta sin contar el mercado": ("orden-acciones-2011-2022", "verdicts", "H2"),
    "Un modelo publicado de la literatura ordena mejor": ("orden-acciones-2011-2022", "verdicts", "H3"),
    "La pérdida anual se cumple": ("riesgo-fondo-1928-2018", "verdicts", "C_yearly_loss_figure"),
    "La pérdida mensual original se cumple": ("riesgo-fondo-1928-2018", "verdicts", "A_monthly_calibration"),
    "La pérdida mensual corregida se cumple": ("perdida-mensual-1992-2021", "verdicts", "A_monthly_loss_holds"),
    "La corrección mejora a la original": ("perdida-mensual-1992-2021", "verdicts", "B_better_than_the_replaced_forecast"),
    "La pérdida mensual se cumple en SPY y tres cestas": ("price-risk-oos-2008-2019", "A_calibration", "verdict"),
    "El modelo mejora a un EWMA sencillo": ("price-risk-oos-2008-2019", "B_improvement", "verdict"),
    "El modelo anticipa el riesgo del mes siguiente": ("riesgo-fondo-1928-2018", "verdicts", "B_anticipates_risk"),
    "Ajustar las acciones por volatilidad mejora la mezcla": ("momento-riesgo-costos", "us_1964_2018", "verdict"),
    "La misma regla mejora fuera de EE. UU.": ("momento-riesgo-costos", "abroad_1995_2021", "verdict"),
    "Elegir la duración de los bonos según la curva mejora": ("duracion-curva-1937-2018", "verdict"),
}


def stored(file, *path):
    value = json.loads((AUDITS / f"{file}.json").read_text(encoding="utf-8"))
    for key in path:
        value = value[key]
    return value


class ValidationConclusionTests(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "docs/conclusion-validacion-predictiva.md").read_text(encoding="utf-8")
        rows = re.findall(r"^\| ([^|]+) \|[^|]+\|[^|]+\| (?:\[)?\*\*([^*]+)\*\*(?:\]\(([^)]+)\))? \|$", self.text, re.M)
        self.rows = {claim: (verdict, link) for claim, verdict, link in rows}

    def test_every_verdict_is_the_stored_one(self):
        self.assertEqual({c: v for c, (v, _) in self.rows.items() if v != "Sin evaluar"},
                         {c: WORDS[stored(*path)] for c, path in CLAIMS.items()})
        self.assertEqual([c for c, (v, _) in self.rows.items() if v == "Sin evaluar"],
                         ["La cartera completa del motor gana a una simple"])

    def test_every_link_exists(self):
        for link in re.findall(r"\]\(([^)#]+)", self.text):
            self.assertTrue((ROOT / "docs" / link).exists(), link)

    def test_the_correction_for_many_tests_is_the_one_stated(self):
        ranking = stored("orden-acciones-2011-2022", "primary")
        values = {
            "spread": stored("laboratorio-fondo-v1", "L2", "p_one_sided"),
            "carry": stored("valuation-anchor-oos-1900-2018", "bond_anchor", "primary", "p_one_sided"),
            "earnings": stored("valuation-anchor-oos-1900-2018", "equity_anchor", "primary", "p_one_sided"),
            "duration": stored("duracion-curva-1937-2018", "bootstrap_p_one_sided"),
            "timing": stored("momento-riesgo-costos", "us_1964_2018", "bootstrap_p_one_sided"),
            "abroad": stored("momento-riesgo-costos", "abroad_1995_2021", "bootstrap_p_one_sided"),
            "month": max(x["one_sided_p"] for x in stored("riesgo-fondo-1928-2018", "B")),
            "monthly": stored("perdida-mensual-1992-2021", "B", "one_sided_p"),
            **{h: ranking[h]["one_sided_p"] for h in ("H1", "H2", "H3")}}
        adjusted, worst = {}, 0
        for i, name in enumerate(sorted(values, key=values.get)):
            worst = max(worst, min(1, values[name] * (len(values) - i)))
            adjusted[name] = worst
        self.assertEqual(len(values), 11)
        self.assertEqual([k for k, p in adjusted.items() if p < 0.05], ["spread"])
        self.assertLess(adjusted["spread"], 0.01)
        for name, shown in (("carry", "0,064"), ("timing", "0,26")):
            self.assertEqual(f"{adjusted[name]:.{len(shown) - 2}f}".replace(".", ","), shown)
            self.assertIn(shown, self.text)


if __name__ == "__main__":
    unittest.main()
