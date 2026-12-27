"""The eligibility census is the engine's view of the sealed market, and the backlog and verdict quote it."""
import json
import subprocess
import unittest
from pathlib import Path

try:
    from scripts import distributions
except ImportError:  # run from inside tests/
    import distributions

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs/auditorias/censo-elegibles-2026-12-24.json"
CAP_AUDIT = ROOT / "docs/auditorias/sensibilidad-topes-2026-12-24.json"
SELECTION = ROOT / "docs/auditorias/eleccion-final-propuesta-sellada-2026-12-24.json"
BONDS = {"treasury", "mixed-bond", "credit", "municipal-bond"}
BUYABLE = {"studied", "eligible"}
NO_RETURN = "ETF sin retorno esperado fundamentado"
MANDATE = "Fuera del mandato"
KINDS = ("reference", "web-default")


def flat(text):
    return " ".join(text.split())


def market(commit):
    return json.loads(subprocess.run(["git", "show", f"{commit}:dist/data/market.json"], cwd=ROOT,
                                     capture_output=True, check=True).stdout)


def stale(m):
    return sorted(a["symbol"] for a in m["assets"] if a.get("type") != "cash" and a["symbol"] != "CASH"
                  and a.get("price_date") != m["price_as_of"])


def pct(x):
    return f"{x * 100:.1f}".replace(".", ",")


def listed(symbols):
    return ", ".join(symbols[:-1]) + " y " + symbols[-1]


class EligibilityCensus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(AUDIT.read_text(encoding="utf-8"))
        cls.caps = json.loads(CAP_AUDIT.read_text(encoding="utf-8"))
        cls.market = market(cls.audit["market_commit"])
        cls.rows = {r["symbol"]: r for r in cls.audit["assets"]}
        cls.backlog = flat((ROOT / "docs/pendientes.md").read_text(encoding="utf-8"))
        cls.verdict = flat((ROOT / "docs/conclusion-validacion-predictiva.md").read_text(encoding="utf-8"))

    def status(self, symbol, kind="reference"):
        return self.rows[symbol]["engine"][kind]

    def test_it_lists_every_asset_of_the_sealed_market_once(self):
        a = self.audit
        self.assertEqual(a["schema"], "eligibility-census-v1")
        self.assertTrue(a["research_only"] and a["frozen_inputs"])
        for key in ("engine_version", "date", "sealed", "seed", "market_commit", "market_sha256", "volatility_commit", "volatility_sha256"):
            self.assertEqual(a[key], self.caps[key], key)
        symbols = [x["symbol"] for x in self.market["assets"] if x.get("type") != "cash" and x["symbol"] != "CASH"]
        self.assertEqual([r["symbol"] for r in a["assets"]], symbols)
        self.assertEqual(a["information_as_of"], {k: a["date"] for k in KINDS})
        for r in a["assets"]:
            x = next(y for y in self.market["assets"] if y["symbol"] == r["symbol"])
            self.assertEqual(r["holdings_as_of"], (x.get("holdings") or {}).get("as_of"))
            self.assertEqual(r["bond_profile_date"], (x.get("bond_profile") or {}).get("date"))
            self.assertEqual(r["equity_valuation_date"], (x.get("equity_valuation") or {}).get("date"))
            for kind in KINDS:
                s = r["engine"][kind]
                self.assertIn(s["status"], {"studied", "comparison", "eligible", "excluded"})
                self.assertEqual(s["reason"] is None, s["status"] != "excluded")
                self.assertEqual(r["holdings_covered"][kind] is None, not r["holdings_usable"])
        for kind in KINDS:
            counts = {}
            for r in a["assets"]:
                cls = counts.setdefault(r["class"], {"studied": 0, "comparison": 0, "eligible": 0, "excluded": 0})
                cls[r["engine"][kind]["status"]] += 1
            self.assertEqual(a["summary"][kind]["by_class"], counts)
        # The reference sample is the 40 the engine studies, cash aside one place.
        self.assertEqual(sum(self.status(s)["status"] == "studied" for s in self.rows), 39)

    def test_the_bond_funds_it_can_buy_are_the_ishares_funds_with_a_profile(self):
        bonds = [r for r in self.audit["assets"] if r["class"] in BONDS]
        buyable = sorted(r["symbol"] for r in bonds if self.status(r["symbol"])["status"] in BUYABLE)
        self.assertEqual(buyable, sorted(distributions.PROFILE_FUNDS - {"EMB"}))
        self.assertTrue(all(self.rows[s]["name"].startswith("iShares") and self.rows[s]["bond_profile_date"] for s in buyable))
        self.assertEqual(self.status("EMB")["reason"].split(":")[0], MANDATE)
        out = sorted(r["symbol"] for r in bonds if r["symbol"] not in buyable and self.status(r["symbol"])["reason"].startswith(NO_RETURN))
        self.assertTrue(all(not self.rows[s]["bond_profile_date"] for s in out))
        self.assertEqual(sorted(r["symbol"] for r in bonds if r["symbol"] not in buyable), sorted(out + ["BNDX", "EMB"]))
        for kind in KINDS:
            self.assertEqual([s for s in buyable if self.status(s, kind)["status"] != "studied"], [])
        quoted = ["BIL", "VGSH", "VGIT", "VGLT", "BND", "VCIT", "VCSH", "MUB", "JNK", "BKLN"]
        self.assertEqual(sorted(quoted), out)
        order = ["SGOV", "SHV", "SHY", "IEI", "IEF", "TLT", "TIP", "AGG", "LQD", "IGSB", "HYG"]
        self.assertEqual(sorted(order), buyable)
        self.assertIn(f"no tiene retorno esperado para {', '.join(quoted[:-1])} ni {quoted[-1]} y no puede comprarlos; EMB y BNDX "
                      f"quedan fuera del mandato por defecto. Los fondos de bonos que puede comprar son los {len(buyable)} de iShares "
                      f"con perfil: {listed(order)}.", self.backlog)
        no_profile = sorted(r["symbol"] for r in bonds if not r["bond_profile_date"])
        self.assertEqual(len(no_profile), 11)
        self.assertIn("los de bonos necesitan un perfil, que 11 no tienen (pendiente 3)", self.backlog)

    def test_an_equity_fund_is_buyable_only_with_70_percent_covered_or_an_issuer_valuation(self):
        a = self.audit
        threshold = a["holdings_anchor_min_coverage"]
        self.assertEqual(threshold, 0.70)
        us = [r for r in a["assets"] if r["class"] == "us-equity"]
        for r in us:
            for kind in KINDS:
                buy = self.status(r["symbol"], kind)["status"] in BUYABLE
                covered = r["holdings_covered"][kind]
                self.assertEqual(buy, (covered is not None and covered >= threshold) or bool(r["equity_valuation_date"]), r["symbol"])
        usable = [r for r in us if r["holdings_usable"]]
        below = sorted((r for r in usable if r["holdings_covered"]["reference"] < threshold), key=lambda r: r["holdings_covered"]["reference"])
        above = sorted((r for r in usable if r["holdings_covered"]["reference"] >= threshold), key=lambda r: r["holdings_covered"]["reference"])
        valued = [r["symbol"] for r in below if r["equity_valuation_date"]]
        self.assertEqual(valued, ["VTI"])
        cov = {r["symbol"]: r["holdings_covered"]["reference"] for r in usable}
        self.assertIn(f"El 24-dic-2026, {len(below)} de los {len(usable)} fondos de EE. UU. con composición vigente quedan bajo el 70 %: "
                      f"VTI se compra igual por su P/E, y los otros {len(below) - 1} no se pueden comprar, de {below[0]['symbol']}, con un "
                      f"{pct(cov[below[0]['symbol']])[:-2]} %, a {below[-1]['symbol']}, con un {pct(cov[below[-1]['symbol']])} %. Los "
                      f"{len(above)} que lo pasan van de {above[0]['symbol']}, con un {pct(cov[above[0]['symbol']])} %, y SPY, con un "
                      f"{pct(cov['SPY'])} %, a {above[-1]['symbol']}, con un {pct(cov[above[-1]['symbol']])} %.", self.backlog)
        self.assertEqual(above[1]["symbol"], "SPY")
        bare = [r for r in us if not r["holdings_usable"]]
        self.assertEqual(sorted(r["symbol"] for r in bare if self.status(r["symbol"])["status"] in BUYABLE), ["IJH", "IJR"])
        self.assertEqual(len(bare), 17)
        foreign = [r for r in a["assets"] if r["class"] in ("international-equity", "global-equity") and not r["holdings_as_of"]]
        self.assertEqual(len(foreign), 6)
        self.assertTrue(all(self.status(r["symbol"])["reason"].startswith(MANDATE) for r in foreign))
        self.assertIn("Sin composición, de los 17 de EE. UU. solo IJH e IJR se pueden comprar, porque tienen el P/E de iShares", self.backlog)
        self.assertIn("Los otros 15 no tienen ningún retorno esperado y el motor no puede comprarlos, y los 6 internacionales y "
                      "globales quedan fuera del mandato por defecto", self.backlog)
        web = [s for s, r in self.rows.items() if r["engine"]["web-default"]["status"] == "studied"]
        bonds = [s for s in web if self.rows[s]["class"] in BONDS]
        equity = [s for s in web if self.rows[s]["class"] == "us-equity"]
        self.assertEqual((len(web), len(equity), len(bonds)), (25, 14, 11))
        self.assertEqual([s for s, r in self.rows.items() if r["engine"]["web-default"]["status"] == "eligible"], [])
        self.assertIn(f"Hoy solo puede comprar {len(web)} fondos: {len(equity)} de acciones de EE. UU. y {len(bonds)} de bonos, "
                      "todos estos de iShares, porque los demás fondos de bonos no tienen perfil", self.verdict)

    def test_the_stale_closes_are_in_the_published_markets_and_cost_spy_its_anchor(self):
        a = self.audit
        # An explicit midnight: git reads a bare date as that day at the current time.
        log = subprocess.run(["git", "log", "--reverse", "--format=%H", f"--since={a['published_since']}T00:00:00Z", "--",
                              "dist/data/market.json"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
        published = a["published_markets"]
        self.assertEqual([m["commit"] for m in published], log[:len(published)])
        latest, behind = "", []
        for m in published:
            self.assertEqual(m["behind_session"], latest if latest > m["price_as_of"] else None, m["commit"])
            latest = max(latest, m["price_as_of"])
            if m["behind_session"]:
                behind.append(m)
        when = lambda c: subprocess.run(["git", "log", "-1", "--format=%cI", c], cwd=ROOT, capture_output=True, text=True,
                                        check=True).stdout.strip()
        self.assertEqual([(when(m["commit"])[:16], m["price_as_of"], m["behind_session"]) for m in behind],
                         [("2026-10-28T00:14", "2026-10-26", "2026-10-27"), ("2026-12-16T10:19", "2026-12-14", "2026-12-15"),
                          ("2026-12-19T02:30", "2026-12-17", "2026-12-18")])
        for m in behind:
            self.assertEqual(market(m["commit"])["price_as_of"], m["price_as_of"])
        self.assertFalse({m["commit"] for m in behind} & {d["market_commit"] for d in a["coverage_by_day"]})
        self.assertTrue(all(m["generated_at"] < "2026-12-23T15:34:01" for m in behind))
        self.assertIn("Otras 3 veces retrocedió el mercado entero: se publicó uno con la sesión anterior a la del ya publicado, el "
                      "28-oct a las 00:14 UTC (la del 26-oct tras la del 27-oct), el 16-dic a las 10:19 (la del 14-dic tras la del "
                      "15-dic) y el 19-dic a las 02:30 (la del 17-dic tras la del 18-dic). Ningún sello usó esos mercados, y desde el "
                      "23-dic no ha vuelto a pasar.", self.backlog)
        hit = [m for m in published if m["stale"]]
        for m in hit + [published[0], published[-1]]:
            self.assertEqual(stale(market(m["commit"])), m["stale"], m["commit"])
        self.assertEqual([(m["price_as_of"], len(m["stale"])) for m in hit], [("2026-11-19", 24), ("2026-12-03", 1), ("2026-12-17", 24)])
        self.assertEqual(hit[0]["stale"], hit[2]["stale"])
        self.assertEqual(hit[1]["stale"], ["TEAM"])
        days = a["coverage_by_day"]
        commits = {m["commit"]: m for m in published}
        for d in days:
            self.assertEqual(d["stale"], commits[d["market_commit"]]["stale"])
            seal = json.loads((ROOT / "data/forecasts" / f"{d['date']}.json").read_text(encoding="utf-8"))
            self.assertEqual(d["sealed"], sorted(p["symbol"] for p in seal["positions"]))
        bad = [d for d in days if d["stale"]]
        self.assertEqual([d["date"] for d in bad], ["2026-11-19", "2026-12-17"])
        self.assertEqual([d["date"] for d in days if d["covered"]["SPY"] < 0.70], ["2026-11-19", "2026-12-17"])
        self.assertTrue(all("SPY" not in d["sealed"] for d in bad))
        self.assertEqual(a["coverage_range"]["SPY"]["at_least_threshold"], len(days) - 2)
        stocks = [s for s in hit[0]["stale"] if self.rows[s]["type"] == "stock"]
        funds = [s for s in hit[0]["stale"] if self.rows[s]["type"] == "etf"]
        order = ["META", "ABBV", "NOW", "PANW", "UBER", "ANET", "CRWD", "WDAY", "TEAM", "DDOG", "NET", "DELL", "HPE", "PSX"]
        self.assertEqual(sorted(order), stocks)
        fund_order = ["XLC", "XLRE", "SGOV", "QUAL", "MTUM", "DGRO", "BNDX", "INDA", "KWEB", "SPSM"]
        self.assertEqual(sorted(fund_order), funds)
        after = [m for m in published if m["generated_at"] > "2026-12-23T15:34:01"]
        self.assertTrue(after and not any(m["stale"] for m in after))
        self.assertIn(f"de los {len(published)} mercados publicados del 27-oct al 27-dic, {len(hit)} traían activos con el cierre de la "
                      f"sesión anterior y no el del día, sin ningún error: 24 activos el 19-nov, TEAM el 3-dic y los mismos 24 el 17-dic.",
                      self.backlog)
        self.assertIn(f"Los 24 son {len(stocks)} acciones ({listed(order)}) y {len(funds)} fondos ({listed(fund_order)}).", self.backlog)
        spy = [pct(d["covered"]["SPY"]) for d in bad]
        self.assertIn(f"solo el {spy[0]} % y el {spy[1]} % de su composición tenía pronóstico propio", self.backlog)
        self.assertIn(f"ninguno de los {len(after)} mercados publicados después trae cierres de la víspera", self.backlog)
        self.assertIn(f"en 2 de los {len(days)} días sellados con esta versión del motor, SPY bajó del 70 %", self.backlog)
        calm = [d["covered"]["SPY"] for d in days if not d["stale"]]
        self.assertIn(f"y los otros {len(calm)} se movió entre un {pct(min(calm))} % y un {pct(max(calm))} %", self.backlog)
        # On the census day, losing the forecast of any one constituent heavier than SPY's margin is enough.
        spy = next(x for x in self.market["assets"] if x["symbol"] == "SPY")
        margin = self.rows["SPY"]["holdings_covered"]["reference"] - 0.70
        heavy = sorted((p for p in spy["holdings"]["positions"] if p["weight"] > margin and p["symbol"] in self.rows
                        and self.status(p["symbol"])["status"] in BUYABLE), key=lambda p: -p["weight"])
        self.assertIn(f"El 24-dic le sobraban {pct(margin)[:-2] if pct(margin).endswith(',0') else pct(margin)} puntos: basta que pierda su "
                      f"pronóstico una de las {len(heavy)} acciones que pesan más que eso en SPY, de {heavy[0]['symbol']} a "
                      f"{heavy[-1]['symbol']}, para que el motor no pueda comprarlo.", self.backlog)
        # The forced day-to-day changes of the final-choice audit are mostly these two days going in and out.
        selection = json.loads(SELECTION.read_text(encoding="utf-8"))
        forced = [r for r in selection["rows"] if r["pair"] == "day-to-day" and r["verdict"] == "not_comparable"]
        self.assertEqual(len(forced), selection["day_to_day"]["yesterday_not_admissible"])
        stale_days = {d["date"] for d in bad}
        around = [r for r in forced if r["date"] in stale_days or r["previous_date"] in stale_days]
        others = [r for r in forced if r not in around]
        self.assertEqual((len(around), len(forced)), (4, 5))
        self.assertEqual([(r["date"], r["a"]["excluded"]) for r in others],
                         [("2026-12-04", {"reason": "absent_from_universe", "symbols": ["HON"]})])
        self.assertIn("4 de los 5 cambios de un día a otro en que la cartera de la víspera ya no era admisible son la entrada y la "
                      "salida de esos dos días; en el quinto, el 4-dic, HON salió de los 40 activos que el motor estudia", self.backlog)
        # HON was absent from the 40 studied assets that day; the audit gives no other forced change.
        self.assertEqual(selection["day_to_day"]["not_admissible_reasons"], {"absent_from_universe": 4, "not_buyable": 1})
        dd = selection["day_to_day"]
        self.assertEqual(dd["compared"], dd["unresolved"] + dd["yesterday_not_admissible"])
        self.assertEqual(dd["yesterday_worse"] + dd["today_worse"] + dd["tie"], 0)
        self.assertIn(f"de los {dd['compared']} cambios entre días seguidos con esta versión del motor, en {dd['unresolved']} la cartera "
                      "de la víspera seguía siendo admisible y la elección final no la distinguía de la nueva: los puso la búsqueda. Los "
                      f"otros {dd['yesterday_not_admissible']} los forzaron los datos del día: {len(around)} son la entrada y la salida del "
                      "19-nov y del 17-dic, cuando 24 activos llegaron con el cierre de la víspera (pendiente 17), y en 1, el 4-dic, HON salió "
                      "de los 40 activos que el motor estudia. Así, ningún cambio vino de que el motor viera peor la cartera de la víspera con "
                      "los datos nuevos",
                      self.backlog)
        self.assertIn("Cuatro de esos cinco son la entrada y la salida del 19-nov y del 17-dic, en que el refresco publicó 24 activos "
                      "con el cierre de la víspera", self.verdict)


if __name__ == "__main__":
    unittest.main()
