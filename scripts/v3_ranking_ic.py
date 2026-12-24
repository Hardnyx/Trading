"""Monthly ranking_ic:21 of each v3 origin, as fixed by three amendments of 24-dic-2026.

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

An origin is computed only after its decision day, observe_after plus 14
days, and only from index observations stamped by then, so its value never
changes. It gets the Spearman IC of both scores on the same stocks and their
difference. These monthly values are reported, never tested here: the
registered KVB test runs once, after 120 mature eligible months. A stock
without an outcome is listed with its reason and never imputed.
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
    after = va.observe_after(cut)
    decided = after + timedelta(days=DECISION_DAYS)
    row.update({"observe_after": after.isoformat(), "decided_after": decided.isoformat()})
    if (today or date.today()) <= decided:
        return {**row, "status": "immature"}
    # The index observations stamped by the end of the decision day fix the month for good.
    cap = datetime.combine(decided + timedelta(days=1), time(0), timezone.utc)
    decisive = [(signed, files) for signed, files in stamps if signed < cap]
    row.update(series_eligibility(activation, capture))
    s21 = exchange_calendar.session_after(cut, HORIZON_SESSIONS)
    row["s21"] = s21
    try:
        found = first_published_snapshot(root, s21)
    except ValueError as error:
        return {**row, "status": "blocked-closes", "reasons": [str(error)]}
    if found is None:
        return {**row, "status": "blocked-closes", "reasons": [f"no first-published daily snapshot for {s21}"]}
    close_source, snapshot = found
    assets = {a.get("symbol"): a for a in snapshot.get("assets") or []}
    stocks = [r for r in signals["rows"] if r["scored"]]
    outcomes, missing, cache = [], [], {}
    for stock in stocks:
        symbol = stock["symbol"]
        asset = assets.get(symbol) or {}
        quote = asset.get("quote") or {}
        if not (asset.get("currency") == "USD" and asset.get("price_date") == s21 and quote.get("date") == s21
                and _finite(quote.get("close")) and quote["close"] > 0):
            missing.append({"symbol": symbol, "reason": f"no first-published close on {s21}"})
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
            realized = total_return(stock["price"], quote["close"], dividends, splits, cut, s21, observed_on)
        except (ValueError, TypeError, KeyError) as error:
            missing.append({"symbol": symbol, "reason": f"unusable index or prices: {error}"})
            continue
        outcomes.append({"symbol": symbol, "expected_return": stock["expected_return"],
                         "earnings_yield": stock["earnings_yield"], "price_at_cut": stock["price"],
                         "close_at_s21": quote["close"], "dividends": dividends, "splits": splits,
                         "index_source": index_source, "realized_return": realized})
    row.update({"close_source": close_source, "cross_section": len(stocks), "with_outcome": len(outcomes),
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
