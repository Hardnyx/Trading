"""NYSE sessions from the published holiday rule; synthetic sources, no network."""
import hashlib
import io
import json
import subprocess
import tempfile
import unittest
from datetime import date
from pathlib import Path

from scripts import exchange_calendar as cal

# Holidays NYSE published for 2026 and 2027 (nyse.com hours and calendars page,
# read once on 13-dec-2026; the page itself is not fetched by any script).
PUBLISHED = {
    2026: ["2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03",
           "2026-09-07", "2026-11-26", "2026-12-25"],
    2027: ["2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18", "2027-07-05",
           "2027-09-06", "2027-11-25", "2027-12-24"],
}
# Weekdays without an SPY close from 2022 to 11-dec-2026 in the market file of
# 13-dec-2026; 2025-01-09 is the unscheduled closure listed in the module.
OBSERVED_CLOSED = {
    2022: ["2022-01-17", "2022-02-21", "2022-04-15", "2022-05-30", "2022-06-20", "2022-07-04", "2022-09-05",
           "2022-11-24", "2022-12-26"],
    2023: ["2023-01-02", "2023-01-16", "2023-02-20", "2023-04-07", "2023-05-29", "2023-06-19", "2023-07-04",
           "2023-09-04", "2023-11-23", "2023-12-25"],
    2024: ["2024-01-01", "2024-01-15", "2024-02-19", "2024-03-29", "2024-05-27", "2024-06-19", "2024-07-04",
           "2024-09-02", "2024-11-28", "2024-12-25"],
    2025: ["2025-01-01", "2025-01-09", "2025-01-20", "2025-02-17", "2025-04-18", "2025-05-26", "2025-06-19",
           "2025-07-04", "2025-09-01", "2025-11-27", "2025-12-25"],
}


def official_text(statements=cal.RULE_STATEMENTS):
    body = " ".join(s.replace("'", "&#39;") for s in statements)
    return f"<html><body><pre>Notice. {body} Other text.</pre></body></html>".encode()


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class CalendarTests(unittest.TestCase):
    def test_rule_reproduces_the_exchange_published_holidays(self):
        for year, days in PUBLISHED.items():
            with self.subTest(year=year):
                self.assertEqual(sorted(d.isoformat() for d in cal.closed_days(year)), days)
        # New Year's Day 2028 falls on a Saturday: 31-dec-2027 ends the year and stays open.
        self.assertNotIn(date(2027, 12, 31), cal.closed_days(2027))
        self.assertNotIn(date(2028, 1, 1), cal.closed_days(2028))

    def test_rule_reproduces_every_observed_closure_since_2022(self):
        for year, days in OBSERVED_CLOSED.items():
            with self.subTest(year=year):
                weekdays = sorted(d.isoformat() for d in cal.closed_days(year) if d.weekday() < 5)
                self.assertEqual(weekdays, days)
        with self.assertRaises(ValueError):
            cal.closed_days(2021)  # Juneteenth was added for 2022

    def test_sessions_and_horizons(self):
        self.assertEqual(cal.session_after("2026-12-31", 21), "2027-02-02")
        self.assertEqual(cal.session_after("2026-11-30", 21), "2026-12-30")
        days = cal.sessions("2026-12-24", "2027-01-05")
        self.assertEqual(days, ["2026-12-24", "2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31",
                                "2027-01-04", "2027-01-05"])
        self.assertEqual(cal.easter(2027), date(2027, 3, 28))
        self.assertEqual(cal.easter(2038), date(2038, 4, 25))

    def test_month_end_cut_is_the_last_rule_session_of_each_month(self):
        self.assertEqual(cal.month_end_cut(2026, 12), date(2026, 12, 31))  # 1-jan-2027 is next month
        self.assertEqual(cal.month_end_cut(2027, 5), date(2027, 5, 28))    # Memorial Day on 31-may
        self.assertEqual(cal.month_end_cut(2029, 3), date(2029, 3, 29))    # Good Friday on 30-mar
        self.assertEqual(cal.month_end_cut(2024, 3), date(2024, 3, 28))    # observed: no SPY close on 29-mar
        self.assertEqual(cal.month_end_cut(2027, 12), date(2027, 12, 31))  # stays open before a Saturday 1-jan
        self.assertFalse(cal.month_end_session(date(2027, 5, 31)))
        self.assertFalse(cal.month_end_session(date(2027, 1, 30)))
        # The listed unscheduled closure is outside the rule, as in the capture code.
        self.assertNotIn(date(2025, 1, 9), cal.rule_closed_days(2025))
        self.assertIn(date(2025, 1, 9), cal.closed_days(2025))

    def test_the_capture_code_takes_the_same_month_end_cuts(self):
        # monthEndSession in the cohort's capture code against this module, 2022-2060.
        cuts = [cal.month_end_cut(year, month).isoformat() for year in range(2022, 2061) for month in range(1, 13)]
        script = ("const {monthEndSession}=await import(process.argv[1]);const out=[];"
                  "for(let t=Date.UTC(2022,0,1);t<=Date.UTC(2060,11,31);t+=86400000){"
                  "const d=new Date(t).toISOString().slice(0,10);if(monthEndSession(d))out.push(d);}"
                  "console.log(JSON.stringify(out));")
        module = (Path(cal.ROOT) / "scripts/capture_full_engine_origin.mjs").as_uri()
        run = subprocess.run(["node", "--input-type=module", "-e", script, module], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), cuts)

    def test_source_must_state_the_rule_and_is_stored_by_hash(self):
        self.assertTrue(cal.check_source(official_text()))
        with self.assertRaises(ValueError):
            cal.check_source(official_text(cal.RULE_STATEMENTS[:2]))
        raw = official_text()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = cal.fetch(root, "2026-12-13T08:00:00+00:00", opener=lambda request, timeout: Response(raw))
            self.assertEqual(result["source_sha256"], hashlib.sha256(raw).hexdigest())
            self.assertEqual(cal.verify(root)["observed_at"], "2026-12-13T08:00:00+00:00")
            evidence = cal.session_evidence("2026-12-31", 21, root)
            self.assertEqual(evidence["schema"], "verified-us-exchange-sessions-v1")
            self.assertTrue(evidence["original_source_verified"])
            self.assertEqual((evidence["sessions"][0], evidence["sessions"][-1], len(evidence["sessions"])),
                             ("2026-12-31", "2027-02-02", 22))
            with self.assertRaises(ValueError):
                cal.session_evidence("2026-12-25", 21, root)  # a holiday is not a cut session
            (root / result["stored"]).write_bytes(raw + b" ")
            with self.assertRaises(ValueError):
                cal.verify(root)

    def test_stored_official_text_verifies(self):
        record = json.loads((Path(cal.ROOT) / cal.SOURCES / "rule.json").read_text(encoding="utf-8"))
        self.assertEqual(record["source_url"], cal.SOURCE_URL)
        self.assertEqual(cal.verify()["source_sha256"], record["source_sha256"])


if __name__ == "__main__":
    unittest.main()
