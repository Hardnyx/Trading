"""Apply the registered rules to the 1928-2018 risk forecasts of the fund."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import sys
from math import sqrt
from pathlib import Path

import numpy as np
from scipy.stats import binomtest, norm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from holdout_ranking_score import describe, reference
from risk_ledger import christoffersen, kupiec
from summarize_price_risk import holm_adjust, nonoverlapping

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "docs/estudio-riesgo-fondo-1928-2018-v1.json"
OUTPUT = ROOT / "docs/auditorias/riesgo-fondo-1928-2018.json"
COLUMNS = {"SPY": "market", "IEF": "treasury"}
LEVELS = (np.arange(100) + .5)/100  # the quantile grid of the kernel's own score


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def daily_returns(path, weights):
    """Dates and daily returns of a target, on the days all of its parts have one."""
    rows = list(csv.DictReader(io.StringIO(gzip.decompress(Path(path).read_bytes()).decode())))
    parts = {COLUMNS[s]: w for s, w in weights.items() if s != "CASH"}
    rows = [r for r in rows if all(r[c] for c in parts)]
    return [r["date"] for r in rows], np.array([sum(w*float(r[c])/100 for c, w in parts.items()) for r in rows])


def crps(quantiles, y):
    """Score of simulator_validation.mjs, so both forecasts are measured alike."""
    return float(2*np.mean((LEVELS - (y < quantiles))*(y - quantiles)))


def tail_loss(q05, y):
    return (.05 - (y < q05))*(y - q05)


def constant_risk(row, dates, returns):
    """Same mean as the kernel, with the average daily risk known at the cut."""
    known = returns[:np.searchsorted(dates, row["cut"], side="right")]
    sd = float(known.std(ddof=1))*sqrt(row["horizon"])
    quantiles = row["mean"] + sd*norm.ppf(LEVELS)
    return {"crps": crps(quantiles, row["realized"]), "tail": tail_loss(row["mean"] + sd*norm.ppf(.05), row["realized"])}


def coverage(rows, flag):
    hits = [bool(flag(r)) for r in rows]
    n, k = len(hits), sum(hits)
    low, high = binomtest(k, n, .05).proportion_ci(.95, method="exact")
    return {"origins": n, "exceptions": k, "rate": k/n, "exact95": [low, high], "kupiec_p": kupiec(k, n)["p_value"],
            "excess_p": binomtest(k, n, .05, alternative="greater").pvalue,
            "christoffersen_p": christoffersen([hits])["p_value"]}


def gain(better, worse, st, cache):
    """Is the loss of the first forecast smaller? Studentized mean of the paired difference."""
    d = np.asarray(worse) - np.asarray(better)
    lags = int(st["lag_factor"]*sqrt(len(d)))
    key = (len(d), lags)
    if key not in cache:
        cache[key] = reference(*key, st["reference_draws"], st["reference_seed"])
    return {**describe(d, lags, cache[key]), "lags": lags, "relative": float(d.mean()/np.mean(worse))}


def verdicts(a, b, c, design):
    limit, alpha = design["statistics"]["largest_rate"], design["statistics"]["alpha"]
    bounded = lambda cells: all(x["exact95"][1] <= limit for x in cells)
    monthly = holm_adjust([x["kupiec_p"] for x in a])
    yearly = holm_adjust([x["excess_p"] for x in c])
    return {"A_monthly_calibration": "not-supported" if min(monthly) < alpha else "supported" if bounded(a) else "inconclusive",
            "B_anticipates_risk": "supported" if all(x["one_sided_p"] < alpha for x in b) else
                                  "not-supported" if any(x["mean"] <= 0 for x in b) else "inconclusive",
            "C_yearly_loss_figure": "not-supported" if min(yearly) < alpha else "supported" if bounded(c[:1]) else "inconclusive"}


def evaluate(report, design, returns_path):
    st, cache, cells, descriptive = design["statistics"], {}, {"A": [], "B": [], "C": []}, {}
    pick = lambda **k: [r for r in report["records"] if all(r.get(x) == v for x, v in k.items())]
    for target in design["targets"]:
        name = target["id"]
        dates, returns = daily_returns(returns_path, target["weights"])
        info = descriptive[name] = {}
        for horizon in design["engine"]["horizons"]:
            rows = nonoverlapping(pick(kind="monthly", target=name, model="targeted_ewma", horizon=horizon))
            flat = {r["cut"]: r for r in pick(kind="monthly", target=name, model="flat_ewma", horizon=horizon)}
            fixed = [constant_risk(r, dates, returns) for r in rows]
            cover = coverage(rows, lambda r: r["realized"] < r["q05"])
            own = [r["crps"] for r in rows]
            better = gain(own, [f["crps"] for f in fixed], st, cache)
            if horizon == st["horizon"]:
                cells["A"].append({"target": name, **cover})
                cells["B"].append({"target": name, **better})
            info[f"{horizon}_sessions"] = {
                "coverage": cover, "crps_gain_over_constant_risk": better,
                "tail_loss_gain_over_constant_risk": gain([tail_loss(r["q05"], r["realized"]) for r in rows], [f["tail"] for f in fixed], st, cache),
                "crps_gain_over_flat_ewma": gain(own, [flat[r["cut"]]["crps"] for r in rows], st, cache),
                "mean_shortfall_residual": float(np.mean([r["es_residual"] for r in rows])),
                "periods": {f"{x}-{y}": coverage(part, lambda r: r["realized"] < r["q05"]) for x, y in design["periods"]
                            if (part := [r for r in rows if x <= int(r["cut"][:4]) <= y])}}
        years = pick(kind="yearly", target=name)
        cells["C"].append({"target": name, **coverage(years, lambda r: r["realized"] < -r["var95"])})
        info["yearly"] = {"worse_than_announced": [{"cut": r["cut"], "until": r["maturity_date"], "result": r["realized"],
                                                    "announced_var95": -r["var95"], "announced_cvar95": -r["cvar95"]}
                                                   for r in years if r["realized"] < -r["var95"]],
                          "mean_announced_var95": float(np.mean([r["var95"] for r in years])),
                          "mean_announced_volatility": float(np.mean([r["volatility"] for r in years])),
                          "worst_result": min(({"cut": r["cut"], "result": r["realized"], "announced_cvar95": -r["cvar95"]} for r in years),
                                              key=lambda r: r["result"])}
    return {"schema": "fund-risk-holdout-verdict-v1", "design_sha256": report["design_sha256"], "returns_sha256": report["returns_sha256"],
            "verdicts": verdicts(cells["A"], cells["B"], cells["C"], design), "A": cells["A"], "B": cells["B"], "C": cells["C"],
            "descriptive": descriptive, "production_eligible": False, "limits": design["limits"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "out/fund-risk-holdout.json")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--design", type=Path, default=DESIGN)
    options = parser.parse_args()
    design, report = json.loads(options.design.read_text(encoding="utf-8")), json.loads(options.input.read_text())
    returns = ROOT / design["data"]["path"]
    if report["design_sha256"] != digest(options.design) or report["returns_sha256"] != digest(returns):
        raise ValueError("The forecasts do not belong to the registered design and returns")
    result = evaluate(report, design, returns)
    options.output.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("verdicts", "A", "B", "C")}, indent=1))


if __name__ == "__main__":
    main()
