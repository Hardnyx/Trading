"""Audit-only State Street (SPDR) distribution histories for v3 cash flows.

State Street publishes one workbook with the ex, record and payable dates and
the dividend and capital-gain amounts of every SPDR fund. For the universe
funds it lists, each history is written beside the iShares ones in
data/distributions/histories/<SYMBOL>/, named by the hash of its records.
Every observation day also leaves a short receipt in
data/distributions/receipts/ssga/ naming the history each fund had when the
workbook was read, so a later observation exists even when the workbook does
not change. The v3 admission audit reads both after a 21-session horizon.

Rows are kept as the issuer published them; inconsistent dates are flagged,
never corrected. Nothing is attached to market.json, so the engine's inputs
do not change.
"""
import argparse
import datetime as dt
import hashlib
import io
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URL = "https://www.ssga.com/library-content/products/fund-data/etfs/us/spdr-etf-historical-distributions.xlsx"
PUBLISHER = "State Street Global Advisors"
HISTORIES = "data/distributions/histories"
RECEIPTS = "data/distributions/receipts/ssga"
USER_AGENT = "TradingResearch/0.3 (https://github.com/Hardnyx/Trading)"
MAX_BYTES = 5_000_000
HEADER = ("FUND NAME", "TICKER", "CUSIP", "EX-DATE", "RECORD DATE", "PAYABLE DATE",
          "DIVIDEND ($)", "SHORT TERM CAPITAL GAIN ($)", "LONG TERM CAPITAL GAIN ($)", "FREQUENCY")
# Universe funds the workbook lists, with the CUSIP it gave on 13-dec-2026.
# The same ticker under another CUSIP is another security and is refused.
# GLD is not listed: the gold trust makes no distributions.
FUNDS = {
    "BIL": "78468R663", "DIA": "78467X109", "JNK": "78468R622", "KRE": "78464A698",
    "SPDW": "78463X889", "SPEM": "78463X509", "SPSM": "78468R853", "SPTM": "78464A805",
    "SPY": "78462F103", "XBI": "78464A870", "XLB": "81369Y100", "XLC": "81369Y852",
    "XLE": "81369Y506", "XLF": "81369Y605", "XLI": "81369Y704", "XLK": "81369Y803",
    "XLP": "81369Y308", "XLRE": "81369Y860", "XLU": "81369Y886", "XLV": "81369Y209",
    "XLY": "81369Y407",
}
AMOUNT = re.compile(r"\d+(\.\d+)?")
COMPONENTS = ("dividend_per_share", "short_term_gain_per_share", "long_term_gain_per_share")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _text(cell):
    if cell is None:
        return ""
    if isinstance(cell, (dt.datetime, dt.date)):
        return (cell.date() if isinstance(cell, dt.datetime) else cell).isoformat()
    return str(cell).strip()


def _date(cell):
    text = _text(cell)
    if not text:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return text
    return dt.datetime.strptime(text, "%m/%d/%Y").date().isoformat()


def _amount(cell):
    text = _text(cell)
    if not text:
        return None
    if not AMOUNT.fullmatch(text):
        raise ValueError("amount is not a plain non-negative number: " + text[:20])
    return float(text)


def read_rows(raw):
    """Header-checked rows of the single distribution sheet."""
    import openpyxl
    book = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    try:
        if len(book.sheetnames) != 1:
            raise ValueError("Issuer workbook sheets changed: " + ",".join(book.sheetnames))
        rows = iter(book[book.sheetnames[0]].iter_rows(values_only=True))
        header = tuple(_text(c) for c in next(rows, ()))
        if header[:len(HEADER)] != HEADER or any(header[len(HEADER):]):
            raise ValueError("Issuer workbook columns changed")
        return [r[:len(HEADER)] for r in rows if any(_text(c) for c in r)]
    finally:
        book.close()


def fund_records(rows, symbol, cusip):
    """One fund's rows as published, sorted, with flags instead of corrections."""
    mine = [r for r in rows if _text(r[1]) == symbol]
    if not mine:
        raise ValueError("fund not listed")
    if {_text(r[2]) for r in mine} != {cusip}:
        raise ValueError("CUSIP differs from the registered security")
    records = []
    for r in mine:
        ex, record, pay = _date(r[3]), _date(r[4]), _date(r[5])
        if ex is None:
            raise ValueError("row without ex-date")
        parts = dict(zip(COMPONENTS, (_amount(c) for c in r[6:9])))
        if all(v is None for v in parts.values()):
            raise ValueError("row without amounts")
        row = {"ex_date": ex, "record_date": record, "pay_date": pay, **parts,
               "amount_per_share": round(sum(v for v in parts.values() if v is not None), 9),
               "frequency": _text(r[9]), "currency": "USD"}
        flags = []
        if record is None or pay is None:
            flags.append("missing_record_or_pay_date")
        elif record < ex or pay < ex:
            flags.append("dates_out_of_order")
        if flags:
            row["flags"] = flags
        records.append(row)
    records.sort(key=lambda r: (r["ex_date"], r["pay_date"] or "", r["amount_per_share"]))
    dates = [r["ex_date"] for r in records]
    for row in records:
        if dates.count(row["ex_date"]) > 1:
            row["flags"] = sorted(set(row.get("flags", [])) | {"repeated_ex_date"})
    names = {_text(r[0]) for r in mine}
    return records, sorted(names)


def carry_observations(records, previous, observed_at):
    """Keep the first time each unchanged row was seen; new or revised rows get now."""
    pool = {}
    for row in (previous or {}).get("records", []):
        key = canonical({k: v for k, v in row.items() if k != "observed_at"})
        pool.setdefault(key, []).append(row["observed_at"])
    for row in records:
        seen = pool.get(canonical(row))
        row["observed_at"] = seen.pop(0) if seen else observed_at
    return records


def latest_history(root, symbol):
    folder = Path(root) / HISTORIES / symbol
    best = None
    for path in sorted(folder.glob("*.json")) if folder.exists() else []:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("publisher") == PUBLISHER and (best is None or data["observed_at"] > best[1]["observed_at"]):
            best = (path, data)
    return best


def history_document(symbol, cusip, names, records, observed_at, source):
    return {"schema": "issuer-distribution-history-v1", "symbol": symbol, "cusip": cusip,
            "fund_names": names, "currency": "USD", "publisher": PUBLISHER,
            "source_url": URL, "source_layer": "issuer", "basis": "issuer-reported-per-share",
            "observed_at": observed_at, "source_sha256": source["sha256"],
            "source_last_modified": source.get("last_modified"),
            "records_sha256": sha(canonical(records)), "records": records,
            "engine_input": False}


def latest_receipt(root):
    folder = Path(root) / RECEIPTS
    paths = sorted(folder.glob("*.json")) if folder.exists() else []
    return json.loads(paths[-1].read_text(encoding="utf-8")) if paths else None


def collect(raw, observed_at, root=ROOT, headers=None, funds=None):
    """Write changed histories and, once per observation day or on change, a receipt."""
    root = Path(root)
    requested = FUNDS if funds is None else funds
    headers = headers or {}
    source = {"sha256": sha(raw), "bytes": len(raw), "last_modified": headers.get("last-modified")}
    rows = read_rows(raw)
    funds, errors, written = {}, {}, []
    for symbol, cusip in requested.items():
        try:
            records, names = fund_records(rows, symbol, cusip)
        except ValueError as error:
            errors[symbol] = str(error)[:160]
            continue
        prior = latest_history(root, symbol)
        records = carry_observations(records, prior[1] if prior else None, observed_at)
        digest = sha(canonical(records))
        path = root / HISTORIES / symbol / f"{digest}.json"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            document = history_document(symbol, cusip, names, records, observed_at, source)
            path.write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            written.append(path.relative_to(root).as_posix())
        funds[symbol] = {"history": path.relative_to(root).as_posix(), "sha256": sha(path.read_bytes()),
                         "records": len(records), "last_ex_date": records[-1]["ex_date"]}
    receipt = {"schema": "issuer-distribution-receipt-v1", "publisher": PUBLISHER, "source_url": URL,
               "observed_at": observed_at, "source_sha256": source["sha256"], "source_bytes": source["bytes"],
               "source_last_modified": source["last_modified"], "funds": funds, "errors": errors,
               "engine_input": False}
    previous = latest_receipt(root)
    same_day = previous and previous["observed_at"][:10] == observed_at[:10]
    unchanged = previous and previous.get("funds") == funds and previous.get("errors") == errors
    receipt_path = None
    if funds and not (same_day and unchanged):
        stamp = dt.datetime.fromisoformat(observed_at).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
        target = root / RECEIPTS / f"{stamp}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(receipt, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        receipt_path = target.relative_to(root).as_posix()
    return {"funds": len(funds), "requested": len(requested), "histories_written": written,
            "receipt": receipt_path, "errors": errors, "source_sha256": source["sha256"]}


def verify(root=ROOT):
    """Offline check: names match record hashes, receipts point at existing bytes."""
    root = Path(root)
    histories = 0
    for symbol in FUNDS:
        folder = root / HISTORIES / symbol
        for path in sorted(folder.glob("*.json")) if folder.exists() else []:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("publisher") != PUBLISHER:
                continue
            digest = sha(canonical(data["records"]))
            if path.stem != digest or data["records_sha256"] != digest:
                raise ValueError(f"{path.name}: records do not match their hash")
            if data["symbol"] != symbol or data["cusip"] != FUNDS[symbol] or data.get("engine_input") is not False:
                raise ValueError(f"{path.name}: identity or role changed")
            histories += 1
    receipts = 0
    folder = root / RECEIPTS
    for path in sorted(folder.glob("*.json")) if folder.exists() else []:
        data = json.loads(path.read_text(encoding="utf-8"))
        for symbol, fund in data["funds"].items():
            target = root / fund["history"]
            if symbol not in FUNDS or not target.exists() or sha(target.read_bytes()) != fund["sha256"]:
                raise ValueError(f"{path.name}: {symbol} history missing or changed")
        receipts += 1
    return {"histories": histories, "receipts": receipts}


def download(url=URL, timeout=60):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Issuer workbook exceeds size limit")
        return raw, {k.lower(): v for k, v in response.headers.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="check stored histories and receipts offline")
    options = parser.parse_args()
    if options.verify:
        print(json.dumps(verify(), indent=1))
        return 0
    raw, headers = download()
    result = collect(raw, dt.datetime.now(dt.timezone.utc).isoformat(), ROOT, headers)
    print(json.dumps(result, indent=1))
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
