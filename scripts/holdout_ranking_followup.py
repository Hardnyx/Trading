"""Descriptive follow-up of the registered 2011-2022 ranking test.

Written after its result, so nothing here is a test: it says what each ranking
is made of and how often the registered tests would have detected the smallest
useful effect, given the month-to-month dispersion that was finally observed.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from confirmatory_fixed_b_stress import bartlett_statistics, monte_carlo_pvalues
from holdout_ranking_score import DESIGN, OUTPUT as SCORE, ROOT, cross_sections, read_sealed, sha256, spearman

PROTOCOL = ROOT / "docs/protocolo-confirmacion-integral-v3.json"
OUTPUT = ROOT / "docs/auditorias/orden-acciones-2011-2022-seguimiento.json"
PAIRS = (("alpha", "earnings_yield"), ("anchor", "beta"), ("anchor", "earnings_yield"), ("alpha", "beta"), ("alpha", "composite"))


def statistics(rng, draws, months, lags, shift=0.0):
    return np.concatenate([bartlett_statistics(rng.standard_normal((min(2000, draws - i), months)) + shift, lags)
                           for i in range(0, draws, 2000)])


def power(effect, sd, months, lags, levels, draws=20000, seed=20261223):
    """Share of independent Gaussian series with that mean and dispersion rejected at each level."""
    rng = np.random.Generator(np.random.PCG64(seed))
    reference = np.sort(statistics(rng, draws, months, lags))
    p = monte_carlo_pvalues(statistics(rng, draws, months, lags, effect/sd), reference)
    return [round(float((p < level).mean()), 3) for level in levels]


def followup(design, score, protocol, root=ROOT):
    panel, outcomes, windows = read_sealed(design, root)
    months = cross_sections(panel, outcomes, windows)
    composition = {f"{a} ~ {b}": round(float(np.mean([spearman(m[a][m["forecast"]], m[b][m["forecast"]]) for m in months])), 3)
                   for a, b in PAIRS}
    market = [windows[m["cut"]]["market_return"] - windows[m["cut"]]["risk_free_return"] for m in months]
    st, claims, test = design["statistics"], design["primary_claims"], protocol["confirmatory_test"]
    planned = protocol["sampling"]["fixed_analysis_after_mature_eligible_months"]
    primary = score["primary"]
    held = {k: dict(zip(("first_holm_step", "last_holm_step"),
                        power(c["useful_effect"], primary[k]["monthly_sd"], primary[k]["months"], st["lags"],
                              (st["alpha"]/len(claims), st["alpha"])))) for k, c in claims.items()}
    future = {str(n): power(test["material_threshold"], primary["H1"]["monthly_sd"], n, n - 1, (test["alpha"],))[0]
              for n in (planned, 180, 240, 300, 360, 420)}
    return {"mean_monthly_rank_correlation": composition,
            "correlation_with_market_excess_return": {k: round(float(np.corrcoef(market, score["monthly"][k])[0, 1]), 3) for k in claims},
            "power_at_the_useful_effect": {"method": "independent Gaussian months, measured dispersion, registered statistic of each test",
                                           "monthly_sd": {k: round(primary[k]["monthly_sd"], 4) for k in claims}, "this_test": held,
                                           "protocol_v3": {"months_registered": planned, "effect": test["material_threshold"],
                                                           "power_by_months": future}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    options = parser.parse_args()
    design, score, protocol = (json.loads(p.read_text(encoding="utf-8")) for p in (DESIGN, SCORE, PROTOCOL))
    report = {"schema": "stock-ranking-holdout-followup-v1", "role": "descriptive, after the result; not a test",
              "score_sha256": sha256(SCORE), **followup(design, score, protocol)}
    options.output.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
