"""Registered 1, 3 and 12-month test: arithmetic, sealed inputs and verdict rules."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from scripts.holdout_horizon_score import (DESIGN, OUTPUT, ROOT, block_bootstrap, origins, reference, score, verdicts)
from scripts.holdout_ranking_score import read_sealed, sha256
from scripts.confirmatory_fixed_b_stress import bartlett_statistics, monte_carlo_pvalues
from tests.test_holdout_ranking_score import COLUMNS, packed


def synthetic(folder, informed, months=60, stocks=50, seed=3):
    """The engine knows the drift of every stock, or draws it at random; earnings yield knows nothing."""
    rng = np.random.Generator(np.random.PCG64(seed))
    drift = rng.normal(.10, .12, stocks)
    monthly = drift/12 + .04*rng.normal(size=(months, 1)) + .05*rng.normal(size=(months, stocks))
    cuts = [f"{2011 + k//12}-{k % 12 + 1:02d}-28" for k in range(months)]
    windows = {c: {"market_return": 0.0, "risk_free_return": 0.0, "sessions": 21} for c in cuts}
    panel, outcomes, horizons = [], [], []
    for k, cut in enumerate(cuts):
        for i in range(stocks):
            anchor = drift[i] if informed else rng.normal(.10, .12)
            panel.append([cut, f"S{i}", f"sector {i % 4}", 1/stocks, "verified", "forecast", anchor, 0, 1, rng.normal(), 0,
                          *[0]*(len(COLUMNS) - 11)])
            outcomes.append([cut, f"S{i}", monthly[k, i], "complete", 2, 0])
            chain = lambda h: np.prod(1 + monthly[k:k + h, i]) - 1 if k + h <= months else ""
            horizons.append([cut, f"S{i}", 500, drift[i]/252 + rng.normal(0, .0006), chain(3), "member", chain(12), "member"])
    files = {"panel": packed(COLUMNS, panel), "windows": json.dumps({"windows": windows}).encode(),
             "outcomes": packed(("cut", "ticker", "total_return", "rule", "sources", "spread"), outcomes),
             "horizons": packed(("cut", "ticker", "training_returns", "training_mean", "return_3m", "rule_3m",
                                 "return_12m", "rule_12m"), horizons)}
    design = json.loads(DESIGN.read_text(encoding="utf-8"))
    for name, content in files.items():
        (folder / name).write_bytes(content)
        design["sealed_files"][name] = {"path": name, "sha256": sha256(folder / name)}
    design["statistics"].update(lags={"1": 8, "3": 10, "12": 16}, reference_draws=5000, bootstrap_draws=500)
    return design


class HoldoutHorizonTests(unittest.TestCase):
    def test_an_informed_engine_is_supported_and_a_random_one_is_not(self):
        for informed in (True, False):
            with tempfile.TemporaryDirectory() as tmp:
                design = synthetic(Path(tmp), informed)
                report = score(design, Path(tmp))
            self.assertEqual({k: v["origins"] for k, v in report["coverage"].items()}, {"1": 60, "3": 58, "12": 49})
            for k, verdict in report["verdicts"].items():
                self.assertEqual(verdict == "supported", informed, (k, verdict))

    def test_forecasts_and_windows(self):
        with tempfile.TemporaryDirectory() as tmp:
            design = synthetic(Path(tmp), True)
            panel, outcomes, windows = read_sealed(design, Path(tmp))
            from scripts.holdout_horizon_score import read_horizons
            horizons = read_horizons(design, Path(tmp))
            rows, missing = origins(panel, outcomes, windows, horizons, 3)
            first = [r for r in panel if r["cut"] == rows[0]["cut"]][0]
            train = [r for r in horizons if r["cut"] == rows[0]["cut"]][0]
            self.assertEqual((rows[0]["sessions"], missing), (63, 0))
            self.assertAlmostEqual(rows[0]["engine"][0], (1 + float(first["anchor"]))**(63/252) - 1, 12)
            self.assertAlmostEqual(rows[0]["own_mean"][0], (1 + float(train["training_mean"]))**63 - 1, 12)
            self.assertEqual(len(set(rows[0]["common_mean"])), 1)
            (Path(tmp) / "horizons").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "horizons differs"):
                read_horizons(design, Path(tmp))

    def test_the_reference_holds_its_size_with_overlapping_windows(self):
        rng, n, months = np.random.Generator(np.random.PCG64(8)), 127, 12
        ref = reference(n, months, 36, 20000, 4)
        total = np.cumsum(np.c_[np.zeros(4000), rng.standard_normal((4000, n + months - 1))], axis=1)
        p = monte_carlo_pvalues(bartlett_statistics(total[:, months:] - total[:, :-months], 36), ref)
        self.assertAlmostEqual(float((p < .05).mean()), .05, delta=.015)
        self.assertIsNone(block_bootstrap(np.arange(40.), 12, 10, 1))
        self.assertLess(block_bootstrap(1 + .01*rng.standard_normal(60), 12, 500, 1), .01)

    def test_verdict_rules(self):
        design = json.loads(DESIGN.read_text(encoding="utf-8"))
        names = list(design["primary_claims"])
        test = lambda p, high, error=1.0: {"one_sided_p": p, "interval95": [-1, high], "reference_error": error}
        tests, common = {k: test(.5, .5) for k in names}, {k: test(.5, .5) for k in names if k.startswith("mse")}
        self.assertEqual(set(verdicts(tests, common, design).values()), {"inconclusive"})
        tests["mse:12"], tests["ic:12"] = test(.007, .5), test(.0084, .5)
        out = verdicts(tests, common, design)
        # Holm over seven: 0.05/7 = 0.00714 and 0.05/6 = 0.00833. Better than its own mean but not than the common one.
        self.assertEqual((out["mse:12"], out["ic:12"]), ("inconclusive", "inconclusive"))
        self.assertEqual(verdicts(tests, {**common, "mse:12": test(.5, .04)}, design)["mse:12"], "not-supported")
        self.assertEqual(verdicts(tests, {**common, "mse:12": test(.04, .5)}, design)["mse:12"], "supported")
        tests["ic:3"], tests["mse:3"] = test(.6, .029), test(.6, .014)
        out = verdicts(tests, common, design)
        self.assertEqual((out["ic:3"], out["mse:3"]), ("not-supported", "not-supported"))

    def test_registered_files(self):
        design = json.loads(DESIGN.read_text(encoding="utf-8"))
        for item in (*design["sealed_files"].values(), design["code"]["scorer"], design["code"]["shared"]):
            self.assertEqual(sha256(ROOT / item["path"]), item["sha256"], item["path"])
        if OUTPUT.exists():
            report = json.loads(OUTPUT.read_text(encoding="utf-8"))
            self.assertEqual(report["design_sha256"], sha256(DESIGN))
            self.assertEqual(verdicts(report["primary"], report["against_common_mean"], copy.deepcopy(design)), report["verdicts"])


if __name__ == "__main__":
    unittest.main()
