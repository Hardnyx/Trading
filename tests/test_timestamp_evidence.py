"""Evidence timestamps: pending detection and tamper evidence, offline."""
import json
import shutil
import subprocess
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from scripts import timestamp_evidence as te
from scripts import v3_admission as va

ROOT = Path(__file__).resolve().parents[1]
CURVE = ("-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes")


def openssl(root, *args):
    subprocess.run(["openssl", *args], cwd=root, check=True, capture_output=True)


def local_authority(root, lifetime=timedelta(days=2)):
    """A test root (ca.pem) and a time stamping signer under it valid from a minute ago for `lifetime`."""
    openssl(root, "req", "-x509", *CURVE, "-keyout", "ca.key", "-out", "ca.pem", "-subj", "/CN=Test root",
            "-days", "2", "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign")
    openssl(root, "req", *CURVE, "-keyout", "tsa.key", "-out", "tsa.csr", "-subj", "/CN=Test TSA")
    (root / "index.txt").write_text("")
    (root / "ca.serial").write_text("01\n")
    (root / "ca.cnf").write_text("[ ca ]\ndefault_ca = test\n[ test ]\ndatabase = index.txt\nnew_certs_dir = .\n"
                                 "serial = ca.serial\ndefault_md = sha256\npolicy = any\nx509_extensions = tsa\n"
                                 "unique_subject = no\n[ any ]\ncommonName = supplied\n"
                                 "[ tsa ]\nextendedKeyUsage = critical,timeStamping\n")
    now = datetime.now(timezone.utc)
    window = [(now + shift).strftime("%Y%m%d%H%M%SZ") for shift in (timedelta(minutes=-1), lifetime)]
    openssl(root, "ca", "-config", "ca.cnf", "-batch", "-notext", "-in", "tsa.csr", "-out", "tsa.pem",
            "-cert", "ca.pem", "-keyfile", "ca.key", "-startdate", window[0], "-enddate", window[1])
    return now + lifetime


def local_token(root, data, token, digits=0):
    """Sign the SHA-256 of `data` with the local signer, printing `digits` decimals of a second."""
    (root / "tsa.cnf").write_text(
        "[ tsa ]\ndefault_tsa = config\n[ config ]\n"
        f"serial = {root}/tsa.serial\nsigner_cert = {root}/tsa.pem\nsigner_key = {root}/tsa.key\n"
        f"certs = {root}/ca.pem\nsigner_digest = sha256\ndefault_policy = 1.2.3.4.1\ndigests = sha256\n"
        f"clock_precision_digits = {digits}\ness_cert_id_chain = no\ness_cert_id_alg = sha256\n")
    (root / "tsa.serial").write_text("01\n")
    openssl(root, "ts", "-query", "-data", str(data), "-sha256", "-cert", "-out", "q.tsq")
    for _ in range(3):  # a whole millisecond (.000) is printed without a fraction
        openssl(root, "ts", "-reply", "-config", "tsa.cnf", "-queryfile", "q.tsq", "-out", str(token))
        if digits == 0 or "." in te.token_time(token):
            return


class TimestampEvidenceTests(unittest.TestCase):
    def test_only_new_or_changed_files_are_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data/forecasts").mkdir(parents=True)
            (root / "data/timestamps").mkdir(parents=True)
            a = root / "data/forecasts/a.json"
            a.write_text("1")
            self.assertEqual([r["path"] for r in te.pending(root)], ["data/forecasts/a.json"])
            (root / "data/timestamps/x.manifest.json").write_text(json.dumps(
                {"files": [{"path": "data/forecasts/a.json", "sha256": te.sha256(a)}]}))
            self.assertEqual(te.pending(root), [])
            a.write_text("2")
            self.assertEqual(len(te.pending(root)), 1)

    def test_published_tokens_verify_and_reject_a_changed_manifest(self):
        if not shutil.which("openssl"):
            self.skipTest("openssl unavailable")
        manifest = sorted((ROOT / "data/timestamps").glob("*.manifest.json"))[0]
        stem = manifest.name[:-len(".manifest.json")]
        token = manifest.parent / f"{stem}.freetsa.tsr"
        self.assertTrue(te.verify_token(manifest, token, "freetsa"))
        with tempfile.TemporaryDirectory() as tmp:
            forged = Path(tmp) / manifest.name
            forged.write_bytes(manifest.read_bytes() + b" ")
            self.assertFalse(te.verify_token(forged, token, "freetsa"))
        self.assertEqual(te.sha256(ROOT / te.AUTHORITIES["freetsa"]["ca"]), te.FREETSA_CA_SHA256)

    def test_each_token_verifies_only_against_its_own_authority_root(self):
        """A pinned root per authority: one authority's token cannot pass under another's name."""
        if not shutil.which("openssl"):
            self.skipTest("openssl unavailable")
        for name, spec in te.AUTHORITIES.items():
            self.assertEqual(te.sha256(ROOT / spec["ca"]), spec["ca_sha256"], name)
        manifests = sorted((ROOT / "data/timestamps").glob("*.manifest.json"), reverse=True)
        stem = next(m.name[:-len(".manifest.json")] for m in manifests
                    if all((m.parent / f"{m.name[:-len('.manifest.json')]}.{a}.tsr").exists() for a in te.AUTHORITIES))
        manifest = ROOT / "data/timestamps" / f"{stem}.manifest.json"
        for name in te.AUTHORITIES:
            for other in te.AUTHORITIES:
                with self.subTest(token=name, checked_as=other):
                    self.assertEqual(te.verify_token(manifest, manifest.parent / f"{stem}.{name}.tsr", other),
                                     name == other)

    def test_token_stays_verifiable_after_its_signer_expires(self):
        if not shutil.which("openssl"):
            self.skipTest("openssl unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            expires = local_authority(root, lifetime=timedelta(seconds=3))
            data = root / "data.json"
            data.write_text("{}")
            token = root / "data.local.tsr"
            local_token(root, data, token)
            signed = te.parse_token_time(te.token_time(token))
            if signed >= expires.replace(microsecond=0):
                self.skipTest("the signer expired before it signed")
            while datetime.now(timezone.utc) < expires + timedelta(seconds=1.2):
                time.sleep(0.2)
            now = subprocess.run(["openssl", "ts", "-verify", "-data", str(data), "-in", str(token), "-CAfile",
                                  str(root / "ca.pem")], capture_output=True, text=True)
            self.assertNotIn("Verification: OK", now.stdout)  # checked at the current time, the signer has expired
            self.assertIn("certificate has expired", now.stderr)
            with mock.patch.dict(te.AUTHORITIES, {"local": {"url": "", "ca": "ca.pem"}}, clear=True):
                self.assertEqual(te.verified_time(data, token, "local", root), signed)
                data.write_text("{} ")
                self.assertIsNone(te.verified_time(data, token, "local", root))

    def test_token_times_with_and_without_a_fraction_of_a_second(self):
        utc = timezone.utc
        self.assertEqual(te.parse_token_time("Dec  3 22:24:21 2026 GMT"), datetime(2026, 12, 3, 22, 24, 21, tzinfo=utc))
        self.assertEqual(te.parse_token_time("Dec 15 17:03:45.508 2026 GMT"),
                         datetime(2026, 12, 15, 17, 3, 45, 508000, tzinfo=utc))
        # Finer than a microsecond rounds up: the file existed no later than the result.
        self.assertEqual(te.parse_token_time("Jan  1 13:29:59.9999991 2027 GMT"), datetime(2027, 1, 1, 13, 30, tzinfo=utc))
        self.assertEqual(te.parse_token_time("Jan  1 13:29:59.9999990 2027 GMT"),
                         datetime(2027, 1, 1, 13, 29, 59, 999999, tzinfo=utc))
        for value in ("Dec 15 17:03:45 2026 UTC", "Foo 15 17:03:45 2026 GMT", "Dec 15 17:03:45. 2026 GMT",
                      "Dec 15 17:03:45 2026 GMT extra", "Dec 32 17:03:45 2026 GMT", "", None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                te.parse_token_time(value)

    def test_admission_reads_tokens_signed_with_millisecond_precision(self):
        """Two local authorities, one signing whole seconds and one milliseconds, as OpenSSL prints them."""
        if not shutil.which("openssl"):
            self.skipTest("openssl unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            local_authority(root)
            folder = root / "data/timestamps"
            folder.mkdir(parents=True)
            manifest = folder / "2026-12-15T170345Z.manifest.json"
            manifest.write_text(json.dumps({"files": [{"path": "data/forecasts/a.json", "sha256": "ab" * 32}]}))
            before = datetime.now(timezone.utc) - timedelta(seconds=1)
            for name, digits in (("whole", 0), ("milli", 3)):
                local_token(root, manifest, folder / f"2026-12-15T170345Z.{name}.tsr", digits)
            after = datetime.now(timezone.utc) + timedelta(seconds=1)
            self.assertNotIn(".", te.token_time(folder / "2026-12-15T170345Z.whole.tsr"))
            self.assertRegex(te.token_time(folder / "2026-12-15T170345Z.milli.tsr"),
                             r" \d{2}:\d{2}:\d{2}\.\d{1,3} \d{4} GMT$")
            authorities = {"whole": {"url": "", "ca": "ca.pem"}, "milli": {"url": "", "ca": "ca.pem"}}
            with mock.patch.dict(te.AUTHORITIES, authorities, clear=True):
                self.assertTrue(te.verify_token(manifest, folder / "2026-12-15T170345Z.milli.tsr", "milli", root))
                stamps = va.token_times(root)
        self.assertEqual(len(stamps), 1)
        when, files = stamps[0]
        self.assertTrue(before <= when <= after)
        self.assertEqual(files, {"data/forecasts/a.json": "ab" * 32})

if __name__ == "__main__":
    unittest.main()
