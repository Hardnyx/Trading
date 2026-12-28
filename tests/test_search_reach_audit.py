"""The audit of what the search hands to the final choice, and the texts that quote it."""
import json
import unittest
from pathlib import Path

from test_valuation_addition_audit import es

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "docs/auditorias/alcance-busqueda-2026-12-24.json"
KINDS = ("reference", "web-default")
TAGS = {"reference": "ref", "web-default": "web"}


def flat(path):
    return " ".join((ROOT / path).read_text(encoding="utf-8").split())


def thousands(n):
    return f"{n:,}".replace(",", ".")


class SearchReachAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = json.loads(RECORD.read_text(encoding="utf-8"))
        cls.fixed = json.loads((ROOT / cls.record["fixed_mix_record"]).read_text(encoding="utf-8"))

    def test_it_reruns_the_fixed_mix_searches_and_keeps_their_choices(self):
        self.assertEqual(self.record["fixed_mix_record"], "docs/auditorias/combinaciones-fijas-2026-12-24.json")
        self.assertEqual(self.record["engine_version"], self.fixed["engine_version"])
        self.assertEqual([r["date"] for r in self.record["rows"]], [r["date"] for r in self.fixed["rows"]])
        for row, old in zip(self.record["rows"], self.fixed["rows"]):
            for kind in KINDS:
                self.assertEqual(row[kind]["searched"], old[kind]["pool"]["searched"])
                self.assertEqual(row[kind]["chosen"], old[kind]["engine"]["positions"])
                self.assertEqual(row[kind]["chosen_fixed"], old[kind]["chosen_in"]["fixed"])

    def total(self, kind, field):
        out = {}
        for row in self.record["rows"]:
            for key, count in row[kind][field].items():
                out[int(key)] = out.get(int(key), 0) + count
        return out

    def numbers(self):
        summary, pct = self.record["summary"], lambda v: f"{es(v * 100, 0)} %"
        n = {"days": self.record["days"]}
        for kind in KINDS:
            s, tag, positions = summary[kind], TAGS[kind], self.total(kind, "positions")
            # What the wording takes for granted.
            self.assertEqual(s["runs"], self.record["days"])
            self.assertEqual(s["searched_as_recorded"], self.record["days"])
            self.assertEqual(sum(positions.values()), s["own"])
            self.assertEqual((s["positions"]["median"], s["positions"]["max"]), (7, 7))
            self.assertEqual(s["largest_weight_percent"]["max"], round(self.fixed["fixed_weights"]["pair"] * 100))
            self.assertTrue(s["nearest_zero_when_searched"])
            self.assertGreater(s["two_at_35"], 0)
            n[f"{tag}_own"] = thousands(s["own"])
            n[f"{tag}_six"] = pct((positions.get(6, 0) + positions.get(7, 0)) / s["own"])
            n[f"{tag}_largest"] = f"{s['largest_weight_percent']['median']} %"
            n[f"{tag}_two"] = s["two_at_35"]
            n[f"{tag}_near"] = {k: pct(v) for k, v in s["nearest_to_chosen_fixed"].items()}
        self.assertEqual(n["ref_largest"], n["web_largest"])
        near = [r[k]["nearest"] for r in self.record["rows"] for k in KINDS if r[k]["chosen_fixed"]]
        n["near_fewest"], n["near_most"] = min(x["positions"] for x in near), max(x["positions"] for x in near)
        n["near_least"] = pct(min(x["turnover"] for x in near))
        self.assertEqual(n["near_least"], n["ref_near"]["min"])
        ref, web = self.fixed["summary"]["reference"], self.fixed["summary"]["web-default"]
        n.update(fixed_days=self.fixed["days"], ref_fixed=ref["chosen_fixed"], web_fixed=web["chosen_fixed"])
        self.assertEqual(ref["chosen_fixed_not_searched"], ref["chosen_fixed"])
        self.assertEqual(web["chosen_fixed_not_searched"], web["chosen_fixed"])
        return n

    def test_item_21_quotes_the_audit(self):
        n = self.numbers()
        self.assertIn(
            f"**Alcance (28-dic-2026, entradas congeladas):** además de una posición del 20 % en cada activo que puede comprar, "
            f"la búsqueda prueba carteras que reparten el capital, salvo el efectivo mínimo, en pasos de 5 % entre hasta 7 activos "
            f"elegidos al azar, hasta completar el 65 % de su presupuesto, y gasta el resto en intercambios de un 5 % a partir de "
            f"una de sus 8 mejores candidatas. [`search_reach_audit.mjs`](../scripts/search_reach_audit.mjs) repitió las búsquedas "
            f"de la auditoría de combinaciones fijas, los {n['days']} días de la sellada y de la web, y describió las candidatas que "
            f"entregan a la elección final, sin las mezclas pasivas: {n['ref_own']} y {n['web_own']}. El {n['ref_six']} y el "
            f"{n['web_six']} llevan 6 o 7 posiciones además del efectivo, y la mediana pone un {n['ref_largest']} en la mayor. Solo "
            f"{n['ref_two']} y {n['web_two']} llevan dos al 35 %, el tope por activo, como las combinaciones fijas. La más cercana "
            f"a la combinación fija elegida lleva de {n['near_fewest']} a {n['near_most']} posiciones y difiere de ella en entre un "
            f"{n['ref_near']['min']} y un {n['ref_near']['max']} de la cartera en la sellada, con mediana del "
            f"{n['ref_near']['median']}, y en entre un {n['web_near']['min']} y un {n['web_near']['max']} en la de la web "
            f"([auditoría](auditorias/alcance-busqueda-2026-12-24.json)). La búsqueda explora sobre todo carteras repartidas, y "
            f"las concentradas que elige el motor le llegan por las combinaciones del código. Describe dónde busca, no dónde están "
            f"las buenas carteras ni qué rinden; cambiar el generador sería un cambio de modelo, con su cohorte.",
            flat("docs/pendientes.md"))

    def test_the_verdict_and_the_readme_quote_it(self):
        n = self.numbers()
        self.assertIn(
            f"la estabilidad de la de la web la da esa combinación fija. La búsqueda reparte la cartera: el {n['ref_six']} de sus "
            f"candidatas en la sellada y el {n['web_six']} en la de la web llevan 6 o 7 posiciones, y la más cercana a la "
            f"combinación elegida difería de ella en un {n['near_least']} o más "
            f"([alcance](auditorias/alcance-busqueda-2026-12-24.json)).",
            flat("docs/conclusion-validacion-predictiva.md"))
        nospace = lambda text: text.replace(" %", "%")
        self.assertIn(
            nospace(f"Las referencias sencillas llevan pesos escritos en el código: cada par de fondos de bonos o el benchmark al "
                    f"35 %, solo o con un tercero al 25 %, y el resto en efectivo. Con la versión {self.record['engine_version']}, la "
                    f"elegida fue una de ellas en {n['ref_fixed']} de las {n['fixed_days']} propuestas selladas del 28-oct al 24-dic "
                    f"de 2026 y en los {n['web_fixed']} días de la propuesta por defecto de la web, y la búsqueda no había encontrado "
                    f"ninguna: el {n['ref_six']} y el {n['web_six']} de sus candidatas llevan 6 o 7 posiciones "
                    f"([combinaciones fijas](docs/auditorias/combinaciones-fijas-2026-12-24.json), "
                    f"[alcance](docs/auditorias/alcance-busqueda-2026-12-24.json))."),
            flat("README.md"))
        self.assertEqual((self.fixed["first_date"], self.fixed["last_date"]), ("2026-10-28", "2026-12-24"))
        self.assertEqual((self.fixed["fixed_weights"]["pair"], self.fixed["fixed_weights"]["third"]), (0.35, 0.25))


if __name__ == "__main__":
    unittest.main()
