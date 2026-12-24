"""Register H0.3 future full-engine cohort without promoting past or signal-only data."""
import argparse
from datetime import date, datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess

try:
    from .capture_cohort import ENTRIES as CAPTURE_ENTRIES, capture_modules, cohort_path
    from .exchange_calendar import month_end_session
except ImportError:
    from capture_cohort import ENTRIES as CAPTURE_ENTRIES, capture_modules, cohort_path
    from exchange_calendar import month_end_session

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = "docs/protocolo-confirmacion-integral-v2.json"
ORIGINS = "data/confirmatory/full-engine-v2/origins"
SIGNALS = "dist/data/signal-validation.json"
HEX = re.compile(r"^[a-f0-9]{64}$")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def utc(value, label):
    require(isinstance(value, str), "Missing " + label)
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("Invalid timestamp for " + label) from error
    require(result.tzinfo is not None and result.utcoffset() is not None,
            "Timezone required for " + label)
    return result.astimezone(timezone.utc)


def iso_day(value, label):
    require(isinstance(value, str), "Missing date for " + label)
    try:
        d = date.fromisoformat(value)
    except ValueError as error:
        raise ValueError("Invalid date for " + label) from error
    require(d.isoformat() == value, "Noncanonical date for " + label)
    return d


NEW_YORK = ZoneInfo("America/New_York")


def next_weekday(day):
    """Conservative next session: the next weekday, never an exchange calendar."""
    return next(d for i in range(1, 5) if (d := day + timedelta(days=i)).weekday() < 5)


def within_post_close_window(day, instant):
    """Window of a monthly issue or blocked attempt, shared with the daily
    seal: at or after the cut's 16:00 New York close and before the next
    weekday's 09:30 New York open. A holiday on that weekday only shortens
    the window."""
    following = next_weekday(day)
    close = datetime(day.year, day.month, day.day, 16, 0, tzinfo=NEW_YORK)
    opening = datetime(following.year, following.month, following.day, 9, 30,
                       tzinfo=NEW_YORK)
    return close <= instant < opening


def on_cut_evening(day, instant):
    """Market capture of an origin: after the close on the cut's own New York
    date. The reference request dates its information by the New York day of
    collection, and the cohort requires that day to be the cut."""
    local = instant.astimezone(NEW_YORK)
    return local.date() == day and local.hour >= 16


def read_contract(root=ROOT):
    root = Path(root)
    reg = json.loads((root / CONTRACT).read_bytes())
    parent = reg["predecessor"]
    require(parent["path"] == "docs/protocolo-replay-integral-v1.json" and
            HEX.fullmatch(parent["sha256"]) and
            sha((root / parent["path"]).read_bytes()) == parent["sha256"],
            "Original v1 protocol SHA256 differs from preregistered evidence")
    return reg, json.loads((root / parent["path"]).read_bytes())


def check_contract(reg, v1):
    require(reg.get("schema") == "full-engine-prospective-registration-v2" and
            reg.get("status") == "registered-methodology-inactive-confirmatory-inference" and
            reg.get("baseline_engine_commit") ==
            "0cbf5cefa7c17700a17b75568c6a80e83e56123f",
            "Registration scope or source freeze changed")
    require(v1["protocol"] == "full-engine-evaluation-v1" and
            v1["sample_role"] == "previously-inspected-development-history" and
            v1["independent_holdout"]["registered"] is False and
            len(v1["expected_cuts"]) == 48,
            "Inspected history was reclassified as independent")
    s = reg["sampling"]
    require(reg["registration_day_utc"] == "2026-11-08" and
            iso_day(s["first_possible_cut"], "earliest cut") >
            iso_day(reg["registration_day_utc"], "registration") and
            s["first_month"] == s["first_possible_cut"][:7] == "2026-11" and
            s["origin_frequency"] == "monthly" and
            s["minimum_mature_eligible_months"] >= 96 and
            s["minimum_contiguous_months_for_largest_block"] >= 96 and
            s["horizons_sessions"] == v1["horizons_sessions"] and
            s["exclude_previously_examined"] is True and
            s["no_outcome_driven_selection"] is True and
            s["retain_absent_months"] is True and
            s["exclude_missing_from_numerator_without_replacing_with_cash"] is True,
            "Prospective origin cutoff or 96-month sampling minimum was reduced")
    family = [{"id": f"{p}:{h}", "parent": p, "horizon_sessions": h}
              for p in ("return_mse", "ranking_ic") for h in (21, 63, 252)]
    family.append({"id": "net_economic_value:21", "parent": "net_economic_value",
                   "horizon_sessions": 21})
    require(reg["primary_tests"] == family and
            [r["id"] for r in v1["primary_tests"]] ==
            ["return_mse", "ranking_ic", "net_economic_value"],
            "The seven registered primary tests changed")
    m = reg["multiplicity"]
    require(m["method"] == v1["multiple_testing"]["method"] == "Holm step-down" and
            m["alpha"] == v1["multiple_testing"]["familywise_alpha"] == 0.05 and
            m["direction"] == v1["multiple_testing"]["direction"] and
            m["missing_primary_p_value"] == 1,
            "Registered multiplicity was relaxed")
    b = reg["bootstrap"]
    old = v1["uncertainty"]
    require(b["method"] == old["method"] and
            b["block_lengths_months"] == old["block_lengths_months"] == [12, 24] and
            b["draws"] == old["draws"] and
            b["seed"] == old["seed"] and
            b["interval"] == old["interval"] and
            b["minimum_complete_blocks"] == 4,
            "Registered block inference rule changed")
    fixed = reg["fixed_cohort"]
    require(reg["forecast_target"] == v1["forecast_target"] and
            fixed["engine_version"] == "0.35.0" and
            fixed["price_kernel_version"] == "1.0.0" and
            fixed["restart_incompatible_changes"] is True and
            fixed["never_pool_code_or_source_cohorts"] is True and
            reg["admission"]["no_pre_registration_forecasts"] is True and
            reg["admission"]["first_git_publication_verified"] is True and
            reg["admission"]["full_engine_decision_and_order_required"] is True,
            "Model/publishing eligibility requirements were weakened")
    effects = reg["economic_effect_thresholds"]
    require(effects["status"] == "unjustified-power-not-established" and
            all(effects[k] is None for k in ("return_mse", "ranking_ic",
                                            "net_economic_value")),
            "Unjustified minimum economic effect was presented as registered")
    active = reg["activation"]
    require(active["registration_recorded"] is True and
            active["confirmatory_collection_open"] is False and
            active["formal_inference_enabled"] is False and
            len(active["blockers"]) == 4 and
            reg["other_evidence"]["historical_development_origins"] == 48 and
            reg["other_evidence"]["existing_signal_protocol"] ==
            "monthly-complete-stock-signal-v1",
            "Confirmatory cohort was silently activated")
    return True


def candidate_preflight(origin, reg):
    """Validate recorded metadata only. Never certify original vendor captures."""
    require(origin.get("schema") == "full-engine-first-capture-v2" and
            origin.get("study") == reg["schema"] and
            origin.get("role") == "new-full-engine-only",
            "Signal-only or retrospective origin submitted as full-engine")
    cut = iso_day(origin.get("cut"), "decision")
    require(cut >= iso_day(reg["sampling"]["first_possible_cut"], "study boundary") and
            origin.get("month") == cut.isoformat()[:7],
            "Origin precedes registration or month differs")
    issued = utc(origin.get("issued_at"), "issuance")
    retrieved = utc(origin.get("market_collected_at"), "source capture")
    require(issued >= retrieved and issued.date() >= cut,
            "Source/issuance clock is inconsistent")
    require(origin.get("engine_version") == reg["fixed_cohort"]["engine_version"] and
            origin.get("price_kernel_version") ==
            reg["fixed_cohort"]["price_kernel_version"],
            "Unregistered model/kernel cohort")
    hashes = origin.get("evidence", {})
    require(isinstance(hashes, dict) and all(HEX.fullmatch(hashes.get(k, ""))
            for k in ("market_sha256", "inputs_sha256", "model_sha256",
                      "policy_sha256", "risk_calibration_sha256", "forecast_sha256",
                      "signals_sha256")),
            "Incomplete frozen input or model hashes")
    require(iso_day(origin.get("calibration_end"), "calibration end") <= cut,
            "Future risk calibration in historical forecast")
    runtime = origin.get("runtime")
    require(isinstance(runtime, dict) and set(runtime) == {"node", "v8", "platform", "arch"} and
            re.fullmatch(r"v\d+\.\d+\.\d+", str(runtime["node"])) is not None and
            all(isinstance(runtime[k], str) and runtime[k] for k in ("v8", "platform", "arch")),
            "Capture runtime (Node, V8, platform, architecture) is not recorded")
    require(origin.get("horizons_sessions") == reg["sampling"]["horizons_sessions"] and
            origin.get("optimizer_executed") is True and
            origin.get("orders_recorded") is True,
            "Full-engine forecast or orders not captured")
    require(all(origin.get(k) is None for k in
                ("realized_returns", "scoring", "future_outcomes")),
            "Realized outcomes were inserted into the original forecast")
    return {"cut": str(cut), "month": origin["month"],
            "metadata_verified": True,
            "causal_source_certification": False,
            "confirmatory_eligible": False}


STOCK_SIGNALS_SCHEMA = "full-engine-stock-signals-v1"
STOCK_SIGNAL_FIELDS = {"symbol", "sector", "eligible", "exclusion", "fundamental", "expected_return",
                       "filed_eps", "price", "price_date", "earnings_yield", "scored"}


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_stock_signals(origin, proposal):
    """Both ranking_ic:21 scores of every stock, sealed with the proposal (v3 amendment, 24-dic-2026).

    A sealed set must agree with the proposal: the same exclusions, and every simulated
    stock keeps the expected return it was simulated with. An unavailable set states its
    reason; that month of ranking_ic:21 is then blocked, never recomputed.
    """
    signals = json.loads(origin["stock_signals_json"])
    require(isinstance(signals, dict) and signals.get("schema") == STOCK_SIGNALS_SCHEMA and
            signals.get("cut") == origin["cut"] and isinstance(signals.get("rows"), list),
            "Stock signals are missing or belong to another cut")
    if signals.get("status") == "unavailable":
        require(signals["rows"] == [] and isinstance(signals.get("reason"), str) and
                signals["reason"] != "",
                "Unavailable stock signals must state their reason and carry no rows")
        return {"status": "unavailable", "reason": signals["reason"]}
    require(signals.get("status") == "sealed" and signals.get("information_as_of") == origin["cut"],
            "Unknown stock signals status or information date")
    rows = signals["rows"]
    require(all(isinstance(r, dict) and set(r) == STOCK_SIGNAL_FIELDS for r in rows),
            "Malformed stock signal row")
    symbols = [r["symbol"] for r in rows]
    require(all(isinstance(x, str) and x for x in symbols) and symbols == sorted(set(symbols)),
            "Stock signal rows are not unique and sorted by symbol")
    for r in rows:
        require(all(isinstance(r[k], bool) for k in ("eligible", "fundamental", "scored")) and
                (r["exclusion"] is None) == r["eligible"],
                "Eligibility and exclusion reason disagree")
        ey = r["earnings_yield"]
        require(ey is None or (finite(r["filed_eps"]) and finite(r["price"]) and r["price"] > 0 and
                               ey == r["filed_eps"] / r["price"]),
                "Earnings yield is not filed EPS over the cut price")
        require((r["expected_return"] is not None) == r["fundamental"] and
                (r["expected_return"] is None or finite(r["expected_return"])),
                "Expected return recorded without a fundamental anchor")
        require(r["scored"] == (r["eligible"] and r["fundamental"] and finite(ey)) and
                (not r["eligible"] or r["price_date"] == origin["cut"]),
                "Scored flag or price date disagrees with the row")
    by = {r["symbol"]: r for r in rows}
    excluded = {e.get("symbol") for e in proposal.get("excluded", [])} & set(by)
    require(all(r["eligible"] != (r["symbol"] in excluded) for r in rows),
            "Eligible stocks differ from the exclusions recorded in the proposal")
    simulated = [a for a in proposal.get("model_inputs", {}).get("anchors", []) if a.get("kind") == "stock"]
    require(simulated != [] and all(a.get("symbol") in by and by[a["symbol"]]["eligible"] and
                                    by[a["symbol"]]["expected_return"] == a.get("annual")
                                    for a in simulated),
            "Sealed stock signals differ from the anchors the proposal simulated")
    counts = {"stocks": len(rows), "eligible": sum(r["eligible"] for r in rows),
              "scored": sum(r["scored"] for r in rows), "simulated": len(simulated)}
    require(all(signals.get(k) == v for k, v in counts.items()),
            "Stock signal counts disagree with the rows")
    return {"status": "sealed", **counts}


def validate_capture_archives(root, origin):
    """Audit original compressed inputs and serialized proposal/policy bytes."""
    root = Path(root)
    cut = origin["cut"]
    base = root / "data/confirmatory/full-engine-v2"
    expected_market = "inputs/" + cut + ".market.json.gz"
    expected_vol = "inputs/" + cut + ".volatility.json.gz"
    require(origin.get("input_market_archive") == expected_market and
            origin.get("input_volatility_archive") == expected_vol,
            "Original input archives differ from registered first-capture cut")
    evidence = origin["evidence"]
    for field, archive in (("market_sha256", expected_market),
                           ("risk_calibration_sha256", expected_vol)):
        path = base / archive
        require(path.is_file() and path.stat().st_size < 100_000_000,
                "Missing or oversized original source archive")
        raw = gzip.decompress(path.read_bytes())
        require(sha(raw) == evidence[field],
                "Archived original input bytes differ from recorded SHA256")
        obj = json.loads(raw)
        if field == "market_sha256":
            require(obj.get("price_as_of") == cut and
                    obj.get("generated_at") == origin["market_collected_at"] and
                    any(a.get("symbol") == "SPY" and a.get("price_date") == cut and
                        a.get("history", [])[-1].get("date") == cut
                        for a in obj.get("assets", []) if a.get("history")),
                    "Original market lacks the matching observed session")
            require(all(row.get("date", "") <= cut
                        for asset in obj["assets"] for row in asset.get("history", [])),
                    "Original market contains a future price")
        else:
            require(obj.get("as_of") == cut and
                    obj.get("source_market_generated_at") == origin["market_collected_at"],
                    "Original risk calibration and market timestamps differ")

    serialized = (
        ("inputs_sha256", "input_manifest_json"),
        ("model_sha256", "source_hashes_json"),
        ("policy_sha256", "policy_json"),
        ("forecast_sha256", "proposal_json"),
        ("signals_sha256", "stock_signals_json"),
    )
    for digest_field, key in serialized:
        value = origin.get(key)
        require(isinstance(value, str) and
                sha(value.encode("utf-8")) == evidence[digest_field],
                "Frozen serialized " + key + " hash mismatch")
    metadata = json.loads(origin["input_manifest_json"])
    require(metadata == {
        "cut": cut,
        "market_archive": expected_market,
        "volatility_archive": expected_vol,
        "market_sha256": evidence["market_sha256"],
        "volatility_sha256": evidence["risk_calibration_sha256"],
        "market_collected_at": origin["market_collected_at"],
        "original_capture_only": True,
    }, "First-capture inputs manifest disagrees with archived bytes")
    request = json.loads(origin["policy_json"])
    settings = request["settings"]
    require(settings["asOf"] == settings["informationAsOf"] == cut and
            settings["seed"] == 20261024 and
            settings["account"]["enabled"] is False,
            "Frozen reference request contains future information or personal positions")
    proposal = json.loads(origin["proposal_json"])
    require(proposal["as_of"] == proposal["information_as_of"] ==
            proposal["calibration_end"] == cut and
            proposal["model_version"] == origin["engine_version"] and
            proposal["status"] == origin["status"] != "no_feasible" and
            proposal["settings"]["informationAsOf"] == cut and
            isinstance(proposal.get("positions"), list) and
            isinstance(proposal.get("trade_plan"), dict),
            "Original full-engine proposal is incomplete or from a different cut")
    validate_stock_signals(origin, proposal)
    sources = json.loads(origin["source_hashes_json"])
    # Since 24-dic-2026 the source map lists the modules the capture loads
    # (capture_cohort.py); verify_published_sources checks it is exactly those.
    require(isinstance(sources, dict) and set(CAPTURE_ENTRIES) <= set(sources),
            "Incomplete original source tree manifest")
    for path, digest in sources.items():
        require(cohort_path(path) and HEX.fullmatch(digest) is not None,
                "Source tree contains invalid paths or hashes")
    day = iso_day(cut, "decision cut")
    require(month_end_session(day), "Not the last exchange session of its month")
    require(all(origin.get(field) is False for field in
                ("original_price_vintages_certified", "source_publication_certified",
                 "account_cashflows_certified", "full_engine_confirmatory_eligible",
                 "production_eligible")),
            "Candidate was falsely promoted to certified")
    require(origin.get("predictive_validation") == "not-established",
            "Predictive skill asserted in first-capture evidence")
    require(on_cut_evening(day, utc(origin["market_collected_at"], "market capture")),
            "Original market capture was not collected after the close on the cut evening")
    require(within_post_close_window(day, utc(origin["issued_at"], "issuance")),
            "Original issuance was outside the post-close window before the next session")
    return sources


def verify_published_sources(root, commit, hashes):
    """Compare source modules in the actual first-publication Git tree.

    The map must list exactly the modules the capture loads in that tree, so a
    loaded module missing from the map, or an extra one, fails.
    """
    def show(path):
        try:
            return subprocess.check_output(
                ["git", "show", commit + ":" + path], cwd=root,
                stderr=subprocess.DEVNULL)
        except subprocess.CalledProcessError as error:
            raise ValueError("Source module missing from first forecast publication: " + path) from error

    loaded = capture_modules(lambda path: show(path).decode("utf-8"))
    require(loaded == sorted(hashes),
            "Source map differs from the modules the published capture loads")
    for path, digest in hashes.items():
        require(sha(show(path)) == digest,
                "Published code differs from source hash: " + path)


def assert_published_before_next_open(cut, issued_at, published_at):
    """Conservative weekday gate; no claim of a certified exchange calendar."""
    first_weekday = next_weekday(iso_day(cut, "decision cut"))
    next_open = datetime(first_weekday.year, first_weekday.month,
                         first_weekday.day, 9, 30, tzinfo=NEW_YORK)
    published = utc(published_at, "first publication")
    issued = utc(issued_at, "issuance")
    require(published >= issued, "First publication predates the forecast issuance")
    require(published < next_open.astimezone(timezone.utc) and
            issued < next_open.astimezone(timezone.utc),
            "First publication arrived after the earliest next-session open")
    return True


def first_publication(root, path, raw):
    """Use the actual first Git add and original bytes, not a claimed commit time."""
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root,
                                       stderr=subprocess.DEVNULL).decode().strip()
    try:
        require(git("rev-parse", "--is-shallow-repository") == "false",
                "Unshallow Git history required to audit first publication")
        rel = path.relative_to(root).as_posix()
        commits = git("log", "--reverse", "--diff-filter=A", "--format=%H", "--", rel)
        require(bool(commits), "First-add commit is unavailable")
        commit = commits.splitlines()[0]
        first = subprocess.check_output(["git", "show", commit + ":" + rel],
                                        cwd=root, stderr=subprocess.DEVNULL)
        require(sha(first) == sha(raw), "Published forecast was replaced")
        return {"verified": True, "commit": commit, "at": git("show", "-s",
                "--format=%cI", commit), "original_sha256": sha(raw)}
    except subprocess.CalledProcessError as error:
        raise ValueError("Missing verifiable forecast publication") from error



BLOCKED_ATTEMPTS = "data/confirmatory/full-engine-v2/attempts"


def inspect_blocked_attempt_archives(root=ROOT):
    """Inspect missed monthly first captures without creating eligible origins."""
    base = Path(root) / BLOCKED_ATTEMPTS
    records = []
    for path in sorted(base.glob("*.json")):
        record = json.loads(path.read_bytes())
        cut = record.get("cut")
        day = iso_day(cut, "blocked attempt cut")
        require(day >= date(2026, 11, 9) and month_end_session(day),
                "Blocked attempt is outside the original prospective month-end")
        require(path.name == cut + ".json" and
                record.get("schema") ==
                "full-engine-first-capture-blocked-attempt-v1" and
                record.get("month") == cut[:7] and
                record.get("stage") in
                ("daily-origin-seal", "monthly-full-engine-capture") and
                isinstance(record.get("reason"), str) and
                0 < len(record["reason"]) <= 500 and
                not any(ord(char) in (10, 13) for char in record["reason"]),
                "Blocked capture metadata is malformed")
        require(record.get("original_full_engine_forecast_created") is False and
                record.get("full_engine_confirmatory_eligible") is False and
                record.get("eligible_full_engine_cuts_added") == 0 and
                record.get("future_outcomes") is None and
                record.get("predictive_validation") == "not-established",
                "Blocked attempt must not be classified as valid evidence")
        issued, captured = (utc(record[key], key) for key in
                            ("issued_at", "market_collected_at"))
        for instant in (issued, captured):
            require(within_post_close_window(day, instant),
                    "Blocked attempt is not an original NY post-close observation "
                    "before the next session")
        require(captured <= issued, "Blocked attempt precedes market capture")
        raw = {}
        for kind, expected_path in (
            ("market", f"attempts/inputs/{cut}.market.json.gz"),
            ("volatility", f"attempts/inputs/{cut}.volatility.json.gz"),
        ):
            name = record.get(f"{kind}_archive")
            require(name == expected_path, "Blocked attempt archive path changed")
            archive = base.parent / name
            with gzip.open(archive, "rb") as source:
                original = source.read(64 * 1024 * 1024 + 1)
            require(len(original) <= 64 * 1024 * 1024 and
                    sha(original) == record.get(f"{kind}_sha256"),
                    "Blocked attempt original archive hash mismatch")
            raw[kind] = json.loads(original)
        require(raw["market"].get("price_as_of") == cut and
                raw["market"].get("generated_at") ==
                record["market_collected_at"],
                "Blocked attempt market bytes do not match the original cut")
        records.append({"cut": cut, "path": path,
                        "source_hashes_verified": True,
                        "first_capture_forecast": False})
    return records


def inspect(root=ROOT):
    root = Path(root)
    reg, old = read_contract(root)
    check_contract(reg, old)
    folder = root / ORIGINS
    rows = []
    months = set()
    for path in sorted(folder.glob("*.json.gz")):
        raw = path.read_bytes()
        require(len(raw) < 100_000_000, "Archived original exceeds size limit")
        record = json.loads(gzip.decompress(raw))
        require(path.name == record.get("cut", "") + ".json.gz",
                "First-capture file name differs from its date")
        current = candidate_preflight(record, reg)
        sources = validate_capture_archives(root, record)
        require(current["month"] not in months,
                "Duplicate full-engine first capture in monthly cohort")
        months.add(current["month"])
        published = first_publication(root, path, raw)
        verify_published_sources(root, published["commit"], sources)
        assert_published_before_next_open(
            record["cut"], record["issued_at"], published["at"])
        require(utc(published["at"], "publication").date() >=
                iso_day(reg["sampling"]["first_possible_cut"], "first possible cut"),
                "Original forecast was not first published within study")
        rows.append({**current, "first_publication": published,
                     "stock_signals": validate_stock_signals(record, json.loads(record["proposal_json"]))})
    blocked_attempts = inspect_blocked_attempt_archives(root)
    for attempt in blocked_attempts:
        raw = attempt["path"].read_bytes()
        published = first_publication(root, attempt["path"], raw)
        assert_published_before_next_open(
            attempt["cut"],
            json.loads(raw)["issued_at"], published["at"])
    signals = json.loads((root / SIGNALS).read_bytes())
    require(signals["protocol"] == reg["other_evidence"]["existing_signal_protocol"] and
            signals["predictive_validation"] == "not-established" and
            signals["sealed"] == sum(c["sealed"] for c in signals["cohorts"].values()),
            "Previously sealed stock signals were changed or promoted")
    return {
        "study": reg["schema"], "state": reg["status"],
        "first_possible_cut": reg["sampling"]["first_possible_cut"],
        "prior_development_cuts_excluded": len(old["expected_cuts"]),
        "prior_signal_seals_excluded": signals["sealed"],
        "separate_signal_cohorts": len(signals["cohorts"]),
        "new_full_engine_files_inspected": len(rows),
        "new_file_evidence": rows,
        "blocked_month_end_capture_attempts": len(blocked_attempts),
        "blocked_attempts_never_counted_as_origins": True,
        "causally_certified_full_engine_origins": 0,
        "eligible_mature_months": 0,
        "minimum_eligible_mature_months": reg["sampling"]["minimum_mature_eligible_months"],
        "minimum_economic_effects_registered": False,
        "formal_inference_allowed": False,
        "predictive_validation": "not-established",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.parse_args(argv)
    result = inspect()
    print(json.dumps({k:v for k,v in result.items() if k != "new_file_evidence"},
                     sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
