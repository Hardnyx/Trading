"""Monthly ranking_ic:21 of each v3 origin, as fixed by four amendments of 24-dic-2026.

docs/protocolo-confirmacion-integral-v3-enmienda-orden.json fixes the stocks
and the two scores, sealed by the capture in stock_signals_json.
docs/protocolo-confirmacion-integral-v3-enmienda-rendimiento.json fixes the
realized return: one share bought at the sealed cut price and held to the
first-published close of the 21st NYSE session, plus the dividends with an
ex-date in (s0, s21] of the stamped Yahoo index that stage 2 reads, with its
splits applied and nothing reinvested.
docs/protocolo-confirmacion-integral-v3-enmienda-serie.json fixes which
months enter the series: the stage-2 cash flows of the account are not
required, since the test reads none of them.
docs/protocolo-confirmacion-integral-v3-enmienda-cierre.json adds a second
source for P21: a stock without a first-published s21 close takes the s21
close archived in the history of the month-end capture of s21's month.

An origin is computed only after its decision day, the later of observe_after
plus 14 days and the stamp deadline of that capture, and only from
observations stamped by then, so its value never changes. It gets the
Spearman IC of both scores on the same stocks and their difference. These
monthly values are reported, never tested here: the registered KVB test runs
once, after 120 mature eligible months. A stock without an outcome is listed
with its reason and never imputed.
"""
import argparse
import gzip
import json
import math
import re
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

try:
    from . import exchange_calendar
    from . import prospective_study_registry as registry
    from . import v3_admission as va
except ImportError:  # run as a script
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import exchange_calendar
    import prospective_study_registry as registry
    import v3_admission as va

ROOT = Path(__file__).resolve().parents[1]
HORIZON_SESSIONS = 21
MINIMUM_STOCKS = 10          # v1: fewer than 10 instruments are unscored
EXTREME_LOG_RETURN = math.log(2)  # reported by symbol, never excluded
DECISION_DAYS = 14  # stamped index observations signed by the end of this many days after the margin decide
NEW_YORK = ZoneInfo("America/New_York")


def midranks(values):
    """Ranks from 1, ties sharing their average rank."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    start = 0
    while start < len(order):
        end = start
        while end + 1 < len(order) and values[order[end + 1]] == values[order[start]]:
            end += 1
        for k in range(start, end + 1):
            ranks[order[k]] = (start + end) / 2 + 1
        start = end + 1
    return ranks


def spearman(x, y):
    """Correlation of midranks, or None when either side is constant."""
    if len(x) != len(y) or len(x) < 2:
        return None
    rx, ry = midranks(x), midranks(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    sxx = sum((a - mx) ** 2 for a in rx)
    syy = sum((b - my) ** 2 for b in ry)
    if sxx == 0 or syy == 0:
        return None
    return sum((a - mx) * (b - my) for a, b in zip(rx, ry)) / math.sqrt(sxx * syy)


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def total_return(p0, p21, dividends, splits, cut, s21, observed_on):
    """Arithmetic total return of one share held from the cut close to the s21 close.

    dividends: (ex_date, amount) pairs of the index; splits: (date, ratio) pairs,
    ratio being new shares per old share. The index states every amount per share
    as of its observation day, so the splits up to that day turn it back into what
    the shares held at the ex-date received: R = (S21*P21 + Sobs*sum D)/P0 - 1.
    """
    if not (_finite(p0) and p0 > 0 and _finite(p21) and p21 > 0):
        raise ValueError("prices must be positive")
    if any(not (_finite(r) and r > 0) for _, r in splits) or \
            any(not (_finite(a) and a >= 0) for _, a in dividends):
        raise ValueError("split ratios must be positive and dividends non-negative")
    held_at_end = math.prod(r for day, r in splits if cut < day <= s21)
    held_at_observation = math.prod(r for day, r in splits if cut < day <= observed_on)
    received = sum(a for ex, a in dividends if cut < ex <= s21)
    return (held_at_end * p21 + held_at_observation * received) / p0 - 1


def _new_york(instant):
    return datetime.fromisoformat(instant).astimezone(NEW_YORK)


def _instant(value):
    """An ISO time with an explicit zone, as `instant` of the account bridge requires."""
    if not (isinstance(value, str) and re.search(r"(?:Z|[+-]\d\d:\d\d)$", value)):
        return None
    try:
        return _new_york(value)
    except ValueError:
        return None


def _iso_day(value):
    try:
        return isinstance(value, str) and date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def classify_daily(snapshot):
    """Same rule as classifyDailySnapshot of scripts/forward_account_bridge.mjs."""
    s = snapshot if isinstance(snapshot, dict) else {}
    collected = _instant(s.get("collected_at"))
    if s.get("schema_version") != 1 or not _iso_day(s.get("price_as_of")) or \
            not _iso_day(s.get("requested_as_of")) or collected is None:
        return "invalid-capture-metadata"
    if s["requested_as_of"] != collected.date().isoformat():
        return "historical-request"
    if s["price_as_of"] != s["requested_as_of"]:
        return "stale-market-close"
    if collected.date().isoformat() != s["price_as_of"] or collected.hour < 16:
        return "pre-close-or-different-session"
    if s.get("collection_mode") != "current":
        return "not-original-current-capture"
    spy = next((a for a in s.get("assets") or [] if a.get("symbol") == "SPY"), None) or {}
    quote = spy.get("quote") or {}
    if spy.get("price_date") != s["price_as_of"] or quote.get("date") != s["price_as_of"] or \
            not (_finite(quote.get("close")) and quote["close"] > 0):
        return "benchmark-original-close-missing"
    return "eligible"


def next_weekday_open(day):
    """09:30 New York on the first weekday after `day`, as an aware datetime."""
    nxt = date.fromisoformat(day) + timedelta(days=1)
    while nxt.weekday() >= 5:
        nxt += timedelta(days=1)
    return datetime.combine(nxt, time(9, 30), NEW_YORK)


def first_published_snapshot(root, day):
    """The daily snapshot whose closes for `day` were published first, chosen as
    selectFirstPublishedCloses of the account bridge chooses them: every snapshot of
    that New York evening must have been first added to Git unchanged, after it was
    collected and before the next weekday's open, and the earliest commit wins.
    Snapshot folders are named by the UTC month of collection, so all are read."""
    near = {(date.fromisoformat(day) + timedelta(days=k)).isoformat() for k in (-1, 0, 1, 2)}
    chosen = None
    for collected, path in va.snapshot_paths(root):
        if collected.date().isoformat() not in near:
            continue
        raw = path.read_bytes()
        data = json.loads(raw)
        if data.get("price_as_of") != day or classify_daily(data) != "eligible":
            continue
        rel = path.relative_to(root).as_posix()
        published = registry.first_publication(root, path, raw)
        committed = datetime.fromisoformat(published["at"])
        if not datetime.fromisoformat(data["collected_at"]) <= committed < next_weekday_open(day):
            raise ValueError(f"{rel}: original publication is not verified before the conservative next opening")
        key = (published["at"], data["collected_at"], rel)
        if chosen is None or key < chosen[0]:
            chosen = (key, rel, data)
    return None if chosen is None else chosen[1:]


def series_eligibility(activation, capture):
    """Whether the origin enters the series of ranking_ic:21: the activation rule as
    harmMonitorEligibility of the account bridge applies it, plus the month-end cut.
    The stage-2 cash flows of the account are not required: the series amendment
    (docs/protocolo-confirmacion-integral-v3-enmienda-serie.json) keeps them for
    the harm monitor, and this test needs only the dividends of its own outcomes."""
    cut, blockers = capture["cut"], []
    model = (capture.get("evidence") or {}).get("model_sha256")
    if activation is None:
        blockers.append("activation-not-recorded")
    else:
        first = activation.get("first_eligible_cut")
        if not (_iso_day(first) and cut >= first):
            blockers.append("before-first-eligible-cut")
        if not (isinstance(model, str) and re.fullmatch(r"[a-f0-9]{64}", model)
                and model == (activation.get("code_cohort") or {}).get("model_sha256")):
            blockers.append("different-code-cohort")
    if va.month_end_cut(int(cut[:4]), int(cut[5:7])).isoformat() != cut:
        blockers.append("not-a-month-end-cut")
    return {"confirmatory_series_eligible": not blockers, "eligibility_blockers": blockers}


def first_close(asset, day):
    """quote.close of an asset in the first-published snapshot of `day`, as the account
    bridge reads it: USD, price_date and quote.date on `day`, a positive close; or None."""
    quote = asset.get("quote") if isinstance(asset, dict) else None
    if (isinstance(quote, dict) and asset.get("currency") == "USD" and asset.get("price_date") == day
            and quote.get("date") == day and _finite(quote.get("close")) and quote["close"] > 0):
        return quote["close"]
    return None


def fallback_cut(s21):
    """The month-end cut of s21's month: the first month-end capture on or after s21."""
    return va.month_end_cut(int(s21[:4]), int(s21[5:7])).isoformat()


def decision_day(cut):
    """s21, observe_after, the fallback cut and the decision day of an origin.

    The decision day is the later of observe_after plus DECISION_DAYS and the UTC day of
    the stamp deadline of the fallback capture, so every input is final before a value."""
    s21 = exchange_calendar.session_after(cut, HORIZON_SESSIONS)
    after = va.observe_after(cut)
    cut2 = fallback_cut(s21)
    return s21, after, cut2, max(after + timedelta(days=DECISION_DAYS), va.earliest_open_utc(cut2).date())


def fallback_market(root, cut2, stamps):
    """New York day of observation and assets of the market archived by the capture at
    cut2, if that capture is admitted at stage 1 with these stamps; None otherwise."""
    rel = f"{va.CAPTURES}/origins/{cut2}.json.gz"
    if not (root / rel).is_file() or not va.admit_origin(root, rel, stamps)["admitted"]:
        return None
    try:
        capture = json.loads(gzip.decompress((root / rel).read_bytes()))
        market = json.loads(gzip.decompress((root / va.CAPTURES / capture["input_market_archive"]).read_bytes()))
    except (OSError, ValueError, KeyError, TypeError):
        return None
    observed = _instant(market.get("generated_at")) if isinstance(market, dict) else None
    if observed is None:
        return None
    return (observed.astimezone(NEW_YORK).date().isoformat(),
            {a["symbol"]: a for a in market.get("assets") or [] if isinstance(a, dict) and "symbol" in a})


def history_close(asset, s21, observed_on):
    """The s21 close of an archived history per share held at s21, or None.

    Yahoo restates the closes of a history for every later split, as it restates the
    dividends of the index, so the ratios dated in (s21, observed_on] are multiplied back."""
    if not isinstance(asset, dict) or asset.get("currency") != "USD":
        return None
    row = next((r for r in asset.get("history") or [] if isinstance(r, dict) and r.get("date") == s21), None)
    if not row or not (_finite(row.get("close")) and row["close"] > 0):
        return None
    ratios = [x.get("ratio") for x in asset.get("splits") or []
              if isinstance(x, dict) and s21 < str(x.get("date")) <= observed_on]
    if not all(_finite(r) and r > 0 for r in ratios):
        return None
    return row["close"] * math.prod(ratios)


def origin_ranking(root, cut, stamps, today=None, activation=None):
    """ranking_ic:21 of one origin, or the reason it has no value yet."""
    root = Path(root)
    rel = f"{va.CAPTURES}/origins/{cut}.json.gz"
    row = {"cut": cut, "test": "ranking_ic:21", "formal_inference": False}
    if not (root / rel).is_file():
        return {**row, "status": "no-capture"}
    admission = va.admit_origin(root, rel, stamps)
    if not admission["admitted"]:
        return {**row, "status": "blocked-stage-1", "reasons": admission["reasons"]}
    capture = json.loads(gzip.decompress((root / rel).read_bytes()))
    signals = json.loads(capture["stock_signals_json"])
    if signals.get("status") != "sealed":
        return {**row, "status": "blocked-stock-signals",
                "reasons": [signals.get("reason") or "stock signals were not sealed"]}
    try:
        registry.validate_stock_signals(capture, json.loads(capture["proposal_json"]))
    except ValueError as error:
        return {**row, "status": "blocked-stock-signals", "reasons": [str(error)]}
    # docs/protocolo-confirmacion-integral-v3-enmienda-cierre.json: the decision day also
    # waits for the stamp deadline of the capture that holds the fallback closes.
    s21, after, cut2, decided = decision_day(cut)
    row.update({"s21": s21, "observe_after": after.isoformat(), "fallback_cut": cut2,
                "decided_after": decided.isoformat()})
    if (today or date.today()) <= decided:
        return {**row, "status": "immature"}
    # The observations stamped by the end of the decision day fix the month for good.
    cap = datetime.combine(decided + timedelta(days=1), time(0), timezone.utc)
    decisive = [(signed, files) for signed, files in stamps if signed < cap]
    row.update(series_eligibility(activation, capture))
    try:
        found = first_published_snapshot(root, s21)
    except ValueError as error:
        return {**row, "status": "blocked-closes", "reasons": [str(error)]}
    fallback = fallback_market(root, cut2, decisive)
    if found is None and fallback is None:
        return {**row, "status": "blocked-closes", "reasons": [f"no first-published daily snapshot for {s21}",
                                                               f"no admitted capture at {cut2}"]}
    close_source, snapshot = found if found else (None, {})
    assets = {a.get("symbol"): a for a in snapshot.get("assets") or []}
    stocks = [r for r in signals["rows"] if r["scored"]]
    outcomes, missing, cache = [], [], {}
    for stock in stocks:
        symbol = stock["symbol"]
        p21 = first_close(assets.get(symbol), s21)
        if p21 is not None:
            p21_source = "first-published-s21-snapshot"
        else:
            p21 = history_close(fallback[1].get(symbol), s21, fallback[0]) if fallback else None
            p21_source = f"history-of-capture-{cut2}"
        if p21 is None:
            missing.append({"symbol": symbol, "reason": f"no first-published close on {s21} and no s21 close "
                                                        f"in the admitted capture of {cut2}"})
            continue
        located = va.stock_index(root, symbol, after, after, decisive, cache)
        if located is None:
            missing.append({"symbol": symbol, "reason": "no ex-date index observed after the margin and "
                                                        "stamped by the decision day"})
            continue
        index_source, index_asset, index = located
        if index.get("currency") != "USD" or not index.get("coverage_start", "9999") <= cut:
            missing.append({"symbol": symbol, "reason": "the stamped index is not in USD or starts after the cut"})
            continue
        observed_on = _new_york(index["observed_at"]).date().isoformat()
        dividends = [(r["ex_date"], r["amount_per_share"]) for r in index.get("records", [])
                     if cut < r["ex_date"] <= s21]
        splits = [(s["date"], s["ratio"]) for s in index_asset.get("splits") or [] if cut < s["date"] <= observed_on]
        try:
            realized = total_return(stock["price"], p21, dividends, splits, cut, s21, observed_on)
        except (ValueError, TypeError, KeyError) as error:
            missing.append({"symbol": symbol, "reason": f"unusable index or prices: {error}"})
            continue
        outcomes.append({"symbol": symbol, "expected_return": stock["expected_return"],
                         "earnings_yield": stock["earnings_yield"], "price_at_cut": stock["price"],
                         "close_at_s21": p21, "close_source": p21_source, "dividends": dividends,
                         "splits": splits, "index_source": index_source, "realized_return": realized})
    row.update({"close_source": close_source, "fallback_capture_admitted": fallback is not None,
                "closes_from_fallback": sum(o["close_source"] != "first-published-s21-snapshot" for o in outcomes),
                "cross_section": len(stocks), "with_outcome": len(outcomes),
                "missing": missing,
                "extreme_returns": [o["symbol"] for o in outcomes
                                    if abs(math.log1p(o["realized_return"])) > EXTREME_LOG_RETURN],
                "outcomes": outcomes})
    if len(outcomes) < MINIMUM_STOCKS:
        return {**row, "status": "unscored-fewer-than-10-stocks"}
    realized = [o["realized_return"] for o in outcomes]
    engine = spearman([o["expected_return"] for o in outcomes], realized)
    benchmark = spearman([o["earnings_yield"] for o in outcomes], realized)
    if engine is None or benchmark is None:
        return {**row, "status": "unscored-constant-scores-or-outcomes"}
    return {**row, "status": "scored", "engine_ic": engine, "benchmark_ic": benchmark,
            "ic_difference": engine - benchmark}


def audit(root=ROOT, today=None):
    root = Path(root)
    stamps = va.token_times(root)
    path = root / va.ACTIVATION
    activation = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    folder = root / va.CAPTURES / "origins"
    cuts = [p.name[:-len(".json.gz")] for p in sorted(folder.glob("*.json.gz"))] if folder.exists() else []
    rows = [origin_ranking(root, cut, stamps, today, activation) for cut in cuts]
    return {"schema": "v3-ranking-ic-v1", "test": "ranking_ic:21", "origins": len(rows),
            "scored": sum(r["status"] == "scored" for r in rows),
            "scored_eligible": sum(r["status"] == "scored" and r.get("confirmatory_series_eligible", False)
                                   for r in rows),
            "rows": rows, "formal_inference": False,
            "note": "monthly values are reported once final and are not tested here; the registered "
                    "KVB test runs once, after 120 mature eligible months"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.parse_args(argv)
    print(json.dumps(audit(), indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
