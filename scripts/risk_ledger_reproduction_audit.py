#!/usr/bin/env python3
"""Frozen-input audit of the one-session risk ledger: every seal recomputed. Research only.

`scripts/risk_ledger.py` groups its seals by RISK_MODEL_VERSION and each seal keeps the
SHA-256 of its market and of its GJR calibration. This audit recovers both from Git (the
commit that added the seal, else the first later commit whose file has that hash), runs
today's `build_seal` on them with the seal's own issue time and compares every field, as
sealed and with the field names renamed since. Nothing is sealed, scored or changed.

    python scripts/risk_ledger_reproduction_audit.py <output.json>
"""
from __future__ import annotations

import hashlib
import json
import math
import platform
import re
import subprocess
import sys
from pathlib import Path

import numpy
import scipy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import risk_ledger  # noqa: E402

LEDGER = ROOT / "data/risk-forecasts"
RELATIVE, ABSOLUTE = 1e-9, 1e-12


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True).stdout


def adding_commit(path: str) -> str:
    commits = git("log", "--diff-filter=A", "--format=%H", "--", path).decode().split()
    if not commits:
        raise ValueError(f"No commit adds {path}: the audit needs the Git history")
    return commits[-1]


def version_with_hash(path: str, digest: str, commit: str, since: str) -> bytes:
    # Git reads a bare date as that day at the current time of day, so a bare date starts at midnight UTC.
    since = f"{since}T00:00:00Z" if len(since) == 10 else since
    later = git("log", "--reverse", "--format=%H", f"--since={since}", "--", path).decode().split()
    for candidate in [commit, *later]:
        try:
            data = git("show", f"{candidate}:{path}")
        except subprocess.CalledProcessError:
            continue
        if hashlib.sha256(data).hexdigest() == digest:
            return data
    raise ValueError(f"{path} with SHA-256 {digest} is not in the Git history")


def seal_paths() -> list[Path]:
    return sorted(p for p in LEDGER.glob("*.json") if re.fullmatch(r"\d{4}-\d{2}-\d{2}\.json", p.name))


def recompute(path: Path) -> dict:
    """The seal at `path`, written again by today's code from its own market and calibration."""
    seal = json.loads(path.read_text(encoding="utf-8"))
    commit = adding_commit(path.relative_to(ROOT).as_posix())
    cut = seal["original_price_as_of"]
    market = version_with_hash("dist/data/market.json", seal["market_sha256"], commit, cut)
    volatility = version_with_hash("dist/data/volatility.json", seal["volatility_sha256"], commit, cut)
    today = risk_ledger.build_seal(json.loads(market), json.loads(volatility), market, volatility, seal["issued_at"])
    return json.loads(json.dumps(today))


def differences(today, sealed, path: str = "") -> list[dict]:
    """Paths where today's seal differs: numbers beyond RELATIVE·|sealed| + ABSOLUTE, anything else when unequal."""
    if isinstance(sealed, dict) and isinstance(today, dict):
        return [d for key in sorted(set(sealed) | set(today))
                for d in differences(today.get(key, "<absent>"), sealed.get(key, "<absent>"), f"{path}.{key}" if path else key)]
    if isinstance(sealed, list) and isinstance(today, list) and len(sealed) == len(today):
        return [d for i, (a, b) in enumerate(zip(today, sealed)) for d in differences(a, b, f"{path}[{i}]")]
    numbers = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (today, sealed))
    if numbers and math.isfinite(today) and math.isfinite(sealed):
        return [] if abs(today - sealed) <= RELATIVE * abs(sealed) + ABSOLUTE else [{"path": path, "today": today, "sealed": sealed}]
    return [] if today == sealed else [{"path": path, "today": today, "sealed": sealed}]


def relabel(seal: dict) -> dict:
    """A seal in today's field names. Before 60cff10b (27 Oct 2026) the selected reference was
    called `production` and the seal did not state `model_scope`."""
    copy = json.loads(json.dumps(seal))
    for forecast in copy.get("instruments", {}).values():
        if "production" in forecast and "selected_reference" not in forecast:
            forecast["selected_reference"] = forecast.pop("production")
    copy.setdefault("model_scope", "statistical-references-not-page-engine")
    return copy


def largest_relative(today, sealed) -> float:
    if isinstance(sealed, dict) and isinstance(today, dict):
        return max([largest_relative(today[k], sealed[k]) for k in sealed if k in today] or [0.0])
    if isinstance(sealed, list) and isinstance(today, list):
        return max([largest_relative(a, b) for a, b in zip(today, sealed)] or [0.0])
    if all(isinstance(v, float) for v in (today, sealed)) and math.isfinite(today) and math.isfinite(sealed):
        return abs(today - sealed) / max(abs(sealed), 1e-300) if today != sealed else 0.0
    return 0.0


def main(output: str) -> None:
    rows = []
    for path in seal_paths():
        sealed = json.loads(path.read_text(encoding="utf-8"))
        today = recompute(path)
        diff, renamed = differences(today, sealed), relabel(sealed)
        rows.append({
            "date": sealed["original_price_as_of"], "issued_at": sealed["issued_at"],
            "risk_model_version": sealed["risk_model_version"],
            "instruments": len(sealed["instruments"]), "skipped": len(sealed["skipped"]),
            "identical": today == sealed, "within_tolerance": not diff,
            "differing_fields": sorted({re.sub(r"^instruments\.[^.]+\.", "instruments.*.", d["path"]) for d in diff}),
            "identical_after_relabel": today == renamed, "within_tolerance_after_relabel": not differences(today, renamed),
            "largest_relative_difference": largest_relative(today, renamed),
        })
    by_version: dict[str, dict] = {}
    for row in rows:
        group = by_version.setdefault(row["risk_model_version"], {"seals": 0, "within_tolerance": 0, "first": row["date"], "last": row["date"]})
        group["seals"] += 1
        group["within_tolerance"] += row["within_tolerance"]
        group["last"] = row["date"]
    report = {
        "schema": "risk-ledger-reproduction-audit-v1", "research_only": True, "frozen_inputs": True,
        "question": "Does today's risk_ledger.py write every one-session risk seal again from its own market and calibration?",
        "code_commit": git("rev-parse", "HEAD").decode().strip(),
        "python": platform.python_version(), "numpy": numpy.__version__, "scipy": scipy.__version__,
        "tolerance": {"relative": RELATIVE, "absolute": ABSOLUTE},
        "seals": len(rows), "within_tolerance": sum(r["within_tolerance"] for r in rows),
        "identical": sum(r["identical"] for r in rows),
        "within_tolerance_after_relabel": sum(r["within_tolerance_after_relabel"] for r in rows),
        "identical_after_relabel": sum(r["identical_after_relabel"] for r in rows),
        "largest_relative_difference": max((r["largest_relative_difference"] for r in rows), default=0.0),
        "by_risk_model_version": by_version, "rows": rows,
        "limits": "A seal that reproduces was written by the same computation; that says nothing about whether the forecast is right.",
    }
    Path(output).write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("seals", "within_tolerance", "identical", "within_tolerance_after_relabel",
                                            "identical_after_relabel", "largest_relative_difference", "by_risk_model_version")}))
    for row in rows:
        if not row["within_tolerance"]:
            print(row["date"], row["differing_fields"])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python scripts/risk_ledger_reproduction_audit.py <output.json>")
    main(sys.argv[1])
