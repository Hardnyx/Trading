"""The kernel reproduction audit, tied to the ledger it covers and to the text that quotes it."""
import gzip
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "docs/auditorias/reproduccion-nucleo-2026-12-24.json"
REVIEW = ROOT / "docs/revision-operativa-validacion.md"
FORECASTS = ROOT / "data/simulator-validation/forecasts"


class KernelReproductionAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(ARCHIVE.read_text(encoding="utf-8"))
        cls.text = " ".join(REVIEW.read_text(encoding="utf-8").split())
        cls.origins = {}
        for path in sorted(FORECASTS.glob("*.json.gz")):
            if path.name[:10] <= cls.audit["last_date"]:
                with gzip.open(path, "rt", encoding="utf-8") as f:
                    cls.origins[path.name[:10]] = json.load(f)

    def test_the_audit_covers_every_origin_up_to_its_last_date(self):
        self.assertEqual(self.audit["schema"], "kernel-reproduction-audit-v1")
        self.assertEqual([r["date"] for r in self.audit["rows"]], sorted(self.origins))
        self.assertEqual(self.audit["origins"], len(self.origins))
        for row in self.audit["rows"]:
            origin = self.origins[row["date"]]
            self.assertEqual(row["engine_version"], origin["engine_version"])
            self.assertEqual(row["price_kernel_version"], origin["price_kernel_version"])
            self.assertEqual(row["source_kernel_sha256"], origin.get("source_kernel_sha256"))
            self.assertEqual(row["records"], len(origin["records"]))

    def test_the_summary_is_the_rows(self):
        for version, summary in self.audit["by_kernel_version"].items():
            rows = [r for r in self.audit["rows"] if r["price_kernel_version"] == version]
            self.assertEqual(summary["origins"], len(rows))
            self.assertEqual(summary["identical"], sum(r["identical"] for r in rows))
            self.assertEqual(summary["within_tolerance"], sum(r["within_tolerance"] for r in rows))
            self.assertEqual(sorted(summary["source_kernel_hashes"]), sorted({r["source_kernel_sha256"] for r in rows}))
            self.assertEqual(sorted(summary["engine_versions"]), sorted({r["engine_version"] for r in rows}))
        for row in self.audit["rows"]:
            self.assertEqual(row["within_tolerance"], not row["first_differences"])
            if row["identical"]:
                self.assertEqual(row["largest_difference"], 0)

    def test_the_review_quotes_the_audit(self):
        summary = self.audit["by_kernel_version"]["1.0.0"]
        rows = self.audit["rows"]
        self.assertEqual(summary["origins"], summary["identical"])
        self.assertIn(f"Los {summary['origins']} sellos del núcleo 1.0.0, del 27-oct al 24-dic-2026, tienen "
                      f"{len(summary['source_kernel_hashes'])} huellas y {len(summary['engine_versions'])} versiones del motor "
                      f"({' y '.join(summary['engine_versions'])})", self.text)
        self.assertEqual((rows[0]["date"], rows[-1]["date"]), ("2026-10-27", "2026-12-24"))
        self.assertIn("el código de hoy los da otra vez todos, cifra a cifra", self.text)


if __name__ == "__main__":
    unittest.main()
