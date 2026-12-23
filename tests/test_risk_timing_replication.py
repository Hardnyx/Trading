import hashlib
import json
import unittest
from pathlib import Path

import numpy as np

from scripts import risk_timing_replication as r

ROOT = Path(__file__).resolve().parents[1]
DESIGN = json.loads(r.DESIGN.read_text(encoding="utf-8"))


class RiskTimingReplicationTests(unittest.TestCase):
    def test_the_design_pins_the_rule_and_the_returns_it_uses(self):
        self.assertEqual(hashlib.sha256((ROOT / "scripts/risk_timing_gate.py").read_bytes()).hexdigest(),
                         DESIGN["gate_script_sha256"])
        self.assertEqual(hashlib.sha256((ROOT / DESIGN["data"]["path"]).read_bytes()).hexdigest(), DESIGN["data"]["sha256"])
        with self.assertRaises(ValueError):
            r.market_days({"data": {**DESIGN["data"], "sha256": "0" * 64}}, "europe")

    def test_each_day_carries_its_market_and_the_us_bond_and_bill_only_on_us_sessions(self):
        days = r.market_days(DESIGN, "japan")
        self.assertEqual((days[0][0], days[-1][0]), ("1990-07-02", "2021-12-31"))
        self.assertEqual([d for d, *_ in days], sorted({d for d, *_ in days}))
        by_date = {d: rest for d, *rest in days}
        self.assertEqual(by_date["2021-07-05"][1:], [0.0, 0.0])  # US holiday
        self.assertTrue(all(abs(x) < 0.25 for row in days for x in row[1:]))
        year = [row for row in days if row[0][:4] == "2000"]
        self.assertAlmostEqual(np.prod([1 + row[3] for row in year]) - 1, 0.059, delta=0.003)  # bills paid 5.9%

    def test_blocks_follow_each_other_and_last_a_year_on_average(self):
        index = r.block_indices(318, 400, np.random.default_rng(1))
        self.assertEqual((index.shape, index.min() >= 0, index.max() < 318), ((400, 318), True, True))
        breaks = np.mean((np.diff(index, axis=1) % 318) != 1)
        self.assertAlmostEqual(1 / breaks, 12, delta=0.6)
        counts = np.bincount(index.ravel(), minlength=318)
        self.assertLess(counts.std() / counts.mean(), 0.2)

    def test_the_gain_is_the_average_of_the_markets_and_the_draws_are_shared(self):
        rng = np.random.default_rng(2)
        static = rng.normal(0.005, 0.03, (3, 318))
        better = static + 0.004
        expected = np.mean([r.sharpe(b) - r.sharpe(s) for b, s in zip(better, static)])
        gain, p = r.bootstrap_p(better, static, 500, np.random.default_rng(3))
        self.assertAlmostEqual(gain, expected, places=12)
        self.assertLess(p, 0.01)
        same, p = r.bootstrap_p(static, static, 100, np.random.default_rng(3))
        self.assertEqual((same, p), (0.0, 1.0))
        one, _ = r.bootstrap_p(better[:1], static[:1], 10, np.random.default_rng(3))
        self.assertAlmostEqual(r.gains(better[[0, 0, 0]], static[[0, 0, 0]]), one, places=12)

    def test_it_agrees_with_the_us_gate_it_replicates(self):
        monthly, _ = r.simulate(r.daily_inputs(), json.loads(r.GATE.read_text(encoding="utf-8")))
        gain, p = r.bootstrap_p(np.array([monthly["timed"]]), np.array([monthly["static"]]), 4000, np.random.default_rng(4))
        gate = json.loads((ROOT / "docs/auditorias/momento-riesgo-1964-2018.json").read_text(encoding="utf-8"))
        self.assertAlmostEqual(gain, gate["sharpe_difference"], places=4)
        self.assertAlmostEqual(p, gate["bootstrap_p_one_sided"], delta=0.012)

    def test_the_second_implementation_only_differs_in_the_costs(self):
        gate = json.loads(r.GATE.read_text(encoding="utf-8"))
        for days, design in ((r.daily_inputs(), gate), (r.market_days(DESIGN, "japan"), DESIGN)):
            monthly, _ = r.simulate(days, design)
            period = design["period"]["first_month"], design["period"]["last_month"]
            for name in ("static", "timed"):
                free = list(r.net_returns(days, *period, name == "timed", cost=0).values())
                np.testing.assert_allclose(free, monthly[name], atol=1e-12)
                paid = list(r.net_returns(days, *period, name == "timed").values())
                self.assertTrue(all(b <= a for a, b in zip(free, paid)))
                self.assertGreater(sum(free) - sum(paid), 0)

    def test_published_verdicts_hold_with_the_costs_inside(self):
        costs = json.loads(r.COSTS.read_text(encoding="utf-8"))
        result = json.loads(r.OUTPUT.read_text(encoding="utf-8"))
        gate = json.loads((ROOT / "docs/auditorias/momento-riesgo-1964-2018.json").read_text(encoding="utf-8"))
        self.assertEqual((costs["us_1964_2018"]["verdict"], costs["abroad_1995_2021"]["verdict"]), (gate["verdict"], result["verdict"]))
        self.assertEqual(result["design_sha256"], hashlib.sha256(r.DESIGN.read_bytes()).hexdigest())
        self.assertEqual((gate["verdict"], result["verdict"]), ("supported", "inconclusive"))
        page = (ROOT / "dist/assets/js/ui/fund-view.mjs").read_text(encoding="utf-8")
        self.assertIn("respaldada en EE. UU. (1964–2018); en Europa, Japón y Asia-Pacífico (1995–2021) quedó inconclusa", page)

    def test_the_verdict_follows_the_registered_rule(self):
        self.assertEqual(r.decide(0.03, 0.04, -0.40, -0.41), "supported")
        self.assertEqual(r.decide(0.03, 0.04, -0.40, -0.43), "inconclusive")
        self.assertEqual(r.decide(0.03, 0.05, -0.40, -0.30), "inconclusive")
        self.assertEqual(r.decide(0.0, 0.5, -0.40, -0.30), "not-supported")

    def test_the_power_file_belongs_to_this_design(self):
        power = json.loads(r.POWER.read_text(encoding="utf-8"))
        self.assertEqual(power["months"], DESIGN["period"]["months"])
        registered = (ROOT / "docs/registro-momento-riesgo-replica.md").read_text(encoding="utf-8")
        for effect in ("none", "half_of_us", "as_us"):
            pair = [round(100 * power["verdicts"][f"{effect}/{k}"]["supported"]) for k in ("same_months", "independent")]
            self.assertIn("| {} %–{} % |".format(*pair), registered)


if __name__ == "__main__":
    unittest.main()
