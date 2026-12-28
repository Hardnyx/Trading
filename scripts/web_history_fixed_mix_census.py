"""How many yearly proposals of the registered historical tests are fixed fund combinations. Research only.

The engine's final choice adds to the search's candidates portfolios whose weights are written in the code: every
pair of buyable bond funds and the benchmark at 35 % each, alone or with a third at 25 %, the rest in cash
(reconcileSession in dist/assets/js/session-selection.mjs for the page, finalizeCompositionDecision in
dist/assets/js/composer.mjs for the registered engine; scripts/fixed_mix_audit.mjs). This reads the decisions of two
registered tests and checks each file against the SHA-256 its scored record names:

- the page's test from 1966 to 2021 (docs/estudio-propuesta-web-1966-2022-v1.json), in its two readings (the
  registered one and amendment 1, with the page's equity cap), both rules and both fund sets;
- the test with single stocks allowed from 2011 to 2021 (docs/estudio-cartera-acciones-2011-2022-v1.json): the page
  with and without stocks, and the registered engine of its amendment 1.

It classifies every yearly proposal: kept in cash, a fixed trio (two funds at 35 %, a third at 25 % and 5 % cash), a
fixed pair (two at 35 % and 30 % cash) or other. A fund counts as a bond fund when the cut gives it a bond profile.
It reads weights only: no prices, returns or scores. A fixed shape says the proposal is one of the code's
combinations, not that the search could not have found it.

    python scripts/web_history_fixed_mix_census.py [--output PATH] [--verify]
"""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDER = "data/historical/web-proposal-history-v1"
CUTS = f"{FOLDER}/cuts.json"
DESIGN = "docs/estudio-propuesta-web-1966-2022-v1.json"
OUTPUT = ROOT / "docs/auditorias/combinaciones-fijas-1966-2022.json"
READINGS = {
    "registered": (f"{FOLDER}/decisions.json", "docs/auditorias/propuesta-web-1966-2022.json"),
    "page_limit": (f"{FOLDER}/decisions-page-limit.json", "docs/auditorias/propuesta-web-1966-2022-enmienda-1.json"),
}
PARTS = ("rebuilt_funds", "real_funds")
RULES = ("deployed", "risk_only")
STOCK_FOLDER = "data/historical/stock-proposal-history-v1"
STOCK_DESIGN = "docs/estudio-cartera-acciones-2011-2022-v1.json"
# Each proposal of the stock test: its decisions file, the scored record that names the file, and the series in it.
STOCK_READINGS = {
    "page": (f"{STOCK_FOLDER}/decisions.json", "docs/auditorias/cartera-acciones-2011-2022.json", ("on", "off")),
    "engine": (f"{STOCK_FOLDER}/decisions-reference.json", "docs/auditorias/cartera-acciones-2011-2022-enmienda-1.json",
               ("reference",)),
}
# session-selection.mjs referenceMixes: each fund of a pair, and the third fund of a trio.
FIXED_WEIGHTS = {"pair": 0.35, "third": 0.25}
BENCHMARK = "SPY"
SAME = 1e-9


def sha(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def classify(proposal, bonds):
    """hold, trio, pair or other, and the funds the proposal holds besides cash."""
    if proposal["status"] != "proposed":
        return "hold", []
    weights = proposal["weights"]
    held = {k: v for k, v in weights.items() if k != "CASH" and v > SAME}
    cash, funds = weights.get("CASH", 0.0), sorted(held)
    if not all(k in bonds or k == BENCHMARK for k in held):
        return "other", funds
    ranked, pair, third = sorted(held.values(), reverse=True), FIXED_WEIGHTS["pair"], FIXED_WEIGHTS["third"]
    near = lambda a, b: abs(a - b) < SAME
    if len(ranked) == 2 and all(near(v, pair) for v in ranked) and near(cash, 1 - 2 * pair):
        return "pair", funds
    if len(ranked) == 3 and all(near(v, pair) for v in ranked[:2]) and near(ranked[2], third) and near(cash, 1 - 2 * pair - third):
        return "trio", funds
    return "other", funds


def tally(proposals, cuts):
    """The census of one series of yearly proposals, and its rows."""
    rows, counts, funds = [], Counter(), Counter()
    for date in sorted(proposals):
        kind, held = classify(proposals[date], set(cuts[date]["profiles"]))
        counts[kind] += 1
        if kind in ("trio", "pair"):
            funds["+".join(held)] += 1
        rows.append([date, kind, held])
    n = len(rows)
    return {
        "years": n, "invested": n - counts["hold"], "hold": counts["hold"], "trio": counts["trio"], "pair": counts["pair"],
        "fixed": counts["trio"] + counts["pair"], "other": counts["other"],
        "fixed_funds": dict(sorted(funds.items(), key=lambda kv: (-kv[1], kv[0]))),
    }, rows


def reading(decisions_path, record_path):
    named = json.loads((ROOT / record_path).read_text(encoding="utf-8"))["decisions_sha256"]
    return {"decisions": decisions_path, "decisions_sha256": sha(decisions_path), "record": record_path,
            "record_decisions_sha256": named}


def census():
    cuts = json.loads((ROOT / CUTS).read_text(encoding="utf-8"))["cuts"]
    readings, summary, years = {}, {}, {}
    for name, (decisions_path, record_path) in READINGS.items():
        decisions = json.loads((ROOT / decisions_path).read_text(encoding="utf-8"))
        readings[name] = reading(decisions_path, record_path)
        summary[name], years[name] = {}, {}
        for part in PARTS:
            summary[name][part], years[name][part] = {}, {}
            for rule in RULES:
                proposals = {date: rows[rule] for date, rows in decisions[part].items()}
                summary[name][part][rule], years[name][part][rule] = tally(proposals, cuts)
    stocks = {"design": STOCK_DESIGN, "readings": {}, "summary": {}, "years": {}}
    for name, (decisions_path, record_path, series) in STOCK_READINGS.items():
        decisions = json.loads((ROOT / decisions_path).read_text(encoding="utf-8"))
        stocks["readings"][name] = {**reading(decisions_path, record_path), "series": list(series)}
        for label in series:
            stocks["summary"][label], stocks["years"][label] = tally(decisions[label], cuts)
    page = json.loads((ROOT / STOCK_READINGS["page"][0]).read_text(encoding="utf-8"))
    stocks["same_weights_with_and_without_stocks"] = sorted(page["on"]) == sorted(page["off"]) and all(
        page["on"][d]["status"] == page["off"][d]["status"] and page["on"][d]["weights"] == page["off"][d]["weights"]
        for d in page["on"])
    return {
        "schema": "web-history-fixed-mix-census-v1", "research_only": True,
        "question": "In how many years of the registered historical tests is the proposal one of the fund combinations "
                    "whose weights are written in the engine's code?",
        "design": DESIGN, "cuts": CUTS, "cuts_sha256": sha(CUTS), "fixed_weights": FIXED_WEIGHTS, "benchmark": BENCHMARK,
        "readings": readings, "summary": summary, "years": years, "stocks_allowed": stocks,
        "limits": "Reads the weights of the registered decisions only, not prices, returns or scores. A bond fund is one "
                  "with a bond profile at the cut. A fixed shape makes the proposal one of the code's combinations; it "
                  "does not say whether the search alone would have found it, and it says nothing about returns.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--verify", action="store_true", help="recompute and compare with the archived census")
    args = parser.parse_args()
    result = census()
    for name, r in [*result["readings"].items(), *result["stocks_allowed"]["readings"].items()]:
        if r["decisions_sha256"] != r["record_decisions_sha256"]:
            raise SystemExit(f"{name}: {r['decisions']} is not the file its record scored")
    text = json.dumps(result, indent=1, ensure_ascii=False) + "\n"
    if args.verify:
        if args.output.read_text(encoding="utf-8") != text:
            raise SystemExit(f"{args.output} differs from the recomputed census")
        print("census reproduced")
        return
    args.output.write_text(text, encoding="utf-8")
    brief = lambda v: {x: v[x] for x in ("invested", "fixed")}
    print(json.dumps({**{k: {p: {r: brief(v) for r, v in rules.items()} for p, rules in parts.items()}
                         for k, parts in result["summary"].items()},
                      "stocks_allowed": {k: brief(v) for k, v in result["stocks_allowed"]["summary"].items()}}))


if __name__ == "__main__":
    main()
