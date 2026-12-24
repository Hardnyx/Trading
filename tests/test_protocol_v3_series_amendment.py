"""The dated v3 amendment that fixes which months enter the series of each test."""
import hashlib
import inspect
import json
import unittest
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts import prospective_study_registry as registry
from scripts import v3_activation as activation
from scripts import v3_ranking_ic as ic
from tests.test_protocol_v3_ranking_amendment import field

ROOT = Path(__file__).resolve().parents[1]
AMENDMENT = ROOT / "docs/protocolo-confirmacion-integral-v3-enmienda-serie.json"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def close_utc(day):
    return datetime.combine(day, time(16), ZoneInfo("America/New_York")).astimezone(timezone.utc) \
        .strftime("%Y-%m-%dT%H:%M:%SZ")


class SeriesAmendmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.amendment = json.loads(AMENDMENT.read_text(encoding="utf-8"))
        cls.v3 = json.loads((ROOT / cls.amendment["amends"]["path"]).read_text(encoding="utf-8"))
        cls.superseded = json.loads((ROOT / cls.amendment["supersedes"]["path"]).read_text(encoding="utf-8"))

    def test_amends_v3_and_supersedes_one_field_of_the_return_amendment(self):
        self.assertEqual(self.amendment["schema"], "full-engine-registration-amendment-v1")
        self.assertEqual(self.amendment["amends"]["sha256"], digest(ROOT / self.amendment["amends"]["path"]))
        self.assertEqual(self.amendment["supersedes"]["sha256"], digest(ROOT / self.amendment["supersedes"]["path"]))
        self.assertIn("stage-2 cash flows", self.superseded[self.amendment["supersedes"]["field"]])
        self.assertFalse(self.amendment["post_hoc_changes_permitted"])
        self.assertEqual(self.amendment["corrections"], [])
        for kept in self.amendment["unchanged"]:
            if kept.endswith(".json"):
                self.assertTrue((ROOT / kept).exists(), kept)
            else:
                self.assertIsNotNone(field(self.v3, kept), kept)
        self.assertEqual(set(self.amendment["rule"]), {"ranking_ic:21", "net_economic_value:21"})

    def test_quotes_the_frozen_blocker_and_first_eligible_origin_verbatim(self):
        for key in ("inherited_blocker", "inherited_first_eligible_origin"):
            quoted = self.amendment[key]
            source = json.loads((ROOT / quoted["path"]).read_text(encoding="utf-8"))
            self.assertEqual(field(source, quoted["field"]), quoted["text"], key)
        self.assertIn(self.amendment["inherited_blocker"]["text"], activation.BLOCKERS)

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

    def test_the_code_drops_the_account_cash_flows_only_from_the_ranking_series(self):
        self.assertEqual(list(inspect.signature(ic.series_eligibility).parameters), ["activation", "capture"])
        self.assertNotIn("cashflows_ready", inspect.getsource(ic.origin_ranking))
        source = (ROOT / "scripts/v3_activation.py").read_text(encoding="utf-8")
        self.assertIn("docs/protocolo-confirmacion-integral-v3-enmienda-serie.json", source)
        self.assertIn("an origin enters ranking_ic:21 when", source)
        self.assertIn("its account enters net_economic_value:21 when, in", source)
        self.assertIn("for ranking_ic:21, the dividends of its realized return",
                      activation.BLOCKERS[self.amendment["inherited_blocker"]["text"]])
        for path in self.amendment["implementation"]:
            self.assertTrue((ROOT / path).exists(), path)

    def test_the_measured_counts_are_consistent(self):
        m = self.amendment["measured_before_registration"]
        for key in ("holding_a_fund_whose_only_source_is_the_ishares_reader",
                    "holding_a_fund_without_a_registered_issuer_source",
                    "holding_a_stock_without_a_dated_declaration_on_any_probed_route"):
            self.assertLessEqual(m[key], m["proposals"], key)
        self.assertEqual(m["stocks_without_a_dated_declaration_on_any_probed_route"],
                         ["C", "CMCSA", "HON", "NKE", "TFC", "USB"])
        self.assertIn("no capture and no outcome", m["inputs"])


if __name__ == "__main__":
    unittest.main()
