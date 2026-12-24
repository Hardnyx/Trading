"""The dated v3 amendment that fixes which stocks ranking_ic:21 ranks and with which scores."""
import gzip
import hashlib
import json
import re
import unittest
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts import exchange_calendar as calendar
from scripts import prospective_study_registry as registry
from scripts import v3_admission as va

ROOT = Path(__file__).resolve().parents[1]
AMENDMENT = ROOT / "docs/protocolo-confirmacion-integral-v3-enmienda-orden.json"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def field(document, dotted):
    value = document
    for part in re.findall(r"[^.\[\]]+", dotted):
        value = value[int(part)] if part.isdigit() else value[part]
    return value


def close_utc(day):
    return datetime.combine(day, time(16), ZoneInfo("America/New_York")).astimezone(timezone.utc) \
        .strftime("%Y-%m-%dT%H:%M:%SZ")


class RankingAmendmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.amendment = json.loads(AMENDMENT.read_text(encoding="utf-8"))
        cls.v3 = json.loads((ROOT / cls.amendment["amends"]["path"]).read_text(encoding="utf-8"))

    def origins(self):
        folder = ROOT / va.CAPTURES / "origins"
        return [json.loads(gzip.decompress(p.read_bytes())) for p in sorted(folder.glob("*.json.gz"))] \
            if folder.exists() else []

    def test_amends_the_registered_v3_contract_without_changing_it(self):
        self.assertEqual(self.amendment["schema"], "full-engine-registration-amendment-v1")
        self.assertEqual(self.amendment["amends"]["sha256"], digest(ROOT / self.amendment["amends"]["path"]))
        self.assertFalse(self.amendment["post_hoc_changes_permitted"])
        self.assertEqual(self.amendment["corrections"], [])
        for kept in self.amendment["unchanged"]:
            if kept.endswith(".json"):
                self.assertTrue((ROOT / kept).exists(), kept)
            else:
                self.assertIsNotNone(field(self.v3, kept), kept)
        for key in ("id", "null_hypothesis", "method", "alpha", "material_threshold", "claim_rule"):
            self.assertIn("confirmatory_test." + key, self.amendment["unchanged"])
        self.assertEqual(self.v3["confirmatory_test"]["id"], "ranking_ic:21")

    def test_quotes_the_inherited_effect_candidate_and_reference_verbatim(self):
        for key in ("inherited_effect", "inherited_candidate", "inherited_reference", "inherited_intersection"):
            quoted = self.amendment[key]
            source = json.loads((ROOT / quoted["path"]).read_text(encoding="utf-8"))
            self.assertEqual(field(source, quoted["field"]), quoted["text"], key)
        self.assertIn("same eligible instruments per origin", self.amendment["inherited_effect"]["text"])

    def test_registered_before_any_origin_and_while_collection_is_closed(self):
        day = self.amendment["registration_day_utc"]
        self.assertEqual(self.amendment["state_at_registration"],
                         {"monthly_origins_captured": 0, "eligible_origins": 0, "confirmatory_outcomes_read": 0,
                          "confirmatory_collection_open": False})
        self.assertFalse(self.v3["activation"]["confirmatory_collection_open"])
        for origin in self.origins():
            self.assertGreater(origin["cut"], day)

    def test_override_ends_at_the_first_possible_cut_and_the_open_rule_before_its_next_session(self):
        day = date.fromisoformat(self.amendment["registration_day_utc"]) + timedelta(days=1)
        while not registry.month_end_session(day):
            day += timedelta(days=1)
        self.assertEqual(day.isoformat(), "2026-12-31")
        self.assertEqual(self.amendment["owner_override_until_utc"], close_utc(day))
        following = date.fromisoformat(calendar.session_after(day, 1))
        self.assertEqual(following.isoformat(), "2027-01-04")
        self.assertEqual(self.amendment["not_fixed_here"]["deadline_utc"], close_utc(following))
        for origin in self.origins():
            self.assertGreaterEqual(origin["cut"], day.isoformat())

    def test_the_code_seals_the_registered_scores_under_one_schema(self):
        capture = (ROOT / "scripts/capture_full_engine_origin.mjs").read_text(encoding="utf-8")
        self.assertIn(f"export const SIGNALS_SCHEMA='{registry.STOCK_SIGNALS_SCHEMA}';", capture)
        self.assertIn("buildReturnAnchors(stocks,settings,x.valuationOverrides,x.anchorUniverse)", capture)
        self.assertIn("a.forecast.effectiveBaseEPS", capture)
        self.assertIn("expected_return:a.fundamental?a.annual:null", capture)
        self.assertIn("signals_sha256", va.REQUIRED_EVIDENCE)
        self.assertTrue(self.amendment["engine_score"].startswith("expected_return:"))
        self.assertTrue(self.amendment["benchmark_score"].startswith("earnings_yield:"))
        for path in self.amendment["implementation"]:
            self.assertTrue((ROOT / path).exists(), path)

    def test_the_rehearsed_counts_are_consistent(self):
        m = self.amendment["measured_before_registration"]
        self.assertLessEqual(m["simulated_stocks"], m["with_both_scores"])
        self.assertLessEqual(m["with_both_scores"], m["eligible_stocks"])
        self.assertLessEqual(m["eligible_stocks"], m["stocks_in_snapshot"])
        self.assertEqual(m["simulated_anchors_reproduced"], f"{m['simulated_stocks']} of {m['simulated_stocks']}, byte for byte")


if __name__ == "__main__":
    unittest.main()
