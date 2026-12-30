"""The rehearsal of the months after a capture: its market, collections and checks."""
import gzip
import hashlib
import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from scripts import sec_dividend_declarations as sd
from scripts.exchange_calendar import sessions
from scripts.post_capture_rehearsal import (CUT_ONLY, CYCLE, EVENING, cycle_steps, downstream_checks, later_collections,
                                            listed_distributions, monthly_distributions, next_session)

ROOT = Path(__file__).resolve().parents[1]


def market():
    days = sessions(date(2026, 12, 1), date(2026, 12, 24))
    rows = [{"date": d, "close": 100.0 + i, "adj_close": 90.0 + i, "volume": 10} for i, d in enumerate(days)]
    return {"generated_at": "2026-12-25T02:01:16+00:00", "requested_as_of": "2026-12-24", "price_as_of": "2026-12-24",
            "assets": [{"symbol": "SPY", "history": rows, "price": rows[-1]["close"], "price_date": "2026-12-24",
                        "price_observed_at": "2026-12-25T01:57:00+00:00", "change": 0.0}],
            "macro": [{"id": "DGS10", "date": "2026-12-24", "observed_at": "2026-12-25T01:57:00+00:00",
                       "history": [{"date": "2026-12-24", "value": 4.0}]}]}


class Market(unittest.TestCase):
    def test_each_asset_keeps_its_last_sixty_daily_ratios(self):
        rows = [{"date": str(i), "close": 100.0 + i, "adj_close": 50.0 + i} for i in range(CYCLE + 5)]
        broken = [{"date": "a", "close": 0, "adj_close": 10.0}, {"date": "b", "close": 5.0, "adj_close": None}]
        steps = cycle_steps({"assets": [{"symbol": "A", "history": rows}, {"symbol": "B", "history": broken},
                                        {"symbol": "C", "history": []}]})
        self.assertEqual(len(steps["A"]), CYCLE)
        self.assertAlmostEqual(steps["A"][0]["close"], 105.0 / 104.0)
        self.assertAlmostEqual(steps["A"][-1]["adj_close"], 114.0 / 113.0)
        self.assertEqual(steps["B"], [{"close": 1.0, "adj_close": 1.0}])
        self.assertEqual(steps["C"], [{"close": 1.0, "adj_close": 1.0}])

    def test_a_session_adds_one_row_with_its_turn_of_the_cycle(self):
        steps = {"SPY": [{"close": 1.01, "adj_close": 1.02}, {"close": 0.99, "adj_close": 0.98}]}
        collected = datetime(2026, 12, 28, 21, 36, tzinfo=timezone.utc)
        before = market()
        after = next_session(before, "2026-12-28", collected, 3, steps)
        old, new = before["assets"][0]["history"], after["assets"][0]["history"]
        self.assertEqual(len(new), len(old) + 1)
        self.assertEqual(new[-1]["date"], "2026-12-28")
        self.assertAlmostEqual(new[-1]["close"], old[-1]["close"] * 0.99, places=5)
        self.assertAlmostEqual(new[-1]["adj_close"], old[-1]["adj_close"] * 0.98, places=5)
        self.assertEqual(after["assets"][0]["price"], new[-1]["close"])
        self.assertAlmostEqual(after["assets"][0]["change"], -0.01)
        self.assertEqual((after["price_as_of"], after["requested_as_of"]), ("2026-12-28", "2026-12-28"))
        self.assertEqual(len(before["assets"][0]["history"]), len(old))  # the input is not touched


class Collections(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.collected = datetime(2027, 2, 16, 21, 35, tzinfo=timezone.utc)

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, rel, data):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_a_later_collection_leaves_a_new_ishares_history_and_a_receipt_per_collector(self):
        self.put("data/distributions/histories/LQD/a.json",
                 {"symbol": "LQD", "observed_at": "2026-12-20T03:00:00+00:00", "source_sha256": "a", "records": PAID[:2]})
        self.put("data/distributions/histories/LQD/b.json",
                 {"symbol": "LQD", "observed_at": "2026-12-26T03:00:00+00:00", "source_sha256": "b", "records": PAID})
        spy = self.put("data/distributions/histories/SPY/h.json",
                       {"publisher": "State Street Global Advisors", "observed_at": "2026-12-01T00:00:00+00:00"})
        entry = {"history": "data/distributions/histories/SPY/h.json",
                 "sha256": hashlib.sha256(spy.read_bytes()).hexdigest()}
        self.put("data/distributions/receipts/ssga/2026-12-26T024917Z.json",
                 {"observed_at": "2026-12-26T02:49:17+00:00", "funds": {"SPY": entry}})
        self.put("data/distributions/receipts/ssga/2026-12-25T024917Z.json",
                 {"observed_at": "2026-12-25T02:49:17+00:00", "funds": {}})
        written, added = later_collections(self.repo, self.collected, "2027-02-16")
        names = sorted(p.relative_to(self.repo).as_posix() for p in written)
        self.assertEqual(len(names), 2)
        history = json.loads((self.repo / names[0]).read_text(encoding="utf-8"))
        self.assertTrue(names[0].startswith("data/distributions/histories/LQD/"))
        self.assertEqual(Path(names[0]).stem, history["source_sha256"])  # named as distributions.py names it
        self.assertEqual(history["observed_at"], self.collected.isoformat())
        self.assertEqual(history["records"][:len(PAID)], PAID)
        self.assertEqual([(r["ex_date"], r["pay_date"]) for r in history["records"][len(PAID):]],
                         [("2027-01-04", "2027-01-07"), ("2027-02-01", "2027-02-04")])
        self.assertEqual(added["LQD"], history["records"][len(PAID):])
        self.assertEqual(names[1], "data/distributions/receipts/ssga/2027-02-16T213500Z.json")
        receipt = json.loads((self.repo / names[1]).read_text(encoding="utf-8"))
        self.assertEqual((receipt["funds"], receipt["observed_at"]), ({"SPY": entry}, self.collected.isoformat()))
        self.assertEqual(len(list((self.repo / "data/distributions/histories/SPY").glob("*.json"))), 1)

    def test_a_receipt_pointing_at_other_bytes_is_refused(self):
        self.put("data/distributions/histories/SPY/h.json", {"publisher": "x", "observed_at": "2026-12-01T00:00:00+00:00"})
        self.put("data/distributions/receipts/ssga/2026-12-26T024919Z.json",
                 {"observed_at": "2026-12-26T02:49:19+00:00",
                  "funds": {"SPY": {"history": "data/distributions/histories/SPY/h.json", "sha256": "0" * 64}}})
        with self.assertRaises(ValueError):
            later_collections(self.repo, self.collected, "2027-02-16")

    def test_the_sec_collector_keeps_what_it_read_and_reads_a_new_stock_as_without_filings(self):
        # A capture holds C, which the collector read before the cut, and COST, which it never read.
        for folder in ("histories", "receipts"):
            (self.repo / "data/distributions" / folder).mkdir(parents=True)
        self.put("dist/data/market.json", {"assets": [{"symbol": "C", "type": "stock", "cik": 831001},
                                                      {"symbol": "COST", "type": "stock", "cik": 909832},
                                                      {"symbol": "LQD", "type": "etf"}]})
        origin = self.repo / sd.CAPTURES / "2026-12-31.json.gz"
        origin.parent.mkdir(parents=True)
        proposal = {"positions": [{"symbol": s, "weight": w} for s, w in (("C", 0.5), ("COST", 0.25), ("LQD", 0.25))]}
        origin.write_bytes(gzip.compress(json.dumps({"proposal_json": json.dumps(proposal)}).encode()))
        filing = {"accession": "0000831001-26-000001", "filed": "2026-10-13"}
        content = sd.history_content(831001, [filing], [], [])
        digest = sd.sha(sd.canonical(content))
        known = self.put(f"{sd.DECLARATIONS}/C/{digest}.json",
                         {"schema": "issuer-dividend-declarations-v1", "symbol": "C", "observed_at": "2026-12-30T00:07:52+00:00",
                          **content, "content_sha256": digest})
        written, _ = later_collections(self.repo, self.collected, "2027-02-16")
        names = sorted(p.relative_to(self.repo).as_posix() for p in written)
        receipt_path = f"{sd.RECEIPTS}/2027-02-16T213500Z.json"
        self.assertEqual(len(names), 2)
        self.assertEqual(names[1], receipt_path)
        self.assertTrue(names[0].startswith(f"{sd.DECLARATIONS}/COST/"))
        cost = json.loads((self.repo / names[0]).read_text(encoding="utf-8"))
        self.assertEqual((cost["cik"], cost["filings_examined"], cost["declarations"], cost["observed_at"]),
                         (909832, [], [], self.collected.isoformat()))
        self.assertEqual(Path(names[0]).stem, cost["content_sha256"])  # named as the collector names it
        self.assertEqual(len(list((self.repo / sd.DECLARATIONS / "C").glob("*.json"))), 1)  # C is kept, not reread
        receipt = json.loads((self.repo / receipt_path).read_text(encoding="utf-8"))
        self.assertEqual(sorted(receipt["symbols"]), ["C", "COST"])
        self.assertEqual(receipt["symbols"]["C"]["history"], known.relative_to(self.repo).as_posix())
        self.assertEqual((receipt["symbols"]["C"]["filings_examined"], receipt["symbols"]["COST"]["declarations"]), (1, 0))
        self.assertEqual((receipt["observed_at"], receipt["errors"]), (self.collected.isoformat(), {}))


PAID = [{"ex_date": ex, "record_date": ex, "pay_date": pay, "amount_per_share": amount, "currency": "USD",
         "observed_at": "2026-12-18T02:36:20+00:00"}
        for ex, pay, amount in (("2026-09-01", "2026-09-04", 0.44), ("2026-10-01", "2026-10-06", 0.43),
                                ("2026-11-02", "2026-11-05", 0.40), ("2026-12-01", "2026-12-04", 0.4392),
                                ("2026-12-18", "2026-12-23", 0.46))]


class Distributions(unittest.TestCase):
    def test_a_first_session_monthly_payer_keeps_paying_on_the_first_session(self):
        added = monthly_distributions(PAID, date(2027, 3, 16))
        # 1 January 2027 is a holiday; each is paid three sessions later at the last first-session amount.
        self.assertEqual([(r["ex_date"], r["record_date"], r["pay_date"]) for r in added],
                         [("2027-01-04", "2027-01-04", "2027-01-07"), ("2027-02-01", "2027-02-01", "2027-02-04"),
                          ("2027-03-01", "2027-03-01", "2027-03-04")])
        self.assertEqual({r["amount_per_share"] for r in added}, {0.4392})
        self.assertEqual(monthly_distributions(PAID, date(2027, 1, 3)), [])

    def test_other_payers_get_nothing(self):
        quarterly = [dict(PAID[0], ex_date=d, record_date=d) for d in ("2026-03-20", "2026-06-18", "2026-09-18")]
        self.assertEqual(monthly_distributions(quarterly, date(2027, 3, 16)), [])
        gap = [r for r in PAID if r["ex_date"] != "2026-11-02"]
        self.assertEqual(monthly_distributions(gap, date(2027, 3, 16)), [])
        self.assertEqual(monthly_distributions(PAID[:2], date(2027, 3, 16)), [])

    def test_each_record_must_list_the_added_distributions_of_its_window(self):
        events = monthly_distributions(PAID, date(2027, 3, 16))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data/confirmatory/full-engine-v2/cashflow-evidence/2026-12-31/LQD.json"
            path.parent.mkdir(parents=True)
            window = [{"kind": "dividend", **{k: e[k] for k in ("ex_date", "pay_date", "amount_per_share")}}
                      for e in events[:2]]  # observe_after(2026-12-31) is 2027-02-12
            path.write_text(json.dumps({"events": window}), encoding="utf-8")
            self.assertEqual([ok for _, ok, _ in listed_distributions(tmp, "2026-12-31", {"LQD": events, "TLT": events})],
                             [True])
            path.write_text(json.dumps({"events": window[1:]}), encoding="utf-8")
            self.assertEqual([ok for _, ok, _ in listed_distributions(tmp, "2026-12-31", {"LQD": events})], [False])
            path.write_text(json.dumps({"events": window + window[1:]}), encoding="utf-8")
            self.assertEqual([ok for _, ok, _ in listed_distributions(tmp, "2026-12-31", {"LQD": events})], [False])
            # An origin captured before the rehearsal already lists its real distributions.
            path.write_text(json.dumps({"events": window}), encoding="utf-8")
            self.assertEqual([ok for _, ok, _ in listed_distributions(tmp, "2026-12-31", {"LQD": events[1:]})], [True])


class Checks(unittest.TestCase):
    first, written = "2027-01-29", ["2026-12-31", "2027-01-29"]

    def inputs(self):
        accounts = {"accounts": [{"cut": "2026-12-31", "status": "complete", "harm_monitor_eligible": False},
                                 {"cut": "2027-01-29", "status": "complete", "harm_monitor_eligible": True},
                                 {"cut": "2027-02-26", "status": "pending-exchange-calendar-source",
                                  "harm_monitor_eligible": True}]}
        ranking = {"rows": [{"cut": "2026-12-31", "status": "scored", "confirmatory_series_eligible": False},
                            {"cut": "2027-01-29", "status": "scored", "confirmatory_series_eligible": True},
                            {"cut": "2027-02-26", "status": "immature"}]}
        analysis = {"net_economic_value:21": {"complete_months": 1}, "ranking_ic:21": {"scored_months": 1}}
        return accounts, ranking, analysis

    def failing(self, accounts, ranking, analysis):
        return [name for name, ok, _ in downstream_checks(self.first, self.written, accounts, ranking, analysis) if not ok]

    def test_two_record_sets_give_two_accounts_two_scores_and_one_month_each(self):
        self.assertEqual(self.failing(*self.inputs()), [])
        self.assertEqual(len(downstream_checks(self.first, self.written, *self.inputs())), 10)

    def test_each_departure_fails_its_own_check(self):
        accounts, ranking, analysis = self.inputs()
        accounts["accounts"][0]["harm_monitor_eligible"] = True
        self.assertEqual(self.failing(accounts, ranking, analysis),
                         ["the account of 2026-12-31 stays out of the harm monitor"])
        accounts, ranking, analysis = self.inputs()
        accounts["accounts"][1].update(status="blocked-account-reconciliation", blockers=["no close"])
        self.assertEqual(self.failing(accounts, ranking, analysis),
                         ["the account of 2027-01-29 is complete", "the analysis counts every complete eligible account"])
        accounts, ranking, analysis = self.inputs()
        ranking["rows"][1]["status"] = "unscored-fewer-than-10-stocks"
        self.assertEqual(self.failing(accounts, ranking, analysis),
                         ["ranking_ic:21 scores 2027-01-29", "the analysis counts every scored eligible origin"])
        accounts, ranking, analysis = self.inputs()
        ranking["rows"][0]["confirmatory_series_eligible"] = True
        self.assertEqual(self.failing(accounts, ranking, analysis), ["ranking_ic:21 does not count 2026-12-31"])
        accounts, ranking, analysis = self.inputs()
        analysis["ranking_ic:21"]["scored_months"] = 2
        self.assertEqual(self.failing(accounts, ranking, analysis), ["the analysis counts every scored eligible origin"])


class Workflows(unittest.TestCase):
    def test_the_steps_it_skips_and_the_jobs_it_runs_exist(self):
        refresh = (ROOT / ".github/workflows/refresh-data.yml").read_text(encoding="utf-8")
        for command in CUT_ONLY:
            self.assertIn(command, refresh)
        for path, job in EVENING:
            self.assertIn(f"\n  {job}:\n", (ROOT / path).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
