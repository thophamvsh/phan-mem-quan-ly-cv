from datetime import date, timedelta
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from thongsothuyvan.rain_periods import rain_window
from thongsothuyvan.vrain_services import (
    STATIONS_MAPPING, VrainNoDataError, _fetch_complete_daily_totals,
    sync_vrain_daily_rainfall,
)


class DailyCoverageTests(SimpleTestCase):
    def setUp(self):
        self.start, self.end = rain_window(date(2026, 11, 12), "calendar_00_24")
        self.rows = [{"station_id": code, "value": [
            {"time_point": (self.start + timedelta(minutes=10*i)).strftime("%Y-%m-%d %H:%M:%S"),
             "depth": 1}
            for i in range(145)
        ]} for code in STATIONS_MAPPING]

    def total(self):
        with patch("thongsothuyvan.vrain_services._fetch_station_stats",
                   return_value={"Data": self.rows}) as fetch:
            result = _fetch_complete_daily_totals(self.start, self.end)
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(fetch.call_args.args[1], "2026-11-13 00:00:00")
            return result

    def test_split_filter_midnight_and_alias_dedup(self):
        self.assertEqual(set(self.total().values()), {144})

    def test_missing_midnight_rejected(self):
        self.rows[-1]["value"].pop()
        with self.assertRaises(VrainNoDataError):
            self.total()

    def test_missing_station_rejected(self):
        self.rows.pop()
        with self.assertRaises(VrainNoDataError):
            self.total()

    def test_conflicting_alias_rejected(self):
        self.rows[0]["value"][1]["depth"] = 2
        with self.assertRaises(VrainNoDataError):
            self.total()

    def test_null_not_zero(self):
        self.rows[-1]["value"][1]["depth"] = None
        with self.assertRaises(VrainNoDataError):
            self.total()

    def test_observed_zero_valid(self):
        for row in self.rows:
            for item in row["value"]:
                item["depth"] = 0
        self.assertEqual(set(self.total().values()), {0})

    @override_settings(VRAIN_INTERVAL_CONTRACT_VERIFIED=False)
    def test_unverified_contract_never_fetches_or_writes(self):
        with patch("thongsothuyvan.vrain_services._fetch_station_stats") as fetch:
            with self.assertRaises(VrainNoDataError):
                sync_vrain_daily_rainfall("2026-01-01")
            fetch.assert_not_called()
