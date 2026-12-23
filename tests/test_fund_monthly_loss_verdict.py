"""Registered test of the fund's monthly loss: calendars, limits and verdict rules."""
import json
import unittest

import numpy as np
from scipy.stats import norm

from scripts.fund_monthly_loss_inputs import on_sessions
from scripts.fund_monthly_loss_verdict import DESIGN, LIMITS, OUTPUT, ROOT, evaluate, verdicts
from scripts.fund_risk_holdout_verdict import digest


def months(n):
    return [f"{1800 + k//12}-{k % 12 + 1:02d}" for k in range(n)]


class FundMonthlyLossTests(unittest.TestCase):
    def setUp(self):
        self.design = json.loads(DESIGN.read_text(encoding="utf-8"))

    def test_foreign_days_without_a_us_session_are_added_to_the_next_one(self):
        out = on_sessions({"a": 1.0, "b": 2.0, "c": -1.0, "d": .5}, {"a", "c", "d"})
        self.assertEqual(sorted(out), ["a", "c", "d"])
        self.assertAlmostEqual(out["c"], 100*(1.02*.99 - 1))
        self.assertAlmostEqual(out["d"], .5)

    def test_limits_are_the_forecasts_they_name(self):
        row = {"var95": .06, "unadjusted": .05, "drift": .01}
        self.assertEqual({k: round(f(row), 9) for k, f in LIMITS.items()}, {"proposed": -.06, "replaced": -.04, "zero_mean_only": -.05})

    def test_verdict_rules(self):
        cell = lambda p, top: {"excess_p": p, "exact95": [.02, top]}
        good, better = [cell(.5, .08)]*3, {"mean": .001, "one_sided_p": .01}
        self.assertEqual(verdicts(good, better, self.design), {"A_monthly_loss_holds": "supported",
                         "B_better_than_the_replaced_forecast": "supported", "figure_may_be_shown": True})
        self.assertTrue(verdicts(good, {"mean": .001, "one_sided_p": .3}, self.design)["figure_may_be_shown"])
        self.assertFalse(verdicts(good, {"mean": -.001, "one_sided_p": .8}, self.design)["figure_may_be_shown"])
        wide = verdicts([*good[:2], cell(.06, .11)], better, self.design)
        self.assertEqual((wide["A_monthly_loss_holds"], wide["figure_may_be_shown"]), ("inconclusive", False))
        self.assertEqual(verdicts([*good[:2], cell(.016, .12)], better, self.design)["A_monthly_loss_holds"], "not-supported")
        # one p-value of .02 among three does not survive Holm
        self.assertEqual(verdicts([*good[:2], cell(.02, .12)], better, self.design)["A_monthly_loss_holds"], "inconclusive")

    def test_a_loss_that_holds_is_told_from_one_that_falls_short(self):
        rng, n = np.random.default_rng(6), 320
        design = {**self.design, "statistics": {**self.design["statistics"], "reference_draws": 4000}, "periods": [[1800, 1812], [1813, 1826]]}

        def report(scale, drift):
            records = []
            for target in design["targets"]:
                sd = np.exp(rng.normal(-3, .3, n))
                for d, s, z in zip(months(n + 1), sd, rng.standard_normal(n)):
                    limit = -scale*s*norm.ppf(.05)
                    records.append({"target": target["id"], "cut": d + "-01", "origin_date": d + "-01", "maturity_date": d + "-28", "realized": s*z,
                                    "var95": limit, "unadjusted": limit/1.2, "drift": drift*s, "autocorrelation": .18, "factor": 1.2})
            return {"design_sha256": "", "returns_sha256": "", "records": records}

        good, short = evaluate(report(1, .5), design), evaluate(report(.65, .5), design)
        self.assertNotEqual(good["verdicts"]["A_monthly_loss_holds"], "not-supported")
        self.assertEqual(good["verdicts"]["B_better_than_the_replaced_forecast"], "supported")
        self.assertEqual(short["verdicts"]["A_monthly_loss_holds"], "not-supported")
        self.assertFalse(short["verdicts"]["figure_may_be_shown"])
        self.assertEqual([c["target"] for c in good["A"]], ["europe", "japan", "asia_pacific"])
        self.assertGreater(good["descriptive"]["europe"]["replaced"]["rate"], good["descriptive"]["europe"]["proposed"]["rate"])
        self.assertEqual(sum(p["origins"] for p in good["descriptive"]["japan"]["periods"].values()), n)
        broken = report(1, .5)
        del broken["records"][5]
        with self.assertRaises(ValueError):
            evaluate(broken, design)

    def test_published_result_belongs_to_the_registration_and_the_fund_obeys_it(self):
        report = json.loads(OUTPUT.read_text(encoding="utf-8"))
        self.assertEqual(report["design_sha256"], digest(DESIGN))
        self.assertEqual(report["verdicts"], verdicts(report["A"], report["B"], self.design))
        self.assertFalse(report["verdicts"]["figure_may_be_shown"])
        fund = json.loads((ROOT / "dist/data/fund.json").read_text(encoding="utf-8"))
        self.assertNotIn("monthly", json.dumps(fund.get("risk", {})))

    def test_registration_is_frozen(self):
        self.assertFalse(self.design["post_hoc_changes_permitted"])
        self.assertEqual(digest(ROOT / self.design["data"]["path"]), self.design["data"]["sha256"])
        self.assertLess(self.design["period"]["last_cut"], "2021-11-01")


if __name__ == "__main__":
    unittest.main()
