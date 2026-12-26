"""The fondo-v3 reproduction audit, tied to the reviews it covers and to the text that quotes it."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "docs/auditorias/sombra-fondo-v3-2026-12-24.json"
FUND = ROOT / "docs/fondo-v2.md"
REVIEWS = ROOT / "data/fund/fondo-v3/reviews"


def percent(x, digits=1):
    return f"{100 * x:.{digits}f}".replace(".", ",")


class FundShadowReproductionAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(ARCHIVE.read_text(encoding="utf-8"))
        cls.text = " ".join(FUND.read_text(encoding="utf-8").split())
        cls.reviews = {p.stem: json.loads(p.read_text(encoding="utf-8"))
                       for p in sorted(REVIEWS.glob("*.json")) if p.stem <= cls.audit["last_date"]}

    def test_the_audit_covers_every_review_up_to_its_last_date(self):
        self.assertEqual(self.audit["schema"], "fund-shadow-reproduction-audit-v1")
        rows = self.audit["rows"]
        self.assertEqual([r["date"] for r in rows], sorted(self.reviews))
        self.assertEqual(self.audit["reviews"], len(rows))
        for row in rows:
            review = self.reviews[row["date"]]
            self.assertEqual(row["sealed"]["equity"], review["equity_target"])
            self.assertEqual(row["sealed"]["sigma"], review["volatility"]["sigma"])
            self.assertEqual(row["sealed"]["month_end"], review["volatility"]["month_end"])
            self.assertEqual(row["data_changes_target"], row["todays_archive"]["equity"] != row["sealed"]["equity"])
            if row["code_reproduces"]:
                self.assertEqual(row["own_archive"], row["sealed"])

    def test_the_summary_is_the_rows(self):
        rows = self.audit["rows"]
        self.assertEqual(self.audit["code_reproduces"], sum(r["code_reproduces"] for r in rows))
        self.assertEqual(self.audit["data_changes_target"], sum(r["data_changes_target"] for r in rows))
        for month_end, group in self.audit["by_month_end"].items():
            mine = [r for r in rows if r["sealed"]["month_end"] == month_end]
            self.assertEqual(group["reviews"], len(mine))
            self.assertEqual((group["first"], group["last"]), (mine[0]["date"], mine[-1]["date"]))
            self.assertEqual(sorted(group["sealed_equity"]), sorted({r["sealed"]["equity"] for r in mine}))
            self.assertEqual(sorted(group["todays_archive_equity"]), sorted({r["todays_archive"]["equity"] for r in mine}))

    def test_the_fund_page_quotes_the_audit(self):
        audit, switch = self.audit, self.audit["source_switch"]
        november, december = audit["by_month_end"]["2026-10-30"], audit["by_month_end"]["2026-11-30"]
        self.assertEqual(audit["code_reproduces"], audit["reviews"])
        self.assertIn(f"el código de hoy da otra vez las {audit['reviews']} revisiones del 13-nov al 24-dic", self.text)
        self.assertEqual((audit["first_date"], audit["last_date"]), ("2026-11-13", "2026-12-24"))
        self.assertEqual((switch["from_exclusive"], switch["to"]), ("2026-09-30", "2026-10-30"))
        self.assertIn(f"el archivo del 8-nov llegaba al 30-sep y el del 13-dic llega al 30-oct, así que los {switch['days']} días "
                      "de octubre pasan", self.text)
        self.assertIn(f"Se apartan de media {percent(switch['mean_abs_difference'], 2)} puntos al día, y el archivo da un "
                      f"{round(100 * (switch['sum_squares_archive'] / switch['sum_squares_vti'] - 1))} % más de varianza", self.text)
        self.assertEqual(len(november["sealed_equity"]), 1)
        self.assertEqual(len(november["todays_archive_equity"]), 1)
        self.assertIn(f"las {november['reviews']} revisiones de noviembre habrían apuntado a un "
                      f"{percent(november['todays_archive_equity'][0])} % de acciones en lugar del "
                      f"{percent(november['sealed_equity'][0])} %", self.text)
        self.assertEqual(december["sealed_equity"], [0.6])
        self.assertEqual(december["todays_archive_equity"], [0.6])
        self.assertIn(f"las {december['reviews']} de diciembre no cambian, porque están en el mínimo del 60 %", self.text)
        self.assertEqual(audit["data_changes_target"], november["reviews"])


if __name__ == "__main__":
    unittest.main()
