"""The refresh's snapshot commit cannot replace a record that another run published.

Runs the shell of the 'Commit the updated snapshot' step, as written in
refresh-data.yml, in throwaway clones of a local bare remote. A run queued behind
another one used to start from its own event's commit (25-oct-2026, run
40212233528), and the rebase keeps this job's side of every conflict."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/refresh-data.yml"
SEAL = "data/forecasts/2026-12-31.json"
CAPTURE = "data/confirmatory/full-engine-v2/origins/2026-12-31.json.gz"
OLD_SEAL = "data/forecasts/2026-12-30.json"
MARKET = "dist/data/market.json"


def commit_step():
    """The run block of the snapshot commit step, without its indentation."""
    text = WORKFLOW.read_text(encoding="utf-8")
    body = text.split("      - name: Commit the updated snapshot\n", 1)[1].split("        run: |\n", 1)[1]
    lines = []
    for line in body.split("\n"):
        if line.strip() and not line.startswith(" " * 10):
            break
        lines.append(line[10:])
    return "\n".join(lines)


class RefreshWritesRecordsOnce(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        self.remote = self.base / "remote.git"
        self.git(self.base, "init", "-q", "--bare", "-b", "main", str(self.remote))
        seed = self.base / "seed"
        self.git(self.base, "init", "-q", "-b", "main", str(seed))
        self.git(seed, "remote", "add", "origin", str(self.remote))
        self.write(seed, {MARKET: '{"price_as_of": "2026-12-30"}\n',
                          "dist/data/market.json.gz": "gz 30\n",
                          "dist/data/volatility.json": "{}\n",
                          "dist/data/risk-calibration.json": "{}\n",
                          "dist/data/simulator-validation.json": "{}\n",
                          "data/snapshots/2026-12/2026-12-30T214500Z.json": "{}\n",
                          "data/holdings/SPY/a.json": "{}\n",
                          OLD_SEAL: '{"seal": "30"}\n'})
        self.git(seed, "add", "-A")
        self.git(seed, "-c", "user.name=test", "-c", "user.email=test@example.invalid", "commit", "-qm", "seed")
        self.git(seed, "push", "-q", "origin", "HEAD:main")

    def git(self, cwd, *args):
        return subprocess.run(["git", *args], cwd=cwd, env=self.env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def clone(self, name):
        path = self.base / name
        self.git(self.base, "clone", "-q", "-b", "main", str(self.remote), str(path))
        return path

    def write(self, repo, files):
        for name, content in files.items():
            path = repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

    def refresh(self, repo):
        """The commit step in a runner's checkout, under GitHub's bash options."""
        env = {**self.env, "GITHUB_OUTPUT": str(self.base / f"{repo.name}.output"), "REPOSITORY_PRIVATE": "false"}
        return subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", commit_step()],
                              cwd=repo, env=env, capture_output=True, text=True)

    def published(self, path):
        return self.git(self.base, "--git-dir", str(self.remote), "show", f"main:{path}")

    def head(self):
        return self.git(self.base, "--git-dir", str(self.remote), "rev-parse", "main")

    def first_capture(self):
        """A run that seals and captures the 31-dic cut and publishes them."""
        first = self.clone("first")
        self.write(first, {SEAL: '{"seal": "first"}\n', CAPTURE: "first capture\n",
                           MARKET: '{"price_as_of": "2026-12-31", "run": "first"}\n',
                           "data/snapshots/2026-12/2026-12-31T214500Z.json": "{}\n"})
        done = self.refresh(first)
        self.assertEqual(done.returncode, 0, done.stderr[-800:])
        self.assertEqual(self.published(SEAL), '{"seal": "first"}')

    def test_a_run_that_started_before_another_published_cannot_replace_its_seal(self):
        stale = self.clone("stale")
        self.first_capture()
        before = self.head()
        self.write(stale, {SEAL: '{"seal": "stale"}\n', CAPTURE: "stale capture\n",
                           MARKET: '{"price_as_of": "2026-12-31", "run": "stale"}\n',
                           "data/snapshots/2026-12/2026-12-31T234500Z.json": "{}\n"})
        done = self.refresh(stale)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("Refusing to replace records already on main", done.stderr)
        self.assertIn(SEAL, done.stderr)
        self.assertIn(CAPTURE, done.stderr)
        self.assertEqual(self.head(), before)
        self.assertEqual(self.published(SEAL), '{"seal": "first"}')
        self.assertEqual(self.published(CAPTURE), "first capture")

    def test_a_later_run_from_the_current_main_still_publishes_its_snapshot(self):
        self.first_capture()
        later = self.clone("later")
        self.write(later, {MARKET: '{"price_as_of": "2026-12-31", "run": "later"}\n',
                           "data/snapshots/2026-12/2026-12-31T234500Z.json": "{}\n"})
        done = self.refresh(later)
        self.assertEqual(done.returncode, 0, done.stderr[-800:])
        self.assertEqual(self.published(MARKET), '{"price_as_of": "2026-12-31", "run": "later"}')
        self.assertEqual(self.published(SEAL), '{"seal": "first"}')

    def test_a_stale_run_that_seals_nothing_new_still_publishes_its_snapshot(self):
        stale = self.clone("stale")
        self.first_capture()
        self.write(stale, {MARKET: '{"price_as_of": "2026-12-31", "run": "stale"}\n',
                           "data/snapshots/2026-12/2026-12-31T234500Z.json": "{}\n"})
        done = self.refresh(stale)
        self.assertEqual(done.returncode, 0, done.stderr[-800:])
        self.assertEqual(self.published(MARKET), '{"price_as_of": "2026-12-31", "run": "stale"}')
        self.assertEqual(self.published(SEAL), '{"seal": "first"}')
        self.assertEqual(self.published(CAPTURE), "first capture")

    def test_a_run_cannot_delete_or_edit_a_published_record(self):
        for change in ("delete", "edit"):
            with self.subTest(change=change):
                runner = self.clone("runner-" + change)
                before = self.head()
                if change == "delete":
                    (runner / OLD_SEAL).unlink()
                else:
                    self.write(runner, {OLD_SEAL: '{"seal": "edited"}\n'})
                self.write(runner, {MARKET: '{"price_as_of": "2026-12-31", "run": "%s"}\n' % change})
                done = self.refresh(runner)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn("Refusing to replace records already on main: " + OLD_SEAL, done.stderr)
                self.assertEqual(self.head(), before)
                self.assertEqual(self.published(OLD_SEAL), '{"seal": "30"}')


if __name__ == "__main__":
    unittest.main()
