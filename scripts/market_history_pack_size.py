"""How much Git space the committed market versions take, as they are and with the source's rounding removed.

Research only, for docs/pendientes.md item 27. Every distinct version of dist/data/market.json committed
since a date is written, in commit order, to four new bare repositories under --work:

  as_is                       the committed bytes;
  stabilized                  each version with the adjusted close of the version before it, as stabilized,
                              wherever the new download moved it by less than --limit (relative);
  first_per_close             only the first version of each price_as_of;
  stabilized_first_per_close  both.

Each repository is packed twice: by git fast-import, which deltas every version against the one before it,
and by `git repack -a -d -f` with Git's defaults on one thread, so that the size repeats. Nothing in the checkout is read except through `git show`,
and nothing is written outside --work, which must not exist yet.

  python scripts/market_history_pack_size.py --work <new-dir> --since 2026-11-27T00:00:00Z
"""
import argparse
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKET = "dist/data/market.json"
LIMIT = 1e-5
VARIANTS = ("as_is", "stabilized", "first_per_close", "stabilized_first_per_close")


def dump(market):
    """The serialization of refresh_data.write_snapshot."""
    return (json.dumps(market, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode()


def stabilize(new, published, limit=LIMIT):
    """Keep the published adjusted close where the new download moved it by less than limit.

    Changes new in place and returns how many rows it kept. Rows the published version lacks keep the
    new value, and so does any row that moved by limit or more, such as every earlier row of a fund
    after a distribution is adjusted.
    """
    old = {asset["symbol"]: {row["date"]: row.get("adj_close") for row in asset.get("history") or []}
           for asset in published.get("assets", [])}
    kept = 0
    for asset in new.get("assets", []):
        theirs = old.get(asset["symbol"], {})
        for row in asset.get("history") or []:
            value, before = row.get("adj_close"), theirs.get(row["date"])
            if (isinstance(value, (int, float)) and isinstance(before, (int, float)) and before
                    and value != before and abs(value / before - 1) < limit):
                row["adj_close"] = before
                kept += 1
    return kept


class Repository:
    """A new bare repository fed one version of market.json per commit through git fast-import."""

    def __init__(self, path):
        self.path, self.versions, self.raw_bytes = path, 0, 0
        subprocess.run(["git", "init", "-q", "--bare", str(path)], check=True)
        self.process = subprocess.Popen(["git", "-C", str(path), "-c", "fastimport.unpackLimit=0", "fast-import", "--quiet"],
                                        stdin=subprocess.PIPE)

    def add(self, data):
        self.versions += 1
        self.raw_bytes += len(data)
        mark = 2 * self.versions
        self.process.stdin.write(b"blob\nmark :%d\ndata %d\n" % (mark, len(data)) + data + b"\n")
        self.process.stdin.write(b"commit refs/heads/main\ncommitter research <test@example.invalid> %d +0000\n"
                                 b"data 0\nM 100644 :%d market.json\n\n" % (self.versions, mark))

    def pack_bytes(self):
        return sum(p.stat().st_size for p in (self.path / "objects/pack").glob("*.pack"))

    def close(self):
        self.process.stdin.close()
        if self.process.wait():
            raise RuntimeError(f"git fast-import failed in {self.path}")
        linear = self.pack_bytes()
        # One thread: with several, Git splits the delta search differently on each run and the size changes.
        subprocess.run(["git", "-C", str(self.path), "-c", "pack.threads=1", "repack", "-a", "-d", "-f", "-q"], check=True)
        return {"versions": self.versions, "raw_bytes": self.raw_bytes, "fast_import_pack_bytes": linear,
                "repacked_bytes": self.pack_bytes()}


def committed_versions(since, root=ROOT):
    """(commit, committed time, bytes) of every distinct committed version since a date, oldest first."""
    lines = subprocess.run(["git", "log", "--reverse", "--format=%H %cI", f"--since={since}", "--", MARKET],
                           cwd=root, capture_output=True, text=True, check=True).stdout.split("\n")
    previous = None
    for line in filter(None, lines):
        commit, when = line.split()
        data = subprocess.run(["git", "show", f"{commit}:{MARKET}"], cwd=root, capture_output=True, check=True).stdout
        if data != previous:
            previous = data
            yield commit, when, data


def measure(work, since, limit=LIMIT, root=ROOT):
    work = Path(work)
    if work.exists():
        raise SystemExit(f"{work} already exists")
    work.mkdir(parents=True)
    repos = {name: Repository(work / name) for name in VARIANTS}
    published = {"stabilized": None, "stabilized_first_per_close": None}
    closes, rows = set(), []
    for commit, when, data in committed_versions(since, root):
        market = json.loads(data)
        if dump(market) != data:
            raise RuntimeError(f"{commit}: the market file does not round-trip through write_snapshot's serialization")
        first = market["price_as_of"] not in closes
        closes.add(market["price_as_of"])
        row = {"commit": commit, "committed": when, "price_as_of": market["price_as_of"], "first_of_close": first}
        repos["as_is"].add(data)
        if first:
            repos["first_per_close"].add(data)
        for name in ("stabilized", "stabilized_first_per_close"):
            if name == "stabilized_first_per_close" and not first:
                continue
            version = json.loads(data)
            row[name + "_kept_rows"] = stabilize(version, published[name], limit) if published[name] else 0
            published[name] = version
            repos[name].add(dump(version))
        rows.append(row)
    result = {"schema": "market-history-pack-size-v1", "research_only": True, "since": since, "limit": limit,
              "git": subprocess.run(["git", "--version"], capture_output=True, text=True, check=True).stdout.strip(),
              "head": subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True).stdout.strip(),
              "variants": {name: repo.close() for name, repo in repos.items()}, "versions": rows}
    (work / "result.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", required=True, help="new directory for the four repositories")
    parser.add_argument("--since", required=True, help="first commit date, e.g. 2026-11-27T00:00:00Z")
    parser.add_argument("--limit", type=float, default=LIMIT)
    options = parser.parse_args()
    result = measure(options.work, options.since, options.limit)
    print(json.dumps(result["variants"], indent=1))


if __name__ == "__main__":
    main()
