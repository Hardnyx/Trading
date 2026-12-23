"""Live test of the fund's next-session risk: which sessions count, when a look opens and its rules."""
import json
import unittest
from datetime import timedelta

import numpy as np

from scripts.exchange_calendar import session_after, sessions
from scripts.fund_daily_risk_verdict import DESIGN, WAIT, classify, daily_score, evaluate, look_is_complete, next_open


class FundDailyRiskTests(unittest.TestCase):
    def setUp(self):
        self.design = json.loads(DESIGN.read_text(encoding="utf-8"))
        self.weights = self.design["engine"]["weights"]
        self.cuts = sessions("2026-12-23", "2028-06-30")

    def record(self, cut, ratio=1.0, limit=.01, outcomes=()):
        parts = [{"symbol": s, "weight": w, "expected": .01*ratio, "average": .01, "average_move": .008} for s, w in self.weights.items()]
        return {"cut": cut, "policy": "fondo-v2", "price_kernel_version": "1.0.0", "forecast": {"parts": parts, "limit": limit}, "outcomes": list(outcomes)}

    def chain(self, n, returns=lambda i: .001):
        """n+1 records in a row, each with the outcome of the one before."""
        out = [self.record(self.cuts[0])]
        for i in range(1, n + 1):
            out.append(self.record(self.cuts[i], outcomes=[{"cut": self.cuts[i - 1], "session": self.cuts[i],
                                                            "returns": dict.fromkeys(self.weights, returns(i))}]))
        return out, {r["cut"]: next_open(r["cut"]) - timedelta(hours=9) for r in out}

    def test_only_sealed_stamped_and_settled_sessions_count(self):
        records, times = self.chain(WAIT + 10)
        records[2]["forecast"] = None
        times[self.cuts[4]] = next_open(self.cuts[4])
        del times[self.cuts[6]]
        records[9]["outcomes"] = []  # the price after cuts[8] never appears
        records[20]["outcomes"][0]["session"] = session_after(self.cuts[20], 1)  # a gap: the bar is not the next session
        valid, pending, excluded = classify(records, times, self.design)
        self.assertEqual(sorted(excluded), [self.cuts[k] for k in (2, 4, 6, 8)])
        self.assertEqual(pending, [self.cuts[19], self.cuts[WAIT + 10]])
        self.assertEqual(len(valid) + len(pending) + len(excluded), WAIT + 11)
        records[9]["outcomes"] = [{"cut": self.cuts[8], "session": self.cuts[9], "returns": dict.fromkeys(self.weights, 0)}]
        self.assertIn(self.cuts[8], [v["cut"] for v in classify(records, times, self.design)[0]])
        early = [self.record("2026-12-22"), *records]
        self.assertEqual(len(classify(early, times, self.design)[0]), len(valid) + 1)
        self.assertGreater(WAIT, self.design["sample"]["settle_sessions"] + 10)

    def test_a_changed_model_ends_the_test(self):
        records, times = self.chain(3)
        records[1]["price_kernel_version"] = "1.1.0"
        with self.assertRaises(ValueError):
            classify(records, times, self.design)
        records, times = self.chain(3)
        records[1]["forecast"]["parts"][0]["weight"] = .5
        with self.assertRaises(ValueError):
            classify(records, times, self.design)

    def test_a_look_opens_only_when_no_earlier_session_is_pending(self):
        valid = [{"cut": c} for c in self.cuts[:63]]
        self.assertTrue(look_is_complete(valid, [self.cuts[70]], 63))
        self.assertFalse(look_is_complete(valid[:62], [], 63))
        self.assertFalse(look_is_complete([{"cut": c} for c in self.cuts[1:64]], [self.cuts[0]], 63))

    def test_score_is_positive_when_risk_and_move_agree(self):
        st = self.design["statistics"]
        case = lambda ratio, move: daily_score({"parts": self.record("x", ratio)["forecast"]["parts"], "returns": dict.fromkeys(self.weights, move)}, st)
        self.assertGreater(case(1.5, -.02), 0)
        self.assertGreater(case(.6, .001), 0)
        self.assertLess(case(1.5, .001), 0)
        self.assertEqual(case(1, .05), 0)
        self.assertAlmostEqual(case(9, 1), 3)

    def simulated(self, informed, seed, n=252):
        rng = np.random.default_rng(seed)
        level = np.exp(np.cumsum(rng.normal(0, .12, n)) - .3)
        level = np.clip(level, .5, 2.2)
        out = []
        for i in range(n):
            ratio = level[i] if informed else 1.3
            real = level[i] if informed else 1.0
            out.append({"cut": self.cuts[i], "parts": self.record("x", float(ratio))["forecast"]["parts"], "limit": float(1.3*.01*ratio),
                        "returns": {s: float(.01*real*z) for s, z in zip(self.weights, rng.standard_normal(3))}})
        return out

    def test_verdict_rules(self):
        design = {**self.design, "statistics": {**self.design["statistics"], "reference_draws": 4000}}
        good = evaluate(self.simulated(True, 3), design, 252)
        self.assertEqual(good["R1_anticipates_risk"], "supported")
        self.assertEqual(good["R2_daily_loss_limit_holds"], "supported")
        look = good["looks"][-1]
        self.assertAlmostEqual(look["mean"], np.mean([daily_score(s, design["statistics"]) for s in self.simulated(True, 3)[:look["sessions"]]]))
        self.assertAlmostEqual(np.mean(list(look["descriptive"]["by_part"].values())), look["mean"])
        self.assertGreater(look["descriptive"]["inside_the_period"]["mean"], 0)
        flat = evaluate(self.simulated(False, 3), design, 252)
        self.assertNotEqual(flat["R1_anticipates_risk"], "supported")
        self.assertEqual([x["sessions"] for x in flat["looks"]], [63, 126, 252])
        first = evaluate(self.simulated(True, 3), design, 63)
        self.assertEqual(first["R2_daily_loss_limit_holds"], "continues")
        self.assertNotIn("limit", first)
        losing = self.simulated(True, 3)
        for s in losing[:30]:
            s["returns"] = dict.fromkeys(self.weights, -.2)
        self.assertEqual(evaluate(losing, design, 252)["R2_daily_loss_limit_holds"], "not-supported")

    def test_registration_is_frozen(self):
        looks = self.design["sample"]["looks"]
        self.assertAlmostEqual(sum(x["alpha"] for x in looks), .05)
        self.assertFalse(self.design["post_hoc_changes_permitted"])
        self.assertEqual(self.design["sample"]["first_cut"], "2026-12-23")


if __name__ == "__main__":
    unittest.main()
