"""The prospective counters of the plan are those of the file versions it names."""
import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def committed(commit, path):
    return json.loads(subprocess.run(["git", "show", f"{commit}:{path}"], cwd=ROOT, check=True, capture_output=True).stdout)


class PlanProspectiveCounters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = (ROOT / "docs/plan-validacion-predictiva.md").read_text(encoding="utf-8")
        found = re.search(r"en sus versiones de los commits \[`([0-9a-f]{8})`\]\([^)]*\) y \[`([0-9a-f]{8})`\]\([^)]*\), actualizados el "
                          r"(\d+)-dic-2026 a las (\d\d:\d\d) y (\d\d:\d\d) UTC", cls.plan)
        if not found:
            raise AssertionError("the plan no longer names the file versions of its prospective counters")
        cls.signal_commit, cls.simulator_commit, cls.day, cls.signal_time, cls.simulator_time = found.groups()
        cls.signal = committed(cls.signal_commit, "dist/data/signal-validation.json")
        cls.simulator = committed(cls.simulator_commit, "dist/data/simulator-validation.json")

    def test_the_named_versions_have_the_stated_times(self):
        self.assertEqual(self.signal["updated_at"][:16], f"2026-12-{int(self.day):02d}T{self.signal_time}")
        self.assertEqual(self.simulator["updated_at"][:16], f"2026-12-{int(self.day):02d}T{self.simulator_time}")
        observed = re.search(r"con mercado observado al (\d+)-dic\. Son una fotografía", self.plan).group(1)
        self.assertEqual(self.signal["observed_price_as_of"], f"2026-12-{int(observed):02d}")

    def test_the_exact_kernel_row_is_that_version(self):
        h = self.simulator["horizons"]
        scored = "/".join(str(h[k]["scored_origins"]) for k in ("1", "5", "21"))
        separate = "/".join(str(h[k]["nonoverlapping_origins"]) for k in ("1", "5", "21"))
        self.assertIn(f"| Núcleo exacto prospectivo | {self.simulator['sealed']} sellos; {scored} orígenes puntuados a 1/5/21 sesiones, "
                      f"de ellos {separate} sin solapamiento |", self.plan)

    def test_the_monthly_signal_row_is_that_version(self):
        cohorts = self.signal["cohorts"]
        self.assertEqual((self.signal["sealed"], len(cohorts)), (3, 3))
        self.assertEqual(sum(c["horizons"]["21"]["mature_origins"] for c in cohorts.values()), 2)
        self.assertTrue(all(c["horizons"]["21"]["mature_origins"] <= 1 for c in cohorts.values()))
        self.assertEqual(sum(c["horizons"][h]["mature_origins"] for c in cohorts.values() for h in ("63", "252")), 0)
        self.assertIn("| Señal mensual prospectiva | 3 sellos publicados, en 3 cohortes de código distintas; a 21 sesiones han madurado 2 "
                      "(uno por cohorte), a 63 y 252 ninguno |", self.plan)


if __name__ == "__main__":
    unittest.main()
