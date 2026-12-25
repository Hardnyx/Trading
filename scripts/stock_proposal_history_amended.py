"""Second portfolio and final verdicts of the test of the web with single stocks.

Amendment 1, written before computing any account: with stocks allowed the page
bought none, so the registered engine's own portfolio, which may buy them, is
scored on the same dates, data, costs and references. Its three claims join the
three registered ones and the six are corrected together.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stock_proposal_history_score as registered
import web_proposal_history_score as web
from holdout_ranking_score import require, sha256

ROOT = registered.ROOT
AMENDMENT = ROOT / "docs/estudio-cartera-acciones-2011-2022-v1-enmienda-1.json"
OUTPUT = ROOT / "docs/auditorias/cartera-acciones-2011-2022-enmienda-1.json"


def combine(first, second, amendment, design):
    """Verdicts of the six claims, corrected together; the added ones carry the name of their rule."""
    contrasts = {**first, **{f"{k.split(':')[0]}:reference": v for k, v in second.items()}}
    family = amendment["final_family"]
    require(sorted(contrasts) == sorted(family["claims"]), "The family is not the registered one")
    claims = {k: {"useful_effect": design["primary_claims"][f"{k.split(':')[0]}:stocks"]["useful_effect"]} for k in contrasts}
    final, worst = web.verdicts([contrasts], {**design, "primary_claims": claims, "families": {"all": family}})
    return final, worst


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decisions", type=Path, help="folder written by stock_reference_history.mjs")
    parser.add_argument("--verify", action="store_true", help="compare with the stored report instead of writing it")
    options = parser.parse_args()
    design, amendment = (json.loads(p.read_text(encoding="utf-8")) for p in (registered.DESIGN, AMENDMENT))
    require(amendment["amends"]["sha256"] == sha256(registered.DESIGN), "The registration changed")
    files, stored, book = web.read_sealed(design), ROOT / amendment["decisions_file"], ROOT / amendment["ledger_file"]
    first = json.loads(registered.OUTPUT.read_text(encoding="utf-8"))
    if options.decisions:
        stored.write_text(json.dumps({"schema": "stock-proposal-history-decisions-v1", "amendment": 1,
                                      "reference": web.read_decisions(options.decisions)}, indent=1, sort_keys=True) + "\n")
    funds_only = json.loads((ROOT / design["decisions_file"]).read_text())["off"]
    decisions = {"on": json.loads(stored.read_text())["reference"], "off": funds_only}
    require(sorted(decisions["on"]) == sorted(funds_only), "A decision is missing")
    second, rows = registered.score(design, decisions, files)
    final, worst = combine(first["primary"], second["primary"], amendment, design)
    second = {k: v for k, v in second.items() if k not in ("verdicts", "least_favourable")}  # only the final ones count
    report = json.dumps({"schema": "stock-proposal-history-verdict-v1", "amendment": 1, "amendment_sha256": sha256(AMENDMENT),
                         "registered_reading_sha256": sha256(registered.OUTPUT), "decisions_sha256": sha256(stored),
                         "final_verdicts": final, "final_least_favourable": worst, **second, "production_eligible": False,
                         "limits": design["limits"]}, indent=1, ensure_ascii=False) + "\n"
    if options.verify:
        require(OUTPUT.read_text(encoding="utf-8") == report and book.read_text() == registered.render(rows), "The stored report is out of date")
    else:
        OUTPUT.write_text(report, encoding="utf-8")
        book.write_text(registered.render(rows))
    print(json.dumps(final, indent=1))


if __name__ == "__main__":
    main()
