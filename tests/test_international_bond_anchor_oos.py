import copy
import csv
import gzip
import hashlib
import io
import json
import math
import unittest
from pathlib import Path

from scipy.stats import t as student

from scripts import international_bond_anchor_oos as b
from scripts import international_bond_inputs as inputs

ROOT = Path(__file__).resolve().parents[1]
DESIGN = json.loads(b.DESIGN.read_text(encoding="utf-8"))


def country(start=1950, end=1965, changes=None):
    """Synthetic yearly rows: rates in percent, returns in decimals."""
    rows = {y: {"ltrate": 5.0 + (y % 3), "stir": 3.0 + (y % 2), "bond_tr": 0.01 * (y % 7), "bill_rate": 0.002 * (y % 5)}
            for y in range(start, end + 1)}
    for (year, key), value in (changes or {}).items():
        rows[year][key] = value
    return rows


def design(first=1959, last=1963):
    d = copy.deepcopy(DESIGN)
    d["sample"].update(first_origin_year=first, last_origin_year=last)
    return d


class RegistrationTests(unittest.TestCase):
    def test_the_registration_pins_the_archive_and_the_evaluator(self):
        data = (ROOT / DESIGN["data"]["path"]).read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), DESIGN["data"]["sha256"])
        self.assertEqual(hashlib.sha256((ROOT / "scripts/international_bond_anchor_oos.py").read_bytes()).hexdigest(),
                         DESIGN["evaluation_script_sha256"])
        self.assertEqual(DESIGN["data"]["source_sha256"], inputs.SOURCE_SHA256)
        with self.assertRaises(ValueError):
            b.load({**DESIGN, "data": {**DESIGN["data"], "sha256": "0" * 64}})
        self.assertFalse(DESIGN["post_hoc_changes_permitted"])

    def test_the_archive_keeps_the_registered_layout_and_its_licence(self):
        raw = gzip.decompress((ROOT / DESIGN["data"]["path"]).read_bytes()).decode("utf-8")
        rows = list(csv.DictReader(io.StringIO(raw)))
        self.assertEqual(tuple(rows[0]), inputs.COLUMNS)
        self.assertEqual(len(rows), 16 * 151)
        self.assertEqual({r["country"] for r in rows}, set(DESIGN["countries"]) | {"USA"})
        self.assertEqual({int(r["year"]) for r in rows}, set(range(1870, 2021)))
        self.assertEqual(set(DESIGN["countries"]) | {"USA"}, set(inputs.COUNTRIES))
        readme = (ROOT / "data/historical/international-bonds-v1/README.md").read_text(encoding="utf-8")
        for needed in ("CC BY-NC-SA 4.0", "Rate of Return on Everything", "Macrofinancial History", inputs.SOURCE_SHA256):
            self.assertIn(needed, readme)

    def test_the_document_states_the_registered_rule_and_sensitivity(self):
        text = (ROOT / "docs/registro-bonos-internacionales.md").read_text(encoding="utf-8")
        for needed in ("estudio-bonos-internacionales-v1.json", "1960 a 2020", "61 años", "R² > 0 y p < 0,05", "R² ≤ 0",
                       "antes de calcular"):
            self.assertIn(needed, text)
        self.assertEqual(len(DESIGN["countries"]), 15)
        table = b.sensitivity(DESIGN)
        self.assertEqual(table, DESIGN["sensitivity"])
        for claim in ("yield_anchor", "term_spread"):
            for effect in ("as_us", "half_of_us", "none"):
                cells = " · ".join(f"{round(100 * table[f'{claim}/{effect}/rho={rho}'])} %"
                                   for rho in DESIGN["sensitivity_assumptions"]["cross_country_correlations"])
                self.assertIn(cells, text)


class RecordTests(unittest.TestCase):
    def test_the_benchmark_only_uses_values_realized_by_the_origin(self):
        rows = country()
        recs = b.records(rows, "yield_anchor", design())
        self.assertEqual([r[0] for r in recs], ["1960", "1961", "1962", "1963", "1964"])
        year, forecast, benchmark, realized = recs[0]
        self.assertAlmostEqual(forecast, rows[1959]["ltrate"] / 100)
        self.assertAlmostEqual(benchmark, sum(rows[y]["bond_tr"] for y in range(1950, 1960)) / 10)
        self.assertAlmostEqual(realized, rows[1960]["bond_tr"])
        later = country(changes={(1960, "bond_tr"): 0.9, (1961, "bond_tr"): -0.9})
        self.assertEqual(b.records(later, "yield_anchor", design())[0][1:3], recs[0][1:3])

    def test_a_country_year_needs_its_forecast_its_outcome_and_ten_benchmark_years(self):
        gaps = country(changes={(1960, "ltrate"): None, (1962, "bond_tr"): None})
        self.assertEqual([r[0] for r in b.records(gaps, "yield_anchor", design())], ["1960", "1963", "1964"])
        short = country(start=1951)
        self.assertEqual([r[0] for r in b.records(short, "yield_anchor", design())], ["1961", "1962", "1963", "1964"])
        holes = country(changes={(1955, "bond_tr"): None})
        self.assertEqual(b.records(holes, "yield_anchor", design())[0][0], "1961")
        self.assertAlmostEqual(b.records(holes, "yield_anchor", design())[0][2],
                               sum(holes[y]["bond_tr"] for y in range(1950, 1961) if y != 1955) / 10)

    def test_the_spread_forecasts_the_bond_return_over_bills(self):
        rows = country(changes={(1961, "stir"): None, (1958, "bill_rate"): None})
        recs = b.records(rows, "term_spread", design())
        # 1960 lacks a tenth benchmark year (no 1958 bill), 1962 lacks the 1961 short rate.
        self.assertEqual([r[0] for r in recs], ["1961", "1963", "1964"])
        _, forecast, benchmark, realized = recs[0]
        self.assertAlmostEqual(forecast, (rows[1960]["ltrate"] - rows[1960]["stir"]) / 100)
        self.assertAlmostEqual(realized, rows[1961]["bond_tr"] - rows[1961]["bill_rate"])
        excess = [rows[y]["bond_tr"] - rows[y]["bill_rate"] for y in range(1950, 1961) if y != 1958]
        self.assertEqual(len(excess), 10)
        self.assertAlmostEqual(benchmark, sum(excess) / 10)
        with self.assertRaises(ValueError):
            b.records(rows, "dividend_yield", design())

    def test_an_earlier_first_origin_does_not_shorten_the_benchmark(self):
        rows = country(changes={(1958, "bill_rate"): None})
        self.assertEqual(b.records(rows, "term_spread", design(first=1955))[0][0], "1961")


class PooledTests(unittest.TestCase):
    def test_pooled_score_matches_a_hand_computation(self):
        panel = {"A": [("2001", 0.05, 0.04, 0.06), ("2002", 0.03, 0.04, 0.01), ("2003", 0.04, 0.05, 0.07)],
                 "B": [("2001", 0.02, 0.03, 0.00), ("2003", 0.06, 0.04, 0.05)]}
        every = [r for recs in panel.values() for r in recs]
        r2 = 1 - sum((r - a) ** 2 for _, a, _, r in every) / sum((r - h) ** 2 for _, _, h, r in every)

        def f(a, h, r):
            return (r - h) ** 2 - ((r - a) ** 2 - (a - h) ** 2)
        means = [(f(0.05, 0.04, 0.06) + f(0.02, 0.03, 0.00)) / 2, f(0.03, 0.04, 0.01),
                 (f(0.04, 0.05, 0.07) + f(0.06, 0.04, 0.05)) / 2]
        mean = sum(means) / 3
        sd = math.sqrt(sum((m - mean) ** 2 for m in means) / 2)
        s = b.pooled(panel)
        self.assertEqual((s["country_years"], s["years"], s["first_year"], s["last_year"]), (5, 3, "2001", "2003"))
        self.assertAlmostEqual(s["r2_os"], r2, places=12)
        self.assertAlmostEqual(s["clark_west_t"], mean / (sd / math.sqrt(3)), places=12)
        self.assertAlmostEqual(s["p_one_sided"], float(student.sf(mean / (sd / math.sqrt(3)), 2)), places=12)

    def test_a_shock_common_to_every_country_counts_once(self):
        rows = country(end=1990)
        one = {"A": b.records(rows, "yield_anchor", design(last=1985))}
        twins = {"A": one["A"], "B": list(one["A"]), "C": list(one["A"])}
        a, c = b.pooled(one), b.pooled(twins)
        self.assertEqual((c["country_years"], c["years"]), (3 * a["country_years"], a["years"]))
        for key in ("r2_os", "clark_west_t", "p_one_sided"):
            self.assertAlmostEqual(a[key], c[key], places=12)

    def test_the_verdict_follows_the_registered_rule(self):
        self.assertEqual(b.verdict({"r2_os": 0.0, "p_one_sided": 0.001}), "not-supported")
        self.assertEqual(b.verdict({"r2_os": 0.01, "p_one_sided": 0.05}), "inconclusive")
        self.assertEqual(b.verdict({"r2_os": 0.01, "p_one_sided": 0.049}), "supported")

    def test_the_rule_and_the_samples_are_the_registered_ones(self):
        self.assertEqual(DESIGN["benchmark"], {**DESIGN["benchmark"], "first_year": 1950, "minimum_years": 10})
        self.assertEqual((DESIGN["sample"]["first_origin_year"], DESIGN["sample"]["last_origin_year"]), (1959, 2019))
        self.assertEqual(DESIGN["sensitivity_assumptions"]["forecast_years"],
                         DESIGN["sample"]["last_origin_year"] - DESIGN["sample"]["first_origin_year"] + 1)
        self.assertEqual(list(DESIGN["claims"]), DESIGN["verdict_rule"]["applied_separately_to"])


class ResultTests(unittest.TestCase):
    """Added with the result, after the single registered run of 25-dic-2026 07:43 UTC."""

    def test_the_archived_result_is_the_registered_run(self):
        stored = json.loads(b.OUTPUT.read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(b.run(DESIGN))), stored)

    def test_the_document_reports_the_archived_figures(self):
        stored = json.loads(b.OUTPUT.read_text(encoding="utf-8"))
        text = (ROOT / "docs/registro-bonos-internacionales.md").read_text(encoding="utf-8")
        for claim, positive in (("yield_anchor", "15 de 15"), ("term_spread", "12 de 15")):
            p = stored[claim]["primary"]
            self.assertEqual(stored[claim]["verdict"], "supported")
            self.assertEqual((p["country_years"] > 900, p["years"]), (True, 61))
            self.assertIn(f"**+{100 * p['r2_os']:.1f} %**".replace(".", ","), text)
            self.assertIn(f"t = {p['clark_west_t']:.2f}".replace(".", ","), text)
            self.assertLess(p["p_one_sided"], 0.001)
            self.assertEqual(f"{stored[claim]['countries_with_positive_r2']} de 15", positive)
            self.assertIn(positive, text)


class CorrectionTests(unittest.TestCase):
    """Added with the correction of 25-dic-2026: the engine has no yield for BNDX."""

    def test_the_correction_matches_the_funds_the_engine_can_anchor(self):
        from scripts.distributions import DISTRIBUTION_URLS, PROFILE_FUNDS
        research = (ROOT / "dist/assets/js/research-model.mjs").read_text(encoding="utf-8")
        initial = research[research.index("INITIAL_BOND_PROFILES"):research.index("CREDIT_CONVENTIONS")]
        self.assertEqual(len(PROFILE_FUNDS), 12)
        self.assertTrue(all("ishares.com" in DISTRIBUTION_URLS[s] for s in PROFILE_FUNDS))
        self.assertNotIn("BNDX", PROFILE_FUNDS)
        self.assertNotIn("BNDX", initial)
        registration = (ROOT / "docs/registro-bonos-internacionales.md").read_text(encoding="utf-8")
        verdict = (ROOT / "docs/conclusion-validacion-predictiva.md").read_text(encoding="utf-8")
        self.assertIn("**Corrección (25-dic-2026 UTC, después del resultado).**", registration)
        for text in (registration, verdict):
            self.assertIn("12 fondos de iShares en dólares", text)
        self.assertNotIn("No cubre la divisa de BNDX", verdict)
        self.assertIn("la regla de duración, la pérdida mensual", verdict)
        self.assertIn("el motor no compra ningún fondo de ese tipo", verdict)


if __name__ == "__main__":
    unittest.main()
