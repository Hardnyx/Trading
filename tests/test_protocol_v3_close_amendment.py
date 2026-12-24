"""The dated v3 amendment that adds a second source for the s21 close of ranking_ic:21."""
import hashlib
import inspect
import json
import unittest
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts import exchange_calendar as calendar
from scripts import prospective_study_registry as registry
from scripts import v3_activation as activation
from scripts import v3_admission as va
from scripts import v3_ranking_ic as ic
from tests.test_protocol_v3_ranking_amendment import field

ROOT = Path(__file__).resolve().parents[1]
AMENDMENT = ROOT / "docs/protocolo-confirmacion-integral-v3-enmienda-cierre.json"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def close_utc(day):
    return datetime.combine(day, time(16), ZoneInfo("America/New_York")).astimezone(timezone.utc) \
        .strftime("%Y-%m-%dT%H:%M:%SZ")


class CloseAmendmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.amendment = json.loads(AMENDMENT.read_text(encoding="utf-8"))
        cls.v3 = json.loads((ROOT / cls.amendment["amends"]["path"]).read_text(encoding="utf-8"))
        cls.superseded = json.loads((ROOT / cls.amendment["supersedes"]["path"]).read_text(encoding="utf-8"))

    def test_amends_v3_and_supersedes_named_fields_of_the_return_amendment(self):
        a = self.amendment
        self.assertEqual(a["schema"], "full-engine-registration-amendment-v1")
        self.assertEqual(a["amends"]["sha256"], digest(ROOT / a["amends"]["path"]))
        self.assertEqual(a["supersedes"]["sha256"], digest(ROOT / a["supersedes"]["path"]))
        self.assertFalse(a["post_hoc_changes_permitted"])
        self.assertEqual(a["corrections"], [])
        for kept in a["unchanged"]:
            if kept.endswith(".json"):
                self.assertTrue((ROOT / kept).exists(), kept)
            else:
                self.assertIsNotNone(field(self.v3, kept), kept)
        replaced, kept = a["supersedes"]["fields"], a["unchanged_in_superseded"]
        for name in replaced + kept:
            self.assertIsNotNone(field(self.superseded, name), name)
        self.assertFalse(set(replaced) & set(kept))
        # No part of the realized return or of its timing is dropped without being named.
        for group in ("realized_return", "timing"):
            named = {n.split(".", 1)[1] for n in replaced + kept if n.startswith(group + ".")}
            self.assertEqual(named, set(self.superseded[group]), group)
        self.assertEqual(set(a["rule"]), {"P21", "missing_data", "decided_after", "timing_rule", "records"})

    def test_quotes_the_superseded_texts_and_the_rejected_alternative_verbatim(self):
        for key in ("inherited_P21", "inherited_missing_data", "inherited_decided_after", "inherited_timing_rule",
                    "inherited_rejected_alternative"):
            quoted = self.amendment[key]
            self.assertEqual(quoted["path"], self.amendment["supersedes"]["path"], key)
            self.assertEqual(field(self.superseded, quoted["field"]), quoted["text"], key)
        self.assertIn("the s21 close of any later collection",
                      self.amendment["inherited_rejected_alternative"]["text"]["rule"])
        # The first source and its publication rule are kept word for word.
        self.assertIn("exactly as the superseded P21 fixes it", self.amendment["rule"]["P21"])

    def test_registered_before_any_origin_with_the_override_ending_at_the_first_possible_cut(self):
        self.assertEqual(self.amendment["state_at_registration"],
                         {"monthly_origins_captured": 0, "eligible_origins": 0, "confirmatory_outcomes_read": 0,
                          "confirmatory_collection_open": False})
        self.assertEqual(self.amendment["registration_day_utc"], self.superseded["registration_day_utc"])
        day = date.fromisoformat(self.amendment["registration_day_utc"]) + timedelta(days=1)
        while not registry.month_end_session(day):
            day += timedelta(days=1)
        self.assertEqual(self.amendment["owner_override_until_utc"], close_utc(day))
        self.assertFalse((ROOT / activation.RECORD).exists() and
                         json.loads((ROOT / activation.RECORD).read_text())["recorded_day_utc"]
                         < self.amendment["registration_day_utc"])
        # Registered before the first s21 close of any origin exists.
        self.assertLess(self.amendment["registration_day_utc"], self.amendment["first_origins"][0]["s21"])

    def test_the_registered_dates_are_the_code(self):
        for row in self.amendment["first_origins"]:
            s21, after, cut2, decided = ic.decision_day(row["cut"])
            self.assertEqual((row["s21"], row["observe_after"], row["fallback_cut"], row["decided_after"]),
                             (s21, after.isoformat(), cut2, decided.isoformat()))
            self.assertEqual(s21, calendar.session_after(row["cut"], ic.HORIZON_SESSIONS))
            self.assertEqual(cut2, va.month_end_cut(int(s21[:4]), int(s21[5:7])).isoformat())
            self.assertGreaterEqual(cut2, s21)
            self.assertEqual(va.earliest_open_utc(cut2).strftime("%Y-%m-%dT%H:%M:%SZ"), row["stamp_deadline_utc"])
            self.assertEqual(row["first_computed"], (decided + timedelta(days=1)).isoformat())
        self.assertEqual([r["cut"] for r in self.amendment["first_origins"]],
                         [r["cut"] for r in self.superseded["timing"]["first_origins"]])
        self.assertIn(f"observe_after plus {ic.DECISION_DAYS} calendar days", self.amendment["rule"]["decided_after"])
        self.assertIn("earliest_open_utc", self.amendment["rule"]["decided_after"])

    def test_the_code_reads_the_second_source_only_where_the_first_is_missing(self):
        source = inspect.getsource(ic.origin_ranking)
        self.assertIn("decision_day(cut)", source)
        self.assertIn("fallback_market(root, cut2, decisive)", source)
        self.assertLess(source.index('"first-published-s21-snapshot"'), source.index("history_close("))
        self.assertIn("va.admit_origin(", inspect.getsource(ic.fallback_market))
        self.assertIn("docs/protocolo-confirmacion-integral-v3-enmienda-cierre.json", inspect.getsource(ic))
        for path in self.amendment["implementation"]:
            self.assertTrue((ROOT / path).exists(), path)

    def test_the_measured_counts_are_consistent(self):
        m = self.amendment["measured_before_registration"]
        sessions = calendar.sessions("2026-10-26", "2026-12-23")
        self.assertEqual(m["sessions"], len(sessions))
        self.assertEqual(m["sessions_without"], sorted(set(m["sessions_without"])))
        self.assertTrue(set(m["sessions_without"]) <= set(sessions))
        self.assertEqual(m["sessions_with_an_eligible_snapshot"] + len(m["sessions_without"]), m["sessions"])
        # 26-oct, with its 100 stocks, is the only eligible session before the 160-stock universe.
        self.assertNotIn("2026-10-26", m["sessions_without"])
        self.assertEqual(m["eligible_sessions_since_2026_10_27"], m["sessions_with_an_eligible_snapshot"] - 1)
        self.assertEqual(m["stock_sessions_in_eligible_snapshots_since_the_160_stock_universe"],
                         160 * m["eligible_sessions_since_2026_10_27"])
        self.assertEqual(m["without_a_same_day_close"], 2 * 14)
        self.assertEqual(m["stock_sessions_with_both_closes"],
                         m["stocks_on_2026_10_26"] + m["stock_sessions_in_eligible_snapshots_since_the_160_stock_universe"]
                         - m["without_a_same_day_close"])
        self.assertEqual(m["stock_sessions_with_both_closes"] - m["identical"], 2)
        self.assertGreaterEqual(m["eligible_snapshots"], m["sessions_with_an_eligible_snapshot"])
        self.assertEqual(m["eligible_snapshots_first_committed_after_the_next_open"], 0)
        self.assertEqual(m["splits_in_the_window"], 0)
        self.assertIn("no realized return or IC was computed", m["inputs"])


if __name__ == "__main__":
    unittest.main()
