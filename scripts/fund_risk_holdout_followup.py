"""Descriptive follow-up of the registered 1928-2018 risk test.

Written after its result, so nothing here is a test. It separates two possible
reasons for monthly losses beyond the announced ones: the center given to the
forecast and the way daily returns add up over a month.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fund_risk_holdout_verdict import DESIGN, OUTPUT as RESULT, ROOT, coverage, daily_returns, digest
from summarize_price_risk import nonoverlapping

OUTPUT = ROOT / "docs/auditorias/riesgo-fondo-1928-2018-seguimiento.json"


def variance_ratio(returns, sessions):
    """Variance of the sum of several days over the sum of their variances: 1 without autocorrelation."""
    x = np.log1p(returns)
    total = np.cumsum(np.r_[0, x - x.mean()])
    return float(np.mean((total[sessions:] - total[:-sessions])**2)/(sessions*x.var()))


def followup(report, design, path):
    horizon, out = design["statistics"]["horizon"], {}
    keep = lambda c: {k: c[k] for k in ("origins", "exceptions", "rate", "exact95")}
    for target in design["targets"]:
        dates, returns = daily_returns(path, target["weights"])
        rows = nonoverlapping([r for r in report["records"] if r["kind"] == "monthly" and r["target"] == target["id"]
                               and r["model"] == "targeted_ewma" and r["horizon"] == horizon])
        centered = lambda part: keep(coverage(part, lambda r: r["realized"] < r["q05"] - r["mean"]))
        periods = {}
        for first, last in design["periods"]:
            k = np.array([first <= int(d[:4]) <= last for d in dates])
            part = [r for r in rows if first <= int(r["cut"][:4]) <= last]
            if part:
                x = np.log1p(returns[k])
                periods[f"{first}-{last}"] = {
                    "daily_autocorrelation": round(float(np.corrcoef(x[1:], x[:-1])[0, 1]), 3),
                    "variance_ratio_21_sessions": round(variance_ratio(returns[k], horizon), 3),
                    "registered_forecast": keep(coverage(part, lambda r: r["realized"] < r["q05"])),
                    "same_forecast_with_zero_mean": centered(part)}
        out[target["id"]] = {"same_forecast_with_zero_mean": centered(rows), "periods": periods}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "out/fund-risk-holdout.json")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    options = parser.parse_args()
    design, report = json.loads(DESIGN.read_text(encoding="utf-8")), json.loads(options.input.read_text())
    if report["design_sha256"] != digest(DESIGN):
        raise ValueError("The forecasts do not belong to the registered design")
    result = {"schema": "fund-risk-holdout-followup-v1", "role": "descriptive, after the result; not a test",
              "result_sha256": digest(RESULT), "targets": followup(report, design, ROOT / design["data"]["path"])}
    options.output.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
