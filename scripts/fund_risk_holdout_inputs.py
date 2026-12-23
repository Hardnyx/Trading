"""Daily US market and 10-year Treasury returns for the 1928-2008 risk test.

Market: Mkt-RF + RF of the daily three-factor file of the Kenneth French data
library, from July 1926. Treasury: the yield approximation already registered
for the fund (risk_timing_gate.py), from the archived DGS10 series.
"""
import argparse
import csv
import gzip
import io
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from risk_timing_gate import ROOT, read_series

SOURCE = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_daily_CSV.zip"
OUTPUT = ROOT / "data/historical/fund-risk-holdout-v1/returns.csv.gz"


def market_returns(archive):
    """Daily total return of the US market in percent, by date."""
    with zipfile.ZipFile(archive) as z:
        text = z.read(z.namelist()[0]).decode("latin-1")
    rows = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.split(",")]
        if re.fullmatch(r"\d{8}", cells[0]) and len(cells) == 5:
            excess, rf = float(cells[1]), float(cells[4])
            if min(excess, rf) <= -99:
                raise ValueError("Missing market return on " + cells[0])
            rows[f"{cells[0][:4]}-{cells[0][4:6]}-{cells[0][6:]}"] = excess + rf
    return rows


def treasury_returns(yields, dates):
    """Daily percent return of a 10-year par bond; a day without a quote only accrues."""
    out, last = {}, None
    for d in dates:
        y = yields.get(d, last)
        if last is not None:
            duration = (1 - (1 + last/2)**-20)/last
            out[d] = 100*(last/252 - duration*(y - last))
        last = y
    return out


def build(archive, last_date):
    market = market_returns(archive)
    dates = sorted(d for d in market if d <= last_date)
    yields = {r["date"]: float(r["value"])/100 for r in read_series(ROOT / "data/history/macro/DGS10")
              if re.fullmatch(r"-?\d+(\.\d+)?", r["value"] or "")}
    bond = treasury_returns(yields, dates)
    return [(d, f"{market[d]:.2f}", f"{bond[d]:.5f}" if d in bond else "") for d in dates]


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog="Source: " + SOURCE)
    parser.add_argument("archive", type=Path, help="downloaded three-factor zip file")
    parser.add_argument("--last-date", default="2019-12-31")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    options = parser.parse_args()
    rows, text = build(options.archive, options.last_date), io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(("date", "market", "treasury"))
    writer.writerows(rows)
    options.output.parent.mkdir(parents=True, exist_ok=True)
    options.output.write_bytes(gzip.compress(text.getvalue().encode(), 9, mtime=0))
    print(json.dumps({"rows": len(rows), "first": rows[0][0], "last": rows[-1][0],
                      "first_treasury": next(r[0] for r in rows if r[2]), "bytes": options.output.stat().st_size}))


if __name__ == "__main__":
    main()
