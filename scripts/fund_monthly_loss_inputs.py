"""Daily returns for the registered test of the fund's monthly loss.

Three foreign markets in dollars, from the regional daily files of the Kenneth
French data library, and the parts of the fund mix on US sessions.
"""
import argparse
import csv
import gzip
import io
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fund_risk_holdout_inputs import ROOT, market_returns, read_series, treasury_returns

SOURCE = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
FILES = {"europe": "Europe_3_Factors_Daily", "japan": "Japan_3_Factors_Daily", "asia_pacific": "Asia_Pacific_ex_Japan_3_Factors_Daily",
         "developed": "Developed_ex_US_3_Factors_Daily", "us": "F-F_Research_Data_Factors_daily"}
OUTPUT = ROOT / "data/historical/fund-monthly-loss-v1/returns.csv.gz"


def on_sessions(returns, sessions):
    """Percent returns compounded over the days that are not a session of the other calendar."""
    out, level = {}, 1.0
    for d in sorted(returns):
        level *= 1 + returns[d]/100
        if d in sessions:
            out[d], level = 100*(level - 1), 1.0
    return out


def build(folder, last_date):
    series = {name: {d: r for d, r in market_returns(folder / f"{file}_CSV.zip").items() if d <= last_date} for name, file in FILES.items()}
    dates = sorted(series["europe"])
    sessions = {d for d in series["us"] if d >= dates[0]}
    yields = {r["date"]: float(r["value"])/100 for r in read_series(ROOT / "data/history/macro/DGS10")
              if re.fullmatch(r"-?\d+(\.\d+)?", r["value"] or "")}
    bond, developed = treasury_returns(yields, sorted(sessions)), on_sessions(series["developed"], sessions)
    return [(d, *(f"{series[k][d]:.2f}" for k in ("europe", "japan", "asia_pacific")),
             *((f"{series['us'][d]:.2f}", f"{developed[d]:.4f}", f"{bond[d]:.5f}") if d in bond else ("", "", ""))) for d in dates]


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog="Source: " + SOURCE)
    parser.add_argument("folder", type=Path, help="folder with the five downloaded files")
    parser.add_argument("--last-date", default="2021-12-31")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    options = parser.parse_args()
    rows, text = build(options.folder, options.last_date), io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(("date", "europe", "japan", "asia_pacific", "us", "developed", "treasury"))
    writer.writerows(rows)
    options.output.parent.mkdir(parents=True, exist_ok=True)
    options.output.write_bytes(gzip.compress(text.getvalue().encode(), 9, mtime=0))
    print(json.dumps({"rows": len(rows), "first": rows[0][0], "last": rows[-1][0], "us_sessions": sum(bool(r[4]) for r in rows),
                      "bytes": options.output.stat().st_size}))


if __name__ == "__main__":
    main()
