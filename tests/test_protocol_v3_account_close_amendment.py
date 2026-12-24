"""The dated v3 amendment that gives the harm-monitor accounts the second source of closes."""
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
from scripts import v3_cashflow_evidence as builder
from tests.test_protocol_v3_ranking_amendment import field

ROOT = Path(__file__).resolve().parents[1]
AMENDMENT = ROOT / "docs/protocolo-confirmacion-integral-v3-enmienda-cierre-cuenta.json"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def close_utc(day):
    return datetime.combine(day, time(16), ZoneInfo("America/New_York")).astimezone(timezone.utc) \
        .strftime("%Y-%m-%dT%H:%M:%SZ")


class AccountCloseAmendmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.amendment = json.loads(AMENDMENT.read_text(encoding="utf-8"))
        cls.v3 = json.loads((ROOT / cls.amendment["amends"]["path"]).read_text(encoding="utf-8"))
        cls.superseded = json.loads((ROOT / cls.amendment["supersedes"]["path"]).read_text(encoding="utf-8"))
        cls.applied = json.loads((ROOT / cls.amendment["applies"]["path"]).read_text(encoding="utf-8"))

    def test_amends_v3_supersedes_named_account_fields_and_applies_the_close_amendment(self):
        a = self.amendment
        self.assertEqual(a["schema"], "full-engine-registration-amendment-v1")
        for key in ("amends", "supersedes", "applies"):
            self.assertEqual(a[key]["sha256"], digest(ROOT / a[key]["path"]), key)
        self.assertIn("history of the market archived by the capture at the month-end cut",
                      field(self.applied, a["applies"]["field"]))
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
        # No part of the account formation or of its records is dropped without being named.
        for group in ("account_formation", "records"):
            named = {n.split(".", 1)[1] for n in replaced + kept if n.startswith(group + ".")}
            self.assertEqual(named, set(self.superseded[group]), group)
        self.assertEqual({f"account_formation.{k}" for k in ("candidate", "reference", "valuation", "missing_data")},
                         set(replaced))

    def test_quotes_the_superseded_texts_verbatim(self):
        for key in ("inherited_candidate", "inherited_reference", "inherited_valuation", "inherited_missing_data"):
            quoted = self.amendment[key]
            self.assertEqual(quoted["path"], self.amendment["supersedes"]["path"], key)
            self.assertEqual(field(self.superseded, quoted["field"]), quoted["text"], key)
        self.assertIn("filled from a later publication", self.amendment["inherited_missing_data"]["text"])
        self.assertNotIn("filled from a later publication", self.amendment["rule"]["missing_data"])
        self.assertIn("A first-published close is never replaced", self.amendment["rule"]["close"])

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

    def test_the_record_and_the_code_follow_the_rule(self):
        records = self.amendment["records"]
        self.assertEqual(records["closes"], f"{builder.CLOSES}/<cut>.json")
        writer = inspect.getsource(builder)
        bridge = (ROOT / "scripts/forward_account_bridge.mjs").read_text(encoding="utf-8")
        for source in (writer, bridge):
            self.assertIn(records["schema"], source)
            self.assertIn("docs/protocolo-confirmacion-integral-v3-enmienda-cierre-cuenta.json", source)
        self.assertIn("resolve(root,BASE,'close-evidence',cut+'.json')", bridge)
        self.assertIn("A second-source close was recorded where a first-published close exists", bridge)
        self.assertIn("ic.first_close(", inspect.getsource(builder.second_source_closes))
        self.assertIn("ic.fallback_market(", inspect.getsource(builder.second_source_closes))
        for path in self.amendment["implementation"]:
            self.assertTrue((ROOT / path).exists(), path)
        # The activation record states how the closes are verified.
        blocker = activation.BLOCKERS["verify all required original source vintages, model fits, holdings and cash flows"]
        self.assertIn("docs/protocolo-confirmacion-integral-v3-enmienda-cierre-cuenta.json", blocker)
        self.assertIn("docs/protocolo-confirmacion-integral-v3-enmienda-cierre.json", blocker)

    def test_the_measured_counts_are_consistent(self):
        m = self.amendment["measured_before_registration"]
        close = json.loads((ROOT / self.amendment["applies"]["path"]).read_text(encoding="utf-8"))
        measured = close["measured_before_registration"]
        self.assertEqual(m["sessions"], measured["sessions"])
        # An eligible snapshot needs the first-published close of SPY.
        self.assertEqual(m["sessions_with_a_first_published_spy_close"], measured["sessions_with_an_eligible_snapshot"])
        windows = [s0 for s0 in calendar.sessions("2026-10-23", "2026-12-23")
                   if calendar.session_after(s0, 1) >= "2026-10-26" and calendar.session_after(s0, 21) <= "2026-12-23"]
        self.assertEqual(m["windows_s1_to_s21_inside_the_archive"], len(windows))
        self.assertEqual(m["windows_with_a_first_published_snapshot_on_every_session"], 0)
        # No window can be complete when no run of sessions is as long as a window.
        self.assertLess(m["longest_run_of_sessions_with_a_first_published_snapshot"], 21)
        self.assertEqual(round(100 * (6 / 7) ** 21), 4)
        self.assertIn("about 4 times in 100", m["since_2026_12_15"])
        self.assertIn("4550 of 4552", m["agreement"])
        self.assertEqual((measured["identical"], measured["stock_sessions_with_both_closes"]), (4550, 4552))
        self.assertIn("no account was run", m["inputs"])


if __name__ == "__main__":
    unittest.main()
