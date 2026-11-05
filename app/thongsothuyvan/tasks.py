from celery import shared_task
import logging
from datetime import timedelta
from django.db import close_old_connections
from django.utils import timezone

from thongsothuyvan.google_sheet_services import GoogleSheetHydrologyService

logger = logging.getLogger(__name__)

AUTO_SYNC_USER_EMAIL = "system_auto_sync@example.local"
AUTO_SYNC_USERNAME = "system_auto_sync"


@shared_task
def refresh_rain_forecast_task():
    from thongsothuyvan.rain_forecast_services import refresh_forecasts
    result = refresh_forecasts()
    if result["status"] == "partial":
        # Mark Celery FAILURE for external monitoring, not a false success.
        raise RuntimeError("Rain forecast incomplete; inspect sanitized forecast fetch logs")
    return result


def get_auto_sync_user():
    from django.contrib.auth import get_user_model

    User = get_user_model()
    user, _ = User.objects.get_or_create(
        email=AUTO_SYNC_USER_EMAIL,
        defaults={
            "username": AUTO_SYNC_USERNAME,
            "first_name": "System",
            "last_name": "Auto Sync",
            "is_active": True,
        },
    )
    return user


def can_auto_sync_modify(user, obj):
    created_by_id = getattr(obj, "created_by_id", None)
    return created_by_id is None or created_by_id == getattr(user, "id", None)


def get_missing_thuc_te_sync_range(nhamay, end_date):
    from thongsothuyvan.google_sheet_services import GOOGLE_SHEET_SYNC_START_DATE
    from thongsothuyvan.models import ThongSoThuyVanThucTe

    latest_day = (
        ThongSoThuyVanThucTe.objects.filter(nha_may=nhamay)
        .order_by("-ngay")
        .values_list("ngay", flat=True)
        .first()
    )
    start_date = (latest_day + timedelta(days=1)) if latest_day else GOOGLE_SHEET_SYNC_START_DATE
    if start_date > end_date:
        return None
    return start_date, end_date


@shared_task
def save_all_realtime_snapshots_task():
    """
    Save both plants' realtime snapshots at minute 00 and 30 of each hour.
    """
    logger.info("Celery Task: save_all_realtime_snapshots_task started.")
    try:
        from thongsothuyvan.realtime_services import save_all_realtime_snapshots
        save_all_realtime_snapshots(mark_run=False)
        logger.info("Celery Task: save_all_realtime_snapshots_task completed successfully.")
    except Exception as e:
        logger.exception("Celery Task: save_all_realtime_snapshots_task failed.")
        raise
    finally:
        close_old_connections()


@shared_task
def sync_vrain_daily_rainfall_task():
    """
    Finalize yesterday's VRAIN daily rainfall data.
    """
    logger.info("Celery Task: sync_vrain_daily_rainfall_task started.")
    try:
        from thongsothuyvan.vrain_services import sync_vrain_daily_rainfall
        sync_vrain_daily_rainfall(timezone.localdate() - timedelta(days=1))
        logger.info("Celery Task: sync_vrain_daily_rainfall_task completed successfully.")
    except Exception as e:
        logger.exception("Celery Task: sync_vrain_daily_rainfall_task failed.")
        raise
    finally:
        close_old_connections()


@shared_task
def sync_missing_thuy_van_thuc_te_daily_task():
    """
    Sync Song Hinh actual hydrology through yesterday; Vinh Son is manual.
    """
    logger.info("Celery Task: sync_missing_thuy_van_thuc_te_daily_task started.")
    try:
        end_date = timezone.localdate() - timedelta(days=1)
        user = get_auto_sync_user()
        service = GoogleSheetHydrologyService()
        results = {}

        for nhamay in ("songhinh",):
            from core.models import DataSyncAudit
            from core.sync_audit import record_data_sync, resolve_sync_plant

            started_at = timezone.now()
            plant = resolve_sync_plant(nhamay)
            date_range = get_missing_thuc_te_sync_range(nhamay, end_date)
            if not date_range:
                results[nhamay] = {"skipped": True, "reason": "up_to_date"}
                record_data_sync(
                    actor=user,
                    nha_may=plant,
                    source=DataSyncAudit.Source.SCHEDULE,
                    data_type="Thủy văn thực tế",
                    status=DataSyncAudit.Status.SUCCESS,
                    started_at=started_at,
                    skipped_count=1,
                    metadata={"reason": "up_to_date"},
                )
                continue

            start_date, range_end_date = date_range
            try:
                result = service.sync_thuc_te_range(
                    nhamay=nhamay,
                    start_date=start_date,
                    end_date=range_end_date,
                    user=user,
                    can_modify=can_auto_sync_modify,
                )
            except Exception as exc:
                record_data_sync(
                    actor=user,
                    nha_may=plant,
                    source=DataSyncAudit.Source.SCHEDULE,
                    data_type="Thủy văn thực tế",
                    status=DataSyncAudit.Status.FAILED,
                    started_at=started_at,
                    failed_count=1,
                    date_from=start_date,
                    date_to=range_end_date,
                    error_summary=str(exc),
                )
                raise

            record_data_sync(
                actor=user,
                nha_may=plant,
                source=DataSyncAudit.Source.SCHEDULE,
                data_type="Thủy văn thực tế",
                status=(
                    DataSyncAudit.Status.PARTIAL
                    if result.skipped_count or result.warnings
                    else DataSyncAudit.Status.SUCCESS
                ),
                started_at=started_at,
                processed_count=result.parsed_count,
                created_count=result.saved_count,
                updated_count=result.updated_count,
                skipped_count=result.skipped_count,
                date_from=start_date,
                date_to=range_end_date,
                metadata={
                    "source_range": result.source_range,
                    "warnings": result.warnings,
                },
            )
            results[nhamay] = {
                "skipped": False,
                "start_date": start_date.isoformat(),
                "end_date": range_end_date.isoformat(),
                "saved_count": result.saved_count,
                "updated_count": result.updated_count,
                "parsed_count": result.parsed_count,
                "skipped_count": result.skipped_count,
                "source_range": result.source_range,
                "warnings": result.warnings,
            }

        logger.info("Celery Task: sync_missing_thuy_van_thuc_te_daily_task completed: %s", results)
        return results
    except Exception:
        logger.exception("Celery Task: sync_missing_thuy_van_thuc_te_daily_task failed.")
        raise
    finally:
        close_old_connections()


@shared_task
def sync_vrain_history_task():
    from .vrain_history_services import sync_history, advance_backfill
    from .vrain_history_models import VrainBackfillJob
    result = sync_history()
    if result["status"] in {"error", "no_data", "partial"}:
        raise RuntimeError("VRAIN history capture incomplete; inspect VrainSyncRun")
    # Current data first; at most one historical hour per scheduled run.
    if result["status"] in {"success", "captured_unverified"}:
        job = VrainBackfillJob.objects.filter(status="pending").order_by("pk").first()
        if job:
            backfill = advance_backfill(job)
            if backfill["status"] in {"error", "no_data", "partial"}:
                raise RuntimeError("VRAIN backfill incomplete; inspect VrainSyncRun")
    return result


@shared_task
def publish_inflow_b0_sh_task():
    from .inflow_b0_services import publish_b0
    result=publish_b0()
    if result["status"] in {"error","unavailable"}:
        raise RuntimeError("SH B0 publication unavailable; inspect InflowB0Run")
    return result


@shared_task
def check_inflow_b0_sh_task():
    from .inflow_b0_monitor import check_input
    return check_input()


@shared_task
def reconcile_inflow_b0_sh_task():
    from .inflow_b0_services import reconcile_b0
    result=reconcile_b0()
    if result["status"]=="error":raise RuntimeError("SH B0 reconciliation failed; inspect InflowB0Run")
    if result["status"] != "disabled":
        from .inflow_b0_monitor import check_input
        check_input()
    return result
