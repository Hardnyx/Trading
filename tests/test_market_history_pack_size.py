"""The pack-size measurement of item 27 removes only the source's rounding of the adjusted close."""
import copy
import json
import unittest

from scripts.market_history_pack_size import LIMIT, dump, stabilize


def market(rows, symbol="LQD"):
    return {"price_as_of": "2026-12-24", "assets": [
        {"symbol": symbol, "price": 110.0, "history": [dict(r) for r in rows]},
        {"symbol": "SPY", "price": 600.0, "history": [{"date": "2026-12-24", "close": 600.0, "adj_close": 600.0, "volume": 9}]},
    ]}


class Stabilize(unittest.TestCase):
    def test_only_rounding_keeps_the_published_value(self):
        published = market([
            {"date": "2026-12-22", "close": 110.0, "adj_close": 100.0, "volume": 5},
            {"date": "2026-12-23", "close": 111.0, "adj_close": 101.0, "volume": 6},
        ])
        new = market([
            {"date": "2026-12-22", "close": 110.5, "adj_close": 100.0 * (1 + 1e-7), "volume": 7},  # rounding
            {"date": "2026-12-23", "close": 111.0, "adj_close": 101.0 * (1 - 0.003), "volume": 6},  # a distribution
            {"date": "2026-12-24", "close": 112.0, "adj_close": 102.0, "volume": 8},  # a new row
        ])
        before = copy.deepcopy(published)
        self.assertEqual(stabilize(new, published), 1)
        self.assertEqual(published, before)
        rows = new["assets"][0]["history"]
        self.assertEqual([r["adj_close"] for r in rows], [100.0, 101.0 * (1 - 0.003), 102.0])
        # Every other field stays as the new download has it.
        self.assertEqual([(r["close"], r["volume"]) for r in rows], [(110.5, 7), (111.0, 6), (112.0, 8)])
        self.assertEqual(new["assets"][1]["history"][0]["adj_close"], 600.0)

    def test_a_change_at_the_limit_is_kept(self):
        published = market([{"date": "2026-12-24", "close": 1.0, "adj_close": 100.0, "volume": 1}])
        new = market([{"date": "2026-12-24", "close": 1.0, "adj_close": 100.0 * (1 + LIMIT * 1.01), "volume": 1}])
        self.assertEqual(stabilize(new, published), 0)
        self.assertEqual(new["assets"][0]["history"][0]["adj_close"], 100.0 * (1 + LIMIT * 1.01))

    def test_an_asset_the_published_version_lacks_keeps_its_values(self):
        published = market([{"date": "2026-12-24", "close": 1.0, "adj_close": 100.0, "volume": 1}], symbol="AGG")
        new = market([{"date": "2026-12-24", "close": 1.0, "adj_close": 100.0 * (1 + 1e-7), "volume": 1}])
        self.assertEqual(stabilize(new, published), 0)

    def test_the_serialization_is_the_refresh_one(self):
        source = (__import__("pathlib").Path(__file__).resolve().parents[1] / "scripts/refresh_data.py").read_text(encoding="utf-8")
        self.assertIn('json.dumps(public, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\\n"', source)
        data = market([{"date": "2026-12-24", "close": 1.5, "adj_close": 0.1 + 0.2, "volume": 3}])
        self.assertEqual(json.loads(dump(data)), data)
        self.assertTrue(dump(data).endswith(b"\n") and b" " not in dump(data))


class ArchivedMeasurement(unittest.TestCase):
    """docs/pendientes.md item 27 quotes the archived run, and the run covers every committed version."""
    ARCHIVE = "docs/auditorias/paquete-mercado-2026-11-27-a-2026-12-27.json"

    @classmethod
    def setUpClass(cls):
        from pathlib import Path
        cls.root = Path(__file__).resolve().parents[1]
        cls.measured = json.loads((cls.root / cls.ARCHIVE).read_text(encoding="utf-8"))
        cls.backlog = " ".join((cls.root / "docs/pendientes.md").read_text(encoding="utf-8").split())
        cls.plan = (cls.root / "docs/plan-validacion-predictiva.md").read_text(encoding="utf-8")

    def test_the_versions_are_every_distinct_committed_market_since_the_date(self):
        import subprocess
        run = self.measured
        self.assertEqual((run["schema"], run["research_only"], run["limit"]), ("market-history-pack-size-v1", True, LIMIT))
        git = lambda *args: subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True, check=True).stdout
        commits = git("log", "--reverse", "--format=%H", f"--since={run['since']}", run["head"], "--", "dist/data/market.json").split()
        distinct, previous = [], None
        for commit in commits:
            blob = git("rev-parse", f"{commit}:dist/data/market.json").strip()
            if blob != previous:
                distinct.append(commit)
                previous = blob
        self.assertEqual([v["commit"] for v in run["versions"]], distinct)
        closes = [v["price_as_of"] for v in run["versions"]]
        self.assertEqual([v["first_of_close"] for v in run["versions"]], [c not in closes[:i] for i, c in enumerate(closes)])
        sizes = run["variants"]
        self.assertEqual(sizes["as_is"]["versions"], len(distinct))
        self.assertEqual(sizes["first_per_close"]["versions"], sum(v["first_of_close"] for v in run["versions"]))

    def test_the_backlog_quotes_the_run(self):
        mb = lambda n: round(n / 1e6)
        cut = lambda a, b: round(100 * (1 - a / b))
        v = self.measured["variants"]
        asis, stab = v["as_is"]["repacked_bytes"], v["stabilized"]["repacked_bytes"]
        kept = [row["stabilized_kept_rows"] for row in self.measured["versions"][1:]]
        thousands = lambda n: f"{n:,}".replace(",", ".")
        for phrase in (
            f"las {v['as_is']['versions']} versiones de `market.json` del 27-nov al 27-dic",
            f"Tal como se guardaron ocupan {mb(asis)} MB",
            f"entre {thousands(min(kept))} y {thousands(max(kept))} filas por versión, ocupan {mb(stab)} MB (−{cut(stab, asis)} %)",
            f"{mb(v['stabilized']['fast_import_pack_bytes'])} MB frente a {mb(v['as_is']['fast_import_pack_bytes'])} "
            f"(−{cut(v['stabilized']['fast_import_pack_bytes'], v['as_is']['fast_import_pack_bytes'])} %)",
            f"deja {mb(v['first_per_close']['repacked_bytes'])} MB (−{cut(v['first_per_close']['repacked_bytes'], asis)} %)",
            f"Con las dos cosas, {mb(v['stabilized_first_per_close']['repacked_bytes'])} MB "
            f"(−{cut(v['stabilized_first_per_close']['repacked_bytes'], asis)} %)",
        ):
            self.assertIn(phrase, self.backlog)
        self.assertIn(f"ocupan {mb(asis)} MB tal como se guardaron, {mb(stab)} MB sin el redondeo (−{cut(stab, asis)} %)", self.plan)



class ArchivedSnapshotMeasurement(unittest.TestCase):
    """The backlog quotes the archived measurement of December's daily snapshots."""
    ARCHIVE = "docs/auditorias/paquete-fotos-2026-12-hasta-2026-12-27.json"

    def test_the_backlog_quotes_the_run(self):
        import subprocess
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        run = json.loads((root / self.ARCHIVE).read_text(encoding="utf-8"))
        backlog = " ".join((root / "docs/pendientes.md").read_text(encoding="utf-8").split())
        self.assertEqual((run["schema"], run["research_only"], run["folder"]), ("snapshot-pack-size-v1", True, "data/snapshots/2026-12"))
        listed = subprocess.run(["git", "ls-tree", "--name-only", f"{run['head']}:{run['folder']}"], cwd=root,
                                capture_output=True, text=True, check=True).stdout.split()
        self.assertEqual(run["files"], sorted(n for n in listed if n.endswith(".json")))
        mb = lambda n: f"{n / 1e6:.1f}".replace(".", ",")
        n = len(run["files"])
        for phrase in (
            f"las {n} de diciembre hasta el 27-dic suman {mb(run['raw_bytes'])} MB y este clon las guarda en "
            f"{mb(run['stored_bytes_in_this_checkout'])} MB, {n - run['stored_as_delta_in_this_checkout']} de ellas sin delta",
            f"Reempaquetadas caben en {mb(run['repacked_bytes'])} MB "
            f"(−{round(100 * (1 - run['repacked_bytes'] / run['stored_bytes_in_this_checkout']))} %)",
        ):
            self.assertIn(phrase, backlog)


def blobs(root, names):
    """The contents of several `commit:path` names from one `git cat-file --batch`."""
    import subprocess
    out = subprocess.run(["git", "cat-file", "--batch"], cwd=root, input="".join(f"{n}\n" for n in names).encode(),
                         capture_output=True, check=True).stdout
    found, at = [], 0
    for name in names:
        end = out.index(b"\n", at)
        header = out[at:end].split()
        if len(header) != 3 or header[1] != b"blob":
            raise ValueError(f"{name}: {out[at:end].decode()}")
        size = int(header[2])
        found.append(out[end + 1:end + 1 + size])
        at = end + 1 + size + 1
    return found


class WorkingTreeMeasurement(unittest.TestCase):
    """Item 27 quotes the checked-out tree of two fixed commits and December's snapshots at the later one."""
    BEFORE, AFTER = "8438af89", "1411c287"

    def test_the_backlog_quotes_the_trees(self):
        import re
        import subprocess
        import zlib
        from datetime import datetime
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        git = lambda *args: subprocess.run(["git", *args], cwd=root, capture_output=True, check=True).stdout

        def tree(commit):
            rows = [line.split("\t", 1) for line in git("ls-tree", "-r", "-l", commit).decode().splitlines()]
            return {path: int(meta.split()[3]) for meta, path in rows if meta.split()[3] != "-"}

        before, after = tree(self.BEFORE), tree(self.AFTER)
        when = lambda commit: datetime.fromisoformat(git("show", "-s", "--format=%cI", commit).decode().strip())
        days = (when(self.AFTER) - when(self.BEFORE)).days
        snapshots = lambda files: sum(s for p, s in files.items() if p.startswith("data/snapshots/"))
        december = sorted(p for p in after if p.startswith("data/snapshots/2026-12/") and p.endswith(".json"))
        raw = blobs(root, [f"{self.AFTER}:{p}" for p in december])
        ignore = re.compile(r"(observed_at|checked_at|collected_at|source_sha256|source_snapshot_sha256)$")
        cores = [json.loads(b, object_pairs_hook=lambda pairs: {k: v for k, v in pairs if not ignore.search(k)})
                 for b in raw]
        repeats = sum(a == b for a, b in zip(cores, cores[1:]))
        packed = sum(len(zlib.compress(b, 6)) for b in raw)
        full = [p for p in after if re.fullmatch(r"\.github/workflows/[^/]+\.yml", p)
                and re.search(r"^\s*fetch-depth:\s*0\s*$", git("show", f"{self.AFTER}:{p}").decode(), re.M)]
        decimal = lambda value, places: f"{value:.{places}f}".replace(".", ",")
        backlog = " ".join((root / "docs/pendientes.md").read_text(encoding="utf-8").split())
        for phrase in (
            f"y {len(full)} flujos la clonan entera",
            f"En `{self.AFTER}` son {len(after):,} archivos y {decimal(sum(after.values()) / 1e9, 2)} GB".replace(",", ".", 1),
            f"en `{self.BEFORE}`, {days} días antes, {round(sum(before.values()) / 1e6)} MB",
            f"En esos {days} días crecieron {round((sum(after.values()) - sum(before.values())) / 1e6)} MB, "
            f"{round((snapshots(after) - snapshots(before)) / 1e6)} de ellos de fotos diarias",
            f"{len(december)} del 1 al 27-dic, de {decimal(sum(after[p] for p in december) / len(december) / 1e6, 2)} MB cada una",
            f"Los {len(full)} flujos con `fetch-depth: 0`",
            f"ocuparían unos {round(packed / 1e6)} MB (−{round(100 * (1 - packed / sum(map(len, raw))))} %)",
            f"quitaría solo {repeats} de {len(december)}",
        ):
            self.assertIn(phrase, backlog)

if __name__ == "__main__":
    unittest.main()
