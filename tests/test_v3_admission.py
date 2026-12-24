"""v3 admission audit on synthetic captures; no scores, no network."""
import gzip
import hashlib
import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from scripts import v3_admission as va


def sha(b):
    return hashlib.sha256(b).hexdigest()


def bundle(root, cut="2026-11-30"):
    base = root / va.CAPTURES
    (base / "inputs").mkdir(parents=True)
    (base / "origins").mkdir()
    market, vol = b'{"m":1}', b'{"v":1}'
    (base / f"inputs/{cut}.market.json.gz").write_bytes(gzip.compress(market))
    (base / f"inputs/{cut}.volatility.json.gz").write_bytes(gzip.compress(vol))
    proposal = json.dumps({"positions": [{"symbol": "SPY", "weight": .95}, {"symbol": "CASH", "weight": .05}], "trade_plan": {"total": 1}})
    policy, sources = json.dumps({"seed": 1}), json.dumps({"a.mjs": "0" * 64})
    signals = json.dumps({"schema": "full-engine-stock-signals-v1", "status": "sealed", "cut": cut, "rows": []})
    capture = {"cut": cut, "input_market_archive": f"inputs/{cut}.market.json.gz",
               "input_volatility_archive": f"inputs/{cut}.volatility.json.gz",
               "proposal_json": proposal, "policy_json": policy, "source_hashes_json": sources,
               "stock_signals_json": signals,
               "evidence": {"market_sha256": sha(market), "risk_calibration_sha256": sha(vol), "inputs_sha256": "x",
                            "model_sha256": sha(sources.encode()), "policy_sha256": sha(policy.encode()),
                            "forecast_sha256": sha(proposal.encode()), "signals_sha256": sha(signals.encode())}}
    origin = base / f"origins/{cut}.json.gz"
    origin.write_bytes(gzip.compress(json.dumps(capture).encode()))
    files = {p.relative_to(root).as_posix(): sha(p.read_bytes()) for p in base.rglob("*.gz")}
    return origin.relative_to(root).as_posix(), files


class V3AdmissionTests(unittest.TestCase):
    def test_next_open_skips_weekends(self):
        self.assertEqual(va.earliest_open_utc("2026-11-27").isoformat(), "2026-11-30T13:30:00+00:00")
        self.assertEqual(va.horizon_end("2026-11-30"), date(2026, 12, 29))
        self.assertEqual(va.observe_after("2026-11-30"), date(2027, 1, 12))

    def test_observations_count_only_after_the_margin_for_exchange_closures(self):
        # 31-dec-2026: the 21st weekday is 29-jan-2027, but 1-jan and 18-jan
        # are NYSE holidays, so the 21st session is 2-feb-2027.
        self.assertEqual(va.horizon_end("2026-12-31"), date(2027, 1, 29))
        self.assertEqual(va.observe_after("2026-12-31"), date(2027, 2, 12))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            admission = {"cut": "2026-12-31", "held_symbols": ["SPY"]}
            history = root / va.HISTORIES / "SPY/h.json"
            history.parent.mkdir(parents=True)
            for observed, ready in (("2027-01-30T02:00:00+00:00", False), ("2027-02-12T23:00:00+00:00", False),
                                    ("2027-02-13T02:00:00+00:00", True)):
                history.write_text(json.dumps({"observed_at": observed, "records": []}))
                stamps = [(datetime(2027, 2, 13, 3, 0, tzinfo=timezone.utc),
                           {history.relative_to(root).as_posix(): sha(history.read_bytes())})]
                result = va.cashflows_ready(root, admission, stamps, today=date(2027, 2, 14))
                self.assertEqual(result["ready"], ready, observed)
            self.assertFalse(va.cashflows_ready(root, admission, stamps, today=date(2027, 2, 12))["ready"])

    def test_spy_cash_flows_are_needed_even_when_not_held(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            history = root / va.HISTORIES / "IGSB/h.json"
            history.parent.mkdir(parents=True)
            history.write_text(json.dumps({"observed_at": "2027-01-14T02:00:00+00:00", "records": []}))
            stamps = [(datetime(2027, 1, 14, 3, 0, tzinfo=timezone.utc),
                       {history.relative_to(root).as_posix(): sha(history.read_bytes())})]
            result = va.cashflows_ready(root, {"cut": "2026-11-30", "held_symbols": ["IGSB"]}, stamps,
                                        today=date(2027, 1, 15))
            self.assertEqual((result["ready"], result["missing_distribution_sources"]), (False, ["SPY"]))
            self.assertEqual(result["evidence"], {"IGSB": history.relative_to(root).as_posix()})

    def test_admission_requires_reproduced_hashes_and_timely_stamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            origin, files = bundle(root)
            on_time = [(datetime(2026, 11, 30, 23, 50, tzinfo=timezone.utc), files)]
            row = va.admit_origin(root, origin, on_time)
            self.assertTrue(row["admitted"], row["reasons"])
            self.assertEqual(row["held_symbols"], ["SPY"])
            late = [(datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc), files)]
            self.assertIn("stamped after the next possible open", " ".join(va.admit_origin(root, origin, late)["reasons"]))
            self.assertFalse(va.admit_origin(root, origin, [])["admitted"])
            market = root / va.CAPTURES / "inputs/2026-11-30.market.json.gz"
            market.write_bytes(gzip.compress(b'{"m":2}'))
            self.assertIn("do not reproduce", " ".join(va.admit_origin(root, origin, on_time)["reasons"]))

    def test_stock_signals_must_be_sealed_with_their_hash_and_report_their_status(self):
        def rewrite(root, origin, change):
            path = root / origin
            capture = json.loads(gzip.decompress(path.read_bytes()))
            change(capture)
            path.write_bytes(gzip.compress(json.dumps(capture).encode()))
            return {origin: sha(path.read_bytes())}

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            origin, files = bundle(root)
            when = datetime(2026, 11, 30, 23, 50, tzinfo=timezone.utc)
            self.assertEqual(va.admit_origin(root, origin, [(when, files)])["stock_signals_status"], "sealed")

            def unavailable(capture):
                text = json.dumps({"schema": "full-engine-stock-signals-v1", "status": "unavailable",
                                   "cut": capture["cut"], "reason": "no stock", "rows": []})
                capture["stock_signals_json"] = text
                capture["evidence"]["signals_sha256"] = sha(text.encode())
            row = va.admit_origin(root, origin, [(when, {**files, **rewrite(root, origin, unavailable)})])
            # An unavailable set blocks that month of ranking_ic:21, not the origin.
            self.assertTrue(row["admitted"], row["reasons"])
            self.assertEqual(row["stock_signals_status"], "unavailable")

            def tampered(capture):
                capture["stock_signals_json"] = capture["stock_signals_json"].replace("no stock", "other")
            row = va.admit_origin(root, origin, [(when, {**files, **rewrite(root, origin, tampered)})])
            self.assertIn("stock signals hash not reproduced", row["reasons"])

            def removed(capture):
                del capture["stock_signals_json"], capture["evidence"]["signals_sha256"]
            row = va.admit_origin(root, origin, [(when, {**files, **rewrite(root, origin, removed)})])
            self.assertFalse(row["admitted"])
            self.assertIn("stock signals not sealed", row["reasons"])
            self.assertIn("missing evidence hashes", row["reasons"])
            self.assertIsNone(row["stock_signals_status"])

    def test_cashflows_need_issuer_history_observed_after_horizon_and_stamped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            admission = {"cut": "2026-11-30", "held_symbols": ["SPY"]}
            self.assertFalse(va.cashflows_ready(root, admission, [], today=date(2026, 12, 15))["ready"])
            folder = root / "data/distributions/histories/SPY"
            folder.mkdir(parents=True)
            history = folder / "h.json"
            history.write_text(json.dumps({"observed_at": "2027-01-14T02:00:00+00:00", "records": []}))
            stamps = [(datetime(2027, 1, 14, 3, 0, tzinfo=timezone.utc),
                       {history.relative_to(root).as_posix(): sha(history.read_bytes())})]
            self.assertTrue(va.cashflows_ready(root, admission, stamps, today=date(2027, 1, 15))["ready"])
            self.assertEqual(va.cashflows_ready(root, admission, [], today=date(2027, 1, 15))["missing_distribution_sources"], ["SPY"])

    def test_stamped_receipt_after_horizon_covers_an_unchanged_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            admission = {"cut": "2026-11-30", "held_symbols": ["SPY"]}
            history = root / va.HISTORIES / "SPY/a.json"
            history.parent.mkdir(parents=True)
            # Observed before the cut and never changed afterwards.
            history.write_text(json.dumps({"observed_at": "2026-12-13T07:00:00+00:00", "records": []}))
            pointer = history.relative_to(root).as_posix()
            receipt = root / va.RECEIPTS / "ssga/2027-01-14T020000Z.json"
            receipt.parent.mkdir(parents=True)

            def write(observed, target=pointer, digest=None):
                receipt.write_text(json.dumps({"observed_at": observed, "funds": {
                    "SPY": {"history": target, "sha256": digest or sha(history.read_bytes())}}}))
                return receipt.relative_to(root).as_posix(), sha(receipt.read_bytes())

            def ready(stamps):
                return va.cashflows_ready(root, admission, stamps, today=date(2027, 1, 15))

            history_stamp = (datetime(2026, 12, 13, 8, 0, tzinfo=timezone.utc), {pointer: sha(history.read_bytes())})
            later = datetime(2027, 1, 14, 3, 0, tzinfo=timezone.utc)
            rel, digest = write("2027-01-14T02:00:00+00:00")
            self.assertFalse(ready([history_stamp])["ready"])  # the receipt itself is not stamped
            result = ready([history_stamp, (later, {rel: digest})])
            self.assertTrue(result["ready"])
            self.assertEqual(result["evidence"], {"SPY": rel})
            self.assertFalse(ready([(later, {rel: digest})])["ready"])  # the history it names is not stamped
            # A receipt dated after its own stamp, or not after the margin, does not count.
            rel, digest = write("2027-01-14T04:00:00+00:00")
            self.assertFalse(ready([history_stamp, (later, {rel: digest})])["ready"])
            rel, digest = write("2027-01-12T23:00:00+00:00")
            self.assertFalse(ready([history_stamp, (later, {rel: digest})])["ready"])
            # It must name the held fund's own history with its current bytes.
            for target, digest_override in ((pointer, "0" * 64),
                                            (f"{va.HISTORIES}/SPY/../SPY/a.json", None),
                                            (f"{va.HISTORIES}/DIA/a.json", None)):
                rel, digest = write("2027-01-14T02:00:00+00:00", target, digest_override)
                self.assertEqual(ready([history_stamp, (later, {rel: digest})])["missing_distribution_sources"], ["SPY"])

    def test_admission_lists_held_instruments_without_a_registered_issuer_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            origin, files = bundle(root)
            row = va.admit_origin(root, origin, [(datetime(2026, 11, 30, 23, 50, tzinfo=timezone.utc), files)])
            self.assertEqual(row["distribution_sources"], {"SPY": "ssga-workbook"})
            self.assertEqual(row["unregistered_distribution_sources"], [])
        registry = va.distribution_sources()
        self.assertEqual(registry["IGSB"], "ishares-product-page")
        self.assertNotIn("C", registry)  # stocks have no issuer table
        self.assertNotIn("GLD", registry)

    def test_held_stocks_with_a_cik_use_sec_declarations_and_others_stay_unregistered(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            origin, _ = bundle(root)
            path = root / va.CAPTURES / "origins/2026-11-30.json.gz"
            capture = json.loads(gzip.decompress(path.read_bytes()))
            capture["proposal_json"] = json.dumps({"positions": [{"symbol": s} for s in ("C", "GLD", "NOCIK", "CASH")],
                                                   "trade_plan": {"total": 1}})
            market = json.dumps({"assets": [{"symbol": "C", "type": "stock", "cik": 831001},
                                            {"symbol": "GLD", "type": "etf"},
                                            {"symbol": "NOCIK", "type": "stock"}]}).encode()
            (root / va.CAPTURES / capture["input_market_archive"]).write_bytes(gzip.compress(market))
            path.write_bytes(gzip.compress(json.dumps(capture).encode()))
            row = va.admit_origin(root, origin, [])
            self.assertEqual(row["distribution_sources"], {"C": "sec-issuer-declarations", "GLD": None,
                                                           "NOCIK": None, "SPY": "ssga-workbook"})
            self.assertEqual(row["unregistered_distribution_sources"], ["GLD", "NOCIK"])
            self.assertEqual(row["held_assets"]["C"], {"type": "stock", "cik": 831001})
            later = va.cashflows_ready(root, row, [], today=date(2027, 2, 1))
            self.assertEqual(later["missing_distribution_sources"], ["C", "GLD", "NOCIK", "SPY"])
            # The 30-nov cut predates the rules registered on 13-dec, so no stock of it can be decided.
            self.assertIn("registered before the cut", later["stock_pairing"]["C"]["reason"])
            self.assertIn("CIK", later["stock_pairing"]["NOCIK"]["reason"])

    def test_repository_audit_runs_without_scores(self):
        result = va.audit()
        self.assertFalse(result["scores_read"])
        self.assertEqual(result["admitted"], sum(r["admitted"] for r in result["rows"]))
        self.assertIsInstance(result["latest_distribution_receipts"], dict)
        self.assertEqual(result["rules_registration_conflicts"], [])

    def test_latest_receipt_per_source_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(va.latest_receipts(root), {})
            folder = root / va.RECEIPTS / "ssga"
            folder.mkdir(parents=True)
            for name, observed in (("2026-12-13T070000Z", "2026-12-13T07:00:00+00:00"),
                                   ("2026-12-14T234000Z", "2026-12-14T23:40:00+00:00")):
                (folder / f"{name}.json").write_text(json.dumps({"observed_at": observed}))
            self.assertEqual(va.latest_receipts(root), {"ssga": "2026-12-14T23:40:00+00:00"})

    def test_missed_november_2026_stays_recorded_as_absent(self):
        # The 30-nov-2026 refresh ran after the same-day window then enforced;
        # no origin or attempt exists, and none may be added afterwards.
        result = va.audit(now=datetime(2026, 12, 13, tzinfo=timezone.utc))
        self.assertEqual(result["month_ends"], [{
            "month": "2026-11", "cut": "2026-11-30",
            "deadline_utc": "2026-12-01T13:30:00+00:00", "status": "absent"}])
        self.assertEqual(result["absent_months"], ["2026-11"])
        # The activation record appears only after a capture is admitted (scripts/v3_activation.py).
        self.assertEqual(result["activation"] is None, not (va.ROOT / va.ACTIVATION).exists())

    def test_month_ends_list_captures_attempts_and_absences_after_each_deadline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs").mkdir()
            (root / va.CONTRACT).write_text(json.dumps(
                {"sampling": {"first_possible_cut": "2026-11-09"}}), encoding="utf-8")
            base = root / va.CAPTURES
            (base / "origins").mkdir(parents=True)
            (base / "attempts").mkdir()
            (base / "origins/2026-12-31.json.gz").write_bytes(b"")
            (base / "attempts/2027-01-29.json").write_text("{}", encoding="utf-8")
            before = va.month_ends(root, datetime(2027, 2, 1, 13, 29, tzinfo=timezone.utc))
            self.assertEqual([(m["month"], m["status"]) for m in before],
                             [("2026-11", "absent"), ("2026-12", "captured")])
            after = va.month_ends(root, datetime(2027, 3, 2, tzinfo=timezone.utc))
            self.assertEqual([(m["month"], m["cut"], m["status"]) for m in after],
                             [("2026-11", "2026-11-30", "absent"),
                              ("2026-12", "2026-12-31", "captured"),
                              ("2027-01", "2027-01-29", "blocked-attempt"),
                              ("2027-02", "2027-02-26", "absent")])
            self.assertEqual(after[-1]["deadline_utc"], "2027-03-01T13:30:00+00:00")

    def test_a_month_whose_last_weekday_is_a_holiday_is_cut_at_its_last_session(self):
        # Memorial Day falls on 31-may-2027: the capture code takes 28-may, and
        # its deadline stays the next weekday (the holiday) at 13:30 UTC.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs").mkdir()
            (root / va.CONTRACT).write_text(json.dumps(
                {"sampling": {"first_possible_cut": "2026-11-09"}}), encoding="utf-8")
            (root / va.CAPTURES / "origins").mkdir(parents=True)
            (root / va.CAPTURES / "origins/2027-05-28.json.gz").write_bytes(b"")
            rows = {m["month"]: m for m in va.month_ends(root, datetime(2027, 6, 2, tzinfo=timezone.utc))}
            self.assertEqual((rows["2027-05"]["cut"], rows["2027-05"]["status"]), ("2027-05-28", "captured"))
            self.assertEqual(rows["2027-05"]["deadline_utc"], "2027-05-31T13:30:00+00:00")
            self.assertEqual(va.month_end_cut(2029, 3).isoformat(), "2029-03-29")


if __name__ == "__main__":
    unittest.main()
