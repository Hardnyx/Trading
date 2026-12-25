"""Admission audit of monthly full-engine captures for the v3 protocol.

Stage 1, at the origin: the capture is complete, every recorded hash is
reproduced from the archived bytes, and an RFC 3161 timestamp signed no later
than the next possible market open covers the origin record and its inputs.
Stage 2, at the 21-session horizon: every held instrument, and SPY as the
reference of the net-value surveillance, has an issuer distribution history
observed and stamped after the horizon end, so the cash flows of the
hypothetical account can be reconstructed. A stamped receipt observed after
the horizon end that names an unchanged, stamped history also counts. The
horizon is counted in weekdays, which ignore exchange closures, so an
observation counts only after a further margin of weekdays. A stock, which
has no issuer table, counts when the dividend declarations it filed with the
SEC pair with every ex-date of the stamped Yahoo index up to the end of that
margin (v3 amendment of 13-dec-2026); the first stamped observations of each
after the margin decide. At admission the audit lists the instruments that no
registered issuer source covers, so the gap is known before the horizon ends.
This audit reads no returns and scores nothing.

It also lists every registered month whose capture deadline has passed as
captured, blocked attempt or absent: absent months are retained, never filled.
"""
import argparse
import gzip
import hashlib
import importlib.util
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAPTURES = "data/confirmatory/full-engine-v2"
HISTORIES = "data/distributions/histories"
RECEIPTS = "data/distributions/receipts"
DECLARATIONS = "data/distributions/declarations"
SNAPSHOTS = "data/snapshots"
AMENDMENT = "docs/protocolo-confirmacion-integral-v3-enmienda-flujos.json"
ACTIVATION = "data/confirmatory/v3-activation.json"  # written and verified by scripts/v3_activation.py
# The ex-date index must reach this many days past the window, so a declared
# dividend whose record date falls on a closed day just after it is still seen.
INDEX_LEAD_DAYS = 4
BENCHMARKS = ("SPY",)  # net_economic_value:21 compares the account with SPY plus cash
# A weekday count does not know exchange closures, so the 21st session can fall
# after the 21st weekday. Observations count only after this many more weekdays.
CLOSURE_MARGIN_WEEKDAYS = 10
CONTRACT = "docs/protocolo-confirmacion-integral-v2.json"
REQUIRED_EVIDENCE = ("market_sha256", "inputs_sha256", "model_sha256", "policy_sha256",
                     "risk_calibration_sha256", "forecast_sha256", "signals_sha256")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def earliest_open_utc(cut):
    """Earliest possible next-session open: next weekday 13:30 UTC (09:30 EDT)."""
    day = date.fromisoformat(cut) + timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return datetime(day.year, day.month, day.day, 13, 30, tzinfo=timezone.utc)


def token_times(root=ROOT):
    """Signed time per manifest (earliest valid token) and the hashes it covers."""
    try:
        from .timestamp_evidence import AUTHORITIES, verified_time
    except ImportError:
        from timestamp_evidence import AUTHORITIES, verified_time
    out = []
    for manifest in sorted((root / "data/timestamps").glob("*.manifest.json")):
        stem = manifest.name[:-len(".manifest.json")]
        times = []
        for authority in AUTHORITIES:
            token = manifest.parent / f"{stem}.{authority}.tsr"
            signed = verified_time(manifest, token, authority, root) if token.exists() else None
            if signed:
                times.append(signed)
        if len(times) >= 2:
            files = {r["path"]: r["sha256"] for r in json.loads(manifest.read_text(encoding="utf-8"))["files"]}
            out.append((sorted(times)[1], files))  # second-earliest: at least two authorities agree it existed
    return out


def first_stamp(path, digest, stamps):
    times = [t for t, files in stamps if files.get(path) == digest]
    return min(times) if times else None


def distribution_sources():
    """Issuer distribution source registered for each symbol."""
    try:
        from .distributions import DISTRIBUTION_URLS
        from .ssga_distributions import FUNDS
        from .issuer_page_distributions import registered
    except ImportError:
        from distributions import DISTRIBUTION_URLS
        from ssga_distributions import FUNDS
        from issuer_page_distributions import registered
    return {**{s: "ishares-product-page" for s in DISTRIBUTION_URLS}, **{s: "ssga-workbook" for s in FUNDS},
            **registered()}


def admit_origin(root, origin_path, stamps):
    reasons = []
    raw = (root / origin_path).read_bytes()
    capture = json.loads(gzip.decompress(raw))
    cut = capture.get("cut")
    evidence = capture.get("evidence", {})
    if any(not evidence.get(k) for k in REQUIRED_EVIDENCE):
        reasons.append("missing evidence hashes")
    proposal = json.loads(capture.get("proposal_json", "null") or "null")
    if not (isinstance(proposal, dict) and proposal.get("positions") is not None and proposal.get("trade_plan")):
        reasons.append("decision or orders missing")
    if capture.get("proposal_json") and sha(capture["proposal_json"].encode()) != evidence.get("forecast_sha256"):
        reasons.append("forecast hash not reproduced")
    if capture.get("policy_json") and sha(capture["policy_json"].encode()) != evidence.get("policy_sha256"):
        reasons.append("policy hash not reproduced")
    if capture.get("source_hashes_json") and sha(capture["source_hashes_json"].encode()) != evidence.get("model_sha256"):
        reasons.append("model hash not reproduced")
    # Scores of ranking_ic:21 for every stock (amendment of 24-dic-2026). An
    # unavailable set does not block admission; it blocks that month of the test.
    signals = capture.get("stock_signals_json")
    if not isinstance(signals, str):
        reasons.append("stock signals not sealed")
    elif sha(signals.encode()) != evidence.get("signals_sha256"):
        reasons.append("stock signals hash not reproduced")
    try:
        signals_status = json.loads(signals).get("status") if isinstance(signals, str) else None
    except (ValueError, AttributeError):
        signals_status = None
    archives = {}
    for key, field in (("input_market_archive", "market_sha256"), ("input_volatility_archive", "risk_calibration_sha256")):
        rel = f"{CAPTURES}/{capture.get(key)}"
        path = root / rel
        if not path.exists():
            reasons.append(f"{key} not archived")
            continue
        archived = path.read_bytes()
        archives[rel] = sha(archived)
        if sha(gzip.decompress(archived)) != evidence.get(field):
            reasons.append(f"{key} bytes do not reproduce {field}")
    deadline = earliest_open_utc(cut) if cut else None
    stamped = {}
    for rel, digest in {origin_path: sha(raw), **archives}.items():
        when = first_stamp(rel, digest, stamps)
        stamped[rel] = when.isoformat() if when else None
        if when is None:
            reasons.append(f"{rel} has no independent timestamp")
        elif deadline and when > deadline:
            reasons.append(f"{rel} stamped after the next possible open")
    held = sorted(p["symbol"] for p in (proposal or {}).get("positions", []) if p.get("symbol") != "CASH")
    needed = sorted(set(held) | set(BENCHMARKS))
    market = archived_assets(root, capture)
    held_assets = {s: {"type": market.get(s, {}).get("type"), "cik": market.get(s, {}).get("cik")}
                   for s in needed}
    registry = distribution_sources()
    sources = {s: registry.get(s) or ("sec-issuer-declarations" if held_assets[s]["type"] == "stock"
                                       and held_assets[s]["cik"] else None) for s in needed}
    return {"origin": origin_path, "cut": cut, "admitted": not reasons, "reasons": reasons,
            "stock_signals_status": signals_status,
            "deadline_utc": deadline.isoformat() if deadline else None, "stamped_utc": stamped,
            "held_symbols": held, "held_assets": held_assets, "distribution_sources": sources,
            "unregistered_distribution_sources": [s for s in needed if not sources[s]]}


def archived_assets(root, capture):
    """Type and CIK of each instrument in the market input archived with a capture."""
    path = root / CAPTURES / str(capture.get("input_market_archive"))
    try:
        market = json.loads(gzip.decompress(path.read_bytes()))
    except (OSError, ValueError):
        return {}
    assets = market.get("assets") if isinstance(market, dict) else None
    return {a["symbol"]: a for a in assets or [] if isinstance(a, dict) and "symbol" in a}


def horizon_end(cut, sessions=21):
    """Weekday number `sessions` after the cut, never later than that session."""
    day, count = date.fromisoformat(cut), 0
    while count < sessions:
        day += timedelta(days=1)
        if day.weekday() < 5:
            count += 1
    return day


def observe_after(cut, sessions=21):
    """Last day whose observations do not count: the weekday horizon end plus
    the closure margin. It certifies no exchange calendar."""
    return horizon_end(cut, sessions + CLOSURE_MARGIN_WEEKDAYS)


def stamped_receipts(root, stamps):
    """Stamped observation receipts as (observed_at, path, receipt). A receipt
    claiming an observation later than its own first stamp is ignored."""
    base = root / RECEIPTS
    out = []
    for path in sorted(base.rglob("*.json")) if base.exists() else []:
        raw = path.read_bytes()
        rel = path.relative_to(root).as_posix()
        when = first_stamp(rel, sha(raw), stamps)
        if when is None:
            continue
        data = json.loads(raw)
        observed = datetime.fromisoformat(data["observed_at"])
        if observed <= when:
            out.append((observed, rel, data))
    return out


def rules_for_cut(root, cut):
    """Last extraction rules registered by the amendment before the cut day, as
    (registry entry, loaded module), or None. The file must match its hash."""
    path = root / AMENDMENT if (root / AMENDMENT).exists() else ROOT / AMENDMENT
    if not path.exists():
        return None
    entries = [r for r in json.loads(path.read_text(encoding="utf-8")).get("rules_registry", [])
               if r.get("registered_day_utc", "9999") < cut]
    if not entries:
        return None
    entry = entries[-1]
    code = ROOT / entry["path"]
    if not code.is_file() or sha(code.read_bytes()) != entry["sha256"]:
        return None
    spec = importlib.util.spec_from_file_location("v3_rules_" + entry["sha256"][:16], code)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return entry, module


# Days after observe_after(cut) during which refresh or stamping outages can still
# delay the first usable SEC collection made with an origin's rules.
PENDING_COLLECTION_GRACE_DAYS = 14


def rules_registration_conflicts(registry, cuts, grace_days=PENDING_COLLECTION_GRACE_DAYS):
    """Rules versions registered while an origin decided by an earlier version still
    awaited its observation, as (cut, version). The SEC collector writes histories
    with the latest version only, so such an origin would find no history made with
    its own rules after observe_after(cut)."""
    conflicts = []
    for cut in sorted(cuts):
        if not any(r["registered_day_utc"] < cut for r in registry):
            continue
        free = (observe_after(cut) + timedelta(days=grace_days)).isoformat()
        conflicts += [(cut, r["version"]) for r in registry if cut <= r["registered_day_utc"] <= free]
    return conflicts


def stock_declarations(root, symbol, cik, after, receipts, stamps, rules_sha256):
    """Earliest stamped observation after `after` of a stock's SEC declarations
    made with the given rules, as (observed, evidence path, history), from a
    history or a receipt."""
    options = []
    folder = root / DECLARATIONS / symbol
    for path in sorted(folder.glob("*.json")) if folder.exists() else []:
        raw = path.read_bytes()
        data = json.loads(raw)
        rel = path.relative_to(root).as_posix()
        observed = datetime.fromisoformat(data["observed_at"])
        when = first_stamp(rel, sha(raw), stamps)
        if (observed.date() > after and when and observed <= when and data.get("cik") == cik
                and data.get("rules_sha256") == rules_sha256):
            options.append((observed, rel, data))
    for observed, rel, receipt in receipts:
        entry = (receipt.get("symbols") or {}).get(symbol) or {}
        pointer = entry.get("history", "")
        target = root / pointer
        if (observed.date() > after and pointer.startswith(f"{DECLARATIONS}/{symbol}/")
                and ".." not in Path(pointer).parts and target.is_file()
                and sha(target.read_bytes()) == entry.get("sha256")
                and first_stamp(pointer, entry["sha256"], stamps)):
            data = json.loads(target.read_text(encoding="utf-8"))
            if data.get("cik") == cik and data.get("rules_sha256") == rules_sha256:
                options.append((observed, rel, data))
    return min(options, key=lambda o: (o[0], o[1])) if options else None


def snapshot_paths(root):
    """Archived market snapshots as (collection time from the name, path), oldest first."""
    base = root / SNAPSHOTS
    out = []
    for path in sorted(base.glob("*/*.json")) if base.exists() else []:
        match = re.fullmatch(r"(\d{4}-\d{2}-\d{2})T(\d{2})(\d{2})(\d{2})\d*Z", path.stem)
        if match:
            out.append((datetime.fromisoformat(f"{match[1]}T{match[2]}:{match[3]}:{match[4]}+00:00"), path))
    return out


def stock_index(root, symbol, after, window_end, stamps, cache):
    """Earliest stamped snapshot after `after` whose Yahoo ex-date index for the
    stock was observed after `after` and reaches INDEX_LEAD_DAYS past the window."""
    reach = (window_end + timedelta(days=INDEX_LEAD_DAYS)).isoformat()
    for collected, path in snapshot_paths(root):
        if collected.date() <= after:
            continue
        if path not in cache:
            raw = path.read_bytes()
            rel = path.relative_to(root).as_posix()
            when = first_stamp(rel, sha(raw), stamps)
            cache[path] = (rel, json.loads(raw) if when and collected <= when else None)
        rel, data = cache[path]
        if data is None:
            continue
        asset = next((a for a in data.get("assets", []) if a.get("symbol") == symbol), None) or {}
        index = asset.get("distribution_index") or {}
        observed = index.get("observed_at")
        if (observed and datetime.fromisoformat(observed).date() > after and index.get("complete_ex_date_index")
                and index.get("coverage_end", "") >= reach):
            return rel, asset, index
    return None


def stock_cashflows(root, symbol, cik, cut, after, receipts, stamps, cache):
    """Pair a stock's declarations with the index over (cut, after], using the
    extraction rules registered before the cut."""
    registered = rules_for_cut(root, cut)
    if registered is None:
        return {"complete": False, "reason": "no extraction rules registered before the cut"}
    entry, rules = registered
    declared = stock_declarations(root, symbol, cik, after, receipts, stamps, entry["sha256"])
    if declared is None:
        return {"complete": False, "reason": "no stamped SEC declaration history observed after the margin"}
    found = stock_index(root, symbol, after, after, stamps, cache)
    if found is None:
        return {"complete": False, "reason": "no stamped ex-date index observed after the margin "
                                             f"reaching {INDEX_LEAD_DAYS} days past it"}
    rel, asset, index = found
    pairing = rules.match_events(index.get("records", []), declared[2].get("declarations", []), cut,
                                 after.isoformat(), asset.get("splits"), index.get("coverage_end"))
    return {"complete": pairing["complete"], "declarations": declared[1], "index": rel,
            "rules_version": entry["version"], "events": pairing["events"],
            "unmatched": pairing["unmatched"], "conflicts": pairing["conflicts"],
            "unindexed": pairing["unindexed"]}


def cashflows_ready(root, admission, stamps, today=None):
    """Stage 2: issuer distribution histories observed after the horizon end and
    stamped; for stocks, SEC declarations paired with the stamped ex-date index."""
    end, after = horizon_end(admission["cut"]), observe_after(admission["cut"])
    if (today or date.today()) <= after:
        return {"ready": False, "reason": f"weekday horizon ends {end.isoformat()}; "
                                          f"observations count after {after.isoformat()}"}
    missing, evidence, stocks, cache = [], {}, {}, {}
    receipts = stamped_receipts(root, stamps)
    assets = admission.get("held_assets") or {}
    for symbol in sorted(set(admission["held_symbols"]) | set(BENCHMARKS)):
        asset = assets.get(symbol) or {}
        if asset.get("type") == "stock":
            result = (stock_cashflows(root, symbol, asset["cik"], admission["cut"], after, receipts, stamps, cache)
                      if asset.get("cik") else {"complete": False, "reason": "no CIK in the archived market"})
            stocks[symbol] = result
            if result["complete"]:
                evidence[symbol] = {"declarations": result["declarations"], "index": result["index"]}
            else:
                missing.append(symbol)
            continue
        folder = root / HISTORIES / symbol
        for path in sorted(folder.glob("*.json")) if folder.exists() else []:
            data = json.loads(path.read_text(encoding="utf-8"))
            observed = datetime.fromisoformat(data["observed_at"]).date()
            rel = path.relative_to(root).as_posix()
            if observed > after and first_stamp(rel, sha(path.read_bytes()), stamps):
                evidence[symbol] = rel
                break
        for observed, rel, receipt in receipts if symbol not in evidence else ():
            fund = (receipt.get("funds") or {}).get(symbol) or {}
            pointer = fund.get("history", "")
            target = root / pointer
            if (observed.date() > after and pointer.startswith(f"{HISTORIES}/{symbol}/")
                    and ".." not in Path(pointer).parts and target.is_file()
                    and sha(target.read_bytes()) == fund.get("sha256")
                    and first_stamp(pointer, fund["sha256"], stamps)):
                evidence[symbol] = rel
                break
        if symbol not in evidence:
            missing.append(symbol)
    return {"ready": not missing, "missing_distribution_sources": missing, "horizon_end": end.isoformat(),
            "observe_after": after.isoformat(), "evidence": evidence, "stock_pairing": stocks}


def month_end_cut(year, month):
    """Cut the capture code takes for a month: its last session under NYSE Rule 7.2."""
    try:
        from .exchange_calendar import month_end_cut as cut
    except ImportError:
        from exchange_calendar import month_end_cut as cut
    return cut(year, month)


def month_ends(root=ROOT, now=None):
    """Registered months whose stamp deadline has passed, with what was recorded."""
    now = now or datetime.now(timezone.utc)
    first = date.fromisoformat(json.loads((root / CONTRACT).read_text(encoding="utf-8"))
                               ["sampling"]["first_possible_cut"])
    rows, year, month = [], first.year, first.month
    while True:
        cut = month_end_cut(year, month)
        deadline = earliest_open_utc(cut.isoformat())
        if deadline > now:
            return rows
        if cut >= first:
            name = cut.isoformat()
            if (root / CAPTURES / "origins" / f"{name}.json.gz").exists():
                status = "captured"
            elif (root / CAPTURES / "attempts" / f"{name}.json").exists():
                status = "blocked-attempt"
            else:
                status = "absent"
            rows.append({"month": name[:7], "cut": name,
                         "deadline_utc": deadline.isoformat(), "status": status})
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def latest_receipts(root=ROOT):
    """Observation time of the newest receipt per audit-only source, so a
    collector that stopped working shows up before any horizon ends."""
    base = root / RECEIPTS
    out = {}
    for folder in sorted(p for p in base.iterdir() if p.is_dir()) if base.exists() else []:
        names = sorted(folder.glob("*.json"))
        if names:
            out[folder.name] = json.loads(names[-1].read_text(encoding="utf-8"))["observed_at"]
    return out


def audit(root=ROOT, today=None, now=None):
    stamps = token_times(root)
    base = root / CAPTURES / "origins"
    origins = sorted(base.glob("*.json.gz")) if base.exists() else []
    rows = []
    for path in origins:
        row = admit_origin(root, path.relative_to(root).as_posix(), stamps)
        if row["admitted"]:
            row["cashflows"] = cashflows_ready(root, row, stamps, today)
        rows.append(row)
    months = month_ends(root, now)
    amendment = root / AMENDMENT if (root / AMENDMENT).exists() else ROOT / AMENDMENT
    registry = json.loads(amendment.read_text(encoding="utf-8")).get("rules_registry", []) \
        if amendment.exists() else []
    conflicts = rules_registration_conflicts(registry, [r["cut"] for r in rows if r.get("cut")])
    record = json.loads((root / ACTIVATION).read_text(encoding="utf-8")) if (root / ACTIVATION).exists() else None
    activation = {key: record[key] for key in ("recorded_day_utc", "first_eligible_cut")} if record else None
    return {"schema": "v3-origin-admission-v2", "origins": len(rows), "admitted": sum(r["admitted"] for r in rows),
            "activation": activation, "rows": rows, "month_ends": months,
            "absent_months": [m["month"] for m in months if m["status"] == "absent"],
            "latest_distribution_receipts": latest_receipts(root),
            "rules_registration_conflicts": [{"cut": c, "version": v} for c, v in conflicts],
            "scores_read": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print(json.dumps(audit(), indent=1))


if __name__ == "__main__":
    main()
