"""Market close watchdog decisions on synthetic clocks and files; no network."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from scripts import close_watchdog as cw

WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/close-watchdog.yml"
CRON = "- cron: '47 */3 * * *'"


def at(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc)


def repo(root, collected="2026-12-31T00:30:00Z", price_as_of=None):
    market = root / "dist/data/market.json"
    market.parent.mkdir(parents=True, exist_ok=True)
    market.write_text(json.dumps({"generated_at": collected, "price_as_of": price_as_of}),
                      encoding="utf-8")
    return root


def touch(root, relative, text="{}"):
    (root / relative).parent.mkdir(parents=True, exist_ok=True)
    (root / relative).write_text(text, encoding="utf-8")


def scheduled_runs(cut):
    """'47 */3 * * *' entries from two days before the cut to two days after."""
    start = datetime(cut.year, cut.month, cut.day, 0, 47, tzinfo=timezone.utc) - timedelta(days=2)
    return [start + timedelta(hours=3 * step) for step in range(8 * 5)]


class CloseWatchdogTests(unittest.TestCase):
    def test_month_end_candidates_follow_the_capture_rule(self):
        self.assertTrue(cw.month_end_candidate(date(2026, 11, 30)))
        self.assertTrue(cw.month_end_candidate(date(2026, 12, 31)))
        self.assertTrue(cw.month_end_candidate(date(2027, 1, 29)))
        self.assertTrue(cw.month_end_candidate(date(2027, 2, 26)))
        self.assertFalse(cw.month_end_candidate(date(2026, 11, 27)))
        self.assertFalse(cw.month_end_candidate(date(2027, 1, 31)))

    def test_ordinary_close_dispatches_until_shortly_before_the_next_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp), collected="2026-12-14T23:00:00Z")
            result = cw.decide(at("2026-12-15T22:00:00Z"), root)
            self.assertTrue(result["dispatch"], result["reason"])
            self.assertEqual(result["reason"], "weekday close without a refresh in its window")
            self.assertFalse(result["month_end_candidate"])
            self.assertFalse(result["dispatch_can_capture"])
            self.assertIsNone(result["capture_dispatch_until"])
            self.assertEqual(result["dispatch_from"], "2026-12-15T21:30:00+00:00")
            self.assertEqual(result["dispatch_until"], "2026-12-16T14:05:00+00:00")
            # A refresh that failed before committing left the snapshot as it
            # was: a later run inside the window dispatches again.
            self.assertTrue(cw.decide(at("2026-12-16T14:04:00Z"), root)["dispatch"])
            closed = cw.decide(at("2026-12-16T14:05:00Z"), root)
            self.assertFalse(closed["dispatch"])
            self.assertIn("not filled", closed["reason"])

    def test_ordinary_close_stops_once_collected_or_sealed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp), collected="2026-12-15T21:29:59Z", price_as_of="2026-12-15")
            # Collected before the closing prints settled: still dispatched.
            self.assertTrue(cw.decide(at("2026-12-15T22:00:00Z"), root)["dispatch"])
            repo(root, collected="2026-12-15T21:30:00Z", price_as_of="2026-12-15")
            result = cw.decide(at("2026-12-15T22:00:00Z"), root)
            self.assertFalse(result["dispatch"])
            self.assertIn("already collected this session", result["reason"])
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp), collected="2026-12-14T23:00:00Z")
            touch(root, "data/forecasts/2026-12-15.json")
            result = cw.decide(at("2026-12-15T22:00:00Z"), root)
            self.assertFalse(result["dispatch"])
            self.assertIn("already sealed", result["reason"])

    def test_dispatch_after_the_month_end_close_while_nothing_was_collected(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = cw.decide(at("2026-12-31T22:00:00Z"), repo(Path(tmp)))
            self.assertTrue(result["dispatch"], result["reason"])
            self.assertTrue(result["dispatch_can_capture"])
            self.assertEqual(result["candidate_cut"], "2026-12-31")
            self.assertEqual(result["capture_dispatch_until"], "2027-01-01T04:00:00+00:00")
            self.assertEqual(result["dispatch_until"], "2027-01-01T14:05:00+00:00")
            self.assertEqual(result["stamp_until"], "2027-01-01T13:05:00+00:00")

    def test_after_the_cut_evening_a_dispatch_can_only_seal_and_leave_a_receipt(self):
        # The monthly origin needs a market collected on the cut's New York
        # date; at 23:00 New York a dispatched refresh may already cross midnight.
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp))
            self.assertTrue(cw.decide(at("2027-01-01T03:59:00Z"), root)["dispatch_can_capture"])
            result = cw.decide(at("2027-01-01T04:00:00Z"), root)
            self.assertTrue(result["dispatch"], result["reason"])
            self.assertFalse(result["dispatch_can_capture"])
            self.assertIn("blocked-attempt receipt", result["reason"])
            late = cw.decide(at("2027-01-01T11:00:00Z"), root)
            self.assertTrue(late["dispatch"])
            self.assertFalse(late["dispatch_can_capture"])

    def test_no_dispatch_for_a_close_before_closing_prints_settle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp))
            result = cw.decide(at("2026-12-31T21:29:00Z"), root)
            self.assertEqual(result["candidate_cut"], "2026-12-30")
            self.assertFalse(result["dispatch"])
            self.assertIn("not filled", result["reason"])
            settled = cw.decide(at("2026-12-31T21:30:00Z"), root)
            self.assertEqual(settled["candidate_cut"], "2026-12-31")
            self.assertTrue(settled["dispatch"], settled["reason"])

    def test_missed_window_is_never_filled_afterwards(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp))
            self.assertTrue(cw.decide(at("2027-01-01T14:04:00Z"), root)["dispatch"])
            result = cw.decide(at("2027-01-01T14:05:00Z"), root)
            self.assertFalse(result["dispatch"])
            self.assertIn("not filled", result["reason"])

    def test_sealed_captured_or_blocked_closes_are_left_alone(self):
        for relative in ("data/forecasts/2026-12-31.json",
                         "data/confirmatory/full-engine-v2/origins/2026-12-31.json.gz",
                         "data/confirmatory/full-engine-v2/attempts/2026-12-31.json"):
            with self.subTest(relative=relative), tempfile.TemporaryDirectory() as tmp:
                root = repo(Path(tmp))
                touch(root, relative)
                result = cw.decide(at("2027-01-01T06:00:00Z"), root)
                self.assertFalse(result["dispatch"])

    def test_a_collection_without_the_session_is_retried_for_four_hours(self):
        # Christmas 2026 is a Friday weekday without a session; on 31 December a
        # provider that has not yet published the close looks the same. The
        # first refresh after the close keeps the previous session, so the
        # watchdog tries again, and stops once a collection four hours after
        # the settled close still lacks it: two or three refreshes, never a loop.
        for cut, previous in (("2026-12-25", "2026-12-24"), ("2026-12-31", "2026-12-30")):
            with self.subTest(cut=cut), tempfile.TemporaryDirectory() as tmp:
                settled = at(cut + "T21:30:00Z")
                root = repo(Path(tmp), collected=cut + "T21:50:00Z", price_as_of=previous)
                again = cw.decide(settled + timedelta(hours=3, minutes=17), root)
                self.assertTrue(again["dispatch"], again["reason"])
                self.assertIn("lacked the session", again["reason"])
                self.assertEqual(again["market_price_as_of"], previous)
                self.assertEqual(again["dispatch_can_capture"], cut == "2026-12-31")
                last = (settled + timedelta(hours=3, minutes=59)).isoformat()
                repo(root, collected=last, price_as_of=previous)
                self.assertTrue(cw.decide(settled + timedelta(hours=6), root)["dispatch"])
                stop = (settled + timedelta(hours=4)).isoformat()
                repo(root, collected=stop, price_as_of=previous)
                result = cw.decide(settled + timedelta(hours=6), root)
                self.assertFalse(result["dispatch"])
                self.assertIn("not dispatched again", result["reason"])

    def test_friday_close_stays_open_over_the_weekend(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp), collected="2027-01-29T00:20:00Z")
            result = cw.decide(at("2027-01-30T15:00:00Z"), root)
            self.assertTrue(result["dispatch"], result["reason"])
            self.assertFalse(result["dispatch_can_capture"])
            self.assertEqual(result["candidate_cut"], "2027-01-29")
            self.assertEqual(result["dispatch_until"], "2027-02-01T14:05:00+00:00")
            self.assertFalse(cw.decide(at("2027-02-01T14:05:00Z"), root)["dispatch"])
            ordinary = repo(root, collected="2027-01-22T12:00:00Z")
            weekend = cw.decide(at("2027-01-24T12:00:00Z"), ordinary)
            self.assertEqual(weekend["candidate_cut"], "2027-01-22")
            self.assertTrue(weekend["dispatch"], weekend["reason"])
            self.assertEqual(weekend["dispatch_until"], "2027-01-25T14:05:00+00:00")

    def test_summer_close_and_open_use_new_york_daylight_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp), collected="2027-07-29T23:00:00Z")
            self.assertFalse(cw.decide(at("2027-07-30T20:20:00Z"), root)["dispatch"])
            result = cw.decide(at("2027-07-30T20:40:00Z"), root)
            self.assertTrue(result["dispatch"], result["reason"])
            self.assertTrue(result["dispatch_can_capture"])
            self.assertEqual(result["capture_dispatch_until"], "2027-07-31T03:00:00+00:00")
            self.assertEqual(result["dispatch_until"], "2027-08-02T13:05:00+00:00")

    def test_workflow_schedule_is_the_simulated_one(self):
        self.assertIn(CRON, WORKFLOW.read_text(encoding="utf-8"))

    def test_every_backlog_up_to_a_day_lands_a_month_end_run_in_the_cut_evening(self):
        # The workflow schedule delayed uniformly by d hours.
        for cut in ("2026-12-31", "2027-01-29", "2027-02-26", "2027-04-30", "2027-07-30"):
            day = date.fromisoformat(cut)
            runs = scheduled_runs(day)
            with tempfile.TemporaryDirectory() as tmp:
                root = repo(Path(tmp), collected=cut + "T12:00:00Z")
                for minutes in range(0, 24 * 60 + 1, 10):
                    delay = timedelta(minutes=minutes)
                    with self.subTest(cut=cut, delay=str(delay)):
                        self.assertTrue(any(
                            (r := cw.decide(run + delay, root))["dispatch_can_capture"] and
                            r["candidate_cut"] == cut for run in runs))

    def test_every_backlog_up_to_a_day_lands_a_run_before_each_next_open(self):
        # Ordinary closes, a Friday, the days around both 2027 clock changes
        # and a holiday-eve close; the market was last collected that morning.
        for cut in ("2026-12-14", "2026-12-18", "2026-12-24", "2027-03-12",
                    "2027-03-15", "2027-11-05", "2027-11-08"):
            day = date.fromisoformat(cut)
            runs = scheduled_runs(day)
            with tempfile.TemporaryDirectory() as tmp:
                root = repo(Path(tmp), collected=cut + "T12:00:00Z")
                for minutes in range(0, 24 * 60 + 1, 10):
                    delay = timedelta(minutes=minutes)
                    with self.subTest(cut=cut, delay=str(delay)):
                        self.assertTrue(any(
                            (r := cw.decide(run + delay, root))["dispatch"] and
                            r["candidate_cut"] == cut for run in runs))

    def test_unstamped_month_end_capture_dispatches_the_timestamps_before_the_deadline(self):
        base = "data/confirmatory/full-engine-v2"
        files = (f"{base}/origins/2026-12-31.json.gz",
                 f"{base}/inputs/2026-12-31.market.json.gz",
                 f"{base}/inputs/2026-12-31.volatility.json.gz")
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp), collected="2026-12-31T22:10:00Z", price_as_of="2026-12-31")
            for relative in files:
                (root / relative).parent.mkdir(parents=True, exist_ok=True)
                (root / relative).write_bytes(relative.encode())
            result = cw.decide(at("2027-01-01T02:00:00Z"), root)
            self.assertFalse(result["dispatch"])
            self.assertTrue(result["stamp"])
            self.assertEqual(set(result["unstamped"]), set(files))
            self.assertEqual(result["stamp_until"], "2027-01-01T13:05:00+00:00")
            self.assertFalse(cw.decide(at("2027-01-01T13:05:00Z"), root)["stamp"])
            stamps = root / "data/timestamps"
            stamps.mkdir(parents=True)
            rows = [{"path": r, "sha256": hashlib.sha256(r.encode()).hexdigest()} for r in files]
            (stamps / "2027-01-01T000000Z.manifest.json").write_text(
                json.dumps({"files": rows[:2]}), encoding="utf-8")
            self.assertEqual(cw.decide(at("2027-01-01T02:00:00Z"), root)["unstamped"], [files[2]])
            (stamps / "2027-01-01T010000Z.manifest.json").write_text(
                json.dumps({"files": rows[2:]}), encoding="utf-8")
            self.assertFalse(cw.decide(at("2027-01-01T02:00:00Z"), root)["stamp"])
            # Changed bytes after a stamp are pending again.
            (root / files[0]).write_bytes(b"changed")
            self.assertEqual(cw.decide(at("2027-01-01T02:00:00Z"), root)["unstamped"], [files[0]])

    def test_receipts_are_stamped_and_ordinary_days_never_stamp(self):
        relative = "data/confirmatory/full-engine-v2/attempts/2026-12-31.json"
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp), collected="2027-01-01T07:00:00Z")
            touch(root, relative)
            result = cw.decide(at("2027-01-01T08:00:00Z"), root)
            self.assertEqual(result["unstamped"], [relative])
            self.assertTrue(result["stamp"])
            touch(root, "data/confirmatory/full-engine-v2/attempts/2026-12-15.json")
            ordinary = cw.decide(at("2026-12-15T22:00:00Z"), root)
            self.assertEqual(ordinary["unstamped"], [])
            self.assertFalse(ordinary["stamp"])
            self.assertIsNone(ordinary["stamp_until"])

    def test_cli_writes_the_step_output_and_rejects_naive_clocks(self):
        # The window of the 15-Dec-2026 close has closed at this instant, so
        # the answer does not depend on the repository's current data.
        repository = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out"
            subprocess.run([sys.executable, str(repository / "scripts/close_watchdog.py"),
                            "--now", "2026-12-16T14:30:00Z", "--github-output", str(output)],
                           cwd=repository, check=True, capture_output=True)
            self.assertEqual(output.read_text(encoding="utf-8"), "dispatch=false\nstamp=false\n")
        with self.assertRaisesRegex(ValueError, "Timezone"):
            cw.main(["--now", "2026-12-31T22:00:00"])


if __name__ == "__main__":
    unittest.main()
