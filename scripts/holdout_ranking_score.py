"""Score the registered 2011-2022 test of the stock ranking.

Reads the sealed panel (inputs and forecasts), the sealed returns and the
registered design, and refuses to run when any of them changed. `--permuted`
shuffles the returns among the stocks of every month: it exercises the whole
path without showing any relation between forecasts and returns.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from confirmatory_family21_stress import holm
from confirmatory_fixed_b_stress import bartlett_statistics, monte_carlo_pvalues

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "docs/estudio-orden-acciones-2011-2022-v1.json"
OUTPUT = ROOT / "docs/auditorias/orden-acciones-2011-2022.json"
TRAITS = ("log_size", "log_bm", "ret_12_2", "log_issues", "accruals", "roa", "log_ag")
NUMBERS = ("index_weight", "anchor", "alpha", "beta", "earnings_yield", "composite", *TRAITS)
SIGNS = {"log_size": -1, "log_bm": 1, "ret_12_2": 1, "log_issues": -1, "accruals": -1, "roa": 1, "log_ag": -1}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_sealed(design, root=ROOT):
    """Sealed files of the design, verified before anything is parsed."""
    files = design["sealed_files"]
    for name, item in files.items():
        require(sha256(root / item["path"]) == item["sha256"], f"{name} differs from the registered file")
    rows = {k: list(csv.DictReader(io.StringIO(gzip.decompress((root / files[k]["path"]).read_bytes()).decode())))
            for k in ("panel", "outcomes")}
    windows = json.loads((root / files["windows"]["path"]).read_text(encoding="utf-8"))["windows"]
    return rows["panel"], rows["outcomes"], windows


def cross_sections(panel, outcomes, windows):
    """One dictionary of aligned arrays per cut: stocks with a return only."""
    realized = {(r["cut"], r["ticker"]): r for r in outcomes if r["total_return"]}
    by = {}
    for r in panel:
        o = realized.get((r["cut"], r["ticker"]))
        if o:
            by.setdefault(r["cut"], []).append((r, o))
    months = []
    for cut in sorted(windows):
        w, pairs = windows[cut], by[cut]
        m = {k: np.array([float(r[k]) if r[k] else np.nan for r, _ in pairs]) for k in NUMBERS}
        m["cut"], m["ticker"] = cut, np.array([r["ticker"] for r, _ in pairs])
        m["sector"] = np.array([r["sector"] for r, _ in pairs])
        m["forecast"] = np.array([r["status"] == "forecast" for r, _ in pairs])
        m["clean"] = np.array([r["binding"] != "constant-basis" and o["rule"] in ("complete", "terminated")
                               and float(o["spread"]) <= .01 for r, o in pairs])
        m["total"] = np.array([float(o["total_return"]) for _, o in pairs])
        # Beta of the engine at the cut; the market's when prices were too short to estimate it.
        beta = np.where(np.isfinite(m["beta"]), m["beta"], 1.0)
        m["active"] = m["total"] - w["risk_free_return"] - beta*(w["market_return"] - w["risk_free_return"])
        months.append(m)
    return months


def permute(months, seed):
    rng = np.random.Generator(np.random.PCG64(seed))
    for m in months:
        order = rng.permutation(len(m["total"]))
        m["total"], m["active"] = m["total"][order], m["active"][order]
    return months


def ranks(x):
    """Average ranks, ties shared."""
    x = np.asarray(x, dtype=np.float64)
    order = np.argsort(x, kind="stable")
    s = x[order]
    start = np.flatnonzero(np.r_[True, s[1:] != s[:-1]])
    end = np.r_[start[1:], len(x)]
    out = np.empty(len(x))
    out[order] = np.repeat((start + end + 1)/2, end - start)
    return out


def correlation(a, b):
    a, b = a - a.mean(), b - b.mean()
    scale = np.sqrt(np.sum(a*a)*np.sum(b*b))
    require(scale > 0, "Constant ranking")
    return float(np.sum(a*b)/scale)


def spearman(x, y):
    good = np.isfinite(x) & np.isfinite(y)
    return correlation(ranks(x[good]), ranks(y[good]))


def sector_spearman(x, y, sector, minimum):
    """Correlation of ranks taken inside each sector, so differences between sectors do not count."""
    good, a, b = np.isfinite(x) & np.isfinite(y), [], []
    for s in np.unique(sector[good]):
        k = good & (sector == s)
        n = int(k.sum())
        if n >= minimum:
            a.append((ranks(x[k]) - (n + 1)/2)/n)
            b.append((ranks(y[k]) - (n + 1)/2)/n)
    return correlation(np.concatenate(a), np.concatenate(b))


def monthly_series(months, design):
    minimum, largest = design["statistics"]["minimum_sector_stocks"], design["statistics"]["largest_stocks"]
    out = {}

    def add(name, value):
        out.setdefault(name, []).append(value)

    for m in months:
        f, every = m["forecast"], np.ones(len(m["total"]), bool)
        top = np.zeros(len(every), bool)
        top[np.argsort(-np.where(f, np.nan_to_num(m["index_weight"]), -1), kind="stable")[:largest]] = True
        for label, k in (("", f), ("|largest", f & top), ("|clean", f & m["clean"])):
            engine, simple = spearman(m["anchor"][k], m["total"][k]), spearman(m["earnings_yield"][k], m["total"][k])
            add("engine_total" + label, engine)
            add("earnings_yield_total" + label, simple)
            add("H1" + label, engine - simple)
            add("H2" + label, spearman(m["alpha"][k], m["active"][k]))
            add("composite_same_stocks" + label, spearman(m["composite"][k], m["active"][k]))
        add("H3", spearman(m["composite"], m["active"]))
        add("H3|clean", spearman(m["composite"][m["clean"]], m["active"][m["clean"]]))
        add("composite_minus_engine", out["composite_same_stocks"][-1] - out["H2"][-1])
        s = m["sector"]
        add("H1|sector", sector_spearman(m["anchor"][f], m["total"][f], s[f], minimum)
            - sector_spearman(m["earnings_yield"][f], m["total"][f], s[f], minimum))
        add("H2|sector", sector_spearman(m["alpha"][f], m["active"][f], s[f], minimum))
        add("H3|sector", sector_spearman(m["composite"], m["active"], s, minimum))
        for t in TRAITS:
            add("trait:" + t, SIGNS[t]*spearman(m[t][every], m["active"][every]))
        add("trait:earnings_yield", spearman(m["earnings_yield"][f], m["active"][f]))
    return {k: np.array(v) for k, v in out.items()}


def reference(n, lags, draws, seed):
    """Null distribution of the statistic for independent Gaussian series of the same length."""
    rng = np.random.Generator(np.random.PCG64(seed))
    return np.sort(np.concatenate([bartlett_statistics(rng.standard_normal((min(5000, draws - i), n)), lags)
                                   for i in range(0, draws, 5000)]))


def describe(x, lags, ref):
    x = np.asarray(x, dtype=np.float64)
    n = len(x)
    stat = float(bartlett_statistics(x[None], lags)[0])
    # sqrt(n/lrv) is the statistic of the same series moved to mean one
    se = 1/float(bartlett_statistics((x - x.mean() + 1)[None], lags)[0])
    half = float(ref[int(np.ceil(.975*len(ref))) - 1])*se
    return {"months": n, "mean": float(x.mean()), "monthly_sd": float(x.std(ddof=1)), "standard_error": se,
            "statistic": stat, "one_sided_p": float(monte_carlo_pvalues(np.array([stat]), ref)[0]),
            "interval95": [float(x.mean()) - half, float(x.mean()) + half], "share_positive": float((x > 0).mean())}


def quintile(months, signal, cost):
    """Equal-weighted best fifth against all the stocks it is chosen from, held one month."""
    gain, active, turnover, held = [], [], [], None
    for m in months:
        k = np.flatnonzero(m["forecast"] & np.isfinite(m[signal]))
        best = k[np.argsort(-m[signal][k], kind="stable")[:len(k)//5]]
        names = set(m["ticker"][best])
        turnover.append(1.0 if held is None else 1 - len(names & held)/len(names))
        held = names
        gain.append(m["total"][best].mean() - m["total"][k].mean())
        active.append(m["active"][best].mean() - m["active"][k].mean())
    gain, active, turnover = map(np.array, (gain, active, turnover))
    net = gain - 2*turnover*cost
    return {"annual_gross": float(12*gain.mean()), "annual_net": float(12*net.mean()),
            "annual_net_standard_error": float(12*net.std(ddof=1)/np.sqrt(len(net))),
            "annual_beta_adjusted_gross": float(12*active.mean()), "monthly_turnover": float(turnover[1:].mean()),
            "cost_per_side": cost}


def verdicts(tests, extra, design):
    """Registered rules: one conclusion per hypothesis and the two decisions that follow."""
    names, useful = list(design["primary_claims"]), {k: v["useful_effect"] for k, v in design["primary_claims"].items()}
    rejected = holm(np.array([[tests[k]["one_sided_p"] for k in names]]), design["statistics"]["alpha"])[0]
    out = {}
    for k, reject in zip(names, rejected):
        out[k] = ("supported" if reject else
                  "not-supported" if tests[k]["interval95"][1] < useful[k] else "inconclusive")
    inside = all(extra[k + "|sector"]["one_sided_p"] < design["statistics"]["alpha"] for k in ("H1", "H2"))
    engine = ("supported" if out["H1"] == out["H2"] == "supported" and inside else
              "not-supported" if "not-supported" in (out["H1"], out["H2"]) else "inconclusive")
    candidate = bool(out["H3"] == "supported" and tests["H3"]["mean"] >= useful["H3"]
                     and extra["H3|after_article"]["mean"] > 0 and extra["composite_minus_engine"]["mean"] > 0)
    return {**out, "engine_stock_ranking": engine, "published_model_is_candidate": candidate}


def score(design, root=ROOT, permuted=None):
    months = cross_sections(*read_sealed(design, root))
    require(len(months) == design["period"]["months"], "Unexpected number of cuts")
    if permuted is not None:
        permute(months, permuted)
    st, series = design["statistics"], monthly_series(months, design)
    cuts = np.array([m["cut"] for m in months])
    late = cuts >= design["period"]["first_cut_after_article"]
    refs = {}

    def test(x, lags=st["lags"]):
        key = (len(x), min(lags, len(x) - 1))
        if key not in refs:
            refs[key] = reference(*key, st["reference_draws"], st["reference_seed"])
        return describe(x, key[1], refs[key])

    tests = {k: test(series[k]) for k in design["primary_claims"]}
    extra = {k: test(v) for k, v in series.items() if k not in tests}
    for k in (*tests, "composite_same_stocks", "composite_minus_engine"):
        extra[k + "|before_2014"], extra[k + "|after_article"] = test(series[k][~late]), test(series[k][late])
    for k in tests:
        extra[k + "|full_bandwidth"] = test(series[k], len(cuts) - 1)
    forecast = [int(m["forecast"].sum()) for m in months]
    return {"schema": "stock-ranking-holdout-score-v1", "permuted_returns": permuted is not None,
            "coverage": {"cuts": len(cuts), "first_cut": cuts[0], "last_cut": cuts[-1],
                         "stocks_with_forecast": [min(forecast), int(np.median(forecast)), max(forecast)],
                         "stock_months_with_forecast": sum(forecast),
                         "stock_months": int(sum(len(m["total"]) for m in months))},
            "primary": tests, "verdicts": verdicts(tests, extra, design), "descriptive": extra,
            "best_fifth": {k: quintile(months, k, st["cost_per_side"]) for k in ("alpha", "anchor", "earnings_yield", "composite")},
            "monthly": {"cut": cuts.tolist(), **{k: [round(float(v), 6) for v in series[k]] for k in
                                                 (*tests, "engine_total", "earnings_yield_total", "composite_same_stocks")}},
            "production_eligible": False, "limits": design["limits"]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--permuted", type=int, help="seed: shuffle the returns inside every month and write nothing")
    p.add_argument("--output", type=Path, default=OUTPUT)
    a = p.parse_args()
    design = json.loads(DESIGN.read_text(encoding="utf-8"))
    report = {"design_sha256": sha256(DESIGN), **score(design, permuted=a.permuted)}
    if a.permuted is None:
        a.output.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    show = lambda d: {k: (round(v["mean"], 4), round(v["standard_error"], 4), round(v["one_sided_p"], 4)) for k, v in d.items()}
    print(json.dumps({"coverage": report["coverage"], "primary": show(report["primary"]), "verdicts": report["verdicts"],
                      "descriptive": show(report["descriptive"]), "best_fifth": report["best_fifth"]}, indent=1))


if __name__ == "__main__":
    main()
