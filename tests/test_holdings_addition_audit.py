"""The archived holdings responses of the equity funds outside the collector's list, and backlog item 18's quote of them."""
import gzip
import hashlib
import json
import shutil
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

try:
    from scripts import etf_holdings, holdings_records
except ImportError:  # run from inside tests/
    import etf_holdings
    import holdings_records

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


if __name__ == "__main__":
    unittest.main()
