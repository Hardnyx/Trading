"""Prospective preregistration guards; software tests never assert economic skill."""
import copy
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from scripts.prospective_study_registry import (
    read_contract, check_contract, inspect, candidate_preflight, utc,
    validate_capture_archives, assert_published_before_next_open,
    inspect_blocked_attempt_archives, within_post_close_window, on_cut_evening, iso_day,
    validate_stock_signals,
)

WINDOW_CASES = json.loads((Path(__file__).resolve().parent /
                           "post-close-window-cases.json").read_text(encoding="utf-8"))["cases"]


def candidate():
    return {"schema":"full-engine-first-capture-v2",
        "study":"full-engine-prospective-registration-v2","role":"new-full-engine-only",
        "cut":"2026-11-30","month":"2026-11",
        "issued_at":"2026-11-30T22:00:00Z",
        "market_collected_at":"2026-11-30T21:15:00Z",
        "engine_version":"0.35.0","price_kernel_version":"1.0.0",
        "runtime":{"node":"v22.23.5","v8":"12.4.254.21-node.57","platform":"linux","arch":"x64"},
        "horizons_sessions":[21,63,252],"calibration_end":"2026-11-30",
        "optimizer_executed":True,"orders_recorded":True,
        "evidence":{k:"a"*64 for k in ("market_sha256","inputs_sha256",
            "model_sha256","policy_sha256","risk_calibration_sha256","forecast_sha256",
            "signals_sha256")},
        "realized_returns":None,"scoring":None,"future_outcomes":None}


class ProspectiveStudyRegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg, cls.old = read_contract()

    def test_real_registry_excludes_old_cuts_and_signal_seals(self):
        r = inspect()
        self.assertEqual(r["prior_development_cuts_excluded"],48)
        self.assertGreaterEqual(r["prior_signal_seals_excluded"],2)
        self.assertEqual(r["eligible_mature_months"],0)
        self.assertEqual(r["minimum_eligible_mature_months"],96)
        self.assertFalse(r["minimum_economic_effects_registered"])
        self.assertFalse(r["formal_inference_allowed"])

    def test_cli_verify_runs_and_reports_zero_confirmatory_origins(self):
        repo = Path(__file__).resolve().parents[1]
        output = subprocess.check_output(
            [sys.executable, str(repo / "scripts/prospective_study_registry.py"),
             "--verify"], cwd=repo, text=True)
        report = json.loads(output)
        self.assertEqual(report["prior_development_cuts_excluded"], 48)
        self.assertEqual(report["eligible_mature_months"], 0)
        self.assertFalse(report["formal_inference_allowed"])

    def test_original_input_archives_and_proposal_hashes_are_reconciled(self):
        from pathlib import Path

        def digest(value):
            return hashlib.sha256(value).hexdigest()

        def serialized(value):
            return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

        def archived(root, stamp, issued):
            cut = "2026-11-30"
            market = {"price_as_of": cut, "generated_at": stamp, "assets": [
                {"symbol": "SPY", "price_date": cut, "history": [
                    {"date": cut, "adj_close": 100}]}]}
            volatility = {"as_of": cut, "source_market_generated_at": stamp}
            sources = {"dist/assets/js/module-%s.mjs" % i: "a"*64
                       for i in range(27)}
            sources.update({"scripts/capture_full_engine_origin.mjs": "b"*64,
                            "scripts/seal_forecast.mjs": "c"*64})
            request = {"settings":{"asOf":cut,"informationAsOf":cut,
                                   "seed":20261024,"account":{"enabled":False}}}
            proposal = {"as_of":cut,"information_as_of":cut,
                        "calibration_end":cut,"model_version":"0.35.0",
                        "status":"hold","settings":{"informationAsOf":cut},
                        "positions":[{"symbol":"CASH","weight":1}],
                        "trade_plan":{"orders":[]}}
            signals = {"schema":"full-engine-stock-signals-v1","status":"unavailable","cut":cut,
                       "reason":"No stock in the snapshot","rows":[]}
            original_market = serialized(market).encode()
            original_vol = serialized(volatility).encode()
            meta = {"cut":cut,"market_archive":"inputs/"+cut+".market.json.gz",
                    "volatility_archive":"inputs/"+cut+".volatility.json.gz",
                    "market_sha256":digest(original_market),
                    "volatility_sha256":digest(original_vol),
                    "market_collected_at":stamp,"original_capture_only":True}
            origin = {"cut":cut,"issued_at":issued,
                "market_collected_at":stamp,"engine_version":"0.35.0",
                "status":"hold",
                "input_market_archive":meta["market_archive"],
                "input_volatility_archive":meta["volatility_archive"],
                "input_manifest_json":serialized(meta),
                "source_hashes_json":serialized(sources),
                "policy_json":serialized(request),"proposal_json":serialized(proposal),
                "stock_signals_json":serialized(signals),
                "evidence":{"market_sha256":digest(original_market),
                    "risk_calibration_sha256":digest(original_vol),
                    "inputs_sha256":digest(serialized(meta).encode()),
                    "model_sha256":digest(serialized(sources).encode()),
                    "policy_sha256":digest(serialized(request).encode()),
                    "forecast_sha256":digest(serialized(proposal).encode()),
                    "signals_sha256":digest(serialized(signals).encode())},
                "original_price_vintages_certified":False,
                "source_publication_certified":False,
                "account_cashflows_certified":False,
                "full_engine_confirmatory_eligible":False,
                "production_eligible":False,
                "predictive_validation":"not-established"}
            base = root / "data/confirmatory/full-engine-v2/inputs"
            base.mkdir(parents=True)
            (base / (cut + ".market.json.gz")).write_bytes(gzip.compress(original_market))
            vol_path = base / (cut + ".volatility.json.gz")
            vol_path.write_bytes(gzip.compress(original_vol))
            return origin, sources, proposal, vol_path, original_vol

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "evening"
            origin, sources, proposal, vol_path, original_vol = archived(
                root, "2026-11-30T22:00:00Z", "2026-11-30T23:00:00Z")
            self.assertEqual(validate_capture_archives(root, origin), sources)
            next_morning = copy.deepcopy(origin)
            next_morning["issued_at"] = "2026-12-01T12:06:58.984Z"
            self.assertEqual(validate_capture_archives(root, next_morning), sources)
            next_morning["issued_at"] = "2026-12-01T14:30:00Z"
            with self.assertRaisesRegex(ValueError, "outside the post-close window"):
                validate_capture_archives(root, next_morning)
            # November 2026 clocks: collected and issued next morning before the open.
            late_root = Path(folder) / "next-morning"
            late, *_ = archived(
                late_root, "2026-12-01T12:04:04.106416+00:00", "2026-12-01T12:06:58.984Z")
            with self.assertRaisesRegex(ValueError, "cut evening"):
                validate_capture_archives(late_root, late)
            evening_root = Path(folder) / "before-midnight"
            evening, evening_sources, *_ = archived(
                evening_root, "2026-12-01T04:50:00Z", "2026-12-01T05:20:00Z")
            self.assertEqual(validate_capture_archives(evening_root, evening), evening_sources)
            vol_path.write_bytes(gzip.compress(b'{"as_of":"2026-12-01"}'))
            with self.assertRaisesRegex(ValueError,"Archived original input"):
                validate_capture_archives(root, origin)
            vol_path.write_bytes(gzip.compress(original_vol))
            bad = copy.deepcopy(origin)
            bad["proposal_json"] = serialized({**proposal, "status":"buy"})
            with self.assertRaisesRegex(ValueError,"Frozen serialized proposal"):
                validate_capture_archives(root, bad)
            # The map names the capture's two entry scripts and only cohort paths;
            # verify_published_sources checks it equals the modules the capture loads.
            def with_sources(tree):
                changed = copy.deepcopy(origin)
                changed["source_hashes_json"] = serialized(tree)
                changed["evidence"]["model_sha256"] = digest(serialized(tree).encode())
                return changed
            for entry in ("scripts/capture_full_engine_origin.mjs", "scripts/seal_forecast.mjs"):
                without = {path: value for path, value in sources.items() if path != entry}
                with self.assertRaisesRegex(ValueError, "Incomplete original source tree manifest"):
                    validate_capture_archives(root, with_sources(without))
            for path in ("docs/x.mjs", "dist/assets/js/../x.mjs", "dist/assets/data/x.json"):
                with self.assertRaisesRegex(ValueError, "invalid paths or hashes"):
                    validate_capture_archives(root, with_sources({**sources, path: "d"*64}))
            self.assertEqual(validate_capture_archives(
                root, with_sources({**sources, "dist/assets/js/ui/format.mjs": "d"*64}))
                ["dist/assets/js/ui/format.mjs"], "d"*64)

    def test_sealed_stock_signals_must_match_the_proposal_and_their_own_rows(self):
        cut = "2026-12-31"

        def row(symbol, eligible=True, ret=.08, eps=5.0, price=100.0, exclusion=None):
            fundamental = ret is not None
            ey = eps / price if eps is not None else None
            return {"symbol": symbol, "sector": "Tech", "eligible": eligible,
                    "exclusion": exclusion, "fundamental": fundamental, "expected_return": ret,
                    "filed_eps": eps, "price": price, "price_date": cut, "earnings_yield": ey,
                    "scored": eligible and fundamental and ey is not None}

        rows = [row("AAA", ret=.1), row("BBB", ret=.07), row("CCC", ret=.05),
                row("DDD", eligible=False, ret=None, eps=None, exclusion="Sin BPA")]
        proposal = {"excluded": [{"symbol": "DDD", "reason": "Sin BPA"}, {"symbol": "IWM", "reason": "ETF"}],
                    "model_inputs": {"anchors": [{"symbol": "AAA", "kind": "stock", "annual": .1},
                                                 {"symbol": "SPY", "kind": "etf", "annual": .06},
                                                 {"symbol": "CCC", "kind": "stock", "annual": .05}]}}

        def origin(signal_rows, **extra):
            signals = {"schema": "full-engine-stock-signals-v1", "status": "sealed", "cut": cut,
                       "information_as_of": cut, "stocks": len(signal_rows),
                       "eligible": sum(r["eligible"] for r in signal_rows),
                       "scored": sum(r["scored"] for r in signal_rows), "simulated": 2,
                       "rows": signal_rows, **extra}
            return {"cut": cut, "stock_signals_json": json.dumps(signals)}

        self.assertEqual(validate_stock_signals(origin(rows), proposal),
                         {"status": "sealed", "stocks": 4, "eligible": 3, "scored": 3, "simulated": 2})
        cases = {
            "differ from the anchors": [row("AAA", ret=.11)] + rows[1:],
            "exclusions recorded": rows[:3] + [row("DDD", ret=.02)],
            "filed EPS over the cut price": rows[:1] + [{**rows[1], "earnings_yield": .06}] + rows[2:],
            "sorted by symbol": [rows[1], rows[0]] + rows[2:],
            "Scored flag": rows[:2] + [{**rows[2], "scored": False}] + rows[3:],
            "without a fundamental anchor": rows[:2] + [{**rows[2], "fundamental": False}] + rows[3:],
            "Eligibility and exclusion": rows[:2] + [{**rows[2], "exclusion": "x"}] + rows[3:],
            "Malformed": rows[:3] + [{**rows[3], "extra": 1}],
        }
        for message, changed in cases.items():
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                validate_stock_signals(origin(changed), proposal)
        late = rows[:2] + [{**rows[2], "price_date": "2026-12-30"}] + rows[3:]
        with self.assertRaisesRegex(ValueError, "price date"):
            validate_stock_signals(origin(late), proposal)
        with self.assertRaisesRegex(ValueError, "counts disagree"):
            validate_stock_signals(origin(rows, scored=4), proposal)
        with self.assertRaisesRegex(ValueError, "another cut"):
            validate_stock_signals({**origin(rows), "cut": "2026-11-30"}, proposal)
        unavailable = {"schema": "full-engine-stock-signals-v1", "status": "unavailable", "cut": cut, "rows": []}
        with self.assertRaisesRegex(ValueError, "state their reason"):
            validate_stock_signals({"cut": cut, "stock_signals_json": json.dumps(unavailable)}, proposal)
        unavailable["reason"] = "Historia insuficiente"
        self.assertEqual(validate_stock_signals({"cut": cut, "stock_signals_json": json.dumps(unavailable)},
                                                proposal)["status"], "unavailable")

    def test_exact_original_tests_and_family_preserved(self):
        self.assertTrue(check_contract(self.reg,self.old))
        self.assertEqual(len(self.reg["primary_tests"]),7)

    def test_cannot_shrink_history_or_resampling(self):
        for key in ("minimum_mature_eligible_months","minimum_contiguous_months_for_largest_block"):
            reg=copy.deepcopy(self.reg)
            reg["sampling"][key]=48
            with self.assertRaisesRegex(ValueError,"96-month"):
                check_contract(reg,self.old)
        reg=copy.deepcopy(self.reg)
        reg["bootstrap"]["block_lengths_months"]=[12]
        with self.assertRaisesRegex(ValueError,"block inference"):
            check_contract(reg,self.old)

    def test_prior_and_signal_only_records_are_rejected(self):
        c=candidate()
        self.assertFalse(candidate_preflight(c,self.reg)["confirmatory_eligible"])
        c["cut"]="2026-11-06"
        with self.assertRaisesRegex(ValueError,"precedes registration"):
            candidate_preflight(c,self.reg)
        c=candidate()
        c["role"]="monthly-complete-stock-signal-v1"
        with self.assertRaisesRegex(ValueError,"Signal-only"):
            candidate_preflight(c,self.reg)

    def test_future_inputs_and_scores_cannot_enter_first_capture(self):
        for change,pattern in (
            ({"market_collected_at":"2026-12-01T00:00:00Z"},"Source/issuance"),
            ({"calibration_end":"2026-12-02"},"Future risk"),
            ({"future_outcomes":{"realized":1}},"Realized outcomes"),
            ({"engine_version":"0.36.0"},"Unregistered model"),
            ({"orders_recorded":False},"orders not captured"),
            ({"runtime":None},"runtime"),
            ({"runtime":{"node":"22","v8":"12","platform":"linux","arch":"x64"}},"runtime"),
            ({"runtime":{"node":"v22.23.5","v8":"","platform":"linux","arch":"x64"}},"runtime"),
            ({"runtime":{"node":"v22.23.5","v8":"12","platform":"linux"}},"runtime")):
            c=candidate()
            c.update(change)
            with self.assertRaisesRegex(ValueError,pattern):
                candidate_preflight(c,self.reg)

    def test_cannot_fabricate_effect_sizes_or_open_family(self):
        for key,field,value,pattern in (
            ("economic_effect_thresholds","return_mse",0.1,"Unjustified"),
            ("activation","formal_inference_enabled",True,"silently activated"),
            ("multiplicity","alpha",0.1,"multiplicity"),
        ):
            reg=copy.deepcopy(self.reg)
            reg[key][field]=value
            with self.assertRaisesRegex(ValueError,pattern):
                check_contract(reg,self.old)

    def test_return_target_cannot_drop_arithmetic_log_distinction(self):
        reg=copy.deepcopy(self.reg)
        reg["forecast_target"]="arithmetic total return in USD including distributions"
        with self.assertRaisesRegex(ValueError,"Model/publishing eligibility"):
            check_contract(reg,self.old)

    def test_parent_cannot_be_reclassified_as_independent(self):
        old=copy.deepcopy(self.old)
        old["independent_holdout"]["registered"]=True
        with self.assertRaisesRegex(ValueError,"reclassified"):
            check_contract(self.reg,old)

    def test_first_publication_must_precede_first_next_session_open(self):
        cut = "2026-11-30"
        issue = "2026-11-30T23:00:00Z"
        self.assertTrue(assert_published_before_next_open(
            cut, issue, "2026-12-01T00:10:00Z"))
        with self.assertRaisesRegex(ValueError, "after the earliest"):
            assert_published_before_next_open(
                cut, issue, "2026-12-01T15:00:00Z")
        with self.assertRaisesRegex(ValueError, "predates"):
            assert_published_before_next_open(
                cut, issue, "2026-11-30T20:00:00Z")

    def test_naive_timestamp_is_not_accepted(self):
        with self.assertRaisesRegex(ValueError,"Timezone required"):
            utc("2026-11-30T18:00:00","capture")


    def test_blocked_attempt_original_archives_are_reproducible(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory) / "data/confirmatory/full-engine-v2/attempts"
            (base / "inputs").mkdir(parents=True)
            cut = "2026-11-30"
            market = {"price_as_of":cut, "generated_at":"2026-11-30T22:00:00Z"}
            vol = {"as_of":cut, "source_market_generated_at":market["generated_at"]}
            raw = {key:json.dumps(value).encode() for key,value in
                   (("market", market),("volatility",vol))}
            for key, data in raw.items():
                (base / "inputs" / f"{cut}.{key}.json.gz").write_bytes(gzip.compress(data))
            record = {"schema":"full-engine-first-capture-blocked-attempt-v1",
                      "cut":cut,"month":"2026-11",
                      "issued_at":"2026-11-30T23:00:00Z",
                      "market_collected_at":market["generated_at"],
                      "stage":"daily-origin-seal","reason":"No feasible proposal",
                      "market_sha256":hashlib.sha256(raw["market"]).hexdigest(),
                      "volatility_sha256":hashlib.sha256(raw["volatility"]).hexdigest(),
                      "market_archive":f"attempts/inputs/{cut}.market.json.gz",
                      "volatility_archive":f"attempts/inputs/{cut}.volatility.json.gz",
                      "original_full_engine_forecast_created":False,
                      "full_engine_confirmatory_eligible":False,
                      "eligible_full_engine_cuts_added":0,
                      "future_outcomes":None,
                      "predictive_validation":"not-established"}
            path = base / f"{cut}.json"
            path.write_text(json.dumps(record))
            entries = inspect_blocked_attempt_archives(Path(directory))
            self.assertEqual(len(entries),1)
            self.assertFalse(entries[0]["first_capture_forecast"])
            (base / "inputs" / f"{cut}.market.json.gz").write_bytes(gzip.compress(b'{}'))
            with self.assertRaisesRegex(ValueError,"original archive hash"):
                inspect_blocked_attempt_archives(Path(directory))
            (base / "inputs" / f"{cut}.market.json.gz").write_bytes(
                gzip.compress(raw["market"]))
            record["full_engine_confirmatory_eligible"] = True
            path.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError,"not be classified"):
                inspect_blocked_attempt_archives(Path(directory))

    def test_registry_clocks_match_the_shared_capture_vectors(self):
        for row in WINDOW_CASES:
            with self.subTest(cut=row["cut"], instant=row["instant"]):
                day, instant = iso_day(row["cut"], "cut"), utc(row["instant"], "instant")
                self.assertEqual(within_post_close_window(day, instant),
                                 row["inside"], row["note"])
                self.assertEqual(on_cut_evening(day, instant),
                                 row["cut_evening"], row["note"])

    def test_blocked_attempt_before_next_open_is_kept_and_later_one_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory) / "data/confirmatory/full-engine-v2/attempts"
            (base / "inputs").mkdir(parents=True)
            cut = "2026-11-30"
            collected = "2026-12-01T12:04:04.106416+00:00"
            market = {"price_as_of": cut, "generated_at": collected}
            vol = {"as_of": cut, "source_market_generated_at": collected}
            raw = {key: json.dumps(value).encode() for key, value in
                   (("market", market), ("volatility", vol))}
            for key, data in raw.items():
                (base / "inputs" / f"{cut}.{key}.json.gz").write_bytes(gzip.compress(data))
            record = {"schema": "full-engine-first-capture-blocked-attempt-v1",
                      "cut": cut, "month": "2026-11",
                      "issued_at": "2026-12-01T12:06:58.984Z",
                      "market_collected_at": collected,
                      "stage": "monthly-full-engine-capture",
                      "reason": "Synthetic failure before the next open",
                      "market_sha256": hashlib.sha256(raw["market"]).hexdigest(),
                      "volatility_sha256": hashlib.sha256(raw["volatility"]).hexdigest(),
                      "market_archive": f"attempts/inputs/{cut}.market.json.gz",
                      "volatility_archive": f"attempts/inputs/{cut}.volatility.json.gz",
                      "original_full_engine_forecast_created": False,
                      "full_engine_confirmatory_eligible": False,
                      "eligible_full_engine_cuts_added": 0,
                      "future_outcomes": None,
                      "predictive_validation": "not-established"}
            path = base / f"{cut}.json"
            path.write_text(json.dumps(record))
            self.assertEqual(len(inspect_blocked_attempt_archives(Path(directory))), 1)
            record["issued_at"] = "2026-12-01T14:30:00Z"
            path.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, "before the next session"):
                inspect_blocked_attempt_archives(Path(directory))


if __name__=="__main__":
    unittest.main()
