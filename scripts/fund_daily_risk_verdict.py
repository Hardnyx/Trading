"""Live test of the fund's next-session risk: how many sessions it has and, at each registered look, its verdict.

    python scripts/fund_daily_risk_verdict.py --status
    python scripts/fund_daily_risk_verdict.py --look 63

Between looks only the number of sessions is published. A look that is not
complete is refused, so nobody reads the result early.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from math import log, sqrt
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from scipy.stats import binomtest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from exchange_calendar import session_after
from fund_risk_holdout_verdict import digest
from holdout_ranking_score import describe, reference
from timestamp_evidence import AUTHORITIES, MINIMUM_TOKENS, verified_time

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "docs/estudio-riesgo-diario-en-vivo-v1.json"
RECORDS = "data/fund/daily-risk"
OUTPUT = ROOT / "docs/auditorias/riesgo-diario-en-vivo.json"
WAIT = 10  # later records in which the review still looks for the price of the next session


def read_records(root=ROOT):
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((root / RECORDS).glob("*.json"))]


def stamped(root=ROOT):
    """Cut -> time by which its record existed, as signed by at least two authorities."""
    times = {}
    for manifest in sorted((root / "data/timestamps").glob("*.manifest.json")):
        rows = [r for r in json.loads(manifest.read_text(encoding="utf-8"))["files"] if r["path"].startswith(RECORDS + "/")]
        rows = [r for r in rows if (root / r["path"]).exists() and digest(root / r["path"]) == r["sha256"]]
        if not rows:
            continue
        stem = manifest.name.removesuffix(".manifest.json")
        tokens = [(manifest.parent / f"{stem}.{a}.tsr", a) for a in AUTHORITIES]
        signed = sorted(t for path, a in tokens if path.exists() and (t := verified_time(manifest, path, a, root)))
        if len(signed) >= MINIMUM_TOKENS:
            for r in rows:
                times.setdefault(Path(r["path"]).stem, signed[MINIMUM_TOKENS - 1])
    return times


def next_open(cut):
    return datetime.fromisoformat(session_after(cut, 1) + "T09:30").replace(tzinfo=ZoneInfo("America/New_York"))


def classify(records, times, design):
    """Valid sessions in date order, those still waiting for a price and those left out."""
    engine, first, last = design["engine"], design["sample"]["first_cut"], design["sample"]["last_date"]
    outcomes = {}
    for r in records:
        for o in r["outcomes"]:
            outcomes.setdefault((o["cut"], o["session"]), o["returns"])
    records = [r for r in records if first <= r["cut"] <= last]
    valid, pending, excluded = [], [], {}
    for i, r in enumerate(records):
        cut, forecast = r["cut"], r["forecast"]
        if not forecast:
            excluded[cut] = "not sealed before the next open"
            continue
        if (r["price_kernel_version"], r["policy"]) != (engine["price_kernel_version"], engine["policy"]) or \
                {p["symbol"]: p["weight"] for p in forecast["parts"]} != engine["weights"]:
            raise ValueError(f"The model sealed on {cut} is not the registered one")
        if cut not in times:
            (pending.append(cut) if i == len(records) - 1 else excluded.update({cut: "no independent stamp"}))
        elif times[cut] >= next_open(cut):
            excluded[cut] = "stamped after the next open"
        elif (returns := outcomes.get((cut, session_after(cut, 1)))) is not None:
            valid.append({"cut": cut, "parts": forecast["parts"], "limit": forecast["limit"], "returns": returns})
        elif len(records) - 1 - i < WAIT:
            pending.append(cut)
        else:
            excluded[cut] = "price of the next session not published"
    return valid, pending, excluded


def departures(session, st):
    """For each part, how far the expected risk and the observed move were from their average."""
    clip = lambda value, bounds: min(max(value, bounds[0]), bounds[1])
    return [(clip(log(p["expected"]/p["average"]), st["clip_forecast"]),
             clip(abs(session["returns"][p["symbol"]])/p["average_move"] - 1, st["clip_move"])) for p in session["parts"]]


def daily_score(session, st):
    pairs = departures(session, st)
    return sum(a*b for a, b in pairs)/len(pairs)


def look_is_complete(valid, pending, sessions):
    return len(valid) >= sessions and not any(cut < valid[sessions - 1]["cut"] for cut in pending)


def evaluate(valid, design, sessions):
    """Every look up to the requested one; the anticipation claim stops where it is supported."""
    st, looks, results, claim = design["statistics"], design["sample"]["looks"], [], "continues"
    for look in looks:
        if look["sessions"] > sessions or claim == "supported":
            break
        lags = int(st["lag_factor"]*sqrt(look["sessions"]))
        pairs = np.array([departures(s, st) for s in valid[:look["sessions"]]])  # session, part, (expected, observed)
        ref, centered = reference(look["sessions"], lags, st["reference_draws"], st["reference_seed"]), pairs - pairs.mean(axis=0)
        found = {**look, "until": valid[look["sessions"] - 1]["cut"], "lags": lags, **describe(pairs.prod(axis=2).mean(axis=1), lags, ref)}
        found["sessions"] = found.pop("months")
        inside = describe(centered.prod(axis=2).mean(axis=1), lags, ref)
        found["descriptive"] = {"inside_the_period": {k: inside[k] for k in ("mean", "one_sided_p")},
                                "by_part": {p["symbol"]: float(v) for p, v in zip(valid[0]["parts"], pairs.prod(axis=2).mean(axis=0))}}
        results.append(found)
        claim = "supported" if found["one_sided_p"] < look["alpha"] else "continues"
    final = sessions == looks[-1]["sessions"]
    if final and claim != "supported":
        claim = "not-supported" if results[-1]["mean"] <= 0 else "inconclusive"
    out = {"R1_anticipates_risk": claim, "looks": results, "R2_daily_loss_limit_holds": "continues"}
    if final:
        weights = design["engine"]["weights"]
        worse = sum(sum(w*s["returns"][k] for k, w in weights.items()) < -s["limit"] for s in valid[:sessions])
        p = binomtest(worse, sessions, .05, alternative="greater").pvalue
        low, high = binomtest(worse, sessions, .05).proportion_ci(.95, method="exact")
        out["R2_daily_loss_limit_holds"] = ("not-supported" if p < st["limit_alpha"] else
                                            "supported" if high <= st["largest_rate"] else "inconclusive")
        out["limit"] = {"sessions": sessions, "exceptions": worse, "rate": worse/sessions, "exact95": [low, high], "excess_p": p}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--status", action="store_true")
    action.add_argument("--look", type=int)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    options = parser.parse_args()
    design = json.loads(DESIGN.read_text(encoding="utf-8"))
    looks = [x["sessions"] for x in design["sample"]["looks"]]
    valid, pending, excluded = classify(read_records(), stamped(), design)
    status = {"valid_sessions": len(valid), "next_look": next((n for n in looks if not look_is_complete(valid, pending, n)), None),
              "pending": pending, "excluded": excluded}
    if options.status:
        print(json.dumps(status, indent=1))
        return
    if options.look not in looks or not look_is_complete(valid, pending, options.look):
        raise SystemExit(f"Look {options.look} is not complete: {len(valid)} valid sessions, {len(pending)} pending")
    result = {"schema": "fund-daily-risk-live-verdict-v1", "design_sha256": digest(DESIGN),
              "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **status, "first_cut": valid[0]["cut"],
              **evaluate(valid, design, options.look), "limits": design["limits"]}
    options.output.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("R1_anticipates_risk", "R2_daily_loss_limit_holds", "looks")}, indent=1))


if __name__ == "__main__":
    main()
