"""The holdings source's transcription of the issuer files it names, and backlog item 18's quote of it."""
import io
import json
import subprocess
import unittest
from datetime import datetime, timedelta
from pathlib import Path

try:
    from scripts import holdings_transcription_audit as audit
except ImportError:  # run from inside tests/
    import holdings_transcription_audit as audit

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "docs/auditorias/transcripcion-composicion-2026-12-28.json"
CENSUS = ROOT / "docs/auditorias/censo-elegibles-2026-12-24.json"
HEADER = ("Ticker,Name,Type,Sector,Asset Class,Market Value,Notional Value,Quantity,Price,Location,Exchange,"
          "Currency,FX Rate,Market Currency,Accrual Date,Notional Weight,Market Weight")


def flat(text):
    return " ".join(text.split())


def item(number):
    text = (ROOT / "docs/pendientes.md").read_text(encoding="utf-8")
    start = text.index(f"\n{number}. ")
    return flat(text[start:text.index(f"\n{number + 1}. ", start)])


def comma(x, places=2):
    return f"{x:.{places}f}".replace(".", ",")


def ishares_csv(rows):
    """A small holdings file in the iShares layout: (ticker, asset class, market value, displayed weight)."""
    body = ["iShares Test ETF", 'Fund Holdings as of,"Dec 24, 2026"', 'Inception Date,"May 22, 2000"', "", HEADER]
    for ticker, klass, value, shown in rows:
        body.append(",".join(f'"{x}"' for x in (ticker, ticker + " CORP", "EQUITY", "-", klass, value, value, "1", "1",
                                                "United States", "NYSE", "USD", "1.00", "USD", "-", shown, shown)))
    body += ["", '"The content contained herein is owned or licensed by the issuer."']
    return "\n".join(body).encode()


class Comparison(unittest.TestCase):
    def test_an_ishares_file_gives_market_value_shares_and_displayed_weights(self):
        date, lines = audit.ishares_lines(ishares_csv([
            ("AAA", "Equity", "600.04", "60.00"), ("BRK B", "Equity", "299.96", "30.00"), ("AAA", "Equity", "0.00", "-"),
            ("TINY", "Equity", "0.04", "-"), ("USD", "Cash", "99.96", "10.00"), ("XTSLA", "Money Market", "-", "-")]))
        self.assertEqual(date, "Dec 24, 2026")
        self.assertEqual([t for t, _, _ in lines], ["AAA", "BRK B", "AAA", "TINY", "USD"])
        self.assertEqual([c for _, _, c in lines], [True, True, True, True, False])
        self.assertAlmostEqual(lines[0][1]["market value"], 60.004)
        self.assertEqual(lines[0][1]["displayed weight"], 60.0)
        self.assertIsNone(lines[3][1]["displayed weight"])

    def test_an_spdr_workbook_gives_its_filed_weights(self):
        import openpyxl
        book = openpyxl.Workbook()
        for row in [("Fund Name:", "Test"), ("Ticker Symbol:", "TST"), ("Holdings:", "As of 23-Dec-2026"), (None,),
                    ("Name", "Ticker", "Identifier", "SEDOL", "Weight", "Sector", "Shares Held", "Local Currency"),
                    ("A INC", "AAA", "1", "1", 60.5, "-", 1, "USD"), ("US DOLLAR", "-", "-", "-", 0.25, "-", 1, "USD"),
                    (None, None), ("Holdings are subject to change.", None)]:
            book.active.append(row)
        body = io.BytesIO()
        book.save(body)
        date, lines = audit.spdr_lines(body.getvalue())
        self.assertEqual(date, "As of 23-Dec-2026")
        self.assertEqual(lines, [("AAA", {"filed weight": 60.5}, True), ("-", {"filed weight": 0.25}, False)])

    def test_us_funds_are_paired_by_ticker_adding_up_lines_and_renaming_share_classes(self):
        _, lines = audit.ishares_lines(ishares_csv([
            ("AAA", "Equity", "600.04", "60.00"), ("BRK B", "Equity", "299.96", "30.00"), ("AAA", "Equity", "0.00", "-"),
            ("TINY", "Equity", "0.04", "-"), ("USD", "Cash", "99.96", "10.00")]))
        row = audit.compare({"AAA": 60.004, "BRK.B": 29.996}, lines, "iShares", True)
        self.assertEqual((row["weights_from"], row["matched"], row["renamed"], row["source_only"]), ("market value", 2, ["BRK.B"], []))
        self.assertAlmostEqual(row["max_diff_pp"], 0.0)
        self.assertEqual(row["kept_without_displayed_weight"], 0)
        self.assertEqual(row["file_only"], {"lines": 1, "weight_pp": 0.004, "largest_line_pp": 0.004, "without_displayed_weight": 1})
        self.assertEqual((row["positions"], row["file_lines"]), (2, 4))
        self.assertAlmostEqual(row["other_weight_pp"], 9.996)
        shown = audit.compare({"AAA": 60.0, "BRK.B": 30.0}, lines, "iShares", True)
        self.assertEqual((shown["weights_from"], shown["max_diff_pp"]), ("displayed weight", 0.0))
        missing = audit.compare({"AAA": 60.004, "ZZZ": 1.0}, lines, "iShares", True)
        self.assertEqual((missing["source_only"], missing["matched"]), (["ZZZ"], 1))
        kept = audit.compare({"AAA": 60.004, "TINY": 0.004}, lines, "iShares", True)
        self.assertEqual(kept["kept_without_displayed_weight"], 1)

    def test_other_funds_are_paired_by_closest_weight(self):
        lines = [("A1", {"filed weight": 60.0}, True), ("B1", {"filed weight": 30.0}, True), ("-", {"filed weight": 0.5}, True),
                 ("C1", {"filed weight": 29.9}, True), ("-", {"filed weight": 1.0}, False)]
        row = audit.compare({"a": 30.00004, "b": 59.99996, "c": 29.9}, lines, "SPDR", False)
        self.assertEqual((row["weights_from"], row["paired"], row["unpaired_positions"]), ("filed weight", 3, 0))
        self.assertAlmostEqual(row["max_diff_pp"], 4e-05)
        self.assertEqual(row["left_out"], {"lines": 1, "weight_pp": 0.5, "largest_line_pp": 0.5, "without_ticker": 1})
        more = audit.compare({"a": 60.0, "b": 30.0, "c": 29.9, "d": 0.5, "e": 0.1}, lines, "SPDR", False)
        self.assertEqual((more["paired"], more["unpaired_positions"]), (4, 1))
        below = audit.compare({"a": 30.00004}, [("A1", {"filed weight": 30.0}, True), ("B1", {"filed weight": 31.0}, True)], "SPDR", False)
        self.assertAlmostEqual(below["max_diff_pp"], 4e-05)
        self.assertEqual(below["left_out"]["weight_pp"], 31.0)


class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = json.loads(ARCHIVE.read_text(encoding="utf-8"))
        cls.funds = cls.a["funds"]
        cls.responses = audit.responses(cls.a["market_commit"], cls.a["responses_dirs"])

    def test_it_covers_every_issuer_file_those_responses_name(self):
        self.assertEqual(self.a["schema"], "holdings-transcription-v1")
        self.assertEqual(self.a["responses_dirs"], ["docs/auditorias/respuestas-composicion-2026-12-28"])
        named = sorted(s for s, r in self.responses.items()
                       if (r["raw"].get("source_file") or {}).get("publisher") in audit.PUBLISHERS)
        self.assertEqual(sorted(self.funds), named)
        market = json.loads(subprocess.run(["git", "show", f"{self.a['market_commit']}:dist/data/market.json"], cwd=ROOT,
                                           capture_output=True, check=True).stdout)
        self.assertEqual(market["generated_at"][:10], "2026-12-28")
        issuer = {a["symbol"] for a in market["assets"] if (a.get("holdings") or {}).get("source_layer") == "issuer"}
        self.assertEqual({s for s, r in self.funds.items() if r["source_response"]["path"].startswith("data/holdings/")},
                         issuer & set(named))

    def test_each_fund_quotes_its_response(self):
        classes = {r["symbol"]: r["class"] for r in json.loads(CENSUS.read_text(encoding="utf-8"))["assets"]}
        for symbol, row in self.funds.items():
            response = self.responses[symbol]
            named, holdings = response["raw"]["source_file"], response["raw"]["holdings"]
            self.assertEqual(row["source_response"], {"path": response["path"], "sha256": response["sha256"]})
            self.assertEqual((row["publisher"], row["url"], row["source_file_date"], row["source_fetched_at"]),
                             (named["publisher"], named["url"], named["file_date"], named["fetched_at"]))
            self.assertEqual(row["class"], classes[symbol])
            self.assertEqual(row["same_bytes"], row["sha256"] == named["sha256"] and row["bytes"] == named["bytes"])
            self.assertTrue(row["same_bytes"], symbol)
            self.assertIn(row["weights_from"], audit.BASES[row["publisher"]])
            self.assertEqual(row["positions"], len(holdings))
            self.assertEqual(row["source_weight_pp"], round(sum(holdings.values()), 6))
            if row["class"] == "us-equity":
                self.assertEqual(row["matched"] + len(row["source_only"]), row["positions"])
                self.assertLessEqual(set(row["renamed"]) | set(row["source_only"]), set(holdings))
                self.assertTrue(all("." in k for k in row["renamed"]), symbol)
                self.assertLessEqual(row["file_only"]["without_displayed_weight"], row["file_only"]["lines"])
            else:
                self.assertEqual(row["paired"] + row["unpaired_positions"], row["positions"])
                self.assertLessEqual(row["left_out"]["without_ticker"], row["left_out"]["lines"])

    def test_the_files_were_fetched_once_each_two_seconds_apart_within_one_utc_day(self):
        times = sorted(datetime.fromisoformat(r["fetched_at"].replace("Z", "+00:00")) for r in self.funds.values())
        self.assertEqual({t.date().isoformat() for t in times}, {"2026-12-28"})
        self.assertGreaterEqual(min(b - a for a, b in zip(times, times[1:])), timedelta(seconds=2))
        self.assertEqual((self.a["fetch"]["from"], self.a["fetch"]["to"]),
                         (min(r["fetched_at"] for r in self.funds.values()), max(r["fetched_at"] for r in self.funds.values())))
        self.assertEqual(len({r["url"] for r in self.funds.values()}), len(self.funds))

    def test_the_summary_is_the_tally_of_the_funds(self):
        rows = list(self.funds.values())
        us = [r for r in rows if r["class"] == "us-equity"]
        other = [r for r in rows if r["class"] != "us-equity"]
        tally = lambda rs, key: {v: sum(r[key] == v for r in rs) for v in {r[key] for r in rs}}
        span = lambda xs: [min(xs), max(xs)]
        self.assertEqual(self.a["summary"], {
            "files": len(rows), "same_bytes": sum(r["same_bytes"] for r in rows), "by_publisher": tally(rows, "publisher"),
            "us_equity": {"funds": len(us), "every_position_in_file": all(not r["source_only"] for r in us),
                          "weights_from": tally(us, "weights_from"), "max_diff_pp": max(r["max_diff_pp"] for r in us),
                          "file_only_weight_pp": span([r["file_only"]["weight_pp"] for r in us]),
                          "file_only_largest_line_pp": max(r["file_only"]["largest_line_pp"] for r in us),
                          "other_weight_pp": span([r["other_weight_pp"] for r in us])},
            "others": {"funds": len(other), "every_position_paired": all(r["unpaired_positions"] == 0 for r in other),
                       "weights_from": tally(other, "weights_from"), "max_diff_pp": max(r["max_diff_pp"] for r in other),
                       "left_out_lines": span([r["left_out"]["lines"] for r in other]),
                       "left_out_weight_pp": span([r["left_out"]["weight_pp"] for r in other]),
                       "other_weight_pp": span([r["other_weight_pp"] for r in other])},
        })

    def test_item_18_quotes_it(self):
        quote, s, funds = item(18), self.a["summary"], self.funds
        us, other = s["us_equity"], s["others"]
        market = sum(r["source_response"]["path"].startswith("data/holdings/") for r in funds.values())
        manifest = json.loads((ROOT / self.a["responses_dirs"][0] / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(s["same_bytes"], s["files"])
        self.assertIn(
            f"**Transcripción (28-dic-2026):** de los {s['files']} fondos cuya composición la fuente transcribe de iShares "
            f"({s['by_publisher']['iShares']}) o de SPDR ({s['by_publisher']['SPDR']}), los {market} del mercado generado el "
            f"28-dic y {s['files'] - market} de los {len(manifest['responses'])}, el emisor servía el 28-dic, entre las "
            f"{self.a['fetch']['from'][11:16]} y las {self.a['fetch']['to'][11:16]} UTC, el mismo archivo que la fuente dice "
            f"haber leído: el mismo SHA-256 en los {s['same_bytes']}.", quote)
        self.assertTrue(us["every_position_in_file"])
        self.assertLess(us["max_diff_pp"], 0.0001)
        four = all(abs(round(v, 4) - v) < 1e-9 for r in self.responses.values() for v in r["raw"]["holdings"].values())
        self.assertTrue(four)
        self.assertIn(
            f"En los {us['funds']} de acciones de EE. UU., cada posición está en el archivo con su ticker («BRK.B» donde el "
            "archivo escribe «BRK B»), con un peso que difiere en menos de 0,0001 puntos porcentuales: la fuente da cuatro "
            "decimales.", quote)
        self.assertEqual([k for k, r in funds.items() if r["weights_from"] == "displayed weight"], ["IJH"])
        self.assertIn("Solo en IJH copia el peso que muestra el archivo, redondeado a centésimas.", quote)
        us_rows = {k: r for k, r in funds.items() if r["class"] == "us-equity"}
        self.assertEqual({r["kept_without_displayed_weight"] for r in us_rows.values()}, {0})
        self.assertLess(us["file_only_largest_line_pp"], 0.005)
        visible = sorted(k for k, r in us_rows.items() if r["file_only"]["weight_pp"] >= 0.01)
        self.assertEqual(visible, ["IWB", "IWD", "IWF"])
        for k in visible:
            self.assertEqual(us_rows[k]["file_only"]["without_displayed_weight"], us_rows[k]["file_only"]["lines"])
        self.assertIn(
            "Deja fuera las líneas que el archivo muestra sin peso, de menos de 0,005 % cada una: en IWB, IWD e IWF suman "
            + ", ".join(f"un {comma(us_rows[k]['file_only']['weight_pp'])}" for k in visible[:-1])
            + f" y un {comma(us_rows[visible[-1]]['file_only']['weight_pp'])} %.", quote)
        self.assertTrue(other["every_position_paired"])
        self.assertLess(other["max_diff_pp"], 0.0002)
        self.assertEqual({r["class"] for r in funds.values() if r["class"] != "us-equity"}, {"international-equity", "global-equity"})
        largest = max((r for r in funds.values() if r["class"] != "us-equity"), key=lambda r: r["left_out"]["weight_pp"])
        self.assertEqual(largest, funds["EWZ"])
        self.assertEqual((largest["left_out"]["lines"], largest["left_out"]["without_ticker"]), (1, 1))
        self.assertIn(
            f"En los {other['funds']} internacionales y globales, cuyos tickers la fuente reescribe, cada peso tiene en el "
            f"archivo una línea que difiere en menos de 0,0002 puntos, y quedan fuera de {other['left_out_lines'][0]} a "
            f"{other['left_out_lines'][1]} líneas por fondo, con un {comma(other['left_out_weight_pp'][1])} % como mucho "
            "(una línea sin ticker de EWZ) ([auditoría](auditorias/transcripcion-composicion-2026-12-28.json); de los "
            "archivos solo se guarda el SHA-256).", quote)


if __name__ == "__main__":
    unittest.main()
