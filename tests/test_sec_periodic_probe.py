"""Research probe of 10-Q/10-K dividend dates: synthetic inline XBRL, no network."""
import gzip
import json
import tempfile
import unittest
from pathlib import Path

from scripts import sec_dividend_declarations as sec
from scripts import sec_periodic_probe as periodic
from tests.test_sec_dividend_declarations import CIK, Clock, FakeWeb, SUBMISSIONS_URL

REPORT = """<html><body>
<ix:header><ix:resources>
<xbrli:context id="c-9"><xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">0001166691</xbrli:identifier>
<xbrli:segment><xbrldi:explicitMember dimension="us-gaap:DividendsAxis">cmcsa:QuarterlyDividendMember</xbrldi:explicitMember>
</xbrli:segment></xbrli:entity><xbrli:period><xbrli:startDate>2026-07-01</xbrli:startDate>
<xbrli:endDate>2026-09-30</xbrli:endDate></xbrli:period></xbrli:context>
<xbrli:context id="c-10"><xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">0001166691</xbrli:identifier>
</xbrli:entity><xbrli:period><xbrli:instant>2026-09-30</xbrli:instant></xbrli:period></xbrli:context>
</ix:resources></ix:header>
<table><tr><td>Declared</td><td>Per share</td><td>Record</td><td>Paid</td></tr>
<tr><td>July 2026</td>
<td>$<ix:nonFraction name="us-gaap:CommonStockDividendsPerShareDeclared" contextRef="c-9" unitRef="usdPerShare"
 decimals="2" format="ixt:num-dot-decimal">0.33</ix:nonFraction></td>
<td><ix:nonNumeric name="us-gaap:DividendsPayableDateOfRecordDayMonthAndYear" contextRef="c-9"
 format="ixt:date-monthname-day-year-en"><span>October 7,</span> 2026</ix:nonNumeric></td>
<td><ix:nonNumeric name="us-gaap:DividendsPayableDateToBePaidDayMonthAndYear" contextRef="c-9"
 format="ixt:date-monthname-day-year-en">October 22, 2026</ix:nonNumeric></td></tr>
<tr><td><ix:nonNumeric name="us-gaap:DividendsPayableDateToBePaidDayMonthAndYear" contextRef="c-10"
 format="ixt:date-monthname-day-year-en">January 27, 2027</ix:nonNumeric></td></tr></table>
<p>In October 2026, our Board of Directors declared a quarterly dividend of $0.33 per share, payable on January 27,
2027 to shareholders of record as of the close of business on January 13, 2027.</p>
</body></html>"""


class InlineFactTests(unittest.TestCase):
    def test_dates_and_amounts_of_one_context_make_a_declaration(self):
        found, counts = periodic.xbrl_declarations(REPORT.encode(), "2026-10-30")
        self.assertEqual([(d["record_date"], d["pay_date"], d["amount_per_share"]) for d in found],
                         [("2026-10-07", "2026-10-22", 0.33)])
        self.assertEqual(found[0]["members"], ["us-gaap:DividendsAxis=cmcsa:QuarterlyDividendMember"])
        # The lone payment date in another context counts as partial, not as a declaration.
        self.assertEqual(counts, {"date_facts": 3, "amount_facts": 1, "partial_contexts": 1})

    def test_fact_values(self):
        self.assertEqual(str(periodic._fact_date("2026-11-13", None)), "2026-11-13")
        self.assertEqual(str(periodic._fact_date("Nov. 13, 2026", None)), "2026-11-13")
        self.assertIsNone(periodic._fact_date("November 13", None))
        self.assertEqual(periodic._fact_amount({"text": "1,250", "scale": "-3", "sign": None}), 1.25)
        self.assertIsNone(periodic._fact_amount({"text": "—", "scale": None, "sign": None}))


class ShardTests(unittest.TestCase):
    def test_parts_cover_every_symbol_once(self):
        symbols = ["MSFT", "AAPL", "KO", "JNJ", "PG", "XOM", "CVX"]
        parts = [periodic.shard(symbols, f"{k}/3") for k in (1, 2, 3)]
        self.assertEqual(sorted(sum(parts, [])), sorted(symbols))
        self.assertEqual(parts[0], ["AAPL", "KO", "XOM"])
        self.assertEqual(periodic.shard(symbols, "1/1"), sorted(symbols))
        for spec in ("0/3", "4/3", "3", "a/b", "", None):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                periodic.shard(symbols, spec)


class ProbeTests(unittest.TestCase):
    def test_routes_are_measured_separately_and_together(self):
        recent = {"form": ["10-Q"], "filingDate": ["2026-10-30"], "accessionNumber": ["0001166691-26-000060"],
                  "items": [""], "acceptanceDateTime": ["2026-10-30T16:00:00.000Z"], "primaryDocument": ["q3.htm"]}
        folder = f"https://www.sec.gov/Archives/edgar/data/{CIK}/000116669126000060/"
        web = FakeWeb({SUBMISSIONS_URL: {"filings": {"recent": recent, "files": []}},
                       folder + "q3.htm": gzip.compress(REPORT.encode())})
        index = {"records": [{"ex_date": "2026-10-07", "amount_per_share": 0.33},
                             {"ex_date": "2027-01-13", "amount_per_share": 0.33}], "coverage_end": "2027-01-20"}
        with tempfile.TemporaryDirectory() as tmp:
            snapshot = Path(tmp) / "snapshot.json"
            snapshot.write_text(json.dumps({"assets": [
                {"symbol": "CMCSA", "type": "stock", "cik": CIK, "splits": [], "distribution_index": index}]}))
            clock = Clock()
            edgar = sec.Edgar("contact@example.org", opener=web, clock=clock, sleep=clock.sleep,
                              max_bytes=periodic.MAX_REPORT_BYTES)
            report = periodic.probe(edgar, snapshot, ["CMCSA"], "2026-07-01", "2026-09-30", "2027-01-15")
        routes = report["symbols"]["CMCSA"]["routes"]
        self.assertEqual((routes["8k"]["paired"], routes["xbrl"]["paired"], routes["text"]["paired"]), (0, 1, 1))
        self.assertTrue(routes["all"]["complete"])
        self.assertFalse(routes["xbrl"]["complete"])
        self.assertEqual(report["summary"]["routes"]["all"]["complete_payers"], 1)
        self.assertTrue(report["research_only"])


if __name__ == "__main__":
    unittest.main()
