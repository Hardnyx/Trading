"""What the engine would do on a sealed day with the bond profiles of the issuer pages the refresh already reads,
and item 3's quote of it."""
import hashlib
import json
import unittest
from pathlib import Path

from test_valuation_addition_audit import es, listed, portfolio, section, weights

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "docs/auditorias/perfiles-anadidos-2026-12-24.json"
CENSUS = ROOT / "docs/auditorias/censo-elegibles-2026-12-24.json"
PAGES = ["docs/auditorias/paginas-vanguard-2026-12-24.json", "docs/auditorias/paginas-ishares-2026-12-24.json"]
KINDS = ("reference", "web-default")
NUMBERS = {2: "dos", 3: "tres", 4: "cuatro", 5: "cinco", 6: "seis", 7: "siete", 8: "ocho", 9: "nueve", 10: "diez"}


def pct(value):
    return es(value * 100, 0)


class BondProfileAddition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = json.loads(RECORD.read_text(encoding="utf-8"))
        cls.classes = {a["symbol"]: a["class"] for a in json.loads(CENSUS.read_text(encoding="utf-8"))["assets"]}
        cls.rows = {v: {k: {f["symbol"]: f for f in cls.r["funds"][v][k]["funds"]} for k in KINDS} for v in cls.r["variants"]}
        cls.runs = {(r["variant"], r["kind"], r["seed"]): r for r in cls.r["runs"]}

    def with_profiles(self, variant, kind):
        return [r for (v, k, _), r in sorted(self.runs.items(), key=lambda x: str(x[0])) if v == variant and k == kind]

    def test_the_record_names_its_pages_and_their_day(self):
        r = self.r
        self.assertEqual([p["path"] for p in r["page_records"]], PAGES)
        for p in r["page_records"]:
            self.assertEqual(p["sha256"], hashlib.sha256((ROOT / p["path"]).read_bytes()).hexdigest())
        pages = {f["symbol"]: f for path in PAGES for f in json.loads((ROOT / path).read_text(encoding="utf-8"))["funds"]}
        for symbol, profile in r["profiles"].items():
            self.assertEqual(pages[symbol]["kind"], "bond")
            self.assertEqual(profile["source_sha256"], pages[symbol]["sha256"])
            self.assertEqual(profile["observed_at"][:10], r["date"])
            self.assertLessEqual(profile["date"], r["date"])
        self.assertEqual(sorted(r["added"] + r["kept"] + r["missing"] + list(r["refused"])), sorted(r["profiles"]))
        self.assertTrue(r["base_reproduces_sealed"])

    def test_funds_the_engine_already_studied_keep_their_expected_return(self):
        for variant in self.r["variants"]:
            for kind in KINDS:
                t = self.r["funds"][variant][kind]
                before, after = t["studied_funds_before"], t["studied_funds_after"]
                self.assertEqual({s: after[s] for s in before if s in after}, {s: before[s] for s in before if s in after})
                self.assertEqual(sorted(set(before) - set(after)), sorted(set(before) & set(t["sample_removed"])))
                self.assertEqual(sorted(set(after) - set(before)),
                                 sorted(s for s, f in self.rows[variant][kind].items() if f["after"]["status"] == "studied"))

    def test_item_3(self):
        r, text, rows = self.r, section(3), self.rows
        cap, limit = r["rules"]["per_fund_cap"], r["rules"]["max_correlation"]
        plain, analog = rows["as_read"]["reference"], rows["analog_conventions"]["reference"]
        studied = sorted(s for s, f in plain.items() if f["after"]["status"] == "studied")
        outside = sorted(s for s, f in plain.items() if f["after"]["status"] != "studied")
        for variant in r["variants"]:
            for kind in KINDS:
                t = rows[variant][kind]
                self.assertEqual(sorted(t), sorted(r["added"]))
                self.assertTrue(all(f["before"]["status"] == "excluded" for f in t.values()))
                self.assertEqual(sorted(s for s, f in t.items() if f["after"]["status"] == "studied"), studied)
                self.assertEqual({s: f["anchor"] for s, f in t.items()}, {s: f["anchor"] for s, f in rows[variant]["reference"].items()})
        self.assertEqual(outside, ["BNDX"])
        self.assertTrue(plain["BNDX"]["after"]["reason"].startswith("Fuera del mandato"))
        removed = {tuple(r["funds"][v]["reference"]["sample_removed"]) for v in r["variants"]}
        (removed,) = removed
        self.assertTrue(all(self.classes[s] == "direct-equity" for s in removed))
        self.assertTrue(all(not r["funds"][v]["web-default"]["sample_removed"] for v in r["variants"]))
        vanguard = sorted(s for s, p in r["profiles"].items() if p.get("issuer") == "Vanguard")
        others = sorted(set(r["profiles"]) - set(vanguard))
        self.assertEqual(others, ["MUB"])

        known = r["funds"]["as_read"]["reference"]["studied_funds_after"]
        a = lambda rows_, s: rows_[s]["anchor"]["annual"]
        self.assertEqual(r["analogs"], {"BND": "AGG", "VCIT": "LQD", "VCSH": "IGSB"})
        self.assertTrue(a(plain, "VCIT") > known["LQD"] and a(plain, "VCSH") > known["IGSB"])
        self.assertTrue(a(analog, "VCIT") < known["LQD"] and a(analog, "VCSH") < known["IGSB"])
        self.assertTrue(all(plain[s]["bond"]["expectedLoss"] == 0 and plain[s]["bond"]["spreadBeta"] == 0 for s in r["analogs"]))
        self.assertTrue(all(analog[s]["credit_convention"]["expectedLoss"] > 0 for s in r["analogs"]))

        def moved(variant, kind):
            return [s["turnover_vs_base"] for s in r["comparison"][variant][kind]["seeds"]]

        plain_ref = self.with_profiles("as_read", "reference")
        analog_ref = self.with_profiles("analog_conventions", "reference")
        self.assertEqual(len(plain_ref), 4)
        self.assertEqual(r["comparison"]["as_read"]["reference"]["moved_by"], "every_seed")
        distinct = {json.dumps(run["positions"]) for run in plain_ref}
        self.assertTrue(all("VCSH" in weights(run["positions"]) for run in plain_ref))
        self.assertEqual({json.dumps(run["positions"]) for run in analog_ref}, {json.dumps(analog_ref[0]["positions"])})
        self.assertTrue(all("equity" not in self.classes[p["symbol"]] for p in analog_ref[0]["positions"] if p["symbol"] != "CASH"))
        (plain_web,) = self.with_profiles("as_read", "web-default")
        (analog_web,) = self.with_profiles("analog_conventions", "web-default")

        pairs = [(fund, other) for fund, other in r["analogs"].items()]
        with_runs = [run for run in r["runs"] if run["variant"] is not None]
        sums = [max(weights(run["positions"]).get(f, 0) + weights(run["positions"]).get(o, 0) for f, o in pairs) for run in with_runs]
        over = sorted({round(s * 100) for s in sums if s > cap + 1e-9})
        held = {s: [run for run in with_runs if s in weights(run["positions"])] for s in studied}
        never = sorted(s for s, h in held.items() if not h)
        once = sorted(s for s, h in held.items() if len(h) == 1)
        self.assertEqual(once, ["VGLT"])
        (vglt,) = held["VGLT"]
        corr = lambda s: analog[s]["analog"]["correlation"]
        self.assertTrue(corr("VCSH") <= limit and corr("VCIT") <= limit)

        base_ref = self.runs[(None, "reference", r["seed"])]
        expected = [run["metrics"]["expected_return"] for run in plain_ref]
        e1 = lambda value: es(value * 100, 1)
        quote = (
            "**Qué haría el motor con esos perfiles (28-dic-2026, mercado sellado del 24-dic):** a las entradas "
            "congeladas de la propuesta sellada ese día se añadieron los perfiles que traen esas fichas: los de los "
            f"{NUMBERS[len(vanguard)]} fondos de bonos de Vanguard y el de MUB. Antes de correr se fijaron dos variantes: "
            "el motor tal como es, que trata como fondo del Tesoro a todo fondo de bonos sin convención de crédito, y con "
            "la convención del fondo de iShares que sigue un índice del mismo tipo ("
            + ", ".join(f"{f} como {o}" for f, o in list(r["analogs"].items())[:-1]) + " y "
            + "{} como {}".format(*list(r["analogs"].items())[-1]) + "). "
            f"BNDX sigue fuera del mandato; los otros {NUMBERS[len(studied)]} entran a estudio en las dos peticiones, y en "
            f"la propuesta sellada sacan de la muestra a {NUMBERS[len(removed)]} acciones ({listed(list(removed))}); en la "
            "de la web no sale nada. "
            f"Tal como es, el motor ancla VCIT en un {es(a(plain, 'VCIT') * 100, 2)} % y VCSH en un "
            f"{es(a(plain, 'VCSH') * 100, 2)} %, por encima de LQD ({es(known['LQD'] * 100, 2)} %) e IGSB "
            f"({es(known['IGSB'] * 100, 2)} %); como su pérdida esperada y su sensibilidad al diferencial son cero, el "
            "estrés de crédito con que el motor pone a prueba sus candidatas no les cambia nada, y los compra: la "
            f"propuesta sellada cambia con las cuatro semillas, entre el {pct(min(moved('as_read', 'reference')))} % y el "
            f"{pct(max(moved('as_read', 'reference')))} % de la cartera, en {NUMBERS[len(distinct)]} carteras distintas, "
            f"todas con VCSH y con retornos esperados del {e1(min(expected))} % al {e1(max(expected))} %; la de la web "
            f"pasa a {portfolio(plain_web['positions'])}. "
            f"Con las convenciones, VCIT queda en un {es(a(analog, 'VCIT') * 100, 2)} % y VCSH en un "
            f"{es(a(analog, 'VCSH') * 100, 2)} %, por debajo de LQD e IGSB, y el motor los compra igual: las cuatro "
            f"semillas dan {portfolio(analog_ref[0]['positions'])}, sin acciones, con un retorno esperado del "
            f"{e1(analog_ref[0]['metrics']['expected_return'])} % y una probabilidad de cerrar el año con pérdidas del "
            f"{e1(analog_ref[0]['metrics']['loss_probability'])} %, frente al {e1(base_ref['metrics']['expected_return'])} % "
            f"y el {e1(base_ref['metrics']['loss_probability'])} % de la sellada; la web da "
            f"{portfolio(analog_web['positions'])}. "
            f"En {sum(s > cap + 1e-9 for s in sums)} de las {len(with_runs)} corridas con perfiles, un fondo de Vanguard "
            f"y su análogo de iShares suman más que el tope del {pct(cap)} % por fondo: un "
            + " o un ".join(f"{s} %" for s in over) + ". "
            "La regla que impide tener a la vez dos fondos casi iguales solo actúa con una correlación de más de "
            f"{es(limit, 2)}, y la que el motor mide con sus precios diarios es de {es(corr('VCSH'), 2)} entre IGSB y "
            f"VCSH y de {es(corr('VCIT'), 2)} entre LQD y VCIT. {listed(never)} no entran en ninguna cartera; VGLT, con "
            f"un {pct(weights(vglt['positions'])['VGLT'])} % en una. "
            "Mide lo que el motor haría con esas cifras ese día, no si sus anclas pronostican retornos. Antes de "
            "usarlas faltan convenciones de crédito para " + listed(list(r["analogs"])) + ", una regla que cuente como "
            "una sola exposición a dos fondos con los mismos bonos y decidir qué hacer con MUB: es un cambio de "
            "universo y de modelo para después de la activación "
            f"([auditoría](auditorias/{RECORD.name}))."
        )
        self.assertIn(" ".join(quote.split()), text)
        backlog = " ".join((ROOT / "docs/pendientes.md").read_text(encoding="utf-8").split())
        self.assertIn(
            f"**Tope por fondo, no por exposición (28-dic-2026):** con los perfiles de Vanguard añadidos a las entradas "
            f"congeladas del 24-dic, en {sum(s > cap + 1e-9 for s in sums)} de las {len(with_runs)} corridas un fondo de "
            "Vanguard y su análogo de iShares suman un " + " o un ".join(f"{s} %" for s in over) + ", y la regla contra "
            "fondos casi iguales no los separa (pendiente 3).", backlog)


if __name__ == "__main__":
    unittest.main()
