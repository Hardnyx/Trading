"""Collect official inputs for the independent historical ranking study.

Four collectors, one artifact each; none of them reads or computes a return:

  funds TICKER...  schedules of investments that S&P 500 index funds filed with
                   the SEC (N-Q, N-CSR, N-CSRS, N-PORT-P), raw and compressed
  fsds             the registrant index of the SEC financial statement data
                   sets: CIK, filer name and instance ticker of every filing
  wiki             the S&P 500 list revision in force at each month-end
  facts N/M        accounting facts as filed (companyfacts, periodic reports) and
                   the periodic filing index of every registrant, shard N of M

Every S&P 500 index fund publishes its full portfolio at its fiscal quarter
ends. Funds whose quarters end in different months cover, together, every
month-end, including members that were later acquired or delisted.
"""
import argparse
import calendar
import concurrent.futures
import datetime as dt
import gzip
import io
import json
import re
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

try:
    from .holdout_sec import Edgar
except ImportError:
    from holdout_sec import Edgar

FUNDS = {  # registrant and series of each S&P 500 index fund
    "SWPPX": (904333, "S000005911"), "PEOPX": (857114, "S000000131"), "DSPIX": (819940, "S000000299"),
    "FXAIX": (819118, "S000006027"), "SVSPX": (826686, "S000005183"), "SPFIX": (778206, "S000016022"),
    "VFINX": (36405, "S000002839"), "IVV": (1100663, "S000004310"), "NOSIX": (916620, "S000001247"),
    "INGIX": (837276, "S000005758"), "PREIX": (858581, "S000002089"), "USSPX": (908695, "S000012915"),
}
FORMS = ("N-Q", "N-CSR", "N-CSRS", "NPORT-P")
FIRST, LAST = "2011-02-28", "2022-10-31"
FSDS = "https://www.sec.gov/files/dera/financial-statement-data-sets/"
CIKS = Path(__file__).resolve().parents[1] / "data/historical/holdout-ranking-v1/ciks.json"
FACTS_UNTIL = "2022-12-31"
PERIODIC = {"10-K", "10-Q", "20-F", "40-F", "10-KT", "10-QT"}
TAGS = set("""
EarningsPerShareDiluted EarningsPerShareBasic EarningsPerShareBasicAndDiluted IncomeLossFromContinuingOperationsPerDilutedShare
IncomeLossFromDiscontinuedOperationsNetOfTaxPerDilutedShare DiscontinuedOperationIncomeLossFromDiscontinuedOperationNetOfTaxPerDilutedShare
RevenueFromContractWithCustomerExcludingAssessedTax RevenueFromContractWithCustomerIncludingAssessedTax Revenues SalesRevenueNet
SalesRevenueGoodsNet RevenuesNetOfInterestExpense OperatingIncomeLoss NetIncomeLoss ProfitLoss IncomeLossFromContinuingOperations
NetIncomeLossAvailableToCommonStockholdersBasic NetCashProvidedByUsedInOperatingActivities
NetCashProvidedByUsedInOperatingActivitiesContinuingOperations PaymentsToAcquirePropertyPlantAndEquipment
PaymentsToAcquireProductiveAssets ShareBasedCompensation PaymentsForRepurchaseOfCommonStock CashAndCashEquivalentsAtCarryingValue
CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents StockholdersEquity PreferredStockValue
StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest Assets AssetsCurrent LiabilitiesCurrent Liabilities
LongTermDebtNoncurrent LongTermDebt LongTermDebtCurrent LongTermDebtAndCapitalLeaseObligationsCurrent DebtCurrent
ShortTermBorrowings CommercialPaper DepreciationDepletionAndAmortization DepreciationAmortizationAndAccretionNet
DepreciationAndAmortization Depreciation AmortizationOfIntangibleAssets TaxesPayableCurrent AccruedIncomeTaxesCurrent GrossProfit
CostOfRevenue CostOfGoodsAndServicesSold CostOfGoodsSold SellingGeneralAndAdministrativeExpense InterestExpense
CommonStockDividendsPerShareDeclared CommonStockDividendsPerShareCashPaid PaymentsOfDividendsCommonStock PaymentsOfDividends
WeightedAverageNumberOfDilutedSharesOutstanding WeightedAverageNumberOfSharesOutstandingBasic CommonStockSharesOutstanding
CommonStockSharesIssued StockholdersEquityNoteStockSplitConversionRatio1 WeightedAverageNumberOfShareOutstandingBasicAndDiluted
ShortTermInvestments MarketableSecuritiesCurrent AvailableForSaleSecuritiesCurrent AvailableForSaleSecuritiesDebtSecuritiesCurrent
OtherShortTermInvestments CashCashEquivalentsAndShortTermInvestments LiabilitiesAndStockholdersEquity CommonStockholdersEquity
PreferredStockValueOutstanding PreferredStockIncludingAdditionalPaidInCapitalNetOfDiscount
IncomeLossFromContinuingOperationsIncludingPortionAttributableToNoncontrollingInterest LoansPayableCurrent NotesPayableCurrent
OtherShortTermBorrowings LongTermDebtAndCapitalLeaseObligationsMaturingCurrent CapitalLeaseObligationsCurrent
AccruedIncomeTaxesPayable DepreciationNonproduction DepreciationAndAmortizationNonproduction OtherDepreciationAndAmortization
""".split()) | {"LongTermDebtMaturitiesRepaymentsOfPrincipalIn" + s for s in (
    "NextTwelveMonths", "YearTwo", "YearThree", "YearFour", "YearFive", "AfterYearFive")}
WIKI_API = "https://en.wikipedia.org/w/api.php"
WIKI_PAGE = "List of S&P 500 companies"
WIKI_AGENT = "TradingResearch/0.3 (https://github.com/Hardnyx/Trading)"


def month_ends(first=FIRST, last=LAST):
    year, month = map(int, first[:7].split("-"))
    while f"{year}-{month:02d}" <= last[:7]:
        yield f"{year}-{month:02d}-{calendar.monthrange(year, month)[1]:02d}"
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def schedule_url(cik, row):
    folder = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{row['accessionNumber'].replace('-', '')}/"
    document = row["primaryDocument"].rsplit("/", 1)[-1] if row["form"].startswith("NPORT") else row["primaryDocument"]
    return folder + (document or row["accessionNumber"] + ".txt")


def fund_filings(edgar, cik, series, first=FIRST, last=LAST):
    """Filings of one series; registrants file one document for many series."""
    _, rows = edgar.submissions(cik)
    index, wanted = {r["accessionNumber"]: r for r in rows}, set()
    for form in FORMS:
        for start in (0, 100):
            page = edgar.get(f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={series}&type={form}"
                             f"&dateb=&owner=include&start={start}&count=100&output=atom").decode("utf-8", "replace")
            found = re.findall(r"<accession-n\w+>([\d-]+)</accession-n\w+>", page)
            wanted |= set(found)
            if len(found) < 100:
                break
    return sorted((index[a] for a in wanted if a in index and first <= index[a]["reportDate"] <= last),
                  key=lambda r: (r["reportDate"], r["filingDate"]))


def collect_funds(tickers, out):
    edgar, report = Edgar(), {}
    for ticker in tickers:
        cik, series = FUNDS[ticker]
        rows, report[ticker] = fund_filings(edgar, cik, series), []

        def fetch(row):
            url = schedule_url(cik, row)
            try:
                raw = edgar.get(url)
            except Exception as error:  # reported, never silently dropped
                return dict(row, url=url, error=f"{type(error).__name__}: {error}")
            name = f"{ticker}_{row['reportDate']}_{row['form'].replace('/', '-')}_{row['accessionNumber']}.gz"
            (out / name).write_bytes(gzip.compress(raw, 6))
            return dict(row, url=url, file=name, bytes=len(raw))
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            report[ticker] = list(pool.map(fetch, rows))
        failed = [r["url"] for r in report[ticker] if "error" in r]
        print(ticker, len(rows), "filings,", len(failed), "failed", failed[:3], flush=True)
    (out / f"funds-{'-'.join(tickers)}.json").write_text(json.dumps(report, indent=0))


def collect_fsds(out, first="2009q2", last="2022q4"):
    edgar = Edgar()
    quarters = [f"{y}q{q}" for y in range(2009, 2023) for q in range(1, 5) if first <= f"{y}q{q}" <= last]
    keep = ("adsh", "cik", "name", "sic", "former", "changed", "form", "period", "fy", "fp", "filed", "instance")
    for quarter in quarters:
        raw = None
        for base in (FSDS, FSDS.replace("/dera/", "/dera/data/")):
            try:
                raw = edgar.get(f"{base}{quarter}.zip", timeout=300)
                break
            except Exception as error:
                print(quarter, base, type(error).__name__, error, flush=True)
        if raw is None:
            continue
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            lines = archive.read("sub.txt").decode("utf-8", "replace").splitlines()
        header = lines[0].split("\t")
        at = [header.index(k) for k in keep]
        rows = ["\t".join(keep)]
        for line in lines[1:]:
            cells = line.split("\t")
            if len(cells) == len(header) and cells[header.index("form")].split("/")[0] in ("10-K", "10-Q", "10-KT", "10-QT", "20-F", "40-F"):
                rows.append("\t".join(cells[i] for i in at))
        (out / f"sub-{quarter}.tsv.gz").write_bytes(gzip.compress("\n".join(rows).encode()))
        print(quarter, len(raw) // 10**6, "MB,", len(rows) - 1, "reports", flush=True)


def filed_facts(body, until=FACTS_UNTIL):
    """Selected facts of periodic reports filed by `until`, in the companyfacts layout."""
    out = {}
    for taxonomy, names in (("us-gaap", TAGS), ("dei", {"EntityCommonStockSharesOutstanding"})):
        for tag, content in (body.get("facts", {}).get(taxonomy) or {}).items():
            if tag not in names:
                continue
            units = {unit: kept for unit, rows in content.get("units", {}).items()
                     if (kept := [{k: r[k] for k in ("start", "end", "val", "accn", "form", "filed") if k in r} for r in rows
                                  if r.get("filed", "9") <= until and (r.get("form") or "").removesuffix("/A") in PERIODIC])}
            if units:
                out.setdefault(taxonomy, {})[tag] = {"units": units}
    return out


def collect_facts(shard, out):
    part, of = map(int, shard.split("/"))
    edgar, ciks = Edgar(), [c for i, c in enumerate(json.loads(CIKS.read_text())) if i % of == part - 1]

    def one(cik):
        record = {"cik": cik}
        try:
            body = edgar.json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json")
            record.update(entity=body.get("entityName"), facts=filed_facts(body))
        except Exception as error:
            record["facts_error"] = f"{type(error).__name__}: {error}"
        try:
            name, rows = edgar.submissions(cik)
            record.update(name=name, filings=[[r["form"], r["filingDate"], r.get("reportDate", ""), r["accessionNumber"]] for r in rows
                          if r["form"].removesuffix("/A") in PERIODIC and "2008-06" <= r["filingDate"] <= FACTS_UNTIL])
        except Exception as error:
            record["filings_error"] = f"{type(error).__name__}: {error}"
        return record
    with concurrent.futures.ThreadPoolExecutor(6) as pool, gzip.open(out / f"facts-{part}-of-{of}.jsonl.gz", "wt") as handle:
        failed = 0
        for record in pool.map(one, ciks):
            failed += "facts_error" in record or "filings_error" in record
            handle.write(json.dumps(record, separators=(",", ":")) + "\n")
    print(len(ciks), "registrants,", failed, "with a missing source", flush=True)


def wiki_get(url, attempts=6):
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": WIKI_AGENT}), timeout=60) as response:
                return response.read()
        except Exception:
            if attempt == attempts - 1:
                raise
            time.sleep(5 * (attempt + 1))


def collect_wiki(out):
    seen, report = {}, []
    for day in month_ends():
        query = urllib.parse.urlencode({"action": "query", "prop": "revisions", "titles": WIKI_PAGE, "rvlimit": 1,
                                        "rvstart": f"{day}T23:59:59Z", "rvdir": "older", "rvprop": "ids|timestamp",
                                        "format": "json"})
        revision = next(iter(json.loads(wiki_get(f"{WIKI_API}?{query}"))["query"]["pages"].values()))["revisions"][0]
        if revision["timestamp"][:10] > day:
            raise ValueError("revision after the cut")
        if revision["revid"] not in seen:
            url = "https://en.wikipedia.org/w/index.php?" + urllib.parse.urlencode({"title": WIKI_PAGE, "oldid": revision["revid"]})
            name = f"wiki-{revision['revid']}.html.gz"
            (out / name).write_bytes(gzip.compress(wiki_get(url)))
            seen[revision["revid"]] = name
            time.sleep(0.5)
        report.append({"cut": day, "revid": revision["revid"], "timestamp": revision["timestamp"], "file": seen[revision["revid"]]})
    (out / "wiki.json").write_text(json.dumps(report, indent=0))
    print(len(report), "month-ends,", len(seen), "revisions", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("collector", choices=("funds", "fsds", "wiki", "facts"))
    parser.add_argument("tickers", nargs="*", help="fund tickers, or the shard N/M of the facts collector")
    args = parser.parse_args()
    out = Path("out")
    out.mkdir(exist_ok=True)
    started = dt.datetime.now(dt.timezone.utc)
    if args.collector == "funds":
        collect_funds(args.tickers or list(FUNDS), out)
    elif args.collector == "fsds":
        collect_fsds(out)
    elif args.collector == "facts":
        collect_facts(args.tickers[0], out)
    else:
        collect_wiki(out)
    print("seconds", round((dt.datetime.now(dt.timezone.utc) - started).total_seconds()))


if __name__ == "__main__":
    main()
