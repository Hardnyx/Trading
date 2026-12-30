#!/usr/bin/env python3
"""What follows a month-end capture, rehearsed in a throwaway clone. Never evidence.

    python scripts/post_capture_rehearsal.py --work /tmp/post --through 2027-04-02

After the first capture nothing in v3 runs by hand until an origin's decision day. Then
the record builder, the account, ranking_ic:21 and the registered analysis meet real
records for the first time, and a month they miss is not filled. This runs those months
beforehand, after scripts/month_end_rehearsal.py has run the evening of the cut:

- every NYSE session after the cut through --through, under the shifted clock: the
  refresh, the fund review, the signal ledger and the stamps, and on each later month-end
  cut its capture. Each session repeats, per asset, one of the last 60 daily returns of
  the published snapshot, in turn. The daily and simulator seals run only on cut
  evenings: no v3 script reads them and together they take minutes;
- the provider collectors stay skipped. On the first session after the margin of each
  admitted origin it leaves what they would leave. distributions.py names each iShares
  history by the hash of the issuer page, which changes every day, so it writes a new one;
  the 12 funds it reads pay on the first session of each month, three sessions later, and
  the new history adds those distributions at the amount of the last one, so the account
  meets dividends inside its window. The issuer page and State Street collectors write a
  receipt pointing at the history they hold, as when nothing changed. The SEC collector
  runs against an EDGAR with no filing, since none can be read here: it keeps the history
  of each stock it already read, and a stock that a capture holds for the first time gets
  a history with no filing, which pairs only with a window without ex-dates;
- after the last session: stage 2, the record set of every origin past its decision day
  (committed and stamped), the account, ranking_ic:21, the registered analysis, the
  activation, registry and contract checks, and both suites.

The markets after the cut are made up, so no account, correlation or count made here
says anything about the engine. Nothing in this repository is written.
"""
import argparse
import hashlib
import json
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

try:
    from . import month_end_rehearsal as mer
    from . import sec_dividend_declarations as sd
    from . import v3_admission as va
    from . import v3_ranking_ic as ic
    from .exchange_calendar import month_end_cut, sessions
except ImportError:  # run as a script
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import month_end_rehearsal as mer
    import sec_dividend_declarations as sd
    import v3_admission as va
    import v3_ranking_ic as ic
    from exchange_calendar import month_end_cut, sessions

CYCLE = 60
# Refresh steps run only on cut evenings. Once the daily seal is skipped the simulator
# seal reruns the simulation, about 200 s a session.
CUT_ONLY = ("node scripts/seal_forecast.mjs --skip-ineligible",
            "node scripts/simulator_validation.mjs --skip-ineligible")
EVENING = ((".github/workflows/fund-review.yml", "review"), (".github/workflows/signal-validation.yml", "ledger"),
           (".github/workflows/timestamp-evidence.yml", "stamp"))
CHECKS = (("the activation record verifies", "python scripts/v3_activation.py verify"),
          ("the prospective registry verifies", "python scripts/prospective_study_registry.py --verify"),
          ("the v3 contract audit verifies", "python scripts/v3_contract_audit.py --verify"))


def cycle_steps(published):
    """Per asset, the close and adj_close ratios of the last CYCLE sessions, 1 where unusable."""
    steps = {}
    for asset in published["assets"]:
        rows = asset.get("history") or []
        cycle = []
        for a, b in zip(rows[-CYCLE - 1:-1], rows[-CYCLE:]):
            pair = {}
            for key in ("close", "adj_close"):
                x, y = a.get(key), b.get(key)
                usable = all(isinstance(v, (int, float)) and v > 0 for v in (x, y))
                pair[key] = y / x if usable else 1.0
            cycle.append(pair)
        steps[asset["symbol"]] = cycle or [{"close": 1.0, "adj_close": 1.0}]
    return steps


def next_session(market, day, collected, j, steps):
    """The market one session later, collected at `collected`; session j repeats step j."""
    following = mer.extend_snapshot(market, date.fromisoformat(day), collected)
    for asset in following["assets"]:
        rows = asset.get("history") or []
        if len(rows) < 2 or rows[-1].get("date") != day:
            continue
        cycle = steps.get(asset["symbol"]) or [{"close": 1.0, "adj_close": 1.0}]
        step = cycle[j % len(cycle)]
        for key in ("close", "adj_close"):
            if isinstance(rows[-2].get(key), (int, float)):
                rows[-1][key] = round(rows[-2][key] * step[key], 6)
        asset["price"], asset["change"] = rows[-1]["close"], step["close"] - 1
    return following


def first_session(month):
    """First NYSE session of a month given as YYYY-MM."""
    start = date.fromisoformat(month + "-01")
    return sessions(start, start + timedelta(days=9))[0]


def monthly_distributions(records, through):
    """Distributions a first-session monthly payer would list by `through`: one on the first
    session of each month after its last record, paid three sessions later, at the amount of
    its last first-session distribution; none unless each of the three calendar months up to
    its last record has one."""
    if not records:
        return []
    last = max(r["ex_date"] for r in records)[:7]
    year, month = int(last[:4]), int(last[5:])
    recent = [f"{year - (month - k < 1):04d}-{(month - k - 1) % 12 + 1:02d}" for k in (2, 1, 0)]
    # Only recent months: the verified calendar starts in 2022 and histories reach back further.
    firsts = sorted((r for r in records if r["ex_date"][:7] in recent and r["ex_date"] == first_session(r["ex_date"][:7])),
                    key=lambda r: r["ex_date"])
    if not all(any(r["ex_date"][:7] == m for r in firsts) for m in recent):
        return []
    added = []
    while True:
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
        ex = first_session(f"{year:04d}-{month:02d}")
        if ex > through.isoformat():
            return added
        pay = sessions(date.fromisoformat(ex), date.fromisoformat(ex) + timedelta(days=10))[3]
        added.append({**firsts[-1], "ex_date": ex, "record_date": ex, "pay_date": pay})


class NoFilings:
    """EDGAR as the clone sees it: no company has filed anything."""

    def __init__(self):
        self.requests = 0

    def get(self, url):
        self.requests += 1
        return json.dumps({"filings": {"recent": {}, "files": []}}).encode()


def later_collections(repo, collected, label):
    """What the collectors leave after a later collection, and the distributions it added."""
    repo, written, added = Path(repo), [], {}
    for folder in sorted(p for p in (repo / va.HISTORIES).iterdir() if p.is_dir()):
        own = [json.loads(p.read_text(encoding="utf-8")) for p in folder.glob("*.json")]
        own = [d for d in own if "publisher" not in d]  # distributions.py, the original iShares
        if not own:
            continue
        data = dict(max(own, key=lambda d: d["observed_at"]), observed_at=collected.isoformat())
        new = [dict(r, observed_at=collected.isoformat()) for r in monthly_distributions(data["records"], collected.date())]
        data["records"] = data["records"] + new
        added[folder.name] = new
        data["source_sha256"] = hashlib.sha256(f"rehearsal {folder.name} {label}".encode()).hexdigest()
        path = folder / (data["source_sha256"] + ".json")
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        written.append(path)
    for folder in sorted(p for p in (repo / va.RECEIPTS).iterdir() if p.is_dir()):
        receipts = [json.loads(p.read_text(encoding="utf-8")) for p in folder.glob("*.json")]
        if not receipts or folder == repo / sd.RECEIPTS:
            continue
        receipt = dict(max(receipts, key=lambda r: r["observed_at"]), observed_at=collected.isoformat())
        for key in ("funds", "symbols"):
            for symbol, entry in (receipt.get(key) or {}).items():
                target = repo / entry["history"]
                if hashlib.sha256(target.read_bytes()).hexdigest() != entry["sha256"]:
                    raise ValueError(f"{folder.name} receipt: {symbol} points at other bytes")
        path = folder / (collected.strftime("%Y-%m-%dT%H%M%SZ") + ".json")
        path.write_text(json.dumps(receipt, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        written.append(path)
    market = repo / "dist/data/market.json"
    assets = {a["symbol"]: a for a in json.loads(market.read_text(encoding="utf-8"))["assets"]} if market.exists() else {}
    done = sd.collect(NoFilings(), assets, collected.isoformat(), root=repo, today=collected.date())
    if done["errors"]:
        raise ValueError(f"SEC collector: {done['errors']}")
    written += [repo / p for p in done["histories_written"] + ([done["receipt"]] if done["receipt"] else [])]
    return written, added


def listed_distributions(repo, cut, added):
    """(name, ok, detail): each record of the origin lists the added distributions of its window
    once, beside any real one already in it (an origin captured before the rehearsal)."""
    end, checks = va.observe_after(cut).isoformat(), []
    for symbol, events in sorted(added.items()):
        path = Path(repo) / f"{va.CAPTURES}/cashflow-evidence/{cut}/{symbol}.json"
        if not path.exists():
            continue
        wanted = [(e["ex_date"], e["pay_date"], e["amount_per_share"]) for e in events if cut < e["ex_date"] <= end]
        found = [(e["ex_date"], e["pay_date"], e["amount_per_share"])
                 for e in json.loads(path.read_text(encoding="utf-8"))["events"]]
        checks.append((f"the record of {symbol} for {cut} lists the {len(wanted)} added distributions of its window",
                       all(w in found for w in wanted) and len(set(found)) == len(found), str(found)))
    return checks


def downstream_checks(first_eligible, written, accounts, ranking, analysis):
    """(name, ok, detail) for the account, ranking_ic:21 and analysis of the record sets."""
    checks = []
    rows = {a["cut"]: a for a in accounts["accounts"]}
    for cut in written:
        account, eligible = rows.get(cut, {}), cut >= first_eligible
        checks.append((f"the account of {cut} is complete", account.get("status") == "complete",
                       "; ".join(account.get("blockers") or []) or account.get("status", "no account")))
        checks.append((f"the account of {cut} {'enters' if eligible else 'stays out of'} the harm monitor",
                       account.get("harm_monitor_eligible") is eligible, str(account.get("eligibility_blockers"))))
    scored = {r["cut"]: r for r in ranking["rows"]}
    for cut in written:
        row, eligible = scored.get(cut, {}), cut >= first_eligible
        checks.append((f"ranking_ic:21 scores {cut}", row.get("status") == "scored", row.get("status", "no row")))
        checks.append((f"ranking_ic:21 {'counts' if eligible else 'does not count'} {cut}",
                       row.get("confirmatory_series_eligible") is eligible, str(row.get("eligibility_blockers"))))
    complete = sum(1 for c in written if c >= first_eligible and rows.get(c, {}).get("status") == "complete")
    months = sum(1 for c in written if c >= first_eligible and scored.get(c, {}).get("status") == "scored")
    checks.append(("the analysis counts every complete eligible account",
                   analysis["net_economic_value:21"]["complete_months"] == complete,
                   f'{analysis["net_economic_value:21"]["complete_months"]} of {complete}'))
    checks.append(("the analysis counts every scored eligible origin",
                   analysis["ranking_ic:21"]["scored_months"] == months,
                   f'{analysis["ranking_ic:21"]["scored_months"]} of {months}'))
    return checks


class SessionRehearsal(mer.Rehearsal):
    """A month-end rehearsal whose suites wait until the sessions after the cut are done."""
    deferred = True

    def suites(self):
        if self.deferred:
            print("      suites after the last session", flush=True)
        else:
            super().suites()

    def report(self, command, name):
        """Run a script that prints JSON, keep its output in the work directory and parse it."""
        done = self.shell(command, check=False)
        (self.work / f"{name}.out").write_text(done.stdout + "\n--- stderr ---\n" + done.stderr, encoding="utf-8")
        self.expect(f"{command.split()[1]} ends without error", done.returncode == 0, done.stderr[-400:])
        try:
            return json.loads(done.stdout)
        except ValueError:
            return None


def admission_rows(r):
    path = r.repo / "data/timestamps/v3-admission.json"
    return {x["cut"]: x for x in json.loads(path.read_text(encoding="utf-8")).get("rows", [])} if path.exists() else {}


def run(work, through, cut=None):
    started = time.monotonic()
    kept = {}

    def factory(*args):
        kept["r"] = SessionRehearsal(*args)
        return kept["r"]

    evening = mer.run(work, cut, factory=factory)
    r, cut = kept["r"], date.fromisoformat(evening["cut"])
    published = json.loads((mer.ROOT / "dist/data/market.json").read_text(encoding="utf-8"))
    steps, market = cycle_steps(published), json.loads((r.work / "snapshot.json").read_text(encoding="utf-8"))
    # Every admitted origin whose margin is still ahead, real ones captured before the cut included.
    margins = {c: va.observe_after(c) for c, row in admission_rows(r).items()
               if row.get("admitted") and va.observe_after(c) >= cut}
    problems, captures, added = [], {}, {}
    days = [d for d in sessions(cut + timedelta(days=1), through) if d > cut.isoformat()]
    for j, day in enumerate(days):
        d = date.fromisoformat(day)
        is_cut = month_end_cut(d.year, d.month) == d
        r.cut = d
        r.set_clock(datetime(d.year, d.month, d.day, 21, 31, tzinfo=timezone.utc))
        r.skip = mer.PROVIDER_STEPS + (() if is_cut else CUT_ONLY)
        r.checkout()
        due = sorted(c for c, after in margins.items() if after < d)
        if due:
            new = later_collections(r.repo, r.now() + timedelta(minutes=4), day)[1]
            r.expect(f"the collection of {day} adds the monthly distributions of every first-session payer",
                     bool(new) and all(new.values()), ", ".join(s for s, e in new.items() if not e))
            for symbol, events in new.items():
                added.setdefault(symbol, []).extend(events)
            for c in due:
                margins.pop(c)
        market = next_session(market, day, r.now() + timedelta(minutes=5), j, steps)
        r.set_clock(r.now() + timedelta(minutes=6))
        (r.work / "snapshot.json").write_text(json.dumps(market), encoding="utf-8")
        r.shell(f"python -c \"{mer.PUBLISH}\" {r.work}/snapshot.json")
        failed = {"refresh-data.yml": r.workflow("refresh-data.yml", "refresh")}
        for path, job in EVENING:
            r.checkout()
            failed[Path(path).name] = r.workflow(Path(path).name, job)
        r.checkout()
        failed = {k: v for k, v in failed.items() if v}
        if failed:
            problems.append(f"{day}: {failed}")
        rows = admission_rows(r)
        for c, row in rows.items():
            if c > cut.isoformat() and row.get("admitted") and c not in captures:
                captures[c] = row.get("stamped_utc")
                margins[c] = va.observe_after(c)
        if is_cut:
            row = rows.get(day, {})
            r.expect(f"the capture of {day} is admitted with its stock signals sealed",
                     row.get("admitted") and row.get("stock_signals_status") == "sealed",
                     "; ".join(row.get("reasons") or []))
        print(f"   {day} {'cut' if is_cut else ''} {failed or ''}", flush=True)
    r.expect("every workflow of every session ends without error", not problems, "; ".join(problems)[:600])

    r.report("python scripts/v3_admission.py", "admission")
    written = []
    for c in sorted(admission_rows(r)):
        if ic.decision_day(c)[3] < r.now().date():
            dry = r.shell(f"python scripts/v3_cashflow_evidence.py --cut {c} --dry-run", check=False)
            done = r.shell(f"python scripts/v3_cashflow_evidence.py --cut {c}", check=False)
            r.expect(f"the record set of {c} is written past its decision day",
                     dry.returncode == 0 and done.returncode == 0, (dry.stderr + done.stderr)[-400:])
            if done.returncode == 0:
                written.append(c)
                for name, ok, detail in listed_distributions(r.repo, c, added):
                    r.expect(name, ok, detail)
    if written:
        r.shell("git add data/confirmatory && git commit -qm 'rehearsal: v3 record sets' && git push -q origin HEAD:main")
        r.checkout()
        failed = r.workflow("timestamp-evidence.yml", "stamp")
        r.expect("the record sets are stamped", not failed, "; ".join(failed))
        r.checkout()
    activation = json.loads((r.repo / mer.ACTIVATION).read_text(encoding="utf-8"))
    accounts = r.report("node scripts/forward_account_bridge.mjs", "account")
    ranking = r.report("python scripts/v3_ranking_ic.py", "ranking")
    analysis = r.report("python scripts/v3_confirmatory_analysis.py", "analysis")
    if accounts and ranking and analysis:
        for name, ok, detail in downstream_checks(activation["first_eligible_cut"], written, accounts, ranking, analysis):
            r.expect(name, ok, detail)
    for name, command in CHECKS:
        done = r.shell(command, check=False)
        r.expect(name, done.returncode == 0, done.stderr[-300:])
    r.deferred = False
    r.suites()
    summary = {"schema": "post-capture-rehearsal-v1", "evidence": False, "cut": evening["cut"],
               "through": through.isoformat(), "commit": evening["commit"], "origin_main": evening["origin_main"],
               "sessions": len(days), "captures_admitted": captures, "record_sets": written,
               "first_eligible_cut": activation["first_eligible_cut"],
               "accounts": {a["cut"]: [a["status"], a["harm_monitor_eligible"]] for a in (accounts or {}).get("accounts", [])},
               "ranking": {x["cut"]: [x["status"], x.get("confirmatory_series_eligible")] for x in (ranking or {}).get("rows", [])},
               "analysis": {k: {f: v for f, v in (analysis or {}).get(k, {}).items() if f != "absent_months"}
                            for k in ("ranking_ic:21", "net_economic_value:21")},
               "minutes": round((time.monotonic() - started) / 60, 1),
               "checks": r.results, "passed": all(x["ok"] for x in r.results)}
    (r.work / "post-capture-summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n",
                                                      encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", required=True, help="new directory for the clone, outside this repository")
    parser.add_argument("--through", required=True, type=date.fromisoformat, help="last session to rehearse")
    parser.add_argument("--cut", type=date.fromisoformat, help="month-end cut; default: the next one")
    options = parser.parse_args()
    summary = run(options.work, options.through, options.cut)
    print(json.dumps({k: v for k, v in summary.items() if k != "checks"}, indent=1, ensure_ascii=False))
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
