"""Dividend declarations read from issuer filings; synthetic documents, no network."""
import gzip
import io
import json
import unittest
import urllib.error
from pathlib import Path

from scripts import sec_dividend_declarations as sec

ROOT = Path(__file__).resolve().parents[1]


def parsed(text, filed):
    found, skipped = sec.declarations(text.encode(), filed)
    return [(f["amount_per_share"], f["record_date"], f["pay_date"]) for f in found], [s["reason"] for s in skipped]


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeWeb:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def __call__(self, request, timeout=None):
        self.calls.append((request.full_url, request.get_header("User-agent")))
        page = self.pages[request.full_url]
        if isinstance(page, Exception):
            raise page
        return Response(page if isinstance(page, bytes) else json.dumps(page).encode())


class Clock:
    def __init__(self):
        self.now, self.pauses = 0.0, []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.pauses.append(round(seconds, 6))
        self.now += seconds


class DeclarationTests(unittest.TestCase):
    def test_common_press_release_wordings(self):
        cases = [
            ("2025-10-29", "<p>Alphabet&#8217;s Board of Directors has declared a cash dividend of $0.21 per share of "
             "Class A, Class B, and Class C stock, payable on December 15, 2025, to stockholders of record as of "
             "December 8, 2025.</p>", (0.21, "2025-12-08", "2025-12-15")),
            ("2025-11-19", "<p>NVIDIA will pay its next quarterly cash dividend of $0.01 per share on December 26, "
             "2025, to all shareholders of record on December 4, 2025.</p>", (0.01, "2025-12-04", "2025-12-26")),
            ("2025-12-17", "<div><span>declared a quarterly dividend of </span><span>$</span><span>0.115</span>"
             "<span> per share, payable in cash on January 14, 2026, to shareholders of record as of the close of "
             "business on December 29, 2025.</span></div>", (0.115, "2025-12-29", "2026-01-14")),
            ("2026-01-30", "<p>The board of directors of UPS today declared a regular quarterly dividend of $1.64 per "
             "share on all outstanding Class A and Class B shares. The dividend is payable March 5, 2026, to "
             "shareowners of record on Feb. 17, 2026.</p>", (1.64, "2026-02-17", "2026-03-05")),
            ("2025-11-04", "<p>EOG&#8217;s Board of Directors declared a quarterly dividend on the common stock of "
             "$1.02 per share payable January 30, 2026, to stockholders of record as of January 16, 2026.</p>",
             (1.02, "2026-01-16", "2026-01-30")),
            ("2025-12-10", "<p>U.S. Bancorp declared a regular quarterly dividend of $0.52 per common share, payable "
             "January 15, 2026, to shareholders of record at the close of business on December 31, 2025.</p>",
             (0.52, "2025-12-31", "2026-01-15")),
            ("2025-12-09", "<p>The Board declared a regular quarterly dividend of $1.51 per share of common stock. "
             "The dividend is payable on Thursday, March 26, 2026 to shareholders of record as of the close of "
             "business on Wednesday, March 4, 2026.</p>", (1.51, "2026-03-04", "2026-03-26")),
        ]
        for filed, text, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(parsed(text, filed), ([expected], []))

    def test_annualized_rates_and_increases_do_not_count_as_the_amount(self):
        text = ("<p>The Board approved a 6.5% increase in the dividend to $1.32 per share on an annualized basis and "
                "declared a quarterly dividend of $0.33 per share. The dividend is payable on April 22, 2026 to "
                "shareholders of record as of the close of business on April 1, 2026.</p>")
        self.assertEqual(parsed(text, "2026-01-29"), ([(0.33, "2026-04-01", "2026-04-22")], []))
        raised = ("<p>The Board raised the quarterly dividend from $0.31 to $0.33 per share, payable on May 1, 2026 "
                  "to holders of record on April 10, 2026.</p>")
        self.assertEqual(parsed(raised, "2026-03-02"), ([(0.33, "2026-04-10", "2026-05-01")], []))

    def test_preferred_shares_and_ambiguous_sentences_are_left_out(self):
        text = ("<p>Truist declared a quarterly common stock dividend of $0.52 per share, payable March 2, 2026, to "
                "shareholders of record on Feb. 13, 2026. The board also declared dividends on the company&#8217;s "
                "Series I, J, O and Q perpetual preferred stock of $1,000 per share, payable March 2, 2026 to holders "
                "of record on Feb. 13, 2026.</p>")
        self.assertEqual(parsed(text, "2026-01-27"), ([(0.52, "2026-02-13", "2026-03-02")], ["other_security"]))
        two = ("<p>The Board declared an annual variable dividend of $13.50 per common share and a quarterly dividend "
               "of $0.10 per common share, payable on January 14, 2026, to shareholders of record at the close of "
               "business on January 8, 2026.</p>")
        self.assertEqual(parsed(two, "2025-12-12"), ([], ["several_amounts"]))
        dates = ("<p>Dividends of $0.10 per share are payable on January 14, 2026 and April 14, 2026 to holders of "
                 "record on January 8, 2026 and April 8, 2026.</p>")
        self.assertEqual(parsed(dates, "2025-12-12"), ([], ["several_dates"]))
        backwards = ("<p>A dividend of $0.10 per share is payable on January 2, 2025 to holders of record on "
                     "January 8, 2026.</p>")
        self.assertEqual(parsed(backwards, "2025-12-12"), ([], ["implausible_dates"]))

    def test_years_cents_and_plain_text_documents(self):
        cents = "<p>The dividend of 25 cents per share will be paid on January 9 to holders of record on December 22.</p>"
        self.assertEqual(parsed(cents, "2025-12-12"), ([(0.25, "2025-12-22", "2026-01-09")], []))
        plain = ("BOARD ACTION\n\nThe Board of Directors declared a quarterly dividend of $0.26 per share,\npayable on "
                 "January 15, 2026, to shareholders of record on\nDecember 31, 2025.\n\nOther text.")
        self.assertEqual(parsed(plain, "2025-12-12"), ([(0.26, "2025-12-31", "2026-01-15")], []))
        hidden = ("<html><body><ix:header><div>dividend of $9.99 per share payable on May 1, 2026 to holders of "
                  "record on April 1, 2026</div></ix:header><p>No dividend was declared.</p></body></html>")
        self.assertEqual(parsed(hidden, "2026-01-02"), ([], []))


class PairingTests(unittest.TestCase):
    DECLARED = [
        {"amount_per_share": 0.52, "record_date": "2026-02-13", "pay_date": "2026-03-02"},
        {"amount_per_share": 0.52, "record_date": "2026-02-13", "pay_date": "2026-03-02"},
        {"amount_per_share": 0.52, "record_date": "2026-05-08", "pay_date": "2026-06-01"},
    ]

    def test_each_indexed_dividend_needs_one_consistent_declaration(self):
        index = [{"ex_date": "2026-02-13", "amount_per_share": 0.52},
                 {"ex_date": "2026-05-08", "amount_per_share": 0.52}]
        result = sec.match_events(index, self.DECLARED, "2026-01-01", "2026-06-30")
        self.assertTrue(result["complete"])
        self.assertEqual([(e["ex_date"], e["pay_date"], e["declarations"]) for e in result["events"]],
                         [("2026-02-13", "2026-03-02", 2), ("2026-05-08", "2026-06-01", 1)])
        # Outside the window nothing is required; at its edge the start is excluded.
        self.assertTrue(sec.match_events(index, [], "2026-05-08", "2026-05-08")["complete"])
        self.assertFalse(sec.match_events(index, [], "2026-05-07", "2026-05-08")["complete"])

    def test_missing_conflicting_and_unindexed_dividends_block(self):
        index = [{"ex_date": "2026-02-13", "amount_per_share": 0.52}]
        missing = sec.match_events(index + [{"ex_date": "2026-03-20", "amount_per_share": 0.50}],
                                   self.DECLARED[:2], "2026-01-01", "2026-03-31")
        self.assertEqual(missing["unmatched"], [{"ex_date": "2026-03-20", "amount_per_share": 0.50}])
        conflict = self.DECLARED[:2] + [{"amount_per_share": 0.52, "record_date": "2026-02-13",
                                         "pay_date": "2026-03-09"}]
        self.assertEqual(len(sec.match_events(index, conflict, "2026-01-01", "2026-03-31")["conflicts"]), 1)
        unindexed = sec.match_events(index, self.DECLARED, "2026-01-01", "2026-05-06")
        # The May declaration's record date is within four days of the window end.
        self.assertEqual(unindexed["unindexed"], [["2026-05-08", "2026-06-01", 0.52]])
        self.assertFalse(unindexed["complete"])
        late = [{"amount_per_share": 0.52, "record_date": "2026-02-18", "pay_date": "2026-03-02"}]
        self.assertEqual(len(sec.match_events(index, late, "2026-01-01", "2026-03-31")["unmatched"]), 1)

    def test_declarations_at_the_window_edges_are_not_false_alarms(self):
        # Ex-date on the cut, record date after it (holiday): paired outside the window.
        index = [{"ex_date": "2026-12-31", "amount_per_share": 0.25}]
        declared = [{"amount_per_share": 0.25, "record_date": "2027-01-01", "pay_date": "2027-01-15"}]
        self.assertTrue(sec.match_events(index, declared, "2026-12-31", "2027-02-12")["complete"])
        # A record date the index has not reached yet cannot be judged unindexed.
        future = [{"amount_per_share": 0.25, "record_date": "2027-02-15", "pay_date": "2027-03-01"}]
        self.assertTrue(sec.match_events([], future, "2026-12-31", "2027-02-12",
                                         coverage_end="2027-02-12")["complete"])
        self.assertFalse(sec.match_events([], future, "2026-12-31", "2027-02-12",
                                          coverage_end="2027-02-19")["complete"])

    def test_split_restated_index_amounts_pair_with_declared_amounts(self):
        index = [{"ex_date": "2024-03-05", "amount_per_share": 0.004}]
        declared = [{"amount_per_share": 0.04, "record_date": "2024-03-06", "pay_date": "2024-03-27"}]
        splits = [{"date": "2024-06-10", "ratio": 10.0}]
        self.assertTrue(sec.match_events(index, declared, "2024-01-01", "2024-03-31", splits)["complete"])
        self.assertFalse(sec.match_events(index, declared, "2024-01-01", "2024-03-31")["complete"])


class EdgarTests(unittest.TestCase):
    def test_requires_identified_contact_and_paces_requests(self):
        with self.assertRaises(ValueError):
            sec.Edgar("  ")
        clock = Clock()
        url = "https://data.sec.gov/submissions/CIK0000000001.json"
        web = FakeWeb({url: gzip.compress(b'{"a": 1}')})
        edgar = sec.Edgar("Research contact@example.org", opener=web, clock=clock, sleep=clock.sleep)
        self.assertEqual(edgar.get(url), b'{"a": 1}')
        self.assertEqual(edgar.get(url), b'{"a": 1}')
        self.assertEqual(clock.pauses, [sec.REQUEST_INTERVAL])
        self.assertEqual(web.calls[0][1], "Research contact@example.org")

    def test_retries_overload_and_stops_on_refusal(self):
        clock = Clock()
        url = "https://www.sec.gov/x"
        busy = urllib.error.HTTPError(url, 503, "busy", None, None)
        web = FakeWeb({url: busy})
        edgar = sec.Edgar("contact@example.org", opener=web, clock=clock, sleep=clock.sleep)
        with self.assertRaises(urllib.error.HTTPError):
            edgar.get(url)
        self.assertEqual(len(web.calls), 4)
        web.pages[url] = urllib.error.HTTPError(url, 403, "undeclared", None, None)
        web.calls.clear()
        with self.assertRaises(urllib.error.HTTPError):
            edgar.get(url)
        self.assertEqual(len(web.calls), 1)

    def test_filings_follow_older_pages_and_keep_dividend_items(self):
        recent = {"form": ["8-K", "424B2", "8-K", "10-Q"], "filingDate": ["2026-02-01", "2026-01-20",
                                                                          "2026-01-15", "2026-01-10"],
                  "accessionNumber": ["a-1", "a-2", "a-3", "a-4"], "items": ["5.02,9.01", "", "8.01,9.01", ""],
                  "acceptanceDateTime": ["t1", "t2", "t3", "t4"], "primaryDocument": ["d1", "d2", "d3", "d4"]}
        older = {"form": ["8-K", "8-K"], "filingDate": ["2025-12-01", "2025-06-01"],
                 "accessionNumber": ["a-5", "a-6"], "items": ["2.02,9.01", "7.01"],
                 "acceptanceDateTime": ["t5", "t6"], "primaryDocument": ["d5", "d6"]}
        web = FakeWeb({
            "https://data.sec.gov/submissions/CIK0000000042.json": {"filings": {"recent": recent, "files": [
                {"name": "CIK0000000042-submissions-001.json", "filingFrom": "2025-01-01", "filingTo": "2025-12-31"},
                {"name": "CIK0000000042-submissions-002.json", "filingFrom": "2020-01-01", "filingTo": "2024-12-31"}]}},
            "https://data.sec.gov/submissions/CIK0000000042-submissions-001.json": older})
        clock = Clock()
        edgar = sec.Edgar("contact@example.org", opener=web, clock=clock, sleep=clock.sleep)
        result = sec.company_filings(edgar, 42, "2025-09-01")
        self.assertEqual([(f["accession"], f["relevant"]) for f in result],
                         [("a-1", False), ("a-3", True), ("a-5", True)])
        self.assertEqual(len(web.calls), 2)

    def test_index_keeps_the_report_and_its_press_release_exhibits(self):
        folder = "https://www.sec.gov/Archives/edgar/data/42/000004226026000001/"
        index = ("<table><tr><th>Seq</th><th>Description</th><th>Document</th><th>Type</th><th>Size</th></tr>"
                 "<tr><td>1</td><td>8-K</td><td><a href=\"/ix?doc=/Archives/edgar/data/42/000004226026000001/r8k.htm\">"
                 "r8k.htm</a></td><td>8-K</td><td>9</td></tr>"
                 "<tr><td>2</td><td>PRESS RELEASE</td><td><a href=\"/Archives/edgar/data/42/000004226026000001/ex991.htm\">"
                 "ex991.htm</a></td><td>EX-99.1</td><td>9</td></tr>"
                 "<tr><td>3</td><td></td><td><a href=\"/Archives/edgar/data/42/000004226026000001/logo.jpg\">logo.jpg</a>"
                 "</td><td>GRAPHIC</td><td>9</td></tr>"
                 "<tr><td>4</td><td></td><td><a href=\"/Archives/edgar/data/42/000004226026000001/ex101.htm\">ex101.htm"
                 "</a></td><td>EX-10.1</td><td>9</td></tr></table>")
        web = FakeWeb({folder + "0000042260-26-000001-index.htm": index.encode()})
        clock = Clock()
        edgar = sec.Edgar("contact@example.org", opener=web, clock=clock, sleep=clock.sleep)
        docs = sec.filing_documents(edgar, 42, "0000042260-26-000001")
        self.assertEqual([(d[1], d[2]) for d in docs], [("8-K", "r8k.htm"), ("EX-99.1", "ex991.htm")])
        self.assertTrue(all(d[0].startswith(folder) for d in docs))


class IsolationTests(unittest.TestCase):
    def test_declarations_never_reach_the_engine_or_its_market_file(self):
        for name in ("scripts/refresh_data.py", "scripts/distributions.py", "scripts/seal_forecast.mjs"):
            self.assertNotIn("sec_dividend_declarations", (ROOT / name).read_text(encoding="utf-8"), name)
        for path in (ROOT / "dist/assets").rglob("*.mjs"):
            self.assertNotIn("dividend-declaration", path.read_text(encoding="utf-8"), path.name)


if __name__ == "__main__":
    unittest.main()
