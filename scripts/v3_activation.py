"""Dated activation record of the v3 confirmatory cohort.

The frozen v3 contract opens collection only once its two remaining blockers
are verified and recorded by a dated commit; the first eligible origin is the
first monthly cut after that commit. Its registration-day text (15-nov-2026)
reads the blockers per origin: the first is met by the first monthly capture
admitted at stage 1 of scripts/v3_admission.py (hashes reproduced, two RFC 3161
authorities before the next possible open); for the second, the inputs of each
prospective origin are the ones the engine captured and sealed (stage 1), and
its account cash flows are checked at stage 2 after the 21-session horizon. The
formal activation is a dated commit recording the first admitted capture.

`record` writes RECORD once, only when a capture is admitted. The first
eligible cut is the first month-end cut (exchange_calendar.month_end_cut) after
the recording day; a cut on that day does not count. `verify` rebuilds the
record from the archived bytes and stamps and compares it field by field; it
requires an RFC 3161 stamp of the record itself before the close of its first
eligible cut, since a commit date is set by whoever commits. It also compares
the code that captures would hash now with the code of the activated capture:
the inherited fixed cohort never pools source cohorts, so any change to those
files starts a different cohort. Interface-only modules (interface_only) are not
among them since 24-dic-2026, before the first capture. With no record the
cohort stays closed and verify only reports that. Nothing here reads returns or
scores.
"""
import argparse
import gzip
import hashlib
import json
import os
import sys
from datetime import date, datetime, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

try:
    from . import v3_admission as va
    from .exchange_calendar import month_end_cut
except ImportError:
    import v3_admission as va
    from exchange_calendar import month_end_cut

ROOT = Path(__file__).resolve().parents[1]
RECORD = "data/confirmatory/v3-activation.json"
SCHEMA = "v3-activation-record-v1"
CONTRACT = "docs/protocolo-confirmacion-integral-v3.json"
CONTRACT_SHA256 = "6ee1533b27c8d990fdf64b0b328b8aae19287dfea328797a4b3f9301203d092e"
NEW_YORK = ZoneInfo("America/New_York")
# Files whose hashes a capture records (sourceHashMap in capture_full_engine_origin.mjs).
COHORT_SCRIPTS = ("scripts/seal_forecast.mjs", "scripts/capture_full_engine_origin.mjs")
COHORT_TREE = "dist/assets/js"


def interface_only(path):
    """Interface-only modules (ui/** and app.mjs, as the CI path filters split them). The capture
    never loads them, so they are outside the code cohort (owner decision, 24-dic-2026); interfaceOnly
    in capture_full_engine_origin.mjs is the same rule."""
    return path.startswith(COHORT_TREE + "/ui/") or path == COHORT_TREE + "/app.mjs"
BLOCKERS = {
    "publish original full-engine forecasts with independently verifiable first capture":
        "verified by the stage-1 admission of the first admitted capture",
    "verify all required original source vintages, model fits, holdings and cash flows":
        "verified per origin as registered on 15-nov-2026: inputs captured by the engine after the close and "
        "stamped before the next possible open at stage 1; account cash flows from issuer sources observed and "
        "stamped after the 21-session horizon at stage 2, where an origin without them stays without verified "
        "cash flows",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def first_eligible_cut(recorded_day):
    """First month-end cut after the recording day."""
    year, month = recorded_day.year, recorded_day.month
    while True:
        cut = month_end_cut(year, month)
        if cut > recorded_day:
            return cut
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def close_utc(cut):
    """16:00 New York on the cut day, in UTC."""
    return datetime.combine(cut, time(16, 0), NEW_YORK).astimezone(timezone.utc)


def tree_source_hashes(root=ROOT):
    """The map capture_full_engine_origin.mjs sourceHashMap would record now."""
    tracked = list(COHORT_SCRIPTS)

    def walk(folder):
        with os.scandir(root / folder) as entries:
            for entry in entries:
                child = f"{folder}/{entry.name}"
                if entry.is_dir(follow_symlinks=False):
                    walk(child)
                elif entry.is_file(follow_symlinks=False) and child.endswith(".mjs") and not interface_only(child):
                    tracked.append(child)

    walk(COHORT_TREE)
    return {path: sha((root / path).read_bytes()) for path in sorted(tracked)}


def admitted_captures(root, stamps):
    base = root / va.CAPTURES / "origins"
    rows = [va.admit_origin(root, path.relative_to(root).as_posix(), stamps)
            for path in (sorted(base.glob("*.json.gz")) if base.exists() else [])]
    return [row for row in rows if row["admitted"]]


def build(root, recorded_day, stamps):
    """The record for a recording day, from the archived bytes and stamps alone."""
    contract = root / CONTRACT
    if not contract.exists() or sha(contract.read_bytes()) != CONTRACT_SHA256:
        raise ValueError("the frozen v3 contract is missing or changed")
    admitted = admitted_captures(root, stamps)
    if not admitted:
        raise ValueError("no monthly capture is admitted at stage 1; the cohort stays closed")
    first = admitted[0]
    signed = max(datetime.fromisoformat(t) for t in first["stamped_utc"].values())
    if recorded_day < signed.date():
        raise ValueError("the recording day precedes the stamps that admit the capture")
    raw = (root / first["origin"]).read_bytes()
    capture = json.loads(gzip.decompress(raw))
    inputs = {f"{va.CAPTURES}/{capture[key]}": sha((root / va.CAPTURES / capture[key]).read_bytes())
              for key in ("input_market_archive", "input_volatility_archive")}
    sources = json.loads(capture["source_hashes_json"])
    eligible = first_eligible_cut(recorded_day)
    return {
        "schema": SCHEMA,
        "contract": {"path": CONTRACT, "sha256": CONTRACT_SHA256},
        "recorded_day_utc": recorded_day.isoformat(),
        "first_admitted_capture": {
            "cut": first["cut"], "origin": first["origin"], "origin_sha256": sha(raw), "inputs": inputs,
            "stamped_utc": first["stamped_utc"], "deadline_utc": first["deadline_utc"],
            "forecast_sha256": capture["evidence"]["forecast_sha256"], "held_symbols": first["held_symbols"],
            "stage2_observations_count_after": va.observe_after(first["cut"]).isoformat(),
            "confirmatory_eligible": False,
        },
        "blockers": BLOCKERS,
        "code_cohort": {"model_sha256": capture["evidence"]["model_sha256"], "source_files": len(sources),
                        "engine_version": capture.get("engine_version"),
                        "price_kernel_version": capture.get("price_kernel_version"),
                        "reference_id": capture.get("reference_id")},
        "first_eligible_cut": eligible.isoformat(),
        "first_eligible_close_utc": close_utc(eligible).isoformat(),
        "eligibility_rule": "an origin is eligible when its cut is the month-end cut of a month on or after "
                            "first_eligible_cut, it is admitted at stage 1, its code cohort is model_sha256, and "
                            "its cash flows pass stage 2; months without one are retained as absent",
        "confirmatory_collection_open": True,
        "formal_inference_enabled": False,
        "outcomes_read": 0,
        "post_hoc_changes_permitted": False,
    }


def record(root=ROOT, recorded_day=None, stamps=None, dry_run=False):
    path = root / RECORD
    if path.exists():
        raise ValueError("an activation record already exists and is never rewritten")
    result = build(root, recorded_day or datetime.now(timezone.utc).date(),
                   va.token_times(root) if stamps is None else stamps)
    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    return result


def cohort_changes(root, capture_sources, tree):
    current = tree_source_hashes(root) if tree is None else tree
    return sorted(path for path in set(capture_sources) | set(current)
                  if not interface_only(path) and capture_sources.get(path) != current.get(path))


def verify(root=ROOT, stamps=None, now=None, tree=None):
    path = root / RECORD
    if not path.exists():
        return {"activated": False, "confirmatory_collection_open": False}
    raw = path.read_bytes()
    stored = json.loads(raw)
    stamps = va.token_times(root) if stamps is None else stamps
    rebuilt = build(root, date.fromisoformat(stored["recorded_day_utc"]), stamps)
    differing = sorted(key for key in set(stored) | set(rebuilt) if stored.get(key) != rebuilt.get(key))
    if differing:
        raise ValueError(f"the activation record does not reproduce: {', '.join(differing)}")
    now = now or datetime.now(timezone.utc)
    deadline = datetime.fromisoformat(stored["first_eligible_close_utc"])
    stamped = va.first_stamp(RECORD, sha(raw), stamps)
    if stamped is not None and stamped > deadline:
        stamped = None
    if stamped is None and now >= deadline:
        raise ValueError("the activation record has no stamp before the close of its first eligible cut")
    capture = json.loads(gzip.decompress((root / stored["first_admitted_capture"]["origin"]).read_bytes()))
    changed = cohort_changes(root, json.loads(capture["source_hashes_json"]), tree)
    if changed:
        raise ValueError("files of the activated code cohort changed, so captures would start another cohort: "
                         + ", ".join(changed))
    return {"activated": True, "confirmatory_collection_open": True,
            "first_eligible_cut": stored["first_eligible_cut"],
            "record_stamped_utc": stamped.isoformat() if stamped else None,
            "code_cohort_unchanged": True}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("record", "verify"))
    parser.add_argument("--day", help="recording day (UTC), default today; record only")
    parser.add_argument("--dry-run", action="store_true", help="print the record without writing it")
    options = parser.parse_args(argv)
    try:
        if options.command == "record":
            result = record(recorded_day=date.fromisoformat(options.day) if options.day else None,
                            dry_run=options.dry_run)
        else:
            result = verify()
    except ValueError as error:
        print(f"v3 activation: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
