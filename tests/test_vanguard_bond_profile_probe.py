"""The Vanguard probe reads the par curve with the 1966-2022 history's own rule."""
import json
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import web_proposal_history_inputs as inputs  # noqa: E402

RECORD = ROOT / "docs/auditorias/perfiles-vanguard-2026-12-28.json"


class ParCurveRule(unittest.TestCase):
    def setUp(self):
        self.record = json.loads(RECORD.read_text(encoding="utf-8"))
        curve = self.record["par_curve"]["curve"]
        names = {"bill": "DGS3MO", "y1": "DGS1", "y2": "DGS2", "y5": "DGS5", "y10": "DGS10", "y20": "DGS20"}
        self.curve = {key: np.array([curve[name]]) for key, name in names.items()}

    def test_each_comparison_uses_the_history_interpolation(self):
        funds = {f["symbol"]: f for f in self.record["funds"]}
        self.assertEqual(len(self.record["comparison"]), 6)
        for row in self.record["comparison"]:
            maturity = funds[row["symbol"]]["average_effective_maturity"]["value"]
            expected, _ = inputs.at_maturity(self.curve, maturity, self.curve["y20"])
            self.assertAlmostEqual(row["par_at_maturity"], float(expected[0]), places=8, msg=row["symbol"])

    def test_the_rule_covers_the_funds_maturities(self):
        maturities = [f["average_effective_maturity"]["value"] for f in self.record["funds"]]
        self.assertTrue(all(0.25 <= m for m in maturities))
        self.assertTrue(any(m >= 20 for m in maturities))  # VGLT reads the 20-year node, as TLT does in the history


if __name__ == "__main__":
    unittest.main()
