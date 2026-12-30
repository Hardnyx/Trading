"""The authority watch: which timestamp authorities stopped signing, from the manifests alone."""
import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from scripts import timestamp_authority_watch as watch
from scripts import timestamp_evidence as te

try:
    from tests.test_timestamp_evidence import local_authority, openssl
except ImportError:  # discovered from inside tests/
    from test_timestamp_evidence import local_authority, openssl

ROOT = Path(__file__).resolve().parents[1]
LAST_READ = "2026-12-27T033545Z"  # latest manifest when item 28 was written
# The authorities when item 28 was written. One added later has signed nothing up to
# LAST_READ and is not part of the history it quotes.
QUOTED = ("digicert", "sectigo", "freetsa", "sslcom")


def manifests(root, rows):
    """Write manifests named by `rows` (stem -> authorities that signed it), with empty token files."""
    folder = root / "data/timestamps"
    folder.mkdir(parents=True, exist_ok=True)
    for stem, signed in rows.items():
        (folder / f"{stem}.manifest.json").write_text("{}")
        for authority in signed:
            (folder / f"{stem}.{authority}.tsr").write_bytes(b"")


def flat(text):
    return " ".join(text.split())


class AuthorityWatchTests(unittest.TestCase):
    AUTHORITIES = {name: {"url": name, "ca": "ca.pem"} for name in ("alpha", "beta", "gamma", "delta")}

    def test_statuses_from_the_token_files_of_each_manifest(self):
        rows = {"2026-12-01T000000Z": ("alpha", "beta", "gamma"), "2026-12-02T000000Z": ("alpha", "beta"),
                "2026-12-03T000000Z": ("alpha", "beta", "gamma"), "2026-12-04T000000Z": ("alpha", "gamma"),
                "2026-12-05T000000Z": ("alpha", "gamma"), "2026-12-06T000000Z": ("gamma",)}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(te.AUTHORITIES, self.AUTHORITIES, clear=True):
            root = Path(tmp)
            manifests(root, rows)
            result = watch.report(root)
            a = result["authorities"]
            self.assertEqual((result["manifests"], result["latest"]), (6, "2026-12-06T000000Z"))
            self.assertEqual((a["alpha"]["status"], a["alpha"]["missing_in_a_row"]), ("gap", 1))
            self.assertEqual((a["beta"]["status"], a["beta"]["missing_in_a_row"], a["beta"]["last"]),
                             ("missing", 3, "2026-12-03T000000Z"))
            self.assertEqual(a["beta"]["past_gaps"], [{"from": "2026-12-04T000000Z", "to": "2026-12-06T000000Z", "manifests": 3,
                                                       "open": True}])
            self.assertEqual((a["gamma"]["status"], a["gamma"]["signed"], a["gamma"]["past_gaps"]), ("signing", 5, []))
            self.assertEqual((a["delta"]["status"], a["delta"]["missing_in_a_row"]), ("never-signed", 6))
            self.assertEqual([x["authority"] for x in result["alerts"]], ["beta", "delta"])
            # One missing manifest is an alert only when asked for runs of one; an earlier cut sees less.
            self.assertEqual([x["authority"] for x in watch.report(root, runs=1)["alerts"]], ["alpha", "beta", "delta"])
            early = watch.report(root, until="2026-12-03T000000Z")
            self.assertEqual(early["manifests"], 3)
            self.assertEqual(early["authorities"]["gamma"]["past_gaps"], [])  # one gap of one manifest
            self.assertEqual(early["authorities"]["gamma"]["status"], "signing")
            for runs in (0, 1.5, None):
                with self.assertRaises(ValueError):
                    watch.report(root, runs=runs)

    def test_an_authority_starts_being_expected_when_it_first_signs(self):
        rows = {"2026-12-01T000000Z": ("alpha", "beta"), "2026-12-02T000000Z": ("alpha", "beta"),
                "2026-12-03T000000Z": ("alpha", "beta", "gamma"), "2026-12-04T000000Z": ("alpha", "beta", "gamma", "delta")}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(te.AUTHORITIES, self.AUTHORITIES, clear=True):
            root = Path(tmp)
            manifests(root, rows)
            result = watch.report(root)
            self.assertEqual(result["alerts"], [])
            self.assertEqual([result["authorities"][n]["expected"] for n in ("alpha", "gamma", "delta")], [4, 2, 1])

    def test_github_mode_prints_a_warning_and_a_summary_line_per_alert(self):
        rows = {"2026-12-01T000000Z": ("alpha", "beta", "gamma", "delta"), "2026-12-02T000000Z": ("alpha", "beta", "delta"),
                "2026-12-03T000000Z": ("alpha", "beta", "delta")}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(te.AUTHORITIES, self.AUTHORITIES, clear=True):
            root = Path(tmp)
            manifests(root, rows)
            summary = root / "summary.md"
            out = io.StringIO()
            with mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(summary)}), contextlib.redirect_stdout(out):
                watch.main(["--github"], root=root)
            lines = out.getvalue().splitlines()
            self.assertIn("::warning title=Timestamp authority::gamma has not signed the last 2 manifests "
                          "(last signed 2026-12-01T000000Z); the stamp needs 2 authorities", lines)
            self.assertEqual(sum(line.startswith("::warning") for line in lines), 1)
            self.assertIn("- gamma has not signed the last 2 manifests", summary.read_text())
            quiet = io.StringIO()
            with contextlib.redirect_stdout(quiet):
                watch.main([], root=root)
            self.assertNotIn("::warning", quiet.getvalue())

    def test_a_simulated_authority_that_returns_invalid_tokens_raises_an_alert_after_two_stamps(self):
        """End to end: stamp() keeps the run alive with the others and the watch sees the gap."""
        if not shutil.which("openssl"):
            self.skipTest("openssl unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            local_authority(root)
            (root / "tsa.cnf").write_text(
                "[ tsa ]\ndefault_tsa = config\n[ config ]\n"
                f"serial = {root}/tsa.serial\nsigner_cert = {root}/tsa.pem\nsigner_key = {root}/tsa.key\n"
                f"certs = {root}/ca.pem\nsigner_digest = sha256\ndefault_policy = 1.2.3.4.1\ndigests = sha256\n"
                "ess_cert_id_chain = no\ness_cert_id_alg = sha256\n")
            state = {"faulty": "good"}

            def request_token(url, tsq_bytes, timeout=30):
                if url == "faulty" and state["faulty"] == "bad":
                    return b"not a time stamp token"
                (root / "tsa.serial").write_text("01\n")
                (root / "in.tsq").write_bytes(tsq_bytes)
                openssl(root, "ts", "-reply", "-config", "tsa.cnf", "-queryfile", "in.tsq", "-out", "out.tsr")
                return (root / "out.tsr").read_bytes()

            evidence = root / "data/forecasts/a.json"
            evidence.parent.mkdir(parents=True)
            authorities = {name: {"url": name, "ca": "ca.pem"} for name in ("alpha", "beta", "faulty")}
            start = datetime.now(timezone.utc)
            results = []
            with mock.patch.dict(te.AUTHORITIES, authorities, clear=True), mock.patch.object(te, "request_token", request_token):
                for n, health in enumerate(("good", "bad", "bad")):
                    state["faulty"] = health
                    evidence.write_text(json.dumps({"stamp": n}))
                    results.append(te.stamp(root, now=start + timedelta(seconds=n)))
                    if n == 1:
                        self.assertEqual(watch.report(root)["alerts"], [])  # one manifest without it is not yet an alert
                result = watch.report(root)
            self.assertEqual(sorted(results[0]["tokens"]), ["alpha", "beta", "faulty"])
            for later in results[1:]:
                self.assertEqual(sorted(later["tokens"]), ["alpha", "beta", "faulty_error"])
                self.assertIn("not verified", later["tokens"]["faulty_error"])
            self.assertEqual(result["manifests"], 3)
            self.assertEqual([(a["authority"], a["status"], a["missing_in_a_row"]) for a in result["alerts"]],
                             [("faulty", "missing", 2)])
            self.assertEqual(result["authorities"]["faulty"]["last"], results[0]["manifest"].split("/")[-1][:-len(".manifest.json")])


class RealManifests(unittest.TestCase):
    """The manifests of main up to when item 28 was written, as it quotes them."""

    def test_the_history_item_28_quotes(self):
        result = watch.report(ROOT, until=LAST_READ)
        a = {name: row for name, row in result["authorities"].items() if name in QUOTED}
        self.assertEqual((result["manifests"], result["latest"]), (71, LAST_READ))
        self.assertEqual({name: row["signed"] for name, row in a.items()}, {"digicert": 71, "sectigo": 71, "freetsa": 58, "sslcom": 26})
        self.assertEqual(a["freetsa"]["past_gaps"], [{"from": "2026-12-07T043117Z", "to": "2026-12-13T114825Z", "manifests": 13}])
        self.assertEqual(a["sslcom"]["first"], "2026-12-15T221948Z")
        self.assertEqual([x for x in result["alerts"] if x["authority"] in QUOTED], [])
        first = watch.report(ROOT, until="2026-12-07T043117Z")
        self.assertNotIn("freetsa", [x["authority"] for x in first["alerts"]])
        second = watch.report(ROOT, until="2026-12-08T083534Z")
        self.assertIn(("freetsa", "missing", 2), [(x["authority"], x["status"], x["missing_in_a_row"]) for x in second["alerts"]])
        last = watch.report(ROOT, until="2026-12-13T114825Z")
        self.assertIn(("freetsa", 13), [(x["authority"], x["missing_in_a_row"]) for x in last["alerts"]])
        gap = [s for s in watch.stems(ROOT, LAST_READ) if "2026-12-07T043117Z" <= s <= "2026-12-13T114825Z"]
        warned = [s for s in gap if "freetsa" in [x["authority"] for x in watch.report(ROOT, until=s)["alerts"]]]
        self.assertEqual((len(gap), len(warned), warned[0][:10], warned[-1][:10]), (13, 12, "2026-12-08", "2026-12-13"))
        back = watch.report(ROOT, until="2026-12-15T214440Z")
        self.assertNotIn("freetsa", [x["authority"] for x in back["alerts"]])
        # Replaying today's list before 15-dec also flags SSL.com, which was added that day.
        self.assertIn(("sslcom", "never-signed"), [(x["authority"], x["status"]) for x in second["alerts"]])
        backlog = flat((ROOT / "docs/pendientes.md").read_text(encoding="utf-8"))
        for phrase in (
            "**Preparado (27-dic-2026):** [`timestamp_authority_watch.py`](../scripts/timestamp_authority_watch.py)",
            "Con los 71 manifiestos de `main`, habría avisado de FreeTSA desde el segundo manifiesto sin su token, el 8-dic, "
            "hasta el último, el 13-dic: 12 avisos seguidos.",
        ):
            self.assertIn(phrase, backlog)


    def test_an_authority_added_later_leaves_the_quoted_history_alone(self):
        with mock.patch.dict(te.AUTHORITIES, {"later": {"url": "http://127.0.0.1:9", "ca": "x.pem", "ca_sha256": "0" * 64}}):
            self.test_the_history_item_28_quotes()


if __name__ == "__main__":
    unittest.main()
