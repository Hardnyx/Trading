"""The holdings records the collector would write from archived responses of its source. Research only.

docs/pendientes.md item 18: a directory archived by an audit holds manifest.json and one gzip file per fund
with the original bytes of the source's response (docs/auditorias/composicion-sin-lista-2026-12-28/). Each
file is checked against the SHA-256 and size the manifest recorded, then parsed by the collector's own
parse_fund (scripts/etf_holdings.py) at a price cut, with the time the response was observed, and given its
source_sha256 as enrich_holdings does. A response the collector would refuse keeps the collector's reason.
Nothing is fetched or written.

  python scripts/holdings_records.py <responses-dir> <price-cut>
"""
import gzip
import hashlib
import json
import sys
from pathlib import Path

try:
    from .etf_holdings import parse_fund
except ImportError:  # run as a script
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from etf_holdings import parse_fund


def records(directory, price_cut):
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    out = {}
    for symbol, response in sorted(manifest["responses"].items()):
        original = gzip.decompress((directory / response["file"]).read_bytes())
        digest = hashlib.sha256(original).hexdigest()
        if digest != response["sha256"] or len(original) != response["bytes"]:
            raise ValueError(f"{symbol}: archived response does not match its manifest")
        try:
            record = parse_fund(json.loads(original), symbol, price_cut, response["observed_at"])
            record["source_sha256"] = digest
            out[symbol] = record
        except Exception as exc:  # the collector logs the same error and keeps no record
            out[symbol] = {"error": f"{type(exc).__name__}: {exc}"}
    return out


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python scripts/holdings_records.py <responses-dir> <price-cut>")
    json.dump(records(sys.argv[1], sys.argv[2]), sys.stdout, separators=(",", ":"))
