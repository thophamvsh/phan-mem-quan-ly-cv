import unittest
from datetime import date, timedelta
from thongsothuyvan.rain_periods import rain_window, summarize_intervals, RAIN_PERIOD_METADATA


class RainPeriodTests(unittest.TestCase):
    def setUp(self):
        self.start, self.end = rain_window(date(2026,11,13), "calendar_00_24")
        self.rows = [dict(interval_start=self.start+timedelta(minutes=10*i),
                          interval_end=self.start+timedelta(minutes=10*(i+1)),
                          rainfall_mm=0, status="valid") for i in range(144)]

    def summary(self, rows):
        return summarize_intervals(rows, self.start, self.end, contract_verified=True)

    def test_last_midnight_interval_belongs_to_previous_day(self):
        self.rows[-1]["rainfall_mm"] = 2
        result = self.summary(self.rows)
        self.assertTrue(result["complete"])
        self.assertEqual(result["rainfall_mm"], 2)
        self.assertEqual(result["valid_intervals"], 144)
        self.assertFalse(self.summary(self.rows[:-1])["complete"])
        self.assertIsNone(self.summary(self.rows[:-1])["rainfall_mm"])

    def test_zero_is_complete_but_null_is_missing(self):
        self.assertEqual(self.summary(self.rows)["rainfall_mm"], 0)
        self.rows[0]["rainfall_mm"] = None
        self.assertIsNone(self.summary(self.rows)["rainfall_mm"])

    def test_contract_and_duplicate_guard(self):
        self.assertEqual(summarize_intervals(self.rows,self.start,self.end)["reason"], "unverified_sample_contract")
        self.assertFalse(self.summary(self.rows+[self.rows[0]])["complete"])

    def test_adjacent_days_do_not_double_count(self):
        next_start,next_end = rain_window(date(2026,11,14), "calendar_00_24")
        result = summarize_intervals(self.rows,next_start,next_end,contract_verified=True)
        self.assertEqual(result["valid_intervals"], 0)

    def test_explicit_conventions_and_metadata(self):
        left,right=rain_window(date(2026,1,1), "hydrological_19_19_end_day")
        self.assertEqual(left.isoformat(), "2025-12-31T19:00:00+07:00")
        self.assertEqual(right.isoformat(), "2026-01-01T19:00:00+07:00")
        with self.assertRaises(ValueError):
            rain_window(date(2026,1,1), "unknown")
        self.assertEqual(RAIN_PERIOD_METADATA["historical_row_convention"], "unresolved_without_source_provenance")

    def test_invalid_or_cross_boundary_interval_rejected(self):
        for value in (-1, float("nan"), float("inf"), True):
            self.rows[0]["rainfall_mm"]=value
            self.assertFalse(self.summary(self.rows)["complete"])
        self.rows[0]["interval_start"] -= timedelta(minutes=10)
        self.assertFalse(self.summary(self.rows)["complete"])
