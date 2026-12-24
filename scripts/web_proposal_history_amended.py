"""Second reading and final verdicts of the test of the web's default proposal.

Amendment 1, written before computing any account: the same 71 dates with the
stock limit of the page. Every claim keeps its least favourable reading over
both, the rule the registration already applies to block lengths and credit
losses: supported or not supported only when both readings say so.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import web_proposal_history_score as score
from holdout_ranking_score import require, sha256

DECISIONS = score.ROOT / "data/historical/web-proposal-history-v1/decisions-page-limit.json"
OUTPUT = score.ROOT / "docs/auditorias/propuesta-web-1966-2022-enmienda-1.json"


def combine(first, second, design):
    """Verdicts over the four readings: two stock limits times two credit losses."""
    readings = [r[k] for r in (first, second) for k in ("primary", "with_the_credit_loss_of_the_engine")]
    result, worst = score.verdicts(readings, design)
    losses = {r["verdicts"]["shown_loss"] for r in (first, second)}
    return {**result, "shown_loss": losses.pop() if len(losses) == 1 else "inconclusive"}, worst


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decisions", type=Path, help="folder written with --stock-limit=page")
    parser.add_argument("--etf-decisions", type=Path, help="same with the prices of the real funds")
    options = parser.parse_args()
    design = json.loads(score.DESIGN.read_text(encoding="utf-8"))
    files, first = score.read_sealed(design), json.loads(score.OUTPUT.read_text(encoding="utf-8"))
    if options.decisions:
        DECISIONS.write_text(json.dumps({"schema": "web-proposal-history-decisions-v1", "amendment": 1,
                                         "rebuilt_funds": score.read_decisions(options.decisions),
                                         "real_funds": score.read_decisions(options.etf_decisions)}, indent=1, sort_keys=True) + "\n")
    saved, cuts = json.loads(DECISIONS.read_text()), json.loads(files["cuts"])["cuts"]
    require(sorted(saved["rebuilt_funds"]) == sorted(cuts), "A decision is missing")
    second = score.score(design, saved["rebuilt_funds"], files["funds"], cuts,
                         {"raw": files["real_funds"], "decisions": saved["real_funds"]})
    final, worst = combine(first, second, design)
    report = {"schema": "web-proposal-history-verdict-v1", "amendment": 1, "design_sha256": sha256(score.DESIGN),
              "decisions_sha256": sha256(DECISIONS), "registered_reading_sha256": sha256(score.OUTPUT),
              "final_verdicts": final, "final_least_favourable": worst, **second,
              "production_eligible": False, "limits": design["limits"]}
    OUTPUT.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(final, indent=1))


if __name__ == "__main__":
    main()
