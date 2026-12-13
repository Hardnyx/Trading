"""Audit-only dividend declarations from issuers' SEC EDGAR filings (v3 cash flows).

Stocks have no issuer distribution table like the ETF workbooks. Companies
announce each dividend in a filed current report (8-K) or in the press release
attached to it, stating the amount per share, the record date and the payment
date. This module reads those filings through EDGAR's documented endpoints
with the identified contact in SEC_USER_AGENT (it refuses to run without one)
and extracts declarations sentence by sentence. Ex-dates are not taken from
the filings: `match_events` pairs each declaration with an ex-date of the
stamped Yahoo index, and any event left unpaired, paired twice or paired with
conflicting declarations blocks the symbol.

`probe` measures that pairing on past dividends and writes a report outside
the repository; nothing is attached to market.json, so the engine's inputs do
not change.
"""
import argparse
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

ROOT = Path(__file__).resolve().parents[1]
PARSER_VERSION = "sec-dividend-declaration-v1"
SUBMISSIONS = "https://data.sec.gov/submissions/"
ARCHIVES = "https://www.sec.gov/Archives/edgar/data/"
# Dividend declarations appear under results (2.02), Regulation FD (7.01) or
# other events (8.01); reports with none of these items are not read.
ITEMS = {"2.02", "7.01", "8.01"}
FORMS = {"8-K", "8-K/A"}
MAX_BYTES = 12_000_000
MAX_PAGES = 12
REQUEST_INTERVAL = 0.15  # seconds between requests, below EDGAR's 10 per second
MAX_RECORD_TO_PAY_DAYS = 120
MAX_RECORD_AFTER_EX_DAYS = 4
AMOUNT_TOLERANCE = 0.0005

MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7,
          "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12}
DATE = re.compile(
    r"\b(?:(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,?\s+)?"
    r"(?P<month>Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?"
    r"|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?\s+"
    r"(?P<day>\d{1,2})(?:st|nd|rd|th)?\b(?:,?\s+(?P<year>20\d\d)\b)?"
    r"|\b(?P<nm>\d{1,2})/(?P<nd>\d{1,2})/(?P<ny>20\d\d|\d\d)\b")
PAY_CUE = re.compile(r"\b(payable|paid|pay|payment date|payment|distributed)\b", re.I)
RECORD_CUE = re.compile(r"\b(of record|record date|record holders|holders of record|record as of|record on)\b", re.I)
AMOUNT = re.compile(r"\$\s?(?P<dollars>\d{1,4}(?:\.\d+)?)|\b(?P<cents>\d{1,3}(?:\.\d+)?)\s*cents\b", re.I)
PER_SHARE = re.compile(r"^\s*(?:per|a|for each)\s+(?:(?:outstanding|common|ordinary|class\s+[a-c]|"
                       r"shares?\s+of)\s+)*(?:share|stock)\b", re.I)
ANNUAL = re.compile(r"^[^.;]{0,40}\b(annuali[sz]ed|annual rate|annually|per year|a year)\b", re.I)
OTHER_CLASS = re.compile(r"\b(preferred|depositary|series\s+[a-z]{1,2}\b|notes?\b|debentures?)", re.I)
DIVIDEND = re.compile(r"\bdividends?\b", re.I)
SENTENCE_END = re.compile(r"[.;]\s+(?=[A-Z(\"'])")
# Words after which a period does not end a sentence ("U.S. Bancorp", "Feb. 13").
ABBREVIATIONS = {"inc", "corp", "co", "no", "nos", "ltd", "jan", "feb", "mar", "apr", "jun", "jul", "aug",
                 "sep", "sept", "oct", "nov", "dec", "st", "mr", "ms", "dr", "vs", "u.s", "s", "u", "n.a", "l.p"}
BLOCK_TAGS = {"p", "div", "br", "tr", "li", "table", "h1", "h2", "h3", "h4", "h5", "h6",
              "title", "section", "article", "ul", "ol", "dl", "dt", "dd", "hr", "body"}
CELL_TAGS = {"td", "th"}
HIDDEN_TAGS = {"script", "style", "ix:header"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in HIDDEN_TAGS:
            self.hidden += 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")
        elif tag in CELL_TAGS:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in HIDDEN_TAGS:
            self.hidden = max(0, self.hidden - 1)
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")
        elif tag in CELL_TAGS:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(re.sub(r"\s+", " ", data.replace("\xa0", " ")))


def paragraphs(raw):
    """Plain-text paragraphs of an HTML or text document."""
    text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
    if re.search(r"<(html|body|p|div|table|font|span)\b", text[:20000], re.I):
        parser = _Text()
        parser.feed(text)
        parser.close()
        blocks = "".join(parser.parts).split("\n")
    else:
        blocks = re.split(r"\n\s*\n", text.replace("\r", ""))
    output = []
    for block in blocks:
        block = re.sub(r"\s+", " ", block.replace("\xa0", " ")).strip()
        if block:
            output.append(block)
    return output


def sentences(paragraph):
    output, begin = [], 0
    for match in SENTENCE_END.finditer(paragraph):
        word = re.search(r"([A-Za-z.]+)$", paragraph[begin:match.start()])
        if match.group(0)[0] == "." and word and word.group(1).lower().strip(".") in ABBREVIATIONS:
            continue
        output.append(paragraph[begin:match.start() + 1].strip())
        begin = match.end()
    output.append(paragraph[begin:].strip())
    return [s for s in output if s]


def _two_digit_year(value):
    year = int(value)
    return year + 2000 if year < 100 else year


def dates_in(sentence):
    """(start, end, month, day, year or None) for each date written in the sentence."""
    found = []
    for match in DATE.finditer(sentence):
        if match.group("month"):
            month = MONTHS[match.group("month")[:4].lower().rstrip("t")] if match.group("month")[:4].lower() == "sept" \
                else MONTHS[match.group("month")[:3].lower()]
            day = int(match.group("day"))
            year = int(match.group("year")) if match.group("year") else None
        else:
            month, day, year = int(match.group("nm")), int(match.group("nd")), _two_digit_year(match.group("ny"))
        if 1 <= month <= 12 and 1 <= day <= 31:
            found.append((match.start(), match.end(), month, day, year))
    return found


def _role(sentence, start, previous_end):
    """'pay' or 'record' from the closest cue before the date, after the previous date."""
    window = sentence[previous_end:start]
    best = None
    for role, cue in (("pay", PAY_CUE), ("record", RECORD_CUE)):
        for match in cue.finditer(window):
            distance = len(window) - match.end()
            if distance <= 90 and (best is None or distance < best[1]):
                best = (role, distance)
    return best[0] if best else None


def _resolve(month, day, year, anchor_year, filed):
    candidates = [year] if year else [anchor_year, anchor_year + 1] if anchor_year else [filed.year, filed.year + 1]
    for value in candidates:
        try:
            value_date = dt.date(value, month, day)
        except ValueError:
            continue
        if year or value_date >= filed - dt.timedelta(days=90):
            return value_date
    return None


def _amounts(sentence):
    """Per-share amounts in a sentence, excluding annualized rates."""
    output = []
    for match in AMOUNT.finditer(sentence):
        tail = sentence[match.end():]
        if not PER_SHARE.match(tail) or ANNUAL.match(tail):
            continue
        value = float(match.group("dollars")) if match.group("dollars") else float(match.group("cents")) / 100
        output.append(round(value, 6))
    return output


def declarations(text, filed):
    """Dividend declarations (amount, record date, pay date) stated in a document.

    A sentence counts when it names exactly one payment date and one record
    date; the amount per share comes from that sentence or, when it has none,
    from the closest earlier sentence of the same paragraph that mentions a
    dividend. Sentences about preferred or depositary shares or debt are left
    out, and so is any sentence whose amount is ambiguous.
    """
    if isinstance(filed, str):
        filed = dt.date.fromisoformat(filed)
    found, skipped = [], []
    for paragraph in paragraphs(text) if not isinstance(text, list) else text:
        parts = sentences(paragraph)
        for index, sentence in enumerate(parts):
            if not (PAY_CUE.search(sentence) and RECORD_CUE.search(sentence)):
                continue
            roles = {"pay": [], "record": []}
            previous_end, previous_role = 0, None
            for start, end, month, day, year in dates_in(sentence):
                role = _role(sentence, start, previous_end)
                # "payable on May 1 and August 1": a date joined to the previous
                # one by a bare connector shares its role.
                if role is None and previous_role and re.fullmatch(r"[\s,;]*(and|or|&)?[\s,;]*",
                                                                   sentence[previous_end:start], re.I):
                    role = previous_role
                if role:
                    roles[role].append((month, day, year))
                previous_end, previous_role = end, role
            if not roles["pay"] or not roles["record"]:
                continue
            excerpt = sentence[:600]
            if len(roles["pay"]) != 1 or len(roles["record"]) != 1:
                skipped.append({"reason": "several_dates", "excerpt": excerpt})
                continue
            source = sentence
            amounts = _amounts(sentence)
            if not amounts:
                for earlier in reversed(parts[max(0, index - 2):index]):
                    if DIVIDEND.search(earlier) and _amounts(earlier):
                        source, amounts = earlier, _amounts(earlier)
                        break
            if not (DIVIDEND.search(sentence) or DIVIDEND.search(source)):
                continue
            if OTHER_CLASS.search(sentence) or OTHER_CLASS.search(source):
                skipped.append({"reason": "other_security", "excerpt": excerpt})
                continue
            if len(set(amounts)) != 1:
                skipped.append({"reason": "no_amount" if not amounts else "several_amounts", "excerpt": excerpt})
                continue
            (pm, pd, py), (rm, rd, ry) = roles["pay"][0], roles["record"][0]
            record = _resolve(rm, rd, ry, py, filed)
            pay = _resolve(pm, pd, py, record.year if record else ry, filed) if record else None
            if record and pay and pay < record and not py:
                pay = _resolve(pm, pd, record.year + 1, None, filed)
            if not record or not pay or not (record <= pay <= record + dt.timedelta(days=MAX_RECORD_TO_PAY_DAYS)):
                skipped.append({"reason": "implausible_dates", "excerpt": excerpt})
                continue
            found.append({"amount_per_share": amounts[0], "record_date": record.isoformat(),
                          "pay_date": pay.isoformat(), "excerpt": excerpt if source is sentence
                          else (source[:300] + " … " + sentence[:300])})
    return found, skipped


def split_factor(splits, ex_date):
    """Product of split ratios after an ex-date (Yahoo restates earlier amounts by it)."""
    factor = 1.0
    for split in splits or []:
        if split["date"] > ex_date:
            factor *= float(split["ratio"])
    return factor


def _candidates(row, declared, splits):
    """Declarations agreeing with one indexed dividend, grouped by what they state."""
    ex_day = dt.date.fromisoformat(row["ex_date"])
    restated = row["amount_per_share"] * split_factor(splits, row["ex_date"])
    candidates = {}
    for position, item in enumerate(declared):
        record = dt.date.fromisoformat(item["record_date"])
        if (0 <= (record - ex_day).days <= MAX_RECORD_AFTER_EX_DAYS
                and abs(item["amount_per_share"] - restated) <= AMOUNT_TOLERANCE):
            key = (item["record_date"], item["pay_date"], item["amount_per_share"])
            candidates.setdefault(key, []).append(position)
    return candidates


def match_events(index_records, declared, start, end, splits=None, coverage_end=None):
    """Pair each indexed ex-date in (start, end] with declarations.

    A declaration pairs with an indexed dividend when the split-restated amount
    agrees within half a tenth of a cent and its record date is the ex-date or
    at most four days later (T+1 settlement makes them equal on business days).
    A declaration that pairs with no indexed dividend at all, and whose record
    date could put its ex-date in the window while the index already covered
    that record date, is reported as unindexed: the index would miss a cash flow.
    """
    events, unmatched, conflicts, used = [], [], [], set()
    for row in index_records:
        candidates = _candidates(row, declared, splits)
        for positions in candidates.values():
            used.update(positions)
        if not (start < row["ex_date"] <= end):
            continue
        if len(candidates) == 1:
            (record_date, pay_date, amount), positions = next(iter(candidates.items()))
            events.append({"ex_date": row["ex_date"], "record_date": record_date, "pay_date": pay_date,
                           "amount_per_share": amount, "index_amount_per_share": row["amount_per_share"],
                           "declarations": len(positions)})
        elif not candidates:
            unmatched.append({"ex_date": row["ex_date"], "amount_per_share": row["amount_per_share"]})
        else:
            conflicts.append({"ex_date": row["ex_date"], "amount_per_share": row["amount_per_share"],
                              "declared": sorted(list(k) for k in candidates)})
    late_end = (dt.date.fromisoformat(end) + dt.timedelta(days=MAX_RECORD_AFTER_EX_DAYS)).isoformat()
    if coverage_end:
        late_end = min(late_end, coverage_end)
    unindexed = sorted({(d["record_date"], d["pay_date"], d["amount_per_share"])
                        for i, d in enumerate(declared)
                        if i not in used and start < d["record_date"] <= late_end})
    return {"events": events, "unmatched": unmatched, "conflicts": conflicts,
            "unindexed": [list(item) for item in unindexed],
            "complete": not unmatched and not conflicts and not unindexed}


class Edgar:
    """EDGAR client: identified contact, at most one request per interval, gzip."""

    def __init__(self, agent, interval=REQUEST_INTERVAL, opener=urllib.request.urlopen, clock=time.monotonic,
                 sleep=time.sleep):
        if not agent or not agent.strip():
            raise ValueError("SEC_USER_AGENT is required: EDGAR asks automated clients to identify a contact")
        self.agent, self.interval, self.opener, self.clock, self.sleep = agent.strip(), interval, opener, clock, sleep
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
                    raw = response.read(MAX_BYTES + 1)
                    if len(raw) > MAX_BYTES:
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


def scan_company(edgar, cik, since, log=None):
    """Declarations in the relevant 8-K reports of one issuer since a date."""
    records, skipped, errors, examined = [], [], [], []
    for filing in company_filings(edgar, cik, since):
        if not filing["relevant"]:
            continue
        examined.append(filing["accession"])
        try:
            documents = filing_documents(edgar, cik, filing["accession"])
        except Exception as error:  # one unreadable filing must not hide the others
            errors.append(f"{filing['accession']}: index {str(error)[:120]}")
            continue
        for url, kind, name in documents:
            try:
                raw = edgar.get(url)
            except Exception as error:
                errors.append(f"{filing['accession']}/{name}: {str(error)[:120]}")
                continue
            found, missed = declarations(raw, filing["filed"])
            for item in found:
                item.update({"accession": filing["accession"], "document": name, "document_type": kind,
                             "filed": filing["filed"], "accepted_at": filing["accepted_at"],
                             "document_sha256": hashlib.sha256(raw).hexdigest()})
                records.append(item)
            for item in missed:
                item.update({"accession": filing["accession"], "document": name})
                skipped.append(item)
        if log:
            log(f"{cik} {filing['accession']} {filing['filed']} {len(records)}")
    return {"declarations": records, "skipped": skipped, "errors": errors, "filings_examined": examined}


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
    snapshot = json.loads(Path(snapshot_path).read_text(encoding="utf-8"))
    assets = {a["symbol"]: a for a in snapshot["assets"]}
    report = {"schema": "sec-dividend-probe-v1", "parser_version": PARSER_VERSION,
              "snapshot": Path(snapshot_path).name, "snapshot_collected_at": snapshot.get("collected_at"),
              "since": since, "window": [start, end], "symbols": {}, "research_only": True}
    for symbol in symbols:
        asset = assets.get(symbol)
        if not asset or asset.get("type") != "stock" or not asset.get("cik"):
            report["symbols"][symbol] = {"error": "not a stock with a CIK in the snapshot"}
            continue
        index = asset.get("distribution_index") or {}
        try:
            scanned = scan_company(edgar, asset["cik"], since, log)
        except Exception as error:
            report["symbols"][symbol] = {"cik": asset["cik"], "error": str(error)[:200]}
            continue
        pairing = match_events(index.get("records", []), scanned["declarations"], start, end, asset.get("splits"),
                               index.get("coverage_end"))
        indexed = sum(start < r["ex_date"] <= end for r in index.get("records", []))
        report["symbols"][symbol] = {
            "cik": asset["cik"], "indexed_dividends": indexed, "paired": len(pairing["events"]),
            "complete": pairing["complete"], "unmatched": pairing["unmatched"], "conflicts": pairing["conflicts"],
            "unindexed": pairing["unindexed"], "events": pairing["events"],
            "filings_examined": len(scanned["filings_examined"]), "declarations": len(scanned["declarations"]),
            "declaration_samples": [{k: d[k] for k in ("record_date", "pay_date", "amount_per_share", "accession",
                                                         "document", "excerpt")}
                                    for d in scanned["declarations"][:6]],
            "skipped": scanned["skipped"][:12], "errors": scanned["errors"][:12]}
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
        "errors": sorted(s for s, r in report["symbols"].items() if "error" in r),
        "requests": edgar.requests}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("probe", help="measure pairing with the Yahoo index; writes only --output")
    run.add_argument("--snapshot", help="archived market snapshot (default: latest)")
    run.add_argument("--symbols", help="comma-separated stocks (default: stocks held in sealed proposals)")
    run.add_argument("--all-stocks", action="store_true", help="every stock in the snapshot")
    run.add_argument("--since", required=True, help="first filing date read")
    run.add_argument("--start", required=True, help="window start (exclusive ex-date)")
    run.add_argument("--end", required=True, help="window end (inclusive ex-date)")
    run.add_argument("--output", required=True)
    options = parser.parse_args()
    edgar = Edgar(os.environ.get("SEC_USER_AGENT", ""))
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
