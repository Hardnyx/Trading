"""Whether the holdings source transcribes the issuer files it names. Research only.

docs/pendientes.md item 18. For each fund it transcribes from an issuer, the source that
scripts/etf_holdings.py reads names the file it read: URL, date, size and SHA-256. The
responses compared are those the market of a commit uses (archived by the collector in
data/holdings) and those of archived response directories. The files the issuers serve at
those URLs are fetched beforehand into a directory, with a log of one JSON line per request;
they are not archived, only their size and SHA-256. Where the issuer still serves the same
bytes, the source's positions and weights are compared with the file's lines:

- funds of US stocks, by ticker: the source keeps the issuer's tickers, writing "BRK.B" where
  the file writes "BRK B", and adds up the lines of one ticker;
- the other funds, by weight: the source rewrites their local tickers, so each position, the
  largest first, is paired with the unpaired line of closest weight. This shows whether the
  weights agree, not that they belong to the same securities.

The lines compared are the iShares lines of asset class Equity and the SPDR lines with a
ticker; the rest (cash, futures, money market, lines without a ticker) is reported as one
weight. An iShares file gives each line's market value and a weight rounded to hundredths:
the comparison uses whichever of the two is closer to the source's, and says which. Nothing
is fetched here.

  python scripts/holdings_transcription_audit.py <files-dir> <fetch-log> <output.json> <market-commit> [responses-dir ...]
"""
import bisect
import csv
import gzip
import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CENSUS = "docs/auditorias/censo-elegibles-2026-12-24.json"
PUBLISHERS = ("iShares", "SPDR")
BASES = {"iShares": ("market value", "displayed weight"), "SPDR": ("filed weight",)}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def number(text):
    try:
        return float((text or "").replace(",", ""))
    except ValueError:
        return None


def ishares_lines(body):
    """The date of an iShares holdings CSV and its lines: (ticker, {basis: weight in %}, counted)."""
    lines = body.decode("utf-8-sig").splitlines()
    date = next(l for l in lines if l.startswith("Fund Holdings as of")).split(",", 1)[1].strip('"')
    start = next(i for i, l in enumerate(lines) if l.startswith("Ticker,"))
    rows = [r for r in csv.DictReader(io.StringIO("\n".join(lines[start:])))
            if r.get("Name") is not None and number(r.get("Market Value")) is not None]
    value = sum(number(r["Market Value"]) for r in rows)
    shown = "Weight (%)" if "Weight (%)" in rows[0] else "Market Weight"
    return date, [(r["Ticker"].strip(), {"market value": 100 * number(r["Market Value"]) / value, "displayed weight": number(r[shown])},
                   r["Asset Class"] == "Equity") for r in rows]


def spdr_lines(body):
    """The date of an SPDR daily holdings workbook and its lines: (ticker, {basis: weight in %}, counted)."""
    import openpyxl
    rows = list(openpyxl.load_workbook(io.BytesIO(body), read_only=True, data_only=True).active.iter_rows(values_only=True))
    date = next(r[1] for r in rows if r[0] == "Holdings:")
    head = next(i for i, r in enumerate(rows) if r[0] == "Name" and r[1] == "Ticker")
    out = []
    for r in rows[head + 1:]:
        if r[0] is None and r[1] is None:
            break
        if isinstance(r[4], (int, float)):
            ticker = str(r[1]).strip() if r[1] is not None else "-"
            out.append((ticker, {"filed weight": float(r[4])}, ticker not in ("-", "")))
    return date, out


def size(w, basis):
    """A line's weight for totals: its share of market value where the file gives one."""
    return w.get("market value", w[basis]) or 0.0


def unshown(w):
    """An iShares line the file displays without a weight."""
    return "displayed weight" in w and w["displayed weight"] is None


def by_ticker(source, lines, basis):
    weight, shown = {}, {}
    for ticker, w, counted in lines:
        if counted:
            weight[ticker] = weight.get(ticker, 0.0) + (w[basis] or 0.0)
            shown[ticker] = shown.get(ticker, False) or not unshown(w)
    name = {k: k if k in weight else k.replace(".", " ") for k in source}
    matched = [k for k in source if name[k] in weight]
    used = {name[k] for k in matched}
    left = [w for t, w, counted in lines if counted and t not in used]
    return {
        "matched": len(matched), "renamed": sorted(k for k in matched if name[k] != k),
        "source_only": sorted(k for k in source if k not in matched),
        "max_diff_pp": round(max(abs(source[k] - weight[name[k]]) for k in matched), 7),
        "kept_without_displayed_weight": sum(not shown[name[k]] for k in matched),
        "file_only": {"lines": len(left), "weight_pp": round(sum(size(w, basis) for w in left), 6),
                      "largest_line_pp": round(max((size(w, basis) for w in left), default=0.0), 6),
                      "without_displayed_weight": sum(unshown(w) for w in left)},
    }


def by_weight(source, lines, basis):
    free = sorted((w[basis] or 0.0, i) for i, (_, w, counted) in enumerate(lines) if counted)
    keys = [k for k, _ in free]
    worst, unpaired = 0.0, 0
    for v in sorted(source.values(), reverse=True):
        if not keys:
            unpaired += 1
            continue
        j = bisect.bisect_left(keys, v)
        j = min((i for i in (j - 1, j) if 0 <= i < len(keys)), key=lambda i: abs(keys[i] - v))
        worst = max(worst, abs(keys[j] - v))
        keys.pop(j)
        free.pop(j)
    left = [lines[i] for _, i in free]
    return {
        "paired": len(source) - unpaired, "unpaired_positions": unpaired, "max_diff_pp": round(worst, 7),
        "left_out": {"lines": len(left), "weight_pp": round(sum(size(w, basis) for _, w, _ in left), 6),
                     "largest_line_pp": round(max((size(w, basis) for _, w, _ in left), default=0.0), 6),
                     "without_ticker": sum(t in ("-", "") for t, _, _ in left)},
    }


def compare(source, lines, publisher, us):
    """The source's positions against the file's lines, on the weight basis that is closer."""
    pair = by_ticker if us else by_weight
    tried = {basis: pair(source, lines, basis) for basis in BASES[publisher]}
    basis = min(tried, key=lambda b: (len(tried[b].get("source_only", [])) + tried[b].get("unpaired_positions", 0), tried[b]["max_diff_pp"]))
    counted = [w for _, w, c in lines if c]
    return {"weights_from": basis, "positions": len(source), "file_lines": len(counted),
            "file_weight_pp": round(sum(size(w, basis) for w in counted), 6),
            "other_weight_pp": round(sum(size(w, basis) for _, w, c in lines if not c), 6),
            "source_weight_pp": round(sum(source.values()), 6), **tried[basis]}


def show(commit, path):
    return subprocess.run(["git", "show", f"{commit}:{path}"], cwd=ROOT, capture_output=True, check=True).stdout


def responses(market_commit, directories):
    """The issuer-layer responses the market of a commit uses, then those of archived response directories."""
    out = {}
    for asset in json.loads(show(market_commit, "dist/data/market.json"))["assets"]:
        h = asset.get("holdings")
        if not h or h.get("source_layer") != "issuer":
            continue
        path = f"data/holdings/{h['as_of']}/{asset['symbol']}-{h['source_sha256'][:16]}.json.gz"
        original = gzip.decompress((ROOT / path).read_bytes())
        if sha(original) != h["source_sha256"]:
            raise ValueError(f"{path} is not the response the market records")
        out[asset["symbol"]] = {"path": path, "sha256": h["source_sha256"], "raw": json.loads(original)}
    for directory in directories:
        manifest = json.loads((ROOT / directory / "manifest.json").read_text(encoding="utf-8"))
        for symbol, r in sorted(manifest["responses"].items()):
            original = gzip.decompress((ROOT / directory / r["file"]).read_bytes())
            if sha(original) != r["sha256"]:
                raise ValueError(f"{directory}/{r['file']} does not match its manifest")
            raw = json.loads(original)
            if raw["source_layer"] == "issuer" and symbol not in out:
                out[symbol] = {"path": f"{directory}/{r['file']}", "sha256": r["sha256"], "raw": raw}
    return out


def span(values):
    return [min(values), max(values)] if values else None


def tally(rows, key):
    return {v: sum(r[key] == v for r in rows) for v in sorted({r[key] for r in rows})}


def audit(files, fetch_log, market_commit, directories):
    classes = {a["symbol"]: a["class"] for a in json.loads((ROOT / CENSUS).read_text(encoding="utf-8"))["assets"]}
    log = {r["symbol"]: r for r in map(json.loads, Path(fetch_log).read_text(encoding="utf-8").splitlines())}
    funds = {}
    for symbol, response in sorted(responses(market_commit, directories).items()):
        named = response["raw"].get("source_file") or {}
        if named.get("publisher") not in PUBLISHERS:
            continue
        fetched = log[symbol]
        body = (Path(files) / f"{symbol}.{'xlsx' if named['url'].endswith('.xlsx') else 'csv'}").read_bytes()
        if fetched["url"] != named["url"] or fetched.get("final_url") != named["url"]:
            raise ValueError(f"{symbol}: the file fetched is not at the URL the source names")
        if fetched.get("status") != 200 or sha(body) != fetched["sha256"] or len(body) != fetched["bytes"]:
            raise ValueError(f"{symbol}: the file is not the one its log records")
        row = {"class": classes[symbol], "publisher": named["publisher"], "url": named["url"],
               "source_file_date": named["file_date"], "source_fetched_at": named["fetched_at"],
               "source_response": {"path": response["path"], "sha256": response["sha256"]},
               "fetched_at": fetched["requested_at"], "bytes": len(body), "sha256": sha(body),
               "same_bytes": sha(body) == named["sha256"] and len(body) == named["bytes"]}
        if row["same_bytes"]:
            date, lines = (ishares_lines if named["publisher"] == "iShares" else spdr_lines)(body)
            row["file_says"] = str(date)
            row.update(compare(response["raw"]["holdings"], lines, named["publisher"], classes[symbol] == "us-equity"))
        funds[symbol] = row
    us = [r for r in funds.values() if r["class"] == "us-equity" and r["same_bytes"]]
    other = [r for r in funds.values() if r["class"] != "us-equity" and r["same_bytes"]]
    return {
        "schema": "holdings-transcription-v1", "research_only": True,
        "question": "Does the holdings source give the positions and weights of the issuer files it says it transcribed?",
        "market_commit": market_commit, "responses_dirs": list(directories),
        "fetch": {"from": min(r["fetched_at"] for r in funds.values()), "to": max(r["fetched_at"] for r in funds.values()),
                  "client": "generic research user agent, one request per file, 2 s apart; the robots.txt of both hosts, read first, does not disallow these paths",
                  "kept": "size and SHA-256 of each file; the files are not archived"},
        "summary": {
            "files": len(funds), "same_bytes": sum(r["same_bytes"] for r in funds.values()),
            "by_publisher": tally(list(funds.values()), "publisher"),
            "us_equity": {"funds": len(us), "every_position_in_file": all(not r["source_only"] for r in us),
                          "weights_from": tally(us, "weights_from"), "max_diff_pp": max(r["max_diff_pp"] for r in us),
                          "file_only_weight_pp": span([r["file_only"]["weight_pp"] for r in us]),
                          "file_only_largest_line_pp": max(r["file_only"]["largest_line_pp"] for r in us),
                          "other_weight_pp": span([r["other_weight_pp"] for r in us])},
            "others": {"funds": len(other), "every_position_paired": all(r["unpaired_positions"] == 0 for r in other),
                       "weights_from": tally(other, "weights_from"), "max_diff_pp": max(r["max_diff_pp"] for r in other),
                       "left_out_lines": span([r["left_out"]["lines"] for r in other]),
                       "left_out_weight_pp": span([r["left_out"]["weight_pp"] for r in other]),
                       "other_weight_pp": span([r["other_weight_pp"] for r in other])},
        },
        "funds": funds,
        "limits": "One day's files, which the issuers replace after each session. Only the iShares and SPDR files the source names are compared: its SEC N-PORT layer and the funds whose response names no file are not. Outside the US funds the source rewrites the local tickers, so only the weights are compared, not which securities they belong to. A faithful transcription says nothing about whether the issuer's file is right, nor about any forecast.",
    }


if __name__ == "__main__":
    if len(sys.argv) < 5:
        sys.exit("usage: python scripts/holdings_transcription_audit.py <files-dir> <fetch-log> <output.json> <market-commit> [responses-dir ...]")
    result = audit(sys.argv[1], sys.argv[2], sys.argv[4], sys.argv[5:])
    Path(sys.argv[3]).write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=1))
