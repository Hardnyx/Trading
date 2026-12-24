"""Code cohort of the monthly capture: the modules it loads. No network, no scores."""
import hashlib
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts import capture_cohort as cc
from scripts import v3_activation as act
from scripts.prospective_study_registry import verify_published_sources

ROOT = Path(__file__).resolve().parents[1]
CAPTURE = (ROOT / "scripts/capture_full_engine_origin.mjs").as_uri()
# Every static import form the walk must follow, plus code it must leave out.
TREE = {
    "scripts/capture_full_engine_origin.mjs":
        "import {readFileSync} from 'node:fs';\n"
        "import {\n  run,\n  plan as p\n} from '../dist/assets/js/composer.mjs?v=0.35.0';\n",
    "scripts/seal_forecast.mjs":
        "import './capture_full_engine_origin.mjs';\nexport * from \"../dist/assets/js/policy.mjs\";\n",
    "dist/assets/js/composer.mjs":
        "import * as random from './random.mjs#seed';\nexport {draw} from'./sub/draw.mjs';\n",
    "dist/assets/js/random.mjs": "export const seed=1;",
    "dist/assets/js/sub/draw.mjs": "import {seed} from '../random.mjs';export const draw=seed;",
    "dist/assets/js/policy.mjs": "export const MODEL_VERSION='0.35.0';",
    "dist/assets/js/composer-worker.mjs": "import {run} from './composer.mjs';",
    "dist/assets/js/app.mjs": "import './ui/views.mjs';",
    "dist/assets/js/ui/views.mjs": "export const view=1;",
}
LOADED = ["dist/assets/js/composer.mjs", "dist/assets/js/policy.mjs", "dist/assets/js/random.mjs",
          "dist/assets/js/sub/draw.mjs", "scripts/capture_full_engine_origin.mjs",
          "scripts/seal_forecast.mjs"]
# A loaded module with this text must stop the walk.
FAILURES = [
    ("const m=await import('./policy.mjs');", "loads code at run time"),
    ("const w=new Worker('./robust-worker.mjs');", "loads code at run time"),
    ("import {createRequire} from 'node:module';", "loads code at run time"),
    ("eval(source);", "loads code at run time"),
    ("import _ from 'lodash';", "imports a package: lodash"),
    ("import x from '/assets/js/random.mjs';", "imports a package"),
    ("import x from '../../../outside.mjs';", "outside the code cohort paths"),
    ("import data from './table.json' with {type:'json'};", "outside the code cohort paths"),
    ("import x from './missing.mjs';", "missing.mjs is imported by the capture but cannot be read"),
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def reader(files):
    def read(path):
        if path not in files:
            raise FileNotFoundError(path)
        return files[path]
    return read


def write(root, files):
    for path, text in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


def node_maps(roots):
    """sourceHashMap of capture_full_engine_origin.mjs on each root, or the error it raises."""
    script = ("const m=await import(process.argv[1]);const out=[];"
              "for(const root of process.argv.slice(2)){"
              "try{out.push(m.sourceHashMap(root));}catch(e){out.push({error:e.message});}}"
              "console.log(JSON.stringify(out));")
    run = subprocess.run(["node", "--input-type=module", "-e", script, CAPTURE, *map(str, roots)],
                         capture_output=True, text=True)
    if run.returncode:
        raise AssertionError(run.stderr)
    return json.loads(run.stdout)


class CaptureCohortTests(unittest.TestCase):
    def test_the_walk_follows_every_static_import_form(self):
        self.assertEqual(cc.capture_modules(reader(TREE)), LOADED)

    def test_code_the_capture_does_not_load_stays_out(self):
        changed = {**TREE, "dist/assets/js/composer-worker.mjs": "changed", "dist/assets/js/app.mjs": "changed",
                   "dist/assets/js/ui/views.mjs": "changed", "dist/assets/js/ui/added.mjs": "new view"}
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            write(Path(first), TREE)
            write(Path(second), changed)
            self.assertEqual(act.tree_source_hashes(Path(first)), act.tree_source_hashes(Path(second)))
            self.assertEqual(sorted(act.tree_source_hashes(Path(first))), LOADED)
            write(Path(second), {"dist/assets/js/sub/draw.mjs": "import {seed} from '../random.mjs';"})
            self.assertNotEqual(act.tree_source_hashes(Path(first)), act.tree_source_hashes(Path(second)))

    def test_an_interface_module_the_capture_starts_to_load_joins_the_cohort(self):
        files = {**TREE, "dist/assets/js/random.mjs": "import '../js/ui/views.mjs';export const seed=1;"}
        self.assertIn("dist/assets/js/ui/views.mjs", cc.capture_modules(reader(files)))

    def test_the_walk_fails_closed_when_it_could_miss_code_that_runs(self):
        for text, why in FAILURES:
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, re.escape(why)):
                cc.capture_modules(reader({**TREE, "dist/assets/js/random.mjs": text}))

    def test_cohort_paths(self):
        for path in ("scripts/seal_forecast.mjs", "dist/assets/js/ui/views.mjs", "dist/assets/js/a/b.mjs"):
            self.assertTrue(cc.cohort_path(path), path)
        for path in ("scripts/../dist/x.mjs", "dist/assets/js/../x.mjs", "dist/assets/data/x.json",
                     "docs/x.mjs", "scripts/sub/x.mjs", "dist/assets/js/x.js"):
            self.assertFalse(cc.cohort_path(path), path)

    def test_javascript_and_python_find_the_same_cohort_and_failures(self):
        cases = [TREE, {**TREE, "dist/assets/js/random.mjs": "import '../js/ui/views.mjs';"}]
        cases += [{**TREE, "dist/assets/js/random.mjs": text} for text, _ in FAILURES]
        with tempfile.TemporaryDirectory() as folder:
            roots = [Path(folder) / str(index) for index in range(len(cases))]
            for root, files in zip(roots, cases):
                write(root, files)
            for root, js in zip(roots, node_maps(roots)):
                try:
                    python = act.tree_source_hashes(root)
                except ValueError as error:
                    self.assertEqual(js, {"error": str(error)})
                else:
                    self.assertEqual(js, python)

    def test_a_published_source_map_must_be_exactly_the_loaded_modules(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write(root, TREE)

            def git(*args):
                return subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid",
                                       "-c", "commit.gpgsign=false", *args], cwd=root, check=True,
                                      capture_output=True, text=True).stdout.strip()

            git("init", "-q")
            git("add", "-A")
            git("commit", "-q", "-m", "capture")
            commit = git("rev-parse", "HEAD")
            hashes = {path: sha((root / path).read_bytes()) for path in LOADED}
            verify_published_sources(root, commit, hashes)
            short = {path: digest for path, digest in hashes.items() if path != "dist/assets/js/random.mjs"}
            extra = {**hashes, "dist/assets/js/composer-worker.mjs":
                     sha((root / "dist/assets/js/composer-worker.mjs").read_bytes())}
            for wrong in (short, extra):
                with self.assertRaisesRegex(ValueError, "differs from the modules the published capture loads"):
                    verify_published_sources(root, commit, wrong)
            with self.assertRaisesRegex(ValueError, "Published code differs from source hash"):
                verify_published_sources(root, commit, {**hashes, "dist/assets/js/random.mjs": "0" * 64})
            # A module the published capture loads but the commit lacks fails closed.
            (root / "dist/assets/js/random.mjs").unlink()
            git("commit", "-q", "-am", "drop a loaded module")
            with self.assertRaisesRegex(ValueError, "missing from first forecast publication"):
                verify_published_sources(root, git("rev-parse", "HEAD"), hashes)

    def test_the_repository_cohort_is_the_capture_closure(self):
        tree = act.tree_source_hashes(ROOT)
        self.assertEqual(sorted(tree), cc.capture_modules(lambda path: (ROOT / path).read_text(encoding="utf-8")))
        self.assertTrue(set(cc.ENTRIES) <= set(tree))
        self.assertTrue(all(cc.cohort_path(path) for path in tree))
        engine_tree = {path.relative_to(ROOT).as_posix() for path in (ROOT / "dist/assets/js").rglob("*.mjs")}
        self.assertTrue(set(tree) - set(cc.ENTRIES) <= engine_tree)


if __name__ == "__main__":
    unittest.main()
