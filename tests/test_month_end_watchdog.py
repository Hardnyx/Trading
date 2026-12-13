"""Month-end watchdog decisions on synthetic clocks and files; no network."""
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from scripts import month_end_watchdog as mw


def at(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc)


def repo(root, collected="2026-12-31T00:30:00Z"):
    market = root / "dist/data/market.json"
    market.parent.mkdir(parents=True, exist_ok=True)
    market.write_text(json.dumps({"generated_at": collected}), encoding="utf-8")
    return root


class MonthEndWatchdogTests(unittest.TestCase):
    def test_month_end_candidates_follow_the_capture_rule(self):
        self.assertTrue(mw.month_end_candidate(date(2026, 11, 30)))
        self.assertTrue(mw.month_end_candidate(date(2026, 12, 31)))
        self.assertTrue(mw.month_end_candidate(date(2027, 1, 29)))
        self.assertTrue(mw.month_end_candidate(date(2027, 2, 26)))
        self.assertFalse(mw.month_end_candidate(date(2026, 11, 27)))
        self.assertFalse(mw.month_end_candidate(date(2027, 1, 31)))

    def test_dispatch_after_the_close_while_nothing_was_collected(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = mw.decide(at("2026-12-31T22:00:00Z"), repo(Path(tmp)))
            self.assertTrue(result["dispatch"], result["reason"])
            self.assertTrue(result["dispatch_can_capture"])
            self.assertEqual(result["candidate_cut"], "2026-12-31")
            self.assertEqual(result["capture_dispatch_until"], "2027-01-01T04:00:00+00:00")
            self.assertEqual(result["dispatch_until"], "2027-01-01T13:05:00+00:00")

    def test_after_the_cut_evening_a_dispatch_can_only_seal_and_leave_a_receipt(self):
        # The monthly origin needs a market collected on the cut's New York
        # date; at 23:00 New York a dispatched refresh may already cross midnight.
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp))
            self.assertTrue(mw.decide(at("2027-01-01T03:59:00Z"), root)["dispatch_can_capture"])
            result = mw.decide(at("2027-01-01T04:00:00Z"), root)
            self.assertTrue(result["dispatch"], result["reason"])
            self.assertFalse(result["dispatch_can_capture"])
            self.assertIn("blocked-attempt receipt", result["reason"])
            late = mw.decide(at("2027-01-01T11:00:00Z"), root)
            self.assertTrue(late["dispatch"])
            self.assertFalse(late["dispatch_can_capture"])

    def test_no_dispatch_before_closing_prints_settle(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = mw.decide(at("2026-12-31T21:10:00Z"), repo(Path(tmp)))
            self.assertEqual(result["candidate_cut"], "2026-12-30")
            self.assertFalse(result["dispatch"])
            self.assertEqual(result["reason"], "not a month-end close")

    def test_missed_window_is_never_filled_afterwards(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = mw.decide(at("2027-01-01T13:10:00Z"), repo(Path(tmp)))
            self.assertFalse(result["dispatch"])
            self.assertIn("not filled", result["reason"])

    def test_sealed_captured_or_blocked_closes_are_left_alone(self):
        for relative in ("data/forecasts/2026-12-31.json",
                         "data/confirmatory/full-engine-v2/origins/2026-12-31.json.gz",
                         "data/confirmatory/full-engine-v2/attempts/2026-12-31.json"):
            with self.subTest(relative=relative), tempfile.TemporaryDirectory() as tmp:
                root = repo(Path(tmp))
                (root / relative).parent.mkdir(parents=True, exist_ok=True)
                (root / relative).write_text("{}", encoding="utf-8")
                result = mw.decide(at("2027-01-01T06:00:00Z"), root)
                self.assertFalse(result["dispatch"])

    def test_one_dispatch_per_close_even_on_an_exchange_holiday(self):
        # A refresh that already collected the market after the close but found
        # no session (holiday or late provider) is not dispatched again.
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp), collected="2026-12-31T21:45:00Z")
            result = mw.decide(at("2027-01-01T03:00:00Z"), root)
            self.assertFalse(result["dispatch"])
            self.assertIn("already collected", result["reason"])

    def test_friday_close_stays_open_over_the_weekend(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp), collected="2027-01-29T00:20:00Z")
            result = mw.decide(at("2027-01-30T15:00:00Z"), root)
            self.assertTrue(result["dispatch"], result["reason"])
            self.assertFalse(result["dispatch_can_capture"])
            self.assertEqual(result["candidate_cut"], "2027-01-29")
            self.assertEqual(result["dispatch_until"], "2027-02-01T13:05:00+00:00")
            self.assertFalse(mw.decide(at("2027-02-01T13:06:00Z"), root)["dispatch"])

    def test_summer_close_and_open_use_new_york_daylight_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp), collected="2027-07-29T23:00:00Z")
            self.assertFalse(mw.decide(at("2027-07-30T20:20:00Z"), root)["dispatch"])
            result = mw.decide(at("2027-07-30T20:40:00Z"), root)
            self.assertTrue(result["dispatch"], result["reason"])
            self.assertTrue(result["dispatch_can_capture"])
            self.assertEqual(result["capture_dispatch_until"], "2027-07-31T03:00:00+00:00")
            self.assertEqual(result["dispatch_until"], "2027-08-02T13:05:00+00:00")

    def test_every_backlog_up_to_a_day_lands_a_run_in_the_cut_evening(self):
        # The workflow schedule '47 */3 26-31 * *' delayed uniformly by d hours.
        import calendar
        from datetime import timedelta
        workflow = (Path(__file__).resolve().parents[1] /
                    ".github/workflows/month-end-watchdog.yml").read_text(encoding="utf-8")
        self.assertIn("- cron: '47 */3 26-31 * *'", workflow)
        for cut in ("2026-12-31", "2027-01-29", "2027-02-26", "2027-04-30", "2027-07-30"):
            day = date.fromisoformat(cut)
            last = calendar.monthrange(day.year, day.month)[1]
            runs = [datetime(day.year, day.month, d, h, 47, tzinfo=timezone.utc)
                    for d in range(26, last + 1) for h in range(0, 24, 3)]
            with tempfile.TemporaryDirectory() as tmp:
                root = repo(Path(tmp), collected=cut + "T12:00:00Z")
                for minutes in range(0, 24 * 60 + 1, 10):
                    delay = timedelta(minutes=minutes)
                    with self.subTest(cut=cut, delay=str(delay)):
                        self.assertTrue(any(
                            (r := mw.decide(run + delay, root))["dispatch_can_capture"] and
                            r["candidate_cut"] == cut for run in runs))

    def test_unstamped_month_end_capture_dispatches_the_timestamps_before_the_deadline(self):
        import hashlib
        base = "data/confirmatory/full-engine-v2"
        files = (f"{base}/origins/2026-12-31.json.gz",
                 f"{base}/inputs/2026-12-31.market.json.gz",
                 f"{base}/inputs/2026-12-31.volatility.json.gz")
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp), collected="2026-12-31T22:10:00Z")
            for relative in files:
                (root / relative).parent.mkdir(parents=True, exist_ok=True)
                (root / relative).write_bytes(relative.encode())
            result = mw.decide(at("2027-01-01T02:00:00Z"), root)
            self.assertFalse(result["dispatch"])
            self.assertTrue(result["stamp"])
            self.assertEqual(set(result["unstamped"]), set(files))
            self.assertEqual(result["stamp_until"], "2027-01-01T13:05:00+00:00")
            self.assertFalse(mw.decide(at("2027-01-01T13:05:00Z"), root)["stamp"])
            stamps = root / "data/timestamps"
            stamps.mkdir(parents=True)
            rows = [{"path": r, "sha256": hashlib.sha256(r.encode()).hexdigest()} for r in files]
            (stamps / "2027-01-01T000000Z.manifest.json").write_text(
                json.dumps({"files": rows[:2]}), encoding="utf-8")
            self.assertEqual(mw.decide(at("2027-01-01T02:00:00Z"), root)["unstamped"], [files[2]])
            (stamps / "2027-01-01T010000Z.manifest.json").write_text(
                json.dumps({"files": rows[2:]}), encoding="utf-8")
            self.assertFalse(mw.decide(at("2027-01-01T02:00:00Z"), root)["stamp"])
            # Changed bytes after a stamp are pending again.
            (root / files[0]).write_bytes(b"changed")
            self.assertEqual(mw.decide(at("2027-01-01T02:00:00Z"), root)["unstamped"], [files[0]])

    def test_receipts_are_stamped_and_ordinary_days_never_stamp(self):
        relative = "data/confirmatory/full-engine-v2/attempts/2026-12-31.json"
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp), collected="2027-01-01T07:00:00Z")
            (root / relative).parent.mkdir(parents=True, exist_ok=True)
            (root / relative).write_text("{}", encoding="utf-8")
            result = mw.decide(at("2027-01-01T08:00:00Z"), root)
            self.assertEqual(result["unstamped"], [relative])
            self.assertTrue(result["stamp"])
            other = "data/confirmatory/full-engine-v2/attempts/2026-12-15.json"
            (root / other).write_text("{}", encoding="utf-8")
            ordinary = mw.decide(at("2026-12-15T22:00:00Z"), root)
            self.assertEqual(ordinary["unstamped"], [])
            self.assertFalse(ordinary["stamp"])

    def test_ordinary_days_never_dispatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = mw.decide(at("2026-12-15T22:00:00Z"), repo(Path(tmp), "2026-12-14T23:00:00Z"))
            self.assertFalse(result["dispatch"])
            self.assertFalse(result["dispatch_can_capture"])

    def test_cli_writes_the_step_output_and_rejects_naive_clocks(self):
        repository = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out"
            subprocess.run([sys.executable, str(repository / "scripts/month_end_watchdog.py"),
                            "--now", "2026-12-15T22:00:00Z", "--github-output", str(output)],
                           cwd=repository, check=True, capture_output=True)
            self.assertEqual(output.read_text(encoding="utf-8"), "dispatch=false\nstamp=false\n")
        with self.assertRaisesRegex(ValueError, "Timezone"):
            mw.main(["--now", "2026-12-31T22:00:00"])


if __name__ == "__main__":
    unittest.main()
