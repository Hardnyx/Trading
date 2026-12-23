"""Replicate the registered volatility-timing rule of fondo-v3 in three foreign markets.

The rule, its limits and its costs are the ones of risk_timing_gate.simulate(),
unchanged. --power uses only the US months already examined by that gate.
"""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np

if __package__:
    from .risk_timing_gate import DESIGN as GATE, ROOT, daily_inputs, max_drawdown, read_series, sharpe, simulate
else:
    from risk_timing_gate import DESIGN as GATE, ROOT, daily_inputs, max_drawdown, read_series, sharpe, simulate

DESIGN = ROOT / "docs/estudio-momento-riesgo-replica-v1.json"
OUTPUT = ROOT / "docs/auditorias/momento-riesgo-replica-1995-2021.json"
POWER = ROOT / "docs/auditorias/momento-riesgo-replica-potencia.json"


def market_days(design, market):
    """(date, market, 10-year Treasury, bills) as daily fractions; a day the US is closed accrues nothing."""
    raw = (ROOT / design["data"]["path"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != design["data"]["sha256"]:
        raise ValueError("The registered returns changed")
    bills = {r["date"]: float(r["RF"]) / 100 for r in read_series(ROOT / "data/history/factors/ff5-daily")}
    rows = csv.DictReader(gzip.decompress(raw).decode().splitlines())
    return [(r["date"], float(r[market]) / 100, float(r["treasury"] or 0) / 100, bills.get(r["date"], 0.0)) for r in rows]


def block_indices(n, draws, rng, block=12):
    """Stationary bootstrap of n months: every month starts a new block with probability 1/block."""
    new = rng.random((draws, n)) < 1 / block
    new[:, 0] = True
    start = rng.integers(n, size=(draws, n))
    last = np.maximum.accumulate(np.where(new, np.arange(n), 0), axis=1)
    return (np.take_along_axis(start, last, axis=1) + np.arange(n) - last) % n


def gains(timed, static, index=None):
    """Sharpe of the timed mix minus the fixed one, averaged over the markets (rows); one value per draw."""
    ratio = lambda x: x.mean(axis=-1) / x.std(axis=-1, ddof=1) * np.sqrt(12)
    pick = lambda x: x if index is None else x[:, index]
    return (ratio(pick(timed)) - ratio(pick(static))).mean(axis=0)


def bootstrap_p(timed, static, draws, rng):
    """The same months are drawn in every market, so their dependence stays."""
    observed = gains(timed, static)
    diffs = gains(timed, static, block_indices(timed.shape[1], draws, rng))
    return float(observed), float(np.mean(diffs - observed >= observed))


def decide(gain, p, drawdown_static, drawdown_timed):
    if gain <= 0:
        return "not-supported"
    return "supported" if p < 0.05 and drawdown_timed >= drawdown_static - 0.02 else "inconclusive"


def power(design, histories=600, draws=600, seed=20261223):
    """Chance of each verdict if the foreign markets behaved like the US months already examined."""
    monthly, _ = simulate(daily_inputs(), json.loads(GATE.read_text(encoding="utf-8")))
    timed, static = np.array(monthly["timed"]), np.array(monthly["static"])
    months, spread = design["period"]["months"], timed.std(ddof=1) / np.sqrt(12)
    observed, rng, out = sharpe(timed) - sharpe(static), np.random.default_rng(seed), {}
    for label, effect in (("none", 0.0), ("half_of_us", observed / 2), ("as_us", observed)):
        shifted = timed - (observed - effect) * spread
        for dependence in ("same_months", "independent"):
            verdicts = {"supported": 0, "inconclusive": 0, "not-supported": 0}
            for _ in range(histories):
                index = block_indices(len(timed), 3, rng)[:, :months]
                index = index[[0, 0, 0]] if dependence == "same_months" else index
                a, b = shifted[index], static[index]
                gain, p = bootstrap_p(a, b, draws, rng)
                worst = [np.mean([max_drawdown(x) for x in m]) for m in (b, a)]
                verdicts[decide(gain, p, *worst)] += 1
            out[f"{label}/{dependence}"] = {k: round(v / histories, 3) for k, v in verdicts.items()}
    return {"schema": "risk-timing-replication-power-v1", "uses": "US months 1964-2018 already examined; no foreign return",
            "us_gain": round(observed, 4), "months": months, "histories": histories, "draws": draws, "seed": seed, "verdicts": out}


def run(design):
    period, markets = design["period"], design["markets"]
    paths, monthly = {}, {}
    for market in markets:
        monthly[market], paths[market] = simulate(market_days(design, market), design)
    timed, static = (np.array([monthly[m][k] for m in markets]) for k in ("timed", "static"))
    if timed.shape != (len(markets), period["months"]):
        raise ValueError(f"Expected {period['months']} months in every market, found {timed.shape}")
    gain, p = bootstrap_p(timed, static, design["test"]["draws"], np.random.default_rng(design["test"]["seed"]))
    drawdown = {m: {k: max_drawdown(monthly[m][k]) for k in ("static", "timed")} for m in markets}
    average = {k: float(np.mean([drawdown[m][k] for m in markets])) for k in ("static", "timed")}
    months = [m for m, _ in paths[markets[0]]]
    part = lambda first, last: [i for i, m in enumerate(months) if first <= m <= last]
    detail = {}
    for i, m in enumerate(markets):
        shares = [s for _, s in paths[m]]
        detail[m] = {
            "sharpe": {k: round(sharpe(monthly[m][k]), 4) for k in ("static", "timed")},
            "gain": round(sharpe(timed[i]) - sharpe(static[i]), 4),
            "annual_excess_return": {k: round(12 * float(np.mean(monthly[m][k])), 4) for k in ("static", "timed")},
            "annual_volatility": {k: round(float(np.std(monthly[m][k], ddof=1)) * 12**0.5, 4) for k in ("static", "timed")},
            "max_drawdown_excess": {k: round(v, 4) for k, v in drawdown[m].items()},
            "months_at_limits": {"60%": sum(s <= 0.6 for s in shares), "90%": sum(s >= 0.9 for s in shares)},
            "mean_abs_monthly_change_of_equity": round(float(np.mean(np.abs(np.diff(shares)))), 4)}
    return {"schema": "risk-timing-replication-result-v1", "design_sha256": hashlib.sha256(DESIGN.read_bytes()).hexdigest(),
            "months": period["months"], "gain": round(gain, 4), "bootstrap_p_one_sided": round(p, 4),
            "mean_max_drawdown_excess": {k: round(v, 4) for k, v in average.items()},
            "verdict": decide(gain, p, average["static"], average["timed"]), "markets": detail,
            "descriptive": {"gain_by_period": {f"{a}..{b}": round(float(gains(timed[:, part(a, b)], static[:, part(a, b)])), 4)
                                               for a, b in design["descriptive_periods"]}},
            "limits": design["limits"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--power", action="store_true")
    options = parser.parse_args()
    design = json.loads(DESIGN.read_text(encoding="utf-8"))
    result, path = (power(design), POWER) if options.power else (run(design), OUTPUT)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "limits"}, indent=1))


if __name__ == "__main__":
    main()
