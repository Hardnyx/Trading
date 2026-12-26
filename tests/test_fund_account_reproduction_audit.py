"""The fund account reproduction audit, tied to the reviews it covers and to the text that quotes it."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "docs/auditorias/cuentas-fondos-2026-12-24.json"
FUND = ROOT / "docs/fondo-v2.md"
PLAN = ROOT / "docs/plan-validacion-predictiva.md"
WINDOW = ("2026-12-09", "2026-12-21")
FIELDS = {"value", "current[].weight", "drift", "reason"}


def dollars(x):
    whole, cents = f"{x:,.2f}".split(".")
    return whole.replace(",", ".") + "," + cents


class FundAccountReproductionAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(ARCHIVE.read_text(encoding="utf-8"))
        cls.fund = " ".join(FUND.read_text(encoding="utf-8").split())
        cls.plan = " ".join(PLAN.read_text(encoding="utf-8").split())

    def reviews(self, policy, last):
        return {p.stem: json.loads(p.read_text(encoding="utf-8"))
                for p in sorted((ROOT / "data/fund" / policy / "reviews").glob("*.json")) if p.stem <= last}

    def test_the_audit_covers_every_review_of_both_funds(self):
        self.assertEqual(self.audit["schema"], "fund-account-reproduction-audit-v1")
        self.assertEqual(sorted(self.audit["funds"]), ["fondo-v2", "fondo-v3"])
        for policy, fund in self.audit["funds"].items():
            reviews = self.reviews(policy, fund["last_date"])
            self.assertEqual([r["date"] for r in fund["rows"]], sorted(reviews), policy)
            for row in fund["rows"]:
                review = reviews[row["date"]]
                self.assertEqual((row["sealed_value"], row["status"]), (review["value"], review["status"]), row["date"])
                self.assertEqual(row["reproduces"], not row["differing_fields"], row["date"])
                if row["reproduces"]:
                    self.assertLessEqual(abs(row["value_gap"]), 0.01, row["date"])

    def test_the_summary_is_the_rows(self):
        for policy, fund in self.audit["funds"].items():
            rows, differing = fund["rows"], [r for r in fund["rows"] if not r["reproduces"]]
            self.assertEqual((fund["reviews"], fund["reproduce"], fund["differ"]),
                             (len(rows), len(rows) - len(differing), len(differing)), policy)
            self.assertEqual(fund["differing_dates"], [r["date"] for r in differing], policy)
            self.assertEqual(fund["largest_value_gap"], max(abs(r["value_gap"]) for r in differing), policy)

    def test_only_the_reviews_written_before_the_late_distribution_fix_differ_and_they_undervalue(self):
        for policy, fund in self.audit["funds"].items():
            window = [r for r in fund["rows"] if WINDOW[0] <= r["date"] <= WINDOW[1]]
            self.assertEqual(fund["differing_dates"], [r["date"] for r in window], policy)
            for row in window:
                self.assertEqual(row["status"], "hold", row["date"])
                self.assertGreater(row["value_gap"], 0, row["date"])
                self.assertLessEqual(set(row["differing_fields"]), FIELDS, row["date"])

    def test_the_fund_page_and_the_plan_quote_the_audit(self):
        v2, v3 = self.audit["funds"]["fondo-v2"], self.audit["funds"]["fondo-v3"]
        self.assertEqual(v2["reproduce"], v3["reproduce"])
        self.assertEqual(v2["reviews"], v3["reviews"])
        self.assertEqual(v2["differ"], v3["differ"])
        self.assertIn(f"escribe otra vez {v2['reproduce']} de las {v2['reviews']} revisiones de `fondo-v2` y "
                      f"{v3['reproduce']} de las {v3['reviews']} de `fondo-v3`, del 13-nov al 24-dic", self.fund)
        self.assertEqual((v2["rows"][0]["date"], v2["last_date"]), ("2026-11-13", "2026-12-24"))
        self.assertIn(f"Las otras {v2['differ']} de cada fondo, del 9 al 21-dic", self.fund)
        gaps = {p: [r["value_gap"] for r in f["rows"] if not r["reproduces"]] for p, f in self.audit["funds"].items()}
        self.assertIn(f"entre {dollars(min(gaps['fondo-v2']))} $ y {dollars(max(gaps['fondo-v2']))} $ en `fondo-v2` y entre "
                      f"{dollars(min(gaps['fondo-v3']))} $ y {dollars(max(gaps['fondo-v3']))} $ en `fondo-v3`", self.fund)
        last = next(r for r in v2["rows"] if r["date"] == WINDOW[1])
        self.assertIn(f"`fondo-v2` valía {dollars(last['todays_value'])} $ y no {dollars(last['sealed_value'])} $", self.fund)
        # The plan's row of 23 Dec 2026 announced the same figures for 21 Dec.
        self.assertIn(f"({dollars(last['todays_value'])} $ el 21-dic, no {dollars(last['sealed_value'])} $)", self.plan)
        self.assertIn(f"escribe otra vez {v2['reproduce']} de las {v2['reviews']} revisiones de cada fondo. Las {v2['differ']} del 9 "
                      f"al 21-dic", self.plan)
        self.assertIn(f"(hasta {dollars(v2['largest_value_gap'])} $ en `fondo-v2` y {dollars(v3['largest_value_gap'])} $ en "
                      "`fondo-v3`)", self.plan)


if __name__ == "__main__":
    unittest.main()
