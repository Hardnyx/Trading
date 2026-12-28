"""The audit of the fund combinations whose weights are written in the code, and the backlog text that quotes it."""
import hashlib
import json
import subprocess
import unittest
from pathlib import Path

from test_valuation_addition_audit import es

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "docs/auditorias/combinaciones-fijas-2026-12-24.json"
KINDS = ("reference", "web-default")


def show(commit, path):
    return subprocess.run(["git", "show", f"{commit}:{path}"], cwd=ROOT, check=True, capture_output=True).stdout


class FixedMixAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = json.loads(RECORD.read_text(encoding="utf-8"))
        cls.backlog = " ".join((ROOT / "docs/pendientes.md").read_text(encoding="utf-8").split())

    def test_rows_are_the_sealed_proposals_and_their_frozen_inputs(self):
        rows = self.record["rows"]
        seals = sorted(p for p in (ROOT / "data/forecasts").glob("2026-*.json") if p.stem <= self.record["last_date"])
        current = [json.loads(p.read_text(encoding="utf-8")) | {"date": p.stem} for p in seals]
        current = [s for s in current if s["engine_version"] == self.record["engine_version"]]
        self.assertEqual([r["date"] for r in rows], [s["date"] for s in current])
        for row, seal in zip(rows, current):
            self.assertEqual(row["market_sha256"], seal["market_sha256"])
            self.assertEqual(row["volatility_sha256"], seal["volatility_sha256"])
            self.assertEqual(hashlib.sha256(show(row["market_commit"], "dist/data/market.json")).hexdigest(), seal["market_sha256"])
            self.assertEqual(hashlib.sha256(show(row["volatility_commit"], "dist/data/volatility.json")).hexdigest(), seal["volatility_sha256"])
            sealed = {p["symbol"]: p["weight"] for p in seal["positions"]}
            self.assertEqual({p["symbol"]: p["weight"] for p in row["sealed"]}, sealed)
            self.assertEqual({p["symbol"]: p["weight"] for p in row["reference"]["engine"]["positions"]}, sealed)

    def numbers(self):
        rows, summary, days = self.record["rows"], self.record["summary"], self.record["days"]
        ref, web = summary["reference"], summary["web-default"]
        pct = lambda v: f"{es(v * 100, 0)} %"
        fixed = [r["reference"] for r in rows if r["reference"]["chosen_in"]["fixed"]]
        higher = [r for r in fixed if r["worst_certainty_equivalent"]["without_fixed"] > r["worst_certainty_equivalent"]["with_fixed"]]
        hold = [r["date"] for r in rows if r["reference"]["without_fixed"]["status"] != "proposed"]
        capital = {json.loads((ROOT / "data/forecasts" / f"{r['date']}.json").read_text(encoding="utf-8"))["model_settings"]["capital"] for r in rows}
        shapes = {tuple(p["weight"] for p in r[k]["engine"]["positions"]) for r in rows for k in KINDS if r[k]["chosen_in"]["fixed"]}
        # What the wording takes for granted.
        self.assertEqual(ref["runs"], days)
        self.assertEqual(web["runs"], days)
        self.assertEqual(ref["replica_reproduces"] + web["replica_reproduces"], 2 * days)
        self.assertEqual(ref["chosen_fixed_not_searched"], ref["chosen_fixed"])
        self.assertEqual(web["chosen_fixed_not_searched"], web["chosen_fixed"])
        self.assertEqual(web["chosen_fixed"], days)
        self.assertEqual(web["without_fixed"]["changed"], days)
        self.assertEqual(ref["without_fixed"]["changed"], ref["chosen_fixed"])
        self.assertEqual(len(hold), 1)
        self.assertEqual(ref["without_fixed"]["lower_worst_certainty_equivalent"] + len(higher), ref["without_fixed"]["changed"])
        self.assertEqual(web["without_fixed"]["lower_worst_certainty_equivalent"], days)
        self.assertFalse(any(r["finalists"]["alternative_among_them"] for r in higher))
        self.assertEqual({r["finalists"]["with_fixed"] for r in higher}, {23})
        self.assertEqual(capital, {100000})
        self.assertEqual(shapes, {(0.35, 0.35, 0.25, 0.05)})
        distinct = lambda kind, runs: len({tuple(sorted((p["symbol"], round(p["weight"], 8)) for p in run)) for run in runs})
        portfolios = {k: (distinct(k, [r[k]["engine"]["positions"] for r in rows]), distinct(k, [r[k]["without_fixed"]["positions"] for r in rows])) for k in KINDS}
        self.assertEqual(portfolios["web-default"][0], 1)
        weights = self.record["fixed_weights"]
        months = "ene feb mar abr may jun jul ago sep oct nov dic".split()
        return {
            "days": days, "runs": 2 * days, "pair": pct(weights["pair"]), "third": pct(weights["third"]), "cash": pct(0.05),
            "ref_fixed": ref["chosen_fixed"], "web_fixed": web["chosen_fixed"], "ref_changed": ref["without_fixed"]["changed"],
            "web_changed": web["without_fixed"]["changed"], "ref_turnover": pct(ref["without_fixed"]["mean_turnover_changed"]),
            "web_turnover": pct(web["without_fixed"]["mean_turnover_changed"]),
            "hold": f"{int(hold[0][8:])}-{months[int(hold[0][5:7]) - 1]}",
            "ref_lower": ref["without_fixed"]["lower_worst_certainty_equivalent"], "web_lower": web["without_fixed"]["lower_worst_certainty_equivalent"],
            "higher": len(higher),
            "most": es(max(r["worst_certainty_equivalent"]["without_fixed"] - r["worst_certainty_equivalent"]["with_fixed"] for r in higher) / 100000 * 100, 2),
            "fewest": min(r["finalists"]["fixed_among_them"] for r in higher), "largest": max(r["finalists"]["fixed_among_them"] for r in higher),
            "ref_with": portfolios["reference"][0], "ref_without": portfolios["reference"][1], "web_without": portfolios["web-default"][1],
        }

    def test_item_20_quotes_the_audit(self):
        n = self.numbers()
        self.assertIn(
            f"**Combinaciones fijas (28-dic-2026, entradas congeladas):** la elección final no elige solo entre lo que encuentra la "
            f"búsqueda: el código le añade carteras con los pesos escritos, cada par de fondos de bonos o SPY al {n['pair']}, solo o con "
            f"un tercero al {n['third']}, y el resto en efectivo. [`fixed_mix_audit.mjs`](../scripts/fixed_mix_audit.mjs) repitió las "
            f"{n['days']} propuestas selladas con esta versión del motor, y la que la web propone por defecto esos días, con sus entradas "
            f"congeladas; su copia de la elección final dio la del motor en las {n['runs']} corridas. La sellada es una de esas "
            f"combinaciones en {n['ref_fixed']} de los {n['days']} días y la de la web en los {n['web_fixed']}, y la búsqueda no había "
            f"encontrado ninguna. Con la misma búsqueda y sin ellas, la sellada cambia esos {n['ref_changed']} días, un {n['ref_turnover']} "
            f"de media, y el {n['hold']} se queda en efectivo; la de la web cambia los {n['web_changed']}, un {n['web_turnover']}. Con ellas, la "
            f"de la web es la misma cartera los {n['days']} días y la sellada son {n['ref_with']} distintas; sin ellas serían "
            f"{n['web_without']} y {n['ref_without']}. Con sus propios modelos, sin validar, el motor valora la combinación fija por encima de lo que elige sin ella en {n['ref_lower']} de "
            f"esos {n['ref_changed']} días y en los {n['web_lower']} de la web: la búsqueda no llega a esas carteras sencillas. Los otros "
            f"{n['higher']} días, lo que elige sin ellas vale para el motor hasta un {n['most']} % del capital más, pero con ellas no llega "
            f"a la ronda final, en la que ocupan entre {n['fewest']} y {n['largest']} de las 23 plazas "
            f"([auditoría](auditorias/combinaciones-fijas-2026-12-24.json)). En esos días el modelo elige los fondos y el código pone los "
            f"porcentajes. No dice qué pesos serían los correctos: quitar o cambiar esas combinaciones sería un cambio de modelo, con su cohorte.",
            self.backlog)

    def test_item_22_and_the_verdict_quote_the_audit(self):
        n = self.numbers()
        last = next(r for r in self.record["rows"] if r["date"] == "2026-12-24")
        self.assertTrue(last["reference"]["chosen_in"]["fixed"])
        self.assertEqual([p["weight"] for p in last["sealed"]][:2], [self.record["fixed_weights"]["pair"]] * 2)
        self.assertIn(
            f"**Pesos escritos en el código (28-dic-2026):** el {n['pair']} de la sellada del 24-dic es el peso que el código da a cada "
            f"fondo de las combinaciones que la elección final añade, y no depende del tope por fondo mientras este no baje del {n['pair']}. "
            f"La sellada es una de esas combinaciones en {n['ref_fixed']} de los {n['days']} días con esta versión del motor (pendiente 20).",
            self.backlog)
        verdict = " ".join((ROOT / "docs/conclusion-validacion-predictiva.md").read_text(encoding="utf-8").split())
        self.assertIn(
            f"- **Pesos.** Los porcentajes de la propuesta no los estima el modelo. En {n['ref_fixed']} de las {n['days']} propuestas "
            f"selladas con la versión actual del motor, y en los {n['web_fixed']} días de la que la web propone por defecto, la cartera "
            f"elegida es una de las combinaciones que el código añade a la elección final: dos fondos al {n['pair']}, un tercero al "
            f"{n['third']} y un {n['cash']} de efectivo. La búsqueda no había encontrado ninguna. Sin ellas, con la misma búsqueda, la "
            f"sellada cambiaría esos {n['ref_changed']} días, un {n['ref_turnover']} de media, y la de la web, los {n['web_changed']}, un "
            f"{n['web_turnover']} ([auditoría](auditorias/combinaciones-fijas-2026-12-24.json)). Con ellas, la de la web es la misma "
            f"cartera los {n['days']} días; sin ellas, serían {n['web_without']} carteras distintas, y la sellada, {n['ref_without']} en "
            f"vez de {n['ref_with']}: la estabilidad de la de la web la da esa combinación fija.",
            verdict)


if __name__ == "__main__":
    unittest.main()
