"""Issuer cash-settlement records built from v3 stage-2 evidence; synthetic, no network."""
import gzip
import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from scripts import exchange_calendar
from scripts import sec_dividend_declarations as sec
from scripts import v3_admission as va
from scripts import v3_cashflow_evidence as builder
from tests import test_sec_dividend_declarations as fixtures
from tests.test_sec_dividend_declarations import CIK, Clock, FakeWeb, edgar_pages, registered

ROOT = Path(__file__).resolve().parents[1]
CUT = "2026-12-31"


def sha(data):
    return hashlib.sha256(data).hexdigest()


class SettlementTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        shutil.copytree(ROOT / exchange_calendar.SOURCES, self.root / exchange_calendar.SOURCES)
        registered(self.root)
        self.capture()
        clock = Clock()
        web = FakeWeb(edgar_pages(["0001166691-26-000030", "0001166691-26-000050"]))
        edgar = sec.Edgar("contact@example.org", opener=web, clock=clock, sleep=clock.sleep)
        sec.collect(edgar, fixtures.CollectorTests.ASSETS, "2027-02-13T23:50:00+00:00", self.root, symbols=["CMCSA"])
        spy = self.root / va.HISTORIES / "SPY/h.json"
        spy.parent.mkdir(parents=True)
        spy.write_text(json.dumps({"symbol": "SPY", "currency": "USD", "observed_at": "2027-02-13T23:00:00+00:00",
                                   "records": [
                                       {"ex_date": "2026-12-19", "pay_date": "2027-01-30", "amount_per_share": 1.9},
                                       {"ex_date": "2027-01-15", "pay_date": "2027-01-29", "amount_per_share": 1.8,
                                        "currency": "USD"}]}))
        self.snapshot()

    def tearDown(self):
        self.tmp.cleanup()

    def capture(self):
        base = self.root / va.CAPTURES
        (base / "inputs").mkdir(parents=True)
        (base / "origins").mkdir()
        market = json.dumps({"assets": [{"symbol": "CMCSA", "type": "stock", "cik": CIK},
                                        {"symbol": "SPY", "type": "etf", "cik": None}]}).encode()
        vol = b'{"v":1}'
        (base / f"inputs/{CUT}.market.json.gz").write_bytes(gzip.compress(market))
        (base / f"inputs/{CUT}.volatility.json.gz").write_bytes(gzip.compress(vol))
        proposal = json.dumps({"positions": [{"symbol": "CMCSA", "weight": .4}, {"symbol": "SPY", "weight": .55},
                                             {"symbol": "CASH", "weight": .05}], "trade_plan": {"total": 1}})
        policy, sources = json.dumps({"seed": 1}), json.dumps({"a.mjs": "0" * 64})
        signals = json.dumps({"schema": "full-engine-stock-signals-v1", "status": "sealed", "cut": CUT, "rows": []})
        capture = {"cut": CUT, "input_market_archive": f"inputs/{CUT}.market.json.gz",
                   "input_volatility_archive": f"inputs/{CUT}.volatility.json.gz",
                   "proposal_json": proposal, "policy_json": policy, "source_hashes_json": sources,
                   "stock_signals_json": signals,
                   "evidence": {"market_sha256": sha(market), "risk_calibration_sha256": sha(vol), "inputs_sha256": "x",
                                "model_sha256": sha(sources.encode()), "policy_sha256": sha(policy.encode()),
                                "forecast_sha256": sha(proposal.encode()),
                                "signals_sha256": sha(signals.encode())}}
        (base / f"origins/{CUT}.json.gz").write_bytes(gzip.compress(json.dumps(capture).encode()))

    def snapshot(self, splits=(), cmcsa_amount=0.33):
        path = self.root / "data/snapshots/2027-02/2027-02-17T002000000000Z.json"
        path.parent.mkdir(parents=True, exist_ok=True)

        def index(records):
            return {"observed_at": "2027-02-17T00:15:00+00:00", "coverage_start": "2021-12-01",
                    "coverage_end": "2027-02-16", "complete_ex_date_index": True, "records": records}
        path.write_text(json.dumps({"collected_at": "2027-02-17T00:15:00+00:00", "assets": [
            {"symbol": "CMCSA", "type": "stock", "cik": CIK, "splits": list(splits),
             "distribution_index": index([{"ex_date": "2027-01-13", "amount_per_share": cmcsa_amount}])},
            {"symbol": "SPY", "type": "etf", "splits": [],
             "distribution_index": index([{"ex_date": "2027-01-15", "amount_per_share": 1.8}])}]}))

    def stamps(self):
        captures = {p.relative_to(self.root).as_posix(): sha(p.read_bytes())
                    for p in (self.root / va.CAPTURES).rglob("*.gz")}
        later = {p.relative_to(self.root).as_posix(): sha(p.read_bytes()) for p in self.root.rglob("*.json")}
        return [(datetime(2026, 12, 31, 23, 50, tzinfo=timezone.utc), captures),
                (datetime(2027, 2, 17, 1, 0, tzinfo=timezone.utc), later)]

    def build(self):
        # After the decision day of the origin, 1-mar-2027: the stamp deadline of the 26-feb
        # capture, the second source of s20 and s21.
        return builder.build(self.root, CUT, self.stamps(), today=date(2027, 3, 2))

    def test_records_hold_issuer_amounts_payment_dates_and_their_sources(self):
        result = self.build()
        self.assertTrue(result["ready"], result)
        stock, spy = result["records"]["CMCSA"], result["records"]["SPY"]
        self.assertEqual(stock["events"], [{"kind": "dividend", "ex_date": "2027-01-13", "pay_date": "2027-01-27",
                                            "amount_per_share": 0.33}])
        # Only the SPY distribution inside (cut, observe_after] is listed.
        self.assertEqual([e["ex_date"] for e in spy["events"]], ["2027-01-15"])
        for record in (stock, spy):
            self.assertEqual((record["schema"], record["currency"], record["complete"], record["splits"]),
                             ("issuer-cash-settlement-v1", "USD", True, []))
            self.assertEqual((record["coverage_start"], record["coverage_end"]), (CUT, "2027-02-12"))
            self.assertEqual(record["source_sha256"], sha(builder.canonical(record["sources"])))
            for source in record["sources"]:
                self.assertEqual(sha((self.root / source["path"]).read_bytes()), source["sha256"])
        self.assertEqual(stock["stage2_rules_version"], "sec-dividend-declaration-v2")
        sessions = result["sessions"]["sessions"]
        self.assertEqual((sessions[0], sessions[-1], len(sessions)), (CUT, "2027-02-02", 22))
        # No daily snapshot and no later capture: every close of the window is missing, and the
        # set still says so, for the bridge to block the account with that reason.
        closes = result["closes"]
        self.assertEqual((closes["schema"], closes["cut"], closes["closes"]), ("account-second-source-closes-v1", CUT, []))
        self.assertEqual(len(closes["missing"]), 21 * 2)
        written = builder.write(self.root, result)
        self.assertEqual(written, [f"{builder.OUTPUT}/{CUT}/CMCSA.json", f"{builder.OUTPUT}/{CUT}/SPY.json",
                                   f"{builder.SESSIONS}/{CUT}.json", f"{builder.CLOSES}/{CUT}.json"])

    def test_each_origin_keeps_its_own_set_and_none_is_rewritten(self):
        result = self.build()
        written = builder.write(self.root, result)
        before = {name: (self.root / name).read_bytes() for name in written}
        self.assertEqual(builder.write(self.root, result), written)
        changed = json.loads(json.dumps(result))
        changed["records"]["SPY"]["events"] = []
        with self.assertRaisesRegex(ValueError, "never rewritten"):
            builder.write(self.root, changed)
        later = json.loads(json.dumps(result))
        later["cut"] = "2027-01-29"
        self.assertEqual(builder.write(self.root, later)[-2:], [f"{builder.SESSIONS}/2027-01-29.json",
                                                                f"{builder.CLOSES}/2027-01-29.json"])
        self.assertEqual({name: (self.root / name).read_bytes() for name in written}, before)

    def test_bridge_accepts_the_records(self):
        result = self.build()
        builder.write(self.root, result)
        script = ("import {readFileSync} from 'node:fs';"
                  "const [base,cut]=process.argv.slice(1);"
                  "const read=p=>JSON.parse(readFileSync(base+'/'+p,'utf8'));"
                  "const s=read('exchange-sessions/'+cut+'.json');"
                  "const hex=v=>/^[0-9a-f]{64}$/.test(v);"
                  "const ok=['CMCSA','SPY'].every(sym=>{const c=read('cashflow-evidence/'+cut+'/'+sym+'.json');"
                  "return c.schema==='issuer-cash-settlement-v1'&&c.symbol===sym&&c.currency==='USD'&&"
                  "c.complete===true&&c.original_source_verified===true&&hex(c.source_sha256)&&"
                  "c.coverage_start<=s.sessions[0]&&c.coverage_end>=s.sessions.at(-1)&&"
                  "Array.isArray(c.events)&&Array.isArray(c.splits)});"
                  "const cal=s.schema==='verified-us-exchange-sessions-v1'&&s.original_source_verified===true&&"
                  "hex(s.source_sha256)&&s.sessions.every((d,i)=>!i||s.sessions[i-1]<d);"
                  "process.exit(ok&&cal?0:1);")
        run = subprocess.run(["node", "--input-type=module", "-e", script, str(self.root / va.CAPTURES), CUT],
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_nothing_is_written_before_the_decision_day(self):
        result = builder.build(self.root, CUT, self.stamps(), today=date(2027, 3, 1))
        self.assertFalse(result["ready"])
        self.assertEqual(result["reasons"], ["waiting for the decision day 2027-03-01 of the account"])

    def test_evidence_stamped_after_the_decision_day_does_not_count(self):
        captures, later = self.stamps()
        on_time = builder.build(self.root, CUT, [captures, (datetime(2027, 3, 1, 23, 59, tzinfo=timezone.utc), later[1])],
                                today=date(2027, 3, 9))
        self.assertTrue(on_time["ready"], on_time)
        late = builder.build(self.root, CUT, [captures, (datetime(2027, 3, 2, tzinfo=timezone.utc), later[1])],
                             today=date(2027, 3, 9))
        self.assertFalse(late["ready"])
        self.assertIn("stage 2", " ".join(late["reasons"]))

    def test_a_split_missing_stage_two_or_a_late_capture_writes_nothing(self):
        # Yahoo restates the January amount by the later split; stage 2 pairs it, the bridge cannot use it.
        self.snapshot(splits=[{"date": "2027-01-20", "ratio": 2.0}], cmcsa_amount=0.165)
        result = self.build()
        self.assertFalse(result["ready"])
        self.assertIn("split in the window", " ".join(result["reasons"]))
        self.snapshot()
        (self.root / va.HISTORIES / "SPY/h.json").unlink()
        self.assertIn("SPY", " ".join(self.build()["reasons"]))
        late = [(datetime(2027, 1, 2, tzinfo=timezone.utc), stamp[1]) for stamp in self.stamps()]
        self.assertIn("stage 1", " ".join(builder.build(self.root, CUT, late, today=date(2027, 3, 2))["reasons"]))
        self.assertIn("no capture", " ".join(builder.build(self.root, "2027-01-29", [])["reasons"]))


class SecondSourceTests(unittest.TestCase):
    """Second-source closes of an account from the stamped month-end histories, in a temporary git repository."""
    DAYS = ["2027-01-04", "2027-01-05", "2027-02-01"]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.git("init", "-q")
        self.stamps = []

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args, when=None):
        env = {"GIT_AUTHOR_NAME": "test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
               "GIT_COMMITTER_NAME": "test", "GIT_COMMITTER_EMAIL": "test@example.invalid", "PATH": "/usr/bin:/bin"}
        if when:
            env.update(GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
        subprocess.run(["git", *args], cwd=self.root, env=env, check=True, capture_output=True)

    def daily(self, day, closes, committed=None):
        assets = [{"symbol": s, "currency": "USD", "price_date": d, "quote": {"date": d, "close": c}}
                  for s, (d, c) in closes.items()]
        snapshot = {"schema_version": 1, "price_as_of": day, "requested_as_of": day,
                    "collected_at": f"{day}T22:00:00+00:00", "collection_mode": "current", "assets": assets}
        path = self.root / va.SNAPSHOTS / day[:7] / f"{day}T220000000000Z.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(snapshot))
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "daily " + day, when=committed or f"{day}T22:30:00+00:00")

    def capture(self, cut2, history, splits=None, stamped=None):
        """An admissible month-end capture whose market archives each symbol's history."""
        base = self.root / va.CAPTURES
        (base / "inputs").mkdir(parents=True, exist_ok=True)
        (base / "origins").mkdir(exist_ok=True)
        market = json.dumps({"generated_at": f"{cut2}T22:10:00+00:00", "price_as_of": cut2, "assets": [
            {"symbol": s, "currency": "USD", "splits": (splits or {}).get(s, []),
             "history": [{"date": d, "close": c} for d, c in rows.items()]} for s, rows in history.items()]}).encode()
        vol = b'{"v":1}'
        (base / f"inputs/{cut2}.market.json.gz").write_bytes(gzip.compress(market, mtime=0))
        (base / f"inputs/{cut2}.volatility.json.gz").write_bytes(gzip.compress(vol, mtime=0))
        proposal = json.dumps({"positions": [{"symbol": "CASH", "weight": 1}], "trade_plan": {"total": 0}})
        policy, sources = json.dumps({"seed": 1}), json.dumps({"a.mjs": "0" * 64})
        signals = json.dumps({"schema": "full-engine-stock-signals-v1", "status": "sealed", "cut": cut2, "rows": []})
        capture = {"cut": cut2, "input_market_archive": f"inputs/{cut2}.market.json.gz",
                   "input_volatility_archive": f"inputs/{cut2}.volatility.json.gz",
                   "proposal_json": proposal, "policy_json": policy, "source_hashes_json": sources,
                   "stock_signals_json": signals,
                   "evidence": {"market_sha256": sha(market), "risk_calibration_sha256": sha(vol), "inputs_sha256": "x",
                                "model_sha256": sha(sources.encode()), "policy_sha256": sha(policy.encode()),
                                "forecast_sha256": sha(proposal.encode()), "signals_sha256": sha(signals.encode())}}
        (base / f"origins/{cut2}.json.gz").write_bytes(gzip.compress(json.dumps(capture).encode(), mtime=0))
        files = {p.relative_to(self.root).as_posix(): sha(p.read_bytes()) for p in base.rglob(f"{cut2}.*.gz")}
        self.stamps = [s for s in self.stamps if not any(k in files for k in s[1])]
        self.stamps.append((stamped or datetime.fromisoformat(f"{cut2}T23:50:00+00:00"), files))
        return sha(market)

    def closes(self, today=date(2027, 3, 2), symbols=("AAA", "SPY")):
        return builder.second_source_closes(self.root, self.DAYS, list(symbols), self.stamps, today)

    def test_only_closes_without_a_first_publication_come_from_the_month_end_history(self):
        self.daily("2027-01-04", {"SPY": ("2027-01-04", 500.0), "AAA": ("2027-01-04", 40.0)})
        # On 5-jan AAA still carries the quote of 4-jan; 1-feb has no snapshot at all.
        self.daily("2027-01-05", {"SPY": ("2027-01-05", 501.0), "AAA": ("2027-01-04", 40.0)})
        january = self.capture("2027-01-29", {"SPY": {"2027-01-05": 777.0}, "AAA": {"2027-01-05": 41.0}})
        # AAA split 2-for-1 on 10-feb: its history states 1-feb per later share.
        february = self.capture("2027-02-26", {"SPY": {"2027-02-01": 510.0}, "AAA": {"2027-02-01": 21.0}},
                                {"AAA": [{"date": "2027-02-10", "ratio": 2.0}]})
        result = self.closes()
        self.assertEqual((result["missing"], result["waiting_for"]), ([], []))
        self.assertEqual(result["closes"], [
            {"date": "2027-01-05", "symbol": "AAA", "close": 41.0, "capture_cut": "2027-01-29", "market_sha256": january},
            {"date": "2027-02-01", "symbol": "AAA", "close": 42.0, "capture_cut": "2027-02-26", "market_sha256": february},
            {"date": "2027-02-01", "symbol": "SPY", "close": 510.0, "capture_cut": "2027-02-26",
             "market_sha256": february}])

    def test_the_set_waits_for_the_stamp_deadline_and_lists_what_no_admitted_capture_holds(self):
        self.daily("2027-01-04", {"SPY": ("2027-01-04", 500.0), "AAA": ("2027-01-04", 40.0)})
        self.daily("2027-01-05", {"SPY": ("2027-01-05", 501.0), "AAA": ("2027-01-05", 40.5)})
        self.assertEqual(self.closes(today=date(2027, 3, 1))["waiting_for"], ["2027-02-26"])
        # Stamped after its deadline, the next possible open after 26-feb: not admitted.
        self.capture("2027-02-26", {"SPY": {"2027-02-01": 510.0}, "AAA": {"2027-02-01": 21.0}},
                     stamped=datetime(2027, 3, 1, 14, 0, tzinfo=timezone.utc))
        result = self.closes()
        self.assertEqual(result["closes"], [])
        self.assertEqual([(m["date"], m["symbol"]) for m in result["missing"]],
                         [("2027-02-01", "AAA"), ("2027-02-01", "SPY")])
        self.assertIn("admitted capture of 2027-02-26", result["missing"][0]["reason"])

    def test_a_late_publication_is_left_to_the_bridge(self):
        self.daily("2027-01-04", {"SPY": ("2027-01-04", 500.0)}, committed="2027-01-05T15:00:00+00:00")
        self.daily("2027-01-05", {"SPY": ("2027-01-05", 501.0)})
        self.daily("2027-02-01", {"SPY": ("2027-02-01", 510.0)})
        self.assertEqual(self.closes(symbols=("SPY",)), {"closes": [], "missing": [], "waiting_for": []})


if __name__ == "__main__":
    unittest.main()
