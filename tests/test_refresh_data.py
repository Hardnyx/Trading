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


if __name__ == "__main__":
    unittest.main()
