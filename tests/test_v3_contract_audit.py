"""Every rule of the v3 contract is classified, tied to its code and noticed when it changes."""
import copy
import unittest
from unittest import mock

from scripts import v3_confirmatory_analysis as analysis
from scripts import v3_contract_audit as audit

# A changed registered value and the rule that must stop holding.
CHANGES = {
    "v2:sampling.first_possible_cut": ("2026-12-09", "months count from the first possible cut"),
    "v2:sampling.cut_rule": ("last calendar day", "each cut is the last session of its month, holidays included"),
    "activation.first_eligible_origin": ("any cut", "the first eligible cut follows the dated activation"),
    "v2:fixed_cohort.engine_version": ("0.36.0", "engine, kernel and reference are the registered ones"),
    "v2:fixed_cohort.never_pool_code_or_source_cohorts": (False, "another code cohort never enters the series"),
    "v2:admission.complete_cashflow_ledger_required": (False, "a capture without hashes, decision, inputs or stamps is refused"),
    "v2:forecast_target": ("log return", "the return is arithmetic, in dollars and with distributions"),
    "sampling.horizon_sessions": ([22], "the horizon is 21 sessions in both programs"),
    "v2:execution_rule": ("same close", "orders wait for the close of the next session"),
    "confirmatory_test.effect": ("engine IC", "both scores rank the same stocks"),
    "v2:primary_references": ("none", "the account is compared with SPY and cash at its own beta"),
    "v2:costs_rule": ("no costs", "both accounts pay the same registered costs"),
    "sampling.retain_absent_months": (False, "a month without a value is listed, never filled"),
    "sampling.no_outcome_driven_selection": (False, "no selection depends on results"),
    "confirmatory_test.alpha": (.1, "one confirmatory test, at its registered level"),
    "confirmatory_test.material_threshold": (.02, "the claim follows p and size"),
    "harm_monitor.alpha_per_look": (.01, "all the looks for harm together stay within 5 percent"),
    "harm_monitor.schedule": ("after every 6 mature eligible months, up to 20 looks", "looks every 12 months, ten at most"),
    "harm_monitor.action_if_rejected": ("continue", "a recorded harm ends the looks"),
    "post_hoc_changes_permitted": (True, "no document admits changes after the results"),
    "sampling.fixed_analysis_after_mature_eligible_months": (60, "nothing is computed before the registered months"),
    "sampling.origin_frequency": ("weekly", "consecutive windows share two sessions at most"),
    "confirmatory_test.power_note": ("80% power (10-20 months in the Gaussian bound)",
                                     "the size to detect and the power were fixed before any score"),
}


class ContractAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract, cls.reference = audit.load(), analysis.reference()

    def test_the_registered_contract_is_complete(self):
        report = audit.audit(contract=self.contract, reference=self.reference)
        self.assertTrue(report["complete"], report)
        self.assertEqual({r["kind"] for r in report["rules"]}, {"eligibility", "targets", "references", "exclusions",
                                                                "multiplicity", "reviews", "sample_size"})

    def test_every_rule_notices_a_change_of_its_registered_value(self):
        rules = {r for _, r, _ in audit.checks(self.contract, reference=self.reference)}
        self.assertLessEqual({rule for _, rule in CHANGES.values()}, rules)
        for name, (changed, rule) in CHANGES.items():
            contract = copy.deepcopy(self.contract)
            source, _, field = name.rpartition(":")
            node = contract["documents"][source or "v3"]
            *path, last = field.split(".")
            for key in path:
                node = node[key]
            node[last] = changed
            with self.subTest(name):
                self.assertFalse({r: ok for _, r, ok in audit.checks(contract, reference=self.reference)}[rule])

    def test_a_rule_without_a_kind_and_a_broken_hash_are_reported(self):
        contract = copy.deepcopy(self.contract)
        contract["documents"]["v3"]["sampling"]["new_rule"] = True
        contract["sha256"]["docs/protocolo-confirmacion-integral-v2.json"] = "0"*64
        self.assertEqual(audit.chain(contract), ["docs/protocolo-confirmacion-integral-v2.json"])
        self.assertEqual(audit.fields(contract) - {n for g in audit.KINDS.values() for n in g}, {"sampling.new_rule"})

    def test_an_amendment_that_was_not_audited_is_reported(self):
        self.assertEqual(self.contract["unaudited"], [])
        with mock.patch.object(audit, "AMENDMENTS", audit.AMENDMENTS[:-1]):
            self.assertEqual(audit.load()["unaudited"], ["docs/protocolo-confirmacion-integral-v3-enmienda-analisis.json"])


if __name__ == "__main__":
    unittest.main()
