"""Accounts and verdicts of the registered test of the web's proposal with single stocks.

Same accounts, costs and bootstrap as the test of the default proposal. The
new account buys what the page proposes when single stocks are allowed. It is
compared with a simple mix, with that mix at its own risk and with what the
page proposes from the same data when it buys only funds.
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
import web_proposal_history_score as web
from holdout_ranking_score import require, sha256

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "docs/estudio-cartera-acciones-2011-2022-v1.json"
OUTPUT = ROOT / "docs/auditorias/cartera-acciones-2011-2022.json"
FUNDS = ("SPY", "SHV", "SHY", "IEF", "TLT", "AGG", "LQD", "IGSB", "CASH")
REFERENCES = ("funds_only", "mix", "same_risk", "same_beta", "index_instead", "hold")


def read_wide(raw, dates):
    """Daily returns of every column on the given dates; a date without a row has none."""
    head, *rows = csv.reader(io.StringIO(gzip.decompress(raw).decode()))
    at = {r[0]: np.array([float(c or "nan")/100 for c in r[1:]]) for r in rows}
    blank = np.full(len(head) - 1, np.nan)
    table = np.array([at.get(d, blank) for d in dates])
    return {name: table[:, i] for i, name in enumerate(head[1:])}


def plans(dates, funds, history, members, decisions, design):
    """Targets of the account and of every reference, with only what was known at each decision."""
    mix = design["references"]["mix"]
    out = {name: {} for name in ("own", *REFERENCES[:-1])}
    for d in sorted(decisions["on"]):
        own = decisions["on"][d]["weights"]
        series = {s["symbol"]: history[s["series"]] for s in members[d]["stocks"]}
        past = {**funds, **{k: series[k] for k in own if k not in FUNDS}}
        mine, stock, simple = web.trailing(dates, past, d, own, {"SPY": 1}, mix)
        beta = float(np.clip(np.cov(mine, stock)[0, 1]/stock.var(ddof=1), 0, 1))
        share = float(np.clip(mine.std(ddof=1)/simple.std(ddof=1), 0, 1))
        single = sum(v for k, v in own.items() if k not in FUNDS)
        out["own"][d], out["funds_only"][d], out["mix"][d] = own, decisions["off"][d]["weights"], mix
        out["same_beta"][d] = {"SPY": beta, "CASH": 1 - beta}
        out["same_risk"][d] = {k: share*v for k, v in mix.items() if k != "CASH"}
        out["same_risk"][d]["CASH"] = 1 - sum(out["same_risk"][d].values())
        out["index_instead"][d] = {k: v for k, v in own.items() if k in FUNDS}
        out["index_instead"][d]["SPY"] = out["index_instead"][d].get("SPY", 0) + single
    first = min(out["own"])
    return {**out, "hold": {first: out["own"][first]}}


def accounts(dates, returns, targets, rate, last):
    """One account per plan, on the columns it needs and with a return every day it holds something."""
    out, position = {}, {d: i for i, d in enumerate(dates)}
    for name, plan in targets.items():
        ends = sorted(plan)[1:] + [None]
        for (d, w), end in zip(sorted(plan.items()), ends):
            days = slice(position[d] + 2, (position[end] + 1 if end else position[last]) + 1)
            for k in w:
                require(np.isfinite(returns[k][days]).all(), f"{k} has no return after {d}")
        used = {k: returns[k] for k in sorted({"CASH", *(k for w in plan.values() for k in w)})}  # same order, same rounding in every run
        out[name] = web.account(dates, used, plan, rate, last)
    return out


def carried(returns, first, index):
    """The first proposal is never traded again: a stock that has left the data earns the index from then on."""
    return {k: (v if k in FUNDS else np.where(np.isfinite(v), v, index)) for k, v in returns.items()}


def contrasts(books, design):
    return {k: web.contrast(books["own"], books[c["reference"]], design["statistics"])
            for k, c in design["primary_claims"].items()}


def by_decision(books, dates, returns, decisions):
    """Result of every year and what each single stock added to it."""
    own, rows = books["own"], {}
    base, ends = dates.index(own["dates"][0]), own["orders"][1:] + [None]
    for n, (d, start, end) in enumerate(zip(sorted(decisions["on"]), own["orders"], ends)):
        result = lambda a: (a["before"][end] if end else a["value"][-1])/a["value"][start - base] - 1
        stop = (end if end else dates.index(own["dates"][-1])) + 1
        grown = lambda k: float(np.prod(1 + returns[k][start + 1:stop]) - 1)
        stocks = {k: [w, round(grown(k), 4)] for k, w in decisions["on"][d]["weights"].items() if k not in FUNDS}
        rows[d] = {"status": decisions["on"][d]["status"], "own": round(float(result(own)), 5),
                   **{k: round(float(result(books[k])), 5) for k in ("funds_only", "mix", "same_risk")},
                   "index": round(grown("SPY"), 5), "stocks": stocks}
    return rows


def ledger(dates, returns, targets, rate, last, books):
    """Every order with the money before and after it, recomputed by year and not by day."""
    position, rows = {d: i for i, d in enumerate(dates)}, []
    for name, plan in targets.items():
        grow = lambda held, a, b: {k: v*float(np.prod(1 + returns[k][a + 1:b + 1])) for k, v in held.items() if v}
        held, at = {"CASH": 1.0}, position[min(plan)]
        for d in sorted(plan):
            order = position[d] + 1
            held, at = grow(held, at, order), order
            before = sum(held.values())
            traded = sum(abs(plan[d].get(k, 0)*before - held.get(k, 0)) for k in sorted({*plan[d], *held}) if k != "CASH")
            after = before - rate*traded
            held = {k: w*after for k, w in plan[d].items()}
            rows.append({"account": name, "decision": d, "order": dates[order], "before": f"{before:.6f}",
                         "traded": f"{traded:.6f}", "cost": f"{rate*traded:.6f}", "after": f"{after:.6f}"})
        final = sum(grow(held, at, position[last]).values())
        require(abs(final/books[name]["value"][-1] - 1) < 1e-9, f"{name} does not reconcile")
    return rows


def score(design, decisions, files):
    st, last = design["statistics"], design["period"]["last_day"]
    rate = lambda k: k*(design["costs"]["spread_bps"]/2 + design["costs"]["slippage_bps"])/1e4
    dates, funds = web.read_returns(files["funds"])
    history, earned = read_wide(files["history"], dates), read_wide(files["outcomes"], dates)
    members = json.loads(gzip.decompress(files["members"]))["cuts"]
    targets = plans(dates, funds, history, members, decisions, design)
    returns, hold = {**earned, **funds}, {"hold": targets.pop("hold")}
    kept = carried(returns, min(targets["own"]), funds["SPY"])
    run = lambda k: {**accounts(dates, returns, targets, rate(k), last), **accounts(dates, kept, hold, rate(k), last)}
    books, dear = run(1), run(design["costs"]["stress_multiple"])
    primary = contrasts(books, design)
    verdicts, worst = web.verdicts([primary], design)
    _, figures = web.shown_figures(books["own"], dates, decisions["on"], design)
    third = lambda name: [round(float(web.MONTHS*x.mean()), 5) for x in
                          np.array_split(web.monthly(books["own"]) - web.monthly(books[name]), 3)]
    average = lambda plan: {k: round(float(np.mean([w.get(k, 0) for w in plan.values()])), 4)
                            for k in (*FUNDS,) if any(w.get(k) for w in plan.values())}
    single = [{k: v for k, v in decisions["on"][d]["weights"].items() if k not in FUNDS} for d in sorted(decisions["on"])]
    rows = ledger(dates, returns, targets, rate(1), last, books) + ledger(dates, kept, hold, rate(1), last, books)
    return {"verdicts": verdicts, "primary": primary, "least_favourable": worst,
            "triple_costs": {k: v["yearly"] for k, v in contrasts(dear, design).items()},
            "by_thirds": {k: third(c["reference"]) for k, c in design["primary_claims"].items()},
            "descriptive": {k: web.contrast(books["own"], books[k], st) for k in ("index_instead", "same_beta", "hold")},
            "accounts": {k: web.describe(a) for k, a in books.items()},
            "weights": {"own": {**average(targets["own"]), "single_stocks": round(float(np.mean([sum(s.values()) for s in single])), 4)},
                        "funds_only": average(targets["funds_only"]), "same_risk": average(targets["same_risk"])},
            "stocks_per_decision": {d: len(s) for d, s in zip(sorted(decisions["on"]), single)},
            "without_proposal": {k: [d for d, r in sorted(v.items()) if r["status"] != "proposed"] for k, v in decisions.items()},
            "shown_figures": figures, "by_decision": by_decision(books, dates, returns, decisions)}, rows


def read_decisions(folder):
    out = {"on": {}, "off": {}}
    for p in sorted(Path(folder).glob("*.json")):
        r = json.loads(p.read_text())
        out[r["stocks"]][r["date"]] = {k: v for k, v in r.items() if k not in ("date", "stocks")}
    return out


def render(rows):
    text = io.StringIO()
    writer = csv.DictWriter(text, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return text.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decisions", type=Path, help="folder written by stock_proposal_history.mjs")
    parser.add_argument("--verify", action="store_true", help="compare with the stored report instead of writing it")
    options = parser.parse_args()
    design = json.loads(DESIGN.read_text(encoding="utf-8"))
    files, stored, book = web.read_sealed(design), ROOT / design["decisions_file"], ROOT / design["ledger_file"]
    if options.decisions:
        stored.write_text(json.dumps({"schema": "stock-proposal-history-decisions-v1", **read_decisions(options.decisions)},
                                     indent=1, sort_keys=True) + "\n")
    saved = json.loads(stored.read_text())
    decisions = {k: saved[k] for k in ("on", "off")}
    expected = sorted(json.loads(gzip.decompress(files["members"]))["cuts"])
    require(all(sorted(v) == expected for v in decisions.values()), "A decision is missing")
    out, rows = score(design, decisions, files)
    report = json.dumps({"schema": "stock-proposal-history-verdict-v1", "design_sha256": sha256(DESIGN),
                         "decisions_sha256": sha256(stored), **out, "production_eligible": False,
                         "limits": design["limits"]}, indent=1, ensure_ascii=False) + "\n"
    if options.verify:
        require(OUTPUT.read_text(encoding="utf-8") == report and book.read_text() == render(rows), "The stored report is out of date")
    else:
        OUTPUT.write_text(report, encoding="utf-8")
        book.write_text(render(rows))
    print(json.dumps(out["verdicts"], indent=1))


if __name__ == "__main__":
    main()
