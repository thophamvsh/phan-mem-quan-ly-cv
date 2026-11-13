from datetime import datetime, timedelta

import pytz
import requests
from django.conf import settings
from django.utils import timezone

from .models import TramDoMuaVrain
from .vrain_credentials import VrainConfigError, _get_api_key
from .rain_periods import rain_window, summarize_intervals
from .vrain_history_provider import parse_timestamp, rainfall, VrainHistoryError


STATIONS_MAPPING = {
    "957833": "Xa_Ea_M_doan",
    "036606": "Xa_Ea_M_doan",
    "036605": "Thon_10_Xa_Ea_M_Doal",
    "036620": "UBND_xa_Song_Hinh",
    "036608": "Cu_Kroa",
    "036607": "Xa_Ea_Trang",
    "036604": "Dap_Tran",
    "036616": "Ho_A_TD_Vinh_Son",
    "036617": "Ho_B_TD_Vinh_Son",
    "036618": "Ho_C_TD_Vinh_Son",
}

VRAIN_STATS_URL = "https://kttv-open.vrain.vn/v1/stations/stats"


class VrainNoDataError(ValueError):
    pass


class VrainFutureDateError(ValueError):
    pass


def _fetch_station_stats(start_time, end_time):
    response = requests.get(
        VRAIN_STATS_URL,
        params={"start_time": start_time, "end_time": end_time},
        headers={
            "x-api-key": _get_api_key(),
            "Content-Type": "application/json",
        },
        timeout=30,
    )
    if not response.ok:
        raise requests.HTTPError(
            f"Loi goi VRAIN API: HTTP {response.status_code}",
            response=response,
        )
    return response.json()


def _sum_station_totals(stats_data):
    all_stations_data = stats_data.get("Data") or []
    if not all_stations_data:
        raise VrainNoDataError("VRAIN khong tra du lieu luong mua.")

    station_totals = {field: 0.0 for field in set(STATIONS_MAPPING.values())}
    matched_station_count = 0

    for station_data in all_stations_data:
        station_id = str(station_data.get("station_id"))
        field_name = STATIONS_MAPPING.get(station_id)
        if not field_name:
            continue

        matched_station_count += 1
        values = station_data.get("value") or []

        total_depth = 0.0
        for value in values:
            try:
                total_depth += float(value.get("depth") or 0)
            except (ValueError, TypeError):
                pass

        station_totals[field_name] += total_depth

    if matched_station_count == 0:
        raise VrainNoDataError("VRAIN khong tra du lieu cho cac tram dang theo doi.")

    return {key: round(value, 2) for key, value in station_totals.items()}


def _vn_now():
    return datetime.now(pytz.timezone("Asia/Ho_Chi_Minh"))


def _parse_date(date_value):
    if not date_value:
        return _vn_now().date()
    if isinstance(date_value, datetime):
        return date_value.date()
    if hasattr(date_value, "year") and hasattr(date_value, "month"):
        return date_value
    return datetime.strptime(str(date_value), "%Y-%m-%d").date()


def sync_vrain_daily_rainfall(date_value=None):
    vn_tz = pytz.timezone("Asia/Ho_Chi_Minh")
    now_vn = _vn_now()
    target_date = _parse_date(date_value)
    if target_date > now_vn.date():
        raise VrainFutureDateError("Không thể đồng bộ lượng mưa của ngày tương lai")
    if not getattr(settings, "VRAIN_INTERVAL_CONTRACT_VERIFIED", False):
        raise VrainNoDataError("Chưa xác nhận quy ước mẫu VRAIN 10 phút; không ghi tổng ngày.")
    start, end = rain_window(target_date, "calendar_00_24")
    if target_date == now_vn.date():
        end = now_vn.replace(minute=now_vn.minute // 10 * 10, second=0, microsecond=0)
    station_totals = _fetch_complete_daily_totals(start, end)
    start_time = start.strftime("%Y-%m-%d %H:%M:%S")
    end_time = end.strftime("%Y-%m-%d %H:%M:%S")
    db_time = vn_tz.localize(datetime.combine(target_date, datetime.min.time()))
    sync_status = (
        TramDoMuaVrain.SyncStatus.PROVISIONAL
        if target_date == now_vn.date()
        else TramDoMuaVrain.SyncStatus.FINALIZED
    )
    synced_at = timezone.now()

    obj = TramDoMuaVrain.objects.filter(Thoi_gian=db_time).order_by("id").first()
    created = obj is None
    if created:
        obj = TramDoMuaVrain.objects.create(
            Thoi_gian=db_time,
            sync_status=sync_status,
            synced_at=synced_at,
            **station_totals,
        )
    else:
        for field_name, value in station_totals.items():
            setattr(obj, field_name, value)
        obj.sync_status = sync_status
        obj.synced_at = synced_at
        obj.save(update_fields=[*station_totals.keys(), "sync_status", "synced_at"])

    return {
        "ok": True,
        "message": "Dong bo thanh cong",
        "date": str(target_date),
        "created": created,
        "start_time": start_time,
        "end_time": end_time,
        "sync_status": sync_status,
        "data": station_totals,
    }


def _fetch_complete_daily_totals(start, end):
    """Verified end-labelled depth: (start,end], split to avoid 24h rejection.

    Never write partial days, double-count aliases, or turn missing rain into zero.
    Caller must verify the provider's interval contract before using these totals.
    """
    if end <= start:
        raise VrainNoDataError("Chưa có khoảng mưa 10 phút hoàn tất.")
    samples = {field: {} for field in set(STATIONS_MAPPING.values())}
    cursor = start
    while cursor < end:
        boundary = min(cursor + timedelta(hours=12), end)
        payload = _fetch_station_stats(cursor.strftime("%Y-%m-%d %H:%M:%S"),
                                       boundary.strftime("%Y-%m-%d %H:%M:%S"))
        if not isinstance(payload, dict) or not isinstance(payload.get("Data"), list):
            raise VrainNoDataError("VRAIN trả cấu trúc dữ liệu không hợp lệ.")
        for station in payload["Data"]:
            if not isinstance(station, dict):
                raise VrainNoDataError("VRAIN trả trạm không hợp lệ.")
            field = STATIONS_MAPPING.get(str(station.get("station_id")))
            if field is None:
                continue
            values = station.get("value")
            if not isinstance(values, list):
                raise VrainNoDataError("VRAIN thiếu danh sách mẫu.")
            for item in values:
                try:
                    stamp = parse_timestamp(item.get("time_point"))
                except (VrainHistoryError, AttributeError):
                    raise VrainNoDataError("VRAIN có thời gian mẫu không hợp lệ.") from None
                # Upstream may round the requested start down to the hour.
                if not cursor < stamp <= boundary:
                    continue
                value = rainfall(item.get("depth"))
                if stamp in samples[field] and samples[field][stamp] != value:
                    raise VrainNoDataError("VRAIN có mẫu trùng nhưng khác giá trị.")
                samples[field][stamp] = value
        cursor = boundary
    totals = {}
    for field, values in samples.items():
        summary = summarize_intervals([
            {"interval_start": stamp - timedelta(minutes=10), "interval_end": stamp,
             "status": "valid", "rainfall_mm": value}
            for stamp, value in values.items()
        ], start, end, contract_verified=True)
        if not summary["complete"]:
            raise VrainNoDataError(f"Thiếu hoặc sai mẫu VRAIN tại {field}; giữ nguyên tổng đã lưu.")
        totals[field] = round(summary["rainfall_mm"], 2)
    return totals


def get_vrain_realtime_24h():
    now_vn = _vn_now()
    past_24h = now_vn - timedelta(hours=23, minutes=59, seconds=59)
    start_time = past_24h.strftime("%Y-%m-%d %H:%M:%S")
    end_time = now_vn.strftime("%Y-%m-%d %H:%M:%S")
    station_totals = _sum_station_totals(_fetch_station_stats(start_time, end_time))

    return {
        "ok": True,
        "start_time": start_time,
        "end_time": end_time,
        "data": station_totals,
    }


def get_vrain_since_19_window(now_vn=None):
    now_vn = now_vn or _vn_now()
    start_vn = now_vn.replace(hour=19, minute=0, second=0, microsecond=0)
    if now_vn < start_vn:
        start_vn -= timedelta(days=1)
    return start_vn, now_vn


def get_vrain_since_19(window=None):
    start_vn, end_vn = window or get_vrain_since_19_window()
    start_time = start_vn.strftime("%Y-%m-%d %H:%M:%S")
    end_time = end_vn.strftime("%Y-%m-%d %H:%M:%S")
    station_totals = _sum_station_totals(_fetch_station_stats(start_time, end_time))
    return {
        "ok": True,
        "start_time": start_time,
        "end_time": end_time,
        "data": station_totals,
    }
