from datetime import date, timedelta

from django.test import SimpleTestCase

from thongsothuyvan.management.commands.audit_inflow_v2_sh import (
    clusters,
    finite,
)


class RainEpisodeInventoryTests(SimpleTestCase):
    def test_two_dry_days_separate_but_one_does_not(self):
        first = date(2026, 1, 1)
        observed = {first + timedelta(days=i) for i in range(8)}
        wet = {first, first + timedelta(days=2), first + timedelta(days=5)}
        self.assertEqual(
            [len(group) for group in clusters(wet, observed, 2)], [2, 1]
        )
        self.assertEqual(
            [len(group) for group in clusters(wet, observed, 3)], [3]
        )

    def test_missing_days_do_not_prove_independent_events(self):
        wet = {date(2026, 1, 1), date(2026, 1, 10)}
        self.assertEqual(len(clusters(wet, wet, 2)), 1)

    def test_invalid_rain_cannot_be_treated_as_dry(self):
        for value in (None, "", "NaN", float("inf"), -1):
            self.assertFalse(finite(value))
        self.assertTrue(finite(0))
