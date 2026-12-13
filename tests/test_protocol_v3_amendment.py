"""The dated v3 amendment for stock cash flows: v3 untouched, rules pinned, code in step."""
import gzip
import hashlib
import json
import unittest
from datetime import date
from pathlib import Path

from scripts import sec_dividend_declarations as sec
from scripts import sec_dividend_rules as rules
from scripts import v3_admission as va

ROOT = Path(__file__).resolve().parents[1]
AMENDMENT = ROOT / "docs/protocolo-confirmacion-integral-v3-enmienda-flujos.json"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class AmendmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.amendment = json.loads(AMENDMENT.read_text(encoding="utf-8"))
        cls.v3 = json.loads((ROOT / cls.amendment["amends"]["path"]).read_text(encoding="utf-8"))

    def test_amends_the_registered_v3_contract_without_changing_it(self):
        self.assertEqual(self.amendment["amends"]["sha256"], digest(ROOT / self.amendment["amends"]["path"]))
        self.assertFalse(self.amendment["post_hoc_changes_permitted"])
        self.assertFalse(self.v3["post_hoc_changes_permitted"])
        for kept in ("confirmatory_test", "harm_monitor", "sampling", "economic_effect_thresholds", "activation"):
            self.assertIn(kept, self.amendment["unchanged"])

    def test_registered_before_any_origin_and_while_collection_is_closed(self):
        day = self.amendment["registration_day_utc"]
        self.assertEqual(self.amendment["state_at_registration"],
                         {"monthly_origins_captured": 0, "eligible_origins": 0, "confirmatory_outcomes_read": 0,
                          "confirmatory_collection_open": False})
        self.assertFalse(self.v3["activation"]["confirmatory_collection_open"])
        origins = ROOT / va.CAPTURES / "origins"
        for path in sorted(origins.glob("*.json.gz")) if origins.exists() else []:
            cut = json.loads(gzip.decompress(path.read_bytes()))["cut"]
            self.assertGreater(cut, day, path.name)

    def test_rules_registry_is_append_only_and_pins_every_file(self):
        registry = self.amendment["rules_registry"]
        days = [r["registered_day_utc"] for r in registry]
        self.assertEqual(days, sorted(days))
        self.assertEqual(len({r["version"] for r in registry}), len(registry))
        self.assertEqual(len({r["path"] for r in registry}), len(registry))
        for entry in registry:
            self.assertEqual(digest(ROOT / entry["path"]), entry["sha256"], entry["version"])
        self.assertEqual(registry[0]["registered_day_utc"], self.amendment["registration_day_utc"])
        self.assertEqual(registry[-1]["version"], rules.VERSION)
        self.assertEqual(registry[-1]["sha256"], sec.rules_sha256())

    def test_no_rules_version_is_registered_while_an_earlier_version_awaits_its_observation(self):
        # collect() writes histories with the latest registered rules only, and stage 2
        # needs, for each origin, a history made with the rules registered before its cut
        # and observed after observe_after(cut). A version registered in between would
        # leave that origin without one; collecting per pending version must come first.
        origins = ROOT / va.CAPTURES / "origins"
        cuts = [json.loads(gzip.decompress(p.read_bytes()))["cut"]
                for p in (sorted(origins.glob("*.json.gz")) if origins.exists() else [])]
        self.assertEqual(va.rules_registration_conflicts(self.amendment["rules_registry"], cuts), [])
        registry = [{"version": "a", "registered_day_utc": "2026-12-13"},
                    {"version": "b", "registered_day_utc": "2027-02-20"}]
        # observe_after(2026-12-31) is 2027-02-12; with 14 days of grace, b may come from 2027-02-27.
        self.assertEqual(va.rules_registration_conflicts(registry, ["2026-12-31"]), [("2026-12-31", "b")])
        self.assertEqual(va.rules_registration_conflicts(
            [registry[0], {"version": "b", "registered_day_utc": "2027-02-27"}], ["2026-12-31"]), [])
        # Monthly cuts chain their intervals: the January cut is pending until 2027-03-29,
        # so no day is free while monthly collection goes on.
        self.assertEqual(va.rules_registration_conflicts(
            [registry[0], {"version": "b", "registered_day_utc": "2027-02-27"}], ["2026-12-31", "2027-01-29"]),
            [("2027-01-29", "b")])
        self.assertEqual(va.rules_registration_conflicts(registry, ["2026-12-12"]), [])
        self.assertEqual(va.rules_registration_conflicts(
            [{"version": "a", "registered_day_utc": "2026-12-31"}], ["2026-12-31"]), [])

    def test_trial_log_and_corrections_leave_the_rules_alone(self):
        registered = {r["version"] for r in self.amendment["rules_registry"]}
        for entry in self.amendment["trial_log"]:
            self.assertEqual(entry["registered"], entry["version"] in registered, entry["version"])
        frozen = ("amends", "registration_day_utc", "state_at_registration", "scope", "unchanged",
                  "stock_cash_flows", "rules_registry", "rule_changes", "post_hoc_changes_permitted")
        for correction in self.amendment.get("corrections", []):
            self.assertGreaterEqual(correction["day_utc"], self.amendment["registration_day_utc"])
            self.assertTrue(correction["fields"])
            for field in correction["fields"]:
                self.assertFalse(field.startswith(frozen), field)

    def test_code_applies_the_registered_parameters(self):
        self.assertEqual(rules.AMOUNT_TOLERANCE, 0.0005)
        self.assertEqual(rules.MAX_RECORD_AFTER_EX_DAYS, 4)
        self.assertEqual(va.INDEX_LEAD_DAYS, 4)
        self.assertEqual(sec.COLLECT_SINCE, "2026-07-01")
        self.assertEqual(sec.ITEMS, {"2.02", "7.01", "8.01"})
        self.assertEqual(va.observe_after("2026-12-31"), date(2027, 2, 12))  # 31st weekday after the cut
        self.assertEqual(va.AMENDMENT, sec.AMENDMENT)
        for part in ("8-K", "2.02, 7.01 or 8.01", "EX-99", "2026-07-01"):
            self.assertIn(part, self.amendment["stock_cash_flows"]["declarations"])
        self.assertIn("0.0005", self.amendment["stock_cash_flows"]["pairing"])
        self.assertIn("4 days", self.amendment["stock_cash_flows"]["observation"])

    def test_rules_of_the_first_eligible_cuts_are_the_registered_version(self):
        entry, module = va.rules_for_cut(ROOT, "2026-12-31")
        self.assertEqual(entry["version"], rules.VERSION)
        self.assertEqual(module.VERSION, rules.VERSION)
        self.assertIsNone(va.rules_for_cut(ROOT, "2026-12-13"))  # same day is not before the cut


if __name__ == "__main__":
    unittest.main()
