"""Monthly ranking_ic:21 of a v3 origin on synthetic repositories; no network, no market data."""
import gzip
import hashlib
import json
import math
import os
import subprocess
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from scripts import v3_admission as va
from scripts import v3_ranking_ic as ic

ROOT = Path(__file__).resolve().parents[1]
CUT, S21, CUT2 = "2026-12-31", "2027-02-02", "2027-02-26"
UTC = timezone.utc


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(root, *args, when=None):
    env = {**os.environ, "GIT_AUTHOR_NAME": "test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
           "GIT_COMMITTER_NAME": "test", "GIT_COMMITTER_EMAIL": "test@example.invalid"}
    if when:
        env.update(GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
    subprocess.run(["git", *args], cwd=root, env=env, check=True, capture_output=True)


class PureFunctionTests(unittest.TestCase):
    def test_midranks_share_ties_and_spearman_needs_variation(self):
        self.assertEqual(ic.midranks([3, 1, 2, 2]), [4.0, 1.0, 2.5, 2.5])
        self.assertAlmostEqual(ic.spearman([1, 2, 3, 4], [10, 20, 30, 40]), 1.0)
        self.assertAlmostEqual(ic.spearman([1, 2, 3, 4], [4, 3, 2, 1]), -1.0)
        self.assertIsNone(ic.spearman([1, 1, 1], [1, 2, 3]))
        self.assertIsNone(ic.spearman([1, 2, 3], [5, 5, 5]))
        # Pearson correlation of the midranks, here by hand: ranks (1,2.5,2.5,4) and (2,1,4,3).
        x, y = [1, 2, 2, 3], [20, 10, 40, 30]
        rx, ry = [1, 2.5, 2.5, 4], [2, 1, 4, 3]
        mx, my = sum(rx) / 4, sum(ry) / 4
        expected = sum((a - mx) * (b - my) for a, b in zip(rx, ry)) / math.sqrt(
            sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
        self.assertAlmostEqual(ic.spearman(x, y), expected)

    def test_total_return_counts_dividends_by_ex_date_and_undoes_index_splits(self):
        t = lambda p21, d=(), s=(), obs="2027-02-13": ic.total_return(100, p21, list(d), list(s), CUT, S21, obs)
        self.assertAlmostEqual(t(103), .03)
        # Ex-dates on the cut are not received; on s21 they are; after s21 they are not.
        self.assertAlmostEqual(t(100, [(CUT, 1), (S21, .5), ("2027-02-03", 9)]), .005)
        # 2-for-1 split in the window: two shares at the s21 close, and the index states the
        # dividend per current share, so a 0.25 dividend is 0.5 on the original share.
        self.assertAlmostEqual(t(51, [("2027-01-05", .25)], [("2027-01-15", 2.0)]), (2 * 51 + 2 * .25) / 100 - 1)
        # A split after s21 but before the observation changes only the dividend basis.
        self.assertAlmostEqual(t(103, [("2027-01-05", .25)], [("2027-02-10", 2.0)]), (103 + 2 * .25) / 100 - 1)
        # A split on the cut is already in P0; one after the observation is ignored; a reverse
        # split shrinks the holding.
        self.assertAlmostEqual(t(103, [], [(CUT, 2.0)]), .03)
        self.assertAlmostEqual(t(103, [], [("2027-03-01", 2.0)]), .03)
        self.assertAlmostEqual(t(1000, [], [("2027-01-20", .1)]), 0.0)
        for bad in ((0, (), ()), (100, (("2027-01-05", -1),), ()), (100, (), (("2027-01-05", 0),))):
            with self.assertRaises(ValueError):
                t(bad[0], bad[1], bad[2])

    def test_the_decision_day_waits_for_the_capture_that_holds_the_second_close(self):
        self.assertEqual(ic.decision_day(CUT), (S21, date(2027, 2, 12), CUT2, date(2027, 3, 1)))
        self.assertEqual(ic.decision_day("2027-01-29"),
                         ("2027-03-02", date(2027, 3, 15), "2027-03-31", date(2027, 4, 1)))
        # When s21 is itself a month-end cut, its own capture holds the close and the margin decides.
        self.assertEqual(ic.decision_day("2027-05-28"),
                         ("2027-06-30", date(2027, 7, 12), "2027-06-30", date(2027, 7, 26)))

    def test_history_close_multiplies_back_the_splits_after_s21_up_to_the_observation(self):
        def asset(splits, close=50.0, currency="USD"):
            return {"currency": currency, "splits": splits, "history": [{"date": S21, "close": close}]}
        h = lambda a: ic.history_close(a, S21, "2027-02-26")
        self.assertAlmostEqual(h(asset([])), 50.0)
        self.assertAlmostEqual(h(asset([{"date": "2027-02-10", "ratio": 2.0}])), 100.0)
        # A split on s21 is already in its close; one after the observation is not yet in the history.
        self.assertAlmostEqual(h(asset([{"date": S21, "ratio": 2.0}, {"date": "2027-02-27", "ratio": 4.0}])), 50.0)
        self.assertAlmostEqual(h(asset([{"date": "2027-02-26", "ratio": .5}])), 25.0)
        for bad in (asset([], 0.0), asset([], currency="EUR"), asset([{"date": "2027-02-10", "ratio": 0}]),
                    {"currency": "USD", "history": [{"date": "2027-02-01", "close": 5.0}]}, None):
            self.assertIsNone(h(bad))

    def test_daily_classification_is_the_account_bridge_rule(self):
        base = {"schema_version": 1, "price_as_of": S21, "requested_as_of": S21,
                "collected_at": "2027-02-02T22:00:00+00:00", "collection_mode": "current",
                "assets": [{"symbol": "SPY", "price_date": S21, "quote": {"date": S21, "close": 500}}]}
        cases = [base, {**base, "collection_mode": "historical"},
                 {**base, "collected_at": "2027-02-02T20:30:00+00:00"},
                 {**base, "collected_at": "2027-02-03T22:00:00+00:00"},
                 {**base, "requested_as_of": "2027-02-01", "collected_at": "2027-02-01T22:00:00+00:00"},
                 {**base, "assets": [{"symbol": "SPY", "price_date": S21, "quote": {"date": S21, "close": 0}}]},
                 {**base, "schema_version": 2}, {**base, "collected_at": "2027-02-02T22:00:00"},
                 {**base, "collected_at": "2027-02-03T03:30:00Z"}]
        script = ("import {classifyDailySnapshot} from './scripts/forward_account_bridge.mjs';"
                  "let t='';process.stdin.on('data',d=>t+=d).on('end',()=>process.stdout.write("
                  "JSON.stringify(JSON.parse(t).map(s=>{const r=classifyDailySnapshot(s);"
                  "return r.eligible?'eligible':r.reason;}))));")
        out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, input=json.dumps(cases),
                             capture_output=True, text=True, check=True).stdout
        self.assertEqual([ic.classify_daily(c) for c in cases], json.loads(out))
        self.assertEqual(json.loads(out)[0], "eligible")
        self.assertEqual(json.loads(out)[-1], "eligible")  # 22:30 New York on the session day


class OriginTests(unittest.TestCase):
    SYMBOLS = [f"S{i:02d}" for i in range(12)]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        git(self.root, "init", "-q")
        self.stamps = []
        self.write_capture()
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "capture", when="2026-12-31T23:40:00+00:00")

    def tearDown(self):
        self.tmp.cleanup()

    def rows(self):
        rows = []
        for i, s in enumerate(self.SYMBOLS):
            ey = (12 - i) / 100
            rows.append({"symbol": s, "sector": "Tech", "eligible": True, "exclusion": None, "fundamental": True,
                         "expected_return": i / 100, "filed_eps": ey * 100, "price": 100.0, "price_date": CUT,
                         "earnings_yield": ey * 100 / 100.0, "scored": True})
        rows.append({"symbol": "X99", "sector": "Tech", "eligible": False, "exclusion": "Sin BPA",
                     "fundamental": False, "expected_return": None, "filed_eps": None, "price": 50.0,
                     "price_date": CUT, "earnings_yield": None, "scored": False})
        return rows

    def write_capture(self, signals=None, cut=CUT, market=b'{"m":1}', stamped=None):
        base = self.root / va.CAPTURES
        (base / "inputs").mkdir(parents=True, exist_ok=True)
        (base / "origins").mkdir(exist_ok=True)
        vol = b'{"v":1}'
        (base / f"inputs/{cut}.market.json.gz").write_bytes(gzip.compress(market, mtime=0))
        (base / f"inputs/{cut}.volatility.json.gz").write_bytes(gzip.compress(vol, mtime=0))
        rows = self.rows()
        proposal = json.dumps({"positions": [{"symbol": "S00", "weight": .5}, {"symbol": "CASH", "weight": .5}],
                               "trade_plan": {"total": 1}, "excluded": [{"symbol": "X99", "reason": "Sin BPA"}],
                               "model_inputs": {"anchors": [{"symbol": "S00", "kind": "stock", "annual": 0.0},
                                                            {"symbol": "S05", "kind": "stock", "annual": .05}]}})
        if signals is None:
            signals = {"schema": "full-engine-stock-signals-v1", "status": "sealed", "cut": cut,
                       "information_as_of": cut, "stocks": 13, "eligible": 12, "scored": 12, "simulated": 2,
                       "rows": rows}
        signals_json = json.dumps(signals)
        policy, sources = json.dumps({"seed": 1}), json.dumps({"a.mjs": "0" * 64})
        capture = {"cut": cut, "input_market_archive": f"inputs/{cut}.market.json.gz",
                   "input_volatility_archive": f"inputs/{cut}.volatility.json.gz",
                   "proposal_json": proposal, "policy_json": policy, "source_hashes_json": sources,
                   "stock_signals_json": signals_json,
                   "evidence": {"market_sha256": sha(market), "risk_calibration_sha256": sha(vol),
                                "inputs_sha256": "x", "model_sha256": sha(sources.encode()),
                                "policy_sha256": sha(policy.encode()), "forecast_sha256": sha(proposal.encode()),
                                "signals_sha256": sha(signals_json.encode())}}
        (base / f"origins/{cut}.json.gz").write_bytes(gzip.compress(json.dumps(capture).encode(), mtime=0))
        files = {p.relative_to(self.root).as_posix(): sha(p.read_bytes()) for p in base.rglob(f"{cut}.*.gz")}
        self.stamps = [s for s in self.stamps if not any(k in files for k in s[1])]
        self.stamps.append((stamped or datetime.fromisoformat(f"{cut}T23:50:00+00:00"), files))

    def write_fallback(self, closes, splits=None, generated_at="2027-02-26T22:10:00+00:00", stamped=None):
        """The month-end capture of s21's month, whose market archives every stock's history."""
        assets = [{"symbol": s, "type": "stock", "currency": "USD", "splits": (splits or {}).get(s, []),
                   "history": [{"date": "2027-02-01", "close": 1.0}, {"date": S21, "close": c},
                               {"date": CUT2, "close": 2.0}]} for s, c in closes.items()]
        market = json.dumps({"generated_at": generated_at, "price_as_of": CUT2, "assets": assets}).encode()
        self.write_capture(cut=CUT2, market=market, stamped=stamped)

    def closes(self):
        out = {s: 100 * (1 + (i - 5) / 100) for i, s in enumerate(self.SYMBOLS)}
        out["S03"] = 51.0          # 2-for-1 split on 15-jan
        out["S10"] = 260.0         # an extreme return, kept and reported
        return out

    def write_daily(self, closes, committed="2027-02-02T22:30:00+00:00", name="2027-02-02T220000000000Z"):
        assets = [{"symbol": "SPY", "currency": "USD", "price_date": S21, "quote": {"date": S21, "close": 500}}]
        assets += [{"symbol": s, "currency": "USD", "price_date": S21, "quote": {"date": S21, "close": c}}
                   for s, c in closes.items()]
        snapshot = {"schema_version": 1, "price_as_of": S21, "requested_as_of": S21,
                    "collected_at": "2027-02-02T22:00:00+00:00", "collection_mode": "current", "assets": assets}
        path = self.root / va.SNAPSHOTS / "2027-02" / f"{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(snapshot))
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "daily " + name, when=committed)

    def write_index(self, symbols=None, stamped=datetime(2027, 2, 18, 3, 0, tzinfo=UTC)):
        assets = []
        for s in symbols or self.SYMBOLS:
            records = [{"ex_date": "2026-11-20", "amount_per_share": .4}]
            if s == "S01":
                records += [{"ex_date": CUT, "amount_per_share": 1.0}, {"ex_date": S21, "amount_per_share": .5}]
            if s == "S03":
                records += [{"ex_date": "2027-01-05", "amount_per_share": .25}]
            assets.append({"symbol": s, "splits": [{"date": "2027-01-15", "ratio": 2.0}] if s == "S03" else [],
                           "distribution_index": {"complete_ex_date_index": True, "coverage_start": "2021-12-27",
                                                  "coverage_end": "2027-02-17", "currency": "USD",
                                                  "observed_at": "2027-02-18T02:00:00+00:00",
                                                  "records": records}})
        path = self.root / va.SNAPSHOTS / "2027-02" / "2027-02-18T020000000000Z.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"assets": assets}))
        rel = path.relative_to(self.root).as_posix()
        self.stamps.append((stamped, {rel: sha(path.read_bytes())}))

    def score(self, today=date(2027, 3, 2), activation=None):
        return ic.origin_ranking(self.root, CUT, self.stamps, today, activation)

    def test_a_mature_origin_ranks_both_scores_on_the_same_stocks(self):
        closes = self.closes()
        del closes["S11"]
        self.write_daily(closes)
        self.write_index()
        row = self.score()
        self.assertEqual(row["status"], "scored", row.get("reasons"))
        self.assertEqual((row["s21"], row["cross_section"], row["with_outcome"]), (S21, 12, 11))
        self.assertEqual(row["missing"], [{"symbol": "S11", "reason": f"no first-published close on {S21} and no "
                                                                     f"s21 close in the admitted capture of {CUT2}"}])
        self.assertEqual((row["fallback_capture_admitted"], row["closes_from_fallback"]), (False, 0))
        by = {o["symbol"]: o for o in row["outcomes"]}
        self.assertAlmostEqual(by["S01"]["realized_return"], (96 + .5) / 100 - 1)
        self.assertAlmostEqual(by["S03"]["realized_return"], (2 * 51 + 2 * .25) / 100 - 1)
        self.assertAlmostEqual(by["S07"]["realized_return"], .02)
        self.assertEqual(row["extreme_returns"], ["S10"])
        realized = [by[s]["realized_return"] for s in sorted(by)]
        self.assertAlmostEqual(row["engine_ic"], ic.spearman([by[s]["expected_return"] for s in sorted(by)], realized))
        self.assertAlmostEqual(row["benchmark_ic"], ic.spearman([by[s]["earnings_yield"] for s in sorted(by)], realized))
        self.assertAlmostEqual(row["ic_difference"], row["engine_ic"] - row["benchmark_ic"])
        self.assertGreater(row["ic_difference"], 0)
        self.assertFalse(row["formal_inference"])
        # Without an activation record it stays outside the series.
        self.assertFalse(row["confirmatory_series_eligible"])
        self.assertEqual(row["eligibility_blockers"], ["activation-not-recorded"])
        self.assertEqual(row["close_source"], f"{va.SNAPSHOTS}/2027-02/2027-02-02T220000000000Z.json")

    def test_nothing_is_scored_before_the_margin_or_without_original_closes(self):
        self.write_index()
        # The decision day waits for the stamp deadline of the capture of 26-feb, 13:30 UTC on 1-mar.
        immature = self.score(today=date(2027, 3, 1))
        self.assertEqual((immature["status"], immature["s21"], immature["observe_after"], immature["fallback_cut"],
                          immature["decided_after"]), ("immature", S21, "2027-02-12", CUT2, "2027-03-01"))
        self.assertNotIn("outcomes", immature)
        blocked = self.score()
        self.assertEqual((blocked["status"], blocked["reasons"]),
                         ("blocked-closes", [f"no first-published daily snapshot for {S21}",
                                             f"no admitted capture at {CUT2}"]))
        # A snapshot first committed after the next open is not an original close, and as in
        # the account bridge it blocks the session instead of being skipped, even with a
        # month-end history at hand.
        self.write_fallback(self.closes())
        self.write_daily(self.closes(), committed="2027-02-03T15:00:00+00:00")
        row = self.score()
        self.assertEqual(row["status"], "blocked-closes")
        self.assertIn("not verified before the conservative next opening", row["reasons"][0])

    def test_a_month_end_close_collected_after_midnight_utc_is_found(self):
        # Folders are named by the UTC month of collection: the close of 30-jun-2027 collected
        # at 22:00 New York sits in 2027-07.
        day = "2027-06-30"
        snapshot = {"schema_version": 1, "price_as_of": day, "requested_as_of": day,
                    "collected_at": "2027-07-01T02:00:00+00:00", "collection_mode": "current",
                    "assets": [{"symbol": "SPY", "price_date": day, "quote": {"date": day, "close": 500}}]}
        path = self.root / va.SNAPSHOTS / "2027-07" / "2027-07-01T020000000000Z.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(snapshot))
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "daily", when="2027-07-01T02:10:00+00:00")
        rel, data = ic.first_published_snapshot(self.root, day)
        self.assertEqual((rel, data), (f"{va.SNAPSHOTS}/2027-07/2027-07-01T020000000000Z.json", snapshot))
        self.assertIsNone(ic.first_published_snapshot(self.root, "2027-06-29"))

    def test_the_first_published_snapshot_wins_over_a_later_revision(self):
        self.write_index()
        self.write_daily(self.closes(), committed="2027-02-02T22:30:00+00:00", name="2027-02-02T220000000000Z")
        revised = {s: 1.0 for s in self.SYMBOLS}
        path = self.root / va.SNAPSHOTS / "2027-02" / "2027-02-02T230000000000Z.json"
        snapshot = json.loads((self.root / va.SNAPSHOTS / "2027-02/2027-02-02T220000000000Z.json").read_text())
        snapshot["collected_at"] = "2027-02-02T23:00:00+00:00"
        for a in snapshot["assets"]:
            if a["symbol"] in revised:
                a["quote"]["close"] = revised[a["symbol"]]
        path.write_text(json.dumps(snapshot))
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "revision", when="2027-02-02T23:30:00+00:00")
        row = self.score()
        self.assertEqual(row["close_source"], f"{va.SNAPSHOTS}/2027-02/2027-02-02T220000000000Z.json")
        self.assertAlmostEqual({o["symbol"]: o for o in row["outcomes"]}["S07"]["realized_return"], .02)

    def test_stocks_without_an_index_or_too_few_outcomes_are_unscored_not_imputed(self):
        self.write_daily(self.closes())
        self.write_index(self.SYMBOLS[:9])
        row = self.score()
        self.assertEqual(row["status"], "unscored-fewer-than-10-stocks")
        self.assertEqual(row["with_outcome"], 9)
        self.assertEqual(sorted(m["symbol"] for m in row["missing"]), self.SYMBOLS[9:])
        self.assertTrue(all("index" in m["reason"] for m in row["missing"]))
        self.assertNotIn("engine_ic", row)

    def test_an_index_stamped_after_the_decision_day_does_not_count(self):
        self.write_daily(self.closes())
        self.write_index(stamped=datetime(2027, 3, 2, 0, 0, tzinfo=UTC))
        row = self.score(today=date(2027, 3, 31))
        self.assertEqual((row["status"], row["with_outcome"]), ("unscored-fewer-than-10-stocks", 0))
        self.assertTrue(all("stamped by the decision day" in m["reason"] for m in row["missing"]))

    def test_blocked_origins_carry_their_reason(self):
        self.write_daily(self.closes())
        self.write_index()
        stamps = self.stamps
        self.stamps = [s for s in stamps if not any(k.startswith(va.CAPTURES) for k in s[1])]
        self.assertEqual(self.score()["status"], "blocked-stage-1")
        self.stamps = stamps
        self.write_capture({"schema": "full-engine-stock-signals-v1", "status": "unavailable", "cut": CUT,
                            "reason": "Historia insuficiente", "rows": []})
        row = self.score()
        self.assertEqual((row["status"], row["reasons"]), ("blocked-stock-signals", ["Historia insuficiente"]))

    def test_an_index_stamped_by_the_end_of_the_later_decision_day_counts(self):
        self.write_daily(self.closes())
        self.write_index(stamped=datetime(2027, 3, 1, 23, 59, tzinfo=UTC))
        self.assertEqual(self.score()["status"], "scored")

    def test_a_stock_without_a_first_published_close_takes_the_stamped_month_end_history(self):
        closes = self.closes()
        daily = {s: c for s, c in closes.items() if s not in ("S04", "S11")}
        self.write_daily(daily)
        history = {**closes, "S04": 95 / 3, "S07": 999.0, "S11": 104.0}
        # S04 split 3-for-1 after s21: the history is restated and the ratio is multiplied back.
        # S11 lists a split after the observation, which the history cannot reflect yet.
        self.write_fallback(history, {"S04": [{"date": "2027-02-10", "ratio": 3.0}],
                                      "S11": [{"date": "2027-03-01", "ratio": 2.0}]})
        self.write_index()
        row = self.score()
        self.assertEqual(row["status"], "scored", row.get("reasons"))
        self.assertEqual((row["with_outcome"], row["missing"], row["fallback_capture_admitted"],
                          row["closes_from_fallback"]), (12, [], True, 2))
        by = {o["symbol"]: o for o in row["outcomes"]}
        self.assertAlmostEqual(by["S04"]["realized_return"], -.05)
        self.assertAlmostEqual(by["S11"]["realized_return"], .04)
        self.assertEqual(by["S04"]["close_source"], f"history-of-capture-{CUT2}")
        # A first-published close is never replaced by the history.
        self.assertAlmostEqual(by["S07"]["realized_return"], .02)
        self.assertEqual(by["S07"]["close_source"], "first-published-s21-snapshot")

    def test_without_a_daily_snapshot_the_month_is_scored_from_the_stamped_history(self):
        self.write_fallback(self.closes())
        self.write_index()
        row = self.score()
        self.assertEqual(row["status"], "scored", row.get("reasons"))
        self.assertEqual((row["close_source"], row["closes_from_fallback"], row["with_outcome"]), (None, 12, 12))
        by = {o["symbol"]: o for o in row["outcomes"]}
        self.assertAlmostEqual(by["S01"]["realized_return"], (96 + .5) / 100 - 1)
        self.assertAlmostEqual(by["S03"]["realized_return"], (2 * 51 + 2 * .25) / 100 - 1)
        self.assertEqual(row["extreme_returns"], ["S10"])

    def test_the_history_counts_only_from_an_admitted_capture(self):
        self.write_index()
        # Stamped after its deadline, the next possible open after 26-feb: not admitted.
        self.write_fallback(self.closes(), stamped=datetime(2027, 3, 1, 14, 0, tzinfo=UTC))
        self.assertEqual(self.score()["status"], "blocked-closes")
        # Admitted, but its market carries no zoned collection time to date its splits.
        self.write_fallback(self.closes(), generated_at="2027-02-26T22:10:00")
        self.assertEqual(self.score()["status"], "blocked-closes")
        self.write_fallback(self.closes())
        self.assertEqual(self.score()["status"], "scored")

    def test_series_eligibility_follows_the_activation_record(self):
        model = "a" * 64
        activation = {"first_eligible_cut": "2027-01-29", "code_cohort": {"model_sha256": model}}
        at = lambda cut, sha=model: {"cut": cut, "evidence": {"model_sha256": sha}}
        blockers = lambda act, capture: ic.series_eligibility(act, capture)["eligibility_blockers"]
        self.assertEqual(blockers(None, at("2027-01-29")), ["activation-not-recorded"])
        self.assertEqual(blockers(activation, at(CUT)), ["before-first-eligible-cut"])
        self.assertEqual(blockers(activation, at("2027-02-26", "b" * 64)), ["different-code-cohort"])
        self.assertEqual(blockers(activation, at("2027-01-29", None)), ["different-code-cohort"])
        self.assertEqual(blockers({**activation, "first_eligible_cut": None}, at("2027-01-29")),
                         ["before-first-eligible-cut"])
        self.assertEqual(blockers(activation, at("2027-02-25")), ["not-a-month-end-cut"])
        for cut in ("2027-01-29", "2027-02-26"):
            self.assertTrue(ic.series_eligibility(activation, at(cut))["confirmatory_series_eligible"])

    def test_a_month_enters_the_series_without_the_account_cash_flows(self):
        self.write_daily(self.closes())
        self.write_index()
        rel = f"{va.CAPTURES}/origins/{CUT}.json.gz"
        capture = json.loads(gzip.decompress((self.root / rel).read_bytes()))
        # The synthetic repository has no issuer history or SEC declaration: the account fails stage 2.
        admission = va.admit_origin(self.root, rel, self.stamps)
        self.assertFalse(va.cashflows_ready(self.root, admission, self.stamps, date(2027, 2, 27))["ready"])
        activation = {"first_eligible_cut": CUT, "code_cohort": {"model_sha256": capture["evidence"]["model_sha256"]}}
        row = self.score(activation=activation)
        self.assertEqual(row["status"], "scored", row.get("reasons"))
        self.assertEqual((row["confirmatory_series_eligible"], row["eligibility_blockers"]), (True, []))

    def test_repository_audit_reports_every_origin_without_inference(self):
        report = ic.audit(ROOT)
        self.assertEqual((report["schema"], report["test"]), ("v3-ranking-ic-v1", "ranking_ic:21"))
        self.assertFalse(report["formal_inference"])
        self.assertEqual(report["origins"], len(report["rows"]))
        statuses = {"no-capture", "blocked-stage-1", "blocked-stock-signals", "immature", "blocked-closes",
                    "unscored-fewer-than-10-stocks", "unscored-constant-scores-or-outcomes", "scored"}
        self.assertTrue(all(r["status"] in statuses and not r["formal_inference"] for r in report["rows"]))
        self.assertLessEqual(report["scored_eligible"], report["scored"])

if __name__ == "__main__":
    unittest.main()
