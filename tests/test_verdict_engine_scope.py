"""Uses in the verdict that depend on what the engine can actually compute."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class VerdictEngineScopeTests(unittest.TestCase):
    def test_the_engine_never_estimates_stocks_at_ten_years(self):
        policy = (ROOT / "dist/assets/js/policy.mjs").read_text(encoding="utf-8")
        preset = (ROOT / "dist/assets/js/reference-preset.mjs").read_text(encoding="utf-8")
        low, high = map(float, re.search(r'range\(value\.horizon, ([0-9.]+), ([0-9.]+), "el horizonte"\)', policy).groups())
        self.assertEqual((low, high), (0.25, 5.0))
        self.assertIn('model: "merton", horizon: 1,', preset)
        verdict = (ROOT / "docs/conclusion-validacion-predictiva.md").read_text(encoding="utf-8")
        self.assertIn("| Estimar acciones a diez años | Sí, con datos de EE. UU. El motor no da esa cifra: estima a cinco años "
                      "como mucho, y a uno y a cinco no está respaldado |", verdict)
        for horizon in ("un año", "cinco años"):
            rows = [line for line in verdict.splitlines() if line.startswith(f"| Los beneficios anticipan las acciones a {horizon} |")]
            self.assertEqual(len(rows), 1)
            self.assertIn("[**No respaldada**]", rows[0])


if __name__ == "__main__":
    unittest.main()
