"""The rehearsal builds a month-end evening without touching the published snapshot."""
import copy
import inspect
import json
import subprocess
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from scripts.exchange_calendar import sessions
from scripts import refresh_data
from scripts.month_end_rehearsal import PUBLISH, evaluate, extend_snapshot, next_cut, stale_main


def snapshot():
    days = sessions(date(2026, 12, 1), date(2026, 12, 24))
    rows = [{"date": d, "close": 100.0 + i, "adj_close": 90.0 + i, "volume": 10} for i, d in enumerate(days)]
    return {"generated_at": "2026-12-25T02:01:16+00:00", "requested_as_of": "2026-12-24", "price_as_of": "2026-12-24",
            "assets": [{"symbol": "SPY", "history": rows, "price": rows[-1]["close"], "price_date": "2026-12-24",
                        "price_observed_at": "2026-12-25T01:57:00+00:00", "change": 0.0,
                        "distribution_index": {"coverage_end": "2026-12-24", "observed_at": "2026-12-25T01:57:00+00:00",
                                               "records": [{"ex_date": "2026-12-23"}]},
                        "issuer_distributions": {"observed_at": "2026-12-18T01:00:00+00:00"}}],
            "macro": [{"id": "DGS10", "date": "2026-12-24", "observed_at": "2026-12-25T01:57:00+00:00",
                       "history": [{"date": "2026-12-24", "value": 4.0}]},
                      {"id": "CPI", "date": "2026-11-01", "history": [{"date": "2026-11-01", "value": 1.0}]}]}


class MonthEndRehearsal(unittest.TestCase):
    def test_the_next_cut_follows_the_registered_calendar(self):
        self.assertEqual(next_cut(date(2026, 12, 24)), date(2026, 12, 31))
        self.assertEqual(next_cut(date(2026, 12, 31)), date(2027, 1, 29))
        self.assertEqual(next_cut(date(2027, 5, 3)), date(2027, 5, 28))

    def test_the_snapshot_reaches_the_cut_with_sessions_only(self):
        original = snapshot()
        before = copy.deepcopy(original)
        collected = datetime(2026, 12, 31, 21, 36, tzinfo=timezone.utc)
        market = extend_snapshot(original, date(2026, 12, 31), collected)
        self.assertEqual(original, before)
        asset = market["assets"][0]
        self.assertEqual([r["date"] for r in asset["history"][-5:]],
                         ["2026-12-24", "2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31"])
        self.assertEqual((market["price_as_of"], market["requested_as_of"], asset["price_date"],
                          asset["distribution_index"]["coverage_end"], market["macro"][0]["date"]), ("2026-12-31",) * 5)
        self.assertEqual((asset["price"], market["macro"][0]["history"][-1]["date"]),
                         (asset["history"][-1]["close"], "2026-12-31"))
        self.assertEqual(datetime.fromisoformat(market["generated_at"]), collected)
        self.assertLess(datetime.fromisoformat(asset["price_observed_at"]), collected)
        # What the providers had already published keeps its own dates.
        self.assertEqual(asset["distribution_index"]["records"], [{"ex_date": "2026-12-23"}])
        self.assertEqual(asset["issuer_distributions"]["observed_at"], "2026-12-18T01:00:00+00:00")
        self.assertEqual(market["macro"][1]["date"], "2026-11-01")
        with self.assertRaises(ValueError):
            extend_snapshot(original, date(2026, 12, 24), collected)

    def test_the_requested_cut_is_the_new_york_date_of_the_collection(self):
        # The snapshot published on 25-dic-2026 was refreshed after midnight in New York,
        # so it requested a holiday; refresh_data.py on the cut evening requests the cut.
        original = snapshot()
        original["generated_at"], original["requested_as_of"] = "2026-12-25T08:49:07+00:00", "2026-12-25"
        evening = datetime(2026, 12, 31, 21, 36, tzinfo=timezone.utc)
        self.assertEqual(extend_snapshot(original, date(2026, 12, 31), evening)["requested_as_of"], "2026-12-31")
        late = datetime(2027, 1, 1, 4, 30, tzinfo=timezone.utc)
        self.assertEqual(extend_snapshot(original, date(2026, 12, 31), late)["requested_as_of"], "2026-12-31")
        after_midnight = datetime(2027, 1, 1, 5, 30, tzinfo=timezone.utc)
        self.assertEqual(extend_snapshot(original, date(2026, 12, 31), after_midnight)["requested_as_of"], "2027-01-01")

    def test_workflow_conditions(self):
        context = {"steps.seal.outcome": "failure", "steps.seal.outputs.new_seal": "false"}
        self.assertTrue(evaluate("steps.seal.outcome == 'failure'", context))
        self.assertFalse(evaluate("${{ steps.seal.outcome == 'failure' && steps.seal.outputs.new_seal == 'true' }}", context))
        self.assertTrue(evaluate("steps.seal.outputs.new_seal != ''", context))
        with self.assertRaises(KeyError):
            evaluate("steps.unknown.outcome == 'failure'", context)

    def test_the_market_is_archived_and_written_as_the_refresh_does(self):
        # refresh_data.main archives the collected market in data/snapshots, then writes
        # dist/data. Until 27-dic-2026 the rehearsal only wrote it and archived nothing.
        main = inspect.getsource(refresh_data.main)
        self.assertLess(main.index("archive_observation(snapshot)"), main.index("write_snapshot(snapshot)"))
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "scripts").mkdir()
            (Path(tmp) / "scripts/refresh_data.py").write_text(
                "import json\n"
                "def archive_observation(s):\n    open('calls', 'a').write('archive ' + json.dumps(s) + '\\n')\n"
                "def write_snapshot(s):\n    open('calls', 'a').write('write ' + json.dumps(s) + '\\n')\n",
                encoding="utf-8")
            market = Path(tmp) / "market.json"
            market.write_text(json.dumps({"price_as_of": "2026-12-31"}), encoding="utf-8")
            # The command Rehearsal.refresh runs in the clone, through bash.
            subprocess.run(["bash", "-e", "-c", f"python3 -c \"{PUBLISH}\" {market}"], cwd=tmp, check=True)
            calls = (Path(tmp) / "calls").read_text(encoding="utf-8").splitlines()
        self.assertEqual(calls, ['archive {"price_as_of": "2026-12-31"}', 'write {"price_as_of": "2026-12-31"}'])


if __name__ == "__main__":
    unittest.main()


class StaleMain(unittest.TestCase):
    """The rehearsal clones the local main branch, so it refuses one behind origin/main."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "test")
        self.first = self.commit("first")
        self.second = self.commit("second")

    def tearDown(self):
        self.folder.cleanup()

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, name):
        (self.root / name).write_text(name)
        self.git("add", name)
        self.git("commit", "-q", "-m", name)
        return self.git("rev-parse", "HEAD")

    def test_a_main_behind_origin_main_is_refused(self):
        self.git("update-ref", "refs/remotes/origin/main", self.second)
        self.git("update-ref", "refs/heads/main", self.first)
        reason = stale_main(self.root)
        self.assertIn(f"local main {self.first[:8]} lacks origin/main {self.second[:8]}", reason)

    def test_a_main_equal_to_or_ahead_of_origin_main_is_rehearsed(self):
        self.git("update-ref", "refs/remotes/origin/main", self.second)
        self.assertIsNone(stale_main(self.root))
        self.git("update-ref", "refs/remotes/origin/main", self.first)
        self.assertIsNone(stale_main(self.root))

    def test_without_origin_main_the_local_main_is_rehearsed_and_without_main_nothing(self):
        self.assertIsNone(stale_main(self.root))
        self.git("branch", "-m", "main", "other")
        self.assertEqual(stale_main(self.root), "there is no local main branch")
