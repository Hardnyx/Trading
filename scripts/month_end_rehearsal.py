"""Dress rehearsal of the next month-end capture in a throwaway clone. Never evidence.

A month-end origin has one evening and a lost month is not filled (November 2026).
This runs that evening beforehand, with the committed code and the commands written
in the workflow files, under a shifted clock and against a local remote:

    python scripts/month_end_rehearsal.py --work /tmp/rehearsal

The market is the published snapshot plus the sessions still missing up to the cut,
each repeating the return of one of the latest sessions, so no forecast made here says
anything about the future. Collectors that call a provider are skipped, the real
timestamp authorities are never contacted (two local ones sign with the shifted clock),
and nothing in this repository is written. It needs faketime, git and openssl.

After the capture it repeats the refresh later that evening, as the cron does when GitHub
starts it late: once from the commit before the capture, where a queued run used to start,
and once from the current main. scripts/post_capture_rehearsal.py goes on from here through
the sessions after the cut and the first decision days.
"""
import argparse
import copy
import gzip
import http.server
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

try:
    from .exchange_calendar import month_end_cut, sessions
    from .refresh_data import new_york_date
except ImportError:
    from exchange_calendar import month_end_cut, sessions
    from refresh_data import new_york_date

ROOT = Path(__file__).resolve().parents[1]
CAPTURES = "data/confirmatory/full-engine-v2"
CLOCK_KEYS = {"generated_at", "observed_at", "price_observed_at", "checked_at", "first_seen_at"}
KEEP = {"history", "records", "financials", "filings", "splits", "distribution_calendar", "issuer_distributions"}
PROVIDER_STEPS = ("refresh_data.py", "pip install", "ssga_distributions.py", "sec_dividend_declarations.py",
                  "issuer_page_distributions.py")
# What refresh_data.main does with the market it collected, in the clone: archive it in
# data/snapshots, then write dist/data. Until 27-dic-2026 the rehearsal only wrote it, so
# it archived no daily snapshot and nothing that reads them was rehearsed.
PUBLISH = ("import json, sys; sys.path.insert(0, 'scripts'); import refresh_data; "
           "snapshot = json.load(open(sys.argv[1])); "
           "refresh_data.archive_observation(snapshot); refresh_data.write_snapshot(snapshot)")


def next_cut(day):
    """First month-end cut after a day."""
    year, month = day.year, day.month
    while month_end_cut(year, month) <= day:
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return month_end_cut(year, month)


def extend_snapshot(market, cut, collected):
    """The published snapshot as if collected at `collected`, with the sessions up to the cut."""
    market, last = copy.deepcopy(market), market["price_as_of"]
    missing = [s for s in sessions(date.fromisoformat(last), cut) if s > last]
    if not missing:
        raise ValueError("The published snapshot already reaches the cut")
    recent = sessions(date.fromisoformat(last) - timedelta(days=9), date.fromisoformat(last))[-3:]
    moved = dict(zip(recent, sessions(cut - timedelta(days=9), cut)[-3:]))
    original = datetime.fromisoformat(market["generated_at"])

    def shift(node):
        for key, value in (node.items() if isinstance(node, dict) else enumerate(node)):
            if key in KEEP:
                continue
            if isinstance(value, (dict, list)):
                shift(value)
            elif isinstance(value, str) and key in CLOCK_KEYS:
                seen = datetime.fromisoformat(value.replace("Z", "+00:00"))
                if original - seen < timedelta(hours=1):
                    node[key] = (collected - (original - seen)).isoformat()
            elif isinstance(value, str) and value in moved:
                node[key] = moved[value]

    for asset in market["assets"]:
        rows = asset["history"]
        steps = [{k: rows[i][k] / rows[i - 1][k] for k in ("close", "adj_close")}
                 for i in range(len(rows) - len(missing), len(rows))]
        for day, step in zip(missing, steps):
            rows.append({**rows[-1], "date": day, **{k: round(rows[-1][k] * step[k], 6) for k in step}})
        asset["price"], asset["change"] = rows[-1]["close"], steps[-1]["close"] - 1
    for series in market["macro"]:
        if series["date"] in moved:
            series["history"].append({**series["history"][-1], "date": moved[series["date"]]})
    shift(market)
    # refresh_data.py requests the New York date of its run; a snapshot refreshed after
    # midnight of a holiday carries that holiday, which no shift of sessions can move.
    market["requested_as_of"] = new_york_date(collected)
    return market


def evaluate(expression, context):
    """The few expressions these workflows use: names, 'text', ==, != and &&."""
    def value(term):
        term = term.strip()
        return term[1:-1] if term.startswith("'") else context[term]
    result = True
    for clause in expression.replace("${{", "").replace("}}", "").split("&&"):
        operator = "!=" if "!=" in clause else "=="
        left, right = clause.split(operator)
        result = result and (value(left) == value(right)) == (operator == "==")
    return result


class Rehearsal:
    def __init__(self, work, cut):
        self.work, self.cut = Path(work).resolve(), cut
        self.repo, self.results = self.work / "repo", []
        # Workflow steps not run: those that call a provider, and more in a subclass.
        self.skip = PROVIDER_STEPS
        library = next(Path("/usr/lib").glob("*/faketime/libfaketimeMT.so.1"), None)
        if library is None:
            raise SystemExit("faketime is not installed")
        self.library = str(library)

    def set_clock(self, instant):
        self.offset = (instant - datetime.now(timezone.utc)).total_seconds()

    def now(self):
        return datetime.now(timezone.utc) + timedelta(seconds=self.offset)

    def env(self, **extra):
        return {**os.environ, "LD_PRELOAD": self.library, "FAKETIME": f"{self.offset:+.0f}s",
                "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1", **extra}

    def shell(self, command, check=True, **extra):
        done = subprocess.run(["bash", "-e", "-c", command], cwd=self.repo, env=self.env(**extra),
                              capture_output=True, text=True)
        if check and done.returncode:
            raise RuntimeError(f"{command[:80]}: {done.stdout[-1500:]}{done.stderr[-1500:]}")
        return done

    def expect(self, name, ok, detail=""):
        self.results.append({"check": name, "ok": bool(ok), "detail": detail})
        print(("ok    " if ok else "FALLA ") + name + (f" · {detail}" if detail else ""), flush=True)

    def clone(self):
        self.work.mkdir(parents=True, exist_ok=False)
        remote = self.work / "remote.git"
        subprocess.run(["git", "clone", "-q", "--shared", "--bare", str(ROOT), str(remote)], check=True)
        subprocess.run(["git", "clone", "-q", "--shared", "--branch", "main", str(remote), str(self.repo)], check=True)
        self.commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo, capture_output=True, text=True,
                                     check=True).stdout.strip()
        self.shell("git config commit.gpgsign false; git config user.name rehearsal; "
                   "git config user.email rehearsal@localhost")

    def local_authorities(self):
        """Two local RFC 3161 authorities that sign with the rehearsal clock. The real ones keep
        their pinned roots, so earlier manifests still verify, and lose their address."""
        folder, server = self.work / "tsa", self
        folder.mkdir()
        for name in ("rehearsal-a", "rehearsal-b"):
            base = folder / name
            (folder / f"{name}.cnf").write_text(
                f"[tsa]\nserial={base}.srl\ndefault_policy=1.2.3.4\ndigests=sha256\naccuracy=secs:1\n"
                f"signer_cert={base}.pem\ncerts={base}.root.pem\nsigner_key={base}.key\nsigner_digest=sha256\n"
                "[ext]\nextendedKeyUsage=critical,timeStamping\n")
            Path(f"{base}.srl").write_text("01\n")
            for command in (f"req -x509 -newkey rsa:2048 -nodes -keyout {base}.root.key -out {base}.root.pem "
                            f"-subj /CN={name}-root -days 3650",
                            f"req -newkey rsa:2048 -nodes -keyout {base}.key -out {base}.csr -subj /CN={name}",
                            f"x509 -req -in {base}.csr -CA {base}.root.pem -CAkey {base}.root.key -CAcreateserial "
                            f"-out {base}.pem -days 3650 -extfile {base}.cnf -extensions ext"):
                subprocess.run(["openssl", *command.split()], check=True, capture_output=True)

        class Authority(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                with tempfile.TemporaryDirectory() as tmp:
                    query, reply = Path(tmp) / "q", Path(tmp) / "r"
                    query.write_bytes(self.rfile.read(int(self.headers["Content-Length"])))
                    subprocess.run(["openssl", "ts", "-reply", "-queryfile", query, "-out", reply, "-section", "tsa",
                                    "-config", folder / f"{self.path[1:]}.cnf"],
                                   check=True, capture_output=True, env=server.env())
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(reply.read_bytes())

            def log_message(self, *args):
                pass

        web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Authority)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        path = self.repo / "scripts/timestamp_evidence.py"
        text = re.sub(r'"url": "https?://[^"]+"', '"url": "http://127.0.0.1:9"', path.read_text(encoding="utf-8"))
        rows = ""
        for name in ("rehearsal-a", "rehearsal-b"):
            root = (folder / f"{name}.root.pem").read_bytes()
            (self.repo / f"data/timestamps/{name}.pem").write_bytes(root)
            rows += (f'    "{name}": {{"url": "http://127.0.0.1:{web.server_port}/{name}", '
                     f'"ca": "data/timestamps/{name}.pem", "ca_sha256": hashlib.sha256('
                     f'(ROOT / "data/timestamps/{name}.pem").read_bytes()).hexdigest()}},\n')
        path.write_text(text.replace("AUTHORITIES = {\n", "AUTHORITIES = {\n" + rows, 1), encoding="utf-8")
        self.shell("git add -A && git commit -qm 'rehearsal: local timestamp authorities' && git push -q origin main")

    def workflow(self, name, job):
        """Run the `run` steps of a job as GitHub would; returns the names of the failed steps."""
        import yaml
        spec = yaml.safe_load((self.repo / ".github/workflows" / name).read_text(encoding="utf-8"))["jobs"][job]
        context = {"github.event_name": "workflow_dispatch", "github.event.before": "",
                   "github.event.repository.private": "false"}
        failed, runner = [], self.work / "runner"
        runner.mkdir(exist_ok=True)
        base = {k: "not-requested" if "workflow_run" in str(v) else re.sub(
            r"\$\{\{\s*([\w.]+)\s*\}\}", lambda m: context.get(m[1], ""), str(v)) for k, v in spec.get("env", {}).items()}
        for step in spec["steps"]:
            label, command = step.get("name") or step.get("run", "")[:60], step.get("run")
            if not command:
                continue  # an action the clone stands in for
            key, condition = "steps." + step.get("id", label), step.get("if")
            if (any(p in command for p in self.skip) or failed
                    or (condition and not evaluate(condition, context))):
                # What GitHub reports for a step that did not run.
                context[key + ".outcome"] = "skipped"
                continue
            output = runner / "output"
            output.write_text("")
            command = re.sub(r"\$\{\{\s*([\w.]+)\s*\}\}", lambda m: context.get(m[1], ""), command)
            started = time.monotonic()
            done = self.shell(command, check=False, GITHUB_OUTPUT=str(output), RUNNER_TEMP=str(runner), **base)
            context[key + ".outcome"] = "failure" if done.returncode else "success"
            for line in output.read_text().splitlines():
                context[f"{key}.outputs.{line.split('=', 1)[0]}"] = line.split("=", 1)[1]
            print(f"      {name}: {label} [{time.monotonic() - started:.0f} s]", flush=True)
            if done.returncode:
                print(done.stdout[-1500:] + done.stderr[-1500:], flush=True)
                if not step.get("continue-on-error"):
                    failed.append(label)
        return failed

    def checkout(self):
        self.shell("git fetch -q origin main && git reset -q --hard origin/main")

    def suites(self):
        """The suites the Pages deployment runs before publishing, two at a time."""
        commands = {"the JavaScript suite": "npm run check && npm test",
                    "the Python suite": "python -m unittest discover -s tests -p 'test_*.py'"}
        logs = {name: self.work / f"suite-{i}.log" for i, name in enumerate(commands)}
        running = {name: subprocess.Popen(["bash", "-e", "-c", command], cwd=self.repo, env=self.env(),
                                          stdout=logs[name].open("w"), stderr=subprocess.STDOUT)
                   for name, command in commands.items()}
        for name, process in running.items():
            passed = process.wait() == 0
            broken = re.findall(r"^(?:not ok \d+ - .*|(?:FAIL|ERROR): .*)$", logs[name].read_text(encoding="utf-8"), re.M)
            self.expect(f"{name} passes with the capture in place", passed, "; ".join(broken)[:600])

    def watchdog(self):
        return json.loads(self.shell("python scripts/close_watchdog.py").stdout)

    def refresh(self, published):
        """The refresh workflow on the published snapshot, extended to the cut and collected now."""
        snapshot = extend_snapshot(published, self.cut, self.now() + timedelta(minutes=5))
        self.set_clock(self.now() + timedelta(minutes=6))
        (self.work / "snapshot.json").write_text(json.dumps(snapshot), encoding="utf-8")
        self.shell(f"python -c \"{PUBLISH}\" {self.work}/snapshot.json")
        return self.workflow("refresh-data.yml", "refresh")

    def published(self, paths):
        """The commit of origin/main and the blob of each path in it."""
        self.shell("git fetch -q origin main")
        return self.shell("git rev-parse origin/main " + " ".join(f"origin/main:{p}" for p in paths)).stdout.split()


ACTIVATION = "data/confirmatory/v3-activation.json"


def stale_main(root=ROOT):
    """Why the local main branch would rehearse old code, or None.

    The rehearsal clones the local main branch, not origin/main. On 26 December 2026 a
    local main left behind origin/main rehearsed code without the last four commits. A
    local main ahead of origin/main is allowed: it is how a fix is rehearsed before it
    is published."""
    def commit(ref):
        done = subprocess.run(["git", "rev-parse", "--verify", "-q", ref + "^{commit}"], cwd=root,
                              capture_output=True, text=True)
        return done.stdout.strip() or None
    local, published = commit("refs/heads/main"), commit("refs/remotes/origin/main")
    if local is None:
        return "there is no local main branch"
    if published is None or subprocess.run(["git", "merge-base", "--is-ancestor", published, local],
                                           cwd=root).returncode == 0:
        return None
    return (f"local main {local[:8]} lacks origin/main {published[:8]}; "
            "run git fetch origin main && git branch -f main origin/main")


def run(work, cut=None, factory=None):
    """The evening of `cut`; `factory(work, cut)` may build a Rehearsal subclass."""
    reason = stale_main()
    if reason:
        raise SystemExit("rehearsal refused: " + reason)
    origin_main = subprocess.run(["git", "rev-parse", "--verify", "-q", "refs/remotes/origin/main^{commit}"], cwd=ROOT,
                                 capture_output=True, text=True).stdout.strip() or None
    published = json.loads((ROOT / "dist/data/market.json").read_text(encoding="utf-8"))
    cut = cut or next_cut(date.fromisoformat(published["price_as_of"]))
    day, evening = cut.isoformat(), datetime(cut.year, cut.month, cut.day, 21, 31, tzinfo=timezone.utc)
    r = (factory or Rehearsal)(work, cut)
    r.set_clock(evening)
    r.clone()
    activated_before = (r.repo / ACTIVATION).exists()
    r.local_authorities()
    state = r.watchdog()
    r.expect("the watchdog dispatches the refresh of the cut evening",
             state["candidate_cut"] == day and state["dispatch"] and state["dispatch_can_capture"] and state["hold"])

    failed = r.refresh(published)
    r.expect("every step of the refresh ends without error", not failed, "; ".join(failed))
    r.shell("git fetch -q origin main")
    pushed = r.shell(f"git ls-tree -r --name-only origin/main -- {CAPTURES} data/forecasts/{day}.json").stdout.split()
    wanted = [f"{CAPTURES}/origins/{day}.json.gz", f"{CAPTURES}/inputs/{day}.market.json.gz",
              f"{CAPTURES}/inputs/{day}.volatility.json.gz", f"data/forecasts/{day}.json"]
    r.expect("the capture, its inputs and the daily seal are pushed", all(p in pushed for p in wanted),
             ", ".join(p for p in wanted if p not in pushed))
    state = r.watchdog()
    r.expect("the watchdog asks for the stamps next", state["captured"] and state["stamp"] and state["hold"]
             and not state["dispatch"])

    for name, job in (("fund-review.yml", "review"), ("signal-validation.yml", "ledger")):
        r.checkout()
        failed = r.workflow(name, job)
        r.expect(f"{name} ends without error", not failed, "; ".join(failed))
    r.checkout()
    failed = r.workflow("timestamp-evidence.yml", "stamp")
    r.expect("timestamp-evidence.yml ends without error", not failed, "; ".join(failed))
    r.checkout()
    admission = json.loads((r.repo / "data/timestamps/v3-admission.json").read_text(encoding="utf-8"))
    row = next((x for x in admission["rows"] if x["cut"] == day), {})
    r.expect("the capture is admitted before the next possible open", row.get("admitted"),
             "; ".join(row.get("reasons", ["no origin"])))
    r.expect("the scores of every eligible stock are sealed", row.get("stock_signals_status") == "sealed")
    state = r.watchdog()
    r.expect("the watchdog has nothing left to do", not (state["dispatch"] or state["stamp"] or state["hold"]))
    registry = r.shell("python scripts/prospective_study_registry.py --verify", check=False)
    r.expect("the prospective registry verifies the capture", registry.returncode == 0, registry.stderr[-300:])

    if activated_before:
        r.expect("the activation record still verifies", r.shell("python scripts/v3_activation.py verify",
                                                                  check=False).returncode == 0)
    else:
        # Since 26-dic-2026 the stamp run that first admits a capture writes the record.
        added = r.shell(f"git log --diff-filter=A --format=%H -- {ACTIVATION}").stdout.split()
        alone = bool(added) and r.shell(f"git show --name-only --format= {added[-1]}").stdout.split() == [ACTIVATION]
        r.expect("the stamp run that admits the capture records the activation in a commit of its own",
                 (r.repo / ACTIVATION).exists() and alone)
        # The next stamp run, which stamps the record.
        failed = r.workflow("timestamp-evidence.yml", "stamp")
        r.checkout()
        active = json.loads(r.shell("python scripts/v3_activation.py verify").stdout)
        r.expect("the activation record is written, stamped and verified",
                 not failed and active.get("activated") and active.get("record_stamped_utc"),
                 "first eligible cut " + str(active.get("first_eligible_cut")))

    # From 16 to 26-dic-2026 GitHub started the refresh cron 2.9 to 4.5 h late, so on the cut
    # evening it repeats the refresh after the capture. Until 27-dic-2026 a run queued behind
    # another one started from its own event's commit, older than the capture, and the rebase
    # of its snapshot kept its own side.
    before = r.published(wanted)
    first = r.shell(f"git log --diff-filter=A --format=%H origin/main -- data/forecasts/{day}.json").stdout.split()[-1]
    r.shell(f"git reset -q --hard {first}^")
    r.set_clock(datetime(cut.year, cut.month, cut.day, 2, 40, tzinfo=timezone.utc) + timedelta(days=1))
    failed = r.refresh(published)
    r.expect("a refresh that started before the capture cannot replace it",
             failed == ["Commit the updated snapshot"] and r.published(wanted) == before, "; ".join(failed))
    r.checkout()
    failed = r.refresh(published)
    after = r.published(wanted)
    r.expect("a later refresh on the cut evening publishes its snapshot and keeps the capture",
             not failed and after[0] != before[0] and after[1:] == before[1:], "; ".join(failed))
    for name, job in (("fund-review.yml", "review"), ("signal-validation.yml", "ledger"),
                      ("timestamp-evidence.yml", "stamp")):
        r.checkout()
        failed = r.workflow(name, job)
        r.expect(f"{name} ends without error after the later refresh", not failed, "; ".join(failed))
    r.checkout()
    admission = json.loads((r.repo / "data/timestamps/v3-admission.json").read_text(encoding="utf-8"))
    row = next((x for x in admission["rows"] if x["cut"] == day), {})
    state = r.watchdog()
    r.expect("the capture stays admitted and the watchdog has nothing left to do",
             row.get("admitted") and not (state["dispatch"] or state["stamp"] or state["hold"]),
             "; ".join(row.get("reasons", [])))
    r.suites()
    origin = json.loads(gzip.decompress((r.repo / wanted[0]).read_bytes()))
    signals = json.loads(origin["stock_signals_json"])
    summary = {"schema": "month-end-rehearsal-v1", "evidence": False, "cut": day,
               "commit": r.commit, "origin_main": origin_main, "issued_at": origin["issued_at"], "stamped_utc": row.get("stamped_utc"),
               "runtime": origin["runtime"],
               "code_modules": len(json.loads(origin["source_hashes_json"])),
               "stock_signals": {k: signals.get(k) for k in ("stocks", "eligible", "scored", "simulated")},
               "checks": r.results, "passed": all(x["ok"] for x in r.results)}
    (r.work / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", required=True, help="new directory for the clone, outside this repository")
    parser.add_argument("--cut", type=date.fromisoformat, help="month-end cut; default: the next one")
    options = parser.parse_args()
    summary = run(options.work, options.cut)
    print(json.dumps({k: v for k, v in summary.items() if k != "checks"}, indent=1, ensure_ascii=False))
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
