"""Exploration only: which index funds filed full schedules for every month-end."""
import json
import re
import sys
from pathlib import Path

try:
    from .holdout_sec import Edgar
except ImportError:
    from holdout_sec import Edgar

TICKERS = "FXAIX FUSEX SWPPX VFINX VFIAX PEOPX DSPIX IVV WFSPX SVSPX PREIX USSPX MSXAX BSPIX NOSIX SPFIX INGIX".split()


def main():
    out = Path("out")
    out.mkdir(exist_ok=True)
    edgar = Edgar()
    funds = edgar.json("https://www.sec.gov/files/company_tickers_mf.json")
    index = {row[3]: row for row in funds["data"]}
    report = {}
    for ticker in TICKERS:
        row = index.get(ticker)
        if not row:
            print(ticker, "not in the current fund list")
            continue
        cik, series = row[0], row[1]
        found = []
        for form in ("N-Q", "N-CSR", "N-CSRS", "NPORT-P"):
            for start in range(0, 200, 100):
                url = ("https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=" + series +
                       f"&type={form}&dateb=&owner=include&start={start}&count=100&output=atom")
                try:
                    page = edgar.get(url).decode("utf-8", "replace")
                except Exception as error:
                    print(ticker, form, type(error).__name__, error)
                    break
                entries = re.findall(r"<entry>(.*?)</entry>", page, re.S)
                for entry in entries:
                    get = lambda tag: (re.search(rf"<{tag}>(.*?)</{tag}>", entry, re.S) or [None, ""])[1]
                    found.append([get("filing-type"), get("filing-date"), get("accession-number") or get("accession-nunber"), get("filing-href")])
                if len(entries) < 100:
                    break
        report[ticker] = {"cik": cik, "series": series, "filings": sorted(found, key=lambda r: r[1])}
        kept = [r for r in report[ticker]["filings"] if "2010-06" <= r[1] <= "2023-01"]
        print(ticker, cik, series, len(found), "filings;", len(kept), "in 2010-06..2023-01; first", kept[:1], "last", kept[-1:])
    (out / "fund-filings.json").write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
