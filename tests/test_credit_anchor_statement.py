"""The verdict's statement on the credit anchor, tied to the files it describes."""
import glob
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERDICT = ROOT / "docs/conclusion-validacion-predictiva.md"
DESIGN = ROOT / "docs/estudio-propuesta-web-1966-2022-v1.json"
CORPORATE = {"LQD", "IGSB", "HYG"}
LAST_COUNTED = "2026-12-24"


def percent(x, digits=2):
    return f"{100 * x:.{digits}f} %".replace(".", ",")


def engine_conventions():
    text = (ROOT / "dist/assets/js/research-model.mjs").read_text(encoding="utf-8")
    block = text[text.index("export const CREDIT_CONVENTIONS"):text.index("export function bondAssumptions")]
    return {s: float(v) for s, v in re.findall(r"(\w+): \{ expectedLoss: ([0-9.]+)", block)}


class CreditAnchorStatementTests(unittest.TestCase):
    def setUp(self):
        self.text = VERDICT.read_text(encoding="utf-8")
        self.design = json.loads(DESIGN.read_text(encoding="utf-8"))

    def test_the_engine_losses_are_the_deployed_conventions(self):
        conventions = engine_conventions()
        self.assertEqual({k: conventions[k] for k in ("AGG", "LQD", "IGSB", "HYG")},
                         {"AGG": 0.0008, "LQD": 0.0025, "IGSB": 0.0025, "HYG": 0.02})
        self.assertIn("0,08 % al año en AGG, 0,25 % en LQD e IGSB y 2 % en HYG", self.text)

    def test_the_losses_that_reproduce_the_funds_are_the_sealed_ones(self):
        realized, extra = self.design["funds"]["realized_credit_loss"], self.design["engine_credit_loss_extra_return"]
        conventions = engine_conventions()
        for symbol, loss in realized.items():
            self.assertAlmostEqual(loss - conventions[symbol], extra[symbol], places=9)
        quoted = f"{percent(realized['AGG'])}, {percent(realized['LQD'])} y {percent(realized['IGSB'])} al año"
        self.assertEqual(quoted, "0,82 %, 1,07 % y 1,16 % al año")
        self.assertIn(quoted, self.text)
        points = f"entre {100 * min(extra.values()):.1f} y {100 * max(extra.values()):.1f} puntos al año más".replace(".", ",")
        self.assertEqual(points, "entre 0,7 y 0,9 puntos al año más")
        self.assertIn(points, self.text)

    def test_the_share_of_credit_in_the_sealed_proposals(self):
        weights = []
        for path in sorted(glob.glob(str(ROOT / "data/forecasts/2026-*.json"))):
            if Path(path).stem > LAST_COUNTED:
                continue
            positions = json.loads(Path(path).read_text(encoding="utf-8"))["positions"]
            weights.append(sum(p["weight"] for p in positions if p["symbol"] in CORPORATE))
        held = sum(1 for w in weights if w > 0)
        mean = sum(weights) / len(weights)
        self.assertIn(f"{held} de las {len(weights)} propuestas selladas hasta el 24-dic-2026, con un {round(100 * mean)} % de media",
                      self.text)


if __name__ == "__main__":
    unittest.main()
