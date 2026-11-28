import unittest
from datetime import date
from research.inflow_sh.audit_snapshot import audit


class SnapshotAuditTests(unittest.TestCase):
    def test_missing_duplicate_zero_and_invalid(self):
        source = {"schema_version": "sh-production-source-v2",
                  "qve_source": "ThongsoSanxuat.cot_i", "hydrology": [
                      {"ngay": "2026-11-10", "qve": 0},
                      {"ngay": "2026-11-11", "qve": 10},
                      {"ngay": "2026-11-11", "qve": 20},
                      {"ngay": "2026-11-12", "qve": None}]}
        result = audit(source, date(2026, 11, 10), date(2026, 11, 13))
        self.assertEqual(result["counts"], dict(valid=1, missing=1, duplicate=1, invalid=1))

    def test_legacy_rejected(self):
        with self.assertRaises(ValueError):
            audit({"schema_version": "sh-source-v1"}, date.today(), date.today())

    def test_range_rejected(self):
        source = dict(schema_version="sh-production-source-v2", qve_source="ThongsoSanxuat.cot_i")
        with self.assertRaises(ValueError):
            audit(source, date(2026, 11, 12), date(2026, 11, 10))
