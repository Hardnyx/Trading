"""Decide whether the latest weekday close still needs a market refresh.

Scheduled GitHub runs of this repository have started 3 to 23 hours late
(docs/ci-ejecucion-selectiva.md). The daily prospective seals (proposal, risk
and simulator) need the market collected after a close and issued before the
next weekday's 09:30 New York open; the 23:30 UTC refresh cron missed that
window for the closes of 1 and 2 December 2026. The November 2026 monthly
full-engine origin was lost the same way. A monthly origin also needs the
market collected on the cut's own New York date (the reference request dates
its information by the New York day of collection and the cohort requires the
cut) and, for v3 admission, an RFC 3161 stamp before the next weekday at
13:30 UTC.

This script reads the clock, the latest published market snapshot and the
sealed files, and answers one question: should the workflow dispatch the
market refresh now? It writes no evidence and never fills a missed close.
For the latest weekday close it dispatches while nothing is sealed for that
close and no refresh has collected that session, until shortly before the
next open. A refresh that fails before committing leaves the snapshot
unchanged and is dispatched again by a later run inside the same window. A
refresh collected after the close whose modal price date is still the previous
session (an exchange holiday, or a provider that has not published the close)
is retried while the NYSE Rule 7.2 calendar (scripts/exchange_calendar.py)
says the weekday had a session, until shortly before the next open: Yahoo
published the 22-dic-2026 close after two evening collections, and the earlier
rule, which took a session still missing four hours after the close for a
holiday, gave up on it. A weekday the calendar lists as closed is never
dispatched.

On the last weekday of a month, until 23:00 New York on the cut day, a
dispatched refresh can still collect a cut-evening market for the monthly
origin. Later it can only seal the daily forecast and leave a blocked-attempt
receipt for the month; the output says which.

It also answers a second question: does the month-end capture or receipt
still lack an RFC 3161 stamp before the v3 deadline? Stamps normally follow
the refresh through the fund review and signal ledger; if that chain does not
run, or two authorities did not sign, the workflow dispatches the timestamp
workflow directly. Stamping never changes the evidence it covers.

A refresh dispatched with the workflow token starts none of its workflow_run
successors (refresh 49537625278, 15 December 2026). With --wait-for the
workflow waits for each run it dispatched, so that it can start the fund
review and the signal ledger, then the timestamps and the publication, itself.

GitHub started about one of the eight daily watchdog entries from 13 to 15
December 2026, so a month-end close cannot rely on a scheduled run landing in
its evening. The third answer, hold, keeps one run alive from HOLD_HOURS
before a month-end close until its capture or receipt is stamped: each run
sleeps until sleep_until (--sleep-until) and dispatches the next one. It
stops at the v3 stamp deadline, and as soon as the watchdog has nothing left
to dispatch for that close.
"""
import argparse
import hashlib
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

try:
    from .exchange_calendar import closed_days, month_end_session
except ImportError:
    from exchange_calendar import closed_days, month_end_session

ROOT = Path(__file__).resolve().parents[1]
NEW_YORK = ZoneInfo("America/New_York")
CAPTURES = "data/confirmatory/full-engine-v2"
SETTLE_MINUTES = 30   # closing prints settle before the first dispatch
MARGIN_MINUTES = 25   # the refresh queues, collects and seals before the open
EVENING_MARGIN_MINUTES = 60  # a refresh dispatched by then collects before midnight
STAMP_MARGIN_MINUTES = 25    # the timestamp run commits before the v3 deadline
HOLD_HOURS = 27              # a month-end close settling this soon keeps one run alive
HOLD_RECHECK_MINUTES = 20    # after a month-end close, the next run looks again this soon
RETRY_MINUTES = 40           # a collection that lacked the session is retried no sooner than this
FOLLOW_MINUTES = 45          # waits for dispatched runs end this long after the decision
HOLD_SLEEP_MINUTES = 50      # a held run sleeps until at most this long after the decision
JOB_TIMEOUT_MINUTES = 55     # timeout-minutes of the watchdog job
POLL_SECONDS = 30            # GITHUB_TOKEN allows 1,000 API requests per hour per repository
DISPATCH_SKEW_SECONDS = 60   # runner and API clocks may differ slightly
BOT = "github-actions[bot]"
OPEN_REASONS = (
    "weekday close without a refresh in its window",
    "month-end close without a refresh in its window",
)


def next_weekday(day):
    """Conservative next session: the next weekday, never an exchange calendar."""
    day += timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def month_end_candidate(day):
    """Last session of its month under NYSE Rule 7.2, as monthEndSession in
    scripts/capture_full_engine_origin.mjs decides the monthly cut."""
    return month_end_session(day)


def instant(value, label):
    if not isinstance(value, str):
        raise ValueError("Missing " + label)
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Timezone required for " + label)
    return parsed.astimezone(timezone.utc)


def candidate_cut(now):
    """Most recent weekday whose close plus settling time has passed."""
    day = now.astimezone(NEW_YORK).date()
    for _ in range(7):
        if day.weekday() < 5:
            settled = datetime(day.year, day.month, day.day, 16, 0, tzinfo=NEW_YORK) + \
                timedelta(minutes=SETTLE_MINUTES)
            if now >= settled:
                return day, settled
        day -= timedelta(days=1)
    raise ValueError("No weekday close in the last week")


def dispatch_deadline(cut):
    """Next weekday 09:30 New York open, which closes every daily seal
    (scripts/seal_forecast.mjs prospectiveEligibility), minus the time the
    refresh needs to queue, collect and seal."""
    following = next_weekday(cut)
    opening = datetime(following.year, following.month, following.day, 9, 30, tzinfo=NEW_YORK)
    return opening - timedelta(minutes=MARGIN_MINUTES)


def evening_deadline(cut):
    """Last dispatch whose refresh still collects the market on the cut's New
    York date, which the monthly origin requires."""
    midnight = datetime(cut.year, cut.month, cut.day, tzinfo=NEW_YORK) + timedelta(days=1)
    return midnight - timedelta(minutes=EVENING_MARGIN_MINUTES)


def stamp_deadline(cut):
    """v3 admission needs two signed stamps before the next weekday at 13:30 UTC."""
    following = next_weekday(cut)
    return datetime(following.year, following.month, following.day, 13, 30,
                    tzinfo=timezone.utc) - timedelta(minutes=STAMP_MARGIN_MINUTES)


def unstamped(root, cut):
    """Month-end capture or receipt files whose current bytes no manifest covers.
    A manifest is kept only when at least two authorities signed it
    (scripts/timestamp_evidence.py), so a listed hash is a two-authority stamp."""
    index = {}
    for manifest in sorted((root / "data/timestamps").glob("*.manifest.json")):
        for row in json.loads(manifest.read_text(encoding="utf-8"))["files"]:
            index[row["path"]] = row["sha256"]
    name, base = cut.isoformat(), root / CAPTURES
    paths = (base / "origins" / f"{name}.json.gz",
             base / "inputs" / f"{name}.market.json.gz",
             base / "inputs" / f"{name}.volatility.json.gz",
             base / "attempts" / f"{name}.json",
             base / "attempts" / "inputs" / f"{name}.market.json.gz",
             base / "attempts" / "inputs" / f"{name}.volatility.json.gz")
    missing = []
    for path in paths:
        if path.exists():
            relative = path.relative_to(root).as_posix()
            if index.get(relative) != hashlib.sha256(path.read_bytes()).hexdigest():
                missing.append(relative)
    return missing


def decide(now, root=ROOT):
    now = now.astimezone(timezone.utc)
    root = Path(root)
    cut, settled = candidate_cut(now)
    month_end = month_end_candidate(cut)
    deadline, evening = dispatch_deadline(cut), evening_deadline(cut)
    name = cut.isoformat()
    market_path = root / "dist/data/market.json"
    market = {}
    if market_path.exists():
        market = json.loads(market_path.read_text(encoding="utf-8"))
    collected, observed = market.get("generated_at"), market.get("price_as_of")
    files = {
        "sealed": root / "data/forecasts" / f"{name}.json",
        "captured": root / CAPTURES / "origins" / f"{name}.json.gz",
        "attempted": root / CAPTURES / "attempts" / f"{name}.json",
    }
    state = {key: path.exists() for key, path in files.items()}
    collected_at = instant(collected, "market capture") if collected is not None else None
    refreshed = collected_at is not None and collected_at >= settled
    session = isinstance(observed, str) and observed >= name
    closed = closed_days(cut.year).get(cut)
    stale = " (the refresh after it lacked the session)" if refreshed else ""
    if now >= deadline:
        reason = "window before the next open has closed; a missed close is not filled"
    elif closed:
        reason = f"the exchange calendar lists no session on this weekday ({closed}); nothing to collect"
    elif any(state.values()):
        reason = "close already sealed, captured or recorded as blocked"
    elif refreshed and session:
        reason = "a refresh already collected this session after the close"
    elif refreshed and now < collected_at + timedelta(minutes=RETRY_MINUTES):
        reason = (f"the last collection lacked the session less than {RETRY_MINUTES} minutes ago; "
                  "the next run retries")
    elif not month_end:
        reason = OPEN_REASONS[0] + stale
    elif now < evening:
        reason = OPEN_REASONS[1] + stale
    else:
        reason = (OPEN_REASONS[1] + stale + ", past the cut evening: only the daily "
                  "seal and a blocked-attempt receipt remain")
    dispatch = reason.startswith(OPEN_REASONS)
    pending = unstamped(root, cut) if month_end else []
    stamp_until = stamp_deadline(cut)
    stamp = bool(pending) and now < stamp_until
    waiting = reason.endswith("the next run retries")
    hold_until, hold_reason = hold_target(now, cut, month_end, dispatch or stamp or waiting)
    return {
        "now": now.isoformat(),
        "candidate_cut": name,
        "month_end_candidate": month_end,
        "dispatch_from": settled.astimezone(timezone.utc).isoformat(),
        "capture_dispatch_until": evening.astimezone(timezone.utc).isoformat() if month_end else None,
        "dispatch_until": deadline.astimezone(timezone.utc).isoformat(),
        "market_collected_at": collected,
        "market_price_as_of": observed,
        **state,
        "dispatch": dispatch,
        "dispatch_can_capture": dispatch and month_end and now < evening,
        "reason": reason,
        "unstamped": pending,
        "stamp_until": stamp_until.astimezone(timezone.utc).isoformat() if month_end else None,
        "stamp": stamp,
        "hold": hold_until is not None,
        "hold_reason": hold_reason,
        "follow_until": (now + timedelta(minutes=FOLLOW_MINUTES)).isoformat(),
        "sleep_until": (min(hold_until, now + timedelta(minutes=HOLD_SLEEP_MINUTES)).isoformat()
                        if hold_until is not None else ""),
    }


def hold_target(now, cut, month_end, pending):
    """When the next watchdog run should look again, or None to let the
    schedule take over. A month-end close keeps one run alive from HOLD_HOURS
    before it settles; after it settles, only while this run still had a
    refresh or a stamp to dispatch for it, and never past its v3 stamp
    deadline."""
    if month_end:
        if pending and now < stamp_deadline(cut):
            return (now + timedelta(minutes=HOLD_RECHECK_MINUTES),
                    "month-end close still lacks its refresh or stamp")
        return None, "month-end close needs nothing more from the watchdog"
    upcoming = next_weekday(cut)
    while True:
        settles = datetime(upcoming.year, upcoming.month, upcoming.day, 16, 0, tzinfo=NEW_YORK) + \
            timedelta(minutes=SETTLE_MINUTES)
        if settles - now > timedelta(hours=HOLD_HOURS):
            return None, "no month-end close within the hold horizon"
        if month_end_candidate(upcoming):
            return settles.astimezone(timezone.utc), "month-end close settles within the hold horizon"
        upcoming = next_weekday(upcoming)


def dispatched_run(runs, since):
    """The first run that the workflow token dispatched at or after `since`."""
    floor = since - timedelta(seconds=DISPATCH_SKEW_SECONDS)
    found = [run for run in runs
             if run.get("event") == "workflow_dispatch"
             and (run.get("triggering_actor") or {}).get("login") == BOT
             and instant(run.get("created_at"), "run creation") >= floor]
    return min(found, key=lambda run: (run["created_at"], run["id"])) if found else None


def wait_for_run(fetch, workflow, since, until, clock, sleep, poll=POLL_SECONDS):
    """Conclusion of the run that the workflow token dispatched for `workflow`
    at or after `since`; 'missing' if none appeared and 'timeout' if it was
    still running by `until`. An API error counts as one more poll."""
    run_id = None
    while True:
        try:
            if run_id is None:
                runs = fetch(f"actions/workflows/{workflow}/runs?event=workflow_dispatch&per_page=20")
                run = dispatched_run(runs["workflow_runs"], since)
                run_id = run["id"] if run else None
            else:
                run = fetch(f"actions/runs/{run_id}")
            if run is not None and run.get("status") == "completed":
                return run.get("conclusion") or "unknown"
        except (OSError, ValueError, KeyError) as error:
            print(f"GitHub API poll failed: {error}", file=sys.stderr)
        remaining = (until - clock()).total_seconds()
        if remaining <= 0:
            return "missing" if run_id is None else "timeout"
        sleep(min(poll, remaining))


def github_fetch(path):
    """GET one repository API path with the job's GITHUB_TOKEN."""
    base = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
    request = urllib.request.Request(
        f"{base}/repos/{os.environ['GITHUB_REPOSITORY']}/{path}",
        headers={"Accept": "application/vnd.github+json",
                 "Authorization": "Bearer " + os.environ["GH_TOKEN"],
                 "X-GitHub-Api-Version": "2022-11-28",
                 "User-Agent": "close-watchdog"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def utc_now():
    return datetime.now(timezone.utc)


def sleep_until(until, clock=utc_now, sleep=time.sleep):
    """Sleep until `until`, never longer than HOLD_SLEEP_MINUTES."""
    seconds = min((until - clock()).total_seconds(), HOLD_SLEEP_MINUTES * 60)
    if seconds > 0:
        sleep(seconds)
    return max(seconds, 0)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--now", help="timezone-aware ISO instant; default: current time")
    parser.add_argument("--github-output",
                        help="append dispatch=, stamp=, hold=, follow_until= and sleep_until= to this file")
    parser.add_argument("--wait-for", metavar="WORKFLOW",
                        help="print the conclusion of the run this token dispatched for WORKFLOW")
    parser.add_argument("--since", help="with --wait-for: instant just before the dispatch")
    parser.add_argument("--until", help="with --wait-for: give up at this instant")
    parser.add_argument("--sleep-until", metavar="INSTANT",
                        help="sleep until INSTANT, at most HOLD_SLEEP_MINUTES; empty means no sleep")
    args = parser.parse_args(argv)
    if args.wait_for:
        print(wait_for_run(github_fetch, args.wait_for, instant(args.since, "--since"),
                           instant(args.until, "--until"), utc_now, time.sleep))
        return 0
    if args.sleep_until is not None:
        if args.sleep_until:
            sleep_until(instant(args.sleep_until, "--sleep-until"))
        return 0
    now = instant(args.now, "--now") if args.now else datetime.now(timezone.utc)
    result = decide(now)
    print(json.dumps(result, sort_keys=True))
    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as handle:
            for key in ("dispatch", "stamp", "hold"):
                handle.write(key + "=" + ("true" if result[key] else "false") + "\n")
            for key in ("follow_until", "sleep_until"):
                handle.write(key + "=" + result[key] + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
