"""The dated v3 amendment that fixes the confirmatory analysis and the account decision day."""
import hashlib
import inspect
import json
import unittest
from datetime import date, timedelta
from pathlib import Path

from scripts import prospective_study_registry as registry
from scripts import v3_activation as activation
from scripts import v3_cashflow_evidence as builder
from scripts import v3_confirmatory_analysis as analysis
from tests.test_protocol_v3_account_close_amendment import close_utc
from tests.test_protocol_v3_ranking_amendment import field

ROOT = Path(__file__).resolve().parents[1]
AMENDMENT = ROOT / "docs/protocolo-confirmacion-integral-v3-enmienda-analisis.json"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


class AnalysisAmendmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.amendment = json.loads(AMENDMENT.read_text(encoding="utf-8"))
        cls.v3 = load(cls.amendment["amends"]["path"])
        cls.superseded = load(cls.amendment["supersedes"]["path"])
        cls.calibration = load(cls.amendment["calibration_basis"]["path"])

    def test_hashes_and_the_fields_it_specifies_supersedes_or_keeps(self):
        a = self.amendment
        self.assertEqual(a["schema"], "full-engine-registration-amendment-v1")
        for key in ("amends", "supersedes", "calibration_basis"):
            self.assertEqual(a[key]["sha256"], digest(ROOT / a[key]["path"]), key)
        self.assertFalse(a["post_hoc_changes_permitted"])
        self.assertEqual(a["corrections"], [])
        specified = [q["field"] for q in a["specified"] if q["path"] == a["amends"]["path"]]
        for kept in a["unchanged"]:
            if kept.endswith(".json"):
                self.assertTrue((ROOT / kept).exists(), kept)
            else:
                self.assertIsNotNone(field(self.v3, kept), kept)
        self.assertFalse(set(specified) & set(a["unchanged"]))
        # Every field of the test, the harm monitor and the sampling is named once.
        for group in ("confirmatory_test", "harm_monitor", "sampling"):
            named = {n.split(".", 1)[1] for n in specified + a["unchanged"] if n.startswith(group + ".")}
            self.assertEqual(named, set(self.v3[group]), group)
        replaced, kept = a["supersedes"]["fields"], a["unchanged_in_superseded"]
        self.assertEqual(replaced, ["rule.timing"])
        for name in replaced + kept:
            self.assertIsNotNone(field(self.superseded, name), name)
        self.assertEqual({n for n in replaced + kept if n.startswith("rule.")},
                         {f"rule.{k}" for k in self.superseded["rule"]})

    def test_quotes_the_specified_and_superseded_texts_verbatim(self):
        for quoted in self.amendment["specified"] + [self.amendment["inherited_timing"]]:
            self.assertEqual(field(load(quoted["path"]), quoted["field"]), quoted["text"], quoted["field"])
        basis = self.amendment["calibration_basis"]
        arm = self.calibration["arms"][1]
        self.assertEqual(arm["id"], "B-kvb-full-bandwidth")
        self.assertEqual((basis["arm"]["statistic"], basis["arm"]["p_value"]), (arm["statistic"], arm["p_value"]))
        self.assertEqual(basis["reference_seed"]["value"], self.calibration["synthetic_data"]["reference_seed"])

    def test_registered_before_any_origin_with_the_override_ending_at_the_first_possible_cut(self):
        self.assertEqual(self.amendment["state_at_registration"],
                         {"monthly_origins_captured": 0, "eligible_origins": 0, "confirmatory_outcomes_read": 0,
                          "confirmatory_collection_open": False})
        day = date.fromisoformat(self.amendment["registration_day_utc"]) + timedelta(days=1)
        while not registry.month_end_session(day):
            day += timedelta(days=1)
        self.assertEqual(self.amendment["owner_override_until_utc"], close_utc(day))
        self.assertFalse((ROOT / activation.RECORD).exists() and
                         json.loads((ROOT / activation.RECORD).read_text())["recorded_day_utc"]
                         < self.amendment["registration_day_utc"])

    def test_the_code_uses_the_registered_constants(self):
        test, harm, sampling = self.v3["confirmatory_test"], self.v3["harm_monitor"], self.v3["sampling"]
        self.assertEqual(analysis.REFERENCE_SEED, self.calibration["synthetic_data"]["reference_seed"])
        self.assertIn(f"{analysis.REFERENCE_DRAWS} Gaussian series of length {analysis.REFERENCE_LENGTH}",
                      self.calibration["arms"][1]["p_value"])
        self.assertIn(f"{analysis.REFERENCE_DRAWS} Gaussian series", test["method"])
        self.assertEqual(analysis.PRIMARY_MONTHS, sampling["fixed_analysis_after_mature_eligible_months"])
        self.assertEqual((analysis.ALPHA, analysis.MATERIAL), (test["alpha"], test["material_threshold"]))
        self.assertEqual(analysis.ALPHA_PER_LOOK, harm["alpha_per_look"])
        self.assertEqual(harm["schedule"], f"after every {analysis.LOOK_MONTHS} mature eligible months, "
                                           f"up to {analysis.LOOKS} looks")
        self.assertEqual({int(k): v for k, v in self.amendment["registered_reference_order_statistics"].items()},
                         analysis.REFERENCE_CHECKS)
        self.assertIn(f"PCG64({analysis.REFERENCE_SEED})", self.amendment["rule"]["reference"])
        self.assertIn(f"/ {analysis.REFERENCE_DRAWS + 1}", self.amendment["rule"]["p_values"]["ranking_ic:21"])
        rates = self.amendment["measured_before_registration"]["null_rejection_rates"]
        self.assertEqual((rates["seed"], rates["replications"]), (analysis.SIZE_SEED, analysis.SIZE_REPLICATIONS))

    def test_the_writer_waits_for_the_decision_day_and_cuts_off_later_stamps(self):
        source = inspect.getsource(builder.build)
        self.assertIn("ic.decision_day(cut)[3]", source)
        self.assertIn("stamp[0] < cap", source)
        self.assertLess(source.index("stamp[0] < cap"), source.index("va.admit_origin("))
        self.assertIn(str(AMENDMENT.relative_to(ROOT)), inspect.getsource(builder))
        self.assertIn(str(AMENDMENT.relative_to(ROOT)), inspect.getsource(analysis))
        # The series starts at the activation's first eligible cut, and an unwritten set blocks the monitor.
        audit = inspect.getsource(analysis.audit)
        for wiring in ('.get("first_eligible_cut")', "unwritten_sets(root,", "unwritten=unwritten"):
            self.assertIn(wiring, audit)
        for path in self.amendment["implementation"]:
            self.assertTrue((ROOT / path).exists(), path)

    def test_the_measured_rates_are_consistent(self):
        rates = self.amendment["measured_before_registration"]["null_rejection_rates"]
        independent, persistent = rates["independent_months"], rates["ar1_0.3"]
        se = (0.05 * 0.95 / rates["replications"]) ** 0.5
        excess = independent["primary_at_120"] - 0.05
        self.assertIn(f"{100 * excess:.2f} points above the nominal 5%, or {excess / se:.1f} Monte Carlo "
                      f"standard errors of {100 * se:.2f} points", self.amendment["known_limits"][1])
        self.assertLessEqual(independent["harm_any_of_10_looks"], 10 * analysis.ALPHA_PER_LOOK)
        self.assertGreater(persistent["harm_first_look_at_12"], 3 * analysis.ALPHA_PER_LOOK)
        self.assertIn("1.6%", self.amendment["known_limits"][0])
        self.assertIn("5.3%", self.amendment["known_limits"][0])


if __name__ == "__main__":
    unittest.main()
