"""The archived holdings responses of the equity funds outside the collector's list, and backlog item 18's quote of them."""
import gzip
import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

try:
    from scripts import etf_holdings, holdings_records, web_history_fixed_mix_census
except ImportError:  # run from inside tests/
    import etf_holdings
    import holdings_records
    import web_history_fixed_mix_census

ROOT = Path(__file__).resolve().parents[1]
RESPONSES = ROOT / "docs/auditorias/respuestas-composicion-2026-12-28"
CENSUS = ROOT / "docs/auditorias/censo-elegibles-2026-12-24.json"
LIMIT = 120  # HOLDINGS_MAX_AGE_DAYS of dist/assets/js/economic-exposure.mjs
FIRST_CUT_AFTER_ACTIVATION = "2027-01-29"
MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def flat(text):
    return " ".join(text.split())


def short(day):
    d = date.fromisoformat(day)
    return f"{d.day}-{MONTHS[d.month - 1]}"


def names(symbols):
    return symbols[0] if len(symbols) == 1 else ", ".join(symbols[:-1]) + " y " + symbols[-1]


def item(number):
    text = (ROOT / "docs/pendientes.md").read_text(encoding="utf-8")
    start = text.index(f"\n{number}. ")
    return flat(text[start:text.index(f"\n{number + 1}. ", start)])


class Responses(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads((RESPONSES / "manifest.json").read_text(encoding="utf-8"))
        cls.responses = cls.manifest["responses"]
        cls.records = holdings_records.records(RESPONSES, "2026-12-28")

    def test_they_are_the_census_equity_funds_without_holdings_and_none_is_in_the_list(self):
        census = json.loads(CENSUS.read_text(encoding="utf-8"))
        self.assertEqual(census["date"], "2026-12-24")
        funds = sorted(r["symbol"] for r in census["assets"]
                       if r["type"] == "etf" and r["class"].endswith("-equity") and r["holdings_as_of"] is None)
        self.assertEqual(len(funds), 23)
        self.assertEqual(sorted(self.responses), funds)
        self.assertEqual([s for s in funds if s in etf_holdings.EQUITY_ETFS], [])

    def test_each_archive_is_the_original_response_its_manifest_names(self):
        self.assertEqual(self.manifest["schema"], "holdings-responses-v1")
        self.assertEqual(self.manifest["attribution"], etf_holdings.ATTRIBUTION)
        self.assertEqual(sorted(p.name for p in RESPONSES.iterdir()),
                         sorted(["manifest.json", *(r["file"] for r in self.responses.values())]))
        for symbol, r in self.responses.items():
            packed = (RESPONSES / r["file"]).read_bytes()
            self.assertEqual(r["file"], f"{symbol}.json.gz")
            self.assertEqual(packed[4:8], b"\0\0\0\0", f"{symbol}: gzip with a timestamp")
            original = gzip.decompress(packed)
            self.assertEqual(hashlib.sha256(original).hexdigest(), r["sha256"])
            self.assertEqual(len(original), r["bytes"])
            self.assertEqual(r["url"], etf_holdings.API.format(symbol=symbol.lower()))
            self.assertEqual(r["http_status"], 200)
            self.assertEqual(json.loads(original)["ticker"], symbol)

    def test_the_requests_were_paced_within_one_utc_day(self):
        times = sorted(datetime.fromisoformat(r["observed_at"].replace("Z", "+00:00")) for r in self.responses.values())
        self.assertEqual({t.date().isoformat() for t in times}, {"2026-12-28"})
        self.assertGreaterEqual(min(b - a for a, b in zip(times, times[1:])), timedelta(seconds=2))
        self.assertEqual(self.manifest["observed_from"], min(r["observed_at"] for r in self.responses.values()))
        self.assertEqual(self.manifest["observed_to"], max(r["observed_at"] for r in self.responses.values()))

    def test_the_collector_accepts_all_of_them(self):
        for symbol, r in self.records.items():
            self.assertNotIn("error", r, symbol)
            self.assertEqual(r["source_sha256"], self.responses[symbol]["sha256"])
            self.assertEqual(r["observed_at"], self.responses[symbol]["observed_at"])
            self.assertEqual(r["source_url"], self.responses[symbol]["url"])
            self.assertIn(r["source_layer"], ("issuer", "sec_nport"))
            self.assertLessEqual(r["as_of"], "2026-12-28")
            self.assertTrue(r["positions"])

    def test_the_collector_refuses_holdings_dated_after_the_price_cut(self):
        early = holdings_records.records(RESPONSES, "2026-12-23")
        late = sorted(s for s, r in self.records.items() if r["as_of"] > "2026-12-23")
        self.assertEqual(sorted(s for s, r in early.items() if "error" in r), late)
        for symbol in late:
            self.assertIn("holdings date after price cut", early[symbol]["error"])

    def test_a_changed_response_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "responses"
            shutil.copytree(RESPONSES, copy)
            raw = json.loads(gzip.decompress((copy / "VV.json.gz").read_bytes()))
            raw["holdings_as_of"] = "2026-12-24"
            (copy / "VV.json.gz").write_bytes(gzip.compress(json.dumps(raw).encode(), mtime=0))
            with self.assertRaisesRegex(ValueError, "VV: archived response does not match its manifest"):
                holdings_records.records(copy, "2026-12-28")

    def test_item_18_quotes_the_source(self):
        quote = item(18)
        layer = lambda name: sorted(s for s, r in self.records.items() if r["source_layer"] == name)
        issuer, nport = layer("issuer"), layer("sec_nport")
        issuer_dates = sorted({self.records[s]["as_of"] for s in issuer})
        by_date = {}
        for s in nport:
            by_date.setdefault(self.records[s]["as_of"], []).append(s)
        groups = [f"{names(sorted(by_date[d]))} al {short(d)}" for d in sorted(by_date, reverse=True)]
        cut = date.fromisoformat(FIRST_CUT_AFTER_ACTIVATION)
        ages = {s: (cut - date.fromisoformat(r["as_of"])).days for s, r in self.records.items()}
        unused = sorted(s for s in ages if ages[s] > LIMIT)
        self.assertEqual(sorted(unused), sorted(by_date["2026-09-30"] + by_date["2026-08-31"]))
        self.assertEqual(issuer_dates, ["2026-12-23", "2026-12-24"])
        self.assertIn(
            f"**Fuente (28-dic-2026):** la fuente sirve la composición de los {len(self.records)}. Sus respuestas del 28-dic, "
            f"pedidas una a una con 2 s de pausa entre las {self.manifest['observed_from'][11:16]} y las "
            f"{self.manifest['observed_to'][11:16]} UTC, están [archivadas](auditorias/respuestas-composicion-2026-12-28/manifest.json) "
            f"con su SHA-256, y las {len(self.records)} pasan las reglas con que el recolector acepta una composición", quote)
        self.assertIn(
            f"{len(issuer)} la transcriben del emisor, al {short(issuer_dates[0]).split('-')[0]} o al {short(issuer_dates[1])}, "
            f"y {len(nport)} del N-PORT de la SEC: {', '.join(groups[:-1])}, y {groups[-1]}.", quote)
        self.assertIn(
            f"el primer corte de fin de mes que puede usarlas es el del {short(FIRST_CUT_AFTER_ACTIVATION)}: con el límite de "
            f"{LIMIT} días, y si no llega otra más reciente, ese corte no usaría las {len(unused)} del N-PORT al "
            f"{short('2026-09-30')} o al {short('2026-08-31')} ({ages['VV']} y {ages['SCHB']} días).", quote)
        self.assertEqual({ages[s] for s in by_date["2026-09-30"]}, {ages["VV"]})
        self.assertEqual({ages[s] for s in by_date["2026-08-31"]}, {ages["SCHB"]})


AUDIT = ROOT / "docs/auditorias/composicion-anadida-2026-12-28.json"
SEAL = ROOT / "data/forecasts/2026-12-28.json"
KINDS = ("reference", "web-default")
SEEDS = [20261024, 20261025, 20261026, 20261027]  # scripts/search_convergence_audit.mjs
CUTS = ["2026-12-31", "2027-01-29", "2027-02-26", "2027-03-31"]  # scripts/holdings_expiry_audit.mjs
MIN_COVERAGE = 0.7  # HOLDINGS_ANCHOR_MIN_COVERAGE of dist/assets/js/return-model.mjs
TOLERANCE = 1e-9


def turnover(a, b):
    x, y = ({p["symbol"]: p["weight"] for p in side} for side in (a, b))
    return sum(abs(x.get(s, 0) - y.get(s, 0)) for s in set(x) | set(y)) / 2


def key(positions):
    return " ".join(f"{p['symbol']}:{p['weight']:.6f}" for p in positions)


def new_york_date(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(ZoneInfo("America/New_York")).date().isoformat()


def days(later, earlier):
    return (date.fromisoformat(later) - date.fromisoformat(earlier)).days


def es(value, decimals):
    return f"{value:.{decimals}f}".replace(".", ",")


def percent(value):
    return es(value * 100, 0)


def portfolio(positions):
    order = sorted(positions, key=lambda p: (-p["weight"], p["symbol"] == "CASH", p["symbol"]))
    parts = [f"{'efectivo' if p['symbol'] == 'CASH' else p['symbol']} {percent(p['weight'])} %" for p in order]
    return ", ".join(parts[:-1]) + " y " + parts[-1]


class Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = json.loads(AUDIT.read_text(encoding="utf-8"))
        cls.seal = json.loads(SEAL.read_text(encoding="utf-8"))
        cls.records = holdings_records.records(RESPONSES, cls.r["price_cut"])
        cls.rows = {kind: {f["symbol"]: f for f in cls.r["funds"][kind]["funds"]} for kind in KINDS}

    def test_the_inputs_are_the_sealed_day(self):
        r, seal = self.r, self.seal
        self.assertEqual([r["schema"], r["research_only"], r["frozen_inputs"]], ["holdings-addition-v1", True, True])
        self.assertEqual([r["date"], r["engine_version"]], ["2026-12-28", seal["engine_version"]])
        self.assertEqual([r["market_sha256"], r["volatility_sha256"], r["seed"]],
                         [seal["market_sha256"], seal["volatility_sha256"], seal["model_settings"]["seed"]])
        for path, commit, digest in (("dist/data/market.json", r["market_commit"], r["market_sha256"]),
                                     ("dist/data/volatility.json", r["volatility_commit"], r["volatility_sha256"])):
            raw = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=ROOT, check=True, capture_output=True).stdout
            self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
        self.assertEqual({p["symbol"]: p["weight"] for p in r["sealed"]}, {p["symbol"]: p["weight"] for p in seal["positions"]})
        self.assertTrue(r["base_reproduces_sealed"])
        base = next(x for x in r["runs"] if x["kind"] == "reference" and x["seed"] == r["seed"] and not x["added"])
        self.assertLess(turnover(base["positions"], seal["positions"]), TOLERANCE)
        self.assertEqual(r["responses"], RESPONSES.relative_to(ROOT).as_posix())
        self.assertEqual(r["responses_manifest_sha256"], hashlib.sha256((RESPONSES / "manifest.json").read_bytes()).hexdigest())
        self.assertEqual([r["seeds"], r["cuts"], r["holdings_max_age_days"], r["holdings_anchor_min_coverage"]],
                         [SEEDS, CUTS, LIMIT, MIN_COVERAGE])

    def test_every_response_is_added_and_none_was_observed_after_the_information_date(self):
        r = self.r
        self.assertEqual(r["records"]["added"], sorted(self.records))
        self.assertEqual([r["records"]["kept"], r["records"]["missing"], r["records"]["refused"]], [[], [], {}])
        for kind in KINDS:
            info = r["funds"][kind]["information_as_of"]
            self.assertEqual(sorted(self.rows[kind]), sorted(self.records))
            for symbol, record in self.records.items():
                self.assertLessEqual(new_york_date(record["observed_at"]), info, (kind, symbol))

    def test_ages_and_usability_follow_the_new_york_calendar_and_the_age_limit(self):
        for kind in KINDS:
            info = self.r["funds"][kind]["information_as_of"]
            for symbol, f in self.rows[kind].items():
                record = self.records[symbol]
                self.assertEqual([f["as_of"], f["observed_at"], f["source_layer"]],
                                 [record["as_of"], record["observed_at"], record["source_layer"]])
                self.assertEqual(f["age_days"], days(info, f["as_of"]))
                self.assertEqual(f["age_at_cuts"], {c: days(c, f["as_of"]) for c in CUTS})
                self.assertEqual(f["usable"], f["age_days"] <= LIMIT and new_york_date(f["observed_at"]) <= info)
                if f["anchor"] and f["anchor"]["source"].startswith("Holdings"):
                    self.assertTrue(f["usable"])
                    self.assertGreaterEqual(f["covered_weight"], MIN_COVERAGE)

    def test_the_comparison_is_recomputed_from_the_runs(self):
        r, added = self.r, self.r["records"]["added"]
        for kind in KINDS:
            own = [x for x in r["runs"] if x["kind"] == kind]
            bases = {key(x["positions"]) for x in own if not x["added"]}
            c = r["comparison"][kind]
            self.assertEqual(c["distinct_bases"], len(bases))
            self.assertEqual([row["seed"] for row in c["seeds"]], list(dict.fromkeys(x["seed"] for x in own)))
            for row in c["seeds"]:
                base = next(x for x in own if x["seed"] == row["seed"] and not x["added"])
                now = next(x for x in own if x["seed"] == row["seed"] and x["added"])
                move = turnover(base["positions"], now["positions"])
                self.assertEqual([row["base"], row["with_records"], row["status"]], [base["positions"], now["positions"], now["status"]])
                self.assertAlmostEqual(row["turnover_vs_base"], move, places=12)
                self.assertEqual(row["holds_added"], [p["symbol"] for p in now["positions"] if p["symbol"] in added])
                self.assertEqual(row["portfolio_no_base_gives"], move > TOLERANCE and key(now["positions"]) not in bases)
            moved = sum(row["turnover_vs_base"] > TOLERANCE for row in c["seeds"])
            self.assertEqual(c["moved_by"], "every_seed" if moved == len(c["seeds"]) else "some_seeds" if moved else "no_seed")
        self.assertEqual([row["seed"] for row in r["comparison"]["reference"]["seeds"]], SEEDS)
        self.assertEqual(len(r["comparison"]["web-default"]["seeds"]), 1)

    def test_item_18_quotes_what_the_engine_would_do(self):
        r, ref, web = self.r, self.rows["reference"], self.rows["web-default"]
        close = f"{r['date']}T21:00:00Z"  # 16:00 New York in winter
        self.assertTrue(all(f["usable"] and f["observed_at"] < close and f["age_days"] <= LIMIT for f in ref.values()))
        us = sorted(s for s, f in ref.items() if f["class"] == "us-equity")
        abroad = sorted(s for s, f in ref.items() if f["class"] in ("international-equity", "global-equity"))
        self.assertEqual(len(us) + len(abroad), len(ref))
        enough = sorted((s for s in us if ref[s]["covered_weight"] >= MIN_COVERAGE), key=lambda s: -ref[s]["covered_weight"])
        middle = sorted((s for s in us if 0.3 <= ref[s]["covered_weight"] < MIN_COVERAGE), key=lambda s: ref[s]["covered_weight"])
        low = sorted(s for s in us if ref[s]["covered_weight"] < 0.3)
        self.assertEqual(enough, ["VV", "IWF"])
        valued = sorted(s for s in low if ref[s]["before"]["status"] == "studied")
        self.assertEqual(valued, ["IJH", "IJR"])
        census = {a["symbol"]: a for a in json.loads(CENSUS.read_text(encoding="utf-8"))["assets"]}
        self.assertTrue(all(any(w in census[s]["name"] for w in ("Mid-Cap", "Small-Cap", "Small Cap")) for s in low))
        self.assertFalse(any(any(w in census[s]["name"] for w in ("Mid-Cap", "Small-Cap", "Small Cap")) for s in enough + middle))
        for kind in KINDS:
            rows = self.rows[kind]
            for s in valued:
                self.assertEqual(rows[s]["before"], rows[s]["after"])
                self.assertTrue(rows[s]["anchor"]["source"].startswith("iShares, P/E"))
            for s in middle + [x for x in low if x not in valued]:
                self.assertEqual([rows[s]["before"]["status"], rows[s]["after"]["status"]], ["excluded", "excluded"])
                self.assertTrue(rows[s]["after"]["reason"].startswith("ETF sin retorno esperado"))
            for s in abroad:
                self.assertTrue(rows[s]["after"]["reason"].startswith("Fuera del mandato"), (kind, s))
            self.assertEqual(sorted(s for s, f in rows.items() if f["after"] != f["before"]), sorted(enough))
        t = r["funds"]["reference"]
        self.assertEqual([ref["VV"]["after"]["status"], ref["IWF"]["after"]["status"]], ["studied", "eligible"])
        self.assertEqual([web["VV"]["after"]["status"], web["IWF"]["after"]["status"]], ["studied", "studied"])
        (replaced,) = t["sample_removed"]
        self.assertEqual([t["sample_added"], census[replaced]["type"]], [["VV"], "etf"])
        self.assertEqual([r["funds"]["web-default"]["sample_added"], r["funds"]["web-default"]["sample_removed"]], [["IWF", "VV"], []])
        c = r["comparison"]
        seeds = c["reference"]["seeds"]
        own = next(x for x in seeds if x["seed"] == r["seed"])
        moved = [x for x in seeds if x["turnover_vs_base"] > TOLERANCE]
        self.assertEqual([own["turnover_vs_base"], len(moved), c["reference"]["distinct_bases"]], [0, 1, 2])
        (moved,) = moved
        before = [p for p in moved["base"] if p["symbol"] != "CASH"]
        self.assertTrue(moved["portfolio_no_base_gives"])
        market = json.loads(subprocess.run(["git", "show", f"{r['market_commit']}:dist/data/market.json"], cwd=ROOT, check=True,
                                           capture_output=True).stdout)
        bonds = {a["symbol"] for a in market["assets"] if a.get("bond_profile")}
        shape = web_history_fixed_mix_census.classify(
            {"status": "proposed", "weights": {p["symbol"]: p["weight"] for p in moved["with_records"]}}, bonds)
        self.assertEqual(shape[0], "trio")
        self.assertEqual(c["web-default"]["moved_by"], "no_seed")
        self.assertEqual([x["holds_added"] for kind in KINDS for x in c[kind]["seeds"]], [[]] * 5)
        anchor = lambda rows, s: es(rows[s]["anchor"]["annual"] * 100, 2)
        self.assertEqual(ref["VV"]["age_at_cuts"]["2027-01-29"], LIMIT + 1)
        self.assertIn(
            f"**Qué haría el motor (28-dic-2026, mercado sellado ese día):** a las entradas congeladas de la propuesta "
            f"sellada el {short(r['date'])} se añadieron esas {len(ref)} composiciones. Se pidieron ese mismo día, antes del "
            f"cierre, y tenían menos de {LIMIT} días: el motor podía usarlas todas. De los {len(us)} fondos de EE. UU., solo "
            f"{enough[0]}, con un {percent(ref[enough[0]]['covered_weight'])} % de su peso en acciones con pronóstico propio, e "
            f"{enough[1]}, con un {percent(ref[enough[1]]['covered_weight'])} %, llegan al {percent(MIN_COVERAGE)} % que el motor "
            f"exige. Otros {len(middle)} se quedan entre el {percent(ref[middle[0]]['covered_weight'])} % de {middle[0]} y el "
            f"{percent(ref[middle[-1]]['covered_weight'])} % de {middle[-1]}, y los {len(low)} de empresas medianas y pequeñas, "
            f"por debajo del 30 %; de ellos, {valued[0]} e {valued[1]} conservan la valoración por su P/E que ya tenían. Los "
            f"{len(abroad)} internacionales y globales siguen fuera del mandato. La petición de la sellada estudiaría "
            f"{enough[0]}, con un ancla del {anchor(ref, enough[0])} %, que en su muestra ocupa el lugar de {replaced}; "
            f"{enough[1]} sería comprable, pero queda fuera de la muestra. La de la web estudiaría {enough[0]} e {enough[1]}, "
            f"con un {anchor(web, enough[0])} % y un {anchor(web, enough[1])} %. La sellada sale igual con su semilla y con "
            f"dos de las otras tres de la auditoría de convergencia. Con la cuarta, que sin las composiciones daba otra "
            f"cartera, de {len(before)} posiciones además del efectivo, cambia un {percent(moved['turnover_vs_base'])} %, a "
            f"{portfolio(moved['with_records'])}: otra de las combinaciones fijas del pendiente 20, que ninguna de las cuatro "
            f"da sin ellas. La de la web sale igual, y ninguna de las cinco corridas compra un fondo añadido "
            f"([auditoría](auditorias/composicion-anadida-2026-12-28.json)). En el corte del "
            f"{short(FIRST_CUT_AFTER_ACTIVATION)}, la composición de {enough[0]} tendría {LIMIT + 1} días y el motor ya no la "
            f"usaría si no llega otra más reciente. Mide lo que el motor haría con esas composiciones ese día, no si sus anclas "
            f"pronostican retornos; añadirlas al recolector sigue siendo un cambio de universo para después de la activación.",
            item(18))


    def test_item_18_says_its_action_waits_only_for_the_activation(self):
        self.assertEqual([self.r["records"]["added"], self.r["records"]["refused"]], [sorted(self.records), {}])
        self.assertIn(
            "Las dos condiciones se cumplen desde el 28-dic-2026 (párrafos «Fuente» y «Qué haría el motor», más abajo): "
            "falta añadirlos después de la activación, con cohorte nueva.", item(18))


if __name__ == "__main__":
    unittest.main()
