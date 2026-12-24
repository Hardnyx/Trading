"""Registered v3 inference: counting, timing, statistic and p-values; synthetic series only."""
import math
import unittest
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from scripts import v3_admission as va
from scripts import v3_cashflow_evidence as builder
from scripts import v3_confirmatory_analysis as analysis
from scripts import v3_ranking_ic as ic
from tests import test_v3_cashflow_evidence as settlement

ROOT = Path(__file__).resolve().parents[1]
CUT = settlement.CUT
FIRST = va.month_end_cut(2027, 1).isoformat()
# A small symmetric stand-in for the registered reference, for the counting tests.
SMALL = np.linspace(-5.0, 5.0, 1999)


def cuts(count, year=2027, month=1):
    out = []
    for _ in range(count):
        out.append(va.month_end_cut(year, month).isoformat())
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return out


def settled(cut):
    """The first day on which the month of `cut` is decided."""
    return ic.decision_day(cut)[3] + timedelta(days=1)


def ranking_rows(values, status="scored", eligible=True):
    return [{"cut": cut, "status": status, "confirmatory_series_eligible": eligible, "ic_difference": value}
            for cut, value in zip(cuts(len(values)), values)]


class StatisticTests(unittest.TestCase):
    def test_the_statistic_is_the_bartlett_studentized_mean_with_full_bandwidth(self):
        x = np.random.default_rng(7).standard_normal(37) + 0.2
        n, mean = len(x), x.mean()
        e = x - mean
        gamma = [float(np.sum(e[:n - k] * e[k:])) / n for k in range(n)]
        lrv = gamma[0] + 2 * sum((1 - k / n) * gamma[k] for k in range(1, n))
        self.assertTrue(math.isclose(analysis.statistic(x), math.sqrt(n) * mean / math.sqrt(lrv), rel_tol=1e-12))
        # Kiefer, Vogelsang and Bunzel: with M = n - 1 the variance is 2/n^2 times the sum of
        # squared partial sums of the demeaned series.
        self.assertTrue(math.isclose(lrv, 2 * float(np.sum(np.cumsum(e) ** 2)) / n ** 2, rel_tol=1e-12))
        self.assertTrue(math.isnan(analysis.statistic([0.5] * 12)))
        for bad in ([1.0], [1.0, float("nan")], [[1.0, 2.0]]):
            with self.assertRaises(ValueError):
                analysis.statistic(bad)

    def test_p_values_add_one_to_the_count_and_to_the_draws(self):
        ref = np.array([-2.0, -1.0, 0.0, 1.0, 2.0])
        self.assertEqual(analysis.upper_p(1.0, ref), 3 / 6)
        self.assertEqual(analysis.upper_p(2.5, ref), 1 / 6)
        self.assertEqual(analysis.upper_p(-3.0, ref), 6 / 6)
        self.assertEqual(analysis.lower_p(-1.0, ref), 3 / 6)
        self.assertEqual(analysis.lower_p(-3.0, ref), 1 / 6)
        self.assertEqual(analysis.lower_p(2.5, ref), 6 / 6)
        for p in (analysis.upper_p, analysis.lower_p):
            self.assertEqual(p(float("nan"), ref), 1.0)


class SeriesMonthTests(unittest.TestCase):
    def test_the_months_are_the_decided_month_end_cuts_from_the_first_eligible_cut(self):
        self.assertEqual(analysis.series_cuts(None, date(2040, 1, 1)), [])
        self.assertEqual(analysis.series_cuts(FIRST, ic.decision_day(FIRST)[3]), [])
        self.assertEqual(analysis.series_cuts(FIRST, settled(cuts(14)[-1])), cuts(14))

    def test_every_month_without_a_value_is_listed_with_its_reason(self):
        rows = ranking_rows([0.01, 0.02, 0.03, 0.04, 0.05, 0.06])
        rows[1] = {"cut": rows[1]["cut"], "status": "blocked-stage-1", "reasons": ["origin stamped too late"]}
        rows[2] = {**rows[2], "confirmatory_series_eligible": False, "eligibility_blockers": ["different-code-cohort"]}
        rows[3] = {**rows[3], "status": "blocked-closes", "reasons": ["no first-published daily snapshot"]}
        del rows[4]
        # Before the first eligible cut: not a month of the series.
        rows.insert(0, {"cut": CUT, "status": "scored", "confirmatory_series_eligible": False, "ic_difference": 9.0,
                        "eligibility_blockers": ["before-first-eligible-cut"]})
        counted, missing = analysis.ranking_months(rows, FIRST, settled(cuts(6)[-1]))
        self.assertEqual([row["cut"] for row in counted], [cuts(6)[0], cuts(6)[5]])
        self.assertEqual([(a["cut"], a["status"], a["reasons"]) for a in missing], [
            (cuts(6)[1], "blocked-stage-1", ["origin stamped too late"]),
            (cuts(6)[2], "scored", ["different-code-cohort"]),
            (cuts(6)[3], "blocked-closes", ["no first-published daily snapshot"]),
            (cuts(6)[4], "no-capture", ["no origin was captured at this cut"])])


class PrimaryTestTests(unittest.TestCase):
    def test_nothing_is_computed_before_the_120th_scored_month(self):
        rows = ranking_rows([0.05] * 119)
        rows += [{"cut": c, "status": "blocked-closes", "confirmatory_series_eligible": True,
                  "reasons": ["no first-published daily snapshot"]} for c in cuts(3, 2036, 12)]
        result = analysis.primary_test(rows, FIRST, settled(rows[-1]["cut"]), ref=SMALL)
        self.assertEqual((result["status"], result["scored_months"]), ("waiting", 119))
        for key in ("statistic", "p_value", "mean_improvement", "claim"):
            self.assertNotIn(key, result)
        self.assertEqual([a["status"] for a in result["absent_months"]], ["blocked-closes"] * 3)
        self.assertEqual(analysis.primary_test(rows, None, date(2040, 1, 1), ref=SMALL)["scored_months"], 0)

    def test_the_test_uses_the_first_120_scored_months_in_cut_order(self):
        values = list(np.random.default_rng(3).normal(0.01, 0.2, 125))
        rows = ranking_rows(values)
        rows[5] = {**rows[5], "status": "unscored-fewer-than-10-stocks"}
        result = analysis.primary_test(list(reversed(rows)), FIRST, settled(rows[-1]["cut"]), ref=SMALL)
        kept = [v for i, v in enumerate(values) if i != 5][:120]
        self.assertEqual(result["status"], "tested")
        self.assertEqual((result["first_cut"], result["last_cut"]), (rows[0]["cut"], rows[120]["cut"]))
        self.assertEqual(result["statistic"], analysis.statistic(kept))
        self.assertEqual(result["mean_improvement"], float(np.mean(kept)))
        self.assertEqual([a["cut"] for a in result["absent_months"]], [rows[5]["cut"]])

    def test_the_claim_follows_the_registered_rule(self):
        rng = np.random.default_rng(11)
        noise = rng.standard_normal(120) * 0.001
        noise -= noise.mean()
        today = settled(cuts(120)[-1])
        for mean, claim in ((0.03, "supported_and_material"), (0.029, "supported_not_material")):
            result = analysis.primary_test(ranking_rows(list(mean + noise)), FIRST, today, ref=SMALL)
            self.assertLess(result["p_value"], analysis.ALPHA)
            self.assertTrue(math.isclose(result["mean_improvement"], mean, rel_tol=1e-9))
            self.assertEqual(result["claim"], claim)
        flat = analysis.primary_test(ranking_rows(list(rng.standard_normal(120) * 0.2 - 0.01)), FIRST, today,
                                     ref=SMALL)
        self.assertGreaterEqual(flat["p_value"], analysis.ALPHA)
        self.assertEqual(flat["claim"], "not_supported")

    def test_the_claim_boundaries_are_the_registered_ones(self):
        self.assertEqual(analysis.claim(0.049, 0.03), "supported_and_material")
        self.assertEqual(analysis.claim(0.049, 0.0299), "supported_not_material")
        self.assertEqual(analysis.claim(0.05, 0.5), "not_supported")
        self.assertEqual(analysis.claim(1.0, -0.2), "not_supported")

    def test_a_month_counts_only_after_its_decision_day(self):
        rows = ranking_rows([0.05] * 120)
        decided = ic.decision_day(rows[-1]["cut"])[3]
        self.assertEqual(analysis.primary_test(rows, FIRST, decided, ref=SMALL)["status"], "waiting")
        self.assertEqual(analysis.primary_test(rows, FIRST, decided + timedelta(days=1), ref=SMALL)["status"],
                         "tested")


class HarmLookTests(unittest.TestCase):
    @staticmethod
    def accounts(values, status="complete", eligible=True):
        return [{"cut": cut, "status": status, "harm_monitor_eligible": eligible, "monthly_value": value}
                for cut, value in zip(cuts(len(values)), values)]

    def test_looks_come_every_12_complete_months_on_the_months_so_far(self):
        values = list(np.random.default_rng(5).normal(0.0, 0.02, 30))
        rows = self.accounts(values)
        rows[3] = {**rows[3], "status": "pending-issuer-cashflow-source", "monthly_value": None,
                   "blockers": ["no issuer source for IAU"]}
        rows[7] = {**rows[7], "harm_monitor_eligible": False, "eligibility_blockers": ["different-code-cohort"]}
        rows[9] = {**rows[9], "monthly_value": float("nan")}
        rows.append({"cut": CUT, "status": "complete", "harm_monitor_eligible": False, "monthly_value": -1})
        early = analysis.harm_looks(self.accounts(values[:11]), FIRST, settled(cuts(11)[-1]), ref=SMALL)
        self.assertEqual((early["status"], early["looks"], early["next_look_after_months"]), ("monitoring", [], 12))
        result = analysis.harm_looks(rows, FIRST, settled(cuts(30)[-1]), ref=SMALL)
        kept = [v for i, v in enumerate(values) if i not in (3, 7, 9)]
        self.assertEqual([look["months"] for look in result["looks"]], [12, 24])
        for look in result["looks"]:
            months = kept[:look["months"]]
            self.assertEqual(look["statistic"], analysis.statistic(months))
            self.assertEqual(look["p_value"], analysis.lower_p(look["statistic"], SMALL))
            self.assertTrue(math.isclose(look["effect"], 12 * float(np.mean(months)), rel_tol=1e-12))
        self.assertEqual(result["next_look_after_months"], 36)
        self.assertEqual([a["reasons"] for a in result["absent_months"]],
                         [["no issuer source for IAU"], ["different-code-cohort"], []])

    def test_a_recorded_harm_stops_the_looks_and_ten_looks_end_them(self):
        noise = np.random.default_rng(9).standard_normal(60) * 0.001
        harm = analysis.harm_looks(self.accounts(list(noise - noise[:12].mean() - 0.02)), FIRST,
                                   settled(cuts(60)[-1]), ref=SMALL)
        self.assertEqual((harm["status"], len(harm["looks"]), harm["looks"][0]["harm"]), ("harm-recorded", 1, True))
        self.assertIsNone(harm["next_look_after_months"])
        calm = analysis.harm_looks(self.accounts(list(np.random.default_rng(2).normal(0.002, 0.02, 130))),
                                   FIRST, settled(cuts(130)[-1]), ref=SMALL)
        self.assertEqual((calm["status"], len(calm["looks"]), calm["looks"][-1]["months"]), ("looks-complete", 10, 120))

    def test_an_unwritten_record_set_blocks_every_look(self):
        rows = self.accounts(list(np.random.default_rng(4).normal(0.0, 0.02, 24)))
        result = analysis.harm_looks(rows, FIRST, settled(cuts(24)[-1]), ref=SMALL, unwritten=[cuts(25)[-1]])
        self.assertEqual((result["status"], result["looks"], result["unwritten_record_sets"]),
                         ("blocked-unwritten-record-set", [], [cuts(25)[-1]]))
        for key in ("statistic", "p_value", "effect"):
            self.assertNotIn(key, result)


class UnwrittenSetTests(unittest.TestCase):
    """A record set that its decision day makes ready is reported until it is written."""

    def test_a_ready_set_is_unwritten_until_the_writer_runs(self):
        fixture = settlement.SettlementTests("test_bridge_accepts_the_records")
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        root, stamps, today = fixture.root, fixture.stamps(), date(2027, 3, 2)
        self.assertEqual(analysis.unwritten_sets(root, [CUT], date(2027, 3, 1), stamps), [])
        self.assertEqual(analysis.unwritten_sets(root, [CUT], today, stamps), [CUT])
        builder.write(root, builder.build(root, CUT, stamps, today))
        self.assertEqual(analysis.unwritten_sets(root, [CUT], today, stamps), [])


class RegisteredReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ref = analysis.reference()

    def test_the_reference_reproduces_its_registered_order_statistics(self):
        self.assertEqual(len(self.ref), analysis.REFERENCE_DRAWS)
        self.assertTrue(np.all(np.diff(self.ref) >= 0))
        # Kiefer, Vogelsang and Bunzel (2000) publish 3.764 and 4.771 for the 95% and 97.5% points.
        self.assertLess(abs(self.ref[95000] - 3.764), 0.05)
        self.assertLess(abs(self.ref[97500] - 4.771), 0.1)

    def test_the_size_check_runs_on_synthetic_series(self):
        result = analysis.size_check(replications=200, ref=self.ref)
        self.assertEqual(set(result["rates"]), {"ar1_0.0", "ar1_0.3"})
        for rates in result["rates"].values():
            self.assertEqual(set(rates["harm_look"]), {str(12 * k) for k in range(1, 11)})
            self.assertTrue(0 <= rates["primary_at_120"] <= 1)

    def test_the_audit_of_the_repository_reports_counts_only(self):
        result = analysis.audit(ROOT, date(2026, 12, 24))
        self.assertEqual(result["ranking_ic:21"]["status"], "waiting")
        self.assertNotIn("p_value", result["ranking_ic:21"])
        self.assertEqual(result["net_economic_value:21"]["looks"], [])


if __name__ == "__main__":
    unittest.main()
