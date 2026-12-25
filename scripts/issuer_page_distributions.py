"""Audit-only distribution histories from issuer product pages, for v3 cash flows.

These are the universe ETFs that neither the engine's iShares reader
(distributions.py) nor the State Street workbook (ssga_distributions.py)
covers: 32 iShares funds and the iShares gold and silver trusts, 23 Vanguard
funds and KWEB (KraneShares). Each product page states the ex, record and
payable dates and the amount of every recent distribution:

- iShares: the distribution table among the page components, with income,
  short and long term gains, return of capital and their total. For the gold
  and silver trusts IAU and SLV, which make no distributions, the page
  publishes the table empty and the history is empty.
- Vanguard: distributions.incomeCapitalGains in the data-vgn-funds-profile
  attribute, one row per type (Dividend, ROC). For an ETF the page shows the
  field reInvestDate under the heading "Ex-dividend date", so it is the
  ex-date. Rows with the same three dates are one distribution, its parts
  kept by type.
- KraneShares: the yearly tables of the Distribution History section.

As in ssga_distributions.py, a fund's history goes to
data/distributions/histories/<SYMBOL>/<sha256 of its records>.json, and each
observation day leaves one receipt per publisher in
data/distributions/receipts/<publisher>/. The v3 admission audit reads both
after a 21-session horizon. Rows are kept as published; inconsistent dates
are flagged, never corrected. Nothing reaches market.json or the engine.

Access, as the repository owner decided on 24-dic-2026: public product pages
only, one request per fund at most once per UTC day and publisher, two
seconds apart, with the generic client name of the other collectors, and
only where the host's robots.txt allows it. A refusal, a challenge page or a
changed layout is recorded as that fund's error and never retried with other
headers.
"""
import argparse
import datetime as dt
import html
import json
import math
import re
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

try:
    from .bond_profiles import _Components
    from . import ssga_distributions as ssga
except ImportError:
    from bond_profiles import _Components
    import ssga_distributions as ssga

ROOT = Path(__file__).resolve().parents[1]
HISTORIES = "data/distributions/histories"
RECEIPTS = "data/distributions/receipts"
USER_AGENT = ssga.USER_AGENT
MAX_BYTES = 6_000_000
PAUSE_SECONDS = 2.0
# The refresh step stops at 5 minutes. Past this budget, shared by the three
# publishers, no new page is requested, so the receipts are always written.
BUDGET_SECONDS = 240

# iShares funds outside distributions.DISTRIBUTION_URLS. The product id in the
# path is the identity check: the page must name this ticker under this id.
ISHARES = "https://www.ishares.com/us/products/"
ISHARES_FUNDS = {
    "ACWI": "239600/ishares-msci-acwi-etf",
    "ACWX": "239594/ishares-msci-acwi-ex-u-s-etf",
    "DGRO": "264623/ishares-core-dividend-growth-etf",
    "ECH": "239618/ishares-msci-chile-etf",
    "EEM": "239637/ishares-msci-emerging-markets-etf",
    "EFA": "239623/ishares-msci-eafe-etf",
    "EPU": "239606/ishares-msci-peru-and-global-exposure-etf",
    "EWA": "239607/ishares-msci-australia-etf",
    "EWC": "239615/ishares-msci-canada-etf",
    "EWG": "239650/ishares-msci-germany-etf",
    "EWJ": "239665/ishares-msci-japan-etf",
    "EWT": "239686/ishares-msci-taiwan-etf",
    "EWU": "239690/ishares-msci-united-kingdom-etf",
    "EWW": "239670/ishares-msci-mexico-etf",
    "EWZ": "239612/ishares-msci-brazil-etf",
    "FXI": "239536/ishares-china-large-cap-etf",
    "IBB": "239699/ishares-biotechnology-etf",
    "IJH": "239763/ishares-core-s-p-mid-cap-etf",
    "IJR": "239774/ishares-core-s-p-small-cap-etf",
    "INDA": "239659/ishares-msci-india-etf",
    "ITOT": "239724/ishares-core-s-p-total-u-s-stock-market-etf",
    "IWB": "239707/ishares-russell-1000-etf",
    "IWD": "239708/ishares-russell-1000-value-etf",
    "IWF": "239706/ishares-russell-1000-growth-etf",
    "IWM": "239710/ishares-russell-2000-etf",
    "MCHI": "239619/ishares-msci-china-etf",
    "MTUM": "251614/ishares-msci-usa-momentum-factor-etf",
    "MUB": "239766/ishares-national-muni-bond-etf",
    "QUAL": "256101/ishares-msci-usa-quality-factor-etf",
    "SOXX": "239705/ishares-semiconductor-etf",
    "URTH": "239696/ishares-msci-world-etf",
    "USMV": "239695/ishares-msci-usa-min-vol-factor-etf",
}
# iShares grantor trusts that make no distributions. Their page publishes the
# distribution table empty; only for them is an empty table kept, as an empty
# history. A row, if one ever appears, is read like any other.
ISHARES_TRUSTS = {"IAU": "239561/ishares-gold-trust", "SLV": "239855/ishares-silver-trust"}
# Vanguard ETFs with the CUSIP their page gave on 24-dic-2026. The same ticker
# under another CUSIP is another security and is refused.
VANGUARD = "https://investor.vanguard.com/investment-products/etfs/profile/"
VANGUARD_FUNDS = {
    "BND": "921937835", "BNDX": "92203J407", "VB": "922908751", "VBK": "922908595",
    "VBR": "922908611", "VCIT": "92206C870", "VCSH": "92206C409", "VEA": "921943858",
    "VGIT": "92206C706", "VGLT": "92206C847", "VGSH": "92206C102", "VIG": "921908844",
    "VNQ": "922908553", "VO": "922908629", "VOE": "922908512", "VOT": "922908538",
    "VT": "922042742", "VTI": "922908769", "VTV": "922908744", "VUG": "922908736",
    "VV": "922908637", "VWO": "922042858", "VXUS": "921909768",
}
KRANESHARES_FUNDS = {"KWEB": ("https://kraneshares.com/etf/kweb/", "500767306")}

ISHARES_COLUMNS = {
    "recordDate": "Record Date", "exDate": "Ex-Date", "payableDate": "Payable Date",
    "totalDistribution": "Total Distribution", "incomeAmount": "Income",
    "shortTermCapitalGain": "ST Cap Gains", "longTermCapitalGain": "LT Cap Gains",
    "returnOnCapital": "Return of Capital",
}
ISHARES_PARTS = {
    "incomeAmount": "dividend_per_share", "shortTermCapitalGain": "short_term_gain_per_share",
    "longTermCapitalGain": "long_term_gain_per_share", "returnOnCapital": "return_of_capital_per_share",
}
KRANESHARES_HEADER = ["Ex-Date", "Record Date", "Payable Date", "Amount"]
NUMBER = re.compile(r"\$?(\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)")


def _amount(text):
    match = NUMBER.fullmatch(str(text).strip().replace(",", ""))
    if not match:
        raise ValueError(f"amount not understood: {str(text)[:20]!r}")
    value = float(match[1])
    if not math.isfinite(value):
        raise ValueError("amount not finite")
    return value


def _part(value):
    """A component the issuer may leave empty in old rows: kept empty."""
    return None if value is None or str(value).strip() == "" else _amount(value)


def _day(text, fmt):
    text = str(text).strip()
    if not text or text.lower() in {"none", "null", "-", "--"}:
        return None
    return dt.datetime.strptime(text, fmt).date().isoformat()


def finish(records):
    """Sort and flag rows; nothing is corrected."""
    for row in records:
        if row["ex_date"] is None:
            raise ValueError("row without ex-date")
        flags = set(row.get("flags", []))
        if row["record_date"] is None or row["pay_date"] is None:
            flags.add("missing_record_or_pay_date")
        elif row["record_date"] < row["ex_date"] or row["pay_date"] < row["ex_date"]:
            flags.add("dates_out_of_order")
        if flags:
            row["flags"] = sorted(flags)
    records.sort(key=lambda r: (r["ex_date"], r["pay_date"] or "", r["amount_per_share"]))
    dates = [r["ex_date"] for r in records]
    for row in records:
        if dates.count(row["ex_date"]) > 1:
            row["flags"] = sorted(set(row.get("flags", [])) | {"repeated_ex_date"})
    if not records:
        raise ValueError("no distribution rows")
    return records


def ishares_records(page, symbol, product):
    """Rows of an iShares product page whose components name this fund."""
    parser = _Components()
    parser.feed(page)
    ids = [c for c in parser.components if "ticker" in c and "currencyCode" in c]
    if not ids or any(c.get("ticker") != symbol or c.get("currencyCode") != "USD"
                      or str(c.get("productId")) != product.split("/")[0] for c in ids):
        raise ValueError("fund identity or currency differs from the registered product")
    tables = [c["distributionTableData"] for c in parser.components
              if isinstance(c.get("distributionTableData"), list)]
    if len(tables) != 1:
        raise ValueError("distribution table missing or ambiguous")
    if not tables[0] and symbol in ISHARES_TRUSTS:
        return [], []
    columns = {c.get("name"): c for c in tables[0]}
    for key, label in ISHARES_COLUMNS.items():
        if columns.get(key, {}).get("label") != label:
            raise ValueError("distribution column changed: " + key)
    count = len(columns["exDate"].get("value") or [])
    if any(len(columns[k].get("value") or []) != count for k in ISHARES_COLUMNS):
        raise ValueError("distribution columns of different lengths")
    records = []
    for i in range(count):
        cell = lambda key: columns[key]["value"][i]
        row = {"ex_date": _day(cell("exDate"), "%Y%m%d"), "record_date": _day(cell("recordDate"), "%Y%m%d"),
               "pay_date": _day(cell("payableDate"), "%Y%m%d")}
        parts = {name: _part(cell(key)) for key, name in ISHARES_PARTS.items()}
        total = _amount(cell("totalDistribution"))
        row.update(parts, amount_per_share=total, currency="USD")
        if None not in parts.values() and abs(total - sum(parts.values())) > 1e-6:
            row["flags"] = ["total_differs_from_parts"]
        records.append(row)
    return finish(records), []


def vanguard_records(page, symbol, cusip):
    """Rows of a Vanguard ETF profile page whose data names this ticker and CUSIP."""
    found = re.search(r"data-vgn-funds-profile='([^']*)'", page)
    if not found:
        raise ValueError("fund profile data missing")
    data = json.loads(html.unescape(found[1]))
    if ((data.get("dashboard") or {}).get("ticker") != symbol
            or (data.get("overview") or {}).get("cusip") != cusip
            or (data.get("fundFlags") or {}).get("isEtf") is not True):
        raise ValueError("fund identity differs from the registered ETF")
    rows = (data.get("distributions") or {}).get("incomeCapitalGains")
    if not isinstance(rows, list):
        raise ValueError("distribution list missing")
    grouped = {}
    for row in rows:
        kind = str(row.get("type") or "").strip()
        if not kind:
            raise ValueError("distribution row without type")
        key = (_day(row.get("reInvestDate", ""), "%m/%d/%Y"), _day(row.get("recordDate", ""), "%m/%d/%Y"),
               _day(row.get("payableDate", ""), "%m/%d/%Y"))
        parts = grouped.setdefault(key, {})
        parts[kind] = round(parts.get(kind, 0.0) + _amount(row.get("share", "")), 10)
    records = [{"ex_date": ex, "record_date": record, "pay_date": pay, "parts_by_type": parts,
                "amount_per_share": round(sum(parts.values()), 10), "currency": "USD"}
               for (ex, record, pay), parts in grouped.items()]
    return finish(records), []


class _Rows(HTMLParser):
    """Table rows as lists of cell texts, in page order."""

    def __init__(self):
        super().__init__()
        self.rows, self._row, self._cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._row is not None and self._cell is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def kraneshares_records(page, symbol, cusip):
    """Rows of the Distribution History tables of a KraneShares fund page."""
    parser = _Rows()
    parser.feed(page)
    if ["Ticker", symbol] not in parser.rows or ["CUSIP", cusip] not in parser.rows:
        raise ValueError("fund identity differs from the registered security")
    records, inside = [], False
    for row in parser.rows:
        if row == KRANESHARES_HEADER:
            inside = True
            continue
        if inside and len(row) == 4:
            records.append({"ex_date": _day(row[0], "%m/%d/%Y"), "record_date": _day(row[1], "%m/%d/%Y"),
                            "pay_date": _day(row[2], "%m/%d/%Y"), "amount_per_share": _amount(row[3]),
                            "currency": "USD"})
        else:
            inside = False
    return finish(records), []


# Read in this order: the two publishers with small pages first.
SOURCES = {
    "vanguard": {"publisher": "Vanguard", "label": "vanguard-product-page", "reader": vanguard_records,
                 "funds": {s: (VANGUARD + s.lower(), c) for s, c in VANGUARD_FUNDS.items()}, "identity": "cusip"},
    "kraneshares": {"publisher": "KraneShares", "label": "kraneshares-product-page", "reader": kraneshares_records,
                    "funds": dict(KRANESHARES_FUNDS), "identity": "cusip"},
    "ishares": {"publisher": "BlackRock (iShares)", "label": "ishares-product-page", "reader": ishares_records,
                "funds": {s: (ISHARES + p, p) for s, p in {**ISHARES_FUNDS, **ISHARES_TRUSTS}.items()},
                "identity": "product"},
}


def registered():
    """Symbol to source label, for the v3 admission audit."""
    return {symbol: source["label"] for source in SOURCES.values() for symbol in source["funds"]}


def latest_history(root, symbol, publisher):
    folder = Path(root) / HISTORIES / symbol
    best = None
    for path in sorted(folder.glob("*.json")) if folder.exists() else []:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("publisher") == publisher and (best is None or data["observed_at"] > best[1]["observed_at"]):
            best = (path, data)
    return best


def latest_receipt(root, name):
    folder = Path(root) / RECEIPTS / name
    paths = sorted(folder.glob("*.json")) if folder.exists() else []
    return json.loads(paths[-1].read_text(encoding="utf-8")) if paths else None


def due(root, name, observed_at):
    """A publisher is read at most once per UTC day: not again after a receipt of that day."""
    previous = latest_receipt(root, name)
    return not previous or previous["observed_at"][:10] < observed_at[:10]


def robots_allow(fetch, url):
    """What the host's robots.txt says for our client name. A missing file
    (404, 410) allows; any other failure to read it refuses."""
    parts = urlsplit(url)
    robots = f"{parts.scheme}://{parts.netloc}/robots.txt"
    parser = urllib.robotparser.RobotFileParser()
    try:
        raw, _ = fetch(robots)
    except urllib.error.HTTPError as error:
        if error.code in (404, 410):
            return lambda _url: True
        return lambda _url: False
    except (urllib.error.URLError, OSError, ValueError):
        return lambda _url: False
    parser.parse(raw.decode("utf-8", "replace").splitlines())
    return lambda target: parser.can_fetch(USER_AGENT, target)


def collect(name, fetch, observed_at, root=ROOT, funds=None, clock=time.monotonic, pause=time.sleep,
            deadline=None):
    """Read one publisher's pages; write changed histories and the day's receipt.
    No page is requested once `clock()` passes `deadline`."""
    root, source = Path(root), SOURCES[name]
    requested = source["funds"] if funds is None else funds
    deadline = clock() + BUDGET_SECONDS if deadline is None else deadline
    allow = None
    entries, errors, written = {}, {}, []
    for n, (symbol, (url, identity)) in enumerate(requested.items()):
        if clock() > deadline:
            errors[symbol] = "not read: time budget spent"
            continue
        if allow is None:
            allow = robots_allow(fetch, url)
        if not allow(url):
            errors[symbol] = "robots.txt does not allow this page"
            continue
        if n:
            pause(PAUSE_SECONDS)
        try:
            raw, headers = fetch(url)
            records, names = source["reader"](raw.decode("utf-8", "replace"), symbol, identity)
        except urllib.error.HTTPError as error:
            errors[symbol] = f"HTTP {error.code}"
            continue
        except (urllib.error.URLError, OSError) as error:
            errors[symbol] = "network: " + str(error)[:120]
            continue
        except (ValueError, KeyError, TypeError, AttributeError, IndexError) as error:
            errors[symbol] = str(error)[:160]
            continue
        prior = latest_history(root, symbol, source["publisher"])
        records = ssga.carry_observations(records, prior[1] if prior else None, observed_at)
        digest = ssga.sha(ssga.canonical(records))
        path = root / HISTORIES / symbol / f"{digest}.json"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            document = {"schema": "issuer-distribution-history-v1", "symbol": symbol,
                        source["identity"]: identity, "fund_names": names, "currency": "USD",
                        "publisher": source["publisher"], "source_url": url, "source_layer": "issuer",
                        "basis": "issuer-reported-per-share", "observed_at": observed_at,
                        "source_sha256": ssga.sha(raw), "source_last_modified": headers.get("last-modified"),
                        "records_sha256": digest, "records": records, "engine_input": False}
            path.write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            written.append(path.relative_to(root).as_posix())
        entries[symbol] = {"history": path.relative_to(root).as_posix(), "sha256": ssga.sha(path.read_bytes()),
                           "records": len(records), "last_ex_date": records[-1]["ex_date"] if records else None,
                           "source_url": url, "source_sha256": ssga.sha(raw), "source_bytes": len(raw)}
    receipt = {"schema": "issuer-distribution-receipt-v1", "publisher": source["publisher"],
               "observed_at": observed_at, "funds": entries, "errors": errors, "engine_input": False}
    previous = latest_receipt(root, name)
    same_day = previous and previous["observed_at"][:10] == observed_at[:10]
    unchanged = previous and previous.get("funds") == entries and previous.get("errors") == errors
    receipt_path = None
    if entries and not (same_day and unchanged):
        stamp = dt.datetime.fromisoformat(observed_at).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
        target = root / RECEIPTS / name / f"{stamp}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(receipt, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        receipt_path = target.relative_to(root).as_posix()
    return {"publisher": source["publisher"], "funds": len(entries), "requested": len(requested),
            "histories_written": written, "receipt": receipt_path, "errors": errors}


def verify(root=ROOT):
    """Offline check: names match record hashes, identities hold, receipts point at existing bytes."""
    root = Path(root)
    histories = receipts = 0
    for name, source in SOURCES.items():
        for symbol, (_url, identity) in source["funds"].items():
            folder = root / HISTORIES / symbol
            for path in sorted(folder.glob("*.json")) if folder.exists() else []:
                data = json.loads(path.read_text(encoding="utf-8"))
                if data.get("publisher") != source["publisher"]:
                    continue
                digest = ssga.sha(ssga.canonical(data["records"]))
                if path.stem != digest or data["records_sha256"] != digest:
                    raise ValueError(f"{path.name}: records do not match their hash")
                if (data["symbol"] != symbol or data.get(source["identity"]) != identity
                        or data.get("engine_input") is not False):
                    raise ValueError(f"{path.name}: identity or role changed")
                histories += 1
        folder = root / RECEIPTS / name
        for path in sorted(folder.glob("*.json")) if folder.exists() else []:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("publisher") != source["publisher"]:
                raise ValueError(f"{path.name}: receipt of another publisher")
            for symbol, fund in data["funds"].items():
                target = root / fund["history"]
                if (symbol not in source["funds"] or not fund["history"].startswith(f"{HISTORIES}/{symbol}/")
                        or not target.exists() or ssga.sha(target.read_bytes()) != fund["sha256"]):
                    raise ValueError(f"{path.name}: {symbol} history missing or changed")
            receipts += 1
    return {"histories": histories, "receipts": receipts}


def download(url, timeout=30):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("page exceeds size limit")
        return raw, {k.lower(): v for k, v in response.headers.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--verify", action="store_true", help="check stored histories and receipts offline")
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.verify:
        print(json.dumps(verify(options.root), indent=1))
        return 0
    results, failed, deadline = {}, False, time.monotonic() + BUDGET_SECONDS
    for name in SOURCES:
        observed_at = dt.datetime.now(dt.timezone.utc).isoformat()
        if not due(options.root, name, observed_at):
            results[name] = "read earlier this UTC day"
            continue
        results[name] = collect(name, download, observed_at, options.root, deadline=deadline)
        failed = failed or bool(results[name]["errors"])
    print(json.dumps(results, indent=1))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
