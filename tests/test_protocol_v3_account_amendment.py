"""The dated v3 amendment that fixes how the harm-monitor account is formed."""
import gzip
import hashlib
import json
import re
import unittest
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts import prospective_study_registry as registry
from scripts import v3_admission as va
from scripts import v3_cashflow_evidence as evidence

ROOT = Path(__file__).resolve().parents[1]
AMENDMENT = ROOT / "docs/protocolo-confirmacion-integral-v3-enmienda-cuenta.json"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def field(document, dotted):
    value = document
    for part in re.findall(r"[^.\[\]]+", dotted):
        value = value[int(part)] if part.isdigit() else value[part]
    return value


class AccountAmendmentTests(unittest.TestCase):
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
        self.assertFalse(self.v3["post_hoc_changes_permitted"])
        self.assertEqual(self.amendment["corrections"], [])
        for kept in self.amendment["unchanged"]:
            if kept.endswith(".json"):
                self.assertTrue((ROOT / kept).exists(), kept)
            else:
                self.assertIsNotNone(field(self.v3, kept), kept)
        for key in ("id", "effect", "null_hypothesis", "method", "schedule", "alpha_per_look",
                    "action_if_rejected"):
            self.assertIn("harm_monitor." + key, self.amendment["unchanged"])

    def test_quotes_the_inherited_candidate_and_reference_verbatim(self):
        for key in ("inherited_candidate", "inherited_reference", "inherited_missing_data"):
            quoted = self.amendment[key]
            source = json.loads((ROOT / quoted["path"]).read_text(encoding="utf-8"))
            self.assertEqual(field(source, quoted["field"]), quoted["text"], key)
        self.assertIn("beta-matched SPY plus cash reference", self.v3["harm_monitor"]["effect"])

    def test_registered_before_any_origin_and_while_collection_is_closed(self):
        day = self.amendment["registration_day_utc"]
        self.assertEqual(self.amendment["state_at_registration"],
                         {"monthly_origins_captured": 0, "eligible_origins": 0, "confirmatory_outcomes_read": 0,
                          "confirmatory_collection_open": False})
        self.assertFalse(self.v3["activation"]["confirmatory_collection_open"])
        for origin in self.origins():
            self.assertGreater(origin["cut"], day)

    def test_the_owner_override_ends_at_the_close_of_the_first_possible_cut(self):
        day = date.fromisoformat(self.amendment["registration_day_utc"]) + timedelta(days=1)
        while not registry.month_end_session(day):
            day += timedelta(days=1)
        close = datetime.combine(day, time(16), ZoneInfo("America/New_York")).astimezone(timezone.utc)
        self.assertEqual(self.amendment["owner_override_until_utc"], close.strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.assertEqual(day.isoformat(), "2026-12-31")
        # No price after any captured cut can have informed the rule.
        for origin in self.origins():
            self.assertGreaterEqual(origin["cut"], day.isoformat())

    def test_the_code_uses_the_registered_window_and_beta_constants(self):
        bridge = (ROOT / "scripts/forward_account_bridge.mjs").read_text(encoding="utf-8")
        self.assertIn("const HORIZON=21,TRAILING=252,MIN_ALIGNED=126;", bridge)
        self.assertEqual(self.v3["harm_monitor"]["id"], "net_economic_value:21")
        reference = self.amendment["inherited_reference"]["text"]
        self.assertIn("trailing 252 sessions", reference)
        self.assertIn("minimum 126 aligned returns", reference)
        self.assertIn("s21", self.amendment["account_formation"]["window"])
        for path in self.amendment["implementation"]:
            self.assertTrue((ROOT / path).exists(), path)

    def test_records_are_one_immutable_set_per_origin(self):
        records = self.amendment["records"]
        self.assertEqual(records["cash_flows"], f"{evidence.OUTPUT}/<cut>/<SYMBOL>.json")
        self.assertEqual(records["sessions"], f"{evidence.SESSIONS}/<cut>.json")
        bridge = (ROOT / "scripts/forward_account_bridge.mjs").read_text(encoding="utf-8")
        self.assertIn("resolve(root,BASE,'exchange-sessions',cut+'.json')", bridge)
        self.assertIn("resolve(root,BASE,'cashflow-evidence',cut,symbol+'.json')", bridge)


if __name__ == "__main__":
    unittest.main()
