"""Market close watchdog decisions on synthetic clocks and files; no network."""
import contextlib
import hashlib
import io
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
        # Memorial Day is the last weekday of May 2027: the close before it is the cut.
        self.assertTrue(cw.month_end_candidate(date(2027, 5, 28)))
        self.assertFalse(cw.month_end_candidate(date(2027, 5, 31)))

    def test_the_hold_reaches_a_cut_followed_by_a_month_end_holiday(self):
        # 27 h before the 28-may-2027 close settles (16:30 New York, 20:30 UTC).
        until, reason = cw.hold_target(at("2027-05-27T17:31:00Z"), date(2027, 5, 26), False, False)
        self.assertEqual(until, at("2027-05-28T20:30:00Z"))
        self.assertEqual(reason, "month-end close settles within the hold horizon")
        self.assertIsNone(cw.hold_target(at("2027-05-27T17:29:00Z"), date(2027, 5, 26), False, False)[0])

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

    def test_a_session_still_missing_is_retried_until_the_open(self):
        # Yahoo published the 22-dic-2026 close only after two evening
        # collections. On a weekday the NYSE calendar lists as a session, a
        # collection that keeps the previous session is retried until the
        # dispatch deadline before the next open, not abandoned after 4 hours.
        for cut, previous in (("2026-12-22", "2026-12-21"), ("2026-12-31", "2026-12-30")):
            with self.subTest(cut=cut), tempfile.TemporaryDirectory() as tmp:
                settled = at(cut + "T21:30:00Z")
                root = repo(Path(tmp), collected=cut + "T21:50:00Z", price_as_of=previous)
                again = cw.decide(settled + timedelta(hours=3, minutes=17), root)
                self.assertTrue(again["dispatch"], again["reason"])
                self.assertIn("lacked the session", again["reason"])
                self.assertEqual(again["dispatch_can_capture"], cut == "2026-12-31")
                soon = cw.decide(settled + timedelta(minutes=40), root)
                self.assertFalse(soon["dispatch"], soon["reason"])
                self.assertIn("next run retries", soon["reason"])
                self.assertEqual(soon["hold"], cut == "2026-12-31")
                late = (settled + timedelta(hours=6)).isoformat()
                repo(root, collected=late, price_as_of=previous)
                morning = cw.decide(settled + timedelta(hours=13), root)
                self.assertTrue(morning["dispatch"], morning["reason"])
                self.assertFalse(morning["dispatch_can_capture"])
                closed = cw.decide(at(morning["dispatch_until"]) + timedelta(minutes=1), root)
                self.assertFalse(closed["dispatch"])

    def test_a_calendar_holiday_is_never_dispatched(self):
        # Christmas 2026 is a Friday without a session: no refresh at all.
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp), collected="2026-12-24T19:00:00Z", price_as_of="2026-12-24")
            result = cw.decide(at("2026-12-26T02:00:00Z"), root)
            self.assertFalse(result["dispatch"], result["reason"])
            self.assertIn("no session", result["reason"])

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
            self.assertEqual(output.read_text(encoding="utf-8"),
                             "dispatch=false\nstamp=false\nhold=false\n"
                             "follow_until=2026-12-16T15:15:00+00:00\nsleep_until=\n")
        with self.assertRaisesRegex(ValueError, "Timezone"):
            cw.main(["--now", "2026-12-31T22:00:00"])
        # An empty --sleep-until (no hold) returns at once.
        self.assertEqual(cw.main(["--sleep-until", ""]), 0)

    def test_hold_starts_hold_hours_before_a_month_end_close(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp), collected="2026-12-30T22:00:00Z", price_as_of="2026-12-30")
            touch(root, "data/forecasts/2026-12-30.json")
            settles = at("2026-12-31T21:30:00Z")
            early = cw.decide(settles - timedelta(hours=27, minutes=1), root)
            self.assertFalse(early["hold"], early["hold_reason"])
            self.assertEqual(early["sleep_until"], "")
            first = cw.decide(settles - timedelta(hours=27), root)
            self.assertTrue(first["hold"], first["hold_reason"])
            self.assertEqual(first["candidate_cut"], "2026-12-29")
            self.assertEqual(first["sleep_until"], "2026-12-30T19:20:00+00:00")
            last = cw.decide(at("2026-12-31T21:00:00Z"), root)
            self.assertTrue(last["hold"])
            self.assertEqual(last["sleep_until"], "2026-12-31T21:30:00+00:00")
            # Ordinary closes never hold, also the day after a month-end.
            for now in ("2026-12-15T22:00:00Z", "2027-01-04T22:00:00Z", "2026-12-24T12:00:00Z"):
                with self.subTest(now=now):
                    self.assertFalse(cw.decide(at(now), root)["hold"])

    def test_hold_after_a_month_end_close_only_while_something_is_left_to_dispatch(self):
        base = "data/confirmatory/full-engine-v2"
        files = (f"{base}/origins/2026-12-31.json.gz",
                 f"{base}/inputs/2026-12-31.market.json.gz",
                 f"{base}/inputs/2026-12-31.volatility.json.gz")
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp), collected="2026-12-31T12:00:00Z", price_as_of="2026-12-30")
            open_window = cw.decide(at("2026-12-31T21:31:00Z"), root)
            self.assertTrue(open_window["dispatch_can_capture"])
            self.assertTrue(open_window["hold"], open_window["hold_reason"])
            self.assertEqual(open_window["sleep_until"], "2026-12-31T21:51:00+00:00")
            self.assertEqual(open_window["follow_until"], "2026-12-31T22:16:00+00:00")
            # Captured, not yet stamped: hold until the stamp deadline.
            repo(root, collected="2026-12-31T21:35:00Z", price_as_of="2026-12-31")
            touch(root, "data/forecasts/2026-12-31.json")
            for relative in files:
                (root / relative).parent.mkdir(parents=True, exist_ok=True)
                (root / relative).write_bytes(relative.encode())
            captured = cw.decide(at("2026-12-31T22:00:00Z"), root)
            self.assertFalse(captured["dispatch"])
            self.assertTrue(captured["stamp"] and captured["hold"])
            late = cw.decide(at("2027-01-01T13:05:00Z"), root)
            self.assertFalse(late["stamp"] or late["hold"], late["hold_reason"])
            # Stamped: nothing is left, the chain stops.
            stamps = root / "data/timestamps"
            stamps.mkdir(parents=True)
            rows = [{"path": r, "sha256": hashlib.sha256(r.encode()).hexdigest()} for r in files]
            (stamps / "2026-12-31T220500Z.manifest.json").write_text(
                json.dumps({"files": rows}), encoding="utf-8")
            done = cw.decide(at("2026-12-31T22:10:00Z"), root)
            self.assertFalse(done["hold"], done["hold_reason"])
            self.assertEqual(done["sleep_until"], "")

    def test_a_month_end_session_still_missing_keeps_the_hold_until_the_stamp_deadline(self):
        # A provider without the 31-dic session at 21:00 New York: the
        # watchdog keeps dispatching and holding, and stops at the v3 stamp
        # deadline before the next open.
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(Path(tmp), collected="2027-01-01T01:40:00Z", price_as_of="2026-12-30")
            waiting = cw.decide(at("2027-01-01T02:00:00Z"), root)
            self.assertFalse(waiting["dispatch"], waiting["reason"])
            self.assertTrue(waiting["hold"], waiting["hold_reason"])
            result = cw.decide(at("2027-01-01T02:30:00Z"), root)
            self.assertTrue(result["dispatch"] and result["hold"], result["reason"])
            self.assertTrue(result["dispatch_can_capture"])
            done = cw.decide(at(result["stamp_until"]) + timedelta(minutes=1), root)
            self.assertFalse(done["hold"], done["hold_reason"])

    def test_one_scheduled_run_within_the_hold_horizon_reaches_the_cut_evening(self):
        # GitHub started about one of eight watchdog entries a day. Whenever
        # the first run lands in the 27 hours before the close settles, held
        # runs (each starting up to 2 minutes after the previous one ends)
        # reach a run that can still capture the cut evening.
        for cut in ("2026-12-31", "2027-01-29", "2027-04-30", "2027-07-30"):
            day = date.fromisoformat(cut)
            settles = datetime(day.year, day.month, day.day, 16, 30,
                               tzinfo=cw.NEW_YORK).astimezone(timezone.utc)
            with tempfile.TemporaryDirectory() as tmp:
                root = repo(Path(tmp), collected=cut + "T12:00:00Z")
                for minutes in range(0, 27 * 60 + 1, 10):
                    with self.subTest(cut=cut, minutes_before=minutes):
                        now, runs = settles - timedelta(minutes=minutes), 0
                        while True:
                            result = cw.decide(now, root)
                            if result["candidate_cut"] == cut and result["dispatch_can_capture"]:
                                break
                            self.assertTrue(result["hold"], result["hold_reason"])
                            now = at(result["sleep_until"]) + timedelta(minutes=2)
                            runs += 1
                        self.assertLess(now - settles, timedelta(minutes=3))
                        self.assertLessEqual(runs, 33)

    def test_time_budget_fits_the_job_timeout(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn(f"    timeout-minutes: {cw.JOB_TIMEOUT_MINUTES}\n", source)
        self.assertLess(cw.FOLLOW_MINUTES, cw.HOLD_SLEEP_MINUTES)
        self.assertLessEqual(cw.HOLD_SLEEP_MINUTES + 5, cw.JOB_TIMEOUT_MINUTES)
        self.assertLessEqual(cw.JOB_TIMEOUT_MINUTES, 60)
        clock = lambda: at("2026-12-31T12:00:00Z")
        slept = []
        self.assertEqual(cw.sleep_until(at("2026-12-31T20:00:00Z"), clock, slept.append),
                         cw.HOLD_SLEEP_MINUTES * 60)
        self.assertEqual(cw.sleep_until(at("2026-12-31T12:10:00Z"), clock, slept.append), 600)
        self.assertEqual(cw.sleep_until(at("2026-12-31T11:00:00Z"), clock, slept.append), 0)
        self.assertEqual(slept, [cw.HOLD_SLEEP_MINUTES * 60, 600])


def run(run_id, created, status="completed", conclusion="success",
        event="workflow_dispatch", actor=cw.BOT):
    return {"id": run_id, "created_at": created, "status": status, "conclusion": conclusion,
            "event": event, "triggering_actor": {"login": actor}}


class FakeClock:
    def __init__(self, start):
        self.now = at(start)

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += timedelta(seconds=seconds)


class WaitForRunTests(unittest.TestCase):
    since = at("2026-12-15T21:35:00Z")

    def test_only_runs_dispatched_by_the_workflow_token_after_the_dispatch_count(self):
        runs = [run(1, "2026-12-15T21:30:00Z"),
                run(2, "2026-12-15T21:35:05Z", event="workflow_run"),
                run(3, "2026-12-15T21:35:06Z", actor="someone"),
                run(5, "2026-12-15T21:35:09Z"),
                run(4, "2026-12-15T21:34:30Z")]
        self.assertEqual(cw.dispatched_run(runs, self.since)["id"], 4)
        self.assertEqual(cw.dispatched_run(runs[:4], self.since)["id"], 5)
        self.assertIsNone(cw.dispatched_run(runs[:3], self.since))

    def test_waits_for_the_run_to_appear_and_complete(self):
        clock, calls = FakeClock("2026-12-15T21:35:02Z"), []
        responses = [{"workflow_runs": []},
                     {"workflow_runs": [run(7, "2026-12-15T21:35:03Z", "queued", None)]},
                     run(7, "2026-12-15T21:35:03Z", "in_progress", None),
                     OSError("connection reset"),
                     run(7, "2026-12-15T21:35:03Z", "completed", "failure")]

        def fetch(path):
            calls.append(path)
            answer = responses.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        until = at("2026-12-15T22:20:00Z")
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(cw.wait_for_run(fetch, "refresh-data.yml", self.since, until,
                                             clock, clock.sleep), "failure")
        self.assertIn("GitHub API poll failed: connection reset", errors.getvalue())
        self.assertEqual(calls[0], "actions/workflows/refresh-data.yml/runs?event=workflow_dispatch&per_page=20")
        self.assertEqual(calls[2:], ["actions/runs/7"] * 3)
        self.assertEqual(clock(), at("2026-12-15T21:37:02Z"))

    def test_gives_up_at_the_deadline(self):
        until = at("2026-12-15T21:40:00Z")
        clock = FakeClock("2026-12-15T21:35:02Z")
        self.assertEqual(cw.wait_for_run(lambda path: {"workflow_runs": []}, "fund-review.yml",
                                         self.since, until, clock, clock.sleep), "missing")
        self.assertEqual(clock(), until)
        clock = FakeClock("2026-12-15T21:35:02Z")
        pending = run(8, "2026-12-15T21:35:04Z", "in_progress", None)
        fetch = lambda path: {"workflow_runs": [pending]} if "event=" in path else pending
        self.assertEqual(cw.wait_for_run(fetch, "fund-review.yml", self.since, until,
                                         clock, clock.sleep), "timeout")
        self.assertEqual(clock(), until)


if __name__ == "__main__":
    unittest.main()
