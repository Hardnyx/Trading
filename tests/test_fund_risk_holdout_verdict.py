"""Registered 1928-2018 risk test: scores, information limits and verdict rules."""
import csv
import gzip
import json
import tempfile
import unittest
from math import pi, sqrt
from pathlib import Path

import numpy as np
from scipy.stats import norm

from scripts.fund_risk_holdout_inputs import treasury_returns
from scripts.fund_risk_holdout_followup import OUTPUT as FOLLOWUP, variance_ratio
from scripts.fund_risk_holdout_verdict import (DESIGN, LEVELS, OUTPUT, ROOT, constant_risk, coverage, crps,
                                               daily_returns, digest, evaluate, verdicts)


def cell(p=.4, excess=.4, top=.08, gain=.01, gain_p=.001):
    return {"kupiec_p": p, "excess_p": excess, "exact95": [.03, top]}, {"one_sided_p": gain_p, "mean": gain}


class FundRiskHoldoutTests(unittest.TestCase):
    def setUp(self):
        self.design = json.loads(DESIGN.read_text(encoding="utf-8"))

    def test_score_matches_the_normal_closed_form(self):
        for y in (-2.5, 0, .7):
            exact = .02*(y*(2*norm.cdf(y) - 1) + 2*norm.pdf(y) - 1/sqrt(pi))
            self.assertAlmostEqual(crps(.01 + .02*norm.ppf(LEVELS), .01 + .02*y), exact, delta=.0002)

    def test_constant_risk_ignores_what_came_later(self):
        dates = [f"2000-{m:02d}-{d:02d}" for m in range(1, 5) for d in range(1, 29)]
        returns = np.random.default_rng(1).normal(0, .01, len(dates))
        row = {"cut": dates[70], "horizon": 21, "mean": .001, "realized": -.03}
        before = constant_risk(row, dates, returns)
        returns[71:] *= 9
        self.assertEqual(before, constant_risk(row, dates, returns))
        returns[:71] *= 2
        self.assertNotEqual(before, constant_risk(row, dates, returns))

    def test_treasury_accrues_without_a_quote_and_falls_when_yields_rise(self):
        out = treasury_returns({"a": .05, "c": .06}, ["a", "b", "c"])
        self.assertAlmostEqual(out["b"], 100*.05/252)
        self.assertNotIn("a", out)
        self.assertLess(out["c"], -7)

    def test_verdict_rules(self):
        (a, b), (bad_a, bad_b) = cell(), cell(p=.001, excess=.001, gain=-.01, gain_p=.9)
        rule = lambda x, y, z: list(verdicts(x, y, z, self.design).values())
        self.assertEqual(rule([a, a], [b, b], [a, a]), ["supported"]*3)
        self.assertEqual(rule([a, bad_a], [b, bad_b], [a, bad_a]), ["not-supported"]*3)
        wide, weak = cell(top=.13)[0], cell(gain_p=.2)[1]
        self.assertEqual(rule([a, wide], [b, weak], [wide, a]), ["inconclusive"]*3)
        # the short sample of the mix does not decide the bound of the yearly figure
        self.assertEqual(rule([a, a], [b, b], [a, wide])[2], "supported")

    def test_a_forecast_that_follows_volatility_is_told_from_one_that_does_not(self):
        rng, days = np.random.default_rng(4), 21*400
        level = np.repeat(np.exp(np.cumsum(rng.normal(0, .35, 400))*.6 % 1.6 - 5.2), 21)
        dates = [f"{1930 + k//252}-{k % 252//21 + 1:02d}-{k % 21 + 1:02d}" for k in range(days)]
        market = level*rng.standard_normal(days)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "returns.csv.gz"
            with gzip.open(path, "wt", newline="") as f:
                csv.writer(f).writerows([("date", "market", "treasury"), *((d, 100*m, "") for d, m in zip(dates, market))])
            self.assertEqual(len(daily_returns(path, {"SPY": .7, "CASH": .05})[0]), days)
            design = {**self.design, "targets": [{"id": "x", "weights": {"SPY": 1}}], "engine": {"horizons": [21]}}
            design["statistics"] = {**design["statistics"], "reference_draws": 4000}

            def report(scale):
                records = []
                for k in range(40, 399):
                    i, sd = k*21, scale*level[k*21]*sqrt(21)
                    y, q = float(market[i:i + 21].sum()), sd*norm.ppf(LEVELS)
                    base = {"kind": "monthly", "target": "x", "horizon": 21, "cut": dates[i - 1], "origin_date": dates[i - 1],
                            "maturity_date": dates[i + 20], "realized": y, "mean": 0.0, "q05": sd*norm.ppf(.05), "crps": crps(q, y), "es_residual": 0.0}
                    records += [{**base, "model": "targeted_ewma"}, {**base, "model": "flat_ewma"}]
                    if k % 12 == 0:
                        records.append({"kind": "yearly", "target": "x", "cut": dates[i - 1], "maturity_date": dates[i + 20],
                                        "realized": y, "var95": -base["q05"], "cvar95": 1.2*sd, "volatility": sd})
                return {"design_sha256": "", "returns_sha256": "", "records": records}

            good, small = evaluate(report(1), design, path), evaluate(report(.6), design, path)
        self.assertEqual(good["verdicts"]["A_monthly_calibration"], "supported")
        self.assertEqual(good["verdicts"]["B_anticipates_risk"], "supported")
        self.assertEqual(good["descriptive"]["x"]["21_sessions"]["crps_gain_over_flat_ewma"]["mean"], 0)
        self.assertEqual(small["verdicts"]["A_monthly_calibration"], "not-supported")
        self.assertGreater(small["A"][0]["rate"], .1)

    def test_published_result_belongs_to_the_registration_and_the_page_repeats_it(self):
        report = json.loads(OUTPUT.read_text(encoding="utf-8"))
        self.assertEqual(report["design_sha256"], digest(DESIGN))
        self.assertEqual(report["verdicts"], verdicts(report["A"], report["B"], report["C"], self.design))
        self.assertEqual(json.loads(FOLLOWUP.read_text(encoding="utf-8"))["result_sha256"], digest(OUTPUT))
        page, year, month = (ROOT / "dist/assets/js/ui/fund-view.mjs").read_text(encoding="utf-8"), report["C"][0], report["A"][0]
        self.assertIn(f"{year['exceptions']} de {year['origins']} años", page)
        self.assertIn(f"en el {100*month['rate']:.0f} % de los meses", page)

    def test_variance_ratio_sees_chained_days(self):
        shocks = np.random.default_rng(8).normal(0, .01, 6000)
        self.assertAlmostEqual(variance_ratio(shocks, 21), 1, delta=.15)
        self.assertGreater(variance_ratio(shocks[1:] + .3*shocks[:-1], 21), 1.4)

    def test_registration_is_frozen(self):
        self.assertFalse(self.design["post_hoc_changes_permitted"])
        self.assertFalse(self.design["engine"]["parameters_changed"])
        self.assertEqual(digest(ROOT / self.design["data"]["path"]), self.design["data"]["sha256"])
        self.assertEqual(coverage([1]*5 + [0]*95, bool)["exceptions"], 5)


if __name__ == "__main__":
    unittest.main()
