import csv
import gzip
import hashlib
import io
import json
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import web_proposal_history_amended as amended
import web_proposal_history_inputs as inputs
import web_proposal_history_ledger as ledger
import web_proposal_history_score as scorer

DESIGN = json.loads(scorer.DESIGN.read_text(encoding="utf-8"))


def invented(years=5, seed=1):
    """Weekdays from December 1999, with stocks more volatile than bonds."""
    rng, days = np.random.default_rng(seed), np.arange("1999-01-04", f"{2000 + years}-01-01", dtype="datetime64[D]")
    dates = [str(d) for d in days[np.is_busday(days)]]
    market = rng.normal(.0004, .01, len(dates))
    returns = {"SPY": market, "CASH": np.full(len(dates), .0001)}
    for i, k in enumerate(("SHV", "SHY", "IEF", "TLT", "AGG", "LQD", "IGSB"), 1):
        returns[k] = rng.normal(.0002, .0005*i, len(dates)) + .05*market
    ends = [d for d, e in zip(dates, dates[1:]) if d[:4] != e[:4]] + [dates[-1]]
    return dates, returns, ends


class Accounts(unittest.TestCase):
    def test_trades_at_the_next_close_and_pays_for_what_it_trades(self):
        dates = ["2000-01-31", "2000-02-01", "2000-02-02", "2000-02-03", "2000-02-04"]
        returns = {"SPY": np.array([.5, .5, .1, .2, 0]), "AGG": np.array([0, 0, 0, .1, 0]), "CASH": np.array([0, .01, .01, 0, 0])}
        a = scorer.account(dates, returns, {dates[0]: {"SPY": .5, "CASH": .5}, dates[2]: {"AGG": 1}}, .01, dates[-1])
        bought = 1.01*(1 - .01*.5)                       # cash earns the first day, half is bought at that close
        grown = bought*(.5*1.1 + .5*1.01)
        stock, cash = bought*.5*1.1*1.2, bought*.5*1.01
        sold = (stock + cash) - .01*(stock + (stock + cash))
        np.testing.assert_allclose(a["value"], [1, bought, grown, sold, sold])
        self.assertAlmostEqual(a["traded"][0], .5)
        self.assertEqual(a["orders"], [1, 3])

    def test_months_after_the_first_decision(self):
        dates, returns, ends = invented(3)
        a = scorer.account(dates, returns, {ends[0]: {"SPY": 1}}, 0, ends[-1])
        x, i = scorer.monthly(a), dates.index(ends[0])
        self.assertEqual(len(x), 36)
        self.assertAlmostEqual(float(np.exp(x.sum())), float((1 + returns["CASH"][i + 1])*np.prod(1 + returns["SPY"][i + 2:])))

    def test_references_match_risk_and_beta_without_seeing_the_future(self):
        dates, returns, ends = invented(3)
        targets = {d: {"SPY": .3, "TLT": .2, "CASH": .5} for d in ends[:-1]}
        plans = scorer.references(dates, returns, targets, DESIGN)
        for d in targets:
            own, same, mix = scorer.trailing(dates, returns, d, targets[d], plans["same_risk"][d], DESIGN["references"]["mix"])
            self.assertAlmostEqual(own.std(ddof=1), same.std(ddof=1), places=6)
            self.assertAlmostEqual(sum(plans["same_risk"][d].values()), 1)
            self.assertAlmostEqual(plans["same_beta"][d]["SPY"], .3 + .2*.05, places=1)
        last = dates.index(max(targets)) + 1
        later = {k: np.r_[v[:last], v[last:]*7 + .01] for k, v in returns.items()}
        self.assertEqual(scorer.references(dates, later, targets, DESIGN), plans)
        self.assertEqual(plans["hold"], {ends[0]: targets[ends[0]]})


class Ledger(unittest.TestCase):
    def test_a_book_by_years_ends_with_the_money_of_the_daily_account(self):
        dates, returns, ends = invented(4)
        targets = {d: {"SPY": .2 + .1*i, "AGG": .5, "CASH": .3 - .1*i} for i, d in enumerate(ends[:-1])}
        rows, final = ledger.years(dates, returns, targets, .00045, ends[-1])
        daily = scorer.account(dates, returns, targets, .00045, ends[-1])
        self.assertAlmostEqual(final, float(daily["value"][-1]), places=12)
        np.testing.assert_allclose([r["traded"]/r["before"] for r in rows], daily["traded"])
        np.testing.assert_allclose([r["after"]*(1 + r["result"]) for r in rows[:-1]], [r["before"] for r in rows[1:]])

    def test_the_stored_book_reconciles(self):
        decisions = json.loads((ROOT / DESIGN["decisions_file"]).read_text())["rebuilt_funds"]
        stored = json.loads(scorer.OUTPUT.read_text(encoding="utf-8"))["accounts"]
        rows = ledger.build(DESIGN, scorer.read_sealed(DESIGN)["funds"], decisions, stored)
        self.assertEqual(ledger.LEDGER.read_text(), ledger.render(rows))


class Rules(unittest.TestCase):
    def test_verdicts_take_the_least_favourable_reading(self):
        good = {k: {"one_sided_p": .001, "interval95": [.01, .03]} for k in DESIGN["primary_claims"]}
        self.assertEqual(set(scorer.verdicts([good, good], DESIGN)[0].values()), {"supported"})
        bad = {k: {"one_sided_p": .9, "interval95": [-.04, .001]} for k in good}
        self.assertEqual(set(scorer.verdicts([bad, bad], DESIGN)[0].values()), {"not-supported"})
        wide = {k: {"one_sided_p": .3, "interval95": [-.02, .04]} for k in good}
        self.assertEqual(set(scorer.verdicts([good, wide], DESIGN)[0].values()), {"inconclusive"})
        self.assertEqual(set(scorer.verdicts([bad, wide], DESIGN)[0].values()), {"inconclusive"})

    def test_an_advantage_must_survive_the_other_tests(self):
        weak = {k: {"one_sided_p": .02, "interval95": [.001, .03]} for k in DESIGN["primary_claims"]}
        self.assertEqual(set(scorer.verdicts([weak], DESIGN)[0].values()), {"inconclusive"})

    def test_after_the_amendment_a_claim_needs_both_readings(self):
        def reading(p, low, high, loss):
            cell = {c: {"one_sided_p": p, "interval95": [low, high]} for c in DESIGN["primary_claims"]}
            return {"primary": cell, "with_the_credit_loss_of_the_engine": cell, "verdicts": {"shown_loss": loss}}
        good, bad, wide = (reading(.001, .01, .03, "supported"), reading(.9, -.04, .001, "not-supported"),
                           reading(.3, -.02, .04, "inconclusive"))
        for pair, expected in (((good, good), "supported"), ((bad, bad), "not-supported"), ((good, wide), "inconclusive"),
                               ((good, bad), "inconclusive"), ((bad, wide), "inconclusive")):
            self.assertEqual(set(amended.combine(*pair, DESIGN)[0].values()), {expected})

    def test_the_whole_score_runs_on_invented_data(self):
        dates, returns, ends = invented(12)
        text = io.StringIO()
        writer = csv.writer(text)
        names = ["SPY", "SHV", "SHY", "IEF", "TLT", "AGG", "LQD", "IGSB"]
        writer.writerow(["date", *names, "BILL", "bill_yield", "ten_year_yield"])
        for i, d in enumerate(dates):
            writer.writerow([d, *(100*returns[k][i] for k in names), 100*returns["CASH"][i], 5, 6])
        raw = gzip.compress(text.getvalue().encode())
        forecast = {"mean": .05, "p05": -.02, "p95": .12, "loss_probability": .2}
        decisions = {d: {"deployed": {"status": "proposed", "weights": {"AGG": .6, "LQD": .35, "CASH": .05}, "forecast": forecast},
                         "risk_only": {"status": "proposed", "weights": {"SPY": .5, "AGG": .45, "CASH": .05}, "forecast": forecast}}
                     for d in ends[:-1]}
        decisions[ends[3]]["deployed"] = {"status": "hold", "weights": {"CASH": 1}, "forecast": None}
        cuts = {d: {"profiles": {k: {"duration": 4} for k in names[1:]}} for d in decisions}
        design = {**DESIGN, "period": {"last_day": ends[-1], "months": 144}}
        out = scorer.score(design, decisions, raw, cuts, {"raw": raw, "decisions": {d: decisions[d] for d in ends[5:-1]}})
        self.assertEqual(set(out["verdicts"]), set(DESIGN["primary_claims"]) | {"shown_loss"})
        self.assertEqual(out["primary"]["growth:deployed"]["months"], 144)
        self.assertEqual(out["shown_figures"]["deployed"]["origins"], 11)
        self.assertEqual(out["without_proposal"], {"deployed": [ends[3]], "risk_only": []})
        self.assertAlmostEqual(out["real_funds"]["yearly"]["growth:deployed"], out["real_funds"]["yearly_rebuilt"]["growth:deployed"])
        self.assertGreater(out["with_the_credit_loss_of_the_engine"]["growth:deployed"]["yearly"], out["primary"]["growth:deployed"]["yearly"])
        self.assertLess(out["triple_costs"]["same_beta:deployed"], out["primary"]["same_beta:deployed"]["yearly"] + 1e-4)


class Funds(unittest.TestCase):
    def test_a_par_bond_earns_its_yield_when_nothing_moves(self):
        self.assertAlmostEqual(inputs.par_price(.05, .05, 7), 1)
        self.assertAlmostEqual((inputs.par_price(.0499, .05, 7) - inputs.par_price(.0501, .05, 7))/.0002, inputs.par_duration(.05, 7), places=3)
        flat = {k: np.full(300, .05) for k in ("bill", "y1", "y2", "y5", "y10", "y20", "y30", "corporate")}
        out = inputs.fund_returns(flat)
        for name, (_, _, fee, loss) in inputs.BONDS.items():
            self.assertAlmostEqual(out[name][1:].sum()/100*252/299, .05 - fee - loss, places=9)

    def test_a_change_of_source_is_not_a_price_move(self):
        c = {k: np.full(10, .05) for k in ("bill", "y1", "y2", "y5", "y10", "y20", "y30", "corporate")}
        c["y20"] = np.r_[np.full(5, .05), np.full(5, np.nan)]
        c["y30"] = np.r_[np.full(3, np.nan), np.full(7, .08)]
        self.assertLess(np.nanmax(np.abs(inputs.fund_returns(c)["TLT"])), .1)

    def test_a_monthly_average_is_known_at_the_end_of_its_month(self):
        dates = [str(d) for d in np.arange("1970-01-01", "1970-04-01", dtype="datetime64[D]")]
        yields = inputs.ramp("TB3MS", dates)
        monthly = inputs.values("TB3MS")
        self.assertAlmostEqual(yields[dates.index("1970-02-28")], monthly["1970-02-01"])
        self.assertAlmostEqual(yields[dates.index("1970-03-01")] - monthly["1970-02-01"],
                               (monthly["1970-03-01"] - monthly["1970-02-01"])/len([d for d in dates if d[:7] == "1970-03" ][:26]), places=6)


class Registration(unittest.TestCase):
    def test_registered_files(self):
        for item in DESIGN["sealed_files"].values():
            self.assertEqual(hashlib.sha256((ROOT / item["path"]).read_bytes()).hexdigest(), item["sha256"])
        cuts = json.loads((ROOT / DESIGN["sealed_files"]["cuts"]["path"]).read_text())["cuts"]
        self.assertEqual((len(cuts), min(cuts)), (DESIGN["period"]["decisions"], DESIGN["period"]["first_decision"]))
        other = json.loads((ROOT / "docs/auditorias/horizontes-acciones-2011-2022.json").read_text())["primary"]
        self.assertEqual(DESIGN["families"]["protocol_v1"]["other_p"], [round(v["one_sided_p"], 5) for v in other.values()])

    def test_stored_verdicts_follow_the_rules(self):
        out = json.loads(scorer.OUTPUT.read_text(encoding="utf-8"))
        self.assertEqual(out["design_sha256"], scorer.sha256(scorer.DESIGN))
        self.assertEqual(out["decisions_sha256"], scorer.sha256(ROOT / DESIGN["decisions_file"]))
        result, _ = scorer.verdicts([out["primary"], out["with_the_credit_loss_of_the_engine"]], DESIGN)
        self.assertEqual({k: v for k, v in out["verdicts"].items() if k != "shown_loss"}, result)

    def test_stored_final_verdicts_join_both_readings(self):
        first, second = (json.loads(p.read_text(encoding="utf-8")) for p in (scorer.OUTPUT, amended.OUTPUT))
        self.assertEqual(second["design_sha256"], scorer.sha256(scorer.DESIGN))
        self.assertEqual(second["decisions_sha256"], scorer.sha256(amended.DECISIONS))
        self.assertEqual(second["registered_reading_sha256"], scorer.sha256(scorer.OUTPUT))
        final, worst = amended.combine(first, second, DESIGN)
        self.assertEqual((second["final_verdicts"], second["final_least_favourable"]), (final, worst))


if __name__ == "__main__":
    unittest.main()
