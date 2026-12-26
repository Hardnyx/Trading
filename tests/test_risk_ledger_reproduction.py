"""The one-session risk ledger is one computation per risk model version.

`scripts/risk_ledger.py` pools its seals by RISK_MODEL_VERSION. Today's code must write
again, from their own market and calibration recovered from Git by hash, the first seal
in today's format and the latest seal of the current version. A change that moves a
figure needs a new RISK_MODEL_VERSION, which keeps the earlier seals apart. The seal of
26 Oct 2026 predates two renamed labels and has the same figures
(docs/auditorias/reproduccion-riesgo-una-sesion-2026-12-24.json).
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import risk_ledger  # noqa: E402
import risk_ledger_reproduction_audit as audit  # noqa: E402

ARCHIVE = ROOT / "docs/auditorias/reproduccion-riesgo-una-sesion-2026-12-24.json"
REVIEW = ROOT / "docs/revision-operativa-validacion.md"
# Written before 60cff10b (27 Oct 2026): `production` for `selected_reference`, no `model_scope`.
OLDER_LABELS = {"2026-10-26.json"}
LABELS = ["instruments.*.production", "instruments.*.selected_reference", "model_scope"]
SUPERSCRIPT = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")


def scientific(x):
    mantissa, exponent = f"{x:.1e}".split("e")
    return mantissa.replace(".", ",") + "·10" + str(int(exponent)).translate(SUPERSCRIPT)


class RiskLedgerReproduction(unittest.TestCase):
    def test_todays_code_writes_the_first_and_latest_seal_of_the_current_version_again(self):
        current = [p for p in audit.seal_paths() if p.name not in OLDER_LABELS
                   and json.loads(p.read_text(encoding="utf-8"))["risk_model_version"] == risk_ledger.RISK_MODEL_VERSION]
        if not current:
            self.skipTest("No seal of the current risk model version yet")
        for path in dict.fromkeys([current[0], current[-1]]):
            sealed = json.loads(path.read_text(encoding="utf-8"))
            diff = audit.differences(audit.recompute(path), sealed)
            self.assertEqual(diff[:3], [], f"{path.name} differs: a change that moves a figure needs a new RISK_MODEL_VERSION")


class RiskLedgerReproductionAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(ARCHIVE.read_text(encoding="utf-8"))
        cls.text = " ".join(REVIEW.read_text(encoding="utf-8").split())

    def test_the_audit_covers_every_seal_up_to_its_last_date(self):
        self.assertEqual(self.audit["schema"], "risk-ledger-reproduction-audit-v1")
        rows, last = self.audit["rows"], self.audit["rows"][-1]["date"]
        seals = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in audit.seal_paths() if p.stem <= last}
        self.assertEqual([r["date"] for r in rows], sorted(seals))
        for row in rows:
            seal = seals[row["date"]]
            self.assertEqual((row["issued_at"], row["risk_model_version"], row["instruments"], row["skipped"]),
                             (seal["issued_at"], seal["risk_model_version"], len(seal["instruments"]), len(seal["skipped"])))
            self.assertEqual(row["within_tolerance"], not row["differing_fields"], row["date"])
            if row["identical"]:
                self.assertTrue(row["within_tolerance"] and row["identical_after_relabel"], row["date"])

    def test_the_summary_is_the_rows(self):
        audit_, rows = self.audit, self.audit["rows"]
        for key in ("within_tolerance", "identical", "within_tolerance_after_relabel", "identical_after_relabel"):
            self.assertEqual(audit_[key], sum(r[key] for r in rows), key)
        self.assertEqual(audit_["seals"], len(rows))
        self.assertEqual(audit_["largest_relative_difference"], max(r["largest_relative_difference"] for r in rows))
        for version, group in audit_["by_risk_model_version"].items():
            mine = [r for r in rows if r["risk_model_version"] == version]
            self.assertEqual((group["seals"], group["within_tolerance"], group["first"], group["last"]),
                             (len(mine), sum(r["within_tolerance"] for r in mine), mine[0]["date"], mine[-1]["date"]))

    def test_only_the_older_labels_differ_and_the_figures_agree(self):
        for row in self.audit["rows"]:
            self.assertTrue(row["within_tolerance_after_relabel"], row["date"])
            if f"{row['date']}.json" in OLDER_LABELS:
                self.assertEqual(row["differing_fields"], LABELS, row["date"])
            else:
                self.assertTrue(row["within_tolerance"], row["date"])
        self.assertLessEqual(self.audit["largest_relative_difference"], self.audit["tolerance"]["relative"])

    def test_the_operational_review_quotes_the_audit(self):
        a = self.audit
        (version, group), = a["by_risk_model_version"].items()
        self.assertEqual((group["first"], group["last"]), ("2026-10-26", "2026-12-24"))
        self.assertIn(f"el código de hoy da otra vez las cifras de los {a['seals']} sellos de la versión {version}, del 26-oct "
                      f"al 24-dic-2026: {a['identical_after_relabel']} idénticas y "
                      f"{a['within_tolerance_after_relabel'] - a['identical_after_relabel']} con diferencias de hasta "
                      f"{scientific(a['largest_relative_difference'])} en términos relativos", self.text)
        self.assertEqual(a["within_tolerance_after_relabel"], a["seals"])
        self.assertIn("El del 26-oct se escribió antes de que el campo `production` pasara a llamarse `selected_reference` y se "
                      "añadiera `model_scope`", self.text)
        self.assertIn("falla si alguna cifra se aparta más de 10⁻⁹ en términos relativos", self.text)
        self.assertEqual(a["tolerance"]["relative"], 1e-9)


if __name__ == "__main__":
    unittest.main()
