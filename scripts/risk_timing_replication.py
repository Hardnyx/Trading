"""Replicate the registered volatility-timing rule of fondo-v3 in three foreign markets.

The rule, its limits and its costs are the ones of risk_timing_gate.simulate(),
unchanged. --power uses only the US months already examined by that gate.
--costs repeats both tests with a second implementation: simulate() takes the
trading costs from the value of the mix but not from its monthly returns.
"""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path

import numpy as np

if __package__:
    from .risk_timing_gate import DESIGN as GATE, ROOT, bootstrap_p as gate_bootstrap, daily_inputs, max_drawdown, read_series, sharpe, simulate
else:
    from risk_timing_gate import DESIGN as GATE, ROOT, bootstrap_p as gate_bootstrap, daily_inputs, max_drawdown, read_series, sharpe, simulate

DESIGN = ROOT / "docs/estudio-momento-riesgo-replica-v1.json"
OUTPUT = ROOT / "docs/auditorias/momento-riesgo-replica-1995-2021.json"
POWER = ROOT / "docs/auditorias/momento-riesgo-replica-potencia.json"
COSTS = ROOT / "docs/auditorias/momento-riesgo-costos.json"
FIXED = np.array([0.70, 0.25, 0.05])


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


def net_returns(days, first, last, timed, cost=0.0007):
    """Monthly returns over bills with the trading cost of each month end taken from that month's return."""
    months, growth, sigma, variance = [], [], [], None
    for day, *returns in days:
        if not months or months[-1] != day[:7]:
            months.append(day[:7]); growth.append(np.ones(3)); sigma.append(0.0)
        growth[-1] = growth[-1] * (1 + np.array(returns))
        variance = returns[0]**2 if variance is None else 0.94 * variance + 0.06 * returns[0]**2
        sigma[-1] = math.sqrt(252 * variance)
    weights, out = FIXED, {}
    for i, month in enumerate(months):
        if not first <= month <= last:
            continue
        value, target = weights * growth[i], FIXED
        if timed and i >= 60:
            share = min(0.90, max(0.60, 0.70 * np.mean(sigma[:i]) / sigma[i]))
            target = np.array([share, 0.95 - share, 0.05])
        traded = np.abs(value / value.sum() - target).sum() / 2
        out[month], weights = value.sum() * (1 - cost * traded) - growth[i][2], target
    return out


def costs(design):
    """Both registered tests with the trading costs inside the monthly returns."""
    gate = json.loads(GATE.read_text(encoding="utf-8"))
    pair = lambda days, period: [np.array(list(net_returns(days, period["first_month"], period["last_month"], t).values()))
                                 for t in (True, False)]
    us_days = daily_inputs()
    timed, static = pair(us_days, gate["period"])
    gain, p = gate_bootstrap(timed, static, 10000, 20261114)
    us = {"gain": round(gain, 4), "bootstrap_p_one_sided": round(p, 4), "sharpe": {"static": round(sharpe(static), 4), "timed": round(sharpe(timed), 4)},
          "max_drawdown_excess": {"static": round(max_drawdown(static), 4), "timed": round(max_drawdown(timed), 4)},
          "verdict": decide(gain, p, max_drawdown(static), max_drawdown(timed))}
    months = list(net_returns(us_days, gate["period"]["first_month"], gate["period"]["last_month"], True))
    us["gain_by_period_after_the_fact"] = {}
    for a, b in (("1964-01", "1995-06"), ("1995-07", "2008-12"), ("2009-01", "2018-12")):
        at = [i for i, m in enumerate(months) if a <= m <= b]
        us["gain_by_period_after_the_fact"][f"{a}..{b}"] = round(sharpe(timed[at]) - sharpe(static[at]), 4)
    pairs = [pair(market_days(design, m), design["period"]) for m in design["markets"]]
    timed, static = (np.array([x[k] for x in pairs]) for k in (0, 1))
    gain, p = bootstrap_p(timed, static, design["test"]["draws"], np.random.default_rng(design["test"]["seed"]))
    worst = [float(np.mean([max_drawdown(x) for x in m])) for m in (static, timed)]
    abroad = {"gain": round(gain, 4), "bootstrap_p_one_sided": round(p, 4),
              "gain_by_market": {m: round(sharpe(t) - sharpe(s), 4) for m, t, s in zip(design["markets"], timed, static)},
              "mean_max_drawdown_excess": {"static": round(worst[0], 4), "timed": round(worst[1], 4)}, "verdict": decide(gain, p, *worst)}
    return {"schema": "risk-timing-costs-v1", "computed_on_utc": "2026-12-23", "reason": "simulate() took the trading costs from the value of the mix, not from the monthly returns behind the Sharpe ratio",
            "us_1964_2018": us, "abroad_1995_2021": abroad}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--power", action="store_true")
    parser.add_argument("--costs", action="store_true")
    options = parser.parse_args()
    design = json.loads(DESIGN.read_text(encoding="utf-8"))
    result, path = (power(design), POWER) if options.power else (costs(design), COSTS) if options.costs else (run(design), OUTPUT)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "limits"}, indent=1))


if __name__ == "__main__":
    main()
