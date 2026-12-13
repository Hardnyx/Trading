"""Dividend declarations read from issuer filings; synthetic documents, no network."""
import gzip
import io
import json
import unittest
import urllib.error
from pathlib import Path

from scripts import sec_dividend_declarations as sec
from scripts import sec_dividend_rules as rules

ROOT = Path(__file__).resolve().parents[1]


def parsed(text, filed):
    found, skipped = rules.declarations(text.encode(), filed)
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

    def test_wordings_the_unregistered_draft_missed(self):
        # Sentences from issuer 8-K exhibits that the draft rules (probe run 49081677013) skipped or misread.
        cases = [
            ("2026-06-10", "On June 10, 2026, the Board of Directors declared a quarterly cash dividend of one dollar "
             "and sixty-three cents ($1.63) per share of Company common stock, payable on August 19, 2026 to "
             "shareholders of record at the close of business on July 20, 2026.", (1.63, "2026-07-20", "2026-08-19")),
            ("2026-06-10", "IRVING, Texas, June 10, 2026 – The Board of Directors of Caterpillar Inc. (NYSE: CAT) "
             "voted today to raise the quarterly dividend by 12 cents, an eight percent increase, to one dollar and "
             "sixty-three cents ($1.63) per share of common stock payable Aug. 19, 2026, to shareholders of record "
             "at the close of business July 20, 2026.", (1.63, "2026-07-20", "2026-08-19")),
            ("2026-07-16", "•The Board of Directors declared a $1.15 quarterly dividend per share, an increase of "
             "15 cents, payable on August 14, 2026 to common shareholders of record on July 31, 2026.",
             (1.15, "2026-07-31", "2026-08-14")),
            ("2026-12-02", "HPE is also announcing a quarterly dividend of $0.17 common per share, the first in HPE's "
             "fiscal year 2027, payable on or about January 8, 2027, to stockholders of record as of the close of "
             "business on December 9, 2026.", (0.17, "2026-12-09", "2027-01-08")),
            ("2026-02-02", "As part of this capital return plan, on January 30, 2026, the Board of Directors of the "
             "Company declared a quarterly dividend of $0.7075 on each outstanding share of common stock payable on "
             "May 1, 2026 to stockholders of record of such stock at the close of business on April 10, 2026.",
             (0.7075, "2026-04-10", "2026-05-01")),
            ("2026-02-03", "Alphabet’s Board of Directors declared a quarterly cash dividend of $0.21 payable on "
             "March 16, 2026 to stockholders of record for each of the Company’s Class A, Class B, and Class C "
             "shares as of March 9, 2026.", (0.21, "2026-03-09", "2026-03-16")),
            ("2026-05-27", "NVIDIA is increasing its quarterly cash dividend from $0.01 per share to $0.25 per share of "
             "common stock, which will be paid on June 26, 2026, to all shareholders of record on June 4, 2026.",
             (0.25, "2026-06-04", "2026-06-26")),
            ("2026-10-30", "AbbVie is announcing today that its board of directors declared an increase in the "
             "company's quarterly cash dividend from $1.73 per share to $1.82 per share beginning with the dividend "
             "payable on February 16, 2027 to shareholders of record as of January 15, 2027.",
             (1.82, "2027-01-15", "2027-02-16")),
            ("2026-09-23", "On September 23, 2026, FCX’s Board declared cash dividends totaling $0.15 per share on "
             "its common stock (including a $0.075 per share quarterly base cash dividend and a $0.075 per share "
             "quarterly variable, performance-based cash dividend), which will be paid on November 2, 2026, to "
             "common stockholders of record as of October 15, 2026.", (0.15, "2026-10-15", "2026-11-02")),
            ("2026-07-14", "CINCINNATI, July 14, 2026 – The Board of Directors of The Procter & Gamble Company "
             "(NYSE:PG) declared a quarterly dividend of $1.0885 per share on the Common Stock and on the Series A and "
             "Series B ESOP Convertible Class A Preferred Stock of the Company, payable on or after August 17, 2026 to "
             "Common Stock shareowners of record at the close of business on July 24, 2026, and to Series A and "
             "Series B ESOP Convertible Class A Preferred Stock shareowners of record at the start of business on "
             "July 24, 2026.", (1.0885, "2026-07-24", "2026-08-17")),
            ("2026-10-27", "On October 27, 2026, the Company’s board of directors declared a quarterly cash "
             "dividend in the amount of $0.780 per share of class A common stock (determined in the case of all other "
             "outstanding common and preferred stock on an as-converted basis), payable on December 1, 2026, to all "
             "holders of record as of November 10, 2026.", (0.78, "2026-11-10", "2026-12-01")),
            ("2026-09-17", "DALLAS (Sept. 17, 2026) \u2013 Texas Instruments Incorporated (TI) (Nasdaq: TXN) today "
             "said it will raise its quarterly cash dividend 7%, from $1.42 per share to $1.52, or $6.08 annualized. "
             "The higher dividend will be payable November 10, 2026, to stockholders of record on October 30, 2026.",
             (1.52, "2026-10-30", "2026-11-10")),
            ("2026-02-24", "The Home Depot today announced that its board of directors declared a quarterly dividend of "
             "$2.30 per share, which equates to an annual dividend of $9.20 per share. The dividend is payable on "
             "March 26, 2026, to shareholders of record at the close of business on March 12, 2026.",
             (2.30, "2026-03-12", "2026-03-26")),
            ("2026-04-28", "The board declared a quarterly dividend of $0.53 per share, an annual rate of $2.12, "
             "payable on June 1, 2026 to holders of record on May 15, 2026.", (0.53, "2026-05-15", "2026-06-01")),
        ]
        for filed, text, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(parsed("<p>" + text + "</p>", filed), ([expected], []))

    def test_clauses_paragraphs_and_other_classes(self):
        mixed = ("<p>Alphabet's board of directors declared a quarterly cash dividend of $0.22 per share.</p><p>The "
                 "mandatory convertible preferred stock dividend is payable on November 15, 2026 to stockholders of "
                 "record for each of the company's Series A and Series B shares as of November 1, 2026, and the common "
                 "stock dividend is payable on December 14, 2026 to stockholders of record for each of the company's "
                 "Class A, Class B, and Class C shares as of December 7, 2026.</p>")
        self.assertEqual(parsed(mixed, "2026-10-29"), ([(0.22, "2026-12-07", "2026-12-14")], []))
        later = ("<p>The board of directors has declared a quarterly dividend of $0.26 per share of common stock.</p>"
                 "<p>Other business.</p><p>The dividend payment will be made on January 6, 2027, to holders of record "
                 "on December 2, 2026.</p>")
        self.assertEqual(parsed(later, "2026-11-05"), ([(0.26, "2026-12-02", "2027-01-06")], []))
        preferred = ("<p>On November 4, 2026, the Board of Directors approved declaring a cash dividend of $0.953125 "
                     "per share of its 7.625% Series C Mandatory Convertible Preferred Stock, payable on December 1, "
                     "2026, to holders of record as of the close of business on November 15, 2026.</p>")
        self.assertEqual(parsed(preferred, "2026-11-04"), ([], ["other_security"]))
        # A preferred amount nearby is never taken for the common one.
        nearby = ("<p>The board declared a dividend of $25.00 per share on its Series L preferred stock. The common "
                  "dividend is payable on May 1, 2026 to holders of record on April 10, 2026.</p>")
        self.assertEqual(parsed(nearby, "2026-03-02"), ([], ["other_security"]))
        farther = ("<p>The board declared a quarterly dividend of $0.50 per share of common stock. It also declared a "
                   "dividend of $25.00 per share on its Series L preferred stock. The common dividend is payable on "
                   "May 1, 2026 to holders of record on April 10, 2026.</p>")
        self.assertEqual(parsed(farther, "2026-03-02"), ([(0.5, "2026-04-10", "2026-05-01")], []))
        # Interest on notes is not a dividend and leaves no trace.
        notes = ("<p>Interest on the Fixed Rate Notes will be payable semi-annually in arrears on May 3 and November 3 "
                 "of each year, commencing on May 3, 2027, to holders of record on the preceding April 18 and October "
                 "18, as the case may be.</p>")
        self.assertEqual(parsed(notes, "2026-11-03"), ([], []))
        installments = ("<p>The Board has declared a cash dividend of $1.50 per share, payable in two installments of "
                        "$0.75 per share, payable on January 15, 2026 (record date December 15, 2025) and July 22, "
                        "2026 (record date June 30, 2026).</p>")
        self.assertEqual(parsed(installments, "2025-12-03"), ([], ["several_dates"]))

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
        result = rules.match_events(index, self.DECLARED, "2026-01-01", "2026-06-30")
        self.assertTrue(result["complete"])
        self.assertEqual([(e["ex_date"], e["pay_date"], e["declarations"]) for e in result["events"]],
                         [("2026-02-13", "2026-03-02", 2), ("2026-05-08", "2026-06-01", 1)])
        # Outside the window nothing is required; at its edge the start is excluded.
        self.assertTrue(rules.match_events(index, [], "2026-05-08", "2026-05-08")["complete"])
        self.assertFalse(rules.match_events(index, [], "2026-05-07", "2026-05-08")["complete"])

    def test_missing_conflicting_and_unindexed_dividends_block(self):
        index = [{"ex_date": "2026-02-13", "amount_per_share": 0.52}]
        missing = rules.match_events(index + [{"ex_date": "2026-03-20", "amount_per_share": 0.50}],
                                   self.DECLARED[:2], "2026-01-01", "2026-03-31")
        self.assertEqual(missing["unmatched"], [{"ex_date": "2026-03-20", "amount_per_share": 0.50}])
        conflict = self.DECLARED[:2] + [{"amount_per_share": 0.52, "record_date": "2026-02-13",
                                         "pay_date": "2026-03-09"}]
        self.assertEqual(len(rules.match_events(index, conflict, "2026-01-01", "2026-03-31")["conflicts"]), 1)
        unindexed = rules.match_events(index, self.DECLARED, "2026-01-01", "2026-05-06")
        # The May declaration's record date is within four days of the window end.
        self.assertEqual(unindexed["unindexed"], [["2026-05-08", "2026-06-01", 0.52]])
        self.assertFalse(unindexed["complete"])
        late = [{"amount_per_share": 0.52, "record_date": "2026-02-18", "pay_date": "2026-03-02"}]
        self.assertEqual(len(rules.match_events(index, late, "2026-01-01", "2026-03-31")["unmatched"]), 1)

    def test_declarations_at_the_window_edges_are_not_false_alarms(self):
        # Ex-date on the cut, record date after it (holiday): paired outside the window.
        index = [{"ex_date": "2026-12-31", "amount_per_share": 0.25}]
        declared = [{"amount_per_share": 0.25, "record_date": "2027-01-01", "pay_date": "2027-01-15"}]
        self.assertTrue(rules.match_events(index, declared, "2026-12-31", "2027-02-12")["complete"])
        # A record date the index has not reached yet cannot be judged unindexed.
        future = [{"amount_per_share": 0.25, "record_date": "2027-02-15", "pay_date": "2027-03-01"}]
        self.assertTrue(rules.match_events([], future, "2026-12-31", "2027-02-12",
                                         coverage_end="2027-02-12")["complete"])
        self.assertFalse(rules.match_events([], future, "2026-12-31", "2027-02-12",
                                          coverage_end="2027-02-19")["complete"])

    def test_amounts_rounded_to_three_decimals_by_the_index_still_pair(self):
        declared = [{"amount_per_share": 0.1425, "record_date": "2026-09-17", "pay_date": "2026-10-16"},
                    {"amount_per_share": 1.0885, "record_date": "2026-10-23", "pay_date": "2026-11-16"}]
        index = [{"ex_date": "2026-09-17", "amount_per_share": 0.143},
                 {"ex_date": "2026-10-23", "amount_per_share": 1.089}]
        self.assertTrue(rules.match_events(index, declared, "2026-09-01", "2026-10-31")["complete"])
        apart = [{"ex_date": "2026-09-17", "amount_per_share": 0.1431}]
        self.assertFalse(rules.match_events(apart, declared[:1], "2026-09-01", "2026-09-30")["complete"])

    def test_split_restated_index_amounts_pair_with_declared_amounts(self):
        index = [{"ex_date": "2024-03-05", "amount_per_share": 0.004}]
        declared = [{"amount_per_share": 0.04, "record_date": "2024-03-06", "pay_date": "2024-03-27"}]
        splits = [{"date": "2024-06-10", "ratio": 10.0}]
        self.assertTrue(rules.match_events(index, declared, "2024-01-01", "2024-03-31", splits)["complete"])
        self.assertFalse(rules.match_events(index, declared, "2024-01-01", "2024-03-31")["complete"])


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

    def test_a_research_probe_next_to_the_refresh_stays_below_ten_requests_per_second(self):
        # The probes queue behind each other (see ci_workflow_policy), so at most one
        # probe and the refresh's collector read EDGAR at the same time.
        self.assertLess(1 / sec.REQUEST_INTERVAL + 1 / sec.RESEARCH_INTERVAL, 10)
        clock = Clock()
        url = "https://data.sec.gov/submissions/CIK0000000001.json"
        web = FakeWeb({url: gzip.compress(b"{}")})
        edgar = sec.Edgar("contact@example.org", interval=sec.RESEARCH_INTERVAL, opener=web, clock=clock,
                          sleep=clock.sleep, max_bytes=100)
        edgar.get(url)
        edgar.get(url)
        self.assertEqual(clock.pauses, [sec.RESEARCH_INTERVAL])
        web.pages[url] = gzip.compress(bytes(range(256)))
        with self.assertRaisesRegex(ValueError, "size limit"):
            edgar.get(url)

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


CIK = 1166691
SUBMISSIONS_URL = f"https://data.sec.gov/submissions/CIK{CIK:010d}.json"
RELEASES = {
    "0001166691-26-000030": ("2026-07-31", "<p>The Board declared a quarterly dividend of $0.33 per share, payable on "
                             "October 22, 2026 to shareholders of record as of the close of business on October 7, "
                             "2026.</p>"),
    "0001166691-26-000050": ("2026-10-30", "<p>The Board declared a quarterly dividend of $0.33 per share, payable on "
                             "January 27, 2027 to shareholders of record as of the close of business on January 13, "
                             "2027.</p>"),
}


def edgar_pages(accessions):
    recent = {"form": [], "filingDate": [], "accessionNumber": [], "items": [], "acceptanceDateTime": [],
              "primaryDocument": []}
    pages = {}
    for accession in sorted(accessions, reverse=True):
        filed, text = RELEASES[accession]
        for key, value in (("form", "8-K"), ("filingDate", filed), ("accessionNumber", accession),
                           ("items", "8.01,9.01"), ("acceptanceDateTime", filed + "T16:00:00.000Z"),
                           ("primaryDocument", "r.htm")):
            recent[key].append(value)
        folder = f"https://www.sec.gov/Archives/edgar/data/{CIK}/{accession.replace('-', '')}/"
        pages[folder + accession + "-index.htm"] = (
            '<table><tr><td>1</td><td>8-K</td><td><a href="/Archives/x/r.htm">r.htm</a></td><td>8-K</td>'
            '<td>1</td></tr><tr><td>2</td><td>PR</td><td><a href="/Archives/x/ex.htm">ex.htm</a></td>'
            '<td>EX-99.1</td><td>1</td></tr></table>').encode()
        pages[folder + "r.htm"] = b"<p>Item 8.01 Other Events. See Exhibit 99.1.</p>"
        pages[folder + "ex.htm"] = text.encode()
    pages[SUBMISSIONS_URL] = {"filings": {"recent": recent, "files": []}}
    return pages


def registered(root, day="2026-12-13"):
    path = root / sec.AMENDMENT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"rules_registry": [{"version": rules.VERSION, "path": "scripts/sec_dividend_rules.py",
                                                    "sha256": sec.rules_sha256(), "registered_day_utc": day}]}))


class CollectorTests(unittest.TestCase):
    ASSETS = {"CMCSA": {"type": "stock", "cik": CIK}, "SPY": {"type": "etf"}}

    def run_collect(self, root, web, observed_at):
        clock = Clock()
        edgar = sec.Edgar("contact@example.org", opener=web, clock=clock, sleep=clock.sleep)
        return sec.collect(edgar, self.ASSETS, observed_at, root, symbols=["CMCSA"])

    def test_each_filing_is_read_once_and_new_filings_extend_the_history(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            registered(root)
            web = FakeWeb(edgar_pages(["0001166691-26-000030"]))
            first = self.run_collect(root, web, "2026-12-14T23:50:00+00:00")
            self.assertEqual((first["symbols"], first["errors"], len(first["histories_written"])), (1, {}, 1))
            history = json.loads((root / first["histories_written"][0]).read_text())
            self.assertEqual([(d["record_date"], d["pay_date"], d["amount_per_share"]) for d in history["declarations"]],
                             [("2026-10-07", "2026-10-22", 0.33)])
            self.assertFalse(history["engine_input"])
            # Same filings next day: only the submission list is read, the history is reused.
            web = FakeWeb(edgar_pages(["0001166691-26-000030"]))
            second = self.run_collect(root, web, "2026-12-15T23:50:00+00:00")
            self.assertEqual(second["histories_written"], [])
            self.assertEqual([c[0] for c in web.calls], [SUBMISSIONS_URL])
            self.assertIsNotNone(second["receipt"])
            # A new release adds a history that keeps the earlier declarations.
            web = FakeWeb(edgar_pages(["0001166691-26-000030", "0001166691-26-000050"]))
            third = self.run_collect(root, web, "2026-12-16T23:50:00+00:00")
            latest = json.loads((root / third["histories_written"][0]).read_text())
            self.assertEqual([d["record_date"] for d in latest["declarations"]], ["2026-10-07", "2027-01-13"])
            self.assertEqual(len(web.calls), 4)  # submissions, index and two documents of the new filing
            self.assertEqual(sec.verify(root), {"histories": 2, "receipts": 3})

    def test_unreadable_filings_leave_the_stock_out_of_the_receipt(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            registered(root)
            pages = edgar_pages(["0001166691-26-000030"])
            folder = f"https://www.sec.gov/Archives/edgar/data/{CIK}/000116669126000030/"
            pages[folder + "ex.htm"] = urllib.error.HTTPError(folder, 404, "gone", None, None)
            result = self.run_collect(root, FakeWeb(pages), "2026-12-14T23:50:00+00:00")
            self.assertEqual((result["symbols"], result["histories_written"]), (0, []))
            self.assertIn("CMCSA", result["errors"])
            receipt = json.loads((root / result["receipt"]).read_text())
            self.assertEqual(receipt["symbols"], {})

    def test_verify_rejects_edits_unregistered_rules_and_dangling_receipts(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            registered(root)
            result = self.run_collect(root, FakeWeb(edgar_pages(["0001166691-26-000030"])),
                                      "2026-12-14T23:50:00+00:00")
            path = root / result["histories_written"][0]
            original = path.read_text()
            path.write_text(original.replace('"amount_per_share": 0.33', '"amount_per_share": 0.34'))
            with self.assertRaises(ValueError):
                sec.verify(root)
            path.write_text(original)
            (root / sec.AMENDMENT).write_text(json.dumps({"rules_registry": []}))
            with self.assertRaises(ValueError):
                sec.verify(root)
            registered(root)
            path.unlink()
            with self.assertRaises(ValueError):
                sec.verify(root)

    def test_probe_report_names_the_rules_and_snapshot_it_measured(self):
        import hashlib
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            snapshot = Path(tmp) / "snapshot.json"
            index = {"records": [{"ex_date": "2026-10-07", "amount_per_share": 0.33},
                                 {"ex_date": "2027-01-13", "amount_per_share": 0.33}], "coverage_end": "2027-01-20"}
            snapshot.write_text(json.dumps({"generated_at": "2026-12-13T07:04:41+00:00", "assets": [
                {"symbol": "CMCSA", "type": "stock", "cik": CIK, "splits": [], "distribution_index": index},
                {"symbol": "SPY", "type": "etf"}]}))
            clock = Clock()
            edgar = sec.Edgar("contact@example.org", opener=FakeWeb(edgar_pages(["0001166691-26-000030"])),
                              clock=clock, sleep=clock.sleep)
            report = sec.probe(edgar, snapshot, ["CMCSA", "SPY"], "2026-07-01", "2026-09-30", "2027-01-15")
            self.assertEqual(report["snapshot_sha256"], hashlib.sha256(snapshot.read_bytes()).hexdigest())
        self.assertEqual((report["rules_version"], report["rules_sha256"]), (rules.VERSION, sec.rules_sha256()))
        self.assertEqual(report["snapshot_collected_at"], "2026-12-13T07:04:41+00:00")
        row = report["symbols"]["CMCSA"]
        # The January dividend has no filing yet: one paired, one unmatched, nothing invented.
        self.assertEqual((row["indexed_dividends"], row["paired"], row["complete"]), (2, 1, False))
        self.assertEqual(row["unmatched"], [{"ex_date": "2027-01-13", "amount_per_share": 0.33}])
        self.assertEqual([d["record_date"] for d in row["declaration_samples"]], ["2026-10-07"])
        self.assertEqual(report["summary"]["errors"], ["SPY"])
        self.assertEqual((report["summary"]["payers_without_declaration_text"], report["summary"]["skipped_reasons"]),
                         (0, {}))

    def test_targets_are_held_stocks_of_captures_and_recent_proposals(self):
        import tempfile
        from datetime import date
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data/forecasts").mkdir(parents=True)
            for day, symbols in (("2026-10-01", ["AAPL"]), ("2026-12-01", ["CMCSA", "SPY", "CASH"])):
                (root / f"data/forecasts/{day}.json").write_text(json.dumps(
                    {"positions": [{"symbol": s, "weight": 0.1} for s in symbols]}))
            capture = root / sec.CAPTURES / "2026-12-31.json.gz"
            capture.parent.mkdir(parents=True)
            capture.write_bytes(gzip.compress(json.dumps({"proposal_json": json.dumps(
                {"positions": [{"symbol": "MSFT"}, {"symbol": "CASH"}]})}).encode()))
            assets = {"AAPL": {"type": "stock", "cik": 1}, "CMCSA": {"type": "stock", "cik": CIK},
                      "MSFT": {"type": "stock", "cik": 2}, "SPY": {"type": "etf"}}
            self.assertEqual(sec.target_stocks(root, assets, date(2026, 12, 14)), ["CMCSA", "MSFT"])


class StageTwoTests(unittest.TestCase):
    """Collector output, an archived snapshot and stamps, read by the v3 auditor."""

    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        registered(self.root)
        clock = Clock()
        web = FakeWeb(edgar_pages(["0001166691-26-000030", "0001166691-26-000050"]))
        edgar = sec.Edgar("contact@example.org", opener=web, clock=clock, sleep=clock.sleep)
        self.collected = sec.collect(edgar, CollectorTests.ASSETS, "2027-02-13T23:50:00+00:00", self.root,
                                     symbols=["CMCSA"])
        spy = self.root / "data/distributions/histories/SPY/x.json"
        spy.parent.mkdir(parents=True)
        spy.write_text(json.dumps({"observed_at": "2027-02-13T23:00:00+00:00"}))
        self.admission = {"cut": "2026-12-31", "held_symbols": ["CMCSA"],
                          "held_assets": {"CMCSA": {"type": "stock", "cik": CIK}, "SPY": {"type": "etf", "cik": None}}}

    def tearDown(self):
        self.tmp.cleanup()

    def snapshot(self, records, coverage_end="2027-02-16", observed="2027-02-17T00:15:00+00:00",
                 name="2027-02-17T002000000000Z"):
        path = self.root / f"data/snapshots/{name[:7]}/{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        index = {"observed_at": observed, "coverage_start": "2021-12-01", "coverage_end": coverage_end,
                 "complete_ex_date_index": True, "records": records}
        path.write_text(json.dumps({"collected_at": observed, "assets": [
            {"symbol": "CMCSA", "type": "stock", "cik": CIK, "splits": [], "distribution_index": index}]}))

    def ready(self, stamp="2027-02-17T01:00:00+00:00"):
        from datetime import date, datetime
        from scripts import v3_admission as va
        files = {p.relative_to(self.root).as_posix(): sec.sha(p.read_bytes()) for p in self.root.rglob("*.json")}
        stamps = [(datetime.fromisoformat(stamp), files)]
        return va.cashflows_ready(self.root, self.admission, stamps, today=date(2027, 2, 18))

    def test_declarations_paired_with_every_indexed_dividend_admit_the_stock(self):
        self.snapshot([{"ex_date": "2026-10-07", "amount_per_share": 0.33},
                       {"ex_date": "2027-01-13", "amount_per_share": 0.33}])
        result = self.ready()
        self.assertTrue(result["ready"], result)
        pairing = result["stock_pairing"]["CMCSA"]
        self.assertEqual([(e["ex_date"], e["pay_date"]) for e in pairing["events"]], [("2027-01-13", "2027-01-27")])
        # The history and its receipt were observed together; the history is named.
        self.assertEqual(result["evidence"]["CMCSA"]["declarations"], self.collected["histories_written"][0])

    def test_only_rules_registered_before_the_cut_decide_it(self):
        self.snapshot([{"ex_date": "2027-01-13", "amount_per_share": 0.33}])
        registered(self.root, day="2026-12-31")
        self.assertIn("registered before the cut", self.ready()["stock_pairing"]["CMCSA"]["reason"])
        registered(self.root, day="2026-12-30")
        self.assertTrue(self.ready()["ready"])

    def test_disagreement_short_index_or_early_observation_blocks_the_stock(self):
        self.snapshot([{"ex_date": "2027-01-13", "amount_per_share": 0.33},
                       {"ex_date": "2027-02-10", "amount_per_share": 0.33}])
        result = self.ready()
        self.assertEqual(result["missing_distribution_sources"], ["CMCSA"])
        self.assertEqual(result["stock_pairing"]["CMCSA"]["unmatched"],
                         [{"ex_date": "2027-02-10", "amount_per_share": 0.33}])
        for path in (self.root / "data/snapshots").rglob("*.json"):
            path.unlink()
        self.snapshot([{"ex_date": "2027-01-13", "amount_per_share": 0.33}], coverage_end="2027-02-15")
        self.assertIn("ex-date index", self.ready()["stock_pairing"]["CMCSA"]["reason"])
        # A snapshot stamped before the time it claims is not evidence.
        self.snapshot([{"ex_date": "2027-01-13", "amount_per_share": 0.33}], name="2027-02-18T002000000000Z",
                      observed="2027-02-18T00:15:00+00:00")
        self.assertFalse(self.ready()["ready"])
        for path in (self.root / sec.RECEIPTS).glob("*.json"):
            path.unlink()
        for path in (self.root / sec.DECLARATIONS).rglob("*.json"):
            data = json.loads(path.read_text())
            data["observed_at"] = "2027-02-12T23:50:00+00:00"  # before the end of the margin
            path.write_text(json.dumps(data))
        self.assertIn("SEC declaration", self.ready("2027-02-19T01:00:00+00:00")["stock_pairing"]["CMCSA"]["reason"])


class IsolationTests(unittest.TestCase):
    def test_declarations_never_reach_the_engine_or_its_market_file(self):
        for name in ("scripts/refresh_data.py", "scripts/distributions.py", "scripts/seal_forecast.mjs"):
            self.assertNotIn("sec_dividend_declarations", (ROOT / name).read_text(encoding="utf-8"), name)
        for path in (ROOT / "dist/assets").rglob("*.mjs"):
            self.assertNotIn("dividend-declaration", path.read_text(encoding="utf-8"), path.name)


if __name__ == "__main__":
    unittest.main()
