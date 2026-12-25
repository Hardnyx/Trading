import copy
import hashlib
import json
import unittest
from pathlib import Path

import numpy as np

from scripts import duration_curve_gate as us
from scripts import international_duration_rule as d

ROOT = Path(__file__).resolve().parents[1]
DESIGN = json.loads(d.DESIGN.read_text(encoding="utf-8"))
BONDS = json.loads((ROOT / "docs/estudio-bonos-internacionales-v1.json").read_text(encoding="utf-8"))


def country(start=1955, end=1966, changes=None):
    """Synthetic yearly rows: rates in percent, returns in decimals; the curve inverts in 1960 and 1961."""
    rows = {y: {"ltrate": 6.0, "stir": 4.0, "bond_tr": 0.01 * (y % 7), "bill_rate": 0.002 * (y % 5)}
            for y in range(start, end + 1)}
    for y in (1960, 1961):
        rows[y]["stir"] = 7.0
    for (year, key), value in (changes or {}).items():
        rows[year][key] = value
    return rows


def design(first=1959, last=1964):
    out = copy.deepcopy(DESIGN)
    out["sample"].update(first_origin_year=first, last_origin_year=last)
    return out


class RegistrationTests(unittest.TestCase):
    def test_the_registration_pins_the_archive_and_the_evaluator(self):
        self.assertEqual(DESIGN["data"]["sha256"], BONDS["data"]["sha256"])
        self.assertEqual(DESIGN["data"]["path"], BONDS["data"]["path"])
        self.assertEqual(hashlib.sha256((ROOT / DESIGN["data"]["path"]).read_bytes()).hexdigest(), DESIGN["data"]["sha256"])
        self.assertEqual(hashlib.sha256((ROOT / "scripts/international_duration_rule.py").read_bytes()).hexdigest(),
                         DESIGN["evaluation_script_sha256"])
        self.assertEqual((DESIGN["countries"], DESIGN["excluded"]), (BONDS["countries"], BONDS["excluded"]))
        self.assertFalse(DESIGN["post_hoc_changes_permitted"])

    def test_the_rule_costs_and_sample_are_the_us_ones_on_the_bond_replication_years(self):
        registered = json.loads((ROOT / "docs/estudio-duracion-curva-v1.json").read_text(encoding="utf-8"))
        self.assertEqual(registered["costs"], "5 bp per switch")
        self.assertEqual(DESIGN["costs"]["per_switch"], 0.0005)
        for key in ("supported", "not_supported", "inconclusive"):
            self.assertEqual(registered["verdict_rule"][key].replace("difference", "mean difference"),
                             DESIGN["verdict_rule"][key])
        self.assertEqual((DESIGN["sample"]["first_origin_year"], DESIGN["sample"]["last_origin_year"]),
                         (BONDS["sample"]["first_origin_year"], BONDS["sample"]["last_origin_year"]))
        self.assertEqual(DESIGN["sensitivity_assumptions"]["outcome_years"],
                         DESIGN["sample"]["last_origin_year"] - DESIGN["sample"]["first_origin_year"] + 1)
        self.assertEqual((DESIGN["test"]["draws"], DESIGN["test"]["mean_block_years"]), (10000, 3))

    def test_the_document_states_the_registered_rule_and_sensitivity(self):
        text = (ROOT / "docs/registro-duracion-internacional.md").read_text(encoding="utf-8")
        for needed in ("estudio-duracion-internacional-v1.json", "antes de calcular", "1960 a 2020", "61 años",
                       "5 puntos básicos", "bloques de 3 años"):
            self.assertIn(needed, text)
        table = d.sensitivity(DESIGN)
        self.assertEqual(table, DESIGN["sensitivity"])
        for effect in ("as_us", "half_of_us", "none"):
            cells = " · ".join(f"{round(100 * table[f'{effect}/rho={rho}'])} %"
                               for rho in DESIGN["sensitivity_assumptions"]["cross_country_correlations"])
            self.assertIn(cells, text)


class HoldingTests(unittest.TestCase):
    def test_the_signal_only_uses_the_rates_of_the_origin_year(self):
        rows = country()
        recs = d.holdings(rows, design())
        self.assertEqual([r[0] for r in recs], [1960, 1961, 1962, 1963, 1964, 1965])
        self.assertEqual([r[1] for r in recs], [True, False, False, True, True, True])
        later = country(changes={(1960, "bond_tr"): 0.9, (1962, "ltrate"): 1.0})
        self.assertEqual([r[1] for r in d.holdings(later, design())][:3], [True, False, False])

    def test_bills_when_the_curve_is_flat_or_inverted_and_five_basis_points_per_switch(self):
        rows = country(changes={(1963, "stir"): 6.0})  # flat counts as not above
        recs = d.holdings(rows, design())
        returns = {year: rule for year, _, rule, _, _ in recs}
        self.assertAlmostEqual(returns[1960], rows[1960]["bond_tr"])  # first year: no cost
        self.assertAlmostEqual(returns[1961], rows[1961]["bill_rate"] - 0.0005)
        self.assertAlmostEqual(returns[1962], rows[1962]["bill_rate"])
        self.assertAlmostEqual(returns[1963], rows[1963]["bond_tr"] - 0.0005)
        self.assertAlmostEqual(returns[1964], rows[1964]["bill_rate"] - 0.0005)
        self.assertEqual([r[3] for r in recs], [rows[y]["bond_tr"] for y in range(1960, 1966)])

    def test_a_country_year_needs_both_rates_and_both_returns(self):
        rows = country(changes={(1960, "stir"): None, (1962, "bill_rate"): None, (1964, "bond_tr"): None})
        self.assertEqual([r[0] for r in d.holdings(rows, design())], [1960, 1963, 1965])

    def test_the_cost_is_charged_against_the_previous_admissible_year(self):
        rows = country(changes={(1961, "ltrate"): None})  # 1962 is skipped; 1963 follows the 1961 bill year
        recs = d.holdings(rows, design())
        self.assertEqual([r[0] for r in recs], [1960, 1961, 1963, 1964, 1965])
        self.assertAlmostEqual(recs[2][2], rows[1963]["bond_tr"] - 0.0005)  # back to the bond: a switch
        steady = d.holdings(country(changes={(1961, "ltrate"): None, (1962, "stir"): 7.0}), design())
        self.assertAlmostEqual(steady[2][2], rows[1963]["bill_rate"])  # still bills across the gap: no cost


class SummaryTests(unittest.TestCase):
    def test_years_are_averaged_across_the_countries_present(self):
        a = [(2001, True, 0.05, 0.05, 0.01), (2002, False, 0.02, -0.04, 0.02)]
        b = [(2002, True, 0.03, 0.03, 0.01), (2003, False, 0.01, 0.06, 0.01)]
        means = d.yearly({"A": a, "B": b})
        self.assertEqual(list(means), [2001, 2002, 2003])
        for got, want in zip(means[2002], (0.025, -0.005, 0.015)):
            self.assertAlmostEqual(got, want)
        s = d.summary({"A": a, "B": b})
        self.assertAlmostEqual(s["mean_difference"], (0.0 + 0.03 + -0.05) / 3)
        self.assertAlmostEqual(s["pooled_country_year_difference"], (0.0 + 0.06 + 0.0 - 0.05) / 4)
        self.assertEqual((s["country_years"], s["years"], s["years_in_bills"]), (4, 3, 2))
        self.assertNotIn("bootstrap_p_one_sided", s)

    def test_a_shock_common_to_every_country_counts_once(self):
        recs = d.holdings(country(end=1990), design(last=1988))
        one = d.summary({"A": recs}, DESIGN["test"])
        three = d.summary({"A": recs, "B": list(recs), "C": list(recs)}, DESIGN["test"])
        self.assertEqual((three["country_years"], three["years"]), (3 * one["country_years"], one["years"]))
        for key in ("mean_difference", "bootstrap_p_one_sided"):
            self.assertAlmostEqual(one[key], three[key], places=12)

    def test_the_bootstrap_is_the_us_function_with_three_year_blocks(self):
        rng = np.random.default_rng(7)
        diff = rng.normal(0.002, 0.01, 61)
        recs = {"A": [(1960 + i, True, float(x), 0.0, 0.0) for i, x in enumerate(diff)]}
        s = d.summary(recs, DESIGN["test"])
        self.assertEqual(s["bootstrap_p_one_sided"], us.bootstrap_p(diff, 10000, 20261225, block=3))
        self.assertNotEqual(s["bootstrap_p_one_sided"], us.bootstrap_p(diff, 10000, 20261225, block=12))

    def test_the_drawdown_is_that_of_the_cumulated_cross_country_mean(self):
        a = [(2001, True, 0.10, 0.10, 0.0), (2002, False, 0.01, -0.20, 0.0), (2003, True, 0.05, 0.05, 0.0)]
        s = d.summary({"A": a})
        self.assertAlmostEqual(s["max_drawdown"]["always"], -0.20)
        self.assertEqual(s["max_drawdown"]["rule"], 0.0)
        self.assertEqual(s["years_in_bills"], 1)  # the year without signal, not the two with it

    def test_the_verdict_follows_the_registered_rule(self):
        def case(diff, p, rule_dd, bond_dd):
            return {"mean_difference": diff, "bootstrap_p_one_sided": p,
                    "max_drawdown": {"rule": rule_dd, "always": bond_dd}}
        self.assertEqual(d.verdict(case(0.0, 0.001, -0.1, -0.2)), "not-supported")
        self.assertEqual(d.verdict(case(-0.001, 0.9, -0.1, -0.2)), "not-supported")
        self.assertEqual(d.verdict(case(0.002, 0.049, -0.2, -0.2)), "supported")
        self.assertEqual(d.verdict(case(0.002, 0.05, -0.1, -0.2)), "inconclusive")
        self.assertEqual(d.verdict(case(0.002, 0.01, -0.21, -0.2)), "inconclusive")

    def test_the_sensitivity_only_reads_the_published_us_result(self):
        us_result = json.loads(d.US_RESULT.read_text(encoding="utf-8"))
        self.assertEqual((us_result["months"], us_result["bootstrap_p_one_sided"]), (984, 0.123))
        table = d.sensitivity(DESIGN)
        self.assertEqual({table[f"none/rho={r}"] for r in (1.0, 0.5, 0.2)}, {0.05})
        self.assertTrue(table["as_us/rho=1.0"] < table["as_us/rho=0.5"] < table["as_us/rho=0.2"])
        self.assertTrue(all(table[f"half_of_us/rho={r}"] < table[f"as_us/rho={r}"] for r in (1.0, 0.5, 0.2)))


class ResultTests(unittest.TestCase):
    """Added with the result, after the single registered run of 25-dic-2026 16:40 UTC."""

    def test_the_archived_result_is_the_registered_run(self):
        stored = json.loads(d.OUTPUT.read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(d.run(DESIGN))), stored)

    def test_the_document_reports_the_archived_figures(self):
        stored = json.loads(d.OUTPUT.read_text(encoding="utf-8"))
        text = (ROOT / "docs/registro-duracion-internacional.md").read_text(encoding="utf-8")
        p = stored["primary"]
        self.assertEqual(stored["verdict"], "not-supported")
        self.assertEqual((p["country_years"], p["years"], p["years_in_bills"]), (913, 61, 188))
        self.assertIn(f"**{100 * p['mean_difference']:.2f} puntos**".replace(".", ",").replace("-", "\u2212"), text)
        self.assertIn(f"(p = {p['bootstrap_p_one_sided']:.2f})".replace(".", ","), text)
        self.assertEqual(stored["countries_with_positive_difference"], 8)
        self.assertIn("Mejoró en 8 países y empeoró en 7", text)
        for side, shown in (("rule", "\u22123,7 %"), ("always", "\u22128,8 %")):
            self.assertEqual(f"{100 * p['max_drawdown'][side]:.1f} %".replace(".", ",").replace("-", "\u2212"), shown)
            self.assertIn(shown, text)


if __name__ == "__main__":
    unittest.main()
