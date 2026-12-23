"""Apply the registered rules to the monthly losses announced in foreign markets."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fund_risk_holdout_verdict import ROOT, coverage, digest, gain, tail_loss
from summarize_price_risk import holm_adjust, nonoverlapping

DESIGN = ROOT / "docs/estudio-perdida-mensual-v1.json"
OUTPUT = ROOT / "docs/auditorias/perdida-mensual-1992-2021.json"
# Limits of the month under each forecast: the proposed one, the one it replaces and its version without the widening.
LIMITS = {"proposed": lambda r: -r["var95"], "replaced": lambda r: r["drift"] - r["unadjusted"], "zero_mean_only": lambda r: -r["unadjusted"]}


def losses(rows, name):
    return np.array([tail_loss(LIMITS[name](r), r["realized"]) for r in rows])


def worse_months(rows, name):
    return coverage(rows, lambda r: r["realized"] < LIMITS[name](r))


def verdicts(cells, improvement, design):
    st = design["statistics"]
    excess = holm_adjust([c["excess_p"] for c in cells])
    holds = ("not-supported" if min(excess) < st["alpha"] else
             "supported" if all(c["exact95"][1] <= st["largest_rate"] for c in cells) else "inconclusive")
    better = ("not-supported" if improvement["mean"] <= 0 else
              "supported" if improvement["one_sided_p"] < st["alpha"] else "inconclusive")
    return {"A_monthly_loss_holds": holds, "B_better_than_the_replaced_forecast": better,
            "figure_may_be_shown": holds == "supported" and better != "not-supported"}


def evaluate(report, design):
    st, cache, by = design["statistics"], {}, {}
    for target in design["targets"]:
        by[target["id"]] = nonoverlapping([r for r in report["records"] if r["target"] == target["id"]])
    regions = [t["id"] for t in design["targets"] if t["role"] == "primary"]
    if len({tuple(r["cut"] for r in by[k]) for k in regions}) != 1:
        raise ValueError("The regions do not share their months")
    pooled = {name: np.mean([losses(by[k], name) for k in regions], axis=0) for name in LIMITS}
    cells = [{"target": k, **worse_months(by[k], "proposed")} for k in regions]
    improvement = gain(pooled["proposed"], pooled["replaced"], st, cache)
    descriptive = {k: {**{name: worse_months(rows, name) for name in LIMITS},
                       "loss_gain_over_replaced": gain(losses(rows, "proposed"), losses(rows, "replaced"), st, cache),
                       "loss_gain_over_zero_mean_only": gain(losses(rows, "proposed"), losses(rows, "zero_mean_only"), st, cache),
                       "mean_factor": float(np.mean([r["factor"] for r in rows])),
                       "mean_announced_loss": float(np.mean([r["var95"] for r in rows])),
                       "periods": {f"{a}-{b}": worse_months([r for r in rows if a <= int(r["cut"][:4]) <= b], "proposed") for a, b in design["periods"]}}
                   for k, rows in by.items()}
    return {"schema": "fund-monthly-loss-verdict-v1", "design_sha256": report["design_sha256"], "returns_sha256": report["returns_sha256"],
            "verdicts": verdicts(cells, improvement, design), "A": cells, "B": improvement,
            "descriptive": {**descriptive, "pooled_loss_gain_over_zero_mean_only": gain(pooled["proposed"], pooled["zero_mean_only"], st, cache)},
            "production_eligible": False, "limits": design["limits"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "out/fund-monthly-loss.json")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--design", type=Path, default=DESIGN)
    options = parser.parse_args()
    design, report = json.loads(options.design.read_text(encoding="utf-8")), json.loads(options.input.read_text())
    if report["design_sha256"] != digest(options.design) or report["returns_sha256"] != digest(ROOT / design["data"]["path"]):
        raise ValueError("The announced losses do not belong to the registered design and returns")
    result = evaluate(report, design)
    options.output.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("verdicts", "A", "B")}, indent=1))


if __name__ == "__main__":
    main()
