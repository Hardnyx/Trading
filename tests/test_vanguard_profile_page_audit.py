"""What the Vanguard profile pages the refresh reads carry: the parser, the record and the sentences that quote it."""
import gzip
import html
import json
import re
import tempfile
import unittest
from pathlib import Path

from scripts import issuer_page_distributions as ipd
from scripts import vanguard_profile_page_audit as audit

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "docs/auditorias/paginas-vanguard-2026-12-24.json"


def item(number):
    text = (ROOT / "docs/pendientes.md").read_text(encoding="utf-8")
    found = re.search(rf"^{number}\. .*?(?=^\d+\. |\Z)", text, re.S | re.M)
    return " ".join(found[0].split())


def section(title):
    text = (ROOT / "docs/pendientes.md").read_text(encoding="utf-8")
    found = re.search(rf"^### {re.escape(title)}.*?(?=^### |^## |\Z)", text, re.S | re.M)
    return " ".join(found[0].split())


def es(value, decimals):
    """A number as the Spanish text writes it: thousands with dots, decimals with a comma."""
    whole, _, part = f"{value:.{decimals}f}".partition(".")
    whole = re.sub(r"\B(?=(\d{3})+$)", ".", whole)
    return f"{whole},{part}" if part else whole


def page(ticker="VB", cusip="922908751", etf=True, kind="equity", close="$283.73", close_date="12/23/2026",
         nav="$283.85", nav_date="12/23/2026", history=None, price_close=None, price_date=None, attributes=1):
    """A profile page as Vanguard publishes it: one data-vgn-funds-profile attribute with the fund's data."""
    history = history if history is not None else [{"price": "$279.96", "asOfDate": "11/24/2026"},
                                                   {"price": nav, "asOfDate": nav_date}]
    bond = {"yieldToMaturity": "5.3", "yieldToMaturityDate": "11/30/2026", "averageDuration": "5.7 years",
            "averageDurationDate": "11/30/2026", "averageMaturity": "8.3 years", "averageMaturityDate": "11/30/2026"}
    equity = {"priceEarningsRatio": "18.8x", "priceEarningsRatioDate": "11/30/2026"}
    data = {
        "overview": {"cusip": cusip, "marketPrice": close, "marketPriceAsOfDate": close_date, "navPrice": nav,
                     "navPriceAsOfDate": nav_date, "expenseRatio": "0.03%", "expenseRatioAsOfDate": "04/28/2026"},
        "dashboard": {"ticker": ticker, "marketPrice": close, "marketPriceAsOfDate": close_date, "navPrice": nav,
                      "navPriceAsOfDate": nav_date},
        "price": {"marketPrice": price_close or close, "marketPriceAsOfDate": price_date or close_date, "navPrice": nav,
                  "navPriceAsOfDate": nav_date, "secYield": "5.10%", "secYieldAsOfDate": "12/22/2026",
                  "historicalPrice": {"ticker": ticker, "1m": {"nav": history}}},
        "fundFlags": {"isEtf": etf},
        "distributions": {"incomeCapitalGains": [{"reInvestPrice": "$280.00", "recordDate": "12/22/2026",
                                                  "reInvestDate": "12/22/2026", "share": "$1.0000",
                                                  "payableDate": "12/24/2026", "type": "Dividend"}]},
        "portfolioComposition": {"characteristics": {
            "fixedIncomeCharacteristic": {"fund": bond if kind in ("bond", "both") else {}},
            "equityCharacteristic": {"fund": equity if kind in ("equity", "both") else {}}}},
    }
    tag = f"<div data-vgn-funds-profile='{html.escape(json.dumps(data))}'></div>"
    return f"<html>{tag * attributes}</html>"


class Parser(unittest.TestCase):
    def test_identity_is_the_collectors(self):
        cases = {"same": page(), "ticker": page(ticker="VBR"), "cusip": page(cusip="922908611"),
                 "not an ETF": page(etf=False)}
        for name, text in cases.items():
            accepted = []
            for read in (lambda t: audit.profile(t, "VB", "922908751"), lambda t: ipd.vanguard_records(t, "VB", "922908751")):
                try:
                    read(text)
                    accepted.append(True)
                except ValueError:
                    accepted.append(False)
            self.assertEqual(accepted, [name == "same"] * 2, name)
        for count in (0, 2):
            with self.assertRaisesRegex(ValueError, f"{count} fund profile attributes"):
                audit.profile(page(attributes=count), "VB", "922908751")

    def test_fields_as_published_and_parsed(self):
        out = audit.fields(audit.profile(page(), "VB", "922908751"))
        self.assertEqual(out["close"], {"text": "$283.73", "value": 283.73, "date": "2026-12-23"})
        self.assertEqual(out["nav"], {"text": "$283.85", "value": 283.85, "date": "2026-12-23"})
        self.assertEqual(out["expense_ratio"], {"text": "0.03%", "value": 0.0003, "date": "2026-04-28"})
        self.assertEqual(out["kind"], "equity")
        self.assertEqual(out["price_earnings"], {"text": "18.8x", "value": 18.8, "date": "2026-11-30"})
        self.assertTrue(out["close_same_in_three_places"] and out["nav_same_in_three_places"] and out["history_ends_with_nav"])
        self.assertEqual(out["history"], [{"span": "1m", "kind": "nav", "sessions": 2, "first": "2026-11-24", "last": "2026-12-23"}])
        bond = audit.fields(audit.profile(page(kind="bond"), "VB", "922908751"))
        self.assertEqual(bond["kind"], "bond")
        self.assertEqual(bond["bond"]["yieldToMaturity"], {"text": "5.3", "value": 0.053, "date": "2026-11-30"})
        self.assertEqual(bond["bond"]["averageDuration"], {"text": "5.7 years", "value": 5.7, "date": "2026-11-30"})
        self.assertEqual(bond["sec_yield"], {"text": "5.10%", "value": 0.051, "date": "2026-12-22"})
        self.assertNotIn("price_earnings", bond)

    def test_disagreements_are_recorded_and_bad_pages_refused(self):
        other = audit.fields(audit.profile(page(price_close="$283.74"), "VB", "922908751"))
        self.assertFalse(other["close_same_in_three_places"])
        self.assertEqual(other["close"]["text"], "$283.73")
        earlier = audit.fields(audit.profile(page(price_date="12/22/2026"), "VB", "922908751"))
        self.assertFalse(earlier["close_same_in_three_places"])
        self.assertEqual(earlier["close"]["date"], "2026-12-23")
        late = audit.fields(audit.profile(page(history=[{"price": "$283.84", "asOfDate": "12/23/2026"}]), "VB", "922908751"))
        self.assertFalse(late["history_ends_with_nav"])
        for kind in ("both", "neither"):
            with self.assertRaisesRegex(ValueError, "exactly one"):
                audit.fields(audit.profile(page(kind=kind), "VB", "922908751"))
        for bad in ("283.73", "$283,73x", "", "$-1"):
            with self.assertRaises(ValueError):
                audit.number(audit.MONEY, bad)
        self.assertEqual(audit.number(audit.MONEY, "$1,234.56"), 1234.56)
        with self.assertRaises(ValueError):
            audit.day("2026-12-23")

    def test_close_classes(self):
        cases = [((46.93, 46.925), "yahoo_half_cent"), ((46.92, 46.925), "yahoo_half_cent"), ((46.93, 46.930011), "equal"),
                 ((283.73, 283.730011), "equal"), ((46.94, 46.925), "differs"), ((70.88, 70.865), "differs"),
                 ((70.88, 70.87), "differs"), ((70.88, 70.8795), "differs"), ((46.9355, 46.9305), "differs")]
        for (shown, yahoo), label in cases:
            self.assertEqual(audit.close_class(shown, yahoo), label, (shown, yahoo))

    def test_first_published_and_archive_reads(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            month = root / audit.SNAPSHOTS / "2026-12"
            month.mkdir(parents=True)
            snap = lambda name, price, date: (month / name).write_text(json.dumps(
                {"assets": [{"symbol": "VB", "price": price, "price_date": date}, {"symbol": "VO", "price": 1, "price_date": "2026-12-22"}]}))
            snap("2026-12-22T235900Z.json", 9.0, "2026-12-23")
            snap("2026-12-23T200000Z.json", 1.0, "2026-12-22")
            snap("2026-12-24T020000Z.json", 2.0, "2026-12-23")
            snap("2026-12-24T030000Z.json", 3.0, "2026-12-23")
            self.assertEqual(audit.first_published({"VB", "VO"}, "2026-12-23", root),
                             {"VB": {"snapshot": "data/snapshots/2026-12/2026-12-24T020000Z.json", "close": 2.0}})
            snap("2026-12-23T213000Z.json", 1.5, "2026-12-23")
            self.assertEqual(audit.first_published({"VB"}, "2026-12-23", root),
                             {"VB": {"snapshot": "data/snapshots/2026-12/2026-12-23T213000Z.json", "close": 1.5}})
            self.assertEqual(audit.first_published({"VB"}, "2026-12-28", root), {})
            prices = root / audit.PRICES / "VB"
            prices.mkdir(parents=True)
            rows = "date,open,high,low,close,volume\n2026-12-22,1,1,1,282.06,10\n2026-12-23,1,1,1,283.730011,10\n"
            (prices / "2026.csv.gz").write_bytes(gzip.compress(rows.encode()))
            self.assertEqual(audit.archived("VB", "2026-12-23", root),
                             {"path": "data/history/prices/VB/2026.csv.gz", "row": "2026-12-23,1,1,1,283.730011,10",
                              "previous_row": "2026-12-22,1,1,1,282.06,10", "close": 283.730011})
            self.assertIsNone(audit.archived("VB", "2026-12-24", root))
            (prices / "2026.csv.gz").write_bytes(gzip.compress(b"day,open,high,low,close\n2026-12-23,1,1,1,2\n"))
            with self.assertRaisesRegex(ValueError, "unexpected header"):
                audit.archived("VB", "2026-12-23", root)


    def test_rounding_and_dates_of_the_comparisons(self):
        figure = lambda value, date="2026-11-30": {"text": "", "value": value, "date": date}
        bond = {"symbol": "BND", "kind": "bond", "bond": {
            "yieldToMaturity": figure(0.053), "averageDuration": figure(5.7), "averageMaturity": figure(8.3, "2026-10-31")}}
        precise = {"symbol": "BND", "yield_to_maturity": figure(0.05361), "duration": figure(5.6501),
                   "average_effective_maturity": figure(8.3)}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / audit.ADVISORS).parent.mkdir(parents=True)
            (root / audit.ADVISORS).write_text(json.dumps({"funds": [precise]}))
            rows = {r["figure"]: r for r in audit.advisors([bond], root)["rows"]}
            self.assertEqual({k: r["within_rounding"] for k, r in rows.items()},
                             {"yieldToMaturity": False, "averageDuration": True, "averageMaturity": False})
            self.assertEqual((rows["yieldToMaturity"]["page"], rows["yieldToMaturity"]["advisors"]), (5.3, 5.361))
            snapshot = root / audit.SNAPSHOTS / "2026-12/2026-12-24T020000Z.json"
            snapshot.parent.mkdir(parents=True)
            valuation = {"priceEarnings": 22.04196, "date": "2026-10-31", "source_url": "u", "source_sha256": "s"}
            snapshot.write_text(json.dumps({"assets": [{"symbol": "VTI", "equity_valuation": valuation},
                                                       {"symbol": "VB", "equity_valuation": None}]}))
            fund = lambda symbol, pe: {"symbol": symbol, "kind": "equity", "close": {"date": "2026-12-23"},
                                       "price_earnings": figure(pe), "yahoo_first_published": {
                                           "snapshot": "data/snapshots/2026-12/2026-12-24T020000Z.json"}}
            (row,) = audit.engine([fund("VTI", 22.0), fund("VB", 18.8)], root)["rows"]
            self.assertFalse(row["within_rounding"])
            valuation["date"] = "2026-11-30"
            snapshot.write_text(json.dumps({"assets": [{"symbol": "VTI", "equity_valuation": valuation}]}))
            self.assertTrue(audit.engine([fund("VTI", 22.0)], root)["rows"][0]["within_rounding"])
            self.assertFalse(audit.engine([fund("VTI", 22.1)], root)["rows"][0]["within_rounding"])


class Record(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = json.loads(RECORD.read_text(encoding="utf-8"))
        cls.funds = {f["symbol"]: f for f in cls.r["funds"]}

    def test_it_covers_the_collectors_vanguard_funds(self):
        self.assertEqual(self.r["schema"], audit.SCHEMA)
        self.assertEqual((self.r["collector"], self.r["url_prefix"]), ("scripts/issuer_page_distributions.py", ipd.VANGUARD))
        self.assertEqual(len(self.funds), 23)
        self.assertEqual([f["symbol"] for f in self.r["funds"]], sorted(self.funds))
        for symbol, row in self.funds.items():
            self.assertEqual(row["cusip"], ipd.VANGUARD_FUNDS[symbol])
            self.assertEqual(row["url"], ipd.VANGUARD + symbol.lower())
            self.assertRegex(row["sha256"], r"^[0-9a-f]{64}$")
            self.assertGreater(row["collector_distribution_rows"], 0)
        self.assertEqual(self.r["limits"], audit.LIMITS)

    def test_the_pages_were_read_two_seconds_apart(self):
        times = sorted(f["saved_at"] for f in self.r["funds"])
        seconds = [int(t[11:13]) * 3600 + int(t[14:16]) * 60 + int(t[17:19]) for t in times]
        self.assertTrue(all(b - a >= 2 for a, b in zip(seconds, seconds[1:])), times)

    def test_each_value_is_its_published_text(self):
        for row in self.r["funds"]:
            for key, pattern, scale in (("close", audit.MONEY, 1), ("nav", audit.MONEY, 1), ("expense_ratio", audit.PERCENT, 100)):
                self.assertAlmostEqual(row[key]["value"] * scale, audit.number(pattern, row[key]["text"]), places=9)
            if row["kind"] == "bond":
                for name, _, _, scale in audit.BOND_FIGURES:
                    figure = row["bond"][name]
                    pattern = audit.YEARS if scale == 1 else audit.PERCENT
                    self.assertAlmostEqual(figure["value"] * scale, audit.number(pattern, figure["text"]), places=9)
                self.assertNotIn("price_earnings", row)
            else:
                self.assertEqual(row["kind"], "equity")
                self.assertEqual(row["price_earnings"]["value"], audit.number(audit.RATIO, row["price_earnings"]["text"]))
            for source in ("yahoo_first_published", "yahoo_archive"):
                self.assertEqual(row[source]["class"], audit.close_class(row["close"]["value"], row[source]["close"]))
            weekly, session = row["yahoo_archive"], row["close"]["date"]
            self.assertEqual(weekly["path"], f"{audit.PRICES}/{row['symbol']}/{session[:4]}.csv.gz")
            self.assertEqual((weekly["row"].split(",")[0], float(weekly["row"].split(",")[4])), (session, weekly["close"]))
            self.assertLess(weekly["previous_row"].split(",")[0], session)

    def test_the_summary_recomputes(self):
        self.assertEqual(audit.summary(self.r["funds"], self.r["advisors"], self.r["engine"]), self.r["summary"])

    def test_first_published_closes_recompute_from_the_daily_archive(self):
        session = self.r["summary"]["close_dates"][0]
        found = audit.first_published(set(self.funds), session)
        self.assertEqual(found, {s: {k: f["yahoo_first_published"][k] for k in ("snapshot", "close")} for s, f in self.funds.items()})

    def test_weekly_archive_rows(self):
        session = self.r["summary"]["close_dates"][0]
        now = {s: audit.archived(s, session) for s in self.funds}
        if any(now[s] != {k: f["yahoo_archive"][k] for k in ("path", "row", "previous_row", "close")} for s, f in self.funds.items()):
            self.skipTest("the weekly Yahoo archive was rewritten after 2026-12-28; the record keeps what it held then")

    def test_the_advisors_comparison_recomputes(self):
        rows = audit.advisors(self.r["funds"])["rows"]
        self.assertEqual(rows, self.r["advisors"]["rows"])
        self.assertEqual(len(rows), 18)
        for row in rows:
            self.assertEqual(row["page"], round(row["advisors"], 1), row)

    def test_the_advisors_record_is_the_one_compared(self):
        if audit.sha((ROOT / audit.ADVISORS).read_bytes()) != self.r["advisors"]["sha256"]:
            self.skipTest("the advisors record was regenerated after this audit; its rows still recompute")

    def test_the_engine_comparison_recomputes(self):
        self.assertEqual(audit.engine(self.r["funds"]), self.r["engine"])
        (row,) = self.r["engine"]["rows"]
        self.assertEqual((row["symbol"], row["page"], round(row["market"], 1)), ("VTI", 22.0, 22.0))


class Quotes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = json.loads(RECORD.read_text(encoding="utf-8"))
        cls.s = cls.r["summary"]
        cls.funds = {f["symbol"]: f for f in cls.r["funds"]}

    def test_item_17(self):
        s, (half,) = self.s, self.s["not_equal_first_published"]
        bndx = self.funds[half]
        self.assertEqual((s["funds"], s["archive"]["equal"], s["first_published"]["equal"]), (23, 23, 22))
        self.assertEqual((s["saved_from"][11:16], s["saved_to"][11:16], s["close_dates"]), ("20:45", "20:46", ["2026-12-23"]))
        self.assertEqual((s["history_kinds"], s["history_sessions"]), (["nav"], [21]))
        quote = item(17)
        self.assertIn(
            f"**La ficha que ya lee el refresco (28-dic-2026):** la página pública de cada uno de los {s['funds']} fondos de "
            "Vanguard, que `issuer_page_distributions.py` lee para los repartos como mucho una vez al día, trae también el "
            "último cierre de mercado y el NAV, cada uno con su fecha. En las copias guardadas el 24-dic entre las "
            f"{s['saved_from'][11:16]} y las {s['saved_to'][11:16]} UTC, después del cierre anticipado de ese día, los "
            f"{s['funds']} cierres eran todavía los del 23-dic, y coincidían al céntimo con los del archivo semanal de Yahoo. "
            f"Con los que el archivo diario publicó primero, que son los de la cuenta de v3, coincidían {s['first_published']['equal']}: "
            f"para {half} publicó {es(bndx['yahoo_first_published']['close'], 3)} $, con medio céntimo, y la página da "
            f"{es(bndx['close']['value'], 2)} $.", quote)
        self.assertIn(f"La página solo trae el último cierre y un mes de NAV, {s['history_sessions'][0]} sesiones, no de "
                      "cierres, así que la comparación exige guardar el cierre en cada lectura", quote)
        self.assertIn("Cubriría los fondos de iShares, de State Street y de Vanguard; no las acciones.", quote)
        self.assertIn("[ficha](auditorias/paginas-vanguard-2026-12-24.json)", quote)

    def test_item_3(self):
        s = self.s
        bonds = sorted(f for f, r in self.funds.items() if r["kind"] == "bond")
        self.assertEqual((s["bond"], s["bond_dates"], s["advisors_rows"], s["advisors_within_rounding"]), (7, ["2026-11-30"], 18, 18))
        self.assertIn("BNDX", bonds)
        quote = section("3. Renta fija de alto rendimiento, emergente e inflación sin modelo")
        self.assertIn(
            f"**Sin lecturas nuevas (28-dic-2026):** la ficha que el refresco ya lee para los repartos trae también la TIR, "
            f"la duración y el vencimiento medio de los {s['bond']} fondos de bonos de Vanguard, los seis y BNDX, con la fecha "
            f"del cierre de mes, redondeados a una décima. Las {s['advisors_rows']} cifras de los seis son las del archivo de "
            "producto, redondeadas. Un colector podría tomarlas de la ficha sin peticiones nuevas, con hasta 5 puntos básicos "
            "de redondeo en la TIR, o del archivo, con una lectura más por fondo", quote)
        self.assertIn("[ficha](auditorias/paginas-vanguard-2026-12-24.json)", quote)

    def test_item_2(self):
        s, (vti,) = self.s, self.r["engine"]["rows"]
        missing = ["VT", "VV", "VO", "VB", "VBR", "VOE", "VOT", "VBK"]
        self.assertEqual((s["equity"], s["price_earnings_dates"], s["market_within_rounding"]), (16, ["2026-11-30"], 1))
        self.assertTrue(all(self.funds[f]["kind"] == "equity" for f in missing))
        quote = section("2. ETF sin ancla: internacionales, sectoriales con poca cobertura y gastos")
        self.assertIn(
            f"**P/E de Vanguard sin lecturas nuevas (28-dic-2026):** la misma ficha trae el P/E de los {s['equity']} fondos "
            f"de acciones de Vanguard, fechado al cierre de mes. El de VTI, {es(vti['page'], 1)}, es el "
            f"{es(vti['market'], 2)} que el motor lee de la página para asesores, redondeado. Entre ellos están 8 de los "
            f"fondos de acciones sin composición del pendiente 18 ({', '.join(missing[:-1])} y {missing[-1]}), que podrían "
            "tomar la misma ancla que VTI.", quote)
        self.assertIn("[ficha](auditorias/paginas-vanguard-2026-12-24.json)", quote)


if __name__ == "__main__":
    unittest.main()
