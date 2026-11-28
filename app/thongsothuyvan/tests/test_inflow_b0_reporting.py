import unittest
from thongsothuyvan.inflow_b0_reporting import diagnostics, metrics


class ReportingTests(unittest.TestCase):
    def row(self, **changes):
        row = dict(forecast_id=1, target_day="2026-11-10",
                   issued_at="2026-11-09T00:30:00+00:00", source_day="2026-11-08",
                   prediction=10, actual=20, status="verified")
        return {**row, **changes}

    def test_timezone_source_age_and_no_mutation(self):
        row = self.row()
        result = diagnostics([row])
        self.assertEqual(result["series"][0]["source_age_days"], 1)
        self.assertEqual(result["series"][0]["publication_group"], "on_time_window")
        self.assertNotIn("signed_error", row)

    def test_late_and_old_source(self):
        result = diagnostics([self.row(issued_at="2026-11-09T03:26:00+00:00",
                                       source_day="2026-11-07")])
        self.assertEqual(result["groups"]["publication"]["late"]["scored"], 1)
        self.assertEqual(result["groups"]["source_age"]["D-2"]["bias"], -10)

    def test_unfinished_excluded_and_errors(self):
        rows = [self.row(), self.row(prediction=40),
                self.row(actual=None, status="target_not_ended")]
        result = metrics(rows)
        self.assertEqual(result["scored"], 2)
        self.assertEqual(result["mae"], 15)
        self.assertEqual(result["bias"], 5)
        self.assertEqual(result["max_absolute_error"], 20)
        self.assertEqual(diagnostics(rows)["worst_days"][0]["prediction"], 40)

    def test_empty_and_zero_error(self):
        self.assertIsNone(metrics([])["mae"])
        self.assertIsNone(diagnostics([self.row(actual=10)])["top3_absolute_error_share"])

    def test_invalid_numeric_metrics(self):
        self.assertEqual(metrics([self.row(actual=float("nan"))])["scored"], 0)
