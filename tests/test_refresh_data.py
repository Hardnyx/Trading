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


if __name__ == "__main__":
    unittest.main()
