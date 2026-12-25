import json
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import loss_drawdown_history_score as scorer

DESIGN = json.loads(scorer.DESIGN.read_text(encoding="utf-8"))


def rows(lost, said, past, fall=-.1, announced=-.2):
    return [{"result": -.1 if y else .1, "loss_probability": p, "past": q, "fall": fall, "weekly_fall": fall, "fall_p05": announced}
            for y, p, q in zip(lost, said, past)]


class Figures(unittest.TestCase):
    def test_a_year_is_bought_once_and_its_fall_is_measured_from_the_highest_close(self):
        returns = {"A": np.array([9, 9, .1, -.5, .2]), "CASH": np.array([9, 9, 0, 0, 0])}
        value = scorer.growth(returns, {"A": .5, "CASH": .5}, 1, 4)
        np.testing.assert_allclose(value, [1, 1.05, .775, .83])
        self.assertAlmostEqual(scorer.largest_fall(value), .775/1.05 - 1)
        with self.assertRaises(ValueError):
            scorer.growth({"A": np.array([0, np.nan, 0])}, {"A": 1}, 0, 2)

    def test_history_counts_only_finished_years(self):
        dates = [f"d{i}" for i in range(1200)]
        daily = np.where(np.arange(1200) < 600, .001, -.001)
        self.assertEqual(scorer.past_losses(dates, {"A": daily}, {"A": 1}, "d599"), 0)
        self.assertGreater(scorer.past_losses(dates, {"A": daily}, {"A": 1}, "d1100"), .3)
        with self.assertRaises(ValueError):
            scorer.past_losses(dates, {"A": daily}, {"A": 1}, "d400")

    def test_a_probability_that_knows_the_year_beats_history_and_a_wrong_one_does_not(self):
        rng, st = np.random.default_rng(1), DESIGN["statistics"]
        lost = rng.random(56) < .3
        good = scorer.skill(rows(lost, np.where(lost, .8, .1), np.full(56, .3)), st)
        bad = scorer.skill(rows(lost, np.where(lost, .1, .5), np.full(56, .3)), st)
        self.assertLess(good["one_sided_p"], .001)
        self.assertEqual(good["with_loss"], int(lost.sum()))
        self.assertLess(bad["gain"], 0)
        self.assertGreater(bad["one_sided_p"], .5)

    def test_counts_of_worse_years_follow_the_registered_limits(self):
        limit = DESIGN["statistics"]["largest_rate"]
        for worse, upper, excess in ((3, True, False), (4, False, False), (7, False, True)):
            c = scorer.coverage([True]*worse + [False]*(56 - worse))
            self.assertEqual((c["exact95"][1] <= limit, c["excess_p"] < .05), (upper, excess))


class Stored(unittest.TestCase):
    def test_the_report_is_reproduced_from_the_archived_figures(self):
        nine = lambda text: json.loads(text, parse_float=lambda v: round(float(v), 9))
        stored = nine(scorer.OUTPUT.read_text(encoding="utf-8"))
        announced = json.loads((ROOT / DESIGN["announced_file"]).read_text(encoding="utf-8"))["announced"]
        out = scorer.score(DESIGN, announced, scorer.web.read_sealed(DESIGN)["funds"])
        self.assertEqual({k: stored[k] for k in out}, nine(json.dumps(out)))


if __name__ == "__main__":
    unittest.main()
