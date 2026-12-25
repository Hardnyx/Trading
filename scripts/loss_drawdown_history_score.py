"""Verdicts on what the page announces about the next year: the probability of loss and the largest fall.

Every announcement is compared with the year from the close after its date to
the close after the next one. The probability is scored with the Brier score
against the share of past years with a loss for the same weights. The largest
fall that only one year in twenty should exceed is checked by counting years.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy.stats import binomtest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import web_proposal_history_score as web
from confirmatory_family21_stress import holm
from holdout_ranking_score import require, sha256

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "docs/estudio-perdida-caida-1966-2022-v1.json"
OUTPUT = ROOT / "docs/auditorias/perdida-caida-1966-2022.json"
STEP = 5   # sessions of a week, the step of the simulation


def growth(returns, weights, first, last):
    """Value of one dollar at every close from `first` to `last`, bought at `first` and never traded."""
    days = np.array([returns[k][first + 1:last + 1] for k in weights])
    require(np.isfinite(days).all(), "A return is missing")
    value = (np.array(list(weights.values()))[:, None]*np.cumprod(1 + days, axis=1)).sum(axis=0)
    return np.concatenate([[1.0], value])


def largest_fall(value):
    return float((value/np.maximum.accumulate(value)).min() - 1)


def past_losses(dates, returns, weights, date):
    """Share of the years already finished at the decision in which the same weights lost money."""
    end = dates.index(date) + 1
    daily = np.array([w*returns[k][:end] for k, w in weights.items()]).sum(axis=0)
    total = np.concatenate([[0.0], np.cumsum(np.log1p(daily[np.isfinite(daily)]))])
    year = total[web.SESSIONS:] - total[:-web.SESSIONS]
    require(len(year) >= web.SESSIONS, f"Less than a year of finished years before {date}")
    return float(np.mean(year < 0))


def observations(dates, returns, announced, rate, last):
    """One row per portfolio and date: what was announced, what history said and what happened."""
    position, days, out = {d: i for i, d in enumerate(dates)}, sorted(announced), {}
    for date, following in zip(days, days[1:] + [None]):
        first = position[date] + 1
        end = position[following] + 1 if following else position[last]
        for name, said in announced[date].items():
            weights = said["weights"]
            value = growth(returns, weights, first, end)*(1 - rate*sum(v for k, v in weights.items() if k != "CASH"))
            value[0] = 1.0
            out.setdefault(name, []).append({"date": date, "result": float(value[-1] - 1), "fall": largest_fall(value),
                                             "weekly_fall": largest_fall(value[::STEP]), "past": past_losses(dates, returns, weights, date),
                                             **{k: v for k, v in said.items() if k != "weights"}})
    return out


def coverage(hits):
    n, k = len(hits), int(sum(hits))
    test = binomtest(k, n, .05, alternative="greater")
    low, high = binomtest(k, n, .05).proportion_ci(.95, method="exact")
    return {"years": n, "worse": k, "rate": k/n, "exact95": [float(low), float(high)], "excess_p": float(test.pvalue)}


def skill(rows, st):
    """Brier score of the announced probability against the historical share, with the less favourable block length."""
    lost = np.array([r["result"] < 0 for r in rows], float)
    own, past = (np.array([r[k] for r in rows]) for k in ("loss_probability", "past"))
    gain = (past - lost)**2 - (own - lost)**2
    tests = [web.bootstrap(gain, length, st["bootstrap_draws"], st["bootstrap_seed"]) for length in st["bootstrap_blocks"]]
    steady = lost.mean()*(1 - lost.mean())
    return {"years": len(rows), "with_loss": int(lost.sum()), "announced_with_loss": float(own.sum()),
            "history_with_loss": float(past.sum()), "brier": float(np.mean((own - lost)**2)),
            "brier_history": float(np.mean((past - lost)**2)), "brier_constant_known_afterwards": float(steady),
            "gain": float(gain.mean()), "one_sided_p": max(p for p, _ in tests),
            "interval95": [min(i[0] for _, i in tests), max(i[1] for _, i in tests)]}


def joint(names, p, alpha):
    return dict(zip(names, (bool(v) for v in holm(np.array([p]), alpha)[0])))


def score(design, announced, raw):
    st, claims = design["statistics"], design["primary_claims"]
    dates, returns = web.read_returns(raw)
    rate = (design["costs"]["spread_bps"]/2 + design["costs"]["slippage_bps"])/1e4
    rows = observations(dates, returns, announced, rate, design["period"]["last_day"])
    brier = {k: skill(rows[k], st) for k in claims["loss_probability"]["portfolios"]}
    falls = {k: coverage([r["fall"] < r["fall_p05"] for r in rows[k]]) for k in claims["largest_fall"]["portfolios"]}
    better = joint(brier, [v["one_sided_p"] for v in brier.values()], st["alpha"])
    excess = joint(falls, [v["excess_p"] for v in falls.values()], st["alpha"])
    verdicts = {
        "loss_probability": "supported" if all(better.values()) else
                            "not-supported" if any(v["gain"] <= 0 for v in brier.values()) else "inconclusive",
        "largest_fall": "not-supported" if any(excess.values()) else
                        "supported" if all(v["exact95"][1] <= st["largest_rate"] for v in falls.values()) else "inconclusive"}
    describe = {}
    for k, v in rows.items():
        half = len(v)//2
        describe[k] = {"worse_than_announced": [[r["date"], round(r["fall"], 4), r["fall_p05"]] for r in v if r["fall"] < r["fall_p05"]],
                       "weekly_closes": coverage([r["weekly_fall"] < r["fall_p05"] for r in v]),
                       "falls_beyond_25": {"announced": round(float(sum(r["fall_beyond_25"] for r in v)), 3),
                                           "observed": int(sum(r["fall"] < -.25 for r in v))},
                       "average_announced_fall_p05": float(np.mean([r["fall_p05"] for r in v])),
                       "largest_fall": min(r["fall"] for r in v),
                       "loss_by_half": [[round(float(sum(r["loss_probability"] for r in part)), 2), int(sum(r["result"] < 0 for r in part)), len(part)]
                                        for part in (v[:half], v[half:])]}
    return {"verdicts": verdicts, "loss_probability": {**brier, "accepted": better}, "largest_fall": {**falls, "rejected": excess},
            "descriptive": {**describe, "market_loss_probability": skill(rows["market"], st)},
            "by_year": {k: [[r["date"], round(r["result"], 4), r["loss_probability"], round(r["past"], 4), round(r["fall"], 4), r["fall_p05"]]
                            for r in v] for k, v in rows.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--announced", type=Path, help="folder written by loss_drawdown_history.mjs")
    parser.add_argument("--verify", action="store_true", help="compare with the stored report instead of writing it")
    options = parser.parse_args()
    design = json.loads(DESIGN.read_text(encoding="utf-8"))
    files, stored = web.read_sealed(design), ROOT / design["announced_file"]
    if options.announced:
        stored.write_text(json.dumps({"schema": "loss-drawdown-history-announced-v1", "announced": web.read_decisions(options.announced)},
                                     indent=1, sort_keys=True) + "\n")
    announced = json.loads(stored.read_text())["announced"]
    require(sorted(announced) == sorted(json.loads(files["cuts"])["cuts"]), "A date is missing")
    out = score(design, announced, files["funds"])
    report = json.dumps({"schema": "loss-drawdown-history-verdict-v1", "design_sha256": sha256(DESIGN),
                         "announced_sha256": sha256(stored), **out, "production_eligible": False,
                         "limits": design["limits"]}, indent=1, ensure_ascii=False) + "\n"
    if options.verify:
        require(OUTPUT.read_text(encoding="utf-8") == report, "The stored report is out of date")
    else:
        OUTPUT.write_text(report, encoding="utf-8")
    print(json.dumps(out["verdicts"], indent=1))


if __name__ == "__main__":
    main()
