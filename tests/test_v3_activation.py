"""Dated v3 activation record on synthetic captures; no network, no scores."""
import gzip
import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

from scripts import v3_activation as act
from scripts import v3_admission as va

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {"dist/assets/js/a.mjs": "0" * 64, "scripts/seal_forecast.mjs": "1" * 64}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def at(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def capture(root, cut, source_map=SOURCES):
    """A synthetic capture the stage-1 audit admits when stamped in time."""
    base = root / va.CAPTURES
    (base / "inputs").mkdir(parents=True, exist_ok=True)
    (base / "origins").mkdir(exist_ok=True)
    market, vol = f'{{"m":"{cut}"}}'.encode(), f'{{"v":"{cut}"}}'.encode()
    (base / f"inputs/{cut}.market.json.gz").write_bytes(gzip.compress(market, mtime=0))
    (base / f"inputs/{cut}.volatility.json.gz").write_bytes(gzip.compress(vol, mtime=0))
    proposal = json.dumps({"positions": [{"symbol": "SPY", "weight": .95}, {"symbol": "CASH", "weight": .05}],
                           "trade_plan": {"total": 1}})
    policy, sources = json.dumps({"seed": 1}), json.dumps(source_map)
    signals = json.dumps({"schema": "full-engine-stock-signals-v1", "status": "sealed", "cut": cut, "rows": []})
    record = {"cut": cut, "engine_version": "0.35.0", "price_kernel_version": "1.0.0",
              "reference_id": "default-20261024-4-regimes-v2",
              "input_market_archive": f"inputs/{cut}.market.json.gz",
              "input_volatility_archive": f"inputs/{cut}.volatility.json.gz",
              "proposal_json": proposal, "policy_json": policy, "source_hashes_json": sources,
              "stock_signals_json": signals,
              "evidence": {"market_sha256": sha(market), "risk_calibration_sha256": sha(vol), "inputs_sha256": "x",
                           "model_sha256": sha(sources.encode()), "policy_sha256": sha(policy.encode()),
                           "forecast_sha256": sha(proposal.encode()), "signals_sha256": sha(signals.encode())}}
    origin = base / f"origins/{cut}.json.gz"
    origin.write_bytes(gzip.compress(json.dumps(record).encode(), mtime=0))
    return {p.relative_to(root).as_posix(): sha(p.read_bytes()) for p in base.rglob(f"{cut}*.gz")}


class ActivationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "docs").mkdir()
        shutil.copy(ROOT / act.CONTRACT, self.root / act.CONTRACT)

    def tearDown(self):
        self.tmp.cleanup()

    def admitted_december(self):
        files = capture(self.root, "2026-12-31")
        return [(at("2026-12-31T23:40:00Z"), files)]

    def test_without_a_record_the_cohort_stays_closed(self):
        self.assertEqual(act.verify(self.root, stamps=[]), {"activated": False, "confirmatory_collection_open": False})
        with self.assertRaisesRegex(ValueError, "no monthly capture is admitted"):
            act.record(self.root, date(2027, 1, 1), stamps=[])
        late = [(at("2027-01-01T14:00:00Z"), capture(self.root, "2026-12-31"))]
        with self.assertRaisesRegex(ValueError, "no monthly capture is admitted"):
            act.record(self.root, date(2027, 1, 1), stamps=late)
        self.assertFalse((self.root / act.RECORD).exists())

    def test_the_first_eligible_cut_follows_the_recording_day(self):
        self.assertEqual(act.first_eligible_cut(date(2026, 12, 31)), date(2027, 1, 29))
        self.assertEqual(act.first_eligible_cut(date(2027, 1, 1)), date(2027, 1, 29))
        # A cut on the recording day does not count.
        self.assertEqual(act.first_eligible_cut(date(2027, 1, 29)), date(2027, 2, 26))
        # Memorial Day 2027 is the last weekday of May; the May cut is the Friday before.
        self.assertEqual(act.first_eligible_cut(date(2027, 5, 1)), date(2027, 5, 28))
        self.assertEqual(act.first_eligible_cut(date(2027, 5, 28)), date(2027, 6, 30))
        self.assertEqual(act.close_utc(date(2027, 1, 29)), at("2027-01-29T21:00:00Z"))
        self.assertEqual(act.close_utc(date(2027, 5, 28)), at("2027-05-28T20:00:00Z"))

    def test_record_names_the_first_admitted_capture_and_reproduces(self):
        stamps = self.admitted_december()
        result = act.record(self.root, date(2027, 1, 1), stamps=stamps)
        first = result["first_admitted_capture"]
        self.assertEqual((first["cut"], first["held_symbols"], first["confirmatory_eligible"]),
                         ("2026-12-31", ["SPY"], False))
        self.assertEqual(first["stage2_observations_count_after"], "2027-02-12")
        self.assertEqual((result["first_eligible_cut"], result["first_eligible_close_utc"]),
                         ("2027-01-29", "2027-01-29T21:00:00+00:00"))
        self.assertEqual(result["code_cohort"]["model_sha256"], sha(json.dumps(SOURCES).encode()))
        self.assertEqual((result["formal_inference_enabled"], result["outcomes_read"]), (False, 0))
        summary = act.verify(self.root, stamps=stamps, now=at("2027-01-02T00:00:00Z"), tree=SOURCES)
        self.assertEqual((summary["first_eligible_cut"], summary["record_stamped_utc"]), ("2027-01-29", None))
        with self.assertRaisesRegex(ValueError, "never rewritten"):
            act.record(self.root, date(2027, 1, 2), stamps=stamps)

    def test_the_blockers_are_the_contract_ones(self):
        contract = json.loads((ROOT / act.CONTRACT).read_text(encoding="utf-8"))
        self.assertEqual(set(act.BLOCKERS), set(contract["activation"]["remaining_blockers"]))
        self.assertFalse(contract["post_hoc_changes_permitted"])

    def test_a_record_dated_before_its_admitting_stamps_is_refused(self):
        stamps = [(at("2027-01-01T13:00:00Z"), capture(self.root, "2026-12-31"))]
        with self.assertRaisesRegex(ValueError, "precedes the stamps"):
            act.record(self.root, date(2026, 12, 31), stamps=stamps)
        self.assertEqual(act.record(self.root, date(2027, 1, 1), stamps=stamps)["first_eligible_cut"], "2027-01-29")

    def test_the_earliest_admitted_capture_is_the_one_recorded(self):
        stamps = self.admitted_december()
        stamps.append((at("2027-01-29T23:00:00Z"), capture(self.root, "2027-01-29")))
        result = act.record(self.root, date(2027, 2, 1), stamps=stamps, dry_run=True)
        self.assertEqual((result["first_admitted_capture"]["cut"], result["first_eligible_cut"]),
                         ("2026-12-31", "2027-02-26"))
        self.assertFalse((self.root / act.RECORD).exists())

    def test_an_edited_record_or_contract_fails_verification(self):
        stamps = self.admitted_december()
        act.record(self.root, date(2027, 1, 1), stamps=stamps)
        path = self.root / act.RECORD
        original = path.read_text(encoding="utf-8")
        path.write_text(original.replace('"first_eligible_cut": "2027-01-29"', '"first_eligible_cut": "2026-12-31"'))
        with self.assertRaisesRegex(ValueError, "first_eligible_cut"):
            act.verify(self.root, stamps=stamps, now=at("2027-01-02T00:00:00Z"), tree=SOURCES)
        path.write_text(original)
        contract = self.root / act.CONTRACT
        contract.write_bytes(contract.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "frozen v3 contract"):
            act.verify(self.root, stamps=stamps, now=at("2027-01-02T00:00:00Z"), tree=SOURCES)

    def test_altered_capture_bytes_fail_verification(self):
        stamps = self.admitted_december()
        act.record(self.root, date(2027, 1, 1), stamps=stamps)
        market = self.root / va.CAPTURES / "inputs/2026-12-31.market.json.gz"
        market.write_bytes(gzip.compress(b'{"m":"other"}', mtime=0))
        with self.assertRaisesRegex(ValueError, "no monthly capture is admitted"):
            act.verify(self.root, stamps=stamps, now=at("2027-01-02T00:00:00Z"), tree=SOURCES)

    def test_the_record_needs_its_own_stamp_before_the_first_eligible_close(self):
        stamps = self.admitted_december()
        act.record(self.root, date(2027, 1, 1), stamps=stamps)
        digest = sha((self.root / act.RECORD).read_bytes())
        before_close = at("2027-01-29T20:59:00Z")
        self.assertIsNone(act.verify(self.root, stamps=stamps, now=before_close, tree=SOURCES)["record_stamped_utc"])
        with self.assertRaisesRegex(ValueError, "no stamp before the close"):
            act.verify(self.root, stamps=stamps, now=at("2027-01-29T21:00:00Z"), tree=SOURCES)
        late = stamps + [(at("2027-01-29T22:00:00Z"), {act.RECORD: digest})]
        with self.assertRaisesRegex(ValueError, "no stamp before the close"):
            act.verify(self.root, stamps=late, now=at("2027-02-01T00:00:00Z"), tree=SOURCES)
        timely = stamps + [(at("2027-01-04T23:00:00Z"), {act.RECORD: digest})]
        self.assertEqual(act.verify(self.root, stamps=timely, now=at("2027-02-01T00:00:00Z"),
                                    tree=SOURCES)["record_stamped_utc"], "2027-01-04T23:00:00+00:00")

    def test_a_change_to_the_cohort_code_after_activation_fails(self):
        stamps = self.admitted_december()
        act.record(self.root, date(2027, 1, 1), stamps=stamps)
        changed = {**SOURCES, "dist/assets/js/a.mjs": "2" * 64, "dist/assets/js/new.mjs": "3" * 64}
        with self.assertRaisesRegex(ValueError, "dist/assets/js/a.mjs, dist/assets/js/new.mjs$"):
            act.verify(self.root, stamps=stamps, now=at("2027-01-02T00:00:00Z"), tree=changed)

    def test_only_a_change_to_code_the_capture_loads_breaks_the_cohort(self):
        loaded = {"scripts/capture_full_engine_origin.mjs": "import {a} from '../dist/assets/js/a.mjs?v=0.35.0';",
                  "scripts/seal_forecast.mjs": "import './capture_full_engine_origin.mjs';",
                  "dist/assets/js/a.mjs": "export const a=1;"}
        unloaded = {"dist/assets/js/app.mjs": "import './ui/views.mjs';", "dist/assets/js/ui/views.mjs": "1",
                    "dist/assets/js/composer-worker.mjs": "import {a} from './a.mjs';"}

        def put(files):
            for path, text in files.items():
                (self.root / path).parent.mkdir(parents=True, exist_ok=True)
                (self.root / path).write_text(text, encoding="utf-8")

        put({**loaded, **unloaded})
        tree = act.tree_source_hashes(self.root)
        self.assertEqual(sorted(tree), sorted(loaded))
        files = capture(self.root, "2026-12-31", tree)
        stamps = [(at("2026-12-31T23:40:00Z"), files)]
        act.record(self.root, date(2027, 1, 1), stamps=stamps)
        put({path: "changed" for path in unloaded} | {"dist/assets/js/ui/added.mjs": "new view"})
        self.assertTrue(act.verify(self.root, stamps=stamps, now=at("2027-01-02T00:00:00Z"))["code_cohort_unchanged"])
        put({"dist/assets/js/a.mjs": "import './b.mjs';export const a=1;", "dist/assets/js/b.mjs": "1"})
        with self.assertRaisesRegex(ValueError, "dist/assets/js/a.mjs, dist/assets/js/b.mjs$"):
            act.verify(self.root, stamps=stamps, now=at("2027-01-02T00:00:00Z"))

    def test_the_cohort_tree_matches_the_capture_code(self):
        script = ("const m=await import(process.argv[1]);"
                  "console.log(JSON.stringify(m.sourceHashMap(process.argv[2])));")
        module = (ROOT / "scripts/capture_full_engine_origin.mjs").as_uri()
        run = subprocess.run(["node", "--input-type=module", "-e", script, module, str(ROOT)],
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), act.tree_source_hashes(ROOT))

    def test_the_stamp_run_writes_nothing_until_a_capture_is_admitted(self):
        now = at("2027-01-01T00:00:00Z")
        self.assertEqual(act.record_once_admitted(self.root, date(2027, 1, 1), stamps=[], now=now, tree=SOURCES),
                         {"recorded": False,
                          "reason": "no monthly capture is admitted at stage 1; the cohort stays closed"})
        late = [(at("2027-01-01T14:00:00Z"), capture(self.root, "2026-12-31"))]
        self.assertFalse(act.record_once_admitted(self.root, date(2027, 1, 1), stamps=late, now=now,
                                                  tree=SOURCES)["recorded"])
        self.assertFalse((self.root / act.RECORD).exists())

    def test_the_stamp_run_that_first_admits_a_capture_writes_the_record_once(self):
        stamps, now = self.admitted_december(), at("2027-01-01T00:00:00Z")
        written = act.record_once_admitted(self.root, date(2026, 12, 31), stamps=stamps, now=now, tree=SOURCES)
        self.assertTrue(written["recorded"])
        stored = json.loads((self.root / act.RECORD).read_text(encoding="utf-8"))
        self.assertEqual(stored, written["record"])
        self.assertEqual((stored["recorded_day_utc"], stored["first_eligible_cut"]), ("2026-12-31", "2027-01-29"))
        before = (self.root / act.RECORD).read_bytes()
        later = stamps + [(at("2027-01-29T23:00:00Z"), capture(self.root, "2027-01-29"))]
        self.assertEqual(act.record_once_admitted(self.root, date(2027, 2, 1), stamps=later, now=now, tree=SOURCES),
                         {"recorded": False, "reason": "an activation record already exists and is never rewritten"})
        self.assertEqual((self.root / act.RECORD).read_bytes(), before)

    def test_the_stamp_run_keeps_no_record_that_does_not_verify(self):
        stamps, now = self.admitted_december(), at("2027-01-01T00:00:00Z")
        changed = {**SOURCES, "dist/assets/js/a.mjs": "2" * 64}
        with self.assertRaisesRegex(ValueError, "files of the activated code cohort changed"):
            act.record_once_admitted(self.root, date(2027, 1, 1), stamps=stamps, now=now, tree=changed)
        self.assertFalse((self.root / act.RECORD).exists())
        contract = self.root / act.CONTRACT
        contract.write_bytes(contract.read_bytes() + b"\n")
        self.assertFalse(act.record_once_admitted(self.root, date(2027, 1, 1), stamps=[], now=now,
                                                  tree=SOURCES)["recorded"])
        with self.assertRaisesRegex(ValueError, "frozen v3 contract"):
            act.record_once_admitted(self.root, date(2027, 1, 1), stamps=stamps, now=now, tree=SOURCES)
        self.assertFalse((self.root / act.RECORD).exists())

    def test_once_admitted_only_goes_with_a_real_record(self):
        for argv in (["verify", "--once-admitted"], ["record", "--once-admitted", "--dry-run"]):
            with self.subTest(argv=argv), self.assertRaises(SystemExit):
                act.main(argv)

    def test_the_repository_record_verifies(self):
        # Closed until a record exists; afterwards this guards the record and the cohort code.
        result = act.verify(ROOT)
        self.assertEqual(result["confirmatory_collection_open"], result["activated"])


if __name__ == "__main__":
    unittest.main()
