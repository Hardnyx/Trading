"""What the engine would do on a sealed day with the iShares P/E readings it does not use, and item 2's quote of it."""
import hashlib
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "docs/auditorias/valoracion-anadida-2026-12-24.json"
PAGES = "docs/auditorias/paginas-ishares-2026-12-24.json"
CENSUS = ROOT / "docs/auditorias/censo-elegibles-2026-12-24.json"
LINK = "([auditoría](auditorias/valoracion-anadida-2026-12-24.json))"
KINDS = ("reference", "web-default")
MONTHS = "ene feb mar abr may jun jul ago sep oct nov dic".split()


def section(number):
    text = (ROOT / "docs/pendientes.md").read_text(encoding="utf-8")
    found = re.search(rf"^### {number}\. .*?(?=^### |^## |\Z)", text, re.S | re.M)
    return " ".join(found[0].split())


def es(value, decimals):
    return f"{value:.{decimals}f}".replace(".", ",")


def listed(symbols):
    return ", ".join(symbols[:-1]) + (" e " if symbols[-1].startswith("I") else " y ") + symbols[-1]


def day(iso):
    year, month, date = iso.split("-")
    return f"{int(date)}-{MONTHS[int(month) - 1]}"


def weights(positions):
    return {p["symbol"]: p["weight"] for p in positions}


class Record(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = json.loads(RECORD.read_text(encoding="utf-8"))
        cls.pages = json.loads((ROOT / PAGES).read_text(encoding="utf-8"))
        cls.census = {a["symbol"]: a for a in json.loads(CENSUS.read_text(encoding="utf-8"))["assets"]}
        cls.tables = {kind: cls.r["funds"][kind] for kind in KINDS}
        cls.rows = {kind: {f["symbol"]: f for f in cls.tables[kind]["funds"]} for kind in KINDS}

    def test_the_readings_added_are_the_accepted_pages_the_engine_does_not_read(self):
        r = self.r
        self.assertEqual(r["page_record"], PAGES)
        self.assertEqual(r["page_record_sha256"], hashlib.sha256((ROOT / PAGES).read_bytes()).hexdigest())
        self.assertEqual(r["date"], self.pages["census"]["date"])
        unused = sorted(f["symbol"] for f in self.pages["funds"]
                        if f["valuation"]["accepted"] and not f["engine_reads_valuation"])
        self.assertEqual(sorted(r["left_out"]), ["IWM"])
        self.assertEqual(r["added"], [s for s in unused if s not in r["left_out"]])
        self.assertEqual([r["kept"], r["missing"], r["refused"]], [[], [], {}])
        by_symbol = {f["symbol"]: f for f in self.pages["funds"]}
        for symbol, v in r["valuations"].items():
            page = by_symbol[symbol]
            self.assertEqual([v["priceEarnings"], v["date"], v["expenseRatio"], v["observed_at"], v["source_sha256"]],
                             [page["valuation"]["priceEarnings"], page["valuation"]["date"],
                              page["valuation"]["expenseRatio"], page["saved_at"], page["sha256"]])
            self.assertLessEqual(v["date"], r["date"])
            self.assertIsNone(self.census[symbol]["equity_valuation_date"])

    def test_funds_the_engine_already_studied_keep_their_expected_return(self):
        for kind in KINDS:
            t = self.tables[kind]
            before, after = t["studied_funds_before"], t["studied_funds_after"]
            self.assertEqual({s: after[s] for s in before}, before, kind)
            new = sorted(set(after) - set(before))
            self.assertEqual(new, sorted(s for s, f in self.rows[kind].items()
                                         if f["after"]["status"] == "studied" and f["before"]["status"] != "studied"))
            self.assertTrue(all(after[s] == self.rows[kind][s]["anchor"]["annual"] for s in new))
            self.assertTrue(all(self.rows[kind][s]["anchor"]["source"].startswith("iShares, P/E") for s in new))

    def test_item_2(self):
        ref, web = self.rows["reference"], self.rows["web-default"]
        studied = lambda rows: sorted(s for s, f in rows.items() if f["after"]["status"] == "studied" and f["before"]["status"] != "studied")
        ref_new, web_new = studied(ref), studied(web)
        admissible = sorted(s for s, f in ref.items() if f["after"]["status"] == "eligible" and f["before"]["status"] == "excluded")
        self.assertEqual(web_new, sorted(ref_new + admissible))
        t = self.tables["reference"]
        self.assertEqual(t["sample_added"], ref_new)
        removed = t["sample_removed"]
        self.assertEqual(len(removed), len(ref_new))
        self.assertTrue(all(self.census[s]["type"] == "stock" for s in removed))
        self.assertEqual([self.tables["web-default"]["sample_added"], self.tables["web-default"]["sample_removed"]], [web_new, []])
        anchors = {s: web[s]["anchor"]["annual"] for s in web_new}
        low, high = min(anchors, key=anchors.get), max(anchors, key=anchors.get)
        spy = {self.tables[k]["studied_funds_after"]["SPY"] for k in KINDS}
        (spy,) = spy
        self.assertTrue(all(ref[s]["anchor"]["annual"] == anchors[s] for s in ref_new))
        self.assertLess(anchors[high], spy)
        kept = sorted(s for s, f in ref.items() if f["before"]["status"] in ("studied", "eligible") and s not in admissible)
        self.assertEqual(kept, ["DGRO", "QUAL"])
        for kind in KINDS:
            for s in kept:
                f = self.rows[kind][s]
                self.assertEqual(f["before"], f["after"])
                if f["anchor"]:
                    self.assertTrue(f["anchor"]["source"].startswith("Holdings al"))
                    self.assertEqual(f["anchor"]["annual"], self.tables[kind]["studied_funds_before"][s])
        outside = {kind: sorted(s for s, f in self.rows[kind].items()
                                if f["after"]["status"] == "excluded" and f["after"]["reason"].startswith("Fuera del mandato"))
                   for kind in KINDS}
        self.assertEqual(outside["reference"], outside["web-default"])
        self.assertTrue(all(self.census[s]["class"] in ("international-equity", "global-equity") for s in outside["reference"]))
        self.assertEqual(len(ref_new) + len(admissible) + len(kept) + len(outside["reference"]), len(self.r["added"]))
        c = self.r["comparison"]
        seeds = c["reference"]["seeds"]
        self.assertEqual(c["reference"]["distinct_bases"], 1)
        self.assertTrue(self.r["base_reproduces_sealed"])
        own = next(s for s in seeds if s["seed"] == self.r["seed"])
        self.assertEqual(own["turnover_vs_base"], 0)
        moved = [s for s in seeds if s["turnover_vs_base"] > 1e-9]
        self.assertEqual(len(moved), 1)
        (moved,) = moved
        base, now = weights(moved["base"]), weights(moved["with_records"])
        gone = {s: w for s, w in base.items() if now.get(s) != w}
        came = {s: w for s, w in now.items() if base.get(s) != w}
        (out, weight), = gone.items()
        (into, weight_in), = came.items()
        self.assertEqual(weight, weight_in)
        self.assertAlmostEqual(moved["turnover_vs_base"], weight)
        self.assertTrue(moved["portfolio_no_base_gives"])
        self.assertEqual(c["web-default"]["moved_by"], "no_seed")
        holds = [s["holds_added"] for kind in KINDS for s in c[kind]["seeds"]]
        self.assertEqual(holds, [[]] * 5)
        (left,) = self.r["left_out"]
        self.assertIn(
            f"**Qué haría el motor con ese P/E (28-dic-2026, mercado sellado del {day(self.r['date'])}):** a las entradas "
            f"congeladas de la propuesta sellada ese día se añadieron las {len(self.r['added'])} lecturas que el motor no "
            f"usa, todas menos la de {left}. "
            f"La petición de la sellada estudiaría {len(ref_new)} ({listed(ref_new)}), que en su muestra ocupan el lugar "
            f"de {len(removed)} acciones ({listed(removed)}); {listed(admissible)} serían comprables, pero quedan fuera "
            f"de la muestra. La de la web estudiaría los {len(web_new)}. Con su P/E, sus anclas van del "
            f"{es(anchors[low] * 100, 2)} % de {low} al {es(anchors[high] * 100, 2)} % de {high}, por debajo del "
            f"{es(spy * 100, 2)} % de SPY, y las de los fondos que ya estudiaba no cambian: {listed(kept)} conservan "
            f"la de su composición, y los {len(outside['reference'])} internacionales y globales siguen fuera del mandato. "
            "La sellada sale igual con su semilla y con dos de las otras tres de la auditoría de convergencia; con la "
            f"otra, {into} sustituye a {out}, un {es(weight * 100, 0)} %, en una cartera que ninguna de las cuatro da sin "
            "las lecturas. La de la web sale igual. Con las lecturas, ninguna de las cinco corridas compra uno de esos "
            f"fondos {LINK}. Mide lo que el motor haría con esas cifras ese día, no si sus anclas pronostican retornos; "
            "usarlas sigue siendo un cambio de universo para después de la activación.", section(2))
        self.assertEqual(len(seeds), 4)


if __name__ == "__main__":
    unittest.main()
