"""Government bond inputs for the registered replication of the bond anchors outside the US.

Subset of the Jordà-Schularick-Taylor Macrohistory Database, release 6, which is
licensed under CC BY-NC-SA 4.0: the long-term and short-term interest rates
(percent per year) and the government bond and bill returns (decimals) of the
countries that publish bond returns. Values are copied unchanged.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "https://www.macrohistory.net/database/ (JSTdatasetR6.xlsx)"
SOURCE_SHA256 = "c1bb91fe56ea50d4f27af5c0fc897d481e89ae38ce41eaecab62134c9354981d"
COLUMNS = ("country", "iso", "year", "ltrate", "stir", "bond_tr", "bill_rate")
# Canada and Ireland publish no bond or bill returns in release 6.
COUNTRIES = ("Australia", "Belgium", "Denmark", "Finland", "France", "Germany", "Italy", "Japan", "Netherlands",
             "Norway", "Portugal", "Spain", "Sweden", "Switzerland", "UK", "USA")
OUTPUT = ROOT / "data/historical/international-bonds-v1/jst-r6-bonds.csv.gz"


def number(value):
    return "" if value is None else repr(float(value))


def build(path):
    """Rows of the registered countries, by country and year, from the release-6 workbook."""
    from openpyxl import load_workbook

    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != SOURCE_SHA256:
        raise ValueError("not the registered JST release 6 workbook")
    rows = load_workbook(io.BytesIO(data), read_only=True, data_only=True).worksheets[0].iter_rows(values_only=True)
    header = list(next(rows))
    index = [header.index(name) for name in COLUMNS]
    out = []
    for row in rows:
        country, iso, year, *values = (row[i] for i in index)
        if country in COUNTRIES:
            out.append((country, iso, int(year), *(number(v) for v in values)))
    if {r[0] for r in out} != set(COUNTRIES) or len({(r[0], r[2]) for r in out}) != len(out):
        raise ValueError("unexpected country coverage or duplicate country-years")
    return sorted(out, key=lambda r: (r[0], r[2]))


def write(rows, output=OUTPUT):
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(COLUMNS)
    writer.writerows(rows)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(gzip.compress(text.getvalue().encode(), 9, mtime=0))
    return hashlib.sha256(output.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog="Source: " + SOURCE)
    parser.add_argument("workbook", type=Path, help="downloaded JSTdatasetR6.xlsx")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    options = parser.parse_args()
    rows = build(options.workbook)
    digest = write(rows, options.output)
    print(json.dumps({"rows": len(rows), "countries": len(COUNTRIES), "first": min(r[2] for r in rows),
                      "last": max(r[2] for r in rows), "sha256": digest}))


if __name__ == "__main__":
    main()
