"""Yearly ledger of the registered test of the web's default proposal.

Recomputes every account with one compounded return per fund and year, not with
the daily loop of the scorer, and fails unless both end with the same money.
"""
import argparse
import csv
import io
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import web_proposal_history_score as score
from holdout_ranking_score import require

LEDGER = score.ROOT / "data/historical/web-proposal-history-v1/ledger.csv"
FUNDS = ("SPY", "SHV", "SHY", "IEF", "TLT", "AGG", "LQD", "IGSB", "CASH")
REFERENCES = ("mix", "same_risk", "same_beta")


def years(dates, returns, targets, rate, last):
    """One row per order: money before it, amount traded, cost, money after it and result until the next one."""
    position = {d: i for i, d in enumerate(dates)}
    grow = lambda held, a, b: {k: v*float(np.prod(1 + returns[k][a + 1:b + 1])) for k, v in held.items() if v}
    held, at, rows = {"CASH": 1.0}, position[min(targets)], []
    for d in sorted(targets):
        order = position[d] + 1
        held, at = grow(held, at, order), order
        before = sum(held.values())
        traded = sum(abs(targets[d].get(k, 0)*before - held.get(k, 0)) for k in FUNDS if k != "CASH")
        after = before - rate*traded
        if rows:
            rows[-1]["result"] = before/rows[-1]["after"] - 1
        rows.append({"decision": d, "order": dates[order], "before": before, "traded": traded,
                     "cost": rate*traded, "after": after})
        held = {k: w*after for k, w in targets[d].items()}
    final = sum(grow(held, at, position[last]).values())
    rows[-1]["result"] = final/rows[-1]["after"] - 1
    return rows, final


def build(design, raw, decisions, stored):
    dates, returns = score.read_returns(raw)
    rate = (design["costs"]["spread_bps"]/2 + design["costs"]["slippage_bps"])/1e4
    out = []
    for rule in design["rules"]:
        targets = {d: r[rule]["weights"] for d, r in decisions.items()}
        plans = {"own": targets, **score.references(dates, returns, targets, design)}
        books = {}
        for name in ("own", *REFERENCES):
            books[name], final = years(dates, returns, plans[name], rate, design["period"]["last_day"])
            require(abs(final/stored[rule][name]["final_value_of_one"] - 1) < 1e-9, f"{rule}/{name} does not reconcile")
        for i, row in enumerate(books["own"]):
            out.append({"rule": rule, **{k: row[k] for k in ("decision", "order")},
                        **{k: f"{row[k]:.6f}" for k in ("before", "traded", "cost", "after")},
                        **{k: f"{targets[row['decision']].get(k, 0):g}" for k in FUNDS},
                        **{("result" if k == "own" else k): f"{books[k][i]['result']:.6f}" for k in books}})
    return out


def render(rows):
    text = io.StringIO()
    writer = csv.DictWriter(text, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return text.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="compare with the stored ledger instead of writing it")
    options = parser.parse_args()
    design = json.loads(score.DESIGN.read_text(encoding="utf-8"))
    decisions = json.loads((score.ROOT / design["decisions_file"]).read_text())["rebuilt_funds"]
    text = render(build(design, score.read_sealed(design)["funds"], decisions, json.loads(score.OUTPUT.read_text())["accounts"]))
    if options.verify:
        require(LEDGER.read_text() == text, "The stored ledger is out of date")
    else:
        LEDGER.write_text(text)
    print(f"{text.count(chr(10)) - 1} orders reconciled")


if __name__ == "__main__":
    main()
