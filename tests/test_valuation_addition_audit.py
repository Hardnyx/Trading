"""What the engine would do on a sealed day with the issuer P/E readings it does not use, and item 2's quotes of it."""
import hashlib
import json
import re
import unittest
from pathlib import Path

from scripts import equity_valuation

ROOT = Path(__file__).resolve().parents[1]
CENSUS = ROOT / "docs/auditorias/censo-elegibles-2026-12-24.json"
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


def portfolio(positions):
    order = sorted(positions, key=lambda p: (-p["weight"], p["symbol"] == "CASH", p["symbol"]))
    parts = [f"{'efectivo' if p['symbol'] == 'CASH' else p['symbol']} {es(p['weight'] * 100, 0)} %" for p in order]
    return ", ".join(parts[:-1]) + " y " + parts[-1]


def studied(rows):
    return sorted(s for s, f in rows.items() if f["after"]["status"] == "studied" and f["before"]["status"] != "studied")


class Audit:
    """What both archived audits must satisfy; each subclass names its record, its pages and its issuer."""
    RECORD = PAGES = ISSUER = LINK = None

    @classmethod
    def setUpClass(cls):
        cls.r = json.loads((ROOT / cls.RECORD).read_text(encoding="utf-8"))
        cls.pages = json.loads((ROOT / cls.PAGES).read_text(encoding="utf-8"))
        cls.census = {a["symbol"]: a for a in json.loads(CENSUS.read_text(encoding="utf-8"))["assets"]}
        cls.tables = {kind: cls.r["funds"][kind] for kind in KINDS}
        cls.rows = {kind: {f["symbol"]: f for f in cls.tables[kind]["funds"]} for kind in KINDS}

    def test_the_record_names_its_pages_and_their_day(self):
        r = self.r
        self.assertEqual(r["page_record"], self.PAGES)
        self.assertEqual(r["page_record_sha256"], hashlib.sha256((ROOT / self.PAGES).read_bytes()).hexdigest())
        self.assertEqual({f["saved_at"][:10] for f in self.pages["funds"]}, {r["date"]})
        self.assertIn(f"P/E of the {self.ISSUER} equity funds", r["question"])
        for symbol, v in r["valuations"].items():
            self.assertLessEqual(v["date"], r["date"])
        for symbol in r["added"]:
            self.assertIsNone(self.census[symbol]["equity_valuation_date"])

    def test_funds_the_engine_already_studied_keep_their_expected_return(self):
        for kind in KINDS:
            t = self.tables[kind]
            before, after = t["studied_funds_before"], t["studied_funds_after"]
            self.assertEqual({s: after[s] for s in before if s in after}, {s: before[s] for s in before if s in after}, kind)
            self.assertEqual(sorted(set(before) - set(after)), sorted(set(before) & set(t["sample_removed"])), kind)
            new = sorted(set(after) - set(before))
            self.assertEqual(new, studied(self.rows[kind]))
            self.assertTrue(all(after[s] == self.rows[kind][s]["anchor"]["annual"] for s in new))
            self.assertTrue(all(self.rows[kind][s]["anchor"]["source"].startswith(f"{self.ISSUER}, P/E") for s in new))


class IShares(Audit, unittest.TestCase):
    RECORD = "docs/auditorias/valoracion-anadida-2026-12-24.json"
    PAGES = "docs/auditorias/paginas-ishares-2026-12-24.json"
    ISSUER = "iShares"
    LINK = "([auditoría](auditorias/valoracion-anadida-2026-12-24.json))"

    def test_the_readings_added_are_the_accepted_pages_the_engine_does_not_read(self):
        r = self.r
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

    def test_item_2(self):
        ref, web = self.rows["reference"], self.rows["web-default"]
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
            f"fondos {self.LINK}. Mide lo que el motor haría con esas cifras ese día, no si sus anclas pronostican retornos; "
            "usarlas sigue siendo un cambio de universo para después de la activación.", section(2))
        self.assertEqual(len(seeds), 4)


class Vanguard(Audit, unittest.TestCase):
    RECORD = "docs/auditorias/valoracion-anadida-vanguard-2026-12-24.json"
    PAGES = "docs/auditorias/paginas-vanguard-2026-12-24.json"
    ISSUER = "Vanguard"
    LINK = "([auditoría](auditorias/valoracion-anadida-vanguard-2026-12-24.json))"

    def test_the_readings_are_the_equity_pages_and_vti_keeps_its_own(self):
        r = self.r
        equity = {f["symbol"]: f for f in self.pages["funds"] if f["kind"] == "equity"}
        self.assertEqual(sorted(r["valuations"]), sorted(equity))
        for symbol, v in r["valuations"].items():
            f = equity[symbol]
            self.assertEqual([v["priceEarnings"], v["date"], v["expenseRatio"], v["expense_date"], v["issuer"], v["source_url"],
                              v["observed_at"], v["source_sha256"]],
                             [f["price_earnings"]["value"], f["price_earnings"]["date"], f["expense_ratio"]["value"],
                              f["expense_ratio"]["date"], "Vanguard", f["url"], f["saved_at"], f["sha256"]])
        self.assertEqual(r["left_out"], {})
        self.assertEqual(r["kept"], ["VTI"])
        self.assertEqual(r["added"], sorted(s for s in equity if s not in r["kept"]))
        self.assertEqual([r["missing"], r["refused"]], [[], {}])
        self.assertTrue(equity_valuation.VALUATION_URLS["VTI"].startswith("https://advisors.vanguard.com/"))

    def test_item_2(self):
        ref, web, census = self.rows["reference"], self.rows["web-default"], self.census
        new = studied(ref)
        self.assertEqual(studied(web), new)
        bare = [s for s in new if ref[s]["holdings"] is None]
        thin = [s for s in new if s not in bare]
        self.assertEqual(bare, sorted(s for s, a in census.items() if a["type"] == "etf" and a["class"] == "us-equity"
                                      and a["holdings_as_of"] is None and a["name"].startswith("Vanguard")))
        for s in thin:
            for kind in KINDS:
                self.assertTrue(census[s]["holdings_usable"] and census[s]["holdings_covered"][kind] < 0.7, s)
                self.assertTrue(self.rows[kind][s]["before"]["reason"].startswith("ETF sin retorno esperado"), s)
        t = self.tables["reference"]
        self.assertEqual(t["sample_added"], new)
        stocks = [s for s in t["sample_removed"] if census[s]["type"] == "stock"]
        (fund,) = [s for s in t["sample_removed"] if s not in stocks]
        self.assertIn(fund, t["studied_funds_before"])
        self.assertEqual(self.tables["web-default"]["sample_removed"], [])
        anchors = {s: ref[s]["anchor"]["annual"] for s in new}
        self.assertEqual(anchors, {s: web[s]["anchor"]["annual"] for s in new})
        low, high = min(anchors, key=anchors.get), max(anchors, key=anchors.get)
        (spy,) = {self.tables[k]["studied_funds_after"]["SPY"] for k in KINDS}
        above = [s for s in new if anchors[s] > spy]
        (ijr,) = {self.tables[k]["studied_funds_before"]["IJR"] for k in KINDS}
        self.assertTrue(all(max(self.tables[k]["studied_funds_before"].values()) == ijr for k in KINDS))
        top = sorted((s for s in new if anchors[s] > ijr), key=lambda s: -anchors[s])
        self.assertTrue(all("Value" in census[s]["name"] for s in top))
        small = sorted(s for s in self.r["added"] if "Small-Cap" in census[s]["name"])
        kept = sorted(s for s, f in ref.items() if f["before"]["status"] == "studied")
        for kind in KINDS:
            for s in kept:
                f = self.rows[kind][s]
                self.assertEqual(f["before"], f["after"])
                self.assertTrue(f["anchor"]["source"].startswith("Holdings al"))
        outside = {kind: sorted(s for s, f in self.rows[kind].items() if f["after"]["status"] == "excluded"
                                and f["after"]["reason"].startswith("Fuera del mandato")) for kind in KINDS}
        self.assertEqual(outside["reference"], outside["web-default"])
        self.assertEqual(len(new) + len(kept) + len(outside["reference"]), len(self.r["added"]))
        c = self.r["comparison"]
        seeds = c["reference"]["seeds"]
        self.assertEqual([len(seeds), c["reference"]["distinct_bases"]], [4, 1])
        self.assertTrue(self.r["base_reproduces_sealed"])
        own = next(x for x in seeds if x["seed"] == self.r["seed"])
        others = [x for x in seeds if x is not own]
        self.assertEqual(own["turnover_vs_base"], 0)
        self.assertEqual(sum(x["turnover_vs_base"] == 0 for x in others), 1)
        swap, big = sorted((x for x in others if x["turnover_vs_base"] > 1e-9), key=lambda x: x["turnover_vs_base"])
        base, now = weights(swap["base"]), weights(swap["with_records"])
        ((out, weight),) = {s: w for s, w in base.items() if now.get(s) != w}.items()
        ((into, weight_in),) = {s: w for s, w in now.items() if base.get(s) != w}.items()
        self.assertEqual([weight, swap["holds_added"]], [weight_in, []])
        self.assertAlmostEqual(swap["turnover_vs_base"], weight)
        bought = big["holds_added"]
        self.assertEqual(len(bought), 2)
        self.assertTrue(all(ref[s]["holdings"] is None for s in bought))
        self.assertTrue(swap["portfolio_no_base_gives"] and big["portfolio_no_base_gives"])
        self.assertEqual(c["web-default"]["moved_by"], "no_seed")
        self.assertEqual(c["web-default"]["seeds"][0]["holds_added"], [])
        self.assertIn(
            "**Qué haría el motor con el P/E de Vanguard (28-dic-2026, mismo mercado):** con la misma auditoría se añadieron "
            f"las {len(self.r['added'])} lecturas de las fichas de Vanguard de fondos de acciones que el motor no tiene; el de "
            f"{self.r['kept'][0]} ya lo lee de la página para asesores. Las dos peticiones estudiarían {len(new)} fondos de EE. UU. "
            f"que no podían comprar: los {len(bare)} de Vanguard sin composición del pendiente 18 ({listed(bare)}), y "
            f"{listed(thin)}, con menos del 70 % de su composición con pronóstico propio. En la muestra de la sellada ocupan el "
            f"lugar de {len(stocks)} acciones y de {fund}. Sus anclas van del {es(anchors[low] * 100, 2)} % de {low} al "
            f"{es(anchors[high] * 100, 2)} % de {high}: {len(above)} pasan el {es(spy * 100, 2)} % de SPY, y {listed(top)}, con "
            f"un {es(anchors[top[0]] * 100, 2)} y un {es(anchors[top[1]] * 100, 2)} %, también el {es(ijr * 100, 2)} % de IJR, "
            f"la más alta que el motor estudiaba. {listed(kept)} conservan la de su composición, y {listed(outside['reference'])} "
            "siguen fuera del mandato. La sellada sale igual con su semilla y con otra de las tres de la auditoría de "
            f"convergencia; con la tercera, {into} sustituye a {out}, un {es(weight * 100, 0)} %, y con la cuarta cambia un "
            f"{es(big['turnover_vs_base'] * 100, 0)} %, a {portfolio(big['with_records'])}. Es la única de las cinco corridas "
            "con las lecturas que compra fondos añadidos, los dos sin composición, que el motor cuenta como emisor desconocido. "
            f"La de la web sale igual {self.LINK}. La ficha no dice cómo trata a las empresas con pérdidas, que es por lo que "
            f"IWM queda fuera, y {listed(small)} son de empresas pequeñas, como IWM; y el bloque de beneficios da las anclas más "
            f"altas a los fondos de valor, {listed(top)}, sin distinguir si están baratos por su riesgo. Mide lo que el motor "
            "haría con esas cifras ese día, no si sus anclas pronostican retornos.", section(2))


if __name__ == "__main__":
    unittest.main()
