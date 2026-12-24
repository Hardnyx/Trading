"""Registered v3 inference, fixed before any origin was captured.

docs/protocolo-confirmacion-integral-v3-enmienda-analisis.json fixes it:

- ranking_ic:21 is tested once, after the decision day of the 120th scored month of
  its series, on those 120 monthly IC differences in cut order;
- net_economic_value:21 is looked at after the decision day of every 12th complete
  account of its series, up to 10 looks, on the monthly values counted so far;
- both use the KVB statistic (Bartlett, M = n - 1, b = 1) with the reference of arm B
  of docs/estudio-calibracion-familia-21-v1.json, the procedure that calibration
  evaluated: 100000 standard Gaussian series of 1200 months from PCG64(20261117).

The months of each series are the month-end cuts from the first eligible cut of the
activation record whose decision day has passed. Before the registered times the
analysis reports counts and reasons only: never a statistic, a mean or a p-value.
A month without a value (no capture, another code cohort, not scored, an account that
is not complete) is listed with its reason and never imputed. While the record set of a
month can be written and is not, the harm monitor computes nothing, so leaving a set
unwritten cannot remove a month.

    python scripts/v3_confirmatory_analysis.py              # both tests, or their counts
    python scripts/v3_confirmatory_analysis.py --size-check # synthetic null rejection rates
"""
import argparse
import json
import math
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import numpy as np

try:
    from . import v3_admission as va
    from . import v3_cashflow_evidence as builder
    from . import v3_ranking_ic as ic
    from .confirmatory_family21_stress import kvb_reference
    from .confirmatory_fixed_b_stress import bartlett_statistics
except ImportError:  # run as a script
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import v3_admission as va
    import v3_cashflow_evidence as builder
    import v3_ranking_ic as ic
    from confirmatory_family21_stress import kvb_reference
    from confirmatory_fixed_b_stress import bartlett_statistics

ROOT = Path(__file__).resolve().parents[1]
AMENDMENT = "docs/protocolo-confirmacion-integral-v3-enmienda-analisis.json"
REFERENCE_SEED, REFERENCE_DRAWS, REFERENCE_LENGTH = 20261117, 100000, 1200
# Order statistics of the sorted reference computed at registration (numpy 2.5.3). The
# analysis refuses an environment that does not reproduce them.
REFERENCE_CHECKS = {500: -7.027612550544068, 5000: -3.7553028558924804, 95000: 3.767796491064473,
                    97500: 4.74179272602462, 99000: 6.060318240799236, 99500: 7.083369080516187}
PRIMARY_MONTHS, ALPHA, MATERIAL = 120, 0.05, 0.03
LOOK_MONTHS, LOOKS, ALPHA_PER_LOOK = 12, 10, 0.005
SIZE_SEED, SIZE_REPLICATIONS = 20261224, 20000


def reference():
    """The sorted arm-B reference; it must reproduce the registered order statistics."""
    ref = kvb_reference(REFERENCE_SEED, draws=REFERENCE_DRAWS, length=REFERENCE_LENGTH)
    for index, value in REFERENCE_CHECKS.items():
        if not math.isclose(float(ref[index]), value, rel_tol=1e-9, abs_tol=0):
            raise ValueError(f"the reference does not reproduce its registered value at {index}: "
                             f"{ref[index]!r} instead of {value!r}")
    return ref


def statistic(values):
    """sqrt(n) * mean / sqrt(Bartlett long-run variance with M = n - 1); NaN if it is not positive."""
    x = np.asarray(values, dtype=np.float64)
    if x.ndim != 1 or len(x) < 2 or not np.all(np.isfinite(x)):
        raise ValueError("the statistic needs at least two finite monthly values")
    return float(bartlett_statistics(x[None, :], len(x) - 1)[0])


def upper_p(t, ref):
    """(1 + #{reference >= t}) / (1 + draws); an undefined statistic gives 1."""
    if not math.isfinite(t):
        return 1.0
    return (1 + len(ref) - int(np.searchsorted(ref, t, side="left"))) / (1 + len(ref))


def lower_p(t, ref):
    """(1 + #{reference <= t}) / (1 + draws); an undefined statistic gives 1."""
    if not math.isfinite(t):
        return 1.0
    return (1 + int(np.searchsorted(ref, t, side="right"))) / (1 + len(ref))


def decided(cut, today):
    return today > ic.decision_day(cut)[3]


def series_cuts(first, today):
    """Month-end cuts from the first eligible cut whose decision day has passed."""
    if not first:
        return []
    year, month, cuts = int(first[:4]), int(first[5:7]), []
    while True:
        cut = va.month_end_cut(year, month).isoformat()
        if not decided(cut, today):
            return cuts
        if cut >= first:
            cuts.append(cut)
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def absent(cut, row, reasons):
    if row is None:
        return {"cut": cut, "status": "no-capture", "reasons": ["no origin was captured at this cut"]}
    return {"cut": cut, "status": row.get("status"), "reasons": reasons}


def ranking_months(rows, first, today):
    """Scored months of the series, and every other month of the series with its reason."""
    by_cut, counted, missing = {row["cut"]: row for row in rows}, [], []
    for cut in series_cuts(first, today):
        row = by_cut.get(cut)
        if row is not None and row.get("confirmatory_series_eligible") and row.get("status") == "scored":
            counted.append(row)
        else:
            missing.append(absent(cut, row, list((row or {}).get("eligibility_blockers") or [])
                                  + list((row or {}).get("reasons") or [])))
    return counted, missing


def primary_test(rows, first, today=None, ref=None):
    """ranking_ic:21, once its 120th scored month is decided; counts and reasons until then."""
    today = today or date.today()
    counted, absent = ranking_months(rows, first, today)
    result = {"test": "ranking_ic:21", "scored_months": len(counted), "months_needed": PRIMARY_MONTHS}
    if len(counted) < PRIMARY_MONTHS:
        return {**result, "status": "waiting", "absent_months": absent}
    months = counted[:PRIMARY_MONTHS]
    last = months[-1]["cut"]
    values = [row["ic_difference"] for row in months]
    t = statistic(values)
    p = upper_p(t, reference() if ref is None else ref)
    mean = float(np.mean(values))
    return {**result, "status": "tested", "first_cut": months[0]["cut"], "last_cut": last,
            "absent_months": [a for a in absent if a["cut"] <= last],
            "statistic": t, "p_value": p, "mean_improvement": mean, "claim": claim(p, mean)}


def claim(p, mean):
    """The registered claim rule of ranking_ic:21."""
    if p >= ALPHA:
        return "not_supported"
    return "supported_and_material" if mean >= MATERIAL else "supported_not_material"


def harm_months(accounts, first, today):
    """Complete eligible accounts of the series, and every other month with its reasons."""
    by_cut, counted, missing = {row["cut"]: row for row in accounts}, [], []
    for cut in series_cuts(first, today):
        row = by_cut.get(cut)
        value = (row or {}).get("monthly_value")
        if (row is not None and row.get("harm_monitor_eligible") and row.get("status") == "complete"
                and isinstance(value, (int, float)) and math.isfinite(value)):
            counted.append(row)
        else:
            missing.append(absent(cut, row, list((row or {}).get("eligibility_blockers") or [])
                                  + list((row or {}).get("blockers") or [])))
    return counted, missing


def unwritten_sets(root, cuts, today, stamps=None):
    """Captured months whose record set the evidence of their decision day makes ready
    and that are not written yet."""
    root = Path(root)
    return [cut for cut in cuts if not (root / builder.CLOSES / f"{cut}.json").exists()
            and builder.build(root, cut, stamps, today).get("ready")]


def harm_looks(accounts, first, today=None, ref=None, unwritten=()):
    """net_economic_value:21 at every 12th complete month, up to 10 looks; stops at a recorded harm."""
    today = today or date.today()
    counted, absent = harm_months(accounts, first, today)
    if unwritten:
        return {"test": "net_economic_value:21", "complete_months": len(counted),
                "status": "blocked-unwritten-record-set", "unwritten_record_sets": sorted(unwritten),
                "absent_months": absent, "looks": []}
    due = min(LOOKS, len(counted) // LOOK_MONTHS)
    looks = []
    if due:
        ref = reference() if ref is None else ref
    for k in range(1, due + 1):
        months = counted[:LOOK_MONTHS * k]
        values = [row["monthly_value"] for row in months]
        t = statistic(values)
        p = lower_p(t, ref)
        looks.append({"look": k, "months": len(months), "last_cut": months[-1]["cut"], "statistic": t,
                      "p_value": p, "effect": 12 * float(np.mean(values)), "harm": p < ALPHA_PER_LOOK})
        if looks[-1]["harm"]:
            break
    harm = bool(looks) and looks[-1]["harm"]
    done = harm or len(looks) == LOOKS
    return {"test": "net_economic_value:21", "complete_months": len(counted),
            "status": "harm-recorded" if harm else "looks-complete" if done else "monitoring",
            "next_look_after_months": None if done else LOOK_MONTHS * (len(looks) + 1),
            "absent_months": absent, "looks": looks}


def size_check(replications=SIZE_REPLICATIONS, seed=SIZE_SEED, ref=None):
    """Null rejection rates on synthetic Gaussian series only (no market data): the primary
    test at 120 months, each harm look on its own, and any of the 10 looks of one series."""
    ref = reference() if ref is None else ref
    rng = np.random.Generator(np.random.PCG64(seed))
    rates = {}
    for phi in (0.0, 0.3):
        noise = rng.standard_normal((replications, PRIMARY_MONTHS + 50))
        x = np.empty_like(noise)
        x[:, 0] = noise[:, 0] / math.sqrt(1 - phi * phi)
        for t in range(1, x.shape[1]):
            x[:, t] = phi * x[:, t - 1] + noise[:, t]
        x = x[:, 50:]
        stats = {n: bartlett_statistics(x[:, :n], n - 1) for n in range(LOOK_MONTHS, PRIMARY_MONTHS + 1, LOOK_MONTHS)}
        primary = np.array([upper_p(s, ref) for s in stats[PRIMARY_MONTHS]]) < ALPHA
        looks = {n: np.array([lower_p(s, ref) for s in values]) < ALPHA_PER_LOOK for n, values in stats.items()}
        rates[f"ar1_{phi}"] = {"primary_at_120": float(primary.mean()),
                               "harm_look": {str(n): float(r.mean()) for n, r in looks.items()},
                               "harm_any_of_10_looks": float(np.any(np.array(list(looks.values())), axis=0).mean())}
    return {"seed": seed, "replications": replications, "rates": rates,
            "note": "synthetic Gaussian AR(1) series under the null; not market data and not evidence"}


def account_rows(root):
    """Accounts audited by scripts/forward_account_bridge.mjs."""
    run = subprocess.run(["node", "scripts/forward_account_bridge.mjs"], cwd=root, capture_output=True,
                         text=True, check=True, env={**os.environ, "PYTHON": sys.executable})
    return json.loads(run.stdout)["accounts"]


def audit(root=ROOT, today=None):
    root = Path(root)
    today = today or date.today()
    path = root / va.ACTIVATION
    first = (json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}).get("first_eligible_cut")
    ranking = ic.audit(root, today)["rows"]
    captured = {row["cut"] for row in ranking}
    unwritten = unwritten_sets(root, [cut for cut in series_cuts(first, today) if cut in captured], today)
    return {"schema": "v3-confirmatory-analysis-v1", "amendment": AMENDMENT, "first_eligible_cut": first,
            "ranking_ic:21": primary_test(ranking, first, today),
            "net_economic_value:21": harm_looks(account_rows(root) if ranking else [], first, today,
                                                unwritten=unwritten)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--size-check", action="store_true", help="synthetic null rejection rates only")
    args = parser.parse_args(argv)
    print(json.dumps(size_check() if args.size_check else audit(), indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
