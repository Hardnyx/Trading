"""Daily returns and dated inputs of the funds the web can propose, 1962-2022.

The index funds did not exist for most of the period, so each one is the par
bond of the maturity and credit it holds, repriced every day from public
yields: Treasury constant maturities, Moody's Aaa and Baa averages and the
three-month bill. A year of each fund is its yield, the fall in yield along the
curve as time passes, the price change, its fee and its credit loss. The loss is
the one that gives each credit fund the average return of the real ETF from its
first full month to September 2022. Stocks are the US market of the Kenneth
French data library.
"""
import argparse
import csv
import datetime as dt
import gzip
import io
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from risk_timing_gate import ROOT, read_series

OUTPUT = ROOT / "data/historical/web-proposal-history-v1"
FIRST, LAST, ETF_FIRST = "1962-01-02", "2022-10-31", "2002-10-01"
# maturity in years, share of the long corporate spread, fee, realized credit loss
BONDS = {"SHV": (.4, 0, .0015, 0), "SHY": (1.9, 0, .0015, 0), "IEF": (8.5, 0, .0015, 0), "TLT": (25, 0, .0015, 0),
         "AGG": (6.5, .55, .0003, .0082), "LQD": (12.5, 1, .0014, .0107), "IGSB": (3, .8, .0004, .0116)}
STOCK_FEE = .0003


def values(series):
    out = {}
    for r in read_series(ROOT / "data/history/macro" / series):
        try:
            out[r["date"]] = float(r["value"])/100
        except (TypeError, ValueError):
            continue
    return out


def daily(series, dates):
    """Last published value of each day, with NaN before the first one or after a long silence."""
    known, out, last, seen = values(series), np.full(len(dates), np.nan), np.nan, None
    for i, d in enumerate(dates):
        if d in known:
            last, seen = known[d], dt.date.fromisoformat(d)
        if seen and (dt.date.fromisoformat(d) - seen).days <= 10:
            out[i] = last
    return out


def ramp(series, dates, change=lambda v: v):
    """Monthly average reached in a straight line at the end of its month: nothing is known early."""
    monthly = {k[:7]: change(v) for k, v in values(series).items()}
    out = np.full(len(dates), np.nan)
    months = [d[:7] for d in dates]
    for i, m in enumerate(months):
        year, month = map(int, m.split("-"))
        before = f"{year - (month == 1)}-{(month - 2) % 12 + 1:02d}"
        if m in monthly and before in monthly:
            days = [k for k in range(max(0, i - 25), min(len(dates), i + 26)) if months[k] == m]
            share = (days.index(i) + 1)/len(days)
            out[i] = (1 - share)*monthly[before] + share*monthly[m]
    return out


def bond_equivalent(discount):
    """Yield of a 91-day bill quoted on a discount basis."""
    return 365*discount/(360 - 91*discount)


def par_price(new, coupon, maturity):
    growth = (1 + new/2)**(-2*maturity)
    return coupon/new*(1 - growth) + growth


def par_duration(y, maturity):
    return (1 - (1 + y/2)**(-2*maturity))/y


def market(dates_from=FIRST, dates_to=LAST):
    """US market total return and one-month bill, percent per day."""
    early = {r["date"]: float(r["market"]) for r in csv.DictReader(io.StringIO(gzip.decompress(
        (ROOT / "data/historical/fund-risk-holdout-v1/returns.csv.gz").read_bytes()).decode()))}
    late = {r["date"]: float(r["Mkt-RF"]) + float(r["RF"]) for r in read_series(ROOT / "data/history/factors/ff5-daily")}
    both = {**early, **late}
    dates = sorted(d for d in both if dates_from <= d <= dates_to)
    return dates, np.array([both[d] for d in dates])


def curve(dates):
    """Treasury nodes, long corporate spread and bill, all known on the day."""
    y1, y5, y10 = (daily(s, dates) for s in ("DGS1", "DGS5", "DGS10"))
    y2 = daily("DGS2", dates)
    y2 = np.where(np.isfinite(y2), y2, .75*y1 + .25*y5)
    y20, y30 = daily("DGS20", dates), daily("DGS30", dates)
    bill = daily("DGS3MO", dates)
    bill = np.where(np.isfinite(bill), bill, ramp("TB3MS", dates, bond_equivalent))
    corporate = (daily("DAAA", dates) + daily("DBAA", dates))/2
    corporate = np.where(np.isfinite(corporate), corporate, (ramp("AAA", dates) + ramp("BAA", dates))/2)
    return {"bill": bill, "y1": y1, "y2": y2, "y5": y5, "y10": y10, "y20": y20, "y30": y30, "corporate": corporate}


def at_maturity(c, m, long):
    """Treasury yield at a maturity and slope of the curve there, by straight lines between nodes."""
    nodes = [(.25, c["bill"]), (1, c["y1"]), (2, c["y2"]), (5, c["y5"]), (10, c["y10"]), (20, long)]
    if m >= 20:
        return long.copy(), np.zeros(len(long))
    for (a, ya), (b, yb) in zip(nodes, nodes[1:]):
        if a <= m <= b:
            return ya + (yb - ya)*(m - a)/(b - a), (yb - ya)/(b - a)
    raise ValueError("Maturity outside the curve")


def fund_yields(c, name, long):
    m, share, _, _ = BONDS[name]
    base, slope = at_maturity(c, m, long)
    return base + share*(c["corporate"] - long), slope


def fund_returns(c):
    """Percent per day. A change of source of the long yield never counts as a price move."""
    n, out = len(c["y1"]), {}
    long20, long30 = c["y20"], np.where(np.isfinite(c["y30"]), c["y30"], c["y20"])
    for name, (m, _, fee, loss) in BONDS.items():
        a, slope_a = fund_yields(c, name, long20)
        b, slope_b = fund_yields(c, name, long30)
        r = np.full(n, np.nan)
        for y, slope in ((b, slope_b), (a, slope_a)):   # the 20-year series wins when both days have it
            y0, y1 = y[:-1], y[1:]
            good = np.isfinite(y0) & np.isfinite(y1)
            r[1:][good] = ((y0 + par_duration(y0, m)*slope[:-1] - fee - loss)/252 + par_price(y1, y0, m) - 1)[good]
        out[name] = 100*r
    return out


def real_returns(dates):
    """Total return of the real funds, percent per day, on the days they traded."""
    out = {}
    for name in ("SPY", *BONDS):
        rows = read_series(ROOT / "data/history/prices" / name)
        close = {r["date"]: float(r["close"]) for r in rows if r.get("close")}
        paid = {}
        for r in rows:
            if r.get("type") == "dividend":
                paid[r["date"]] = paid.get(r["date"], 0) + float(r["value"])
        r = np.full(len(dates), np.nan)
        for i, (a, b) in enumerate(zip(dates, dates[1:]), 1):
            if a in close and b in close:
                r[i] = 100*((close[b] + paid.get(b, 0))/close[a] - 1)
        out[name] = r
    return out


def known_inflation(cut):
    """Yearly CPI change published by the end of the month: that of the month before."""
    cpi = values("CPIAUCSL")
    year, month = int(cut[:4]), int(cut[5:7]) - 1
    return cpi[f"{year}-{month:02d}-01"]/cpi[f"{year - 1}-{month:02d}-01"] - 1


def cuts(dates, c, first=1966, last=2021):
    shiller = {r["date"][:7]: r for r in read_series(ROOT / "data/history/valuation")}
    breakeven, out = daily("T10YIE", dates), {}
    for year in range(first, last + 1):
        i = max(k for k, d in enumerate(dates) if d[:7] == f"{year}-09")
        long = c["y20"] if np.isfinite(c["y20"][i]) else c["y30"]
        profiles = {}
        for name, (m, _, fee, _) in BONDS.items():
            y = float(fund_yields(c, name, long)[0][i])
            profiles[name] = {"yieldToMaturity": round(y, 6), "duration": round(float(par_duration(y, m)), 4), "expenseRatio": fee}
        # price of the month over the earnings of the year to June, the last ones already reported
        price, earnings = float(shiller[f"{year}-09"]["price"]), float(shiller[f"{year}-06"]["earnings"])
        dividend = float(shiller[f"{year}-06"]["dividend"])
        out[dates[i]] = {"profiles": profiles, "price_earnings": round(price/earnings, 3),
                         "dividend_yield": round(dividend/price, 6),
                         "inflation": round(float(breakeven[i]) if np.isfinite(breakeven[i]) else known_inflation(dates[i]), 6),
                         "inflation_source": "T10YIE" if np.isfinite(breakeven[i]) else "CPIAUCSL yearly change",
                         "bill": round(float(c["bill"][i]), 6), "ten_year": round(float(c["y10"][i]), 6)}
    return out


def build():
    dates, stocks = market()
    c = curve(dates)
    funds = {"SPY": stocks - 100*STOCK_FEE/252, **fund_returns(c)}
    bill = np.full(len(dates), np.nan)
    bill[1:] = 100*c["bill"][:-1]/252
    funds["BILL"] = bill
    return dates, funds, c, cuts(dates, c)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    options = parser.parse_args()
    dates, funds, c, dated = build()
    options.output.mkdir(parents=True, exist_ok=True)
    for name, columns, start in (("funds", funds, FIRST), ("etf", {**real_returns(dates), "BILL": funds["BILL"]}, ETF_FIRST)):
        text = io.StringIO()
        writer = csv.writer(text, lineterminator="\n")
        writer.writerow(("date", *columns, "bill_yield", "ten_year_yield"))
        for i, d in enumerate(dates):
            if d >= start:
                writer.writerow((d, *("" if np.isnan(v[i]) else f"{v[i]:.5f}" for v in columns.values()),
                                 *("" if np.isnan(c[k][i]) else f"{100*c[k][i]:.4f}" for k in ("bill", "y10"))))
        (options.output / f"{name}.csv.gz").write_bytes(gzip.compress(text.getvalue().encode(), 9, mtime=0))
    (options.output / "cuts.json").write_text(json.dumps({"schema": "web-proposal-history-cuts-v1", "cuts": dated}, indent=1) + "\n")
    print(json.dumps({"days": len(dates), "first": dates[0], "last": dates[-1], "cuts": len(dated),
                      "missing": {k: int(np.isnan(v[1:]).sum()) for k, v in funds.items()}}))


if __name__ == "__main__":
    main()
