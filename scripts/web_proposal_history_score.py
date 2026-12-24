"""Accounts and verdicts of the registered test of the web's default proposal.

Every year each rule moves its account to its new proposal at the close after
the decision. The references trade on the same days and pay the same costs. The
effect is the yearly difference of log growth, with the block bootstrap of
protocol v1. Every contrast keeps its least favourable reading over the two
block lengths and the two credit losses.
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
from fund_risk_holdout_verdict import coverage
from holdout_ranking_score import require, sha256

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "docs/estudio-propuesta-web-1966-2022-v1.json"
OUTPUT = ROOT / "docs/auditorias/propuesta-web-1966-2022.json"
SESSIONS, MONTHS = 252, 12


def read_returns(raw, extra=None):
    """Dates and simple daily returns; `extra` adds a yearly return to a fund."""
    rows = list(csv.DictReader(io.StringIO(gzip.decompress(raw).decode())))
    names = [k for k in rows[0] if k not in ("date", "bill_yield", "ten_year_yield")]
    out = {("CASH" if k == "BILL" else k): np.array([float(r[k] or "nan")/100 for r in rows]) for k in names}
    for k, v in (extra or {}).items():
        out[k] = out[k] + v/SESSIONS
    return [r["date"] for r in rows], out


def account(dates, returns, targets, rate, last):
    """Daily value from the first decision to `last`; trades at the close after each decision."""
    names, position = list(returns), {d: i for i, d in enumerate(dates)}
    matrix = np.column_stack([returns[k] for k in names])
    first, end, cash = position[min(targets)], position[last], names.index("CASH")
    orders = {position[d] + 1: np.array([w.get(k, 0.0) for k in names]) for d, w in targets.items()}
    held = np.zeros(len(names))
    held[cash] = 1.0
    value, traded, before = [1.0], [], {}
    for i in range(first + 1, end + 1):
        held = held*np.where(held > 0, 1 + matrix[i], 1)
        total = held.sum()
        if i in orders:
            before[i] = total
            notional = np.abs(np.delete(orders[i]*total - held, cash)).sum()
            traded.append(notional/total)
            total -= rate*notional
            held = orders[i]*total
        value.append(total)
    return {"dates": dates[first:end + 1], "value": np.array(value), "traded": traded, "before": before,
            "orders": sorted(orders)}


def monthly(a):
    """Log growth of each month after the first decision, which closes a month."""
    ends = [i for i, d in enumerate(a["dates"]) if i + 1 == len(a["dates"]) or a["dates"][i + 1][:7] != d[:7]]
    return np.diff(np.log(a["value"][ends]))


def trailing(dates, returns, date, *mixes):
    """Daily returns of fixed weights over the year up to the decision, on the days all of them have one."""
    i = dates.index(date) + 1
    rows = np.array([sum(w*returns[k][max(0, i - SESSIONS):i] for k, w in m.items()) for m in mixes])
    rows = rows[:, np.isfinite(rows).all(axis=0)]
    require(rows.shape[1] >= 126, f"Fewer than 126 returns before {date}")
    return rows


def references(dates, returns, targets, design):
    """Yearly targets of every reference, using only sessions up to each decision."""
    mix, out = design["references"]["mix"], {}
    for name in ("mix", "mandate", "bonds"):
        out[name] = {d: design["references"][name] for d in targets}
    out["same_beta"], out["same_risk"] = {}, {}
    for d, w in targets.items():
        own, stock, simple = trailing(dates, returns, d, w, {"SPY": 1}, mix)
        beta = float(np.clip(np.cov(own, stock)[0, 1]/stock.var(ddof=1), 0, 1))
        share = float(np.clip(own.std(ddof=1)/simple.std(ddof=1), 0, 1))
        out["same_beta"][d] = {"SPY": beta, "CASH": 1 - beta}
        out["same_risk"][d] = {k: share*v for k, v in mix.items() if k != "CASH"}
        out["same_risk"][d]["CASH"] = 1 - sum(out["same_risk"][d].values())
    first = min(targets)
    out["hold"] = {first: targets[first]}
    return out


def bootstrap(x, length, draws, seed):
    """Protocol v1: one-sided p-value of the centred mean and percentile 95 % interval."""
    require(len(x) >= 4*length, "Fewer than four blocks")
    rng, n, blocks = np.random.Generator(np.random.PCG64(seed)), len(x), -(-len(x)//length)
    index = ((rng.integers(0, n, (draws, blocks))[:, :, None] + np.arange(length)) % n).reshape(draws, -1)[:, :n]
    means = x[index].mean(axis=1)
    return (float((1 + np.sum(means - x.mean() >= x.mean()))/(draws + 1)),
            [float(v) for v in np.quantile(means, (.025, .975))])


def contrast(own, other, st):
    """Yearly difference of log growth with the less favourable of the block lengths."""
    x = monthly(own) - monthly(other)
    tests = [bootstrap(x, length, st["bootstrap_draws"], st["bootstrap_seed"]) for length in st["bootstrap_blocks"]]
    return {"months": len(x), "yearly": float(MONTHS*x.mean()), "one_sided_p": max(p for p, _ in tests),
            "interval95": [float(MONTHS*min(i[0] for _, i in tests)), float(MONTHS*max(i[1] for _, i in tests))]}


def describe(a):
    x, value = monthly(a), a["value"]
    years = np.add.reduceat(x, np.arange(0, len(x), MONTHS))
    return {"yearly_growth": float(np.expm1(MONTHS*x.mean())), "volatility": float(x.std(ddof=1)*np.sqrt(MONTHS)),
            "worst_drawdown": float((value/np.maximum.accumulate(value)).min() - 1),
            "worst_year": float(np.expm1(years.min())), "years_with_loss": int((years < 0).sum()),
            "yearly_trades": float(np.mean(a["traded"])), "final_value_of_one": float(value[-1])}


def verdicts(readings, design):
    """Registered rules on the least favourable reading of every contrast."""
    claims, out = design["primary_claims"], {}
    worst = {k: {"one_sided_p": max(r[k]["one_sided_p"] for r in readings),
                 "upper": max(r[k]["interval95"][1] for r in readings)} for k in claims}
    for family in design["families"].values():
        p = np.array([[worst[k]["one_sided_p"] for k in family["claims"]] + family["other_p"]])
        for k, accepted in zip(family["claims"], holm(p, design["statistics"]["alpha"])[0]):
            out[k] = ("supported" if accepted else "not-supported" if worst[k]["upper"] < claims[k]["useful_effect"]
                      else "inconclusive")
    return out, worst


def shown_figures(a, dates, decisions, design):
    """Figures the page shows with each proposal against the year that followed."""
    rows, ends = [], a["orders"][1:] + [None]
    base = dates.index(a["dates"][0])
    for d, start, end in zip(sorted(decisions), a["orders"], ends):
        f = decisions[d]["forecast"]
        if decisions[d]["status"] != "proposed":
            continue
        final = a["before"][end] if end else a["value"][-1]
        rows.append((d, final/a["value"][start - base] - 1, f))
    result, st = np.array([r for _, r, _ in rows]), design["statistics"]
    cover = coverage(rows, lambda x: x[1] < x[2]["p05"])
    verdict = ("not-supported" if cover["excess_p"] < st["alpha"] else
               "supported" if cover["exact95"][1] <= st["largest_loss_rate"] else "inconclusive")
    return verdict, {**cover, "worse_than_shown": [d for d, r, f in rows if r < f["p05"]],
                     "average_result": float(result.mean()), "average_expected": float(np.mean([f["mean"] for *_, f in rows])),
                     "years_with_loss": int((result < 0).sum()), "expected_years_with_loss": float(sum(f["loss_probability"] for *_, f in rows)),
                     "years_better_than_p95": int(sum(r > f["p95"] for _, r, f in rows)),
                     "by_year": {d: [round(float(r), 5), f["p05"], f["mean"]] for d, r, f in rows}}


def exposures(targets, cuts):
    """Average weights, years to maturity in price sensitivity, and share of credit."""
    names = sorted({k for w in targets.values() for k in w})
    duration = [sum(w.get(k, 0)*v["duration"] for k, v in cuts[d]["profiles"].items()) for d, w in targets.items()]
    return {"weights": {k: round(float(np.mean([w.get(k, 0) for w in targets.values()])), 4) for k in names},
            "duration": round(float(np.mean(duration)), 2),
            "corporate_bonds": round(float(np.mean([w.get("LQD", 0) + w.get("IGSB", 0) for w in targets.values()])), 4),
            "distinct_portfolios": len({json.dumps(w, sort_keys=True) for w in targets.values()})}


def run(design, raw, decisions, rate, extra=None, last=None):
    """Accounts of both rules and their references under one set of assumptions."""
    dates, returns = read_returns(raw, extra)
    out, last = {}, last or design["period"]["last_day"]
    for rule in design["rules"]:
        targets = {d: r[rule]["weights"] for d, r in decisions.items()}
        plans = {"own": targets, **references(dates, returns, targets, design)}
        out[rule] = {k: account(dates, returns, v, rate, last) for k, v in plans.items()}
    return dates, out


def contrasts(accounts, design):
    return {k: contrast(accounts[c["rule"]]["own"], accounts[c["rule"]][c["reference"]], design["statistics"])
            for k, c in design["primary_claims"].items()}


def score(design, decisions, raw, cuts, etf=None):
    costs, st = design["costs"], design["statistics"]
    rate = lambda k: k*(costs["spread_bps"]/2 + costs["slippage_bps"])/1e4
    dates, base = run(design, raw, decisions, rate(1))
    _, kind = run(design, raw, decisions, rate(1), design["engine_credit_loss_extra_return"])
    _, dear = run(design, raw, decisions, rate(costs["stress_multiple"]))
    readings = [contrasts(base, design), contrasts(kind, design)]
    result, worst = verdicts(readings, design)
    loss, figures = shown_figures(base["deployed"]["own"], dates, {d: r["deployed"] for d, r in decisions.items()}, design)
    softer = shown_figures(base["risk_only"]["own"], dates, {d: r["risk_only"] for d, r in decisions.items()}, design)[1]
    third = design["period"]["months"]//3
    parts = {k: [float(MONTHS*(monthly(base[c["rule"]]["own"]) - monthly(base[c["rule"]][c["reference"]]))[i*third:(i + 1)*third].mean())
                 for i in range(3)] for k, c in design["primary_claims"].items()}
    out = {"primary": readings[0], "with_the_credit_loss_of_the_engine": readings[1], "least_favourable": worst,
           "verdicts": {**result, "shown_loss": loss}, "shown_figures": {"deployed": figures, "risk_only": softer},
           "triple_costs": {k: v["yearly"] for k, v in contrasts(dear, design).items()}, "by_thirds": parts,
           "accounts": {rule: {k: describe(a) for k, a in base[rule].items()} for rule in base},
           "exposures": {**{rule: exposures({d: r[rule]["weights"] for d, r in decisions.items()}, cuts) for rule in design["rules"]},
                         "mix": exposures({d: design["references"]["mix"] for d in decisions}, cuts)},
           "without_proposal": {rule: [d for d, r in decisions.items() if r[rule]["status"] != "proposed"] for rule in design["rules"]}}
    if etf:
        etf_decisions = etf["decisions"]
        _, real = run(design, etf["raw"], etf_decisions, rate(1))
        same = {rule: float(np.mean([sum(min(w, etf_decisions[d][rule]["weights"].get(k, 0)) for k, w in decisions[d][rule]["weights"].items())
                                     for d in etf_decisions])) for rule in design["rules"]}
        _, copy = run(design, raw, {d: decisions[d] for d in etf_decisions}, rate(1))
        yearly = lambda a: {k: float(MONTHS*(monthly(a[c["rule"]]["own"]) - monthly(a[c["rule"]][c["reference"]])).mean())
                            for k, c in design["primary_claims"].items()}
        out["real_funds"] = {"decisions": len(etf_decisions), "shared_weight": same, "yearly": yearly(real), "yearly_rebuilt": yearly(copy)}
    return out


def read_sealed(design, root=ROOT):
    files = {}
    for name, item in design["sealed_files"].items():
        require(sha256(root / item["path"]) == item["sha256"], f"{name} differs from the registered file")
        files[name] = (root / item["path"]).read_bytes()
    return files


def read_decisions(folder):
    rows = [json.loads(p.read_text()) for p in sorted(Path(folder).glob("*.json"))]
    return {r["date"]: {k: v for k, v in r.items() if k != "date"} for r in rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decisions", type=Path, help="folder written by web_proposal_history.mjs")
    parser.add_argument("--etf-decisions", type=Path, help="same with the prices of the real funds")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    options = parser.parse_args()
    design = json.loads(DESIGN.read_text(encoding="utf-8"))
    files = read_sealed(design)
    stored = ROOT / design["decisions_file"]
    if options.decisions:
        stored.write_text(json.dumps({"schema": "web-proposal-history-decisions-v1", "rebuilt_funds": read_decisions(options.decisions),
                                      "real_funds": read_decisions(options.etf_decisions)}, indent=1, sort_keys=True) + "\n")
    saved, cuts = json.loads(stored.read_text()), json.loads(files["cuts"])["cuts"]
    require(sorted(saved["rebuilt_funds"]) == sorted(cuts), "A decision is missing")
    out = score(design, saved["rebuilt_funds"], files["funds"], cuts, {"raw": files["real_funds"], "decisions": saved["real_funds"]})
    report = {"schema": "web-proposal-history-verdict-v1", "design_sha256": sha256(DESIGN), "decisions_sha256": sha256(stored),
              **out, "production_eligible": False, "limits": design["limits"]}
    options.output.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(out["verdicts"], indent=1))


if __name__ == "__main__":
    main()
