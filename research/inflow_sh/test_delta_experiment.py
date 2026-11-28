import unittest
from datetime import date, timedelta
from .delta_experiment import fit_delta, predict_delta, select_delta, rolling_folds, grouped_scores, quality_audit


class DeltaExperimentTests(unittest.TestCase):
    def rows(self):
        rows = []
        for year in range(2021, 2027):
            for i in range(40):
                day = date(year, 3, 1) + timedelta(days=i)
                rows.append({"target_day": str(day),
                             "issue_time": f"{day-timedelta(days=1)}T07:30:00+07:00",
                             "target_assumed_known_at": f"{day+timedelta(days=1)}T07:00:00+07:00",
                             "target_qve": 5., "baseline_persistence": 10.,
                             "features": {"qve_latest": 10., "rain_x": None}})
        return rows

    def test_negative_delta_is_not_clipped(self):
        rows = self.rows()[:40]
        model = fit_delta(rows, ["qve_latest", "rain_x"], 1.)
        self.assertAlmostEqual(predict_delta(model, rows)[0], 5.)
        self.assertEqual(model[0].tolist(), [10., 0.])

    def test_future_test_labels_cannot_change_selection(self):
        rows = self.rows()
        selected, search = select_delta(rows)
        for row in rows:
            if row["target_day"] >= "2026-01-01":
                row["target_qve"] = 1000000
                row["features"]["qve_latest"] = 1000000
        self.assertEqual((selected, search), select_delta(rows))

    def test_purge_and_group_counts(self):
        rows = self.rows()
        for _, train, validation in rolling_folds(rows):
            self.assertTrue(all(r["target_assumed_known_at"] <= validation[0]["issue_time"] for r in train))
        result = grouped_scores(rows, [5.] * len(rows))
        self.assertEqual(result["qve_0_30"]["n"], len(rows))
        self.assertEqual(result["quarter_1"]["mae"], 0)

    def test_quality_zero_and_missing_distinct(self):
        source = {"schema_version": "sh-production-source-v2", "plant": "songhinh",
                  "qve_source": "ThongsoSanxuat.cot_i", "production": [],
                  "hydrology": [{"id": 1, "ngay": "2026-01-01", "qve": 0},
                                {"id": 2, "ngay": "2026-01-03", "qve": None}],
                  "rain": [{"id": 1, "Thoi_gian": "2026-01-01", "Dap_Tran": 0}]}
        result = quality_audit(source)
        self.assertEqual(result["invalid_qve_days"], ["2026-01-03"])
        self.assertEqual(result["missing_or_duplicate_qve_days"], ["2026-01-02"])
        self.assertEqual(result["rain_fields"]["Dap_Tran"]["zero"], 1)
