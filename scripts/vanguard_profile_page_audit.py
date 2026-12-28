"""What the Vanguard profile pages the refresh already reads carry besides distributions. Research only.

scripts/issuer_page_distributions.py reads, at most once per UTC day, the public profile page of each of the
23 Vanguard funds of the universe (VANGUARD + ticker) for its distributions and keeps only their SHA-256. The
same data-vgn-funds-profile attribute also states the fund's last market close and NAV, each with its date, a
month of NAVs, and, at month end, the yield to maturity, duration and maturity of a bond fund or the P/E of an
equity fund (docs/pendientes.md items 17, 3 and 18).

From saved copies of those pages this records, per fund, the page's size and SHA-256, whether the collector
accepts it, those fields as published and parsed, and three comparisons: the close with the first one the
daily market archive published for that session (data/snapshots, the close the v3 account uses) and with the
one the weekly archive holds now (data/history/prices); the bond figures with the full precision of the
advisors' product file (docs/auditorias/perfiles-vanguard-2026-12-28.json); and each P/E with the one the
market carries, which is VTI's, read by scripts/equity_valuation.py from the advisors' page. The pages are not
archived: only their SHA-256 and these values. Nothing reaches the market or the engine.

  python3 scripts/vanguard_profile_page_audit.py <pages-dir> <output.json>
"""
import datetime as dt
import gzip
import hashlib
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import issuer_page_distributions as ipd  # noqa: E402

SCHEMA = "vanguard-profile-page-fields-v1"
ADVISORS = "docs/auditorias/perfiles-vanguard-2026-12-28.json"
SNAPSHOTS = "data/snapshots"
PRICES = "data/history/prices"
ATTRIBUTE = re.compile(r"data-vgn-funds-profile='([^']*)'")
MONEY = re.compile(r"\$(\d+(?:\.\d+)?)")
PERCENT = re.compile(r"(-?\d+(?:\.\d+)?)%?")
YEARS = re.compile(r"(\d+(?:\.\d+)?) years")
RATIO = re.compile(r"(\d+(?:\.\d+)?)x")
# The page's one-decimal figures against the advisors' file: (page field, its date, advisors field, scale).
BOND_FIGURES = (("yieldToMaturity", "yieldToMaturityDate", "yield_to_maturity", 100),
                ("averageDuration", "averageDurationDate", "duration", 1),
                ("averageMaturity", "averageMaturityDate", "average_effective_maturity", 1))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def day(text):
    """A page date, MM/DD/YYYY, as ISO."""
    return dt.datetime.strptime(str(text).strip(), "%m/%d/%Y").date().isoformat()


def number(pattern, text):
    found = pattern.fullmatch(str(text).strip().replace(",", ""))
    if not found:
        raise ValueError(f"unreadable figure: {text!r}")
    return float(found[1])


def profile(page, symbol, cusip):
    """The page's fund data, with the identity check of the collector's vanguard_records."""
    found = ATTRIBUTE.findall(page)
    if len(found) != 1:
        raise ValueError(f"{symbol}: {len(found)} fund profile attributes")
    data = json.loads(html.unescape(found[0]))
    if ((data.get("dashboard") or {}).get("ticker") != symbol or (data.get("overview") or {}).get("cusip") != cusip
            or (data.get("fundFlags") or {}).get("isEtf") is not True):
        raise ValueError(f"{symbol}: fund identity differs from the registered ETF")
    return data


def dated(value, date, pattern):
    return {"text": value, "value": number(pattern, value), "date": day(date)}


def fields(data):
    """The close, NAV, NAV history and month-end characteristics, as published and parsed."""
    overview, price, dashboard = data["overview"], data["price"], data["dashboard"]
    close = dated(overview["marketPrice"], overview["marketPriceAsOfDate"], MONEY)
    nav = dated(overview["navPrice"], overview["navPriceAsOfDate"], MONEY)
    places = [(price["marketPrice"], price["marketPriceAsOfDate"]), (dashboard["marketPrice"], dashboard["marketPriceAsOfDate"])]
    navs = [(price["navPrice"], price["navPriceAsOfDate"]), (dashboard["navPrice"], dashboard["navPriceAsOfDate"])]
    spans = {span: rows for span, rows in price["historicalPrice"].items() if span != "ticker"}
    history = [{"span": span, "kind": kind, "sessions": len(rows), "first": day(rows[0]["asOfDate"]),
                "last": day(rows[-1]["asOfDate"])} for span, kinds in sorted(spans.items()) for kind, rows in sorted(kinds.items())]
    last_nav = spans["1m"]["nav"][-1]
    out = {"close": close, "nav": nav,
           "close_same_in_three_places": all((t, day(d)) == (close["text"], close["date"]) for t, d in places),
           "nav_same_in_three_places": all((t, day(d)) == (nav["text"], nav["date"]) for t, d in navs),
           "history": history,
           "history_ends_with_nav": (last_nav["price"], day(last_nav["asOfDate"])) == (nav["text"], nav["date"]),
           "expense_ratio": dated(overview["expenseRatio"], overview["expenseRatioAsOfDate"], PERCENT)}
    out["expense_ratio"]["value"] = round(out["expense_ratio"]["value"] / 100, 8)
    characteristics = data["portfolioComposition"]["characteristics"]
    bond = (characteristics.get("fixedIncomeCharacteristic") or {}).get("fund") or {}
    equity = (characteristics.get("equityCharacteristic") or {}).get("fund") or {}
    if bool(bond) == bool(equity):
        raise ValueError("a fund must have exactly one of the bond and equity characteristics")
    if bond:
        out["kind"] = "bond"
        out["bond"] = {name: dated(bond[name], bond[date], YEARS if scale == 1 else PERCENT)
                       for name, date, _, scale in BOND_FIGURES}
        out["bond"]["yieldToMaturity"]["value"] = round(out["bond"]["yieldToMaturity"]["value"] / 100, 8)
        out["sec_yield"] = dated(price["secYield"], price["secYieldAsOfDate"], PERCENT)
        out["sec_yield"]["value"] = round(out["sec_yield"]["value"] / 100, 8)
    else:
        out["kind"] = "equity"
        out["price_earnings"] = dated(equity["priceEarningsRatio"], equity["priceEarningsRatioDate"], RATIO)
    return out


def close_class(page, yahoo):
    """The page's close, in cents, against a Yahoo close: equal, or Yahoo's half cent rounded, or different."""
    gap = page - yahoo
    if abs(gap) < 0.0005:
        return "equal"
    if round(yahoo * 1000) % 10 == 5 and abs(abs(gap) - 0.005) < 0.0005:
        return "yahoo_half_cent"
    return "differs"


def first_published(symbols, session, root=ROOT):
    """For each fund, the first daily market snapshot, by name, that published this session's close.

    A snapshot is named by the time it was collected, so none named before the session can carry its close."""
    found = {}
    for path in sorted(p for p in (root / SNAPSHOTS).glob("*/*.json") if p.name[:10] >= session):
        for asset in json.loads(path.read_text(encoding="utf-8"))["assets"]:
            if asset["symbol"] in symbols and asset["symbol"] not in found and asset.get("price_date") == session:
                found[asset["symbol"]] = {"snapshot": str(path.relative_to(root)), "close": asset["price"]}
        if len(found) == len(symbols):
            break
    return found


def archived(symbol, session, root=ROOT):
    """The weekly archive's row for that session and the one before; the archive is rewritten every week."""
    path = f"{PRICES}/{symbol}/{session[:4]}.csv.gz"
    lines = gzip.decompress((root / path).read_bytes()).decode("utf-8").strip().split("\n")
    if lines[0].split(",")[:5] != ["date", "open", "high", "low", "close"]:
        raise ValueError(f"{path}: unexpected header")
    rows = lines[1:]
    at = next((i for i, line in enumerate(rows) if line.split(",")[0] == session), None)
    if at is None:
        return None
    return {"path": path, "row": rows[at], "previous_row": rows[at - 1] if at else None,
            "close": float(rows[at].split(",")[4])}


def fund(directory, symbol, cusip, root=ROOT, first=None):
    path = Path(directory) / f"{symbol}.html"
    raw = path.read_bytes()
    page = raw.decode("utf-8")
    row = {"symbol": symbol, "cusip": cusip, "url": ipd.VANGUARD + symbol.lower(), "bytes": len(raw), "sha256": sha(raw),
           "saved_at": dt.datetime.fromtimestamp(path.stat().st_mtime, dt.timezone.utc).isoformat(timespec="seconds")
           .replace("+00:00", "Z")}
    records, _ = ipd.vanguard_records(page, symbol, cusip)
    row["collector_distribution_rows"] = len(records)
    row.update(fields(profile(page, symbol, cusip)))
    session = row["close"]["date"]
    first = dict((first or first_published({symbol}, session, root)).get(symbol) or {})
    weekly = archived(symbol, session, root)
    if not first or weekly is None:
        raise ValueError(f"{symbol}: no Yahoo close for {session}")
    first["class"] = close_class(row["close"]["value"], first["close"])
    weekly["class"] = close_class(row["close"]["value"], weekly["close"])
    row["yahoo_first_published"], row["yahoo_archive"] = first, weekly
    return row


def advisors(funds, root=ROOT):
    """Each one-decimal bond figure of the page against the advisors' full-precision figure of the same date."""
    raw = (root / ADVISORS).read_bytes()
    record = {f["symbol"]: f for f in json.loads(raw)["funds"]}
    rows = []
    for row in funds:
        full = record.get(row["symbol"])
        if row["kind"] != "bond" or not full:
            continue
        for name, _, key, scale in BOND_FIGURES:
            shown, precise = row["bond"][name], full[key]
            page_value = round(shown["value"] * scale, 6)
            exact = round(precise["value"] * scale, 6)
            rows.append({"symbol": row["symbol"], "figure": name, "date": shown["date"], "advisors_date": precise["date"],
                         "page": page_value, "advisors": exact, "difference": round(page_value - exact, 6),
                         "within_rounding": shown["date"] == precise["date"] and abs(page_value - exact) <= 0.05 + 1e-9})
    return {"record": ADVISORS, "sha256": sha(raw), "rows": rows}


def engine(funds, root=ROOT):
    """The P/E the market published with the pages' close, for the funds that carry one (VTI)."""
    session = sorted({f["close"]["date"] for f in funds})
    if len(session) != 1:
        raise ValueError("the pages state more than one session")
    snapshots = {f["yahoo_first_published"]["snapshot"] for f in funds}
    if len(snapshots) != 1:
        raise ValueError("the session's closes were first published in more than one snapshot")
    snapshot = snapshots.pop()
    raw = (root / snapshot).read_bytes()
    assets = {a["symbol"]: a for a in json.loads(raw)["assets"]}
    rows = []
    for row in funds:
        valuation = assets[row["symbol"]].get("equity_valuation")
        if row["kind"] != "equity" or not valuation:
            continue
        shown = row["price_earnings"]
        rows.append({"symbol": row["symbol"], "page": shown["value"], "page_date": shown["date"],
                     "market": valuation["priceEarnings"], "market_date": valuation["date"],
                     "market_source_url": valuation["source_url"], "market_source_sha256": valuation["source_sha256"],
                     "within_rounding": shown["date"] == valuation["date"]
                     and abs(shown["value"] - valuation["priceEarnings"]) <= 0.05 + 1e-9})
    return {"snapshot": snapshot, "sha256": sha(raw), "rows": rows}


def summary(funds, compared, market):
    kinds = {k: sorted(f["symbol"] for f in funds if f["kind"] == k) for k in ("bond", "equity")}
    count = lambda source, label: sum(f[source]["class"] == label for f in funds)
    return {
        "funds": len(funds), "bond": len(kinds["bond"]), "equity": len(kinds["equity"]),
        "saved_from": min(f["saved_at"] for f in funds), "saved_to": max(f["saved_at"] for f in funds),
        "close_dates": sorted({f["close"]["date"] for f in funds}), "nav_dates": sorted({f["nav"]["date"] for f in funds}),
        "close_same_in_three_places": sum(f["close_same_in_three_places"] for f in funds),
        "history_sessions": sorted({h["sessions"] for f in funds for h in f["history"]}),
        "history_kinds": sorted({h["kind"] for f in funds for h in f["history"]}),
        "first_published": {label: count("yahoo_first_published", label) for label in ("equal", "yahoo_half_cent", "differs")},
        "archive": {label: count("yahoo_archive", label) for label in ("equal", "yahoo_half_cent", "differs")},
        "not_equal_first_published": sorted(f["symbol"] for f in funds if f["yahoo_first_published"]["class"] != "equal"),
        "bond_dates": sorted({v["date"] for f in funds if f["kind"] == "bond" for v in f["bond"].values()}),
        "price_earnings_dates": sorted({f["price_earnings"]["date"] for f in funds if f["kind"] == "equity"}),
        "advisors_rows": len(compared["rows"]), "advisors_within_rounding": sum(r["within_rounding"] for r in compared["rows"]),
        "advisors_max_difference": max(abs(r["difference"]) for r in compared["rows"]),
        "market_price_earnings": len(market["rows"]),
        "market_within_rounding": sum(r["within_rounding"] for r in market["rows"]),
    }


LIMITS = [
    "One read per fund on one day: the page states only its last close, and the refresh keeps none.",
    "The pages were saved after the 24-dic early close and still stated the 23-dic close.",
    "Yield to maturity is published to a tenth of a point and duration and maturity to a tenth of a year.",
    "The page does not say how its P/E treats companies with losses.",
    "The saved_at times are the copies' file times; the pages are not archived.",
]


def audit(directory, root=ROOT):
    pages = {symbol: fields(profile((Path(directory) / f"{symbol}.html").read_text(encoding="utf-8"), symbol, cusip))
             for symbol, cusip in ipd.VANGUARD_FUNDS.items()}
    sessions = {p["close"]["date"] for p in pages.values()}
    first = {s: first_published(set(pages), s, root) for s in sessions}
    funds = [fund(directory, symbol, cusip, root, first[pages[symbol]["close"]["date"]])
             for symbol, cusip in sorted(ipd.VANGUARD_FUNDS.items())]
    compared, market = advisors(funds, root), engine(funds, root)
    return {"schema": SCHEMA, "collector": "scripts/issuer_page_distributions.py", "url_prefix": ipd.VANGUARD,
            "summary": summary(funds, compared, market), "funds": funds, "advisors": compared,
            "engine": market, "limits": LIMITS}


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        raise SystemExit("usage: vanguard_profile_page_audit.py <pages-dir> <output.json>")
    record = audit(args[0])
    Path(args[1]).write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(record["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
