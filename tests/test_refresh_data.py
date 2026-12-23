"""Refresh collection: which daily bar is still an unfinished session."""
import unittest


class FinishedCloseTests(unittest.TestCase):
    """The day's bar counts once the New York close settles, whatever period Yahoo reports."""

    @staticmethod
    def ts(text):
        import datetime as _dt
        return _dt.datetime.fromisoformat(text).timestamp()

    def test_a_rolled_provider_period_does_not_drop_the_finished_close(self):
        from scripts import refresh_data as rd
        evening = self.ts("2026-12-23T01:54:00+00:00")          # 20:54 New York on 22-dic
        next_session_end = self.ts("2026-12-23T21:00:00+00:00")  # Yahoo already on 23-dic
        self.assertFalse(rd.bar_still_open("2026-12-22", evening, next_session_end))

    def test_the_session_bar_is_open_until_the_close_settles(self):
        from scripts import refresh_data as rd
        end = self.ts("2026-12-22T21:00:00+00:00")
        self.assertTrue(rd.bar_still_open("2026-12-22", self.ts("2026-12-22T20:00:00+00:00"), end))
        self.assertTrue(rd.bar_still_open("2026-12-22", self.ts("2026-12-22T21:10:00+00:00"), end))
        self.assertFalse(rd.bar_still_open("2026-12-22", self.ts("2026-12-22T21:20:00+00:00"), end))
        self.assertFalse(rd.bar_still_open("2026-12-21", self.ts("2026-12-22T20:00:00+00:00"), end))

    def test_a_half_day_closes_at_the_provider_end(self):
        from scripts import refresh_data as rd
        half = self.ts("2026-12-24T18:00:00+00:00")  # 13:00 New York
        self.assertFalse(rd.bar_still_open("2026-12-24", self.ts("2026-12-24T18:20:00+00:00"), half))
        self.assertTrue(rd.bar_still_open("2026-12-24", self.ts("2026-12-24T17:30:00+00:00"), half))


class BlankedDailyBarTests(unittest.TestCase):
    """Yahoo blanks a finished day's bar for hours; the same response keeps its official close."""

    ROWS = [{"date": "2026-12-18", "close": 100.0, "adj_close": 99.0, "volume": 5},
            {"date": "2026-12-21", "close": 102.0, "adj_close": 102.0, "volume": 6}]

    @staticmethod
    def ts(text):
        import datetime as _dt
        return _dt.datetime.fromisoformat(text).timestamp()

    def fill(self, quote, now, price=103.5, cutoff="2026-12-22", rows=None):
        from scripts import refresh_data as rd
        meta = {"regularMarketTime": self.ts(quote), "regularMarketPrice": price, "regularMarketVolume": 7}
        return rd.finished_close(meta, [dict(r) for r in (rows or self.ROWS)], cutoff, self.ts(now), 0)

    def test_the_official_close_fills_the_finished_session(self):
        for now in ("2026-12-23T01:54:00+00:00", "2026-12-23T11:00:00+00:00"):  # evening, and before the next open
            row = self.fill("2026-12-22T21:00:01+00:00", now)
            self.assertEqual(row, {"date": "2026-12-22", "close": 103.5, "adj_close": 103.5, "volume": 7})

    def test_nothing_is_filled_without_a_finished_later_session(self):
        cases = {
            "session still open": ("2026-12-22T19:30:00+00:00", "2026-12-22T19:30:05+00:00"),
            "quote taken before the close": ("2026-12-22T19:30:00+00:00", "2026-12-23T01:54:00+00:00"),
            "close not settled": ("2026-12-22T21:00:01+00:00", "2026-12-22T21:05:00+00:00"),
            "holiday or weekend keeps the last bar": ("2026-12-21T21:00:01+00:00", "2026-12-22T11:00:00+00:00"),
        }
        for name, (quote, now) in cases.items():
            with self.subTest(name):
                self.assertIsNone(self.fill(quote, now))
        self.assertIsNone(self.fill("2026-12-22T21:00:01+00:00", "2026-12-23T01:54:00+00:00", cutoff="2026-12-21"))
        self.assertIsNone(self.fill("2026-12-22T21:00:01+00:00", "2026-12-23T01:54:00+00:00", price=None))

    def test_a_half_day_closes_at_one(self):
        rows = [{"date": "2026-12-23", "close": 100.0, "adj_close": 100.0, "volume": 5}]
        row = self.fill("2026-12-24T18:00:00+00:00", "2026-12-25T01:00:00+00:00", cutoff="2026-12-24", rows=rows)
        self.assertEqual(row["date"], "2026-12-24")
        self.assertIsNone(self.fill("2026-12-22T18:00:00+00:00", "2026-12-23T01:54:00+00:00"))

    def test_a_distribution_going_ex_on_the_filled_day_is_discounted_once(self):
        from scripts import refresh_data as rd
        dividends = [{"date": self.ts("2026-12-22T14:30:00+00:00"), "amount": 1.02}]
        rows = [dict(r) for r in self.ROWS]
        rd.apply_pending_dividend(rows, dividends, "2026-12-22")
        self.assertAlmostEqual(rows[1]["adj_close"], 102 - 1.02, places=6)
        self.assertAlmostEqual(rows[0]["adj_close"], 99 * .99, places=6)
        again = [dict(r) for r in rows]
        rd.apply_pending_dividend(again, dividends, "2026-12-22")  # already discounted by the provider
        self.assertEqual(again, rows)

    def test_the_collection_reaches_the_blanked_session(self):
        import datetime as _dt
        import json
        from unittest import mock
        from scripts import refresh_data as rd
        days = [_dt.date(2026, 9, 1) + _dt.timedelta(days=i) for i in range(113)]
        days = [d for d in days if d.weekday() < 5]
        stamps = [self.ts(f"{d}T14:30:00+00:00") for d in days]
        closes = [100.0 + i for i in range(len(days))]
        self.assertEqual(days[-1].isoformat(), "2026-12-22")
        closes[-1] = None
        body = {"chart": {"result": [{
            "timestamp": stamps, "meta": {"currency": "USD", "regularMarketTime": self.ts("2026-12-22T21:00:01+00:00"),
                                          "regularMarketPrice": 250.0, "regularMarketVolume": 9},
            "indicators": {"quote": [{"close": closes, "volume": [1] * len(days)}], "adjclose": [{"adjclose": closes}]}}]}}

        class Evening(_dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 12, 23, 1, 54, tzinfo=_dt.timezone.utc)
        with mock.patch.object(rd, "download", return_value=json.dumps(body).encode()), \
                mock.patch.object(rd.dt, "datetime", Evening):
            out = rd.prices("AAA", "2026-12-22")
        self.assertEqual((out["price_date"], out["price"], out["price_source"]),
                         ("2026-12-22", 250.0, "regular-session-quote"))
        self.assertAlmostEqual(out["change"], 250 / closes[-2] - 1)


class BlankPreviousSessionTests(unittest.TestCase):
    """A session left blank before a later one is recovered, never skipped."""

    def collect(self, now, blank, dividends=(), published=None, previous=None, quote=None, day=None, cutoff="2026-12-23"):
        """`prices` on a series that ends on 23-dic: `blank` sessions have no close, the k-th close is 100 + k."""
        import datetime as _dt
        import json
        from unittest import mock
        from scripts import refresh_data as rd
        ts = BlankedDailyBarTests.ts
        days = rd.sessions("2026-08-03", "2026-12-23")
        closes = [None if d in blank else 100.0 + i for i, d in enumerate(days)]
        stamps = [ts(f"{d}T14:30:00+00:00") for d in days]
        body = {"timestamp": stamps, "meta": {"currency": "USD", "regularMarketTime": ts(quote or now), "regularMarketPrice": 250.0},
                "events": {"dividends": {str(i): {"date": ts(f"{d}T14:30:00+00:00"), "amount": a} for i, (d, a) in enumerate(dividends)}},
                "indicators": {"quote": [{"close": closes, "volume": [1] * len(days)}], "adjclose": [{"adjclose": closes}]}}
        chart = {"timestamp": [ts(f"{day or '2026-12-23'}T15:00:00+00:00")], "meta": {"chartPreviousClose": previous}}
        moment = _dt.datetime.fromisoformat(now)

        class Clock(_dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(*moment.timetuple()[:6], tzinfo=_dt.timezone.utc)
        answer = lambda url, *a, **k: json.dumps({"chart": {"result": [chart if "range=1d&" in url else body]}}).encode()
        with mock.patch.object(rd, "download", side_effect=answer) as calls, mock.patch.object(rd.dt, "datetime", Clock):
            out = rd.prices("AAA", cutoff, published)
        return out, {d: 100.0 + i for i, d in enumerate(days)}, sum("range=1d&" in c.args[0] for c in calls.call_args_list)

    def test_during_the_next_session_the_blank_one_is_the_last_close(self):
        out, _, calls = self.collect("2026-12-23T19:44:00+00:00", {"2026-12-22"}, previous=222.5)
        self.assertEqual((out["price_date"], out["price"], out["recovered_sessions"], calls), ("2026-12-22", 222.5, ["2026-12-22"], 1))

    def test_after_the_next_close_no_session_is_joined(self):
        for blank in ({"2026-12-22"}, {"2026-12-22", "2026-12-23"}):
            with self.subTest(blank):
                out, level, _ = self.collect("2026-12-23T22:10:00+00:00", blank, previous=199.0, quote="2026-12-23T21:00:01+00:00")
                last = 250.0 if "2026-12-23" in blank else level["2026-12-23"]
                self.assertEqual([(r["date"], r["close"]) for r in out["history"][-3:]],
                                 [("2026-12-21", level["2026-12-21"]), ("2026-12-22", 199.0), ("2026-12-23", last)])
                self.assertAlmostEqual(out["change"], last / 199 - 1)

    def test_the_published_close_is_used_first_and_follows_a_split(self):
        old = [{"date": "2026-12-21", "close": 20.0, "adj_close": 20.0, "volume": 3}, {"date": "2026-12-22", "close": 21.0, "adj_close": 21.0, "volume": 4}]
        out, level, calls = self.collect("2026-12-23T22:10:00+00:00", {"2026-12-22"}, published=old, quote="2026-12-23T21:00:01+00:00")
        self.assertAlmostEqual(out["history"][-2]["close"], level["2026-12-21"] * 21 / 20, places=5)
        self.assertEqual((out["history"][-2]["volume"], calls), (4, 0))

    def test_an_older_blank_session_needs_the_published_market(self):
        old = [{"date": d, "close": c, "adj_close": c, "volume": 1} for d, c in (("2026-12-18", 50.0), ("2026-12-21", 51.0))]
        out, level, _ = self.collect("2026-12-23T22:10:00+00:00", {"2026-12-21", "2026-12-22"}, published=old, previous=199.0,
                                     quote="2026-12-23T21:00:01+00:00")
        self.assertEqual(out["recovered_sessions"], ["2026-12-21", "2026-12-22"])
        self.assertAlmostEqual(out["history"][-3]["close"], level["2026-12-18"] * 51 / 50, places=5)
        with self.assertRaisesRegex(ValueError, "Falta el cierre del 2026-12-21"):
            self.collect("2026-12-23T22:10:00+00:00", {"2026-12-21", "2026-12-22"}, previous=199.0, quote="2026-12-23T21:00:01+00:00")

    def test_the_close_of_another_day_is_refused(self):
        with self.assertRaisesRegex(ValueError, "Falta el cierre del 2026-12-22"):
            self.collect("2026-12-23T22:10:00+00:00", {"2026-12-22"}, previous=199.0, day="2026-12-22", quote="2026-12-23T21:00:01+00:00")

    def test_distributions_keep_the_adjusted_basis(self):
        from scripts import refresh_data as rd
        row = lambda day, close, adj: {"date": day, "close": close, "adj_close": adj, "volume": 1}
        ex = lambda day: [{"date": BlankedDailyBarTests.ts(f"{day}T14:30:00+00:00"), "amount": 2.0}]
        change = lambda rows, i: rows[i]["adj_close"] / rows[i - 1]["adj_close"] - 1
        # ex on the blank day, not discounted yet: the drop of the price is not a loss
        rows = rd.insert_session([row("2026-12-21", 100, 100), row("2026-12-23", 98, 98)], ex("2026-12-22"), "2026-12-22", 98)
        self.assertAlmostEqual(change(rows, 1), 0)
        self.assertAlmostEqual(change(rows, 2), 0)
        # ex on the next session, already discounted by the provider
        rows = rd.insert_session([row("2026-12-21", 100, 98), row("2026-12-23", 98, 98)], ex("2026-12-23"), "2026-12-22", 100)
        self.assertAlmostEqual(change(rows, 1), 0)
        self.assertAlmostEqual(change(rows, 2), 0)

    def test_two_blank_sessions_discount_the_distribution_of_the_last_one_once(self):
        out, level, _ = self.collect("2026-12-23T22:10:00+00:00", {"2026-12-22", "2026-12-23"}, dividends=[("2026-12-23", 2.0)],
                                     previous=199.0, quote="2026-12-23T21:00:01+00:00")
        before, blank, last = out["history"][-3:]
        self.assertAlmostEqual(blank["adj_close"] / before["adj_close"], 199 / level["2026-12-21"], places=6)
        self.assertAlmostEqual(last["adj_close"] / blank["adj_close"], 250 / 197, places=6)

    def test_a_holiday_is_not_a_blank_session(self):
        from scripts import refresh_data as rd
        rows = [{"date": d, "close": 100.0, "adj_close": 100.0, "volume": 1} for d in ("2026-12-23", "2026-12-24", "2026-12-28")]
        listed = ["2026-12-23", "2026-12-24", "2026-12-25", "2026-12-28"]
        self.assertEqual(rd.fill_blank_sessions("AAA", rows, listed, [], "2026-12-28", {}), (rows, []))


if __name__ == "__main__":
    unittest.main()
