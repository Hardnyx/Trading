"""Polite EDGAR client for the independent historical ranking study.

SEC asks automated clients for a contact in the User-Agent, so this runs in CI
with the SEC_USER_AGENT secret. Every response can be cached on disk; nothing
here reads or computes a return.
"""
import gzip
import json
import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

PAUSE = 0.15  # below the published ceiling of ten requests per second


class Edgar:
    def __init__(self, cache=None, agent=None, pause=PAUSE):
        self.agent = agent or os.environ.get("SEC_USER_AGENT", "")
        if not self.agent:
            raise RuntimeError("SEC_USER_AGENT is required")
        self.cache = Path(cache) if cache else None
        self.pause, self.last, self.lock = pause, 0.0, threading.Lock()

    def pace(self):
        with self.lock:
            time.sleep(max(0.0, self.pause - (time.monotonic() - self.last)))
            self.last = time.monotonic()

    def get(self, url, attempts=5, timeout=120, headers=None):
        path = self.cache / url.split("//", 1)[1].replace("/", "_").replace("?", "_")[:200] if self.cache else None
        if path and path.exists() and not headers:
            return path.read_bytes()
        for attempt in range(attempts):
            self.pace()
            try:
                request = urllib.request.Request(url, headers={
                    "User-Agent": self.agent, "Accept-Encoding": "gzip", **(headers or {})})
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    raw = response.read()
                    if response.headers.get("Content-Encoding") == "gzip":
                        raw = gzip.decompress(raw)
                if path and not headers:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(raw)
                return raw
            except urllib.error.HTTPError as error:
                if error.code == 404 or attempt == attempts - 1:
                    raise
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                if attempt == attempts - 1:
                    raise
            time.sleep(2 ** (attempt + 1))
        raise RuntimeError("unreachable")

    def json(self, url):
        return json.loads(self.get(url))

    def submissions(self, cik):
        """Every filing row of a registrant, older pages included."""
        body = self.json(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json")
        pages = [body["filings"]["recent"]] + [
            self.json("https://data.sec.gov/submissions/" + item["name"]) for item in body["filings"].get("files", [])]
        rows = []
        for page in pages:
            keys = [k for k in ("form", "filingDate", "reportDate", "accessionNumber", "primaryDocument", "size") if k in page]
            rows += [dict(zip(keys, values)) for values in zip(*(page[k] for k in keys))]
        return body.get("name"), rows


def document_url(cik, row):
    folder = row["accessionNumber"].replace("-", "")
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{folder}/{row['primaryDocument'] or row['accessionNumber'] + '.txt'}"
