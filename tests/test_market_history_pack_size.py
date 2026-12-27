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

if __name__ == "__main__":
    unittest.main()
