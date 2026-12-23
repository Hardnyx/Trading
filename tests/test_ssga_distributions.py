"""State Street distribution histories on synthetic workbooks; no network."""
import io
import json
import tempfile
import unittest
from pathlib import Path

import openpyxl

from scripts import ssga_distributions as ssga

SPY = ("State Street® SPDR® S&P 500® ETF Trust", "SPY", "78462F103")
XLE = ("State Street® Energy Select Sector SPDR® ETF", "XLE", "81369Y506")
FUNDS = {"SPY": "78462F103", "XLE": "81369Y506"}


def workbook(rows, header=ssga.HEADER, sheets=("dividend",)):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = sheets[0]
    for extra in sheets[1:]:
        book.create_sheet(extra)
    sheet.append(list(header))
    for row in rows:
        sheet.append(list(row))
    sheet.append([None] * len(header))  # blank rows like the issuer's are skipped
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def row(fund, ex, record, pay, dividend, short="", long="", frequency="Quarterly"):
    return (*fund, ex, record, pay, dividend, short, long, frequency)


BASE = [row(SPY, "06/18/2026", "06/18/2026", "07/31/2026", " 1.760000 "),
        row(SPY, "09/18/2026", "09/18/2026", "10/30/2026", "1.888834"),
        row(XLE, "12/20/2002", "12/24/2002", "01/31/2002", "0.115490"),
        row(XLE, "09/21/2026", "09/21/2026", "09/23/2026", "0.380277", "0.010000", "0.020000")]


def files(root):
    return sorted(p.relative_to(root).as_posix() for p in Path(root).rglob("*") if p.is_file())


class SsgaDistributionTests(unittest.TestCase):
    def test_histories_keep_issuer_rows_and_flag_inconsistent_dates(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = ssga.collect(workbook(BASE), "2026-12-13T07:00:00+00:00", tmp,
                                  {"last-modified": "Fri, 11 Dec 2026 05:18:16 GMT"}, FUNDS)
            self.assertEqual((result["funds"], result["errors"]), (2, {}))
            receipt = json.loads((Path(tmp) / result["receipt"]).read_text(encoding="utf-8"))
            spy = json.loads((Path(tmp) / receipt["funds"]["SPY"]["history"]).read_text(encoding="utf-8"))
            self.assertEqual(spy["publisher"], "State Street Global Advisors")
            self.assertIs(spy["engine_input"], False)
            self.assertEqual([r["ex_date"] for r in spy["records"]], ["2026-06-18", "2026-09-18"])
            self.assertEqual(spy["records"][0]["amount_per_share"], 1.76)
            self.assertEqual(spy["records"][1]["pay_date"], "2026-10-30")
            xle = json.loads((Path(tmp) / receipt["funds"]["XLE"]["history"]).read_text(encoding="utf-8"))
            old, new = xle["records"]
            # The issuer's 2002 row pays before its ex-date: kept as published, flagged.
            self.assertEqual((old["pay_date"], old["flags"]), ("2002-01-31", ["dates_out_of_order"]))
            self.assertEqual(new["amount_per_share"], 0.410277)
            self.assertEqual(receipt["source_last_modified"], "Fri, 11 Dec 2026 05:18:16 GMT")
            self.assertEqual(ssga.verify(tmp), {"histories": 2, "receipts": 1})

    def test_writes_nothing_outside_distribution_histories_and_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            ssga.collect(workbook(BASE), "2026-12-13T07:00:00+00:00", tmp, {}, FUNDS)
            self.assertTrue(all(p.startswith((ssga.HISTORIES + "/", ssga.RECEIPTS + "/")) for p in files(tmp)))
            self.assertFalse(any("market" in p for p in files(tmp)))

    def test_unchanged_records_reuse_the_history_and_leave_one_receipt_per_day(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = workbook(BASE)
            first = ssga.collect(raw, "2026-12-13T07:00:00+00:00", tmp, {}, FUNDS)
            again = ssga.collect(raw, "2026-12-13T23:40:00+00:00", tmp, {}, FUNDS)
            self.assertEqual((again["histories_written"], again["receipt"]), ([], None))
            later = ssga.collect(raw, "2026-12-14T23:40:00+00:00", tmp, {}, FUNDS)
            self.assertEqual(later["histories_written"], [])
            self.assertEqual(later["receipt"], ssga.RECEIPTS + "/2026-12-14T234000Z.json")
            a, b = (json.loads((Path(tmp) / r["receipt"]).read_text(encoding="utf-8")) for r in (first, later))
            self.assertEqual(a["funds"], b["funds"])  # the same history, observed again on a later day
            # A new distribution writes a new history; earlier rows keep their first observation.
            grown = workbook(BASE + [row(SPY, "12/18/2026", "12/18/2026", "01/29/2027", "1.950000")])
            result = ssga.collect(grown, "2026-12-19T23:40:00+00:00", tmp, {}, FUNDS)
            self.assertEqual(len(result["histories_written"]), 1)
            spy = json.loads((Path(tmp) / result["histories_written"][0]).read_text(encoding="utf-8"))
            self.assertEqual([r["observed_at"][:10] for r in spy["records"]],
                             ["2026-12-13", "2026-12-13", "2026-12-19"])
            self.assertEqual(spy["observed_at"], "2026-12-19T23:40:00+00:00")
            # A revised amount is a new row, first seen now.
            revised = workbook([row(SPY, "06/18/2026", "06/18/2026", "07/31/2026", "1.770000")] + BASE[1:])
            result = ssga.collect(revised, "2026-12-20T23:40:00+00:00", tmp, {}, FUNDS)
            spy = json.loads((Path(tmp) / result["histories_written"][0]).read_text(encoding="utf-8"))
            self.assertEqual([r["observed_at"][:10] for r in spy["records"]], ["2026-12-20", "2026-12-13"])
            self.assertEqual(ssga.verify(tmp)["receipts"], 4)

    def test_identity_and_layout_are_checked_per_fund_and_per_workbook(self):
        with tempfile.TemporaryDirectory() as tmp:
            other = ("Another fund", "XLE", "999999999")
            result = ssga.collect(workbook(BASE + [row(other, "09/21/2026", "09/21/2026", "09/23/2026", "0.1")]),
                                  "2026-12-13T07:00:00+00:00", tmp, {}, {**FUNDS, "DIA": "78467X109"})
            self.assertEqual(result["funds"], 1)
            self.assertEqual(result["errors"], {"XLE": "CUSIP differs from the registered security",
                                                "DIA": "fund not listed"})
            receipt = json.loads((Path(tmp) / result["receipt"]).read_text(encoding="utf-8"))
            self.assertEqual(sorted(receipt["funds"]), ["SPY"])
        for bad in (workbook(BASE, header=ssga.HEADER[:-1] + ("DISTRIBUTION FREQUENCY",)),
                    workbook(BASE, sheets=("dividend", "notes"))):
            with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
                ssga.collect(bad, "2026-12-13T07:00:00+00:00", tmp, {}, FUNDS)
        with tempfile.TemporaryDirectory() as tmp:
            text = workbook([row(SPY, "06/18/2026", "06/18/2026", "07/31/2026", "1,760.00")])
            self.assertIn("amount", ssga.collect(text, "2026-12-13T07:00:00+00:00", tmp, {}, FUNDS)["errors"]["SPY"])

    def test_verify_rejects_edited_histories_and_dangling_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = ssga.collect(workbook(BASE), "2026-12-13T07:00:00+00:00", tmp, {}, FUNDS)
            receipt = json.loads((Path(tmp) / result["receipt"]).read_text(encoding="utf-8"))
            path = Path(tmp) / receipt["funds"]["SPY"]["history"]
            data = json.loads(path.read_text(encoding="utf-8"))
            data["records"][0]["amount_per_share"] = 9.0
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ValueError):
                ssga.verify(tmp)
            path.unlink()
            with self.assertRaises(ValueError):
                ssga.verify(tmp)

    def test_archived_records_never_reach_market_assets_or_the_engine(self):
        """Only the adjusted closes use the workbook, read by distributions.apply_issued since 23-dec-2026."""
        from scripts.distributions import DISTRIBUTION_URLS
        self.assertFalse(set(ssga.FUNDS) & set(DISTRIBUTION_URLS))
        root = Path(ssga.__file__).resolve().parents[1]
        for name in ("scripts/refresh_data.py", "scripts/seal_forecast.mjs"):
            self.assertNotIn("ssga", (root / name).read_text(encoding="utf-8"))
        for path in (root / "dist/assets").rglob("*"):
            if path.is_file() and path.suffix in (".js", ".mjs", ".html"):
                text = path.read_text(encoding="utf-8", errors="ignore")
                self.assertNotIn("distributions/receipts", text, path)
                self.assertNotIn("distributions/histories", text, path)

    def test_receipts_written_here_satisfy_the_v3_stage_two_audit(self):
        from datetime import date, datetime, timezone
        from scripts import v3_admission as va
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = workbook(BASE)
            ssga.collect(raw, "2026-12-13T07:00:00+00:00", root, {}, FUNDS)  # before the 31-dec cut
            late = ssga.collect(raw, "2027-02-13T23:40:00+00:00", root, {}, FUNDS)  # after the margin
            self.assertEqual(late["histories_written"], [])  # nothing changed, only a receipt
            stamps = [(datetime(2027, 2, 14, 1, 0, tzinfo=timezone.utc),
                       {p.relative_to(root).as_posix(): ssga.sha(p.read_bytes()) for p in root.rglob("*.json")})]
            admission = {"cut": "2026-12-31", "held_symbols": ["XLE"]}
            result = va.cashflows_ready(root, admission, stamps, today=date(2027, 2, 15))
            self.assertTrue(result["ready"], result)
            self.assertEqual(result["evidence"], {"SPY": late["receipt"], "XLE": late["receipt"]})
            # Without that receipt, both histories date from before the cut.
            (root / late["receipt"]).unlink()
            self.assertEqual(va.cashflows_ready(root, admission, stamps, today=date(2027, 2, 15))
                             ["missing_distribution_sources"], ["SPY", "XLE"])

    def test_registered_funds_and_stored_files_verify(self):
        self.assertEqual(len(ssga.FUNDS), 21)
        self.assertNotIn("GLD", ssga.FUNDS)
        self.assertTrue(all(len(c) == 9 for c in ssga.FUNDS.values()))
        ssga.verify()  # histories and receipts already committed, if any


if __name__ == "__main__":
    unittest.main()
