"""Exploration only: sample schedules of investments of S&P 500 index funds."""
import gzip
import json
import re
import sys
from pathlib import Path

try:
    from .holdout_sec import Edgar, document_url
except ImportError:
    from holdout_sec import Edgar, document_url

SERIES = {"FXAIX": (819118, "S000006027"), "SPFIX": (778206, "S000016022"), "SVSPX": (826686, "S000005183"),
          "SWPPX": (904333, "S000005911"), "PEOPX": (857114, "S000000131"), "DSPIX": (819940, "S000000299"),
          "VFINX": (36405, "S000002839"), "IVV": (1100663, "S000004310"), "PREIX": (858581, "S000002089"),
          "USSPX": (908695, "S000012915"), "NOSIX": (916620, "S000001247"), "INGIX": (837276, "S000005758")}
WANTED = ("2011-05", "2014-05", "2017-05", "2019-05")


def main():
    out = Path("out")
    out.mkdir(exist_ok=True)
    edgar, table = Edgar(), []
    for ticker, (cik, series) in SERIES.items():
        name, rows = edgar.submissions(cik)
        by = {r["accessionNumber"]: r for r in rows}
        accessions = set()
        for form in ("N-Q", "N-CSR", "N-CSRS"):
            page = edgar.get("https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=" + series +
                             f"&type={form}&dateb=&owner=include&count=100&output=atom").decode("utf-8", "replace")
            accessions |= set(re.findall(r"<accession-n\w+>([\d-]+)</accession-n\w+>", page))
        found = sorted((by[a] for a in accessions if a in by), key=lambda r: r["filingDate"])
        table.append([ticker, cik, name, len(accessions), len(found)])
        for start in WANTED:
            row = next((r for r in found if r["filingDate"] >= start), None)
            if not row:
                continue
            url = document_url(cik, row)
            try:
                raw = edgar.get(url)
            except Exception as error:
                print(ticker, url, type(error).__name__, error)
                continue
            path = out / f"{ticker}-{row['reportDate']}-{row['form'].replace('/', '')}.gz"
            path.write_bytes(gzip.compress(raw))
            print(ticker, row["form"], row["filingDate"], row["reportDate"], len(raw), url)
        (out / f"{ticker}-filings.json").write_text(json.dumps(found, indent=0))
    print(json.dumps(table))


if __name__ == "__main__":
    main()
