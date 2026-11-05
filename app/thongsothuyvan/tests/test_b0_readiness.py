from datetime import datetime, timedelta
from unittest.mock import patch
from django.test import TestCase, override_settings, skipUnlessDBFeature
from django.utils import timezone
from django.db import transaction
from thongsothuyvan.models import ThongsoSanxuat, ThongSoThuyVanThucTe, ProductionQveRevision
from thongsothuyvan.inflow_b0_services import VN
from thongsothuyvan.inflow_b0_monitor import check_input
from thongsothuyvan.inflow_production_source import hydrology_rows


@override_settings(INFLOW_B0_SH_ENABLED=True, INFLOW_B0_SH_MAX_SOURCE_AGE_DAYS=2)
class ReadinessTests(TestCase):
    def setUp(self):
        self.now = timezone.now().astimezone(VN).replace(hour=7, minute=15)
        self.day = self.now.date()-timedelta(days=1)

    def row(self, value=0, hour=0):
        return ThongsoSanxuat.objects.create(
            nha_may="songhinh", thoi_gian=datetime.combine(self.day, datetime.min.time(), VN)+timedelta(hours=hour),
            cot_i=value,
        )

    def check(self):
        with patch("thongsothuyvan.inflow_b0_monitor.timezone.now", return_value=self.now):
            return check_input()

    @patch("thongsothuyvan.inflow_b0_monitor.send_notice", return_value="sent")
    def test_missing_dedup_recovery_and_zero(self, notice):
        self.assertEqual(self.check()["status"], "missing")
        self.check()
        self.assertEqual(notice.call_count, 1)
        row = self.row()
        ThongsoSanxuat.objects.filter(pk=row.pk).update(created_at=self.now-timedelta(minutes=1))
        self.assertEqual(self.check()["status"], "ready")
        self.check()
        self.assertEqual(notice.call_count, 2)

    @patch("thongsothuyvan.inflow_b0_monitor.send_notice", return_value="failed")
    def test_failed_notice_is_safe_and_retryable(self, notice):
        self.assertEqual(self.check()["notification"], "failed")
        self.check()
        self.assertEqual(notice.call_count, 2)

    def test_disabled_and_no_notify(self):
        with override_settings(INFLOW_B0_SH_ENABLED=False):
            self.assertEqual(check_input()["status"], "disabled")
        with patch("thongsothuyvan.inflow_b0_monitor.send_notice") as notice:
            check_input(manual=True, notify=False)
            notice.assert_not_called()

    def test_normalized_export_ignores_hydrology(self):
        row = self.row(77)
        ThongSoThuyVanThucTe.objects.create(nha_may="songhinh", ngay=self.day, qve=999)
        data = hydrology_rows()
        self.assertEqual(data[0]["id"], row.pk)
        self.assertEqual(data[0]["qve"], 77)
        self.assertEqual(data[0]["ngay"], self.day)

    @patch("thongsothuyvan.inflow_b0_monitor.send_notice", return_value="sent")
    def test_invalid_duplicate_and_d2_fallback(self, notice):
        row = self.row(None)
        ThongsoSanxuat.objects.filter(pk=row.pk).update(created_at=self.now-timedelta(minutes=1))
        self.assertEqual(self.check()["status"], "invalid")
        other = self.row(20, 12)
        ThongsoSanxuat.objects.filter(pk=other.pk).update(created_at=self.now-timedelta(minutes=1))
        self.assertEqual(self.check()["status"], "duplicate")
        ThongsoSanxuat.objects.filter(pk=other.pk).update(thoi_gian=other.thoi_gian-timedelta(days=1))
        self.assertEqual(self.check()["source_qve"], 20)

    @skipUnlessDBFeature("has_select_for_update")
    def test_postgres_history_bulk_update_delete_and_rollback(self):
        row = self.row(10)
        self.assertEqual(ProductionQveRevision.objects.filter(record_id=row.pk).count(), 1)
        ThongsoSanxuat.objects.filter(pk=row.pk).update(cot_i=20)
        row.refresh_from_db()
        self.assertIsNotNone(row.updated_at)
        latest = ProductionQveRevision.objects.filter(record_id=row.pk).first()
        self.assertEqual(latest.old_value["qve"], 10)
        self.assertEqual(latest.new_value["qve"], 20)
        row.cot_i = 30
        ThongsoSanxuat.objects.bulk_update([row], ["cot_i"])
        with self.assertRaises(ValueError):
            with transaction.atomic():
                ThongsoSanxuat.objects.filter(pk=row.pk).update(cot_i=40)
                raise ValueError()
        self.assertEqual(ProductionQveRevision.objects.filter(record_id=row.pk).count(), 3)
        pk = row.pk
        row.delete()
        self.assertEqual(ProductionQveRevision.objects.filter(record_id=pk).first().operation, "delete")


from django.test import TransactionTestCase
from django.core.management import call_command
import tempfile
import json
import io
from pathlib import Path


@skipUnlessDBFeature("has_select_for_update")
class ExportProductionTests(TransactionTestCase):
    def test_export_and_v2_inventory_use_production(self):
        from thongsothuyvan.rain_forecast_models import RainForecastLocation
        RainForecastLocation.objects.get_or_create(
            code="songhinh", defaults={"plant": "songhinh", "name": "Test dam",
                                      "latitude": 12.92684, "longitude": 108.946392},
        )
        now = timezone.now()
        ThongsoSanxuat.objects.create(nha_may="songhinh", thoi_gian=now, cot_i=76.906, cot_j=18)
        ThongSoThuyVanThucTe.objects.create(nha_may="songhinh", ngay=now.date(), qve=999)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"source.json"
            call_command("export_inflow_sh", output=str(path), stdout=io.StringIO())
            source = json.loads(path.read_text())
            self.assertEqual(source["qve_source"], "ThongsoSanxuat.cot_i")
            self.assertEqual(source["hydrology"][0]["qve"], 76.906)
            self.assertEqual(source["schema_version"], "sh-production-source-v2")
            target = Path(folder)/"audit.json"
            call_command("audit_inflow_v2_sh", output=str(target), stdout=io.StringIO())
            self.assertEqual(json.loads(target.read_text())["qve_source"], "ThongsoSanxuat.cot_i")


@skipUnlessDBFeature("has_select_for_update")
class HistoryMigrationTests(TransactionTestCase):
    def test_existing_records_are_baseline_not_invented_history(self):
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor
        before = [("thongsothuyvan", "0026_songhinh_forecast_points")]
        after = [("thongsothuyvan", "0028_production_qve_audit_trigger")]
        executor = MigrationExecutor(connection)
        executor.migrate(before)
        try:
            old = executor.loader.project_state(before).apps.get_model("thongsothuyvan", "ThongsoSanxuat")
            row = old.objects.create(nha_may="songhinh", thoi_gian=timezone.now(), cot_i=12)
            executor = MigrationExecutor(connection)
            executor.migrate(after)
            current = ThongsoSanxuat.objects.get(pk=row.pk)
            self.assertIsNone(current.updated_at)
            revision = ProductionQveRevision.objects.get(record_id=row.pk)
            self.assertEqual(revision.operation, "baseline")
            self.assertEqual(revision.new_value["qve"], 12)
        finally:
            MigrationExecutor(connection).migrate(after)
