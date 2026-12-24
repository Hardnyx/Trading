"""The dated v3 amendment that fixes the realized return ranked by ranking_ic:21."""
import gzip
import hashlib
import json
import math
import unittest
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts import exchange_calendar as calendar
from scripts import prospective_study_registry as registry
from scripts import v3_admission as va
from scripts import v3_ranking_ic as ic
from tests.test_protocol_v3_ranking_amendment import field

ROOT = Path(__file__).resolve().parents[1]
AMENDMENT = ROOT / "docs/protocolo-confirmacion-integral-v3-enmienda-rendimiento.json"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def close_utc(day):
    return datetime.combine(day, time(16), ZoneInfo("America/New_York")).astimezone(timezone.utc) \
        .strftime("%Y-%m-%dT%H:%M:%SZ")


class ReturnAmendmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.amendment = json.loads(AMENDMENT.read_text(encoding="utf-8"))
        cls.v3 = json.loads((ROOT / cls.amendment["amends"]["path"]).read_text(encoding="utf-8"))
        cls.order = json.loads((ROOT / cls.amendment["completes"]["path"]).read_text(encoding="utf-8"))

    def origins(self):
        folder = ROOT / va.CAPTURES / "origins"
        return [json.loads(gzip.decompress(p.read_bytes())) for p in sorted(folder.glob("*.json.gz"))] \
            if folder.exists() else []

    def test_amends_v3_and_completes_the_order_amendment_without_changing_either(self):
        self.assertEqual(self.amendment["schema"], "full-engine-registration-amendment-v1")
        self.assertEqual(self.amendment["amends"]["sha256"], digest(ROOT / self.amendment["amends"]["path"]))
        self.assertEqual(self.amendment["completes"]["sha256"], digest(ROOT / self.amendment["completes"]["path"]))
        self.assertEqual(self.amendment["completes"]["field"], "not_fixed_here")
        self.assertIn("realized 21-session total return", self.order["not_fixed_here"]["what"])
        self.assertFalse(self.amendment["post_hoc_changes_permitted"])
        self.assertEqual(self.amendment["corrections"], [])
        for kept in self.amendment["unchanged"]:
            if kept.endswith(".json"):
                self.assertTrue((ROOT / kept).exists(), kept)
            else:
                self.assertIsNotNone(field(self.v3, kept), kept)
        self.assertIn("confirmatory_test", self.amendment["unchanged"])
        self.assertIn(self.amendment["completes"]["path"], self.amendment["unchanged"])

    def test_quotes_the_inherited_target_candidate_maturity_and_intersection_verbatim(self):
        for key in ("inherited_target", "inherited_candidate", "inherited_maturity", "inherited_intersection"):
            quoted = self.amendment[key]
            source = json.loads((ROOT / quoted["path"]).read_text(encoding="utf-8"))
            self.assertEqual(field(source, quoted["field"]), quoted["text"], key)
        self.assertIn("arithmetic total return in USD including distributions",
                      self.amendment["inherited_target"]["text"])

    def test_registered_before_any_origin_with_the_override_ending_at_the_first_possible_cut(self):
        self.assertEqual(self.amendment["state_at_registration"],
                         {"monthly_origins_captured": 0, "eligible_origins": 0, "confirmatory_outcomes_read": 0,
                          "confirmatory_collection_open": False})
        self.assertEqual(self.amendment["registration_day_utc"], self.order["registration_day_utc"])
        day = date.fromisoformat(self.amendment["registration_day_utc"]) + timedelta(days=1)
        while not registry.month_end_session(day):
            day += timedelta(days=1)
        self.assertEqual(self.amendment["owner_override_until_utc"], close_utc(day))
        # Registered before the deadline the order amendment set for this rule.
        deadline = datetime.fromisoformat(self.order["not_fixed_here"]["deadline_utc"].replace("Z", "+00:00"))
        registered = datetime.combine(date.fromisoformat(self.amendment["registration_day_utc"]) + timedelta(days=1),
                                      time(0), timezone.utc)
        self.assertLess(registered, deadline)
        for origin in self.origins():
            self.assertGreaterEqual(origin["cut"], day.isoformat())

    def test_the_registered_dates_follow_the_calendar_and_their_superseding_rule(self):
        self.assertEqual(ic.HORIZON_SESSIONS, 21)
        self.assertEqual(ic.MINIMUM_STOCKS, 10)
        self.assertEqual(ic.EXTREME_LOG_RETURN, math.log(2))
        self.assertEqual(va.INDEX_LEAD_DAYS, 4)
        for row in self.amendment["timing"]["first_origins"]:
            cut = row["cut"]
            after = va.observe_after(cut)
            self.assertEqual(row["s21"], calendar.session_after(cut, 21))
            self.assertEqual(row["observe_after"], after.isoformat())
            self.assertEqual(row["index_reaches"], (after + timedelta(days=va.INDEX_LEAD_DAYS)).isoformat())
            self.assertEqual(row["decided_after"], (after + timedelta(days=ic.DECISION_DAYS)).isoformat())
            # The close amendment of the same day keeps this date as a lower bound of the decision day.
            self.assertGreaterEqual(ic.decision_day(cut)[3].isoformat(), row["decided_after"])
            self.assertEqual(va.month_end_cut(int(cut[:4]), int(cut[5:7])).isoformat(), cut)
        self.assertIn(f"plus {ic.DECISION_DAYS} calendar days", self.amendment["timing"]["decided_after"])
        close = json.loads((ROOT / "docs/protocolo-confirmacion-integral-v3-enmienda-cierre.json")
                           .read_text(encoding="utf-8"))
        self.assertEqual(close["supersedes"]["sha256"], digest(AMENDMENT))
        self.assertTrue({"timing.decided_after", "timing.rule", "timing.first_origins"}
                        <= set(close["supersedes"]["fields"]))
        self.assertEqual(self.amendment["timing"]["first_origins"][1]["cut"], "2027-01-29")

    def test_the_formula_and_its_bounds_are_the_code(self):
        r = self.amendment["realized_return"]
        self.assertEqual(r["formula"], "R = (S21 * P21 + Sobs * D) / P0 - 1")
        # One 2-for-1 split between the ex-date and s21 and none afterwards: S21 = Sobs = 2.
        self.assertAlmostEqual(ic.total_return(100, 51, [("2027-01-05", .25)], [("2027-01-15", 2.0)],
                                               "2026-12-31", "2027-02-02", "2027-02-17"), (2 * 51 + 2 * .25) / 100 - 1)
        self.assertAlmostEqual(ic.total_return(100, 100, [("2026-12-31", 1), ("2027-02-02", .5)], [],
                                               "2026-12-31", "2027-02-02", "2027-02-17"), .005)
        self.assertIn("selectFirstPublishedCloses", r["P21"])
        self.assertIn("stock_index of scripts/v3_admission.py", r["D"])
        for path in self.amendment["implementation"]:
            self.assertTrue((ROOT / path).exists(), path)

    def test_the_measured_counts_are_consistent(self):
        m = self.amendment["measured_before_registration"]
        self.assertLessEqual(m["complete_usd_index_from_2021_12_27"], m["stocks"])
        self.assertLessEqual(m["stocks_with_an_ex_date_in_the_last_year"], m["stocks"])
        self.assertIn("no realized return or IC was computed", m["inputs"])


if __name__ == "__main__":
    unittest.main()
