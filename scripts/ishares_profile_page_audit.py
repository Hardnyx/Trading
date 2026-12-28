"""What the iShares product pages the refresh already reads carry besides distributions. Research only.

scripts/issuer_page_distributions.py reads, at most once per UTC day, the product page of 32 iShares funds and
of the iShares gold and silver trusts for their distributions, and keeps only their SHA-256. The same page
components also state the fund's closing price and NAV, each with its date, and the figures the engine's own
readers take from an iShares page: the P/E and expense ratio that scripts/equity_valuation.py reads for five
funds, or the yield to maturity and duration that scripts/bond_profiles.py reads for the bond funds it profiles
(docs/pendientes.md items 17, 3 and 2).

From saved copies of those pages this records, per fund, the page's size and SHA-256, whether the collector
accepts it, its close and NAV, what each engine reader returns for it or why it refuses it, and the close against
the first one the daily market archive published for that session and the one the weekly archive holds now,
with the rules of scripts/vanguard_profile_page_audit.py. The pages are not archived: only their SHA-256 and these
values. Nothing reaches the market or the engine.

  python3 scripts/ishares_profile_page_audit.py <pages-dir> <output.json>
"""
import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import bond_profiles  # noqa: E402
import equity_valuation  # noqa: E402
import issuer_page_distributions as ipd  # noqa: E402
from vanguard_profile_page_audit import SNAPSHOTS, archived, close_class, first_published, number, sha  # noqa: E402

SCHEMA = "ishares-product-page-fields-v1"
CENSUS = "docs/auditorias/censo-elegibles-2026-12-24.json"
CENTS = re.compile(r"(\d+\.\d{2})")
REASONS = (("Fuera del mandato", "outside_mandate"), ("ETF sin retorno esperado", "no_expected_return"))
KEEP = {"valuation": ("priceEarnings", "date", "expenseRatio"),
        "profile": ("yieldToMaturity", "yieldToMaturity_date", "duration", "duration_date", "secYield", "secYield_date",
                    "expenseRatio", "date")}


def components(page):
    parser = bond_profiles._Components()
    parser.feed(page)
    return parser.components


def closing_price(parts):
    """The page's one closing price, as published (to the cent) and with its date."""
    found = set()
    for part in parts:
        points = part.get("dataPoints")
        point = points.get("closingPrice") if isinstance(points, dict) else None
        if isinstance(point, dict):
            if point.get("label") != "Closing Price":
                raise ValueError("closing price relabelled")
            found.add((point.get("formattedValue"), point.get("formattedAsOfDate")))
    if len(found) != 1:
        raise ValueError(f"{len(found)} closing prices")
    text, date = found.pop()
    return {"text": text, "value": number(CENTS, text),
            "date": dt.datetime.strptime(str(date), "%b %d, %Y").date().isoformat()}


def nav(parts):
    """The page's one NAV and its date."""
    found = set()
    for part in parts:
        row = (((part.get("containersByNameMap") or {}).get("fundNav") or {}).get("dataPointsByNameMap") or {}).get("navAmount")
        if isinstance(row, dict):
            found.add((row.get("value"), row.get("asOfDate")))
    if len(found) != 1:
        raise ValueError(f"{len(found)} NAVs")
    value, date = found.pop()
    if not isinstance(value, (int, float)):
        raise ValueError("NAV is not a number")
    return {"value": value, "date": dt.datetime.strptime(str(date), "%Y%m%d").date().isoformat()}


def reader(read, keep):
    """What one engine reader returns for the page, or why it refuses it."""
    try:
        out = read()
    except ValueError as exc:
        return {"accepted": False, "error": str(exc)}
    return {"accepted": True, **{k: out[k] for k in keep if k in out}}


def census(symbols, root=ROOT):
    """Each fund's class, composition and status for the reference request in the census of that day."""
    record = json.loads((Path(root) / CENSUS).read_text(encoding="utf-8"))
    out = {}
    for asset in record["assets"]:
        if asset["symbol"] not in symbols:
            continue
        engine = asset["engine"]["reference"]
        code = next((c for prefix, c in REASONS if (engine["reason"] or "").startswith(prefix)), None)
        if engine["reason"] and code is None:
            raise ValueError(f"{asset['symbol']}: census reason not classified")
        out[asset["symbol"]] = {"class": asset["class"], "holdings_usable": asset["holdings_usable"],
                                "holdings_covered": asset["holdings_covered"]["reference"],
                                "bond_profile_date": asset["bond_profile_date"],
                                "equity_valuation_date": asset["equity_valuation_date"],
                                "status": engine["status"], "reason": code}
    if set(out) != set(symbols):
        raise ValueError("census lacks " + ", ".join(sorted(set(symbols) - set(out))))
    return record["date"], out


def group(row):
    return row["census"]["status"] + (":" + row["census"]["reason"] if row["census"]["reason"] else "")


def fund(directory, symbol, product, root=ROOT, first=None):
    path = Path(directory) / f"{symbol}.html"
    raw = path.read_bytes()
    page = raw.decode("utf-8")
    saved = dt.datetime.fromtimestamp(path.stat().st_mtime, dt.timezone.utc)
    url, observed = ipd.ISHARES + product, saved.isoformat()
    records, _ = ipd.ishares_records(page, symbol, product)
    parts = components(page)
    row = {"symbol": symbol, "product": product, "url": url, "bytes": len(raw), "sha256": sha(raw),
           "saved_at": saved.isoformat(timespec="seconds").replace("+00:00", "Z"),
           "collector_distribution_rows": len(records), "close": closing_price(parts), "nav": nav(parts),
           "valuation": reader(lambda: equity_valuation.parse_valuation(page, symbol, saved.date().isoformat(), observed, url),
                               KEEP["valuation"]),
           "profile": reader(lambda: bond_profiles.parse_profile(page, symbol, saved.date().isoformat(), observed,
                                                                  source_url=url), KEEP["profile"]),
           "engine_reads_valuation": equity_valuation.VALUATION_URLS.get(symbol) == url}
    kinds = [k for k, ok in (("equity", row["valuation"]["accepted"]), ("bond", row["profile"]["accepted"]),
                             ("trust", symbol in ipd.ISHARES_TRUSTS)) if ok]
    if len(kinds) != 1:
        raise ValueError(f"{symbol}: read as {kinds or 'nothing'}")
    row["kind"] = kinds[0]
    session = row["close"]["date"]
    first = dict((first or first_published({symbol}, session, root)).get(symbol) or {})
    weekly = archived(symbol, session, root)
    if not first or weekly is None:
        raise ValueError(f"{symbol}: no Yahoo close for {session}")
    first["class"] = close_class(row["close"]["value"], first["close"])
    weekly["class"] = close_class(row["close"]["value"], weekly["close"])
    row["yahoo_first_published"], row["yahoo_archive"] = first, weekly
    return row


def engine(funds, root=ROOT):
    """For the funds whose P/E the engine reads, the first market that published the page's P/E date."""
    wanted = {f["symbol"]: f for f in funds if f["engine_reads_valuation"]}
    if not all(f["valuation"]["accepted"] for f in wanted.values()):
        raise ValueError("the engine reads a page its reader refuses")
    start = min(f["valuation"]["date"] for f in wanted.values())
    found = {}
    for path in sorted(Path(root, SNAPSHOTS).glob("*/*.json")):
        if path.name[:10] < start or len(found) == len(wanted):
            continue
        assets = {a["symbol"]: a for a in json.loads(path.read_bytes())["assets"]}
        for symbol, row in wanted.items():
            market = (assets.get(symbol) or {}).get("equity_valuation")
            if symbol not in found and market and market["date"] == row["valuation"]["date"]:
                found[symbol] = {"snapshot": path.relative_to(root).as_posix(),
                                 **{k: market[k] for k in KEEP["valuation"] + ("observed_at", "source_url", "source_sha256")}}
    rows = []
    for symbol, row in sorted(wanted.items()):
        if symbol not in found:
            raise ValueError(f"{symbol}: no market published the page's P/E date")
        market = found[symbol]
        rows.append({"symbol": symbol, "market": market, "same_url": market["source_url"] == row["url"],
                     "same_figures": all(market[k] == row["valuation"][k] for k in KEEP["valuation"]),
                     "same_page": market["source_sha256"] == row["sha256"]})
    return rows


def summary(funds, compared=()):
    count = lambda source, label: sum(f[source]["class"] == label for f in funds)
    unused = [f for f in funds if f["valuation"]["accepted"] and not f["engine_reads_valuation"]]
    kinds = {k: sorted(f["symbol"] for f in funds if f["kind"] == k) for k in ("equity", "bond", "trust")}
    return {
        "funds": len(funds), "kinds": {k: len(v) for k, v in kinds.items()}, "bond": kinds["bond"], "trust": kinds["trust"],
        "saved_from": min(f["saved_at"] for f in funds), "saved_to": max(f["saved_at"] for f in funds),
        "close_dates": sorted({f["close"]["date"] for f in funds}), "nav_dates": sorted({f["nav"]["date"] for f in funds}),
        "first_published": {label: count("yahoo_first_published", label) for label in ("equal", "yahoo_half_cent", "differs")},
        "archive": {label: count("yahoo_archive", label) for label in ("equal", "yahoo_half_cent", "differs")},
        "valuation_accepted": sum(f["valuation"]["accepted"] for f in funds),
        "valuation_dates": sorted({f["valuation"]["date"] for f in funds if f["valuation"]["accepted"]}),
        "engine_reads_valuation": sorted(f["symbol"] for f in funds if f["engine_reads_valuation"]),
        "profile_accepted": sorted(f["symbol"] for f in funds if f["profile"]["accepted"]),
        "valuation_unused": {g: sorted(f["symbol"] for f in unused if group(f) == g) for g in sorted({group(f) for f in unused})},
        "valuation_unused_without_composition": sorted(f["symbol"] for f in unused if not f["census"]["holdings_usable"]),
        "engine_markets": sorted({r["market"]["snapshot"] for r in compared}),
        "engine_same_figures": sum(r["same_figures"] and r["same_url"] for r in compared),
        "engine_same_page": sum(r["same_page"] for r in compared),
    }


LIMITS = [
    "One read per fund on one day: the page states only its last close, and the refresh keeps none.",
    "The pages were saved after the 24-dic early close and still stated the 23-dic close.",
    "The issuer's P/E leaves out companies with losses; single-country funds have no country-risk cap.",
    "A municipal fund's yield is not comparable with a taxed bond's without the investor's taxation.",
    "The saved_at times are the copies' file times; the pages are not archived.",
    "Each fund's census status is the engine's for the reference request on the 24-dic sealed market.",
]


def audit(directory, root=ROOT):
    funds_list = sorted({**ipd.ISHARES_FUNDS, **ipd.ISHARES_TRUSTS}.items())
    sessions = {}
    for symbol, _ in funds_list:
        page = (Path(directory) / f"{symbol}.html").read_text(encoding="utf-8")
        sessions.setdefault(closing_price(components(page))["date"], set()).add(symbol)
    first = {session: first_published(symbols, session, root) for session, symbols in sessions.items()}
    day, statuses = census({symbol for symbol, _ in funds_list}, root)
    funds = []
    for symbol, product in funds_list:
        session = next(s for s, symbols in sessions.items() if symbol in symbols)
        funds.append({**fund(directory, symbol, product, root, first[session]), "census": statuses[symbol]})
    compared = engine(funds, root)
    return {"schema": SCHEMA, "collector": "scripts/issuer_page_distributions.py", "url_prefix": ipd.ISHARES,
            "census": {"path": CENSUS, "date": day}, "summary": summary(funds, compared), "funds": funds,
            "engine": compared, "limits": LIMITS}


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        raise SystemExit("usage: ishares_profile_page_audit.py <pages-dir> <output.json>")
    record = audit(args[0])
    Path(args[1]).write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(record["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
