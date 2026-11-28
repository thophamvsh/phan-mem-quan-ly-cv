from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase

from thongsothuyvan.models import SongHinhRealtimeSnapshot as Snapshot
from thongsothuyvan.realtime_services import (
    enrich_songhinh_payload, save_snapshot_with_inflow, save_songhinh_realtime_snapshot,
)
from thongsothuyvan.serializers import SongHinhRealtimeSnapshotSerializer


class SongHinhSpillTests(SimpleTestCase):
    def test_payload_preserves_original_and_uses_qtranbt(self):
        for raw, expected in [(500, 500), (0, 0), (None, None), (-1, None),
                              ("bad", None), (float("nan"), None), (True, None)]:
            with patch("thongsothuyvan.realtime_services.get_capacity_by_level", return_value=1):
                payload = enrich_songhinh_payload({"MNTL": 205, "MNTLCNN": 204, "Qtran": 12, "Qtranbt": raw})
            self.assertEqual(payload["Qxatran"], expected)
            self.assertEqual(payload["Qtran"], 12)
            self.assertEqual(payload["MNTLCNN"], 204)

    def test_old_raw_source_is_usable_but_legacy_qtran_is_not(self):
        for raw, expected in [({}, None), ({"Qtranbt": 0}, 0), ({"Qtranbt": 500}, 500)]:
            snapshot = Snapshot(qtran=123, raw_data=raw)
            self.assertEqual(snapshot.qxatran, expected)
            self.assertEqual(SongHinhRealtimeSnapshotSerializer(snapshot).data["qxatran"], expected)

    def test_interval_uses_actual_seconds_and_new_spill_at_both_ends(self):
        start = datetime(2026, 11, 28, tzinfo=timezone.utc)
        for minutes in (30, 60):
            for first in (None, 0, 500):
                previous = Snapshot(time_stamp=start, mntl=205, qcm=56.8, qtran=0, qtranbt=first)
                current = Snapshot(time_stamp=start + timedelta(minutes=minutes), mntl=205.1,
                                   mntlcnn=999, qcm=56.8, qtran=12, qtranbt=500)
                with (patch.object(Snapshot, "objects") as objects,
                      patch.object(Snapshot, "save"),
                      patch("thongsothuyvan.realtime_services.get_capacity_by_level", side_effect=[1, 1.018]) as capacity):
                    objects.order_by.return_value.first.return_value = previous
                    save_snapshot_with_inflow(current)
                self.assertEqual(current.qve_calculation["spill_source"], "Qtranbt")
                self.assertEqual(capacity.call_args_list[-1].args[1], 205.1)
                if first is None:
                    self.assertIsNone(current.qve_tinh_toan)
                    self.assertEqual(current.qve_calculation["status"], "missing_or_invalid_input")
                else:
                    self.assertAlmostEqual(current.qve_tinh_toan, 18000 / (minutes * 60) + 56.8 + (first + 500) / 2)

    def test_save_maps_new_fields_and_preserves_original(self):
        payload = dict(time_stamp="2026-11-28 09:41:58", MNTL=205.163, MNTLCNN=205.161011,
                       MNHL=55.794, PH1=36, PH2=36, PNM=72, Qcm=56.8,
                       DM1=0, DM2=0, DM3=0, DM4=-0.06, DM5=0, DM6=0, Qtran=0, Qtranbt=500)
        with (patch("thongsothuyvan.realtime_services.fetch_realtime_payload", return_value=payload),
              patch("thongsothuyvan.realtime_services.get_capacity_by_level", return_value=1),
              patch("thongsothuyvan.realtime_services.save_snapshot_with_inflow", side_effect=lambda row: row) as save):
            save_songhinh_realtime_snapshot()
        row = save.call_args.args[0]
        self.assertEqual(row.qtran, 0)
        self.assertEqual(row.qtranbt, 500)
        self.assertEqual(row.mntlcnn, 205.161011)
        self.assertEqual(row.raw_data["Qtranbt"], 500)


class SongHinhSpillPersistenceTests(TestCase):
    def test_real_snapshot_roundtrip_and_transition_without_rewriting_history(self):
        from thongsothuyvan.models import SonghinhMnh
        SonghinhMnh.objects.create(Mucnuoc="205.000", dungtich="100.000")
        SonghinhMnh.objects.create(Mucnuoc="206.000", dungtich="101.000")
        payload = dict(time_stamp="2026-11-28 09:00:00", MNTL=205, MNTLCNN=205.161011,
                       MNHL=55, PH1=36, PH2=36, PNM=72, Qcm=56.8,
                       DM1=0, DM2=0, DM3=0, DM4=0, DM5=0, DM6=0, Qtran=0)
        with patch("thongsothuyvan.realtime_services.fetch_realtime_payload", side_effect=lambda _: dict(payload)):
            old = Snapshot.objects.get(pk=save_songhinh_realtime_snapshot().snapshot_id)
            payload.update(time_stamp="2026-11-28 09:30:00", Qtranbt=500)
            transition = Snapshot.objects.get(pk=save_songhinh_realtime_snapshot().snapshot_id)
            payload.update(time_stamp="2026-11-28 10:00:00")
            current = Snapshot.objects.get(pk=save_songhinh_realtime_snapshot().snapshot_id)
        self.assertIsNone(transition.qve_tinh_toan)
        self.assertEqual(transition.qve_calculation["status"], "missing_or_invalid_input")
        self.assertAlmostEqual(current.qve_tinh_toan, 556.8)
        self.assertEqual(current.qve_calculation["spill_average"], 500)
        data = SongHinhRealtimeSnapshotSerializer(current).data
        self.assertEqual((data["qtran"], data["qtranbt"], data["qxatran"]), (0, 500, 500))
        self.assertEqual(data["mntlcnn"], 205.161011)
        old.refresh_from_db()
        self.assertIsNone(old.qtranbt)
        self.assertNotIn("Qtranbt", old.raw_data)
