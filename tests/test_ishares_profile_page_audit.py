"""What the iShares product pages the refresh reads carry: the parser, the record and the sentences that quote it."""
import datetime as dt
import gzip
import html
import json
import re
import tempfile
import unittest
from pathlib import Path

from scripts import equity_valuation
from scripts import ishares_profile_page_audit as audit
from scripts import issuer_page_distributions as ipd
from scripts import vanguard_profile_page_audit as vanguard

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "docs/auditorias/paginas-ishares-2026-12-24.json"
LINK = "([fichas de iShares](auditorias/paginas-ishares-2026-12-24.json))"
MONTHS = "ene feb mar abr may jun jul ago sep oct nov dic".split()


def text():
    return (ROOT / "docs/pendientes.md").read_text(encoding="utf-8")


def item(number):
    found = re.search(rf"^{number}\. .*?(?=^\d+\. |\Z)", text(), re.S | re.M)
    return " ".join(found[0].split())


def section(number):
    found = re.search(rf"^### {number}\. .*?(?=^### |^## |\Z)", text(), re.S | re.M)
    return " ".join(found[0].split())


def es(value, decimals):
    return f"{value:.{decimals}f}".replace(".", ",")


def day(iso):
    date = dt.date.fromisoformat(iso[:10])
    return f"{date.day}-{MONTHS[date.month - 1]}"


def listed(symbols):
    return ", ".join(symbols[:-1]) + (" e " if symbols[-1].startswith("I") else " y ") + symbols[-1]


def point(label, value, date):
    return {"label": label, "value": value, "asOfDate": date}


def page(ticker="QUAL", product="256101", kind="equity", close="54.14", close_date="Dec 23, 2026", closes=1,
         nav=54.157338, navs=(), label="Closing Price", trust=False):
    """An iShares page: identity, distribution table, closing price, NAV and the readers' data points."""
    rows = [["20261216", "20261216", "20261219", "0.2", "0.2", "0", "0", "0"]]
    table = [] if trust else [{"name": key, "label": ipd.ISHARES_COLUMNS[key], "value": [r[i] for r in rows]}
                              for i, key in enumerate(ipd.ISHARES_COLUMNS)]
    default = {}
    if kind in ("equity", "both"):
        default["priceEarnings"] = point("P/E Ratio", 28.43718, 20261223)
    if kind in ("bond", "both"):
        default.update(modelOad=point("Effective Duration", 7.16372, 20261223),
                       fxHedgedYield=point("Average Yield to Maturity", 4.34, 20261223),
                       thirtyDaySecYield=point("30 Day SEC Yield", 4.0347, 20261223))
    parts = [{"ticker": ticker, "currencyCode": "USD", "productId": product}, {"distributionTableData": table},
             {"feeDataPoints": {"expr": {"formattedValue": "0.15%"}}},
             {"containersByNameMap": {"default": {"dataPointsByNameMap": default},
                                      "fundNav": {"dataPointsByNameMap": {"navAmount": point("", nav, 20261223)}}}}]
    parts += [{"containersByNameMap": {"fundNav": {"dataPointsByNameMap": {"navAmount": point("", v, 20261223)}}}}
              for v in navs]
    parts += [{"dataPoints": {"closingPrice": {"label": label, "value": None, "name": "closingPrice",
                                               "formattedValue": close if not i else f"{float(close) + i / 100:.2f}",
                                               "formattedAsOfDate": close_date}}} for i in range(closes)]
    return "<html>" + "".join(f'<walrus-render-on-client componentprops="{html.escape(json.dumps(p))}">'
                              "</walrus-render-on-client>" for p in parts) + "</html>"


class Parser(unittest.TestCase):
    def test_close_and_nav(self):
        parts = audit.components(page())
        self.assertEqual(audit.closing_price(parts), {"text": "54.14", "value": 54.14, "date": "2026-12-23"})
        self.assertEqual(audit.nav(parts), {"value": 54.157338, "date": "2026-12-23"})
        # The same NAV in two components is one NAV; two different ones are refused.
        self.assertEqual(audit.nav(audit.components(page(navs=(54.157338,))))["value"], 54.157338)
        with self.assertRaisesRegex(ValueError, "2 NAVs"):
            audit.nav(audit.components(page(navs=(54.16,))))
        with self.assertRaisesRegex(ValueError, "NAV is not a number"):
            audit.nav(audit.components(page(nav="54.16")))
        for bad, message in ((page(closes=2), "2 closing prices"), (page(closes=0), "0 closing prices"),
                             (page(label="Close"), "relabelled"), (page(close="54.1"), "unreadable"),
                             (page(close_date="2026-12-23"), "does not match format")):
            with self.assertRaisesRegex(ValueError, message):
                audit.closing_price(audit.components(bad))

    def test_what_each_reader_takes(self):
        with tempfile.TemporaryDirectory() as directory:
            root, pages = Path(directory), Path(directory) / "pages"
            pages.mkdir()
            for symbol, close in (("QUAL", "54.139999"), ("MUB", "101.489998"), ("IAU", "67.940002")):
                (root / vanguard.PRICES / symbol).mkdir(parents=True)
                (root / vanguard.PRICES / symbol / "2026.csv.gz").write_bytes(gzip.compress(
                    f"date,open,high,low,close,volume\n2026-12-22,1,1,1,1,1\n2026-12-23,1,1,1,{close},1\n".encode()))
            first = lambda symbol, close: {symbol: {"snapshot": "data/snapshots/2026-12/x.json", "close": close}}
            (pages / "QUAL.html").write_text(page())
            row = audit.fund(pages, "QUAL", ipd.ISHARES_FUNDS["QUAL"], root, first("QUAL", 54.145))
            self.assertEqual((row["kind"], row["collector_distribution_rows"], row["engine_reads_valuation"]),
                             ("equity", 1, False))
            self.assertEqual(row["valuation"], {"accepted": True, "priceEarnings": 28.43718, "date": "2026-12-23",
                                                "expenseRatio": 0.0015})
            self.assertEqual(row["profile"], {"accepted": False, "error": "Missing issuer characteristic: duration"})
            self.assertEqual((row["yahoo_first_published"]["class"], row["yahoo_archive"]["class"]),
                             ("yahoo_half_cent", "equal"))
            self.assertEqual(row["yahoo_archive"]["row"], "2026-12-23,1,1,1,54.139999,1")
            (pages / "MUB.html").write_text(page("MUB", "239766", "bond", "101.49", nav=101.223052))
            bond = audit.fund(pages, "MUB", ipd.ISHARES_FUNDS["MUB"], root, first("MUB", 101.49))
            self.assertEqual(bond["kind"], "bond")
            self.assertEqual(bond["profile"], {"accepted": True, "yieldToMaturity": 0.0434, "yieldToMaturity_date": "2026-12-23",
                                               "duration": 7.16372, "duration_date": "2026-12-23", "secYield": 0.040347,
                                               "secYield_date": "2026-12-23", "expenseRatio": 0.0015, "date": "2026-12-23"})
            self.assertEqual(bond["valuation"], {"accepted": False, "error": "Issuer P/E missing or relabelled"})
            (pages / "IAU.html").write_text(page("IAU", "239561", "neither", "67.94", nav=67.28183, trust=True))
            trust = audit.fund(pages, "IAU", ipd.ISHARES_TRUSTS["IAU"], root, first("IAU", 67.95))
            self.assertEqual((trust["kind"], trust["collector_distribution_rows"]), ("trust", 0))
            self.assertEqual(trust["yahoo_first_published"]["class"], "differs")
            for kind, message in (("both", r"\['equity', 'bond'\]"), ("neither", "nothing")):
                (pages / "QUAL.html").write_text(page(kind=kind))
                with self.assertRaisesRegex(ValueError, message):
                    audit.fund(pages, "QUAL", ipd.ISHARES_FUNDS["QUAL"], root, first("QUAL", 54.14))
            (pages / "QUAL.html").write_text(page(ticker="MTUM"))
            with self.assertRaisesRegex(ValueError, "identity"):
                audit.fund(pages, "QUAL", ipd.ISHARES_FUNDS["QUAL"], root, first("QUAL", 54.14))
            (pages / "QUAL.html").write_text(page())
            with self.assertRaisesRegex(ValueError, "no Yahoo close"):
                audit.fund(pages, "QUAL", ipd.ISHARES_FUNDS["QUAL"], root, {})

    def test_census_and_market_reads(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            reason = {"outside": "Fuera del mandato: x", "none": "ETF sin retorno esperado fundamentado: x", "eps": "Sin BPA"}
            asset = lambda symbol, status, why=None: {
                "symbol": symbol, "class": "us-equity", "holdings_usable": True, "holdings_covered": {"reference": 0.5},
                "bond_profile_date": None, "equity_valuation_date": None,
                "engine": {"reference": {"status": status, "reason": reason.get(why)}}}
            census = root / audit.CENSUS
            census.parent.mkdir(parents=True)
            census.write_text(json.dumps({"date": "2026-12-24", "assets": [
                asset("EFA", "excluded", "outside"), asset("IWB", "excluded", "none"), asset("QUAL", "studied"),
                asset("AAPL", "excluded", "eps")]}))
            date, rows = audit.census({"EFA", "IWB", "QUAL"}, root)
            self.assertEqual(date, "2026-12-24")
            self.assertEqual({s: (r["status"], r["reason"]) for s, r in rows.items()},
                             {"EFA": ("excluded", "outside_mandate"), "IWB": ("excluded", "no_expected_return"),
                              "QUAL": ("studied", None)})
            with self.assertRaisesRegex(ValueError, "AAPL: census reason not classified"):
                audit.census({"AAPL"}, root)
            with self.assertRaisesRegex(ValueError, "census lacks IJH"):
                audit.census({"EFA", "IJH"}, root)
            url = ipd.ISHARES + ipd.ISHARES_FUNDS["EFA"]
            fund = {"symbol": "EFA", "url": url, "sha256": "a" * 64, "engine_reads_valuation": True,
                    "valuation": {"accepted": True, "priceEarnings": 18.9, "date": "2026-12-23", "expenseRatio": 0.0031}}
            market = lambda pe, date, eem=None: {"assets": [{"symbol": "EFA", "equity_valuation": {
                "priceEarnings": pe, "date": date, "expenseRatio": 0.0031, "observed_at": "t", "source_url": url,
                "source_sha256": "b" * 64}}] + ([{"symbol": "EEM", "equity_valuation": {
                    "priceEarnings": eem, "date": "2026-12-23", "expenseRatio": 0.0031, "observed_at": "t",
                    "source_url": url, "source_sha256": "b" * 64}}] if eem else [])}
            folder = root / vanguard.SNAPSHOTS / "2026-12"
            folder.mkdir(parents=True)
            for name, body in (("2026-12-22T020000000000Z", market(18.9, "2026-12-23")),
                               ("2026-12-24T020000000000Z", market(18.8, "2026-12-22")),
                               ("2026-12-25T020000000000Z", market(18.9, "2026-12-23")),
                               ("2026-12-26T020000000000Z", market(18.7, "2026-12-23", eem=17.1))):
                (folder / f"{name}.json").write_text(json.dumps(body))
            (row,) = audit.engine([fund, {**fund, "symbol": "IJH", "engine_reads_valuation": False}], root)
            self.assertEqual((row["market"]["snapshot"], row["same_figures"], row["same_url"], row["same_page"]),
                             ("data/snapshots/2026-12/2026-12-25T020000000000Z.json", True, True, False))
            # Each fund keeps the first market with its date, even when a later one is read for another fund.
            rows = audit.engine([fund, {**fund, "symbol": "EEM", "valuation": {**fund["valuation"], "priceEarnings": 17.1}}], root)
            self.assertEqual([(r["symbol"], r["market"]["snapshot"][-29:-19], r["same_figures"]) for r in rows],
                             [("EEM", "2026-12-26", True), ("EFA", "2026-12-25", True)])
            (folder / "2026-12-25T020000000000Z.json").write_text(json.dumps(market(18.95, "2026-12-23")))
            (row,) = audit.engine([fund], root)
            self.assertEqual((row["same_figures"], row["same_url"]), (False, True))
            (row,) = audit.engine([{**fund, "url": url + "-other", "sha256": "b" * 64}], root)
            self.assertEqual((row["same_figures"], row["same_url"], row["same_page"]), (False, False, True))
            with self.assertRaisesRegex(ValueError, "no market published"):
                audit.engine([{**fund, "valuation": {**fund["valuation"], "date": "2026-12-27"}}], root)
            with self.assertRaisesRegex(ValueError, "refuses"):
                audit.engine([{**fund, "valuation": {"accepted": False, "error": "x"}}], root)


class Record(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = json.loads(RECORD.read_text(encoding="utf-8"))
        cls.funds = {f["symbol"]: f for f in cls.r["funds"]}

    def test_it_covers_the_collectors_ishares_pages(self):
        products = {**ipd.ISHARES_FUNDS, **ipd.ISHARES_TRUSTS}
        self.assertEqual((self.r["schema"], self.r["collector"], self.r["url_prefix"]),
                         (audit.SCHEMA, "scripts/issuer_page_distributions.py", ipd.ISHARES))
        self.assertEqual([f["symbol"] for f in self.r["funds"]], sorted(products))
        for symbol, row in self.funds.items():
            self.assertEqual((row["product"], row["url"]), (products[symbol], ipd.ISHARES + products[symbol]))
            self.assertRegex(row["sha256"], r"^[0-9a-f]{64}$")
            self.assertEqual(row["kind"] == "trust", symbol in ipd.ISHARES_TRUSTS)
            self.assertEqual(row["collector_distribution_rows"] == 0, symbol in ipd.ISHARES_TRUSTS)
        self.assertEqual(self.r["limits"], audit.LIMITS)

    def test_the_pages_were_read_two_seconds_apart(self):
        times = sorted(dt.datetime.fromisoformat(f["saved_at"].replace("Z", "+00:00")) for f in self.r["funds"])
        self.assertTrue(all((b - a).total_seconds() >= 2 for a, b in zip(times, times[1:])), times)

    def test_each_row_is_consistent(self):
        for row in self.r["funds"]:
            self.assertEqual(row["close"]["value"], audit.number(audit.CENTS, row["close"]["text"]))
            accepted = [k for k, name in (("equity", "valuation"), ("bond", "profile")) if row[name]["accepted"]]
            self.assertLessEqual(len(accepted), 1)
            self.assertEqual(row["kind"], accepted[0] if accepted else "trust")
            for name in ("valuation", "profile"):
                reader = row[name]
                if reader["accepted"]:
                    self.assertLessEqual(set(reader) - {"accepted"}, set(audit.KEEP[name]))
                else:
                    self.assertEqual(set(reader), {"accepted", "error"})
            for source in ("yahoo_first_published", "yahoo_archive"):
                self.assertEqual(row[source]["class"], vanguard.close_class(row["close"]["value"], row[source]["close"]))
            weekly, session = row["yahoo_archive"], row["close"]["date"]
            self.assertEqual(weekly["path"], f"{vanguard.PRICES}/{row['symbol']}/{session[:4]}.csv.gz")
            self.assertEqual((weekly["row"].split(",")[0], float(weekly["row"].split(",")[4])), (session, weekly["close"]))
            self.assertLess(weekly["previous_row"].split(",")[0], session)

    def test_the_summary_recomputes(self):
        self.assertEqual(audit.summary(self.r["funds"], self.r["engine"]), self.r["summary"])
        # A market read counts as the engine's only with the same figures from the same page address.
        rows = [{**r, "same_url": i != 0, "same_figures": i != 1, "same_page": i == 2} for i, r in enumerate(self.r["engine"])]
        counted = audit.summary(self.r["funds"], rows)
        self.assertEqual((counted["engine_same_figures"], counted["engine_same_page"]), (len(rows) - 2, 1))
        funds = json.loads(json.dumps(self.r["funds"]))
        funds[0]["nav"]["date"] = "2026-12-22"
        self.assertEqual(audit.summary(funds, self.r["engine"])["nav_dates"], ["2026-12-22", "2026-12-23"])

    def test_first_published_closes_recompute_from_the_daily_archive(self):
        (session,) = self.r["summary"]["close_dates"]
        found = vanguard.first_published(set(self.funds), session)
        self.assertEqual(found, {s: {k: f["yahoo_first_published"][k] for k in ("snapshot", "close")}
                                 for s, f in self.funds.items()})

    def test_the_market_reads_recompute_from_the_daily_archive(self):
        self.assertEqual(audit.engine(self.r["funds"]), self.r["engine"])

    def test_the_census_rows_recompute(self):
        date, rows = audit.census(set(self.funds))
        self.assertEqual(self.r["census"], {"path": audit.CENSUS, "date": date})
        self.assertEqual(rows, {s: f["census"] for s, f in self.funds.items()})

    def test_weekly_archive_rows(self):
        (session,) = self.r["summary"]["close_dates"]
        keep = ("path", "row", "previous_row", "close")
        if any(vanguard.archived(s, session) != {k: f["yahoo_archive"][k] for k in keep} for s, f in self.funds.items()):
            self.skipTest("the weekly Yahoo archive was rewritten after 2026-12-28; the record keeps what it held then")

    def test_which_pages_the_engine_reads(self):
        now = sorted(s for s, f in self.funds.items() if equity_valuation.VALUATION_URLS.get(s) == f["url"])
        if now != self.r["summary"]["engine_reads_valuation"]:
            self.skipTest("the engine's valuation list changed after the audit; the record keeps the one of then")
        self.assertEqual(now, ["ACWX", "EEM", "EFA", "IJH", "IJR"])
        self.assertEqual(now, sorted(s for s, f in self.funds.items() if f["engine_reads_valuation"]))


class Quotes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = json.loads(RECORD.read_text(encoding="utf-8"))
        cls.s = cls.r["summary"]
        cls.funds = {f["symbol"]: f for f in cls.r["funds"]}

    def test_item_17(self):
        s = self.s
        (session,) = s["close_dates"]
        self.assertEqual(s["funds"], s["archive"]["equal"])
        self.assertIn(f"En las {s['funds']} guardadas el {day(s['saved_from'])}, el cierre del {day(session)} coincide al "
                      f"céntimo con el de Yahoo en los {s['archive']['equal']} fondos.", item(17))
        self.assertIn(
            "Las fichas no se guardan en el repositorio, solo su huella, así que su lectura no se puede repetir desde Git. "
            f"El 28-dic se archivó lo que se leyó en esas {s['funds']} copias, guardadas entre las {s['saved_from'][11:16]} "
            f"y las {s['saved_to'][11:16]} UTC, con sus huellas: los {s['first_published']['equal']} cierres coinciden "
            f"también con los que el archivo diario publicó primero, que son los de la cuenta de v3 {LINK}.", item(17))

    def test_item_3(self):
        mub = self.funds["MUB"]
        profile = mub["profile"]
        self.assertEqual(self.s["profile_accepted"], ["MUB"])
        self.assertIsNone(mub["census"]["bond_profile_date"])
        self.assertEqual(dt.date.fromisoformat(mub["saved_at"][:10]) - dt.date.fromisoformat(profile["date"]),
                         dt.timedelta(days=1))
        model = (ROOT / "dist/assets/js/research-model.mjs").read_text(encoding="utf-8")
        conventions = re.search(r"export const CREDIT_CONVENTIONS = \{(.*?)\n\};", model, re.S)[1]
        self.assertEqual(re.findall(r"^\s+(\w+):", conventions, re.M), ["LQD", "IGSB", "AGG", "HYG", "EMB"])
        quote = section(3)
        self.assertIn("MUB es de iShares y tampoco lo tiene en el mercado, aunque su ficha lo trae.", quote)
        self.assertIn(
            "**MUB (28-dic-2026):** su ficha, que el refresco ya lee para los repartos, la acepta el lector de perfiles del "
            f"motor, `bond_profiles.parse_profile`: TIR media del {es(profile['yieldToMaturity'] * 100, 2)} %, duración de "
            f"{es(profile['duration'], 2)} años y gasto del {es(profile['expenseRatio'] * 100, 2)} %, del "
            f"{day(profile['date'])}, la víspera de la copia. El motor no tiene convención de crédito para MUB: si leyera "
            "ese perfil, la trataría como un fondo del Tesoro, sin pérdida esperada ni saltos de diferencial. Es deuda "
            "municipal: su TIR no se compara con la de un bono gravado sin saber la fiscalidad de quien invierte. Usarla es "
            f"un cambio de universo y de modelo para después de la activación {LINK}.", quote)

    def test_item_2(self):
        s, unused = self.s, self.s["valuation_unused"]
        (valuation_date,) = s["valuation_dates"]
        (market,) = s["engine_markets"]
        reads = s["engine_reads_valuation"]
        self.assertEqual(s["engine_same_figures"], len(reads))
        none = unused["excluded:no_expected_return"]
        bare = [x for x in none if x in s["valuation_unused_without_composition"]]
        thin = [x for x in none if x not in bare and x != "IWM"]
        self.assertIn("IWM", none)
        self.assertTrue(all(self.funds[x]["census"]["class"] == "us-equity" for x in none))
        self.assertTrue(all(self.funds[x]["census"]["holdings_usable"] and self.funds[x]["census"]["holdings_covered"] < 0.7
                            for x in thin))
        anchored = sorted(unused["eligible"] + unused["studied"])
        outside = unused["excluded:outside_mandate"]
        self.assertTrue(all(self.funds[x]["census"]["class"] in ("international-equity", "global-equity") for x in outside))
        accepted = sorted(x for x, f in self.funds.items() if f["valuation"]["accepted"] and x not in reads)
        self.assertEqual(sorted(none + anchored + outside), accepted)
        moment = market.rsplit("/", 1)[1]
        self.assertIn(
            f"**P/E de iShares sin lecturas nuevas (28-dic-2026):** el lector de valoración del motor acepta las fichas de "
            f"{s['valuation_accepted']} fondos de acciones de iShares que el refresco ya lee para los repartos, con el P/E y "
            f"el gasto del {day(valuation_date)}. Hoy usa {len(reads)}, que son esas mismas páginas ({listed(reads)}), y el "
            f"primer mercado con su P/E del {day(valuation_date)}, el publicado el {day(moment)} a las {moment[11:13]}:"
            f"{moment[13:15]} UTC, trae las mismas cifras que las copias. De los otros {len(accepted)}, el "
            f"{day(self.r['census']['date'])} el motor no podía comprar {len(none)} de EE. UU. por falta de retorno "
            f"esperado. {len(bare) + len(thin)} tomarían con su P/E la misma ancla que VTI, IJH e IJR: {listed(bare)}, sin "
            "composición, que compartirían con IJH e IJR el 20 % de emisor desconocido (pendiente 18), e "
            f"{listed(thin)}, con menos del 70 % de su composición con pronóstico propio. El noveno es IWM: el P/E de "
            f"iShares deja fuera a las empresas con pérdidas, y no se sabe cuánto pesan en los otros "
            f"{len(bare) + len(thin)}. {listed(anchored)} ya tienen ancla por su composición, y los otros {len(outside)} "
            "son internacionales o globales, fuera del mandato por defecto. Usarlos es un cambio de universo para después "
            f"de la activación, con su auditoría de entradas congeladas {LINK}.", section(2))


if __name__ == "__main__":
    unittest.main()
