"""The frozen-input audit of the share-basis rule is the archived run of the collector's own rule."""
import json
import subprocess
import unittest
from pathlib import Path

from scripts import refresh_data

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs/auditorias/base-por-accion-2026-12-26.json"
STABILITY = ROOT / "docs/auditorias/estabilidad-propuesta-sellada-2026-12-24.json"


def turnover(a, b):
    x = {p["symbol"]: p["weight"] for p in a}
    y = {p["symbol"]: p["weight"] for p in b}
    return sum(abs(x.get(s, 0) - y.get(s, 0)) for s in set(x) | set(y)) / 2


class ShareBasisAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(AUDIT.read_text(encoding="utf-8"))
        cls.stability = json.loads(STABILITY.read_text(encoding="utf-8"))

    def test_it_is_the_seal_computation_with_the_collectors_rule(self):
        script = (ROOT / "scripts/share_basis_audit.mjs").read_text(encoding="utf-8")
        collector = (ROOT / "scripts/refresh_data.py").read_text(encoding="utf-8")
        self.assertIn("composeMultiStart(market, preset.settings, preset.overrides, preset.rules, SEARCH)", script)
        self.assertIn("refresh_data.eps_share_basis_problem(asset, market['price_as_of'])", script)
        # The audit blocks as the collector does: same flag, value kept aside, EPS removed.
        self.assertIn('export const FLAG = "eps_share_basis_change_unlisted";', script)
        self.assertIn('eps_share_basis_problem(asset, cutoff), "eps_share_basis_change_unlisted"', collector)
        self.assertIn("asset.financials.eps_unverified = asset.financials.eps;", script)
        self.assertEqual(self.audit["search"], self.stability["search"])
        self.assertEqual(self.audit["engine_version"], self.stability["engine_version"])
        self.assertTrue(self.audit["research_only"] and self.audit["frozen_inputs"])

    def test_the_days_and_inputs_are_those_of_the_stability_audit(self):
        # That audit checks each input against the SHA-256 the seal recorded.
        rows = self.audit["proposals"]["rows"]
        reference = {row["date"]: row for row in self.stability["rows"]}
        self.assertEqual([row["date"] for row in rows], sorted(reference))
        for row in rows:
            same = reference[row["date"]]
            self.assertEqual((row["market_commit"], row["volatility_commit"], row["sealed"]),
                             (same["market_commit"], same["volatility_commit"], same["sealed"]), row["date"])

    def test_the_summary_follows_from_the_rows(self):
        proposals = self.audit["proposals"]
        rows = proposals["rows"]
        for row in rows:
            self.assertEqual(row["reproduced"], turnover(row["sealed"], row["rerun_sealed_seed"]) < 1e-9)
            self.assertAlmostEqual(row["turnover_from_the_rule"],
                                   turnover(row["rerun_sealed_seed"], row["with_rule"]), places=12)
            if not row["blocked"]:
                self.assertEqual(row["with_rule"], row["rerun_sealed_seed"])
        self.assertEqual(proposals["days"], len(rows))
        self.assertEqual(proposals["reproduced"], sum(row["reproduced"] for row in rows))
        self.assertEqual(proposals["days_with_a_blocked_stock"], sum(bool(row["blocked"]) for row in rows))
        self.assertEqual(proposals["blocked_symbols"], sorted({s for row in rows for s in row["blocked"]}))
        self.assertEqual(proposals["days_the_rule_moves"], sum(row["turnover_from_the_rule"] > 1e-9 for row in rows))
        self.assertAlmostEqual(proposals["mean_turnover_from_the_rule"],
                               sum(row["turnover_from_the_rule"] for row in rows) / len(rows), places=12)
        self.assertEqual(proposals["for_comparison_same_day_other_seed"], self.stability["same_day_other_seed"])

    def test_the_collectors_rule_blocks_only_hon_in_the_last_snapshot(self):
        row = self.audit["proposals"]["rows"][-1]
        market = json.loads(subprocess.run(["git", "show", f"{row['market_commit']}:dist/data/market.json"],
                                           cwd=ROOT, capture_output=True, check=True).stdout)
        blocked = [asset["symbol"] for asset in market["assets"]
                   if asset.get("type") == "stock" and asset.get("financials")
                   and refresh_data.eps_share_basis_problem(asset, market["price_as_of"])]
        self.assertEqual(blocked, row["blocked"])
        self.assertEqual(blocked, ["HON"])

    def test_each_monthly_signal_reproduces_and_only_hon_leaves(self):
        months = sorted(path.name[:7] for path in (ROOT / "data/signal-validation/forecasts").glob("*.json.gz")
                        if path.name[:7] <= self.audit["proposals"]["last_date"][:7])
        signals = self.audit["signals"]
        self.assertEqual([signal["month"] for signal in signals], months)
        for signal in signals:
            self.assertTrue(signal["reproduced_with_current_code"], signal["month"])
            self.assertEqual(signal["blocked"], ["HON"])
            hon = signal["blocked_rows"]["HON"]
            self.assertEqual((hon["sealed"]["status"], hon["with_rule"]["status"]), ("sealed", "unavailable-at-issue"))
            self.assertAlmostEqual(hon["sealed"]["effective_eps"], 14.78)
            # The other stocks keep their raw signal; HON only leaves the cross-section and SPY's anchor.
            self.assertEqual(signal["largest_change_of_the_other_stocks"]["raw_signal"], 0)
            self.assertEqual(signal["rank_correlation_of_the_other_stocks"]["stocks"], signal["sealed_stocks"] - 1)


if __name__ == "__main__":
    unittest.main()
