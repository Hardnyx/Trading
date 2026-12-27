"""The holdings expiry audit is the archived run on the sealed market, and backlog item 18 quotes it."""
import json
import subprocess
import unittest
from datetime import date
from pathlib import Path

try:
    from scripts import exchange_calendar
except ImportError:  # run from inside tests/
    import exchange_calendar

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs/auditorias/caducidad-composicion-2026-12-24.json"
CAP_AUDIT = ROOT / "docs/auditorias/sensibilidad-topes-2026-12-24.json"
NO_RETURN = "ETF sin retorno esperado fundamentado"
MANDATE = "Fuera del mandato: inversión limitada a EE. UU."
WORDS = {1: "uno", 4: "cuatro", 9: "nueve", 14: "14"}


def turnover(a, b):
    x = {p["symbol"]: p["weight"] for p in a}
    y = {p["symbol"]: p["weight"] for p in b}
    return sum(abs(x.get(s, 0) - y.get(s, 0)) for s in set(x) | set(y)) / 2


def flat(text):
    return " ".join(text.split())


def listed(symbols):
    return symbols[0] if len(symbols) == 1 else ", ".join(symbols[:-1]) + " y " + symbols[-1]


class HoldingsExpiryAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(AUDIT.read_text(encoding="utf-8"))
        cls.caps = json.loads(CAP_AUDIT.read_text(encoding="utf-8"))
        cls.backlog = flat((ROOT / "docs/pendientes.md").read_text(encoding="utf-8"))
        cls.runs = {(r["kind"], r["cut"]): r for r in cls.audit["runs"]}
        out = subprocess.run(["git", "show", f"{cls.audit['market_commit']}:dist/data/market.json"], cwd=ROOT,
                             capture_output=True, check=True).stdout
        cls.market = json.loads(out)

    def test_it_lists_the_sealed_holdings_and_the_cuts_of_the_captures(self):
        a = self.audit
        self.assertEqual(a["schema"], "holdings-expiry-v1")
        self.assertTrue(a["research_only"] and a["frozen_inputs"] and a["base_reproduces_sealed"])
        for key in ("engine_version", "date", "sealed", "seed", "market_commit", "market_sha256", "volatility_commit",
                    "volatility_sha256", "reference_search", "web_default"):
            self.assertEqual(a[key], self.caps[key], key)
        exposure = (ROOT / "dist/assets/js/economic-exposure.mjs").read_text(encoding="utf-8")
        self.assertIn("export const HOLDINGS_MAX_AGE_DAYS=120;", exposure)
        self.assertIn("ageDays>HOLDINGS_MAX_AGE_DAYS)return null;", exposure)
        self.assertEqual(a["holdings_max_age_days"], 120)
        self.assertEqual(a["cuts"], [exchange_calendar.month_end_cut(y, m).isoformat()
                                     for y, m in ((2026, 12), (2027, 1), (2027, 2), (2027, 3))])
        sealed = sorted(({"symbol": x["symbol"], "as_of": x["holdings"]["as_of"], "source_layer": x["holdings"].get("source_layer")}
                         for x in self.market["assets"] if (x.get("holdings") or {}).get("as_of")),
                        key=lambda h: (h["as_of"], h["symbol"]))
        self.assertEqual([{k: h[k] for k in ("symbol", "as_of", "source_layer")} for h in a["holdings"]], sealed)
        for h in a["holdings"]:
            for cut, age in h["age_at_cuts"].items():
                self.assertEqual(age, (date.fromisoformat(cut) - date.fromisoformat(h["as_of"])).days)
        for s in a["scenarios"]:
            self.assertEqual(s["expired"], sorted(h["symbol"] for h in a["holdings"] if h["age_at_cuts"][s["cut"]] > 120))
        for run in a["runs"]:
            base = self.runs[(run["kind"], None)]
            self.assertAlmostEqual(run["turnover_vs_base"], turnover(base["positions"], run["positions"]), places=12)
            self.assertEqual(run["expired"], next((s["expired"] for s in a["scenarios"] if s["cut"] == run["cut"]), []))
            self.assertEqual(run["status"], "proposed")
            self.assertEqual(run["held_expired"], [])
        for kind in ("reference", "web-default"):
            caps_base = next(r for r in self.caps["runs"] if r["kind"] == kind and r["rule"] is None)
            self.assertEqual(turnover(self.runs[(kind, None)]["positions"], caps_base["positions"]), 0, kind)

    def test_the_backlog_quotes_it(self):
        a, holdings = self.audit, {h["symbol"]: h for h in self.audit["holdings"]}
        nport = [h for h in a["holdings"] if h["source_layer"] == "sec_nport"]
        self.assertIn(f"{len(nport)} de los {len(a['holdings'])} fondos con composición la reciben del N-PORT de la SEC", self.backlog)
        # The three funds whose provider now serves an older record keep the October one.
        regressed = ["QQQ", "RSP", "SPLV"]
        self.assertTrue(all(holdings[s]["source_layer"] == "issuer" and holdings[s]["as_of"].startswith("2026-10") for s in regressed))
        errors = " ".join(self.market["errors"])
        for s in regressed:
            self.assertIn(f"{s}: ValueError: Provider holdings regressed", errors)
        new, seen = [], []
        for s in a["scenarios"]:
            new.append([x for x in s["expired"] if x not in seen])
            seen += new[-1]
        cuts = ["31-dic", "29-ene", "26-feb", "31-mar"]
        self.assertIn(f"la captura del {cuts[0]} ya no usará la composición de {listed(new[0])}; la del {cuts[1]}, tampoco la de "
                      f"{listed(new[1])}; la del {cuts[2]}, tampoco la de {listed(new[2])}; y la del {cuts[3]}, tampoco la de "
                      f"{listed(new[3])}: {len(seen)} fondos.", self.backlog)
        last = {kind: self.runs[(kind, a["cuts"][-1])]["excluded"] for kind in ("reference", "web-default")}
        first = {kind: self.runs[(kind, None)]["excluded"] for kind in ("reference", "web-default")}
        for kind in first:
            self.assertEqual(set(first[kind]), set(seen))
            self.assertEqual(first[kind], first["reference"])
            self.assertEqual(last[kind], last["reference"])
        before, after = first["reference"], last["reference"]
        lost = [s for s in sum(new, []) if before[s] is None and after[s] is not None]
        kept = [s for s in seen if before[s] is None and after[s] is None]
        already = [s for s in seen if before[s] is not None]
        self.assertTrue(all(after[s].startswith(NO_RETURN) for s in lost))
        self.assertTrue(all(before[s].startswith(NO_RETURN) or before[s] == MANDATE for s in already))
        self.assertTrue(all(after[s] == before[s] for s in already))
        self.assertEqual(kept, ["VTI"])
        web_sample_lost = [s for s in sum(new, []) if s in self.runs[("web-default", a["cuts"][-1])]["sample_removed"]]
        self.assertEqual(web_sample_lost, lost)
        self.assertIn(f"Solo {WORDS[len(lost)]} cambian algo: {listed(lost)} se quedan sin un retorno esperado fundamentado y salen de "
                      f"lo que el motor puede comprar. VTI se sigue valorando por su P/E, y los otros {WORDS[len(already)]} ya estaban "
                      "fuera, por el mandato limitado a EE. UU. o por composición insuficiente.", self.backlog)
        moved = [round(self.runs[("reference", c)]["turnover_vs_base"] * 100) for c in a["cuts"]]
        self.assertEqual(moved[:3], [0, 0, 0])
        sizes = [len(s["expired"]) for s in a["scenarios"]]
        self.assertTrue(all(self.runs[("web-default", c)]["turnover_vs_base"] < 1e-9 for c in a["cuts"]))
        self.assertIn(f"la sellada sale igual con los {sizes[0]}, {sizes[1]} y {sizes[2]} primeros y cambia un {moved[3]} % con los "
                      f"{sizes[3]}; la de la web sale igual en los cuatro casos", self.backlog)


if __name__ == "__main__":
    unittest.main()
