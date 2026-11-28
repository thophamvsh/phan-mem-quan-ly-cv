from datetime import datetime
from zoneinfo import ZoneInfo
from django.test import SimpleTestCase, override_settings
from thongsothuyvan.admin import TramDoMuaVrainResource
from thongsothuyvan.models import TramDoMuaVrain


@override_settings(TIME_ZONE="Asia/Ho_Chi_Minh", USE_TZ=True)
class RainExcelContractTests(SimpleTestCase):
    """Run resource field import without saving or touching any database."""

    def test_zero_blank_and_date_through_resource(self):
        resource = TramDoMuaVrainResource()
        for zero in (0, 0.0, "0", "0.0", "0,0"):
            for blank in (None, "", "   "):
                with self.subTest(zero=zero, blank=blank):
                    obj = TramDoMuaVrain()
                    row = {"Thoi_gian": "10/11/2026", "Dap_Tran": zero, "Cu_Kroa": blank}
                    for field in row:
                        resource.import_field(resource.fields[field], obj, row)
                    self.assertEqual(obj.Dap_Tran, 0.)
                    self.assertIsNone(obj.Cu_Kroa)
                    self.assertEqual(obj.Thoi_gian, datetime(2026,11,10,tzinfo=ZoneInfo("Asia/Ho_Chi_Minh")))
                    self.assertEqual(obj.sync_status, "unknown")
                    self.assertIsNone(obj.synced_at)

    def test_status_is_not_imported_and_absent_column_is_preserved(self):
        resource = TramDoMuaVrainResource()
        self.assertNotIn("sync_status", resource.fields)
        obj = TramDoMuaVrain(Dap_Tran=12.5, sync_status="finalized")
        resource.import_field(resource.fields["Dap_Tran"], obj, {"Thoi_gian": "10/11/2026"})
        self.assertEqual(obj.Dap_Tran, 12.5)
        self.assertEqual(obj.sync_status, "finalized")
