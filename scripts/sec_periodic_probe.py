"""Research probe: do issuers state dividend record and payment dates in their
10-Q and 10-K reports, as sentences or as inline XBRL facts?

The registered v3 route reads 8-K reports only (see the amendment of
13-dec-2026). This probe measures, for the same stocks and window, how many
indexed dividends a second issuer route could pair:

- text: the registered extraction rules applied to the primary 10-Q or 10-K
  document;
- xbrl: inline XBRL facts us-gaap:DividendsPayableDateOfRecordDayMonthAndYear
  and DividendsPayableDateToBePaidDayMonthAndYear with an amount per share in
  the same context.

It writes only its report. Nothing is collected for stage 2, nothing enters
the engine and no rule is registered: a route found here would need a new
dated amendment with its own observation rule, because periodic reports are
filed weeks after the dividends they describe.

    SEC_USER_AGENT="Name contact@domain" python scripts/sec_periodic_probe.py \\
        --snapshot data/snapshots/2026-12/2026-12-13T070441530417Z.json \\
        --since 2025-09-01 --start 2025-11-30 --end 2026-12-07 --output out/sec-periodic-probe.json
"""
import argparse
import collections
import datetime as dt
import json
import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

try:
    from . import sec_dividend_declarations as sec
    from . import sec_dividend_rules as rules
except ImportError:  # run as a script
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import sec_dividend_declarations as sec
    import sec_dividend_rules as rules

PERIODIC = {"10-Q", "10-K", "10-Q/A", "10-K/A"}
MAX_REPORT_BYTES = 80_000_000
DATE_FACTS = {"dividendspayabledatetobepaiddaymonthandyear": "pay",
              "dividendspayabledateofrecorddaymonthandyear": "record",
              "dividendspayabledatedeclareddaymonthandyear": "declared"}
AMOUNT_FACTS = {"dividendspayableamountpershare", "commonstockdividendspersharedeclared",
                "commonstockdividendspersharecashpaid"}


def periodic_filings(edgar, cik, since):
    """10-Q and 10-K reports filed on or after `since`, oldest first."""
    body = json.loads(edgar.get(f"{sec.SUBMISSIONS}CIK{int(cik):010d}.json"))
    pages = [body["filings"]["recent"]]
    for extra in body["filings"].get("files", [])[:sec.MAX_PAGES]:
        if extra.get("filingTo", "9999") >= since:
            pages.append(json.loads(edgar.get(sec.SUBMISSIONS + extra["name"])))
    output = {}
    for page in pages:
        for i, form in enumerate(page.get("form", [])):
            if form in PERIODIC and page["filingDate"][i] >= since:
                accession = page["accessionNumber"][i]
                output[accession] = {"accession": accession, "form": form, "filed": page["filingDate"][i],
                                     "primary": page["primaryDocument"][i]}
    return sorted(output.values(), key=lambda f: (f["filed"], f["accession"]))


class _Facts(HTMLParser):
    """Inline XBRL dividend date and amount facts, and the contexts they name."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.facts, self.contexts = [], {}
        self.open = None        # [kind, name, context, attrs, text parts, depth]
        self.context = None     # [id, members, period parts]
        self.field = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.open is not None:
            self.open[5] += 1
            return
        if tag in ("ix:nonnumeric", "ix:nonfraction"):
            name = (attrs.get("name") or "").split(":")[-1].lower()
            if name in DATE_FACTS or name in AMOUNT_FACTS:
                self.open = [tag, name, attrs.get("contextref"), attrs, [], 0]
        elif tag == "xbrli:context":
            self.context = [attrs.get("id"), [], []]
        elif self.context is not None and tag in ("xbrldi:explicitmember", "xbrldi:typedmember"):
            self.field = ("member", attrs.get("dimension"))
        elif self.context is not None and tag in ("xbrli:instant", "xbrli:startdate", "xbrli:enddate"):
            self.field = ("period", tag)

    def handle_endtag(self, tag):
        if self.open is not None:
            if self.open[5]:
                self.open[5] -= 1
                return
            kind, name, context, attrs, parts, _ = self.open
            self.facts.append({"kind": kind, "name": name, "context": context, "format": attrs.get("format"),
                               "scale": attrs.get("scale"), "sign": attrs.get("sign"),
                               "text": re.sub(r"\s+", " ", "".join(parts)).strip()})
            self.open = None
        elif tag == "xbrli:context" and self.context is not None:
            identifier, members, period = self.context
            self.contexts[identifier] = {"members": sorted(members), "period": period}
            self.context = None
        elif tag in ("xbrldi:explicitmember", "xbrldi:typedmember", "xbrli:instant", "xbrli:startdate",
                     "xbrli:enddate"):
            self.field = None

    def handle_data(self, data):
        if self.open is not None:
            self.open[4].append(data)
        elif self.context is not None and self.field:
            value = data.strip()
            if value:
                if self.field[0] == "member":
                    self.context[1].append(f"{self.field[1]}={value}")
                else:
                    self.context[2].append(value)


def _fact_date(text, filed):
    """ISO date of an inline date fact ("November 13, 2026", "11/13/2026" or "2026-11-13")."""
    iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text)
    if iso:
        return dt.date(*map(int, iso.groups()))
    found = rules.dates_in(text)
    if len(found) != 1 or found[0][4] is None:
        return None
    _, _, month, day, year = found[0]
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


def _fact_amount(fact):
    text = fact["text"].replace(",", "").replace("$", "").strip()
    if not re.fullmatch(r"\d+(?:\.\d+)?", text):
        return None
    value = float(text) * 10 ** int(fact["scale"] or 0)
    return round(-value if fact["sign"] == "-" else value, 6)


def xbrl_declarations(raw, filed):
    """(record, pay, amount) triples stated by facts that share one context."""
    parser = _Facts()
    parser.feed(raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw)
    parser.close()
    if isinstance(filed, str):
        filed = dt.date.fromisoformat(filed)
    grouped = collections.defaultdict(lambda: {"pay": set(), "record": set(), "declared": set(), "amount": set()})
    for fact in parser.facts:
        if fact["name"] in DATE_FACTS:
            value = _fact_date(fact["text"], filed)
            if value:
                grouped[fact["context"]][DATE_FACTS[fact["name"]]].add(value.isoformat())
        else:
            value = _fact_amount(fact)
            if value is not None:
                grouped[fact["context"]]["amount"].add(value)
    found, partial = [], 0
    for context, values in grouped.items():
        if not (values["pay"] or values["record"]):
            continue
        if len(values["pay"]) == 1 and len(values["record"]) == 1 and len(values["amount"]) == 1:
            pay, record = next(iter(values["pay"])), next(iter(values["record"]))
            if record <= pay:
                found.append({"record_date": record, "pay_date": pay, "amount_per_share": next(iter(values["amount"])),
                              "context": context, "members": parser.contexts.get(context, {}).get("members", [])})
                continue
        partial += 1
    return found, {"date_facts": sum(f["name"] in DATE_FACTS for f in parser.facts),
                   "amount_facts": sum(f["name"] in AMOUNT_FACTS for f in parser.facts), "partial_contexts": partial}


def _pair(asset, declared, start, end):
    index = asset.get("distribution_index") or {}
    return rules.match_events(index.get("records", []), declared, start, end, asset.get("splits"),
                              index.get("coverage_end"))


def probe(edgar, snapshot_path, symbols, since, start, end, log=None):
    """One EDGAR client paces every request; its size limit must admit full reports."""
    raw = Path(snapshot_path).read_bytes()
    assets = {a["symbol"]: a for a in json.loads(raw)["assets"]}
    report = {"schema": "sec-periodic-dividend-probe-v1", "rules_version": rules.VERSION,
              "rules_sha256": sec.rules_sha256(), "snapshot": Path(snapshot_path).name,
              "snapshot_sha256": sec.sha(raw), "since": since, "window": [start, end], "symbols": {},
              "research_only": True}
    for symbol in symbols:
        asset = assets.get(symbol)
        if not asset or asset.get("type") != "stock" or not asset.get("cik"):
            report["symbols"][symbol] = {"error": "not a stock with a CIK in the snapshot"}
            continue
        cik = asset["cik"]
        row = {"cik": cik, "reports": [], "errors": []}
        try:
            eight_k = sec.scan_company(edgar, cik, since, log=log)["declarations"]
            filings = periodic_filings(edgar, cik, since)
        except Exception as error:
            report["symbols"][symbol] = {"cik": cik, "error": str(error)[:200]}
            continue
        text_found, xbrl_found = [], []
        for filing in filings:
            url = f"{sec.ARCHIVES}{int(cik)}/{filing['accession'].replace('-', '')}/{filing['primary']}"
            try:
                document = edgar.get(url)
            except Exception as error:
                row["errors"].append({"accession": filing["accession"], "error": str(error)[:160]})
                continue
            in_text, _ = rules.declarations(document, filing["filed"])
            in_xbrl, counts = xbrl_declarations(document, filing["filed"])
            for item in in_text:
                item.update(accession=filing["accession"], form=filing["form"])
            for item in in_xbrl:
                item.update(accession=filing["accession"], form=filing["form"])
            text_found += in_text
            xbrl_found += in_xbrl
            row["reports"].append({"accession": filing["accession"], "form": filing["form"], "filed": filing["filed"],
                                   "bytes": len(document), "text_declarations": len(in_text),
                                   "xbrl_declarations": len(in_xbrl), **counts})
            if log:
                log(f"{symbol} {filing['form']} {filing['filed']}: text {len(in_text)} xbrl {len(in_xbrl)} {counts}")
        routes = {"8k": eight_k, "text": text_found, "xbrl": xbrl_found, "8k+text": eight_k + text_found,
                  "8k+xbrl": eight_k + xbrl_found, "all": eight_k + text_found + xbrl_found}
        pairing = {name: _pair(asset, declared, start, end) for name, declared in routes.items()}
        row["indexed_dividends"] = sum(start < r["ex_date"] <= end
                                       for r in (asset.get("distribution_index") or {}).get("records", []))
        row["routes"] = {name: {"declarations": len(routes[name]), "paired": len(result["events"]),
                                "complete": result["complete"], "unmatched": len(result["unmatched"]),
                                "conflicts": len(result["conflicts"]), "unindexed": result["unindexed"]}
                         for name, result in pairing.items()}
        row["xbrl_samples"] = [{k: d[k] for k in ("record_date", "pay_date", "amount_per_share", "accession", "form",
                                                  "members")} for d in xbrl_found[:8]]
        row["text_samples"] = [{k: d[k] for k in ("record_date", "pay_date", "amount_per_share", "accession", "form",
                                                  "excerpt")} for d in text_found[:8]]
        report["symbols"][symbol] = row
    rows = [r for r in report["symbols"].values() if "error" not in r]
    payers = [r for r in rows if r["indexed_dividends"]]
    report["summary"] = {
        "symbols": len(symbols), "scanned": len(rows), "with_indexed_dividends": len(payers),
        "indexed_dividends": sum(r["indexed_dividends"] for r in rows),
        "routes": {name: {"paired": sum(r["routes"][name]["paired"] for r in rows),
                          "complete_payers": sum(r["routes"][name]["complete"] for r in payers),
                          "payers_with_unindexed": sum(bool(r["routes"][name]["unindexed"]) for r in payers),
                          "payers_with_conflicts": sum(bool(r["routes"][name]["conflicts"]) for r in payers)}
                   for name in ("8k", "text", "xbrl", "8k+text", "8k+xbrl", "all")},
        "reports_read": sum(len(r["reports"]) for r in rows),
        "report_errors": sum(len(r["errors"]) for r in rows),
        "errors": sorted(s for s, r in report["symbols"].items() if "error" in r),
        "requests": edgar.requests}
    return report


def shard(symbols, spec):
    """The K-th of N interleaved parts of the sorted symbols ("K/N"); the parts cover each symbol once."""
    match = re.fullmatch(r"(\d+)/(\d+)", spec or "")
    if not match or not 1 <= int(match.group(1)) <= int(match.group(2)):
        raise ValueError("a shard is K/N with 1 <= K <= N")
    k, n = int(match.group(1)), int(match.group(2))
    return sorted(symbols)[k - 1::n]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--symbols", help="comma-separated stocks")
    parser.add_argument("--since", required=True)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--shard", help="K/N: only the K-th of N interleaved parts, so each job fits its time limit")
    options = parser.parse_args()
    edgar = sec.Edgar(os.environ.get("SEC_USER_AGENT", ""), interval=sec.RESEARCH_INTERVAL,
                      max_bytes=MAX_REPORT_BYTES)
    assets = {a["symbol"]: a for a in json.loads(Path(options.snapshot).read_text(encoding="utf-8"))["assets"]}
    if options.symbols:
        symbols = [s.strip().upper() for s in options.symbols.split(",") if s.strip()]
    else:
        # Stocks without an indexed dividend in the window have nothing to pair.
        symbols = sorted(s for s, a in assets.items() if a.get("type") == "stock" and any(
            options.start < r["ex_date"] <= options.end for r in (a.get("distribution_index") or {}).get("records", [])))
    if options.shard:
        symbols = shard(symbols, options.shard)
    report = probe(edgar, options.snapshot, symbols, options.since, options.start, options.end,
                   log=lambda line: print(line, flush=True))
    report["shard"] = options.shard
    Path(options.output).parent.mkdir(parents=True, exist_ok=True)
    Path(options.output).write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], indent=1))
    for symbol, row in sorted(report["symbols"].items()):
        if "error" in row:
            print(f"{symbol}: error {row['error']}")
        else:
            routes = " ".join(f"{k}={v['paired']}/{'C' if v['complete'] else '-'}" for k, v in row["routes"].items())
            print(f"{symbol}: indexed {row['indexed_dividends']} reports {len(row['reports'])} {routes}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
