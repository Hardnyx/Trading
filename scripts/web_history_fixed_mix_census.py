"""How many yearly proposals of the 1966-2022 test of the page are fixed fund combinations. Research only.

The page's final choice (reconcileSession in dist/assets/js/session-selection.mjs) adds to the search's candidates
portfolios whose weights are written in the code: every pair of buyable bond funds and the benchmark at 35 % each,
alone or with a third at 25 %, the rest in cash (scripts/fixed_mix_audit.mjs). This reads the decisions that the
registered test of the page (docs/estudio-propuesta-web-1966-2022-v1.json) made once a year from 1966 to 2021, in
its two readings (the registered one and amendment 1, with the page's equity cap), checks each file against the
SHA-256 its scored record names, and classifies the proposal of every year, rule and fund set: kept in cash, a fixed
trio (two funds at 35 %, a third at 25 % and 5 % cash), a fixed pair (two at 35 % and 30 % cash) or other. A fund
counts as a bond fund when the cut gives it a bond profile. It reads weights only: no prices, returns or scores. A
fixed shape says the proposal is one of the code's combinations, not that the search could not have found it.

    python scripts/web_history_fixed_mix_census.py [--output PATH] [--verify]
"""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDER = "data/historical/web-proposal-history-v1"
DESIGN = "docs/estudio-propuesta-web-1966-2022-v1.json"
OUTPUT = ROOT / "docs/auditorias/combinaciones-fijas-1966-2022.json"
READINGS = {
    "registered": (f"{FOLDER}/decisions.json", "docs/auditorias/propuesta-web-1966-2022.json"),
    "page_limit": (f"{FOLDER}/decisions-page-limit.json", "docs/auditorias/propuesta-web-1966-2022-enmienda-1.json"),
}
PARTS = ("rebuilt_funds", "real_funds")
RULES = ("deployed", "risk_only")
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


def census():
    cuts = json.loads((ROOT / FOLDER / "cuts.json").read_text(encoding="utf-8"))["cuts"]
    readings, summary, years = {}, {}, {}
    for reading, (decisions_path, record_path) in READINGS.items():
        decisions = json.loads((ROOT / decisions_path).read_text(encoding="utf-8"))
        named = json.loads((ROOT / record_path).read_text(encoding="utf-8"))["decisions_sha256"]
        readings[reading] = {"decisions": decisions_path, "decisions_sha256": sha(decisions_path), "record": record_path,
                             "record_decisions_sha256": named}
        summary[reading], years[reading] = {}, {}
        for part in PARTS:
            summary[reading][part], years[reading][part] = {}, {}
            for rule in RULES:
                rows, counts, funds = [], Counter(), Counter()
                for date in sorted(decisions[part]):
                    kind, held = classify(decisions[part][date][rule], set(cuts[date]["profiles"]))
                    counts[kind] += 1
                    if kind in ("trio", "pair"):
                        funds["+".join(held)] += 1
                    rows.append([date, kind, held])
                n = len(rows)
                summary[reading][part][rule] = {
                    "years": n, "invested": n - counts["hold"], "hold": counts["hold"], "trio": counts["trio"],
                    "pair": counts["pair"], "fixed": counts["trio"] + counts["pair"], "other": counts["other"],
                    "fixed_funds": dict(sorted(funds.items(), key=lambda kv: (-kv[1], kv[0]))),
                }
                years[reading][part][rule] = rows
    return {
        "schema": "web-history-fixed-mix-census-v1", "research_only": True,
        "question": "In how many years of the registered 1966-2022 test of the page is the proposal one of the fund "
                    "combinations whose weights are written in the page's code?",
        "design": DESIGN, "fixed_weights": FIXED_WEIGHTS, "benchmark": BENCHMARK, "readings": readings,
        "summary": summary, "years": years,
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
    for reading, r in result["readings"].items():
        if r["decisions_sha256"] != r["record_decisions_sha256"]:
            raise SystemExit(f"{reading}: {r['decisions']} is not the file its record scored")
    text = json.dumps(result, indent=1, ensure_ascii=False) + "\n"
    if args.verify:
        if args.output.read_text(encoding="utf-8") != text:
            raise SystemExit(f"{args.output} differs from the recomputed census")
        print("census reproduced")
        return
    args.output.write_text(text, encoding="utf-8")
    print(json.dumps({k: {p: {r: {x: v[x] for x in ("invested", "fixed")} for r, v in rules.items()} for p, rules in parts.items()}
                      for k, parts in result["summary"].items()}))


if __name__ == "__main__":
    main()
