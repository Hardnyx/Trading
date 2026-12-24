"""Issuer cash-settlement records for the forward account bridge (v3 stage 2).

For one origin that stage 1 admitted and whose stage 2 is ready, write

- data/confirmatory/full-engine-v2/cashflow-evidence/<cut>/<SYMBOL>.json for
  every held instrument and SPY (schema issuer-cash-settlement-v1), and
- data/confirmatory/full-engine-v2/exchange-sessions/<cut>.json, the sessions
  s0..s21 of the origin from the verified NYSE calendar, and
- data/confirmatory/full-engine-v2/close-evidence/<cut>.json, the second-source
  closes of the account (docs/protocolo-confirmacion-integral-v3-enmienda-cierre-cuenta.json):
  for every session and instrument without a first-published close, the close
  that the admitted month-end capture of that session's month archived,

the inputs `forward_account_bridge.mjs` refuses to run without. Each origin
has its own immutable set (account amendment of 24-dic-2026): a set is never
rewritten, so a later origin cannot overwrite an earlier one.

A record lists the distributions with an ex-date in (cut, observe_after(cut)]
as stage 2 accepted them: for an ETF, the rows of the issuer history it found;
for a stock, the SEC declarations it paired with the stamped Yahoo index (the
issuer's amount and payment date at the index's ex-date). Nothing is
estimated. A split in the window, which no issuer source here states, leaves
the record incomplete, and the bridge refuses an incomplete record. A set
is decided on the decision day of its origin (decision_day of
scripts/v3_ranking_ic.py), from evidence stamped by the end of that day, and is
written only after it, so what it lists never depends on when it is written
(docs/protocolo-confirmacion-integral-v3-enmienda-analisis.json).

    python scripts/v3_cashflow_evidence.py --cut 2026-12-31 [--dry-run]
"""
import argparse
import gzip
import hashlib
import json
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

try:
    from . import exchange_calendar
    from . import v3_admission as va
    from . import v3_ranking_ic as ic
except ImportError:  # run as a script
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import exchange_calendar
    import v3_admission as va
    import v3_ranking_ic as ic

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = f"{va.CAPTURES}/cashflow-evidence"  # <cut>/<SYMBOL>.json
SESSIONS = f"{va.CAPTURES}/exchange-sessions"  # <cut>.json
CLOSES = f"{va.CAPTURES}/close-evidence"  # <cut>.json
HORIZON_SESSIONS = 21


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _history_of(root, symbol, evidence):
    """The issuer history an ETF's stage-2 evidence names: itself or a receipt's pointer."""
    data = json.loads((root / evidence).read_text(encoding="utf-8"))
    if evidence.startswith(va.RECEIPTS + "/"):
        pointer = ((data.get("funds") or {}).get(symbol) or {}).get("history", "")
        return pointer, json.loads((root / pointer).read_text(encoding="utf-8"))
    return evidence, data


def etf_events(root, symbol, evidence, cut, end):
    path, history = _history_of(root, symbol, evidence)
    if history.get("currency", "USD") != "USD":
        raise ValueError(f"{symbol}: issuer history is not in USD")
    events = []
    for row in history.get("records", []):
        if cut < row["ex_date"] <= end:
            if row.get("currency", "USD") != "USD" or not row.get("pay_date") or row["pay_date"] < row["ex_date"]:
                raise ValueError(f"{symbol}: distribution of {row['ex_date']} has no usable USD payment date")
            events.append({"kind": "dividend", "ex_date": row["ex_date"], "pay_date": row["pay_date"],
                           "amount_per_share": row["amount_per_share"]})
    return events, [path] + ([evidence] if evidence != path else [])


def stock_events(pairing):
    return [{"kind": "dividend", "ex_date": e["ex_date"], "pay_date": e["pay_date"],
             "amount_per_share": e["amount_per_share"]} for e in pairing["events"]]


def window_splits(root, symbol, cut, after, stamps, cache, index_path=None):
    """Splits in the window from the first stamped snapshot stage 2 would read."""
    if index_path:
        data = json.loads((root / index_path).read_text(encoding="utf-8"))
        asset = next((a for a in data.get("assets", []) if a.get("symbol") == symbol), None) or {}
        found = (index_path, asset)
    else:
        located = va.stock_index(root, symbol, after, after, stamps, cache)
        found = (located[0], located[1]) if located else None
    if found is None:
        return None, None
    path, asset = found
    return [s for s in asset.get("splits") or [] if cut < s["date"] <= after.isoformat()], path


def second_source_closes(root, days, symbols, stamps, today=None):
    """Second-source closes of an account, as the account close amendment fixes them.

    A session whose snapshot of that evening fails the publication rule is left to the
    bridge, which blocks the account. For every other session and symbol without a
    first-published close, the close dated that session in the history of the market
    archived by the capture at the month-end cut of its month, admitted at stage 1,
    with the later splits multiplied back (history_close of scripts/v3_ranking_ic.py).
    Nothing is decided before that capture's stamp deadline has passed."""
    today = today or date.today()
    closes, missing, waiting, markets = [], [], set(), {}
    for day in days:
        try:
            found = ic.first_published_snapshot(root, day)
        except ValueError:
            continue
        assets = {a.get("symbol"): a for a in found[1].get("assets") or [] if isinstance(a, dict)} if found else {}
        need = [symbol for symbol in symbols if ic.first_close(assets.get(symbol), day) is None]
        if not need:
            continue
        cut2 = ic.fallback_cut(day)
        if today <= va.earliest_open_utc(cut2).date():
            waiting.add(cut2)
            continue
        if cut2 not in markets:
            market = ic.fallback_market(root, cut2, stamps)
            if market is not None:
                capture = json.loads(gzip.decompress((root / f"{va.CAPTURES}/origins/{cut2}.json.gz").read_bytes()))
                market = (*market, capture["evidence"]["market_sha256"])
            markets[cut2] = market
        market = markets[cut2]
        for symbol in need:
            close = ic.history_close(market[1].get(symbol), day, market[0]) if market else None
            if close is None:
                missing.append({"date": day, "symbol": symbol,
                                "reason": f"no first-published close and no close in the admitted capture of {cut2}"})
            else:
                closes.append({"date": day, "symbol": symbol, "close": close, "capture_cut": cut2,
                               "market_sha256": market[2]})
    return {"closes": closes, "missing": missing, "waiting_for": sorted(waiting)}


def build(root, cut, stamps=None, today=None):
    """Records for every needed symbol, or the reasons none can be written."""
    root = Path(root)
    today = today or date.today()
    origin = f"{va.CAPTURES}/origins/{cut}.json.gz"
    if not (root / origin).is_file():
        return {"ready": False, "reasons": [f"no capture for {cut}"]}
    # docs/protocolo-confirmacion-integral-v3-enmienda-analisis.json: the set is decided on the
    # decision day of the origin, from evidence stamped by its end, and written after it.
    decided = ic.decision_day(cut)[3]
    if today <= decided:
        return {"ready": False, "reasons": [f"waiting for the decision day {decided.isoformat()} of the account"]}
    cap = datetime.combine(decided + timedelta(days=1), time(0), tzinfo=timezone.utc)
    stamps = [stamp for stamp in (va.token_times(root) if stamps is None else stamps) if stamp[0] < cap]
    admission = va.admit_origin(root, origin, stamps)
    if not admission["admitted"]:
        return {"ready": False, "reasons": ["stage 1: " + r for r in admission["reasons"]]}
    stage2 = va.cashflows_ready(root, admission, stamps, today)
    if not stage2.get("ready"):
        return {"ready": False, "reasons": [stage2.get("reason") or
                                            "stage 2: no accepted cash-flow evidence for "
                                            + ", ".join(stage2["missing_distribution_sources"])]}
    after = date.fromisoformat(stage2["observe_after"])
    records, reasons, cache = {}, [], {}
    for symbol, evidence in sorted(stage2["evidence"].items()):
        pairing = stage2["stock_pairing"].get(symbol)
        if pairing is not None:
            events, sources = stock_events(pairing), [evidence["declarations"], evidence["index"]]
            splits, split_source = window_splits(root, symbol, cut, after, stamps, cache, evidence["index"])
        else:
            try:
                events, sources = etf_events(root, symbol, evidence, cut, after.isoformat())
            except ValueError as error:
                reasons.append(str(error))
                continue
            splits, split_source = window_splits(root, symbol, cut, after, stamps, cache)
        if splits is None:
            reasons.append(f"{symbol}: no stamped snapshot after {after} to rule out a split")
            continue
        if splits:
            reasons.append(f"{symbol}: split in the window ({splits[0]['date']}) has no issuer source")
            continue
        if split_source not in sources:
            sources.append(split_source)
        manifest = [{"path": p, "sha256": sha((root / p).read_bytes())} for p in sources]
        records[symbol] = {
            "schema": "issuer-cash-settlement-v1", "symbol": symbol, "currency": "USD", "complete": True,
            "original_source_verified": True, "source_sha256": sha(canonical(manifest)), "sources": manifest,
            "coverage_start": cut, "coverage_end": after.isoformat(), "events": events, "splits": [],
            "stage2_rules_version": (pairing or {}).get("rules_version")}
    if reasons:
        return {"ready": False, "reasons": reasons}
    sessions = exchange_calendar.session_evidence(cut, HORIZON_SESSIONS, root)
    if sessions["sessions"][-1] > after.isoformat():
        return {"ready": False, "reasons": [f"session {HORIZON_SESSIONS} falls after the observed window"]}
    second = second_source_closes(root, sessions["sessions"][1:], sorted(records), stamps, today)
    if second["waiting_for"]:
        return {"ready": False, "reasons": [f"waiting for the stamp deadline of the capture at {c}, the second "
                                            "source of a missing close" for c in second["waiting_for"]]}
    closes = {"schema": "account-second-source-closes-v1", "cut": cut, "closes": second["closes"],
              "missing": second["missing"]}
    return {"ready": True, "cut": cut, "records": records, "sessions": sessions, "closes": closes}


def write(root, result):
    """Write the origin's set once; an existing file must already hold the same bytes."""
    root = Path(root)
    cut = result["cut"]
    files = {f"{OUTPUT}/{cut}/{symbol}.json": json.dumps(record, indent=1, ensure_ascii=False) + "\n"
             for symbol, record in sorted(result["records"].items())}
    files[f"{SESSIONS}/{cut}.json"] = json.dumps(result["sessions"], indent=1) + "\n"
    files[f"{CLOSES}/{cut}.json"] = json.dumps(result["closes"], indent=1) + "\n"
    for name, text in files.items():
        path = root / name
        if path.exists() and path.read_bytes() != text.encode("utf-8"):
            raise ValueError(f"{name} already exists with other content and is never rewritten")
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(text, encoding="utf-8")
    return list(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cut", required=True)
    parser.add_argument("--dry-run", action="store_true")
    options = parser.parse_args()
    result = build(ROOT, options.cut)
    if not result["ready"]:
        print(json.dumps(result, indent=1))
        return 1
    if options.dry_run:
        print(json.dumps({s: len(r["events"]) for s, r in result["records"].items()}, indent=1))
        return 0
    try:
        print(json.dumps(write(ROOT, result), indent=1))
    except ValueError as error:
        print(f"v3 cash-flow evidence: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
