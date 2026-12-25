import gzip
import json
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import stock_proposal_history_amended as amended
import stock_proposal_history_score as scorer
import web_proposal_history_score as web

DESIGN = json.loads(scorer.DESIGN.read_text(encoding="utf-8"))


def invented(edge, years=11, seed=3):
    """Weekdays with the eight funds and two stocks; `edge` is the daily advantage of both stocks after every decision."""
    rng = np.random.default_rng(seed)
    days = np.arange("2009-01-01", f"{2011 + years}-10-15", dtype="datetime64[D]")
    dates = [str(d) for d in days[np.is_busday(days)]]
    market = rng.normal(.0004, .008, len(dates))
    funds = {k: .1*i*market/9 + rng.normal(.0001, .001, len(dates)) for i, k in enumerate(scorer.FUNDS[1:-1], 1)}
    funds = {"SPY": market, **funds, "BILL": np.full(len(dates), .00005)}
    cuts = [d for d, e in zip(dates, dates[1:]) if d[5:7] == "09" and e[5:7] == "10" and "2011" <= d[:4] <= str(2010 + years)]
    last = [d for d, e in zip(dates, dates[1:]) if d[5:7] == "09" and e[5:7] == "10"][-1]
    stocks = {k: market + rng.normal(edge, .006, len(dates)) for k in ("AAA", "BBB")}
    table = lambda c, keep: gzip.compress("\n".join(
        [",".join(["date", *c])] + [",".join([d, *(f"{100*c[k][i]:.6f}" for k in c)]) for i, d in enumerate(dates) if keep(d)]).encode())
    files = {"funds": gzip.compress("\n".join(
                 [",".join(["date", *funds, "bill_yield", "ten_year_yield"])]
                 + [",".join([d, *(f"{100*funds[k][i]:.6f}" for k in funds), "1", "2"]) for i, d in enumerate(dates)]).encode()),
             "history": table({f"x:{k}": v for k, v in stocks.items()}, lambda d: d <= cuts[-1]),
             "outcomes": table(stocks, lambda d: d > cuts[0]),
             "members": gzip.compress(json.dumps({"cuts": {d: {"stocks": [{"symbol": k, "series": f"x:{k}"} for k in stocks]} for d in cuts}}).encode())}
    said = {"status": "proposed", "forecast": {"mean": .05, "p05": -.1, "p95": .2, "loss_probability": .2}}
    decisions = {"on": {d: {**said, "weights": {"AAA": .25, "BBB": .2, "AGG": .5, "CASH": .05}} for d in cuts},
                 "off": {d: {**said, "weights": {"AGG": .95, "CASH": .05}} for d in cuts}}
    return {**DESIGN, "period": {**DESIGN["period"], "last_day": last}}, decisions, files, (dates, stocks, cuts)


class Score(unittest.TestCase):
    def test_a_planted_advantage_is_found_and_every_account_reconciles(self):
        design, decisions, files, _ = invented(.0025)
        out, rows = scorer.score(design, decisions, files)
        self.assertEqual(set(out["verdicts"].values()), {"supported"})
        self.assertEqual(out["primary"]["growth:stocks"]["months"], 132)
        self.assertGreater(out["descriptive"]["index_instead"]["yearly"], .1)
        self.assertEqual({r["account"] for r in rows}, {"own", *scorer.REFERENCES})
        self.assertEqual(len(rows), 6*11 + 1)

    def test_stocks_without_an_advantage_are_not_supported(self):
        design, decisions, files, _ = invented(-.002)
        verdicts = scorer.score(design, decisions, files)[0]["verdicts"]
        self.assertEqual(set(verdicts.values()), {"not-supported"})

    def test_references_only_see_what_was_known(self):
        design, decisions, files, (dates, stocks, cuts) = invented(0)
        _, funds = web.read_returns(files["funds"])
        history = scorer.read_wide(files["history"], dates)
        members = json.loads(gzip.decompress(files["members"]))["cuts"]
        plans = scorer.plans(dates, funds, history, members, decisions, design)
        later = {k: np.where(np.array(dates) > cuts[0], 9.0, v) for k, v in history.items()}
        again = scorer.plans(dates, funds, later, members, {k: {cuts[0]: v[cuts[0]]} for k, v in decisions.items()}, design)
        for name in ("same_risk", "same_beta", "index_instead"):
            self.assertEqual(again[name][cuts[0]], plans[name][cuts[0]])
            self.assertAlmostEqual(sum(plans[name][cuts[0]].values()), 1)
        self.assertAlmostEqual(plans["index_instead"][cuts[0]]["SPY"], .45)
        self.assertEqual(list(plans["hold"]), [cuts[0]])

    def test_a_held_stock_without_a_return_stops_the_calculation(self):
        design, decisions, files, _ = invented(0)
        lines = gzip.decompress(files["outcomes"]).decode().split("\n")
        cells = lines[900].split(",")
        lines[900] = ",".join([cells[0], "", cells[2]])
        with self.assertRaisesRegex(ValueError, "AAA has no return"):
            scorer.score(design, decisions, {**files, "outcomes": gzip.compress("\n".join(lines).encode())})


class Amendment(unittest.TestCase):
    def test_the_six_claims_are_corrected_together(self):
        text = json.loads(amended.AMENDMENT.read_text(encoding="utf-8"))
        row = lambda p, upper: {"one_sided_p": p, "interval95": [upper - .03, upper]}
        first = {k: row(.5, .02) for k in DESIGN["primary_claims"]}
        second = {"growth:stocks": row(.02, .06), "same_risk:stocks": row(.6, .004), "stocks_added:stocks": row(.005, .05)}
        final, worst = amended.combine(first, second, text, DESIGN)
        self.assertEqual(list(worst), text["final_family"]["claims"])
        self.assertEqual(final["stocks_added:reference"], "supported")       # .005 < .05/6
        self.assertEqual(final["growth:reference"], "inconclusive")          # .02 > .05/5
        self.assertEqual(final["same_risk:reference"], "not-supported")      # upper end below half a point
        self.assertEqual({final[k] for k in first}, {"inconclusive"})
        with self.assertRaises(ValueError):
            amended.combine(first, second, {"final_family": {"claims": ["growth:stocks"], "other_p": []}}, DESIGN)
        self.assertEqual({k: v["useful_effect"] for k, v in text["added_claims"].items()},
                         {k.replace("stocks", "reference") if not k.startswith("stocks_added") else "stocks_added:reference": v["useful_effect"]
                          for k, v in DESIGN["primary_claims"].items()})


class Sealed(unittest.TestCase):
    def test_paths_repeat_the_yearly_returns_sealed_before(self):
        """What a holder earned compounds to the twelve-month return of the earlier study."""
        import csv
        import io
        files = web.read_sealed(DESIGN)
        dates, _ = web.read_returns(files["funds"])
        earned = scorer.read_wide(files["outcomes"], dates)
        members = json.loads(gzip.decompress(files["members"]))["cuts"]
        text = gzip.decompress((ROOT / "data/historical/holdout-horizons-v1/horizons.csv.gz").read_bytes()).decode()
        sealed = {(r["cut"], r["ticker"]): float(r["return_12m"]) for r in csv.DictReader(io.StringIO(text)) if r["return_12m"]}
        cuts, compared = sorted(members), 0
        for d, following in zip(cuts, cuts[1:]):
            days = slice(dates.index(d) + 2, dates.index(following) + 2)
            for s in members[d]["stocks"]:
                if (d, s["symbol"]) in sealed:
                    self.assertAlmostEqual(float(np.prod(1 + earned[s["symbol"]][days]) - 1), sealed[d, s["symbol"]], delta=.001)
                    compared += 1
        self.assertGreater(compared, 1800)

    def test_both_reports_and_their_ledgers_are_reproduced(self):
        nine = lambda text: json.loads(text, parse_float=lambda v: round(float(v), 9))
        files, text = web.read_sealed(DESIGN), json.loads(amended.AMENDMENT.read_text(encoding="utf-8"))
        page = json.loads((ROOT / DESIGN["decisions_file"]).read_text(encoding="utf-8"))
        engine = json.loads((ROOT / text["decisions_file"]).read_text(encoding="utf-8"))["reference"]
        first = None
        for decisions, output, book in (({k: page[k] for k in ("on", "off")}, scorer.OUTPUT, DESIGN["ledger_file"]),
                                        ({"on": engine, "off": page["off"]}, amended.OUTPUT, text["ledger_file"])):
            out, rows = scorer.score(DESIGN, decisions, files)
            stored, kept = nine(output.read_text(encoding="utf-8")), [k for k in out if first is None or k not in ("verdicts", "least_favourable")]
            self.assertEqual({k: stored[k] for k in kept}, {k: nine(json.dumps(out[k])) for k in kept})
            self.assertEqual((ROOT / book).read_text(encoding="utf-8"), scorer.render(rows))
            first = first or out["primary"]
        final, _ = amended.combine(first, out["primary"], text, DESIGN)
        self.assertEqual(stored["final_verdicts"], final)


if __name__ == "__main__":
    unittest.main()
