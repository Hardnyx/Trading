"""Score the registered 2011-2022 test of level and ranking at 1, 3 and 12 months.

Level: squared error of the engine's expected return against the expanding mean
of every stock. Ranking: Spearman correlation of the engine's expected return
minus that of earnings yield. Reads sealed files only and refuses to run when
any of them, or the registered design, changed.
"""
import argparse
import csv
import gzip
import io
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from confirmatory_family21_stress import holm
from confirmatory_fixed_b_stress import bartlett_statistics
from holdout_ranking_score import describe, read_sealed, require, sector_spearman, sha256, spearman

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "docs/estudio-horizontes-acciones-2011-2022-v1.json"
OUTPUT = ROOT / "docs/auditorias/horizontes-acciones-2011-2022.json"
SESSIONS = 252


def read_horizons(design, root=ROOT):
    item = design["sealed_files"]["horizons"]
    require(sha256(root / item["path"]) == item["sha256"], "horizons differs from the registered file")
    return list(csv.DictReader(io.StringIO(gzip.decompress((root / item["path"]).read_bytes()).decode())))


def origins(panel, outcomes, windows, horizons, months):
    """Aligned arrays per cut whose window of `months` consecutive months is complete."""
    cuts = sorted(windows)
    realized = ({(r["cut"], r["ticker"]): r["total_return"] for r in outcomes} if months == 1 else
                {(r["cut"], r["ticker"]): r[f"return_{months}m"] for r in horizons})
    trained = {(r["cut"], r["ticker"]): r["training_mean"] for r in horizons}
    by, missing = {}, 0
    for r in panel:
        if r["status"] != "forecast" or r["cut"] not in windows:
            continue
        key = (r["cut"], r["ticker"])
        by.setdefault(r["cut"], []).append((r, trained.get(key), realized.get(key)))
    out = []
    for i, cut in enumerate(cuts[:len(cuts) - months + 1]):
        rows = [x for x in by[cut] if x[1] and x[2]]
        missing += len(by[cut]) - len(rows)
        sessions = sum(windows[c]["sessions"] for c in cuts[i:i + months])
        number = lambda k: np.array([float(r[k]) for r, _, _ in rows])
        mean = np.array([float(m) for _, m, _ in rows])
        out.append({"cut": cut, "sessions": sessions, "sector": np.array([r["sector"] for r, _, _ in rows]),
                    "anchor": number("anchor"), "earnings_yield": number("earnings_yield"),
                    "realized": np.array([float(y) for _, _, y in rows]),
                    "engine": (1 + number("anchor"))**(sessions/SESSIONS) - 1,
                    "own_mean": (1 + mean)**sessions - 1,
                    "common_mean": np.full(len(rows), (1 + mean.mean())**sessions - 1)})
    return out, missing


def series(rows, minimum):
    """One paired effect per origin; every stock and every origin weighs the same."""
    out = {}
    for m in rows:
        y, error = m["realized"], {k: float(np.mean((m[k] - m["realized"])**2)) for k in ("engine", "own_mean", "common_mean")}
        engine, simple = spearman(m["anchor"], y), spearman(m["earnings_yield"], y)
        for name, value in {"mse": error["own_mean"] - error["engine"], "mse_common": error["common_mean"] - error["engine"],
                            "ic": engine - simple, "engine_ic": engine, "earnings_yield_ic": simple,
                            "ic_sector": sector_spearman(m["anchor"], y, m["sector"], minimum)
                            - sector_spearman(m["earnings_yield"], y, m["sector"], minimum),
                            "error_engine": error["engine"], "error_own_mean": error["own_mean"],
                            "error_common_mean": error["common_mean"], "realized": float(y.mean()),
                            "forecast_engine": float(m["engine"].mean()), "forecast_own_mean": float(m["own_mean"].mean())}.items():
            out.setdefault(name, []).append(value)
    return {k: np.array(v) for k, v in out.items()}


def reference(n, months, lags, draws, seed):
    """Null distribution for independent Gaussian months added over the same overlap."""
    rng, out = np.random.Generator(np.random.PCG64(seed)), []
    for i in range(0, draws, 5000):
        total = np.cumsum(np.c_[np.zeros(5000), rng.standard_normal((5000, n + months - 1))], axis=1)
        out.append(bartlett_statistics(total[:, months:] - total[:, :-months], lags))
    return np.sort(np.concatenate(out))


def block_bootstrap(x, length, draws, seed):
    """One-sided p-value of protocol v1: circular blocks of the centred effects."""
    if len(x) < 4*length:
        return None
    rng, n, centred = np.random.Generator(np.random.PCG64(seed)), len(x), x - x.mean()
    blocks = -(-n//length)
    start = rng.integers(0, n, (draws, blocks))
    index = ((start[:, :, None] + np.arange(length)) % n).reshape(draws, -1)[:, :n]
    return float((1 + np.sum(centred[index].mean(axis=1) >= x.mean()))/(draws + 1))


def verdicts(tests, common, design):
    """Registered rules. The seventh contrast of the family, not computed here, counts with p = 1."""
    names, useful = list(design["primary_claims"]), {k: v["useful_effect"] for k, v in design["primary_claims"].items()}
    p = np.array([[tests[k]["one_sided_p"] for k in names] + [1.0]*(design["statistics"]["family_size"] - len(names))])
    accepted = holm(p, design["statistics"]["alpha"])[0]
    out = {}
    for k, accept in zip(names, accepted):
        upper = tests[k]["interval95"][1]
        if not k.startswith("mse"):
            out[k] = "supported" if accept else "not-supported" if upper < useful[k] else "inconclusive"
            continue
        c, scale = common[k], tests[k]["reference_error"]
        beats = c["one_sided_p"] < design["statistics"]["alpha"]
        out[k] = ("supported" if accept and beats else
                  "not-supported" if (upper/scale if not accept else c["interval95"][1]/c["reference_error"]) < useful[k]
                  else "inconclusive")
    return out


def score(design, root=ROOT):
    panel, outcomes, windows = read_sealed(design, root)
    horizons, st = read_horizons(design, root), design["statistics"]
    tests, common, extra, monthly, coverage = {}, {}, {}, {}, {}
    for months in design["horizons_months"]:
        rows, missing = origins(panel, outcomes, windows, horizons, months)
        x, lags = series(rows, st["minimum_sector_stocks"]), st["lags"][str(months)]
        ref = reference(len(rows), months, lags, st["reference_draws"], st["reference_seed"])
        coverage[str(months)] = {"origins": len(rows), "first": rows[0]["cut"], "last": rows[-1]["cut"],
                                 "forecasts": int(sum(len(m["realized"]) for m in rows)), "without_return_or_mean": missing,
                                 "median_sessions": int(np.median([m["sessions"] for m in rows]))}
        for kind in ("mse", "ic"):
            tests[f"{kind}:{months}"] = describe(x[kind], lags, ref)
            for length in st["bootstrap_blocks"]:
                extra[f"{kind}:{months}|bootstrap{length}"] = {"one_sided_p": block_bootstrap(
                    x[kind], length, st["bootstrap_draws"], st["bootstrap_seed"])}
        tests[f"mse:{months}"]["reference_error"] = float(x["error_own_mean"].mean())
        common[f"mse:{months}"] = {**describe(x["mse_common"], lags, ref), "reference_error": float(x["error_common_mean"].mean())}
        for k in ("engine_ic", "earnings_yield_ic", "ic_sector"):
            extra[f"{k}:{months}"] = describe(x[k], lags, ref)
        extra[f"level:{months}"] = {k: float(x[k].mean()) for k in ("realized", "forecast_engine", "forecast_own_mean")}
        extra[f"mse:{months}|apart"] = float(x["mse"][::months].mean()/x["error_own_mean"][::months].mean())
        extra[f"ic:{months}|apart"] = float(x["ic"][::months].mean())
        monthly[str(months)] = {"cut": [m["cut"] for m in rows], **{k: [round(float(v), 6) for v in x[k]] for k in (
            "mse", "mse_common", "error_own_mean", "ic", "engine_ic", "earnings_yield_ic", "realized")}}
    return {"schema": "stock-horizon-holdout-score-v1", "coverage": coverage, "primary": tests,
            "against_common_mean": common, "verdicts": verdicts(tests, common, design), "descriptive": extra,
            "monthly": monthly, "production_eligible": False, "limits": design["limits"]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=OUTPUT)
    a = p.parse_args()
    design = json.loads(DESIGN.read_text(encoding="utf-8"))
    report = {"design_sha256": sha256(DESIGN), **score(design)}
    a.output.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    short = lambda d: (round(d["mean"], 5), round(d["standard_error"], 5), round(d["one_sided_p"], 4))
    print(json.dumps({"coverage": report["coverage"], "verdicts": report["verdicts"],
                      "primary": {k: (*short(v), *([round(v["mean"]/v["reference_error"], 4)] if "reference_error" in v else []))
                                  for k, v in report["primary"].items()},
                      "against_common_mean": {k: (*short(v), round(v["mean"]/v["reference_error"], 4))
                                              for k, v in report["against_common_mean"].items()},
                      "descriptive": {k: short(v) if isinstance(v, dict) and "mean" in v else v
                                      for k, v in report["descriptive"].items()}}, indent=1))


if __name__ == "__main__":
    main()
