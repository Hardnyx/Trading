"""How often the registered live rule would have supported the anticipation claim.

Examined daily history of the three parts of the fund (US market, developed
markets outside the US and 10-year Treasury, 1990-2021), and simulated parts
whose risk never changes. The expected risk is the EWMA the price kernel uses.
"""
import csv
import gzip
import io
import json
import sys
from math import sqrt
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from confirmatory_fixed_b_stress import bartlett_statistics, monte_carlo_pvalues
from fund_daily_risk_verdict import DESIGN, ROOT, digest
from holdout_ranking_score import reference

DATA = ROOT / "data/historical/fund-monthly-loss-v1/returns.csv.gz"
OUTPUT = ROOT / "docs/auditorias/riesgo-diario-en-vivo-potencia.json"


def daily_factors(returns, average, st, window=500, decay=.94):
    """Announced and observed departures from the average of each part and day; the score is the mean of their product."""
    announced, observed = [], []
    for r in returns:
        size, move = np.r_[0, np.cumsum(r*r)], np.r_[0, np.cumsum(np.abs(r))]
        t = np.arange(max(window, average), len(r))
        kernel = (1 - decay)*decay**np.arange(window)
        expected = np.convolve(r*r, kernel)[t - 1] + decay**window*(size[t] - size[t - window])/window
        usual, usual_move = (size[t] - size[t - average])/average, (move[t] - move[t - average])/average
        announced.append(np.clip(np.log(expected/usual)/2, *st["clip_forecast"]))
        observed.append(np.clip(np.abs(r[t])/usual_move - 1, *st["clip_move"]))
    return np.array(announced), np.array(observed)


def supported_by_look(scores, looks, st, references, step):
    """Share of starting dates whose test supports the claim at each look or before."""
    n = looks[-1]["sessions"]
    windows = scores[np.arange(0, len(scores) - n + 1, step)[:, None] + np.arange(n)]
    hits = []
    for look in looks:
        size = look["sessions"]
        lags = int(st["lag_factor"]*sqrt(size))
        if size not in references:
            references[size] = reference(size, lags, 40000, st["reference_seed"])
        hits.append(monte_carlo_pvalues(bartlett_statistics(windows[:, :size], lags), references[size]) < look["alpha"])
    return np.logical_or.accumulate(hits, axis=0).mean(axis=1), len(windows)


def main(repetitions=150):
    design = json.loads(DESIGN.read_text(encoding="utf-8"))
    st, looks, average = design["statistics"], design["sample"]["looks"], design["engine"]["settings"]["average"]
    rows = [r for r in csv.DictReader(io.StringIO(gzip.decompress(DATA.read_bytes()).decode())) if r["us"]]
    returns = np.array([[float(r[k])/100 for r in rows] for k in ("us", "developed", "treasury")])
    references, named = {}, lambda x: {str(k["sessions"]): round(float(v), 3) for k, v in zip(looks, x)}
    announced, observed = daily_factors(returns, average, st)
    history, starts = supported_by_look((announced*observed).mean(axis=0), looks, st, references, 21)
    # The same forecasts moved at least two years away from the days they are compared with.
    moved = [supported_by_look((np.roll(announced, k, axis=1)*observed).mean(axis=0), looks, st, references, 63)[0]
             for k in range(504, observed.shape[1] - 504, 211)]
    shared, rng, constant = np.linalg.cholesky(np.corrcoef(returns)), np.random.default_rng(11), []
    for _ in range(repetitions):
        days = average + 6*looks[-1]["sessions"]
        shocks = shared @ rng.standard_normal((3, days))/np.sqrt(rng.chisquare(5, days)/5)
        a, o = daily_factors(.01*shocks, average, st)
        constant.append(supported_by_look((a*o).mean(axis=0), looks, st, references, looks[-1]["sessions"])[0])
    result = {"schema": "fund-daily-risk-live-power-v1", "design_sha256": digest(DESIGN), "returns_sha256": digest(DATA),
              "supported_by_look": {"history_1990_2021": named(history), "constant_risk_fat_tails": named(np.mean(constant, axis=0)),
                                    "history_with_forecasts_of_another_epoch": named(np.mean(moved, axis=0))},
              "starting_dates": starts, "simulated_tests": 6*repetitions,
              "note": "Starting dates overlap, so the shares describe history and are not independent trials."}
    OUTPUT.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
