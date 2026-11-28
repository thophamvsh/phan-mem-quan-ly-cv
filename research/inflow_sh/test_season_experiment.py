import unittest
from datetime import datetime
from research.inflow_sh.season_experiment import split_season, score
from thongsothuyvan.inflow_seasons import season_key, season_bounds, event_scores
from thongsothuyvan.inflow_b0_reporting import diagnostics


class SeasonTests(unittest.TestCase):
    def test_cross_year_and_boundaries(self):
        self.assertEqual(season_key("2025-10-01"), "2025-2026")
        self.assertEqual(season_key("2026-03-31"), "2025-2026")
        self.assertIsNone(season_key("2026-04-01"))
        self.assertIsNone(season_key("2025-09-30"))
        a,b = season_bounds(2023)
        self.assertEqual((b-a).days, 183)

    def test_same_test_days_and_label_availability_purge(self):
        def row(day, known):
            return {"target_day": day, "target_assumed_known_at": known,
                    "issue_time": "2025-09-30T07:30:00+07:00"}
        rows = [row("2025-10-01", "2025-10-02T07:00:00+07:00"),
                row("2025-09-30", "2025-10-01T07:00:00+07:00"),
                row("2025-09-29", "2025-09-30T07:00:00+07:00"),
                row("2025-03-31", "2025-04-01T07:00:00+07:00")]
        a, test_a, cutoff = split_season(rows, 2025)
        b, test_b, _ = split_season(rows, 2025, True)
        self.assertEqual(test_a, test_b)
        self.assertEqual(len(a), 2)
        self.assertEqual([r["target_day"] for r in b], ["2025-03-31"])
        self.assertTrue(all(datetime.fromisoformat(r["target_assumed_known_at"]) <= cutoff for r in a))

    def test_events_split_at_missing_days_and_threshold(self):
        rows = [{"target_day": day, "actual": actual, "prediction": 100}
                for day,actual in [("2026-01-01", 300), ("2026-01-02", 400),
                                   ("2026-01-03", 500), ("2026-01-05", 600)]]
        events = event_scores(rows)
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["days"], 2)
        self.assertEqual(events[0]["mean_underforecast"], 350)
        self.assertEqual(events[0]["predicted_at_actual_peak"], 100)

    def test_b0_season_uses_target_not_issue_and_excludes_unscored(self):
        row = dict(target_day="2025-10-01", issued_at="2025-09-30T00:30:00+00:00",
                   source_day="2025-09-29", prediction=10, actual=400, status="verified")
        result = diagnostics([row, {**row, "target_day": "2025-10-02", "actual": None,
                                     "status": "target_not_ended"}])
        self.assertEqual(result["groups"]["season"]["2025-2026"]["scored"], 1)
        self.assertEqual(len(result["season_details"]["2025-2026"]["events"]), 1)

    def test_score_compares_identical_targets(self):
        rows = [{"target_day": "2026-01-01", "target_qve": 400}]
        self.assertEqual(score(rows, [300])["metrics"]["mae"], 100)
        self.assertEqual(score(rows, [300])["high_day_detection_research_threshold_300"]["missed"], 1)
        with self.assertRaises(ValueError):
            score(rows, [])

    def test_actual_phases_skip_missing_days(self):
        rows = [{"target_day": d, "target_qve": q} for d,q in
                [("2026-01-01", 100), ("2026-01-02", 200),
                 ("2026-01-03", 150), ("2026-01-05", 300)]]
        groups = score(rows, [100, 100, 100, 100])["actual_phase_metrics_retrospective"]
        self.assertEqual(groups["rising"]["n"], 1)
        self.assertEqual(groups["falling"]["n"], 1)
