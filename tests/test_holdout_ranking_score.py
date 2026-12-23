"""Registered 2011-2022 ranking test: arithmetic, sealed inputs and verdict rules."""
import copy
import csv
import gzip
import io
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from scripts.holdout_ranking_followup import OUTPUT as FOLLOWUP, power
from scripts.holdout_ranking_score import (DESIGN, OUTPUT, ROOT, TRAITS, describe, ranks, reference, score,
                                           sector_spearman, sha256, spearman, verdicts)

COLUMNS = ("cut", "ticker", "sector", "index_weight", "binding", "status", "anchor", "alpha", "beta",
           "earnings_yield", "composite", *TRAITS)


def packed(columns, rows):
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(columns)
    writer.writerows(rows)
    return gzip.compress(text.getvalue().encode(), mtime=0)


def synthetic(folder, skill, months=48, stocks=80, seed=5):
    """Sealed files where the forecasts explain `skill` of the return ranking and earnings yield nothing."""
    rng = np.random.Generator(np.random.PCG64(seed))
    panel, outcomes, windows = [], [], {}
    for k in range(months):
        cut = f"{2011 + k//12}-{k % 12 + 1:02d}-28"
        windows[cut] = {"market_return": float(rng.normal(.01, .04)), "risk_free_return": .001}
        for i in range(stocks):
            signal, beta, status = rng.normal(), 1 + .3*rng.normal(), "unavailable" if i % 10 == 0 else "forecast"
            panel.append([cut, f"S{i}", f"sector {i % 4}", 1/stocks, "verified", status, *(
                (signal, signal, beta, rng.normal()) if status == "forecast" else ("", "", "", "")), signal,
                *rng.normal(size=len(TRAITS))])
            own = .08*(skill*signal + np.sqrt(1 - skill**2)*rng.normal())
            outcomes.append([cut, f"S{i}", .001 + own + beta*(windows[cut]["market_return"] - .001), "complete", 2, 0])
    files = {"panel": packed(COLUMNS, panel), "windows": json.dumps({"windows": windows}).encode(),
             "outcomes": packed(("cut", "ticker", "total_return", "rule", "sources", "spread"), outcomes)}
    design = json.loads(DESIGN.read_text(encoding="utf-8"))
    for name, content in files.items():
        (folder / name).write_bytes(content)
        design["sealed_files"][name] = {"path": name, "sha256": sha256(folder / name)}
    design["period"].update(months=months, first_cut_after_article="2013-01-01")
    design["statistics"].update(lags=9, reference_draws=5000, largest_stocks=30)
    return design


class HoldoutRankingTests(unittest.TestCase):
    def test_rank_correlations(self):
        self.assertEqual(ranks([3, 1, 1, 2]).tolist(), [4, 1.5, 1.5, 3])
        x = np.arange(12.)
        self.assertAlmostEqual(spearman(x, np.exp(x)), 1)
        self.assertAlmostEqual(spearman(x, -x), -1)
        # 1 - 6*sum(d^2)/(n(n^2-1)) with one swapped pair; missing values leave the comparison
        self.assertAlmostEqual(spearman(np.array([1, 2, 3, 4, np.nan]), np.array([1, 3, 2, 4, 9.])), 1 - 12/60)
        sector = np.repeat(["a", "b", "small"], [6, 5, 1])
        shifted = x + np.repeat([100, 0, 50], [6, 5, 1])
        self.assertLess(spearman(x, shifted), .5)
        self.assertAlmostEqual(sector_spearman(x, shifted, sector, 5), 1)

    def test_statistic_matches_its_reference(self):
        x = np.random.Generator(np.random.PCG64(3)).normal(.02, .1, 138)
        ref = reference(138, 0, 20000, 1)
        d = describe(x, 0, ref)
        self.assertAlmostEqual(d["standard_error"], x.std()/np.sqrt(138))
        self.assertAlmostEqual(d["statistic"], d["mean"]/d["standard_error"])
        self.assertAlmostEqual((d["interval95"][1] - d["mean"])/d["standard_error"], 1.98, delta=.05)

    def test_planted_skill_is_found_and_shuffled_returns_are_not(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            design = synthetic(folder, .25)
            report = score(design, folder)
            self.assertEqual(report["verdicts"], {"H1": "supported", "H2": "supported", "H3": "supported",
                                                  "engine_stock_ranking": "supported", "published_model_is_candidate": False})
            self.assertAlmostEqual(report["primary"]["H2"]["mean"], .24, delta=.04)
            self.assertGreater(report["best_fifth"]["alpha"]["annual_gross"], .1)
            self.assertEqual(report["coverage"]["stocks_with_forecast"], [72, 72, 72])
            shuffled = score(design, folder, permuted=1)
            self.assertTrue(shuffled["permuted_returns"])
            self.assertNotIn("supported", [shuffled["verdicts"][k] for k in ("H1", "H2", "H3")])
            (folder / "outcomes").write_bytes((folder / "outcomes").read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "outcomes differs"):
                score(design, folder)

    def test_verdict_rules(self):
        design = json.loads(DESIGN.read_text(encoding="utf-8"))
        cell = lambda p, mean=.04, top=.06: {"one_sided_p": p, "mean": mean, "interval95": [0, top]}
        good = {k: cell(.001) for k in ("H1", "H2", "H3")}
        extra = {**{k + "|sector": cell(.01) for k in good}, "H3|after_article": cell(.1),
                 "composite_minus_engine": cell(.4, .01)}
        self.assertEqual(verdicts(good, extra, design)["engine_stock_ranking"], "supported")
        self.assertTrue(verdicts(good, extra, design)["published_model_is_candidate"])
        weak = {**extra, "H2|sector": cell(.2)}
        self.assertEqual(verdicts(good, weak, design)["engine_stock_ranking"], "inconclusive")
        # Holm: 0.03 passes alone but not as the smallest of three
        three = {k: cell(.03) for k in good}
        self.assertEqual(verdicts(three, extra, design)["H1"], "inconclusive")
        none = {**good, "H2": cell(.6, 0, .01)}
        self.assertEqual(verdicts(none, extra, design)["engine_stock_ranking"], "not-supported")
        late = copy.deepcopy(extra)
        late["H3|after_article"]["mean"] = -.01
        self.assertFalse(verdicts(good, late, design)["published_model_is_candidate"])

    def test_registration_is_frozen(self):
        design = json.loads(DESIGN.read_text(encoding="utf-8"))
        self.assertFalse(design["post_hoc_changes_permitted"])
        self.assertFalse(design["engine"]["parameters_changed"])
        for item in (*design["sealed_files"].values(), design["code"]["scorer"], design["code"]["signals"]):
            self.assertEqual(sha256(ROOT / item["path"]), item["sha256"], item["path"])

    def test_published_result_belongs_to_the_registration(self):
        design, report = (json.loads(p.read_text(encoding="utf-8")) for p in (DESIGN, OUTPUT))
        self.assertEqual(report["design_sha256"], sha256(DESIGN))
        self.assertFalse(report["permuted_returns"])
        self.assertEqual(report["verdicts"], verdicts(report["primary"], report["descriptive"], design))
        self.assertEqual(json.loads(FOLLOWUP.read_text(encoding="utf-8"))["score_sha256"], sha256(OUTPUT))

    def test_power_starts_at_the_level_and_grows_with_months(self):
        level, short, long = power(0, .1, 60, 59, (.05,), 4000)[0], power(.03, .1, 60, 59, (.05,), 4000)[0], power(.03, .1, 240, 239, (.05,), 4000)[0]
        self.assertAlmostEqual(level, .05, delta=.02)
        self.assertLess(level + .2, short)
        self.assertLess(short + .1, long)


if __name__ == "__main__":
    unittest.main()
