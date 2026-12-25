"""Issuer product-page distribution histories on synthetic pages; no network."""
import html
import json
import tempfile
import unittest
import urllib.error
from datetime import date, datetime, timezone
from pathlib import Path

from scripts import issuer_page_distributions as ipd
from scripts import ssga_distributions as ssga

QUAL = "256101/ishares-msci-usa-quality-factor-etf"
COLUMNS = list(ipd.ISHARES_COLUMNS)


def ishares_page(rows, ticker="QUAL", product="256101", currency="USD", tables=1, labels=None):
    """An iShares page: identity and distribution table as page components."""
    labels = {**ipd.ISHARES_COLUMNS, **(labels or {})}
    table = [{"name": key, "label": labels[key], "value": [r[i] for r in rows]} for i, key in enumerate(COLUMNS)]
    parts = [{"ticker": ticker, "currencyCode": currency, "productId": product}]
    parts += [{"distributionTableData": table}] * tables
    tags = "".join(f'<walrus-render-on-client componentprops="{html.escape(json.dumps(p))}">'
                   "</walrus-render-on-client>" for p in parts)
    return f"<html><body>{tags}</body></html>"


def trust_page(ticker="IAU", product="239561"):
    """A trust page as iShares publishes it: the distribution table with no rows."""
    parts = [{"ticker": ticker, "currencyCode": "USD", "productId": product}, {"distributionTableData": []}]
    tags = "".join(f'<walrus-render-on-client componentprops="{html.escape(json.dumps(p))}">'
                   "</walrus-render-on-client>" for p in parts)
    return f"<html><body>{tags}</body></html>"


def vanguard_page(rows, ticker="VNQ", cusip="922908553", etf=True):
    data = {"overview": {"cusip": cusip}, "dashboard": {"ticker": ticker}, "fundFlags": {"isEtf": etf},
            "distributions": {"incomeCapitalGains": rows, "distributionSchedule": "Quarterly"}}
    return f"<div data-vgn-funds-profile='{html.escape(json.dumps(data))}'></div>"


def vanguard_row(ex, record, pay, share, kind="Dividend"):
    return {"reInvestPrice": "$95.44", "recordDate": record, "reInvestDate": ex, "share": share,
            "payableDate": pay, "type": kind}


def kraneshares_page(years, ticker="KWEB", cusip="500767306", header=ipd.KRANESHARES_HEADER):
    cells = lambda row: "<tr>" + "".join(f"<td> {c} </td>" for c in row) + "</tr>"
    body = cells(["Ticker", ticker]) + cells(["CUSIP", cusip])
    tables = "".join(f"<table><tr><td><strong>{year} Distributions</strong></td></tr></table>"
                     f"<table><thead>{cells([f'<strong>{h}</strong>' for h in header])}</thead>"
                     f"<tbody>{''.join(cells(r) for r in rows)}</tbody></table>" for year, rows in years)
    return f"<html><table>{body}</table>{tables}</html>"


class Fetcher:
    """Serves pages by URL and records every request."""

    def __init__(self, pages, robots=None, refuse=()):
        self.pages, self.robots, self.refuse, self.calls = pages, robots, set(refuse), []

    def __call__(self, url):
        self.calls.append(url)
        if url in self.refuse:
            raise urllib.error.HTTPError(url, 403, "Forbidden", {}, None)
        if url.endswith("/robots.txt"):
            if self.robots is None:
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
            return self.robots.encode(), {}
        return self.pages[url].encode(), {"last-modified": "Thu, 24 Dec 2026 20:00:00 GMT"}


ROWS = [[20261215, 20261215, 20261218, "0.612", "0.612", "0.0", "0.0", "0.0"],
        [20041228, 20041223, 20041230, "0.803085", None, "0.0", "0.0", "0.0"],
        [20231102, 20231101, 20231107, "0.252266", "9.61E-4", "0.0", "0.0", "0.0"]]


class ReaderTests(unittest.TestCase):
    def test_ishares_rows_are_kept_as_published_with_their_parts(self):
        records, _ = ipd.ishares_records(ishares_page(ROWS), "QUAL", QUAL)
        self.assertEqual([r["ex_date"] for r in records], ["2004-12-23", "2023-11-01", "2026-12-15"])
        old, muni, last = records
        self.assertEqual((old["record_date"], old["pay_date"], old["amount_per_share"]),
                         ("2004-12-28", "2004-12-30", 0.803085))
        self.assertIsNone(old["dividend_per_share"])  # left empty by the issuer, not filled
        self.assertNotIn("flags", old)  # parts incomplete: no sum to compare
        self.assertEqual(muni["dividend_per_share"], 0.000961)
        self.assertEqual(muni["flags"], ["total_differs_from_parts"])  # flagged, never corrected
        self.assertEqual(muni["amount_per_share"], 0.252266)
        self.assertEqual((last["amount_per_share"], last["currency"]), (0.612, "USD"))

    def test_ishares_refuses_another_fund_currency_or_layout(self):
        for page in (ishares_page(ROWS, product="239600"), ishares_page(ROWS, ticker="ACWI"),
                     ishares_page(ROWS, currency="EUR"), ishares_page(ROWS, tables=2),
                     ishares_page(ROWS, tables=0), ishares_page(ROWS, labels={"exDate": "Ex Date"}),
                     ishares_page([[20261215, 20261215, 20261218, "-0.1", "0", "0", "0", "0"]]),
                     ishares_page([[20261215, None, 20261218, "0.1", "0.1", "0", "0", "0"]]),  # no ex-date
                     ishares_page([])):
            with self.assertRaises(ValueError):
                ipd.ishares_records(page, "QUAL", QUAL)

    def test_an_empty_table_is_an_empty_history_only_for_the_registered_trusts(self):
        empty = trust_page()
        self.assertEqual(ipd.ishares_records(empty, "IAU", ipd.ISHARES_TRUSTS["IAU"]), ([], []))
        for page in (trust_page("QUAL", "256101"), ishares_page([])):  # a fund that distributes
            with self.assertRaisesRegex(ValueError, "column changed|no distribution rows"):
                ipd.ishares_records(page, "QUAL", QUAL)
        with self.assertRaisesRegex(ValueError, "identity"):  # the trust's identity is still checked
            ipd.ishares_records(empty, "SLV", ipd.ISHARES_TRUSTS["SLV"])
        rows = ipd.ishares_records(ishares_page(ROWS, ticker="IAU", product="239561"), "IAU", ipd.ISHARES_TRUSTS["IAU"])
        self.assertEqual(len(rows[0]), 3)  # a row, if one ever appears, is read like any other

    def test_vanguard_joins_the_types_of_one_distribution_and_takes_the_ex_dividend_field(self):
        page = vanguard_page([vanguard_row("12/21/2026", "12/21/2026", "12/23/2026", "$0.7949000000"),
                              vanguard_row("12/22/2025", "12/22/2025", "12/24/2025", "$0.6040570000"),
                              vanguard_row("12/22/2025", "12/22/2025", "12/24/2025", "$0.1964430000", "ROC"),
                              # reInvestDate is what the page shows as "Ex-dividend date" for an ETF
                              vanguard_row("03/23/2026", "03/24/2026", "03/26/2026", "$0.9457")])
        records, _ = ipd.vanguard_records(page, "VNQ", "922908553")
        self.assertEqual([r["ex_date"] for r in records], ["2025-12-22", "2026-03-23", "2026-12-21"])
        joined = records[0]
        self.assertEqual(joined["parts_by_type"], {"Dividend": 0.604057, "ROC": 0.196443})
        self.assertEqual(joined["amount_per_share"], 0.8005)
        self.assertEqual((records[1]["record_date"], records[1]["pay_date"]), ("2026-03-24", "2026-03-26"))
        self.assertTrue(all("flags" not in r for r in records))

    def test_vanguard_refuses_another_security_or_a_mutual_fund(self):
        rows = [vanguard_row("12/21/2026", "12/21/2026", "12/23/2026", "$0.79")]
        for page in (vanguard_page(rows, cusip="922908769"), vanguard_page(rows, ticker="VTI"),
                     vanguard_page(rows, etf=False), "<div>challenge</div>", vanguard_page([]),
                     vanguard_page([vanguard_row("", "12/21/2026", "12/23/2026", "$0.79")]),
                     vanguard_page([vanguard_row("12/21/2026", "12/21/2026", "12/23/2026", "n/a")])):
            with self.assertRaises(ValueError):
                ipd.vanguard_records(page, "VNQ", "922908553")

    def test_kraneshares_reads_every_yearly_table_and_flags_swapped_dates(self):
        page = kraneshares_page([("2026", [["12/22/2026", "12/22/2026", "12/23/2026", "0.011176"]]),
                                 ("2013", [["12/30/2013", "12/26/2013", "12/31/2013", "0.104704"]])])
        records, _ = ipd.kraneshares_records(page, "KWEB", "500767306")
        self.assertEqual([(r["ex_date"], r["amount_per_share"]) for r in records],
                         [("2013-12-30", 0.104704), ("2026-12-22", 0.011176)])
        self.assertEqual(records[0]["flags"], ["dates_out_of_order"])
        self.assertEqual(records[0]["record_date"], "2013-12-26")  # kept as published
        for bad in (kraneshares_page([("2026", [["12/22/2026", "12/22/2026", "12/23/2026", "0.01"]])],
                                     cusip="500767405"),
                    kraneshares_page([("2026", [["12/22/2026", "12/22/2026", "12/23/2026", "0.01"]])],
                                     header=["Ex-Date", "Record Date", "Pay Date", "Amount"])):
            with self.assertRaises(ValueError):
                ipd.kraneshares_records(bad, "KWEB", "500767306")


def vanguard_source(pages):
    return {s: (ipd.VANGUARD + s.lower(), c) for s, c in pages}


class CollectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.funds = vanguard_source([("VNQ", "922908553"), ("VTI", "922908769")])
        self.pages = {
            ipd.VANGUARD + "vnq": vanguard_page([vanguard_row("12/21/2026", "12/21/2026", "12/23/2026", "$0.79")]),
            ipd.VANGUARD + "vti": vanguard_page([vanguard_row("12/22/2026", "12/22/2026", "12/24/2026", "$1.12")],
                                                ticker="VTI", cusip="922908769")}
        self.pauses = []

    def tearDown(self):
        self.tmp.cleanup()

    def run_once(self, when, fetch=None, **kwargs):
        fetch = fetch or Fetcher(self.pages)
        return ipd.collect("vanguard", fetch, when, self.root, self.funds, pause=self.pauses.append, **kwargs), fetch

    def test_histories_and_one_receipt_per_observation_day(self):
        first, fetch = self.run_once("2026-12-25T02:05:00+00:00")
        self.assertEqual((first["funds"], first["errors"]), (2, {}))
        self.assertEqual(len(first["histories_written"]), 2)
        self.assertEqual(self.pauses, [ipd.PAUSE_SECONDS])  # two seconds between the two pages
        self.assertEqual(fetch.calls[0], "https://investor.vanguard.com/robots.txt")
        history = json.loads((self.root / first["histories_written"][0]).read_text(encoding="utf-8"))
        self.assertEqual((history["publisher"], history["engine_input"], history["records_sha256"]),
                         ("Vanguard", False, Path(first["histories_written"][0]).stem))
        self.assertIn(history["cusip"], ("922908553", "922908769"))
        self.assertFalse(ipd.due(self.root, "vanguard", "2026-12-25T23:00:00+00:00"))
        self.assertTrue(ipd.due(self.root, "vanguard", "2026-12-26T00:10:00+00:00"))
        again, _ = self.run_once("2026-12-25T23:00:00+00:00")  # forced: same bytes, same day
        self.assertEqual((again["histories_written"], again["receipt"]), ([], None))
        # Next day a new row appears: unchanged rows keep their first observation.
        self.pages[ipd.VANGUARD + "vnq"] = vanguard_page(
            [vanguard_row("12/21/2026", "12/21/2026", "12/23/2026", "$0.79"),
             vanguard_row("03/24/2027", "03/24/2027", "03/26/2027", "$0.81")])
        later, _ = self.run_once("2027-03-25T02:00:00+00:00")
        self.assertEqual(len(later["histories_written"]), 1)
        records = json.loads((self.root / later["histories_written"][0]).read_text(encoding="utf-8"))["records"]
        self.assertEqual([r["observed_at"] for r in records],
                         ["2026-12-25T02:05:00+00:00", "2027-03-25T02:00:00+00:00"])
        self.assertEqual(ipd.verify(self.root), {"histories": 3, "receipts": 2})

    def test_a_refusal_is_recorded_once_and_never_retried(self):
        fetch = Fetcher(self.pages, refuse={ipd.VANGUARD + "vnq"})
        result, _ = self.run_once("2026-12-25T02:05:00+00:00", fetch)
        self.assertEqual(result["errors"], {"VNQ": "HTTP 403"})
        self.assertEqual(fetch.calls.count(ipd.VANGUARD + "vnq"), 1)
        self.assertEqual(result["funds"], 1)  # the other fund is still read

    def test_robots_txt_that_disallows_the_pages_stops_every_request(self):
        fetch = Fetcher(self.pages, robots="User-agent: *\nDisallow: /investment-products/\n")
        result, _ = self.run_once("2026-12-25T02:05:00+00:00", fetch)
        self.assertEqual(set(result["errors"].values()), {"robots.txt does not allow this page"})
        self.assertEqual(fetch.calls, ["https://investor.vanguard.com/robots.txt"])
        self.assertIsNone(result["receipt"])
        # An unreadable robots.txt (not a 404) also refuses.
        broken = Fetcher(self.pages, refuse={"https://investor.vanguard.com/robots.txt"})
        result, _ = self.run_once("2026-12-25T02:06:00+00:00", broken)
        self.assertEqual(len(result["errors"]), 2)

    def test_no_page_is_requested_after_the_deadline(self):
        ticks = iter([0, 500])  # first fund, second fund
        fetch = Fetcher(self.pages)
        result, _ = self.run_once("2026-12-25T02:05:00+00:00", fetch, clock=lambda: next(ticks), deadline=100)
        self.assertEqual(result["errors"], {"VTI": "not read: time budget spent"})
        self.assertNotIn(ipd.VANGUARD + "vti", fetch.calls)
        self.assertEqual(result["funds"], 1)

    def test_verify_rejects_edited_histories_and_dangling_receipts(self):
        first, _ = self.run_once("2026-12-25T02:05:00+00:00")
        path = self.root / first["histories_written"][0]
        original = path.read_text(encoding="utf-8")
        path.write_text(original.replace('"amount_per_share": 0.79', '"amount_per_share": 0.8'), encoding="utf-8")
        with self.assertRaises(ValueError):
            ipd.verify(self.root)
        history = json.loads(original)
        receipts = {r: r.read_bytes() for r in (self.root / ipd.RECEIPTS).rglob("*.json")}
        for receipt in receipts:
            receipt.unlink()  # without a receipt pointing at it, only the identity check can see it
        other = original.replace(f'"cusip": "{history["cusip"]}"', '"cusip": "922908000"')
        path.write_text(other, encoding="utf-8")  # same records under another security
        with self.assertRaises(ValueError):
            ipd.verify(self.root)
        for receipt, raw in receipts.items():
            receipt.write_bytes(raw)
        path.write_text(original, encoding="utf-8")
        ipd.verify(self.root)
        path.unlink()
        with self.assertRaises(ValueError):
            ipd.verify(self.root)

    def test_receipts_written_here_satisfy_the_v3_stage_two_audit_and_the_settlement_records(self):
        from scripts import v3_admission as va
        from scripts import v3_cashflow_evidence as ce
        self.pages[ipd.VANGUARD + "vnq"] = vanguard_page(
            [vanguard_row("12/21/2026", "12/21/2026", "12/23/2026", "$0.79"),
             vanguard_row("01/14/2027", "01/14/2027", "01/16/2027", "$0.60"),
             vanguard_row("01/14/2027", "01/14/2027", "01/16/2027", "$0.20", "ROC")])
        self.run_once("2026-12-25T02:05:00+00:00")  # before the 31-dec cut
        late, _ = self.run_once("2027-02-14T02:00:00+00:00")  # after the horizon and its margin
        self.assertEqual(late["histories_written"], [])  # nothing changed, only a receipt
        stamps = [(datetime(2027, 2, 14, 3, 0, tzinfo=timezone.utc),
                   {p.relative_to(self.root).as_posix(): ssga.sha(p.read_bytes()) for p in self.root.rglob("*.json")})]
        admission = {"cut": "2026-12-31", "held_symbols": ["VNQ"]}
        result = va.cashflows_ready(self.root, admission, stamps, today=date(2027, 2, 16))
        self.assertEqual(result["evidence"]["VNQ"], late["receipt"])
        self.assertEqual(result["missing_distribution_sources"], ["SPY"])  # SPY comes from State Street
        events, paths = ce.etf_events(self.root, "VNQ", late["receipt"], "2026-12-31", "2027-02-13")
        self.assertEqual(events, [{"kind": "dividend", "ex_date": "2027-01-14", "pay_date": "2027-01-16",
                                   "amount_per_share": 0.8}])
        self.assertEqual(paths[1], late["receipt"])

    def test_a_trust_with_an_empty_table_is_held_with_no_cash_flows(self):
        from scripts import v3_admission as va
        from scripts import v3_cashflow_evidence as ce
        url = ipd.ISHARES + ipd.ISHARES_TRUSTS["IAU"]
        funds, fetch = {"IAU": (url, ipd.ISHARES_TRUSTS["IAU"])}, Fetcher({url: trust_page()})
        early = ipd.collect("ishares", fetch, "2026-12-25T02:05:00+00:00", self.root, funds, pause=self.pauses.append)
        late = ipd.collect("ishares", fetch, "2027-02-14T02:00:00+00:00", self.root, funds, pause=self.pauses.append)
        self.assertEqual(len(early["histories_written"]), 1)
        self.assertEqual(late["histories_written"], [])  # the same empty history, named again by a new receipt
        history = json.loads((self.root / early["histories_written"][0]).read_text(encoding="utf-8"))
        self.assertEqual((history["records"], history["product"]), ([], ipd.ISHARES_TRUSTS["IAU"]))
        self.assertEqual(ipd.verify(self.root), {"histories": 1, "receipts": 2})
        stamps = [(datetime(2027, 2, 14, 3, 0, tzinfo=timezone.utc),
                   {p.relative_to(self.root).as_posix(): ssga.sha(p.read_bytes()) for p in self.root.rglob("*.json")})]
        result = va.cashflows_ready(self.root, {"cut": "2026-12-31", "held_symbols": ["IAU"]}, stamps,
                                    today=date(2027, 2, 16))
        self.assertEqual(result["evidence"]["IAU"], late["receipt"])
        self.assertEqual(result["missing_distribution_sources"], ["SPY"])
        self.assertEqual(ce.etf_events(self.root, "IAU", late["receipt"], "2026-12-31", "2027-02-13")[0], [])


class RegistrationTests(unittest.TestCase):
    def test_registered_funds_and_their_sources(self):
        self.assertEqual({k: len(v["funds"]) for k, v in ipd.SOURCES.items()},
                         {"vanguard": 23, "kraneshares": 1, "ishares": 34})
        self.assertTrue(all(len(c) == 9 for c in ipd.VANGUARD_FUNDS.values()))
        self.assertTrue(all(p.split("/")[0].isdigit() for p in ipd.ISHARES_FUNDS.values()))
        from scripts.distributions import DISTRIBUTION_URLS
        registry = ipd.registered()
        self.assertFalse(set(registry) & set(DISTRIBUTION_URLS))  # engine sources stay as they are
        self.assertFalse(set(registry) & set(ssga.FUNDS))
        self.assertNotIn("GLD", registry)  # no issuer list of distributions to read
        self.assertEqual(registry["IAU"], registry["SLV"], "ishares-product-page")
        from scripts import v3_admission as va
        sources = va.distribution_sources()
        self.assertEqual((sources["VTI"], sources["KWEB"], sources["QUAL"], sources["IGSB"], sources["SPY"]),
                         ("vanguard-product-page", "kraneshares-product-page", "ishares-product-page",
                          "ishares-product-page", "ssga-workbook"))
        for unread in ("QQQ", "RSP", "SCHD", "SMH", "GLD"):
            self.assertNotIn(unread, sources)

    def test_universe_funds_without_a_registered_source_are_the_documented_ones(self):
        market = json.loads((Path(__file__).resolve().parents[1] / "dist/data/market.json").read_text(encoding="utf-8"))
        etfs = {a["symbol"] for a in market["assets"] if a.get("type") == "etf"}
        from scripts import v3_admission as va
        self.assertEqual(sorted(etfs - set(va.distribution_sources())),
                         ["BKLN", "GLD", "QQQ", "RSP", "SCHB", "SCHD", "SCHX", "SMH", "SPLV"])

    def test_stored_files_verify(self):
        ipd.verify()  # histories and receipts already committed, if any


if __name__ == "__main__":
    unittest.main()
