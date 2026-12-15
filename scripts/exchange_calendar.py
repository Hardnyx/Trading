"""NYSE sessions derived from the exchange's holiday rule, for the v3 account audits.

NYSE Rule 7.2, as the SEC published it in the Federal Register (86 FR 55068,
document 2021-21742), closes the exchange on New Year's Day, Martin Luther
King Jr. Day, Presidents' Day, Good Friday, Memorial Day, Juneteenth National
Independence Day, Independence Day, Labor Day, Thanksgiving Day and Christmas
Day. A holiday on a Saturday closes the preceding Friday and one on a Sunday
the following Monday, unless unusual business conditions exist, such as the
end of a monthly or yearly accounting period. The federal holidays fall on
the days set by 5 U.S.C. 6103; Good Friday is two days before Western Easter.

Unscheduled closures are not in the rule. Each one is listed below with its
official announcement; a session without an observed close blocks the forward
account (forward_account_bridge.mjs) until it is listed. Observed prices never
add or remove a session by themselves.

`fetch` stores the official text from govinfo.gov, checks that it still states
the rule and records its hash. nyse.com is not read: its terms of use forbid
automated access.
"""
import argparse
import datetime as dt
import hashlib
import html
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_URL = "https://www.govinfo.gov/content/pkg/FR-2021-10-05/html/2021-21742.htm"
SOURCE_CITATION = "86 FR 55068 (5-oct-2021), SEC Release No. 34-93183, SR-NYSE-2021-56"
SOURCES = "data/confirmatory/exchange-calendar"
USER_AGENT = "TradingResearch/0.3 (https://github.com/Hardnyx/Trading)"
MAX_BYTES = 2_000_000
# Statements of the rule the stored text must contain, whitespace-normalized.
RULE_STATEMENTS = (
    "The Exchange will not be open for business on New Year's Day, Martin Luther King Jr. Day, Presidents' Day, "
    "Good Friday, Memorial Day, Juneteenth National Independence Day, Independence Day, Labor Day, Thanksgiving Day "
    "and Christmas Day.",
    "when the holiday falls on a Saturday, the Exchange will not be open for business on the preceding Friday, and "
    "when it falls on a Sunday, the Exchange will not be open for business on the succeeding Monday.",
    "There is an exception to the practice if unusual business conditions exist, such as the ending of a monthly or "
    "yearly accounting period.",
)
# Closures decided outside the rule, each with its official announcement.
UNSCHEDULED_CLOSURES = {
    "2025-01-09": "National Day of Mourning for former President Jimmy Carter; NYSE announcement of 29-dec-2024",
}
# The rule and its weekend practice as stated; earlier years used other lists.
FIRST_YEAR = 2022


def easter(year):
    """Western Easter Sunday (anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month = (h + m - 7 * n + 114) // 31
    day = (h + m - 7 * n + 114) % 31 + 1
    return dt.date(year, month, day)


def nth_weekday(year, month, weekday, n):
    """n-th given weekday of a month (n = -1 for the last)."""
    if n > 0:
        first = dt.date(year, month, 1)
        return first + dt.timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))
    last = dt.date(year + (month == 12), month % 12 + 1, 1) - dt.timedelta(days=1)
    return last - dt.timedelta(days=(last.weekday() - weekday) % 7)


def rule_holidays(year):
    """Holidays of the rule in a year, before applying the weekend practice."""
    return {
        "New Year's Day": dt.date(year, 1, 1),
        "Martin Luther King Jr. Day": nth_weekday(year, 1, 0, 3),
        "Presidents' Day": nth_weekday(year, 2, 0, 3),
        "Good Friday": easter(year) - dt.timedelta(days=2),
        "Memorial Day": nth_weekday(year, 5, 0, -1),
        "Juneteenth National Independence Day": dt.date(year, 6, 19),
        "Independence Day": dt.date(year, 7, 4),
        "Labor Day": nth_weekday(year, 9, 0, 1),
        "Thanksgiving Day": nth_weekday(year, 11, 3, 4),
        "Christmas Day": dt.date(year, 12, 25),
    }


def rule_closed_days(year):
    """Weekdays the rule closes in a year, without the unscheduled closures."""
    if year < FIRST_YEAR:
        raise ValueError(f"the registered rule is not applied before {FIRST_YEAR}")
    closed = {}
    for name, day in rule_holidays(year).items():
        if day.weekday() == 5:
            friday = day - dt.timedelta(days=1)
            # Accounting-period exception: a Friday that ends a month stays open
            # (New Year's Day on a Saturday leaves 31 December open).
            if (friday + dt.timedelta(days=1)).month != friday.month:
                continue
            day = friday
        elif day.weekday() == 6:
            day += dt.timedelta(days=1)
        if day.year == year:
            closed[day] = name
    return closed


def month_end_session(day):
    """Last session of its month under the rule alone.

    The monthly capture (monthEndSession in scripts/capture_full_engine_origin.mjs)
    decides its cut this way on the cut evening, when a later unscheduled closure
    is not yet listed; the two must agree (tests/test_exchange_calendar.py).
    """
    day = dt.date.fromisoformat(day) if isinstance(day, str) else day
    closed = rule_closed_days(day.year)
    if day.weekday() >= 5 or day in closed:
        return False
    later = day + dt.timedelta(days=1)
    while later.month == day.month:
        if later.weekday() < 5 and later not in closed:
            return False
        later += dt.timedelta(days=1)
    return True


def month_end_cut(year, month):
    """The day month_end_session accepts in a month."""
    day = dt.date(year + month // 12, month % 12 + 1, 1) - dt.timedelta(days=1)
    while not month_end_session(day):
        day -= dt.timedelta(days=1)
    return day


def closed_days(year):
    """Weekdays the exchange is closed in a year: observed holidays and listed closures."""
    closed = rule_closed_days(year)
    for text, reason in UNSCHEDULED_CLOSURES.items():
        day = dt.date.fromisoformat(text)
        if day.year == year:
            closed[day] = reason
    return closed


def sessions(start, end):
    """Exchange sessions from start to end inclusive, as ISO dates."""
    start, end = (dt.date.fromisoformat(x) if isinstance(x, str) else x for x in (start, end))
    closed = {}
    for year in range(start.year, end.year + 1):
        closed.update(closed_days(year))
    out, day = [], start
    while day <= end:
        if day.weekday() < 5 and day not in closed:
            out.append(day.isoformat())
        day += dt.timedelta(days=1)
    return out


def session_after(day, count):
    """The `count`-th session after a day."""
    day = dt.date.fromisoformat(day) if isinstance(day, str) else day
    window = sessions(day + dt.timedelta(days=1), day + dt.timedelta(days=2 * count + 20))
    return window[count - 1]


def normalized_text(raw):
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw.decode("utf-8", "replace")))
    return re.sub(r"\s+", " ", text.replace("``", '"').replace("''", '"'))


def check_source(raw):
    """The official text must state every part of the rule used here."""
    text = normalized_text(raw)
    missing = [s for s in RULE_STATEMENTS if s not in text]
    if missing:
        raise ValueError("official rule text no longer states: " + missing[0][:80])
    return True


def fetch(root=ROOT, observed_at=None, opener=urllib.request.urlopen):
    """Store the official rule text once per content and record the observation."""
    request = urllib.request.Request(SOURCE_URL, headers={"User-Agent": USER_AGENT})
    with opener(request, timeout=60) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("official rule text exceeds size limit")
    check_source(raw)
    digest = hashlib.sha256(raw).hexdigest()
    folder = Path(root) / SOURCES
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{digest}.htm"
    if not target.exists():
        target.write_bytes(raw)
    record = folder / "rule.json"
    previous = json.loads(record.read_text(encoding="utf-8")) if record.exists() else None
    if not previous or previous.get("source_sha256") != digest:
        record.write_text(json.dumps({
            "schema": "exchange-holiday-rule-source-v1", "exchange": "NYSE", "rule": "NYSE Rule 7.2",
            "source_url": SOURCE_URL, "citation": SOURCE_CITATION, "source_sha256": digest,
            "source_file": target.relative_to(root).as_posix(),
            "observed_at": observed_at or dt.datetime.now(dt.timezone.utc).isoformat(),
            "statements": list(RULE_STATEMENTS), "unscheduled_closures": UNSCHEDULED_CLOSURES,
        }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return {"source_sha256": digest, "stored": target.relative_to(root).as_posix()}


def verify(root=ROOT):
    """Offline check of the stored official text and its record."""
    record = json.loads((Path(root) / SOURCES / "rule.json").read_text(encoding="utf-8"))
    raw = (Path(root) / record["source_file"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != record["source_sha256"]:
        raise ValueError("stored rule text does not match its hash")
    check_source(raw)
    if record["statements"] != list(RULE_STATEMENTS):
        raise ValueError("recorded rule statements differ from the code")
    return {"source_sha256": record["source_sha256"], "observed_at": record["observed_at"]}


def session_evidence(cut, count, root=ROOT):
    """verified-us-exchange-sessions-v1 for a cut and its next `count` sessions."""
    record = verify(root)
    last = session_after(cut, count)
    days = sessions(cut, last)
    if days[0] != cut:
        raise ValueError("the cut is not an exchange session")
    return {"schema": "verified-us-exchange-sessions-v1", "exchange": "NYSE", "rule": "NYSE Rule 7.2",
            "original_source_verified": True, "source_sha256": record["source_sha256"],
            "source_url": SOURCE_URL, "unscheduled_closures": UNSCHEDULED_CLOSURES, "sessions": days}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("fetch", "verify", "sessions"))
    parser.add_argument("--cut")
    parser.add_argument("--count", type=int, default=21)
    parser.add_argument("--output", help="write the session evidence here (e.g. the bridge's exchange-sessions.json)")
    options = parser.parse_args()
    if options.command == "fetch":
        print(json.dumps(fetch(), indent=1))
    elif options.command == "verify":
        print(json.dumps(verify(), indent=1))
    else:
        evidence = json.dumps(session_evidence(options.cut, options.count), indent=1) + "\n"
        if options.output:
            Path(options.output).parent.mkdir(parents=True, exist_ok=True)
            Path(options.output).write_text(evidence, encoding="utf-8")
        print(evidence, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
