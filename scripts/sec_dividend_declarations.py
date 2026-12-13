"""Audit-only dividend declarations from issuers' SEC EDGAR filings (v3 cash flows).

Stocks have no issuer distribution table like the ETF workbooks. Companies
announce each dividend in a filed current report (8-K) or in the press release
attached to it, stating the amount per share, the record date and the payment
date. This module reads those filings through EDGAR's documented endpoints
with the identified contact in SEC_USER_AGENT (it refuses to run without one);
the frozen rules of sec_dividend_rules.py extract the declarations. Ex-dates
are not taken from the filings: the v3 audit pairs the declarations with the
stamped Yahoo ex-date index and any disagreement blocks the stock.

`collect` keeps, for every stock held by a monthly capture or by a daily
proposal of the last 45 days, a history of the declarations found since
1-jul-2026 in data/distributions/declarations/<SYMBOL>/, named by the hash of
its content, and a daily receipt in data/distributions/receipts/sec/. Each
filing is read once; a filing that cannot be read completely is retried on the
next run and leaves the stock out of that day's receipt. `probe` measures the
pairing on past dividends and writes a report outside the repository. Nothing
is attached to market.json, so the engine's inputs do not change.
"""
import argparse
import collections
import datetime as dt
import glob
import gzip
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

try:
    from . import sec_dividend_rules as rules
except ImportError:
    import sec_dividend_rules as rules

ROOT = Path(__file__).resolve().parents[1]
SUBMISSIONS = "https://data.sec.gov/submissions/"
ARCHIVES = "https://www.sec.gov/Archives/edgar/data/"
# Dividend declarations appear under results (2.02), Regulation FD (7.01) or
# other events (8.01); reports with none of these items are not read.
ITEMS = {"2.02", "7.01", "8.01"}
FORMS = {"8-K", "8-K/A"}
MAX_BYTES = 12_000_000
MAX_PAGES = 12
REQUEST_INTERVAL = 0.15  # seconds between requests, below EDGAR's 10 per second
# Research probes are slower, so a probe and the refresh together stay below
# EDGAR's 10 requests per second for one declared contact.
RESEARCH_INTERVAL = 0.35
DECLARATIONS = "data/distributions/declarations"
RECEIPTS = "data/distributions/receipts/sec"
CAPTURES = "data/confirmatory/full-engine-v2/origins"
AMENDMENT = "docs/protocolo-confirmacion-integral-v3-enmienda-flujos.json"
COLLECT_SINCE = "2026-07-01"
RECENT_PROPOSAL_DAYS = 45
PUBLISHER = "SEC EDGAR"
SOURCE = "issuer 8-K reports with item 2.02, 7.01 or 8.01 and their EX-99 exhibits"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def rules_sha256():
    return sha(Path(rules.__file__).read_bytes())


class Edgar:
    """EDGAR client: identified contact, at most one request per interval, gzip."""

    def __init__(self, agent, interval=REQUEST_INTERVAL, opener=urllib.request.urlopen, clock=time.monotonic,
                 sleep=time.sleep, max_bytes=MAX_BYTES):
        if not agent or not agent.strip():
            raise ValueError("SEC_USER_AGENT is required: EDGAR asks automated clients to identify a contact")
        self.agent, self.interval, self.opener, self.clock, self.sleep = agent.strip(), interval, opener, clock, sleep
        self.max_bytes = max_bytes
        self.last = None
        self.requests = 0

    def get(self, url):
        for attempt in range(4):
            if self.last is not None:
                pause = self.interval - (self.clock() - self.last)
                if pause > 0:
                    self.sleep(pause)
            self.last = self.clock()
            self.requests += 1
            request = urllib.request.Request(url, headers={"User-Agent": self.agent, "Accept-Encoding": "gzip"})
            try:
                with self.opener(request, timeout=60) as response:
                    raw = response.read(self.max_bytes + 1)
                    if len(raw) > self.max_bytes:
                        raise ValueError("document exceeds size limit")
                    return gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
            except urllib.error.HTTPError as error:
                if error.code not in (429, 500, 502, 503, 504) or attempt == 3:
                    raise
            except (urllib.error.URLError, TimeoutError):
                if attempt == 3:
                    raise
            self.sleep(2 ** (attempt + 1))
        raise RuntimeError("unreachable")


def company_filings(edgar, cik, since):
    """8-K reports filed on or after `since`, newest first, with their items."""
    body = json.loads(edgar.get(f"{SUBMISSIONS}CIK{int(cik):010d}.json"))
    pages = [body["filings"]["recent"]]
    for extra in body["filings"].get("files", [])[:MAX_PAGES]:
        if extra.get("filingTo", "9999") < since:
            continue
        pages.append(json.loads(edgar.get(SUBMISSIONS + extra["name"])))
    output = {}
    for page in pages:
        for i, form in enumerate(page.get("form", [])):
            filed = page["filingDate"][i]
            if form not in FORMS or filed < since:
                continue
            items = {x.strip() for x in (page.get("items") or [""] * len(page["form"]))[i].split(",") if x.strip()}
            accession = page["accessionNumber"][i]
            output[accession] = {"accession": accession, "form": form, "filed": filed,
                                 "accepted_at": (page.get("acceptanceDateTime") or [""] * len(page["form"]))[i],
                                 "items": sorted(items), "primary": page["primaryDocument"][i],
                                 "relevant": not items or bool(items & ITEMS)}
    return sorted(output.values(), key=lambda f: (f["filed"], f["accession"]), reverse=True)


class _Index(HTMLParser):
    """Rows of an EDGAR filing index: (document href, type)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.row, self.cell, self.href, self.in_cell = [], None, [], None, False

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row, self.href = [], None
        elif tag == "td" and self.row is not None:
            self.in_cell, self.cell = True, []
        elif tag == "a" and self.in_cell:
            self.href = dict(attrs).get("href")

    def handle_endtag(self, tag):
        if tag == "td" and self.row is not None:
            self.row.append("".join(self.cell).strip())
            self.in_cell = False
        elif tag == "tr" and self.row:
            if len(self.row) >= 4 and self.href:
                self.rows.append((self.href, self.row[3]))
            self.row = None

    def handle_data(self, data):
        if self.in_cell:
            self.cell.append(data)


def filing_documents(edgar, cik, accession):
    """Primary report and EX-99 exhibits of a filing, as (url, type, name)."""
    folder = f"{ARCHIVES}{int(cik)}/{accession.replace('-', '')}/"
    parser = _Index()
    parser.feed(edgar.get(f"{folder}{accession}-index.htm").decode("utf-8", "replace"))
    output = []
    for href, kind in parser.rows:
        name = href.split("/")[-1]
        if not re.search(r"\.(htm|html|txt)$", name, re.I):
            continue
        if kind.upper() in FORMS or kind.upper().startswith("EX-99"):
            output.append((folder + name, kind.upper(), name))
    return output


def read_filing(edgar, cik, filing):
    """One filing's documents with the declarations found in each; raises if any is unreadable."""
    documents, found, skipped = [], [], []
    for url, kind, name in filing_documents(edgar, cik, filing["accession"]):
        raw = edgar.get(url)
        documents.append({"name": name, "type": kind, "sha256": sha(raw)})
        hits, missed = rules.declarations(raw, filing["filed"])
        for item in hits:
            item.update({"accession": filing["accession"], "document": name, "document_type": kind,
                         "filed": filing["filed"], "accepted_at": filing["accepted_at"], "document_sha256": sha(raw)})
            found.append(item)
        for item in missed:
            item.update({"accession": filing["accession"], "document": name})
            skipped.append(item)
    entry = {k: filing[k] for k in ("accession", "form", "filed", "accepted_at", "items")}
    entry["documents"] = documents
    return entry, found, skipped


def scan_company(edgar, cik, since, known=(), log=None):
    """Declarations in the relevant 8-K reports of one issuer since a date, except `known` filings."""
    records, skipped, errors, examined = [], [], [], []
    for filing in company_filings(edgar, cik, since):
        if not filing["relevant"] or filing["accession"] in known:
            continue
        try:
            entry, found, missed = read_filing(edgar, cik, filing)
        except Exception as error:  # one unreadable filing must not hide the others
            errors.append(f"{filing['accession']}: {str(error)[:120]}")
            continue
        examined.append(entry)
        records.extend(found)
        skipped.extend(missed)
        if log:
            log(f"{cik} {filing['accession']} {filing['filed']} {len(records)}")
    return {"declarations": records, "skipped": skipped, "errors": errors,
            "filings_examined": [e["accession"] for e in examined], "entries": examined}


def target_stocks(root, assets, today):
    """Stocks held by a monthly capture, or by a daily proposal of the last 45 days."""
    root = Path(root)
    held = set()
    for path in sorted((root / CAPTURES).glob("*.json.gz")) if (root / CAPTURES).exists() else []:
        capture = json.loads(gzip.decompress(path.read_bytes()))
        proposal = json.loads(capture.get("proposal_json") or "null") or {}
        held.update(p["symbol"] for p in proposal.get("positions", []))
    first = (today - dt.timedelta(days=RECENT_PROPOSAL_DAYS)).isoformat()
    for path in sorted((root / "data/forecasts").glob("*.json")):
        if path.stem >= first:
            held.update(p["symbol"] for p in json.loads(path.read_text(encoding="utf-8"))["positions"])
    return sorted(s for s in held if assets.get(s, {}).get("type") == "stock" and assets[s].get("cik"))


def latest_history(root, symbol):
    folder = Path(root) / DECLARATIONS / symbol
    best = None
    for path in sorted(folder.glob("*.json")) if folder.exists() else []:
        data = json.loads(path.read_text(encoding="utf-8"))
        if best is None or data["observed_at"] > best[1]["observed_at"]:
            best = (path, data)
    return best


def _order(records, keys):
    return sorted(records, key=lambda r: tuple(str(r.get(k, "")) for k in keys))


def history_content(cik, entries, declared, skipped):
    return {"cik": int(cik), "since": COLLECT_SINCE, "rules_version": rules.VERSION,
            "rules_sha256": rules_sha256(),
            "filings_examined": _order(entries, ("filed", "accession")),
            "declarations": _order(declared, ("record_date", "pay_date", "accession", "document", "excerpt")),
            "skipped": _order(skipped, ("accession", "document", "reason", "excerpt"))}


def latest_receipt(root):
    folder = Path(root) / RECEIPTS
    paths = sorted(folder.glob("*.json")) if folder.exists() else []
    return json.loads(paths[-1].read_text(encoding="utf-8")) if paths else None


def collect(edgar, assets, observed_at, root=ROOT, symbols=None, today=None, log=None):
    """Update each target stock's history and leave a receipt of this observation."""
    root = Path(root)
    today = today or dt.datetime.fromisoformat(observed_at).date()
    targets = target_stocks(root, assets, today) if symbols is None else symbols
    current, entries_out, errors, written = rules_sha256(), {}, {}, []
    for symbol in targets:
        cik = assets[symbol]["cik"]
        prior = latest_history(root, symbol)
        reuse = prior and prior[1]["cik"] == int(cik) and prior[1]["rules_sha256"] == current \
            and prior[1]["since"] == COLLECT_SINCE
        base = prior[1] if reuse else {"filings_examined": [], "declarations": [], "skipped": []}
        known = {e["accession"] for e in base["filings_examined"]}
        try:
            scanned = scan_company(edgar, cik, COLLECT_SINCE, known, log)
        except Exception as error:
            errors[symbol] = str(error)[:160]
            continue
        if scanned["errors"]:
            errors[symbol] = "; ".join(scanned["errors"])[:300]
            continue
        content = history_content(cik, base["filings_examined"] + scanned["entries"],
                                  base["declarations"] + scanned["declarations"],
                                  base["skipped"] + scanned["skipped"])
        digest = sha(canonical(content))
        path = root / DECLARATIONS / symbol / f"{digest}.json"
        if not path.exists():
            document = {"schema": "issuer-dividend-declarations-v1", "symbol": symbol, "publisher": PUBLISHER,
                        "source": SOURCE, "observed_at": observed_at, **content, "content_sha256": digest,
                        "engine_input": False}
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            written.append(path.relative_to(root).as_posix())
        filed = [e["filed"] for e in content["filings_examined"]]
        entries_out[symbol] = {"history": path.relative_to(root).as_posix(), "sha256": sha(path.read_bytes()),
                               "cik": int(cik), "filings_examined": len(filed),
                               "declarations": len(content["declarations"]),
                               "last_filed": max(filed) if filed else None}
    receipt = {"schema": "issuer-dividend-declaration-receipt-v1", "publisher": PUBLISHER, "source": SOURCE,
               "observed_at": observed_at, "since": COLLECT_SINCE, "rules_version": rules.VERSION,
               "rules_sha256": current, "symbols": entries_out, "errors": errors, "requests": edgar.requests,
               "engine_input": False}
    previous = latest_receipt(root)
    same_day = previous and previous["observed_at"][:10] == observed_at[:10]
    unchanged = previous and previous.get("symbols") == entries_out and previous.get("errors") == errors
    receipt_path = None
    if (entries_out or errors) and not (same_day and unchanged):
        stamp = dt.datetime.fromisoformat(observed_at).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
        target = root / RECEIPTS / f"{stamp}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(receipt, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        receipt_path = target.relative_to(root).as_posix()
    return {"symbols": len(entries_out), "requested": len(targets), "histories_written": written,
            "receipt": receipt_path, "errors": errors, "requests": edgar.requests}


def registered_rules(root=ROOT):
    path = Path(root) / AMENDMENT
    if not path.exists():
        return {}
    return {r["sha256"]: r for r in json.loads(path.read_text(encoding="utf-8")).get("rules_registry", [])}


def verify(root=ROOT):
    """Offline check: names match content hashes, rules are registered, receipts resolve."""
    root = Path(root)
    registered = registered_rules(root)
    histories = 0
    base = root / DECLARATIONS
    for path in sorted(base.glob("*/*.json")) if base.exists() else []:
        data = json.loads(path.read_text(encoding="utf-8"))
        content = {k: data[k] for k in ("cik", "since", "rules_version", "rules_sha256", "filings_examined",
                                        "declarations", "skipped")}
        digest = sha(canonical(content))
        if path.stem != digest or data["content_sha256"] != digest:
            raise ValueError(f"{path.name}: content does not match its hash")
        if data["symbol"] != path.parent.name or data.get("engine_input") is not False:
            raise ValueError(f"{path.name}: identity or role changed")
        if data["rules_sha256"] not in registered:
            raise ValueError(f"{path.name}: extraction rules not registered")
        histories += 1
    receipts = 0
    folder = root / RECEIPTS
    for path in sorted(folder.glob("*.json")) if folder.exists() else []:
        data = json.loads(path.read_text(encoding="utf-8"))
        for symbol, entry in data["symbols"].items():
            target = root / entry["history"]
            if (not entry["history"].startswith(f"{DECLARATIONS}/{symbol}/") or not target.exists()
                    or sha(target.read_bytes()) != entry["sha256"]):
                raise ValueError(f"{path.name}: {symbol} history missing or changed")
        receipts += 1
    return {"histories": histories, "receipts": receipts}


def latest_snapshot(root=ROOT):
    paths = sorted(glob.glob(str(Path(root) / "data/snapshots/*/*.json")))
    if not paths:
        raise ValueError("no archived market snapshot")
    return paths[-1]


def held_stocks(root=ROOT, assets=None):
    held = set()
    for path in sorted((Path(root) / "data/forecasts").glob("*.json")):
        held.update(p["symbol"] for p in json.loads(path.read_text(encoding="utf-8"))["positions"])
    return sorted(s for s in held if assets and assets.get(s, {}).get("type") == "stock")


def probe(edgar, snapshot_path, symbols, since, start, end, log=None):
    """Pair declarations with the snapshot's Yahoo index over (start, end]; report only."""
    raw = Path(snapshot_path).read_bytes()
    snapshot = json.loads(raw)
    assets = {a["symbol"]: a for a in snapshot["assets"]}
    report = {"schema": "sec-dividend-probe-v1", "rules_version": rules.VERSION, "rules_sha256": rules_sha256(),
              "snapshot": Path(snapshot_path).name, "snapshot_sha256": sha(raw),
              "snapshot_collected_at": snapshot.get("collected_at") or snapshot.get("generated_at"),
              "since": since, "window": [start, end], "symbols": {}, "research_only": True}
    late = (dt.date.fromisoformat(end) + dt.timedelta(days=rules.MAX_RECORD_AFTER_EX_DAYS)).isoformat()
    for symbol in symbols:
        asset = assets.get(symbol)
        if not asset or asset.get("type") != "stock" or not asset.get("cik"):
            report["symbols"][symbol] = {"error": "not a stock with a CIK in the snapshot"}
            continue
        index = asset.get("distribution_index") or {}
        try:
            scanned = scan_company(edgar, asset["cik"], since, log=log)
        except Exception as error:
            report["symbols"][symbol] = {"cik": asset["cik"], "error": str(error)[:200]}
            continue
        pairing = rules.match_events(index.get("records", []), scanned["declarations"], start, end, asset.get("splits"),
                               index.get("coverage_end"))
        indexed = sum(start < r["ex_date"] <= end for r in index.get("records", []))
        report["symbols"][symbol] = {
            "cik": asset["cik"], "indexed_dividends": indexed, "paired": len(pairing["events"]),
            "complete": pairing["complete"], "unmatched": pairing["unmatched"], "conflicts": pairing["conflicts"],
            "unindexed": pairing["unindexed"], "events": pairing["events"],
            "filings_examined": len(scanned["filings_examined"]), "declarations": len(scanned["declarations"]),
            "declaration_samples": [{k: d[k] for k in ("record_date", "pay_date", "amount_per_share", "accession",
                                                         "document", "excerpt")}
                                    for d in scanned["declarations"] if start < d["record_date"] <= late][:12],
            "skipped": scanned["skipped"][:20], "errors": scanned["errors"][:12],
            "skipped_reasons": dict(collections.Counter(k["reason"] for k in scanned["skipped"]))}
    rows = [r for r in report["symbols"].values() if "error" not in r]
    payers = [r for r in rows if r["indexed_dividends"]]
    report["summary"] = {
        "symbols": len(symbols), "scanned": len(rows), "with_indexed_dividends": len(payers),
        "indexed_dividends": sum(r["indexed_dividends"] for r in rows),
        "paired": sum(r["paired"] for r in rows),
        "complete_payers": sum(r["complete"] for r in payers),
        "complete_non_payers": sum(r["complete"] for r in rows if not r["indexed_dividends"]),
        "symbols_with_conflicts": sum(bool(r["conflicts"]) for r in rows),
        "symbols_with_unindexed": sum(bool(r["unindexed"]) for r in rows),
        "payers_without_declaration_text": sum(not r["declarations"] and not r["skipped"] for r in payers),
        "skipped_reasons": dict(sorted(sum((collections.Counter(r["skipped_reasons"]) for r in rows),
                                           collections.Counter()).items())),
        "errors": sorted(s for s, r in report["symbols"].items() if "error" in r),
        "requests": edgar.requests}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("collect", help="update the histories of held stocks and write a receipt")
    sub.add_parser("verify", help="check stored histories and receipts offline")
    run = sub.add_parser("probe", help="measure pairing with the Yahoo index; writes only --output")
    run.add_argument("--snapshot", help="archived market snapshot (default: latest)")
    run.add_argument("--symbols", help="comma-separated stocks (default: stocks held in sealed proposals)")
    run.add_argument("--all-stocks", action="store_true", help="every stock in the snapshot")
    run.add_argument("--since", required=True, help="first filing date read")
    run.add_argument("--start", required=True, help="window start (exclusive ex-date)")
    run.add_argument("--end", required=True, help="window end (inclusive ex-date)")
    run.add_argument("--output", required=True)
    options = parser.parse_args()
    if options.command == "verify":
        print(json.dumps(verify(), indent=1))
        return 0
    edgar = Edgar(os.environ.get("SEC_USER_AGENT", ""),
                  interval=RESEARCH_INTERVAL if options.command == "probe" else REQUEST_INTERVAL)
    if options.command == "collect":
        market = json.loads((ROOT / "dist/data/market.json").read_text(encoding="utf-8"))
        assets = {a["symbol"]: a for a in market["assets"]}
        result = collect(edgar, assets, dt.datetime.now(dt.timezone.utc).isoformat(), ROOT)
        print(json.dumps(result, indent=1))
        return 1 if result["errors"] else 0
    snapshot = options.snapshot or latest_snapshot()
    assets = {a["symbol"]: a for a in json.loads(Path(snapshot).read_text(encoding="utf-8"))["assets"]}
    if options.symbols:
        symbols = [s.strip().upper() for s in options.symbols.split(",") if s.strip()]
    elif options.all_stocks:
        symbols = sorted(s for s, a in assets.items() if a.get("type") == "stock")
    else:
        symbols = held_stocks(ROOT, assets)
    report = probe(edgar, snapshot, symbols, options.since, options.start, options.end,
                   log=lambda line: print(line, flush=True))
    Path(options.output).parent.mkdir(parents=True, exist_ok=True)
    Path(options.output).write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], indent=1))
    for symbol, row in sorted(report["symbols"].items()):
        if "error" in row:
            print(f"{symbol}: error {row['error']}")
        else:
            print(f"{symbol}: indexed {row['indexed_dividends']} paired {row['paired']} complete {row['complete']} "
                  f"filings {row['filings_examined']} declarations {row['declarations']} "
                  f"unmatched {row['unmatched']} conflicts {row['conflicts']} unindexed {row['unindexed']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
